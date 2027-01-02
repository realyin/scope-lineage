# Recorded catalog changes (`catalog-changes/1`)

`catalog changes` edits the merged [ontology catalog](ontology-catalog.md) of a run directory through a ledger. Every change says who asked for it, when, why and on what basis, keeps the values it replaced, can be taken back, and can be put back after the catalog was merged again from its drafts. Editing the files by hand leaves none of that, and the next merge drops the edit.

## Commands

```bash
scope-lineage catalog changes preview RUN change.json
scope-lineage catalog changes apply RUN change.json
scope-lineage catalog changes log RUN concept:loan
scope-lineage catalog changes undo RUN 1 --by demo-owner --reason "Withdrawn" --basis owner
scope-lineage catalog changes replay RUN --by demo-editor
```

| Command | What it does |
|---|---|
| `preview` | Says what a change would do and who refers to what it touches. Writes nothing. |
| `apply` | Applies the change and records it. The result must pass `catalog validate`; otherwise nothing is written. |
| `log` | Lists the changes, or those of one object (an id, `db.table`, `db.table.column` or a term). |
| `undo` | Takes one change back by appending a further change. An undo can itself be undone. |
| `replay` | Puts the recorded changes back after `merged/` was merged again. |

All of them take `--json`; `undo` and `replay` take `--preview`. Exit codes: `0` done; `1` refused or in conflict, nothing written; `2` the catalog or the ledger cannot be read or written, or another command holds it.

## Files

```text
RUN/
  merged/                  the catalog; replaced as a whole by every change
    .changes-applied       which change it contains
  changes/
    0001-change.json       one file per change; never rewritten
    0002-undo.json
    0003-replay.json
```

Copy `changes/` along with `merged/` when a new round starts from an old catalog. The hidden file travels with the directory, so a change it already contains is not applied twice. A directory merged again does not have the file, and `apply` and `undo` then refuse until `replay` has run.

A change is prepared beside the ledger and put in place by renames. If the process stops halfway, the next command finishes it or drops it: the catalog is never half of a change.

## Writing a change

```json
{
  "doc_format": "catalog-changes/1",
  "by": "demo-owner",
  "reason": "The owner answered: a loan is applied for through one channel.",
  "basis": "owner",
  "ops": [
    {
      "op": "add",
      "target": {"kind": "relation", "id": "rel:loan_lent_through_channel"},
      "item": {
        "id": "rel:loan_lent_through_channel",
        "kind": "association",
        "from": "concept:loan",
        "to": "concept:channel",
        "name": "is lent through",
        "cardinality": {"from": "0..*", "to": "0..1"}
      }
    },
    {"op": "update", "target": {"kind": "concept", "id": "concept:loan"}, "field": "synonyms", "add": ["credit"]}
  ]
}
```

`basis` is `owner` (the person responsible said so: the objects become `status: confirmed`, `source: owner`) or `material` (`evidence` names the documents or tables; the objects stay drafts, and what the owner confirmed cannot be touched).

With `material`, a binding may be given `repeats_over: []` ("looked, and no number stands on several rows") only where something shows what makes one row of the table, or the whole change is refused: the platform measured the grain columns unique, or, with no measurement, the SQL proves the grain (`grain.source: proven`). Measurements are read from `--table-profiles DIR`, by default from `RUN/inputs/profiles` when it is there; `preview` and `apply` both take it. Naming the columns a number repeats over (`repeats_over: [term_no]`) needs no such proof.

| Operation | Fields |
|---|---|
| `add` | `item`: the whole object, as its catalog file holds it |
| `update` | `field`, and one of `value`, `"unset": true`, or `add` / `remove` for the elements of a list |
| `remove` | none; refused while something still refers to the object, unless the same change deals with the reference |
| `merge` | `into`: the id of the object that stays and stands for both; for a concept also `attributes` |
| `move` | `to`: the object's new id; for a concept also `attributes` |

| `kind` | Addressed by |
|---|---|
| `domain`, `identifier`, `code_set`, `concept`, `attribute`, `relation`, `constraint`, `metric` | `id` |
| `code_value` | `code_set`, `value` |
| `term` | `term`, `refers_to` |
| `table` | `table` |
| `report` | `table` |
| `binding` | `table`, `column` |

### Merging and moving

`merge` makes two objects one, and `move` gives one object another id, such as an attribute that belongs to another concept. Everything that referred to the old id refers to the new one, and a concept takes its attributes along.

```json
{
  "doc_format": "catalog-changes/1",
  "by": "demo-owner",
  "reason": "An instalment loan is a loan with a number of terms, not a thing of its own.",
  "basis": "owner",
  "ops": [
    {
      "op": "merge",
      "target": {"kind": "concept", "id": "concept:installment_loan"},
      "into": "concept:loan",
      "attributes": {"attr:installment_loan.term_count": "attr:loan.term_count"}
    },
    {"op": "remove", "target": {"kind": "relation", "id": "rel:installment_loan_is_a_loan"}}
  ]
}
```

- `attributes` says which id an attribute goes to; the others keep their name under the new concept. When both concepts have an attribute of one name the change is refused until `attributes` decides: the other's id if they are the same thing, a new id if not.
- The object that stays is not rewritten. A merged concept's name and synonyms become synonyms of it; what else differed is listed under `look at`.
- A relation between the two is refused until the same change removes it, since it would run from the concept to itself.
- Only the object the operation is about is confirmed by `basis: owner`, not the ones that referred to it. With `material`, neither side nor anything that refers to them may be confirmed.
- Text that names the old id is listed, not changed.
- Every kind addressed by `id` can be merged and moved, except `code_set`.

## Undo

An undo is refused, and the later changes are listed, when one of them touched the same field; elements of a list are taken back one by one, so other elements added since stay. What the owner said can only be taken back on the owner's word.

Undoing a merge brings the old object back, and the references the merge took from it. It is refused while a later change uses an id the merge brought in.

## Replay

Several changes to one field count as one: the value they ended on.

| The newly merged catalog says | Replay |
|---|---|
| what the change says | leaves it: the drafts caught up |
| a value the change went over | puts the change back |
| something else | lists a conflict; nothing is written until each one is decided |
| a removed object again | removes it again, and lists look-alikes under another id |

Decide a conflict by its name, for the ledger (`--take-ledger`) or for the new drafts (`--take-base`); the decision is recorded and not asked again:

```bash
scope-lineage catalog changes replay RUN --by demo-owner --reason "The new wording is right" --take-base "concept:loan@name"
```

A merge or move is carried out again on the new drafts, so references only they contain follow too. If they give both concepts an attribute of one name that nobody decided about, or a new relation between the two, that is a conflict under the old id: `--take-ledger` makes the attributes one and drops the relation, `--take-base` gives the whole change up.

Replaying twice changes nothing the second time.
