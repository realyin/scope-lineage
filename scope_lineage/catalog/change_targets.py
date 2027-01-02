"""Which objects of a catalog a change may name, how each is addressed, and what refers to what.

``KINDS`` is the one table: a kind of object says which file kind holds it, which fields
address it, and -- for an object held inside another -- where. A new kind of catalog file
becomes changeable by adding a row here (a test holds the table against
``model.FILE_KINDS``); applying, undoing, replaying and logging changes read only the table.
Objects without an id are addressed by what makes them one thing: a term by its word and
what it refers to, a table by its name, a binding by table and column, a code by its set
and value.

``Tree`` is a loaded catalog seen as these objects. An object is always read and compared
*by itself*: without the objects of other kinds inside it (a concept without its attributes).
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, Optional

from .index import derived_relation_id
from .loader import SUFFIXES
from .model import FILE_KINDS, Catalog, Document

ABSENT = object()  # a field that is not there, as opposed to one that is null


class TargetProblem(Exception):
    """A target names no kind, or not enough of an object."""


@dataclass(frozen=True)
class TargetKind:
    """One kind of object. ``address`` and ``parent_address`` pair the target's field with
    the object's own; ``parent`` and ``list_key`` place an object held inside another."""

    name: str
    file_kind: str
    address: tuple[tuple[str, str], ...] = (("id", "id"),)
    label: str = "{id}"
    parent: Optional[str] = None
    parent_address: tuple[tuple[str, str], ...] = ()
    list_key: str = ""
    any_case: bool = False  # the address ignores letter case (Hive table names)
    # What the owner's word sets on an object of this kind.
    owner_state: dict = field(default_factory=lambda: {"status": "confirmed", "source": "owner"})
    # Two objects agreeing on all fields of one group look like the same thing.
    alike: tuple[tuple[str, ...], ...] = (("name",),)


KINDS: dict[str, TargetKind] = {
    kind.name: kind
    for kind in (
        TargetKind("domain", "domains"),
        TargetKind("identifier", "identifiers", alike=(("name", "identifies"),)),
        TargetKind("code_set", "code_sets"),
        TargetKind(
            "code_value", "code_sets", address=(("value", "value"),), label="{code_set}={value}",
            parent="code_set", parent_address=(("code_set", "id"),), list_key="values",
            owner_state={"unconfirmed": ABSENT}, alike=(),
        ),
        TargetKind("concept", "concepts"),
        TargetKind(
            "attribute", "concepts", parent="concept", parent_address=(("concept", "id"),),
            list_key="attributes",
        ),
        TargetKind("relation", "relations", alike=(("from", "to", "kind"),)),
        TargetKind("constraint", "constraints", alike=(("on", "kind", "expression"),)),
        TargetKind("metric", "metrics", alike=(("name", "on"), ("on", "measure", "aggregation", "filter"))),
        TargetKind(
            "term", "terms", address=(("term", "term"), ("refers_to", "refers_to")),
            label="{term} -> {refers_to}", alike=(("term",),),
        ),
        TargetKind(
            "table", "mapping", address=(("table", "table"),), label="{table}", any_case=True, alike=(),
        ),
        TargetKind(
            "binding", "mapping", address=(("column", "column"),), label="{table}.{column}",
            parent="table", parent_address=(("table", "table"),), list_key="bindings", alike=(),
        ),
        TargetKind(
            "report", "reports", address=(("table", "table"),), label="{table}", any_case=True, alike=(),
        ),
    )
}

# Fields that hold words for a reader. An id standing there is a mention, not a reference.
_PROSE = {"id", "notes", "evidence", "name", "definition", "description", "expression", "derivation"}


def children_of(kind: TargetKind) -> list[TargetKind]:
    return [child for child in KINDS.values() if child.parent == kind.name]


def kind_of(target: dict) -> TargetKind:
    kind = KINDS.get(target.get("kind"))  # type: ignore[arg-type]
    if kind is None:
        raise TargetProblem(f"{target.get('kind')!r} is not a kind of object; use one of {', '.join(KINDS)}")
    return kind


