"""``merge`` and ``move``: the two operations of a change that give an object another id.

Both do the same work -- everything that names the old id names the new one, and the old
object is gone -- and differ in what stands at the new id: ``merge`` needs an object there
and keeps it as it is, ``move`` needs none and carries the old one over. A concept takes
its attributes along.

What a change did this way is kept as a *redirect* (``from``, ``to`` and every id that went
with them). Replaying a change does not repeat its effects: it carries the redirect out
again on the new catalog, whose drafts may refer to the old id in places the change never
saw. So whatever is written here is marked as the redirect's doing, apart from what the
change says about an object itself (``changes.Editor.carrying``).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .change_targets import _PROSE, KINDS, TargetProblem, Tree, by_itself, canonical, key_of, label, parent_target
from .index import derived_relation_id, folded_name

# A code set's values have no ids: which value of one is which of the other is not said by a map of ids.
CARRIED = tuple(k.name for k in KINDS.values() if k.address == (("id", "id"),) and k.name != "code_set")


@dataclass
class Plan:
    """What carrying ``source`` over to ``to`` would do to the tree as it is now."""

    op: str
    source: dict
    to: dict
    pairs: list[tuple[dict, dict]] = field(default_factory=list)  # holder first
    ids: dict[str, str] = field(default_factory=dict)
    folded: list[str] = field(default_factory=list)  # old ids whose new id is taken: the one there stays
    clashes: list[tuple[str, str]] = field(default_factory=list)  # folded without anybody having said so
    loops: list[dict] = field(default_factory=list)  # relations that would run from a concept to itself

    def redirect(self) -> dict:
        out = {"op": self.op, "kind": self.source["kind"], "from": self.source["id"], "to": self.to["id"],
               "ids": self.ids}
        return {**out, "folded": self.folded} if self.folded else out


def plan(tree: Tree, op: str, source: dict, to_id: str, chosen: dict[str, str]) -> Plan:
    """``chosen`` says for attributes of a concept which id each goes to; the others keep their name."""
    kind = source["kind"]
    if kind not in CARRIED:
        raise TargetProblem(f"a {kind} cannot be {op}d; only {', '.join(CARRIED)}")
    to = canonical({"kind": kind, "id": to_id})
    if key_of(to) == key_of(source):
        raise TargetProblem(f"{to_id} is the object itself")
    out = Plan(op, source, to, [(source, to)])
    if chosen and kind != "concept":
        raise TargetProblem("attributes is only said of a concept")
    if kind == "concept":
        inside = {child.target["id"]: child.target for child in tree.children(source)}
        unknown = sorted(set(chosen) - set(inside))
        if unknown:
            raise TargetProblem(f"{', '.join(unknown)}: not an attribute of {source['id']}")
        for old, target in inside.items():
            new = chosen.get(old) or f"attr:{to_id.split(':', 1)[-1]}.{old.split('.', 1)[-1]}"
            there = canonical({"kind": "attribute", "id": new})
            if there["concept"] != to_id:
                raise TargetProblem(f"{new} is not an id for an attribute of {to_id}")
            out.pairs.append((target, there))
    for old_target, new_target in out.pairs:
        old, new = old_target["id"], new_target["id"]
        if tree.find(new_target) is not None or new in out.ids.values():
            out.folded.append(old)
            if old_target is not source and old not in chosen:
                out.clashes.append((old, new))
        out.ids[old] = new
    if kind == "concept":
        found = tree.find(source)
        for participant in (found.obj.get("participants") or [] if found else []):
            role = str(participant.get("role_name"))
            derived = derived_relation_id(source["id"], role)
            if tree.find({"kind": "relation", "id": derived}) is None:
                out.ids[derived] = derived_relation_id(to_id, role)
    for found in tree.all():
        if found.target["kind"] == "relation":
            ends = found.obj.get("from"), found.obj.get("to")
            if ends[0] != ends[1] and out.ids.get(ends[0], ends[0]) == out.ids.get(ends[1], ends[1]):
                out.loops.append(found.target)
    return out


def carry_out(editor, planned: Plan) -> None:
    """Do it. The caller has settled the plan's clashes and loops."""
    tree, source, to = editor.tree, planned.source, planned.to
    with editor.carrying():
        gone = copy.deepcopy(tree.find(source).obj)
        for old, new in planned.pairs:
            if tree.find(new) is None:
                _carry(editor, old, new)
        names = [(copy.deepcopy(tree.find(old).obj), new) for old, new in planned.pairs
                 if old["kind"] == "attribute" and old["id"] in planned.folded]
        editor.remove(source)
        if planned.op == "merge" and source["kind"] == "concept" and source["id"] in planned.folded:
            _keep_names(editor, gone, to)
        for attribute, new in names:
            if attribute.get("synonyms"):  # one that registered no other name is dropped as it always was
                _keep_names(editor, attribute, new, folded_name)
        for found in tree.all():
            _follow(editor, found, planned.ids)
        _own_columns(editor, set(planned.ids.values()))


