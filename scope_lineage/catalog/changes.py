"""``catalog-changes/1``: what a change does to a catalog, and how it is taken back.

Works on a loaded catalog in memory (``change_targets.Tree``) and on the records of the
ledger as plain data; reading, writing and locking live in ``change_store``. Two ideas
carry the rest:

- A record keeps ``effects``: each object the change touched, before and after, compared
  once the whole change is done. Undoing, replaying and logging read effects, never the
  operations again.
- Some of a change comes from its *basis*, not from its operations: the owner's word makes
  an object ``confirmed`` / ``owner``. Those fields are marked, so taking one of two owner
  changes back leaves the object confirmed, and taking back the last one does not.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterable
from dataclasses import dataclass, field

from .change_targets import (
    ABSENT,
    KINDS,
    Found,
    TargetProblem,
    Tree,
    by_itself,
    canonical,
    children_of,
    comparable,
    key_of,
    label,
    parent_target,
    shown_target,
)
from .model import Catalog, Finding
from .structure import schema_findings
from .validate import validate_catalog

CHANGES_FORMAT = "catalog-changes/1"
CHANGES_SCHEMA = "catalog-changes"
OWNER, MATERIAL = "owner", "material"


@dataclass
class Report:
    """What a change would do, or why it cannot be done."""

    effects: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    referrers: list[dict] = field(default_factory=list)
    ops: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def check_change(document, file: str | None = None) -> list[Finding]:
    """Every way ``document`` is not a ``catalog-changes/1`` document."""
    return schema_findings(CHANGES_SCHEMA, document, file)


def check_draft(document, file: str | None = None) -> list[Finding]:
    """The same for a change nobody applied yet: what the tool writes must not be there."""
    findings = check_change(document, file)
    if isinstance(document, dict):
        for name in ("seq", "id", "effects", "undoes", "replay"):
            if name in document:
                findings.append(Finding("draft", file, name, "is written by the tool; leave it out"))
        if not findings and not document["ops"]:
            findings.append(Finding("draft", file, "ops", "is empty; there is nothing to do"))
        for number, op in enumerate(document["ops"] if not findings else []):
            how = [name for name in ("value", "unset") if name in op] + ["add/remove"] * ("add" in op or "remove" in op)
            if op["op"] == "update" and len(how) != 1:
                findings.append(Finding(
                    "draft", file, f"ops[{number}]",
                    f"says {' and '.join(how) or 'nothing'} about {op['field']}; give one of value, unset, or add / remove"))
    return findings


# --- editing with a memory ---------------------------------------------------------------


class Editor:
    """Edits a tree and tells, at the end, what became of every object it touched."""

    def __init__(self, tree: Tree) -> None:
        self.tree = tree
        self.origin = Tree(copy.deepcopy(tree.catalog))
        self._before: dict[tuple, tuple[dict, dict | None, str | None, int | None]] = {}
        self.problems: list[str] = []
        self.explicit: set[tuple] = set()  # (object, field) an operation itself set

    def touch(self, target: dict) -> Found | None:
        found = self.tree.find(target)
        if key_of(target) not in self._before:
            own = by_itself(KINDS[target["kind"]], found.obj) if found else None
            self._before[key_of(target)] = (
                found.target if found else target, own, found.file if found else None, found.at if found else None,
            )
        return found

    def add(self, target: dict, item: dict, at: int | None = None, file: str | None = None) -> None:
        """Add an object and the objects inside it, each of them touched on its own."""
        kind = KINDS[target["kind"]]
        self.touch(target)
        self.tree.add(target, by_itself(kind, item), at, file)
        for child in children_of(kind):
            for inner in item.get(child.list_key) or []:
                if not isinstance(inner, dict):
                    raise TargetProblem(f"{label(target)}: {child.list_key} holds something that is not an object")
                held = {name: item[key] for name, key in child.parent_address}
                spelled = {name: inner[key] for name, key in child.address if key in inner}
                named = canonical({"kind": child.name, **held, **spelled})
                if self.touch(named):
                    raise TargetProblem(f"{label(named)} is already in the catalog")
                self.add(named, inner)

    def remove(self, target: dict) -> None:
        for child in reversed(self.tree.children(target)):
            self.remove(child.target)
        self.touch(target)
        self.tree.remove(target)

    def set(self, target: dict, name: str, value) -> None:
        self.touch(target)
        self.tree.set(target, name, value)

    def effects(self) -> list[dict]:
        """Removals first (inner objects before what held them), then additions (the other
        way round), then updates: the order in which they can be read and reversed."""
        removed, added, updated = [], [], []
        for key, (target, before, file, at) in self._before.items():
            found = self.tree.find(target)
            kind = KINDS[target["kind"]]
            after = by_itself(kind, found.obj) if found else None
            base = {"target": shown_target(target)}
            if before is None and after is not None and found is not None:
                added.append({**base, "change": "added", "file": found.file, "item": after})
            elif after is None and before is not None:
                removed.append({**base, "change": "removed", "file": file, "at": at, "item": before,
                                **self._traces(target, before)})
            elif before is not None and after is not None and before != after:
                inner = {child.list_key for child in children_of(kind)}
                fields = {
                    name: self._sides(key, kind, name, before, after)
                    for name in [*before, *[n for n in after if n not in before]]
                    if name not in inner and before.get(name, ABSENT) != after.get(name, ABSENT)
                }
                if fields:
                    updated.append({**base, "change": "updated", "file": file, "item": after, "fields": fields})
        return removed + added + updated

    def _sides(self, key, kind, name, before: dict, after: dict) -> dict:
        sides = {side: values[name] for side, values in (("before", before), ("after", after)) if name in values}
        if name in kind.owner_state and (key, name) not in self.explicit:
            sides["mark"] = True
        return sides

    def _traces(self, target: dict, obj: dict) -> dict:
        """What a later replay needs to notice the same thing coming back under another id."""
        out: dict = {}
        alike = [label(found.target) for found in lookalikes(self.origin, target, obj)]
        if alike:
            out["alike"] = alike
        if "id" in target:
            bound = {}
            for found in self.origin.all():
                if found.target["kind"] == "binding" and found.obj.get("ref") == target["id"]:
                    now = self.tree.find(found.target)
                    bound[label(found.target)] = now.obj.get("ref") if now else None
            if bound:
                out["bound"] = bound
        return out


def lookalikes(tree: Tree, target: dict, obj: dict) -> list[Found]:
    """Other objects of the kind (inside the same holder) that say the same in some group
    of fields the kind names (``TargetKind.alike``)."""
    kind = KINDS[target["kind"]]
    up = parent_target(target)
    out = []
    for found in tree.all():
        if found.target["kind"] != kind.name or key_of(found.target) == key_of(target):
            continue
        other = parent_target(found.target)
        if up is not None and other is not None and key_of(up) != key_of(other):
            continue
        if any(
            any(name in obj for name in group) and all(found.obj.get(n) == obj.get(n) for n in group)
            for group in kind.alike
        ):
            out.append(found)
    return out


# --- applying ----------------------------------------------------------------------------


def apply_ops(catalog: Catalog, document: dict) -> tuple[Tree, Report]:
    """Do a drafted change to ``catalog`` in memory. The report says whether it may stand."""
    tree = Tree(catalog)
    editor = Editor(tree)
    for number, op in enumerate(document["ops"]):
        try:
            _do(editor, op, document["basis"])
        except TargetProblem as problem:
            editor.problems.append(f"ops[{number}] {op['op']}: {problem}")
    if not editor.problems:
        _mark(editor, document["basis"])
    report = finish(editor, document["ops"])
    if report.ok and not report.effects:
        report.problems.append("the catalog already says all of this; there is nothing to change")
    return tree, report


def finish(editor: Editor, ops: list[dict]) -> Report:
    """The effects, who refers to what was touched, and every reason not to keep them."""
    report = Report(problems=list(editor.problems), ops=ops)
    if report.problems:
        return report
    report.effects = editor.effects()
    removed = [(canonical(e["target"]), e["item"]) for e in report.effects if e["change"] == "removed"]
    changed = [(canonical(e["target"]), e["item"]) for e in report.effects if e["change"] == "updated"]
    for reference in editor.tree.referrers(removed):
        report.referrers.append(_reference(reference))
        if reference.needs:
            report.problems.append(still_needed(reference))
    report.referrers += [_reference(reference) for reference in editor.tree.referrers(changed)]
    if not report.problems:
        report.problems = [finding.render() for finding in validate_catalog(editor.tree.catalog).errors]
    return report


def still_needed(reference) -> str:
    return (f"{reference.to} is still referred to by {reference.holder['kind']} {label(reference.holder)} "
            f"({reference.field}); change or remove that in the same change")


def _reference(reference) -> dict:
    return {"to": reference.to, "from": shown_target(reference.holder), "field": reference.field,
            "needs": reference.needs}


def _do(editor: Editor, op: dict, basis: str) -> None:
    target = canonical(op["target"])
    name = f"{target['kind']} {label(target)}"
    found = editor.tree.find(target)
    if op["op"] == "add":
        if found:
            raise TargetProblem(f"{name} is already in the catalog")
        editor.add(target, _new_item(target, op["item"], basis))
        return
    if found is None:
        raise TargetProblem(f"no such {name}")
    if op["op"] == "remove":
        for each in [found, *_inside(editor.tree, found.target)]:
            _allow(editor, each, basis)
        editor.remove(found.target)
        return
    _allow(editor, found, basis)
    _update(editor, found, op, basis)


def _inside(tree: Tree, target: dict) -> list[Found]:
    children = tree.children(target)
    return children + [inner for child in children for inner in _inside(tree, child.target)]


def _allow(editor: Editor, found: Found, basis: str) -> None:
    """Material shows something; it does not overrule what the owner said."""
    before = editor.origin.find(found.target)
    obj = before.obj if before else found.obj
    if "status" not in KINDS[found.target["kind"]].owner_state:
        up = parent_target(found.target)
        holder = editor.origin.find(up) if up else None
        obj = holder.obj if holder else obj
    if basis != OWNER and (obj.get("status") == "confirmed" or obj.get("source") == "owner"):
        raise TargetProblem(
            f"{found.target['kind']} {label(found.target)} was confirmed (status {obj.get('status')}, source "
            f"{obj.get('source')}); only a change with basis owner may touch it"
        )


def _new_item(target: dict, item: dict, basis: str) -> dict:
    kind = KINDS[target["kind"]]
    item = copy.deepcopy(item)
    for name, key in kind.address:
        if str(item.setdefault(key, target[name])) != str(target[name]):
            raise TargetProblem(f"the item's {key} is {item[key]!r}, the target says {target[name]!r}")
    if basis != OWNER:
        _claims_owner(item.get("status"), item.get("source"))
        for child in children_of(kind):
            for inner in item.get(child.list_key) or []:
                if isinstance(inner, dict):
                    _claims_owner(inner.get("status"), inner.get("source"))
    return item


def _claims_owner(status, source) -> None:
    if status == "confirmed" or source == "owner":
        raise TargetProblem("only a change with basis owner confirms anything (status confirmed, source owner)")


def _update(editor: Editor, found: Found, op: dict, basis: str) -> None:
    target, name = found.target, op["field"]
    kind = KINDS[target["kind"]]
    if name in {key for _name, key in kind.address}:
        raise TargetProblem(f"{name} is part of the address of a {kind.name}; add the new one and remove the old one")
    for child in children_of(kind):
        if name == child.list_key:
            raise TargetProblem(f"{name} is changed one {child.name} at a time (target kind {child.name})")
    current = found.obj.get(name, ABSENT)
    if "value" in op:
        value = op["value"]
        if basis != OWNER and name in ("status", "source"):
            _claims_owner(value if name == "status" else None, value if name == "source" else None)
        if value == current and not (basis == OWNER and value == kind.owner_state.get(name, ABSENT)):
            raise TargetProblem(f"{label(target)} {name} is already {_short(value)}")
    elif op.get("unset"):
        value = ABSENT
        if current is ABSENT:
            raise TargetProblem(f"{label(target)} has no {name}")
    else:
        value = _edit_list(target, name, current, op.get("add") or [], op.get("remove") or [])
    editor.set(target, name, value)
    if value != kind.owner_state.get(name, None):
        editor.explicit.add((key_of(target), name))


def _edit_list(target: dict, name: str, current, add: list, remove: list):
    if current is not ABSENT and not isinstance(current, list):
        raise TargetProblem(f"{label(target)} {name} is not a list; give its new value")
    items = [] if current is ABSENT else list(current)
    for element in remove:
        if element not in items:
            raise TargetProblem(f"{_short(element)} is not in {label(target)} {name}")
        items.remove(element)
    for element in add:
        if element in items:
            raise TargetProblem(f"{_short(element)} is already in {label(target)} {name}")
        items.append(element)
    return items if items else ABSENT


def _mark(editor: Editor, basis: str) -> None:
    """What the basis says about every object the change named."""
    for target, before, _file, _at in list(editor._before.values()):
        found = editor.tree.find(target)
        if found is None:
            continue
        kind = KINDS[target["kind"]]
        if basis == OWNER:
            up = parent_target(target)
            with_holder = before is None and up is not None and editor._before.get(key_of(up), (0, 0))[1] is None
            if with_holder and any(name in found.obj for name in kind.owner_state):
                continue  # added inside a new object, with a status of its own
            for name, value in kind.owner_state.items():
                if before is None and value is ABSENT:
                    continue  # a new code the owner calls unconfirmed is unconfirmed
                deprecated = name == "status" and found.obj.get("status") == "deprecated"
                if (key_of(target), name) not in editor.explicit and not deprecated:
                    if value is not ABSENT or name in found.obj:
                        editor.set(target, name, value)
        elif before is None and "status" in kind.owner_state and "status" not in found.obj:
            editor.set(target, "status", "drafted")


# --- reading the ledger ------------------------------------------------------------------


def effective(records: Iterable[dict]) -> set[int]:
    """The changes that count: not undone, or undone and the undo undone."""
    off: set[int] = set()
    kept: set[int] = set()
    for record in sorted(records, key=lambda r: r["seq"], reverse=True):
        if record["seq"] in off:
            continue
        kept.add(record["seq"])
        if "undoes" in record:
            off.add(record["undoes"])
    return kept


def undone_by(records: Iterable[dict]) -> dict[int, int]:
    """``change -> the undo in force that takes it back``."""
    records = list(records)
    kept = effective(records)
    return {r["undoes"]: r["seq"] for r in records if "undoes" in r and r["seq"] in kept}


def element_key(element) -> str:
    return json.dumps(element, ensure_ascii=False, sort_keys=True)


def list_change(before, after) -> tuple[list, list] | None:
    """``(gained, lost)`` when a change of a field is read element by element, else None: one
    side is not a list, or only the order changed."""
    if not all(side is ABSENT or isinstance(side, list) for side in (before, after)):
        return None
    old = [] if before is ABSENT else before
    new = [] if after is ABSENT else after
    gained = [e for e in new if e not in old]
    lost = [e for e in old if e not in new]
    return (gained, lost) if gained or lost else None


def sides(change: dict) -> tuple:
    return change.get("before", ABSENT), change.get("after", ABSENT)


@dataclass
class FieldClaim:
    """The net change of one field: ``after`` over any value in ``seen``; for a list, which
    elements must be there (True) or must not (False)."""

    after: object = ABSENT
    seen: list = field(default_factory=list)
    elements: dict | None = None  # element key -> (element, wanted)


@dataclass
class Claim:
    """What the changes in force say about one object, folded."""

    target: dict
    state: str | None = None  # added | removed; None: an object the drafts bring themselves
    item: dict = field(default_factory=dict)
    file: str | None = None
    fields: dict[str, FieldClaim] = field(default_factory=dict)
    seen: dict[str, list] = field(default_factory=dict)  # added: other values decided against
    owner: bool = False
    confirmed_only: bool = False
    last: int = 0
    traces: dict = field(default_factory=dict)
    snapshot: dict | None = None  # the object as it read after the owner's latest change


def fold(records: list[dict], kept: set[int]) -> dict[tuple, Claim]:
    """The net change per object: ordinary changes in force, in order, and the decisions
    replays recorded. An undo in force and what it undoes both drop out."""
    claims: dict[tuple, Claim] = {}
    for record in records:
        if "replay" in record:
            for decision in record["replay"]["decisions"]:
                _decide(claims, decision, record["seq"])
        elif record["seq"] in kept and "undoes" not in record:
            for effect in record["effects"]:
                _fold_effect(claims, effect, record)
    return claims


def _fold_effect(claims: dict[tuple, Claim], effect: dict, record: dict) -> None:
    target = canonical(effect["target"])
    claim = claims.setdefault(key_of(target), Claim(target))
    claim.last, claim.file = record["seq"], effect["file"]
    owner = record["basis"] == OWNER
    if effect["change"] != "updated":
        claim.state, claim.item = effect["change"], copy.deepcopy(effect["item"])
        claim.fields, claim.seen = {}, {}
        claim.traces = {k: effect[k] for k in ("alike", "bound") if k in effect}
        claim.owner = owner and effect["change"] == "added"
        claim.snapshot = None
        return
    plain = {name: change for name, change in effect["fields"].items() if not change.get("mark")}
    if owner:
        claim.owner = True
        claim.confirmed_only = claim.confirmed_only or not plain
        claim.snapshot = effect["item"]
    if claim.state == "added":
        _fold_into_item(claim, effect["fields"])
        return
    for name, change in effect["fields"].items():
        before, after = sides(change)
        if change.get("mark"):
            claim.fields.pop(name, None)  # the owner's word is said again: an older explicit value is over
            continue
        held = claim.fields.setdefault(name, FieldClaim())
        moved = list_change(before, after)
        if moved is not None and (held.elements is not None or not held.seen):
            held.elements = held.elements or {}
            for wanted, elements in ((True, moved[0]), (False, moved[1])):
                for element in elements:
                    held.elements.pop(element_key(element), None)
                    held.elements[element_key(element)] = (element, wanted)
        else:
            held.elements = None
            passed = [before, held.after] if held.seen else [before]
            held.seen += [value for value in passed if not _among(value, held.seen)]
            held.after = after


def _fold_into_item(claim: Claim, fields: dict) -> None:
    for name, change in fields.items():
        before, after = sides(change)
        moved = list_change(before, after)
        if moved is not None:
            items = [e for e in claim.item.get(name) or [] if e not in moved[1]]
            after = (items + [e for e in moved[0] if e not in items]) or ABSENT
        if after is ABSENT:
            claim.item.pop(name, None)
        else:
            claim.item[name] = copy.deepcopy(after)


def _decide(claims: dict[tuple, Claim], decision: dict, seq: int) -> None:
    target = canonical(decision["target"])
    key, name = key_of(target), decision.get("field")
    claim = claims.get(key)
    if claim is None:
        return
    base = decision.get("base", ABSENT)
    if name is None:  # the object itself: take base ends every claim on it and inside it
        for other in [k for k, c in claims.items() if k == key or _within(c.target, target)]:
            del claims[other]
        return
    held = claim.fields.get(name)
    if decision["take"] == "ledger":
        (held.seen if held else claim.seen.setdefault(name, [])).append(base)
    elif claim.state == "added":
        claim.item.pop(name, None)
        if base is not ABSENT:
            claim.item[name] = copy.deepcopy(base)
        claim.last = seq
    else:
        claim.fields.pop(name, None)
        if not claim.fields and not claim.confirmed_only:
            del claims[key]


def _within(target: dict, holder: dict) -> bool:
    up = parent_target(target)
    return up is not None and (key_of(up) == key_of(holder) or _within(up, holder))


def _among(value, values: list) -> bool:
    return any(value is other or (value is not ABSENT and other is not ABSENT and value == other) for other in values)


def among(value, values: list) -> bool:
    return _among(value, values)


def original(records: list[dict], target: dict, name: str):
    """``(known, value)``: the field as the drafts had it, before any recorded change of it.
    A replay met newer drafts, so what it found counts instead."""
    known, value = False, ABSENT
    for record in records:
        for effect in record["effects"]:
            if key_of(canonical(effect["target"])) != key_of(target):
                continue
            if effect["change"] != "updated":
                known, value = False, ABSENT
            elif name in effect["fields"] and (not known or "replay" in record):
                known, value = True, effect["fields"][name].get("before", ABSENT)
    return known, value


# --- undoing -----------------------------------------------------------------------------


def undo(catalog: Catalog, records: list[dict], seq: int, basis: str) -> tuple[Tree, Report]:
    """Take one change back in memory, if everything it did still stands."""
    tree = Tree(catalog)
    editor = Editor(tree)
    undoing = _Undo(editor, records, seq, basis)
    undoing.run()
    report = finish(editor, [])
    report.ops = [op for effect in report.effects for op in ops_of(effect)]
    return tree, report


class _Undo:
    def __init__(self, editor: Editor, records: list[dict], seq: int, basis: str) -> None:
        self.editor, self.records, self.seq, self.basis = editor, records, seq, basis
        self.kept = effective(records)
        self.after = fold(records, effective([*records, {"seq": len(records) + 1, "undoes": seq}]))

    def run(self) -> None:
        problems = self.editor.problems
        record = next((r for r in self.records if r["seq"] == self.seq), None)
        if record is None:
            problems.append(f"there is no change #{self.seq}")
        elif "replay" in record:
            problems.append(f"#{self.seq} is a replay; undo the change it put back, not the replay")
        elif self.seq not in self.kept:
            problems.append(f"#{self.seq} is already undone by #{undone_by(self.records)[self.seq]}")
        elif record["basis"] == OWNER and self.basis != OWNER:
            problems.append(f"#{self.seq} was the owner's word (basis owner); undoing it needs basis owner")
        else:
            for effect in reversed(record["effects"]):
                self._reverse(canonical(effect["target"]), effect)

    def _reverse(self, target: dict, effect: dict) -> None:
        found = self.editor.tree.find(target)
        name = f"{target['kind']} {label(target)}"
        if effect["change"] == "removed":
            up = parent_target(target)
            if found is not None:
                self._refuse(f"{name} is in the catalog again", self._later(target))
            elif up is not None and self.editor.tree.find(up) is None:
                self._refuse(f"{up['kind']} {label(up)}, which held {name}, is gone", self._later(up))
            else:
                self.editor.touch(target)
                self.editor.tree.add(target, effect["item"], effect["at"], effect["file"])
            return
        if found is None:
            self._refuse(f"{name} is no longer in the catalog", self._later(target))
            return
        if effect["change"] == "added":
            later = self._later(target)
            said, now = self._said(target, effect), comparable(KINDS[target["kind"]], found.obj)
            inside = self.editor.tree.children(target)
            if later or inside or now != said:
                differs = sorted(k for k in {*said, *now} if said.get(k, ABSENT) != now.get(k, ABSENT))
                self._refuse(
                    f"{name} was changed since" + (f" ({', '.join(differs)})" if differs else "")
                    + (f"; it now holds {', '.join(label(c.target) for c in inside)}" if inside else ""),
                    later + [n for c in inside for n in self._later(c.target) if n not in later],
                )
            else:
                self.editor.remove(target)
            return
        for field_name, change in effect["fields"].items():
            if not change.get("mark"):
                self._reverse_field(target, found, field_name, change)
        self._restore_owner_state(target, effect)

    def _said(self, target: dict, effect: dict) -> dict:
        claim = fold(self.records, self.kept).get(key_of(target))
        item = claim.item if claim is not None and claim.state == "added" else effect["item"]
        return comparable(KINDS[target["kind"]], item)

    def _reverse_field(self, target: dict, found: Found, name: str, change: dict) -> None:
        before, after = sides(change)
        current = found.obj.get(name, ABSENT)
        moved = list_change(before, after)
        if moved is None:
            later = self._later(target, name)
            if later or current != after:
                self._refuse(f"{label(target)} {name} is now {_short(current)}, not {_short(after)}", later)
                return
            self._set(target, name, self._without_it(target, name, before))
            return
        items = list(current) if isinstance(current, list) else []
        gone = [e for e in moved[0] if e not in items or self._wanted_later(target, name, e)]
        back = [e for e in moved[1] if e in items or self._wanted_later(target, name, e)]
        if gone or back:
            self._refuse(
                f"{label(target)} {name}: {', '.join(_short(e) for e in gone + back)} changed again since",
                self._later(target, name),
            )
        elif current == after:
            self._set(target, name, before)
        else:
            self._set(target, name, ([e for e in items if e not in moved[0]] + moved[1]) or ABSENT)

    def _set(self, target: dict, name: str, value) -> None:
        self.editor.set(target, name, value)
        self.editor.explicit.add((key_of(target), name))

    def _restore_owner_state(self, target: dict, effect: dict) -> None:
        """Confirmed stays while another owner change stands; else what the drafts had."""
        for name in KINDS[target["kind"]].owner_state:
            if name in effect["fields"] and not effect["fields"][name].get("mark"):
                continue
            found = self.editor.tree.find(target)
            current = found.obj.get(name, ABSENT) if found else ABSENT
            value = self._without_it(target, name, current)
            if found is not None and current != value:
                self.editor.set(target, name, value)

    def _without_it(self, target: dict, name: str, otherwise):
        """What a field says once this change no longer counts: what another change in force
        says of it, else what the owner's word on the object says, else what the drafts had."""
        claim = self.after.get(key_of(target))
        if claim is not None:
            if claim.state == "added":
                return claim.item.get(name, ABSENT)
            held = claim.fields.get(name)
            if held is not None and held.elements is None:
                return held.after
            if claim.owner and name in KINDS[target["kind"]].owner_state:
                return KINDS[target["kind"]].owner_state[name]
        known, first = original(self.records, target, name)
        return first if known else otherwise

    def _later(self, target: dict, name: str | None = None) -> list[int]:
        """The changes in force after this one that touched the object (or the field)."""
        out = []
        for record in self.records:
            if record["seq"] <= self.seq:
                continue
            for decision in (record.get("replay") or {}).get("decisions", []):
                if key_of(canonical(decision["target"])) == key_of(target) and decision["take"] == "base" \
                        and (name is None or decision.get("field") in (None, name)):
                    out.append(record["seq"])
            if record["seq"] not in self.kept or "undoes" in record or "replay" in record:
                continue
            for effect in record["effects"]:
                if key_of(canonical(effect["target"])) == key_of(target) and (
                    name is None or effect["change"] != "updated"
                    or (name in effect["fields"] and not effect["fields"][name].get("mark"))
                ):
                    out.append(record["seq"])
        return sorted(set(out))

    def _wanted_later(self, target: dict, name: str, element) -> bool:
        for record in self.records:
            if record["seq"] in self._later(target, name):
                for effect in record["effects"]:
                    if key_of(canonical(effect["target"])) == key_of(target) and name in effect.get("fields", {}):
                        moved = list_change(*sides(effect["fields"][name]))
                        if moved and element in moved[0] + moved[1]:
                            return True
        return False

    def _refuse(self, what: str, later: list[int]) -> None:
        why = f"changed later by {', '.join(f'#{n}' for n in later)}; undo that first" if later else (
            "and no recorded change did that: it was edited outside the ledger"
        )
        self.editor.problems.append(f"{what} -- {why}")


def ops_of(effect: dict) -> list[dict]:
    """The operations that would have this effect."""
    target = effect["target"]
    if effect["change"] == "added":
        return [{"op": "add", "target": target, "item": effect["item"]}]
    if effect["change"] == "removed":
        return [{"op": "remove", "target": target}]
    out = []
    for name, change in effect["fields"].items():
        op = {"op": "update", "target": target, "field": name}
        before, after = sides(change)
        moved = list_change(before, after)
        if after is ABSENT:
            out.append({**op, "unset": True})
        elif moved is None:
            out.append({**op, "value": after})
        else:
            out.append({**op, **({"add": moved[0]} if moved[0] else {}), **({"remove": moved[1]} if moved[1] else {})})
    return out


def _short(value, limit: int = 120) -> str:
    if value is ABSENT:
        return "nothing"
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def short(value, limit: int = 120) -> str:
    return _short(value, limit)