def canonical(target: dict) -> dict:
    """The target with exactly the fields that address it, in the table's order."""
    kind = kind_of(target)
    given = dict(target)
    if kind.name == "attribute" and "concept" not in given and ":" in str(given.get("id")):
        # An attribute's id carries its concept's (`attr:<concept>.<name>`, rule id_prefix).
        given["concept"] = f"concept:{str(given['id']).split(':', 1)[1].split('.', 1)[0]}"
    names = [name for name, _key in (*kind.parent_address, *kind.address)]
    missing = [name for name in names if name not in given]
    if missing:
        raise TargetProblem(f"a {kind.name} is addressed by {', '.join(names)}; missing {', '.join(missing)}")
    extra = sorted(set(given) - set(names) - {"kind"})
    if extra:
        raise TargetProblem(f"a {kind.name} is addressed by {', '.join(names)}, not by {', '.join(extra)}")
    return {"kind": kind.name, **{name: given[name] for name in names}}


def shown_target(target: dict) -> dict:
    """The target as a record keeps it: an attribute's id already says its concept."""
    return {k: v for k, v in target.items() if (target["kind"], k) != ("attribute", "concept")}


def label(target: dict) -> str:
    return KINDS[target["kind"]].label.format(**target)


def parent_target(target: dict) -> Optional[dict]:
    kind = KINDS[target["kind"]]
    if kind.parent is None:
        return None
    holder = KINDS[kind.parent]
    named = {key: target[name] for name, key in kind.parent_address}
    return {"kind": holder.name, **{name: named[key] for name, key in holder.address}}


def key_of(target: dict) -> tuple:
    """What two spellings of one object share: values as text, table names in lower case."""
    kind = KINDS[target["kind"]]
    held = KINDS[kind.parent].any_case if kind.parent else False
    parts = [str(target[name]).lower() if held else str(target[name]) for name, _ in kind.parent_address]
    parts += [str(target[name]).lower() if kind.any_case else str(target[name]) for name, _ in kind.address]
    return (kind.name, *parts)


def by_itself(kind: TargetKind, obj: dict) -> dict:
    """A copy of ``obj`` without the objects of other kinds inside it; a list that held
    them stays, empty, because some kinds require it."""
    inner = {child.list_key for child in children_of(kind)}
    return {k: ([] if k in inner else copy.deepcopy(v)) for k, v in obj.items()}


def comparable(kind: TargetKind, obj: dict) -> dict:
    """What an object says, apart from who confirmed it and from the objects inside it."""
    skip = {child.list_key for child in children_of(kind)} | set(kind.owner_state)
    return {k: v for k, v in obj.items() if k not in skip}


@dataclass
class Found:
    obj: dict
    items: list
    file: str
    target: dict

    @property
    def at(self) -> int:
        return next(i for i, item in enumerate(self.items) if item is self.obj)


class Reference(NamedTuple):
    """``holder`` names ``to`` in its field ``field``; ``needs`` it to exist, or only mentions it."""

    holder: dict
    field: str
    to: str
    needs: bool