def _carry(editor, old: dict, new: dict) -> None:
    """The object under its new address, in the place of the old one when nothing holds them."""
    kind = KINDS[old["kind"]]
    found = editor.touch(old)
    item = by_itself(kind, found.obj)
    item.update({key: new[name] for name, key in kind.address})
    editor.touch(new)
    if kind.parent is None:
        editor.tree.add(new, item, found.at, found.file)
    else:
        editor.tree.add(new, item)
    editor.came_from(new, old)


def _keep_names(editor, gone: dict, to: dict, alike=str) -> None:
    """What people called the merged object still finds the one that stayed."""
    kept = editor.tree.find(to).obj
    names = list(kept.get("synonyms") or [])
    for name in [gone.get("name"), *(gone.get("synonyms") or [])]:
        if name and alike(name) not in {alike(held) for held in (kept.get("name") or "", *names)}:
            names.append(name)
    if names != (kept.get("synonyms") or []):
        editor.set(to, "synonyms", names)


def _follow(editor, found, ids: dict[str, str]) -> None:
    kind = KINDS[found.target["kind"]]
    own = by_itself(kind, found.obj)
    now = rewritten(own, ids)
    if now == own:
        return
    if now.get("contrasts"):  # the two it told apart are one now, or it said the same difference of both
        now["contrasts"] = _still_apart(now["contrasts"], str(found.target.get("id")))
    target = {name: value if name == "kind" else ids.get(value, value) for name, value in found.target.items()}
    if key_of(target) != key_of(found.target) and "id" not in target:  # a term is addressed by what it refers to
        if editor.tree.find(target) is None:
            _carry(editor, found.target, target)
        editor.remove(found.target)
        return
    for name in now:
        if name == "contrasts" and not now[name]:
            editor.drop(found.target, name)
        elif now[name] != own[name]:
            editor.set(found.target, name, now[name])


def _still_apart(contrasts: list[dict], own: str) -> list[dict]:
    """Of each other measure the first thing said, and nothing of the measure itself."""
    kept: dict[str, dict] = {}
    for contrast in contrasts:
        if contrast["with"] != own:
            kept.setdefault(contrast["with"], contrast)
    return list(kept.values())


def _own_columns(editor, touched: set[str]) -> None:
    """A column that carried another concept's attribute carries the table's own once the two
    are one concept; it then needs no column to reach it by."""
    for found in editor.tree.all():
        if found.target["kind"] != "binding" or found.obj.get("to") != "foreign_attribute":
            continue
        ref = found.obj.get("ref")
        table = editor.tree.find(parent_target(found.target))
        if ref in touched and canonical({"kind": "attribute", "id": ref})["concept"] == table.obj.get("concept"):
            editor.set(found.target, "to", "attribute")
            if "via" in found.obj:
                editor.drop(found.target, "via")


def rewritten(obj: dict, ids: dict[str, str]) -> dict:
    """``obj`` with every old id that refers to something replaced; words for a reader stay."""
    return {name: value if name in _PROSE else renamed(value, ids) for name, value in obj.items()}


def renamed(value, ids: dict[str, str]):
    if isinstance(value, str):
        head, mark, rest = value.partition("#")
        return ids[head] + mark + rest if head in ids else value
    if isinstance(value, dict):
        return {key: renamed(item, ids) for key, item in value.items()}
    if isinstance(value, list):
        out: list = []
        for item in value:
            now = renamed(item, ids)
            if now == item or now not in out and now not in value:  # two of a list may have become one
                out.append(now)
        return out
    return value


def differences(tree: Tree, planned: Plan) -> list[str]:
    """What is lost when one object stands for two, for a person to look at."""
    out = []
    for old, new in planned.pairs:
        before, kept = tree.find(old), tree.find(new)
        if before is None or kept is None:
            continue
        kind = KINDS[old["kind"]]
        skip = {"id", "status", "source", "evidence", "synonyms", "name" if kind.name == "concept" else ""}
        one, other = rewritten(by_itself(kind, before.obj), planned.ids), by_itself(kind, kept.obj)
        lost = sorted(n for n, value in one.items() if n not in skip and value and value != other.get(n))
        if lost:
            out.append(f"{label(new)} stays as it is; {label(old)} said otherwise about {', '.join(lost)}")
    return out


def mentions(tree: Tree, ids: dict[str, str]) -> list[str]:
    """Text that still names an old id: words are a person's to change."""
    import re

    pattern = re.compile("|".join(rf"{re.escape(old)}(?!\w|\.\w)" for old in sorted(ids, key=len, reverse=True)))
    out = []
    for found in tree.all():
        for name, value in by_itself(KINDS[found.target["kind"]], found.obj).items():
            if name in _PROSE and name != "id":
                hit = pattern.search(value if isinstance(value, str) else repr(value))
                if hit:
                    out.append(f"{label(found.target)} {name} still says {hit.group(0)}")
    return out
