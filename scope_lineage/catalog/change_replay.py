"""Putting the recorded changes back onto a catalog that was merged again from drafts.

The changes in force are folded into one net claim per object (``changes.fold``) and each
claim is compared with what the new catalog says -- a three-way comparison, because the
claim also knows every value the change went over:

- the catalog says what the claim says: nothing to do, the drafts caught up;
- it says one of the values the change went over: the change is put back;
- it says something else: a conflict. Conflicts are listed, all of them, and nothing is
  written until someone decides each one (``take`` the ledger or the base); the decision is
  recorded, so the same difference is not asked about again.

Lists are compared element by element and never conflict. A removed object that was drafted
again is taken out again. Everything here depends only on the catalog and the ledger, so a
second replay finds nothing to do.

Merges and moves come first, each carried out again on the new catalog (``_carry_again``),
so that the claims, which speak in the new ids, meet it in those ids. ``start`` -- the change the starting catalog already
contained -- decides no outcome, only the words: putting such a change back means the new
drafts had undone it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .change_redirects import carry_out, plan
from .change_targets import (
    ABSENT,
    KINDS,
    TargetProblem,
    Tree,
    canonical,
    comparable,
    key_of,
    label,
    parent_target,
    shown_target,
)
from .changes import (
    Claim,
    Editor,
    FieldClaim,
    Report,
    among,
    effective,
    finish,
    fold,
    list_change,
    lookalikes,
    ops_of,
    short,
)
from .model import Catalog


@dataclass
class Conflict:
    """One thing the ledger and the new catalog disagree on; ``name`` is what a decision names."""

    target: dict
    field: str | None
    base: object
    message: str
    ledger_possible: bool = True

    @property
    def name(self) -> str:
        return label(self.target) + (f"@{self.field}" if self.field else "")


@dataclass
class ReplayReport(Report):
    conflicts: list[Conflict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    applied: list[str] = field(default_factory=list)  # the new catalog did not have it
    restored: list[str] = field(default_factory=list)  # the start had it, the new drafts undid it
    kept_out: list[str] = field(default_factory=list)  # removed, drafted again, removed again
    suspects: list[str] = field(default_factory=list)  # removed, and something alike is back
    drifted: list[str] = field(default_factory=list)  # confirmed, and drafted differently elsewhere
    redirected: list[str] = field(default_factory=list)  # merged or moved, and drafted again under the old id
    stages: list[dict] = field(default_factory=list)  # what each merge or move did to the new catalog
    held: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems and not self.conflicts


def replay(
    catalog: Catalog, records: list[dict], start: int,
    take_ledger: list[str] | None = None, take_base: list[str] | None = None,
) -> tuple[Tree, ReplayReport]:
    """Put the changes in force onto ``catalog`` in memory; the report says whether it may stand."""
    editor = Editor(Tree(catalog))
    return editor.tree, _Replay(editor, records, start, take_ledger or [], take_base or []).run()


class _Replay:
    def __init__(self, editor: Editor, records, start, take_ledger, take_base) -> None:
        self.editor, self.tree, self.start, self.records = editor, editor.tree, start, records
        self.kept = effective(records)
        self.gives_up = {
            record["seq"]: redirect["from"]
            for record in records if record["seq"] in self.kept
            for redirect in record.get("redirects", []) if redirect["from"] in take_base
        }
        self.kept -= set(self.gives_up)
        self.claims = fold(records, self.kept)
        self.report = ReplayReport()
        self.wanted = {**{name: "ledger" for name in take_ledger}, **{name: "base" for name in take_base}}
        self.twice = sorted(set(take_ledger) & set(take_base))
        self.used: set[str] = set()
        self.brought: set[tuple] = set()  # added objects put back before something was merged into them
        self.ended: set[tuple] = set()  # objects whose claims a decision for the base ended

    def run(self) -> ReplayReport:
        removals = [c for c in self.claims.values() if c.state == "removed"]
        for claim in removals:
            self._suspect(claim)  # before anything is put back: what the drafts themselves say
        for name in sorted(set(self.gives_up.values())):
            self.used.add(name)
            target = next(shown_target(canonical({"kind": r["kind"], "id": name}))
                          for record in self.records for r in record.get("redirects", []) if r["from"] == name)
            self.report.decisions.append({"target": target, "take": "base"})
        for record in self.records:
            if record["seq"] in self.kept and record.get("redirects"):
                self._carry_again(record)
        self._removals_still_needed(removals)
        for claim in self.claims.values():
            if self._ended(claim.target) or key_of(claim.target) in self.brought:
                continue
            if claim.state == "removed":
                self._keep_out(claim)
            elif claim.state == "added":
                self._keep_in(claim)
            else:
                self._keep_changed(claim)
        report = self.report
        report.problems += [f"{name}: decided both ways" for name in self.twice]
        report.problems += [
            f"{name}: nothing to decide there; name a conflict as it is listed"
            for name in self.wanted if name not in self.used
        ]
        if report.ok:
            done = finish(self.editor, [])
            report.effects, report.problems, report.referrers = done.effects, done.problems, done.referrers
            names = [r["from"] for record in self.records if record["seq"] in self.kept for r in record.get("redirects", [])]
            if report.problems and report.redirected:
                report.problems.append(
                    "if a merge or move no longer fits the new drafts, --take-base with its old id gives it up: "
                    + ", ".join(dict.fromkeys(names)))
            report.ops = [op for effect in report.effects for op in ops_of(effect)]
            touched = {key_of(canonical(effect["target"])) for effect in report.effects}
            report.held = sum(1 for key in self.claims if key not in touched)
        return report

    # --- decisions ------------------------------------------------------------------------

    def _ended(self, target: dict) -> bool:
        up: dict | None = target
        while up is not None:
            if key_of(up) in self.ended:
                return True
            up = parent_target(up)
        return False

    def _settled(self, conflict: Conflict) -> str | None:
        """The decision on a conflict, recorded; a conflict nobody decided is listed."""
        take = self.wanted.get(conflict.name)
        if take is not None:
            self.used.add(conflict.name)
            if take == "ledger" and not conflict.ledger_possible:
                self.report.problems.append(
                    f"{conflict.name}: the ledger's side cannot be taken here: {conflict.message}")
                return None
            decision = {"target": shown_target(conflict.target), "take": take}
            if conflict.field:
                decision["field"] = conflict.field
            if conflict.base is not ABSENT:
                decision["base"] = conflict.base
            self.report.decisions.append(decision)
            if take == "base" and not conflict.field:
                self.ended.add(key_of(conflict.target))
            return take
        self.report.conflicts.append(conflict)
        return None

    # --- merges and moves -----------------------------------------------------------------

    def _carry_again(self, record: dict) -> None:
        stage = Editor(self.tree, above=self.editor)
        for redirect in record["redirects"]:
            source = canonical({"kind": redirect["kind"], "id": redirect["from"]})
            if self.tree.find(source) is None:
                continue  # the drafts caught up
            children = {child.target["id"] for child in self.tree.children(source)}
            for child in list(self.tree.children(source)):
                claim = self.claims.get(key_of(child.target))
                if claim is not None and claim.state == "removed":
                    self._keep_out(claim)
                    children.discard(child.target["id"])
            chosen = {old: new for old, new in redirect["ids"].items() if old in children}
            for new in [redirect["to"], *chosen.values()]:
                self._bring_in(canonical({"kind": "attribute" if new.startswith("attr:") else source["kind"], "id": new}))
            planned = plan(self.tree, redirect["op"], source, redirect["to"], chosen)
            up = parent_target(planned.to)
            if up is not None and self.tree.find(up) is None:
                self._settled(Conflict(
                    source, None, ABSENT, f"was moved to {up['kind']} {label(up)}, which the merged catalog does not have",
                    ledger_possible=False,
                ))
                continue
            loops = [target for target in planned.loops if not self._taken_out(target)]
            if (planned.clashes or loops) and not self._stands(source, planned, loops):
                continue
            carry_out(stage, planned)
            with stage.carrying():
                for target in loops:
                    if self.tree.find(target) is not None:
                        stage.remove(target)
            self.report.redirected.append(f"{redirect['from']} -> {redirect['to']}")
        effects = stage.effects()
        if effects:
            self.report.stages.append({"change": record["seq"], "effects": effects})

    def _bring_in(self, target: dict) -> None:
        """An object a change added stands before another is merged into it."""
        claim = self.claims.get(key_of(target))
        up = parent_target(target)
        if claim is not None and claim.state == "added" and key_of(target) not in self.brought \
                and (up is None or self.tree.find(up) is not None):
            self.brought.add(key_of(target))
            self._keep_in(claim)

    def _taken_out(self, target: dict) -> bool:
        claim = self.claims.get(key_of(target))
        return claim is not None and (claim.state == "removed" or bool({"from", "to"} & set(claim.fields)))

    def _stands(self, source: dict, planned, loops: list[dict]) -> bool:
        """Whether a merge stands although the new drafts gave it something nobody decided."""
        new = sorted([*[old for old, _new in planned.clashes], *[label(target) for target in loops]])
        for record in self.records:
            for decision in (record.get("replay") or {}).get("decisions", []):
                if decision["take"] == "ledger" and "field" not in decision \
                        and key_of(canonical(decision["target"])) == key_of(source) \
                        and set(new) <= set(decision.get("base") or []):
                    return True
        said = [f"{old} would become {there}, which is there already" for old, there in planned.clashes]
        said += [f"{label(target)} would run from {planned.to['id']} to itself" for target in loops]
        return self._settled(Conflict(
            source, None, new,
            f"was {'merged into' if planned.op == 'merge' else 'moved to'} {planned.to['id']}, and in the new drafts "
            f"{'; '.join(said)}. The ledger's side makes the attributes one and drops the relations; "
            "the base's side gives the whole change up",
        )) == "ledger"

    # --- one claim -----------------------------------------------------------------------

    def _removals_still_needed(self, removals: list[Claim]) -> None:
        """Who in the new catalog -- once every other change is back -- needs a removed object."""
        present = [(c.target, found.obj) for c in removals if (found := self.tree.find(c.target))]
        by_id = {target.get("id") or label(target): target for target, _obj in present}
        holders: dict[str, list[str]] = {}
        for reference in self.tree.referrers(present):
            if reference.needs and not self._given_up(reference):
                holders.setdefault(reference.to, []).append(f"{label(reference.holder)} ({reference.field})")
        for name, users in holders.items():
            target = by_id.get(name)
            if target is None:  # a relation derived from a removed event: name the event
                target = next(t for t, _o in present if str(t.get("id", "")).split(":")[-1] == name.split(":")[-1].split(".")[0])
            self._settled(Conflict(
                target, None, ABSENT,
                f"was removed, and the merged catalog needs it again: {', '.join(users)}", ledger_possible=False,
            ))

    def _given_up(self, reference) -> bool:
        """The ledger itself takes this reference away again (its field, or its whole object)."""
        claim = self.claims.get(key_of(reference.holder))
        if claim is None:
            return False
        name = reference.field.split(".")[0].split("[")[0]
        held = claim.fields.get(name)
        if claim.state == "removed" or held is None:
            return claim.state is not None
        if held.elements is not None:
            return any(not wanted for _element, wanted in held.elements.values())
        return True

    def _note(self, claim: Claim) -> None:
        into = self.report.restored if claim.last <= self.start else self.report.applied
        into.append(label(claim.target))

    def _keep_out(self, claim: Claim) -> None:
        if self.tree.find(claim.target) is not None:
            self.editor.remove(claim.target)
            self.report.kept_out.append(label(claim.target))

    def _keep_in(self, claim: Claim) -> None:
        found = self.tree.find(claim.target)
        if found is None:
            up = parent_target(claim.target)
            if up is not None and self.tree.find(up) is None:
                self._settled(Conflict(
                    claim.target, None, ABSENT,
                    f"was added to {up['kind']} {label(up)}, which the merged catalog does not have",
                    ledger_possible=False,
                ))
                return
            self.editor.touch(claim.target)
            self.tree.add(claim.target, claim.item, None, claim.file)
            self._note(claim)
            return
        kind = KINDS[claim.target["kind"]]
        said, now = comparable(kind, claim.item), comparable(kind, found.obj)
        noted = False
        for name in [*said, *[n for n in now if n not in said]]:
            wanted, current = said.get(name, ABSENT), now.get(name, ABSENT)
            if wanted == current or self._same_elements(wanted, current):
                continue
            noted |= self._field(claim, name, FieldClaim(wanted, claim.seen.get(name, [])), current)
        self._owner_state(claim)
        if noted:
            self._note(claim)

    @staticmethod
    def _same_elements(one, other) -> bool:
        return isinstance(one, list) and isinstance(other, list) and list_change(one, other) is None \
            and len(one) == len(other)

    def _keep_changed(self, claim: Claim) -> None:
        found = self.tree.find(claim.target)
        if found is None:
            self._settled(Conflict(
                claim.target, None, ABSENT,
                "was changed, and the merged catalog no longer has it; if it should be there, add it by a change",
                ledger_possible=False,
            ))
            return
        noted = False
        for name, held in claim.fields.items():
            current = found.obj.get(name, ABSENT)
            if held.elements is None:
                noted |= self._field(claim, name, held, current)
                continue
            value = _with_elements(current, held.elements)
            if value is None:
                noted |= self._field(claim, name, FieldClaim(ABSENT, []), current)
            elif value != current:
                self.editor.set(claim.target, name, value)
                noted = True
        self._owner_state(claim)
        if noted:
            self._note(claim)
        self._drift(claim)

    def _field(self, claim: Claim, name: str, held: FieldClaim, current) -> bool:
        """Bring one field to the claim's value; whether that changed it."""
        if current == held.after or (current is ABSENT and held.after is ABSENT):
            return False
        # A status is a decision about the object, not something drafts can say differently.
        if name not in KINDS[claim.target["kind"]].owner_state and not among(current, held.seen):
            conflict = Conflict(
                claim.target, name, current,
                f"the merged catalog says {short(current)}; the change recorded {short(held.after)}"
                + (f" over {' / '.join(short(v) for v in held.seen)}" if held.seen else ""),
            )
            if self._settled(conflict) != "ledger":
                return False
        self.editor.set(claim.target, name, held.after)
        self.editor.explicit.add((key_of(claim.target), name))
        return True

    def _owner_state(self, claim: Claim) -> None:
        found = self.tree.find(claim.target)
        if not claim.owner or found is None:
            return
        for name, value in KINDS[claim.target["kind"]].owner_state.items():
            if claim.state == "added":
                value = claim.item.get(name, ABSENT)
            if name not in claim.fields and found.obj.get(name, ABSENT) != value:
                self.editor.set(claim.target, name, value)

    # --- what a person should look at -----------------------------------------------------

    def _drift(self, claim: Claim) -> None:
        found = self.tree.find(claim.target)
        if claim.snapshot is None or found is None:
            return
        kind = KINDS[claim.target["kind"]]
        then, now = comparable(kind, claim.snapshot), comparable(kind, found.obj)
        differ = sorted(n for n in {*then, *now} if n not in claim.fields and then.get(n, ABSENT) != now.get(n, ABSENT))
        if differ:
            self.report.drifted.append(f"{label(claim.target)}: {', '.join(differ)}")

    def _suspect(self, claim: Claim) -> None:
        known = {*claim.traces.get("alike", []), *(label(c.target) for c in self.claims.values())}
        named = {
            label(found.target): "says the same"
            for found in lookalikes(self.tree, claim.target, claim.item)
        }
        columns = claim.traces.get("bound") or {}
        for found in self.tree.all():
            column = label(found.target)
            ref = found.obj.get("ref")
            if found.target["kind"] == "binding" and column in columns and ref not in (columns[column], claim.target.get("id")):
                if ref and str(ref).split(":")[0] == str(claim.target.get("id")).split(":")[0]:
                    named[str(ref)] = f"is bound to {column}"
        for name, why in named.items():
            if name not in known:
                self.report.suspects.append(f"{label(claim.target)} was removed; {name} {why}")


def _with_elements(current, elements: dict):
    """The list with the wanted elements in and the unwanted out; None when it is no list."""
    if current is not ABSENT and not isinstance(current, list):
        return None
    items = [] if current is ABSENT else list(current)
    items = [e for e in items if not any(e == other for other, wanted in elements.values() if not wanted)]
    items += [e for e, wanted in elements.values() if wanted and e not in items]
    return items or ABSENT


__all__ = ["Conflict", "ReplayReport", "TargetProblem", "replay"]