class Tree:
    """A loaded catalog as addressable objects. It edits the catalog's documents in place and
    remembers which files that touched."""

    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self.changed: set[str] = set()
        self._found: dict[tuple, Found] = {}
        for kind in KINDS.values():
            if kind.parent is None:
                for document in catalog.documents:
                    self._index_document(kind, document)

    def _index_document(self, kind: TargetKind, document: Document) -> None:
        if document.kind != kind.file_kind or not isinstance(document.data, dict):
            return
        items = document.data.get(FILE_KINDS[kind.file_kind].list_key)
        if isinstance(items, list):
            self._index_items(kind, items, document.file, {})

    def _index_items(self, kind: TargetKind, items: list, file: str, held: dict) -> None:
        for obj in items:
            if not isinstance(obj, dict) or any(key not in obj for _name, key in kind.address):
                continue
            target = {"kind": kind.name, **held, **{name: obj[key] for name, key in kind.address}}
            self._found.setdefault(key_of(target), Found(obj, items, file, target))
            for child in children_of(kind):
                inner = obj.get(child.list_key)
                if isinstance(inner, list):
                    above = {name: obj[key] for name, key in child.parent_address}
                    self._index_items(child, inner, file, above)

    canonical = staticmethod(canonical)

    def find(self, target: dict) -> Optional[Found]:
        return self._found.get(key_of(target))

    def all(self) -> Iterator[Found]:
        return iter(list(self._found.values()))

    def children(self, target: dict) -> list[Found]:
        key = key_of(target)
        return [f for f in self.all() if (up := parent_target(f.target)) is not None and key_of(up) == key]

    def add(self, target: dict, item: dict, at: Optional[int] = None, file: Optional[str] = None) -> Found:
        kind = KINDS[target["kind"]]
        up = parent_target(target)
        if up is None:
            document = self._document(kind, item, file)
            items, file = document.data[FILE_KINDS[kind.file_kind].list_key], document.file  # type: ignore[index]
        else:
            holder = self.find(up)
            if holder is None:
                raise TargetProblem(f"no such {up['kind']}: {label(up)}")
            items, file = holder.obj.setdefault(kind.list_key, []), holder.file
        obj = copy.deepcopy(item)
        items.insert(len(items) if at is None else min(at, len(items)), obj)
        self._found[key_of(target)] = found = Found(obj, items, file, target)
        self.changed.add(file)
        return found

    def remove(self, target: dict) -> None:
        found = self._found.pop(key_of(target))
        del found.items[found.at]
        self.changed.add(found.file)

    def set(self, target: dict, name: str, value) -> None:
        found = self._found[key_of(target)]
        if value is ABSENT:
            found.obj.pop(name, None)
        else:
            found.obj[name] = copy.deepcopy(value)
        self.changed.add(found.file)

    def _document(self, kind: TargetKind, item: dict, file: Optional[str]) -> Document:
        """Where a new object goes: the file it came from, the only one of its kind, the one
        whose objects it has most in common with, else a new one in the manifest's form."""
        shape = FILE_KINDS[kind.file_kind]
        documents = [d for d in self.catalog.documents if d.kind == kind.file_kind and isinstance(d.data, dict)]
        named = [d for d in documents if d.file == file]
        if named or (len(documents) == 1 and file is None):
            document = (named or documents)[0]
            document.data.setdefault(shape.list_key, [])  # type: ignore[union-attr]
            return document
        if file is None and documents:
            share = ("domain",) if kind.name == "concept" else ("concept",)
            return max(documents, key=lambda d: sum(
                1 for other in d.data.get(shape.list_key) or []  # type: ignore[union-attr]
                if isinstance(other, dict) and any(other.get(k) == item.get(k) for k in share if k in item)
            ))
        if file is None or Path(file).suffix not in SUFFIXES:
            stem = f"{shape.name}/changes" if shape.directory else shape.name
            file = f"{stem}{Path(self.catalog.manifest_file).suffix}"
        document = Document(kind.file_kind, file, {shape.list_key: []})
        self.catalog.documents.append(document)
        return document

    # --- who refers to what ---------------------------------------------------------------

    def referrers(self, objects: list[tuple[dict, dict]]) -> list[Reference]:
        """Every reference to one of ``objects`` (target, what it says) from an object that is
        not itself one of them; they may be gone from the tree already.

        Works on what is written, not on a list of reference fields, so a kind of object
        added later is covered: a field whose text *is* an id refers to it.
        """
        gone = {key_of(target) for target, _obj in objects}
        ids: dict[str, str] = {}
        tables: set[str] = set()
        columns: dict[tuple, str] = {}
        for target, obj in objects:
            if target["kind"] == "table":
                tables.add(str(target["table"]).lower())
            elif target["kind"] == "binding":
                columns[(str(target["table"]).lower(), target["column"])] = label(target)
            elif "id" in target:
                ids[target["id"]] = target["id"]
                if target["kind"] == "concept":
                    for participant in obj.get("participants") or []:
                        derived = derived_relation_id(target["id"], str(participant.get("role_name")))
                        ids[derived] = derived
        out: list[Reference] = []
        for found in self.all():
            if key_of(found.target) in gone:
                continue
            own = by_itself(KINDS[found.target["kind"]], found.obj)
            for path, text in _texts(own):
                top = path.split(".")[0].split("[")[0]
                table = text.lower().split("#")[0]
                if text.split("#")[0] in ids and top not in _PROSE:
                    out.append(Reference(found.target, path, ids[text.split("#")[0]], True))
                elif table in tables and top not in _PROSE:
                    out.append(Reference(found.target, path, table, False))
                elif top == "via" and found.target["kind"] == "binding":
                    column = columns.get((str(found.target["table"]).lower(), text))
                    if column:
                        out.append(Reference(found.target, path, column, True))
                elif top == "repeats_over" and found.target["kind"] == "binding":
                    here = str(found.target["table"]).lower()
                    column = next((name for (table, key), name in columns.items()
                                   if table == here and str(key).casefold() == text.casefold()), None)
                    if column:
                        out.append(Reference(found.target, path, column, True))
        return out


def _texts(value, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _texts(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for n, item in enumerate(value):
            yield from _texts(item, f"{path}[{n}]")
