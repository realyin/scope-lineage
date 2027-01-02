"""The tasks inside an exported workflow task, and what an empty ``sql`` means.

A scheduler exports a workflow as one task JSON whose own ``sql`` is empty: the scripts are
in ``subtasks[]``, and ``workflow_dag`` (``nodes`` with an ``id`` and a ``label``, ``edges``
with a ``source`` and a ``target``) says what runs after what. :func:`workflow_subtasks`
turns each subtask into the ``meta`` object of a task of its own:

* **Name.** ``<workflow>__<subtask>``, always: a subtask is often called ``load`` or
  ``step1``, which another workflow or a plain task may be called too, and a name that
  depended on the neighbours would change with them. Subtasks of one workflow that share a
  name get their ``task_id`` appended; those nothing tells apart are refused.
* **What it lacks.** Owner, project, schedule, description and expected date are the
  workflow's where the subtask states none.
* **Order.** A subtask's upstream and downstream tasks are its neighbours in the DAG, then
  what it registers itself. A DAG node that is no subtask (a start or end marker) is looked
  through. A subtask with nothing before it takes the workflow's upstream tasks, one with
  nothing after it the workflow's downstream tasks: that is when it runs.

:func:`task_sql` tells a task that has no SQL (a data sync) from one whose SQL was lost on
the way. Pure dict work: reading files and parsing belong to the caller.
"""

from __future__ import annotations

from collections import Counter
from typing import Mapping, NamedTuple

__all__ = ["Registration", "Subtask", "has_subtasks", "task_sql", "workflow_subtasks"]

SEPARATOR = "__"
#: A subtask takes the workflow's value only where every key of the group is blank: a
#: project code of its own must not lose to the workflow's project name.
_INHERITED = (("owner",), ("project_name", "project_code"), ("schedule",),
              ("schedule_cycle",), ("description",), ("expect_date",))
_DIRECTIONS = ("upstream", "downstream")


class Registration(NamedTuple):
    """One task registered before or after another: as used, as written, and where from."""

    record: dict
    raw: object
    source: str


class Subtask(NamedTuple):
    """One subtask as a task of its own, or the reason it cannot be one."""

    name: str
    meta: dict
    registrations: dict[str, list[Registration]]
    error: str | None = None


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def has_subtasks(payload: Mapping) -> bool:
    return isinstance(payload.get("subtasks"), list) and bool(payload["subtasks"])


def task_sql(payload: Mapping, where: str = "meta.") -> str | None:
    """The task's run SQL, or None when it has none; ValueError when its SQL was lost.

    Lost: the exporter names an error, a template is there without the instance, or the
    task is a workflow with no subtasks in the file. A workflow that has its subtasks is
    not judged by its own error: each subtask says whether its SQL is there.
    """
    sql = payload.get("sql")
    if sql is not None and not isinstance(sql, str):
        raise ValueError(f"task JSON {where}sql must be a string")
    if sql and sql.strip():
        return sql
    code = _text(payload.get("error_code"))
    failed = code not in ("", "0") or _text(payload.get("status")).lower() == "error"
    if failed and not has_subtasks(payload):
        raise ValueError(f"the export holds no SQL and reports an error (error_code: {code or None})")
    if _text(payload.get("task_sql")):
        raise ValueError(f"task JSON {where}task_sql is given but {where}sql is empty")
    if payload.get("is_workflow") is True and not has_subtasks(payload):
        raise ValueError(f"task JSON is a workflow ({where}is_workflow) with no subtasks and no SQL")
    return None


def workflow_subtasks(workflow: Mapping, name: str) -> list[Subtask]:
    """Every subtask of ``workflow`` in the order given, a nested workflow's included.

    ``name`` is the workflow's task name; ``workflow`` is not changed.
    """
    entries = list(workflow.get("subtasks") or [])
    names, errors = _names(entries, name)
    found: list[Subtask] = []
    neighbours = _Neighbours(workflow, entries, names)
    for index, entry in enumerate(entries):
        if errors[index]:
            found.append(Subtask(names[index], {}, {}, errors[index]))
            continue
        registrations = {side: neighbours.of(index, side) for side in _DIRECTIONS}
        meta = {
            **_with_inherited(entry, workflow),
            **{f"{side}_tasks": [item.record for item in items]
               for side, items in registrations.items()},
            "_workflow_name": name,
            "_workflow_task_id": workflow.get("task_id"),
        }
        found.append(Subtask(names[index], meta, registrations))
        if has_subtasks(entry):
            found.extend(workflow_subtasks(meta, names[index]))
    return found


def _names(entries: list, workflow: str) -> tuple[list[str], list[str | None]]:
    """``(task name, why it has none)`` per subtask, decided from the workflow alone."""
    own = [_text(entry.get("task_name")) or _text(entry.get("task_id"))
           if isinstance(entry, Mapping) else "" for entry in entries]
    ids = [_text(entry.get("task_id")) if isinstance(entry, Mapping) else "" for entry in entries]
    shared = Counter(own)
    pairs = Counter(zip(own, ids))
    names: list[str] = []
    errors: list[str | None] = []
    for index, entry in enumerate(entries):
        error = None
        label = f"{workflow}{SEPARATOR}{own[index] or f'subtasks[{index}]'}"
        if not isinstance(entry, Mapping):
            error = f"task JSON subtasks[{index}] must be an object"
        elif not own[index]:
            error = f"task JSON subtasks[{index}] has neither a task_name nor a task_id"
        elif shared[own[index]] > 1:
            if not ids[index] or pairs[own[index], ids[index]] > 1:
                error = (f"more than one subtask is named {own[index]!r} and no task_id of its "
                         "own tells this one apart")
            else:
                label += f"{SEPARATOR}{ids[index]}"
        names.append(label)
        errors.append(error)
    return names, errors


def _with_inherited(entry: Mapping, workflow: Mapping) -> dict:
    meta = dict(entry)
    for group in _INHERITED:
        if not any(_text(entry.get(key)) for key in group):
            meta.update({key: workflow[key] for key in group if key in workflow})
    return meta


class _Neighbours:
    """Who is registered right before and right after each subtask of one workflow."""

    def __init__(self, workflow: Mapping, entries: list, names: list[str]):
        self.workflow = workflow
        self.entries = entries
        self.names = names
        self.by_id: dict[str, int] = {}
        self.by_name: dict[str, int | None] = {}  # None: a name two subtasks share
        for index, entry in enumerate(entries):
            if not isinstance(entry, Mapping):
                continue
            if _text(entry.get("task_id")):
                self.by_id.setdefault(_text(entry["task_id"]), index)
            own = _text(entry.get("task_name"))
            if own:
                self.by_name[own] = None if own in self.by_name else index
        self._read_dag()

    def _read_dag(self) -> None:
        dag = self.workflow.get("workflow_dag")
        dag = dag if isinstance(dag, Mapping) else {}
        nodes, edges = (dag.get(key) if isinstance(dag.get(key), list) else []
                        for key in ("nodes", "edges"))
        self.labels: dict[str, str] = {}
        for node in nodes:
            if isinstance(node, Mapping) and _text(node.get("id")):
                self.labels[_text(node["id"])] = _text(node.get("label"))
        self.steps: dict[str, dict[str, list[str]]] = {side: {} for side in _DIRECTIONS}
        for edge in edges:
            if not isinstance(edge, Mapping):
                continue
            source, target = _text(edge.get("source")), _text(edge.get("target"))
            if source in self.labels and target in self.labels:
                self.steps["upstream"].setdefault(target, []).append(source)
                self.steps["downstream"].setdefault(source, []).append(target)

    def of(self, index: int, side: str) -> list[Registration]:
        found = {self.names[other]: self._sibling(other, "task_info.meta.workflow_dag")
                 for other in self._in_dag(index, side) if other != index}
        markers = {label for label in self.labels.values() if label not in self.by_name}
        for raw in _records(self.entries[index].get(f"{side}_tasks")):
            other = self._subtask(raw)
            source = f"task_info.meta.subtasks.{side}_tasks"
            if other is not None and other != index:
                found.setdefault(self.names[other], self._sibling(other, source, raw))
            elif other is None and _text(raw.get("task_name")) not in markers:
                found.setdefault(_text(raw.get("task_name")) or _text(raw.get("task_id")),
                                 Registration(raw, raw, source))
        return list(found.values()) or [
            Registration(raw, raw, f"task_info.meta.{side}_tasks")
            for raw in _records(self.workflow.get(f"{side}_tasks"))
        ]

    def _subtask(self, raw: Mapping) -> int | None:
        by_id = self.by_id.get(_text(raw.get("task_id")))
        return by_id if by_id is not None else self.by_name.get(_text(raw.get("task_name")))

    def _sibling(self, index: int, source: str, raw: object = None) -> Registration:
        entry = self.entries[index]
        written = raw if isinstance(raw, Mapping) else {
            key: entry[key] for key in ("task_id", "task_name") if key in entry}
        return Registration(
            {**written, "task_id": entry.get("task_id"), "task_name": self.names[index]},
            written, source,
        )

    def _in_dag(self, index: int, side: str) -> list[int]:
        """The nearest subtasks on one side, looking through the nodes that are none."""
        own = _text(self.entries[index].get("task_name"))
        if self.by_name.get(own) != index:
            return []
        steps = self.steps[side]
        waiting = [step for node, label in self.labels.items() if label == own
                   for step in steps.get(node, [])]
        seen: set[str] = set()
        found: list[int] = []
        while waiting:
            node = waiting.pop(0)
            if node in seen:
                continue
            seen.add(node)
            label = self.labels[node]
            if label not in self.by_name:
                waiting.extend(steps.get(node, []))
            elif (other := self.by_name[label]) is not None and other not in found:
                found.append(other)
        return found


def _records(value: object) -> list[dict]:
    """The entries of a task list that name a task; a bare name is read as a record."""
    records = []
    for item in value if isinstance(value, list) else []:
        record = item if isinstance(item, Mapping) else {"task_name": item}
        if _text(record.get("task_name")) or _text(record.get("task_id")):
            records.append(dict(record))
    return records
