English | [中文](../zh-CN/ontology-catalog.md)

# Ontology catalog (`catalog-yaml/1`) and `ontology-json/3`

The ontology catalog is a directory of YAML (or JSON) files that a person maintains. It
says what the business is about **before** it says which tables hold it: domains,
entities, events and roles, their identifiers, attributes and states, the relations and
constraints between them, the words people use for them — and then, in a separate mapping
layer, which table represents which concept and what each column binds to.

**The catalog is the new, concept-first source of truth for the ontology.** Generators
(lineage, table cards, an LLM) may propose changes to it; they do not own it.
`scope-lineage catalog validate` checks a catalog, `scope-lineage catalog build`
normalises it into one machine-readable `ontology-json/3` document (optionally with the
evidence a lineage corpus and its table cards show), `scope-lineage catalog render` turns
that document into one page per concept and `scope-lineage catalog query` answers one
question from it; `catalog digest` and `catalog merge` help draft a catalog from table
semantics (see [Drafting](#drafting-catalog-digest-and-catalog-merge)).

> **Transition.** This catalog, drafted from table semantics, is the business ontology. The
> existing [`scope-lineage ontology`](ontology-doc.md) command, which folds a lineage corpus
> bottom-up by shared key stems into `ontology-json/2` **key-fold candidates**, is a
> structural scan and drafting evidence, not the business ontology; it stays for **one
> more release** and keeps working unchanged. The catalog does not read it and it does not
> read the catalog. Lineage and table-card evidence is attached with `catalog build
> --lineage/--tables`; the value dictionary is not read yet.

A complete synthetic catalog — a fictional consumer-lending shop — lives in
[`examples/catalog-demo/`](../../examples/catalog-demo/); every example below is taken
from it.

## Layout

```text
catalog/
  catalog.yaml          # manifest: doc_format, name, description (required)
  domains.yaml          # domains: [...]
  identifiers.yaml      # identifiers: [...]
  code_sets.yaml        # code_sets: [...]
  concepts/*.yaml       # concepts: [...]   entities, events, roles; one file per domain is usual
  relations.yaml        # relations: [...]
  constraints.yaml      # constraints: [...]
  metrics.yaml          # metrics: [...]
  terms.yaml            # terms: [...]
  mapping/*.yaml        # representations: [...]   one file per domain is usual
  reports/*.yaml        # reports: [...]   summary tables mixing members, totals and special rows
  observations.json     # observations: [...]   written by `catalog probes record` only
```

- Any file may be `.yaml`, `.yml` or `.json`, and the formats may be mixed. Reading YAML
  needs the optional dependency PyYAML: `pip install 'scope-lineage[catalog]'`. A catalog
  written entirely in JSON needs nothing extra.
- Only `catalog.yaml` (or `catalog.yml` / `catalog.json`) is required. A missing file is an
  empty list. Files of the same kind are concatenated; where an object is written does not
  change the build.
- A file the layout does not name (a misspelt `domain.yaml`, a note in `concepts/`) is
  reported as an `unknown_file` warning rather than silently skipped.

```yaml
doc_format: catalog-yaml/1
name: demo-lending
description: A fictional consumer-lending shop.
```

## Common fields

Every object carries these fields in addition to its own.

| Field | Values | Default | Meaning |
| --- | --- | --- | --- |
| `id` | `<prefix>:<slug>`; lower-case letters, digits, `_` and `.` | — (required; terms and representations have none) | globally unique; the prefix must match the object type |
| `status` | `drafted` / `confirmed` / `deprecated` | `drafted` | only `confirmed` has been signed off by an owner |
| `source` | `owner` / `comment` / `task` / `sql` / `llm` / `mixed` | none | where the statement came from |
| `evidence` | list of strings: a table, `table.column`, a lineage id, a task name | `[]` | pointers a reviewer can follow |
| `notes` | text | — | free text |

Attributes inherit `status` and `source` from their concept, bindings from their
representation, unless they set their own.

A deprecated concept, attribute or metric may carry `replaced_by`: the id of the object of the same kind to use
instead. An object that is not deprecated may not, and it must not lead round in a circle (`replaced_by`). Search no
longer offers deprecated objects as candidates; an id still finds one, and points on to the last of what replaces it.

## The elements

### Domain

A business area that groups related concepts. `id: domain:<slug>`, `name`, `description`.

```yaml
domains:
  - id: domain:lending
    name: 贷款
    description: Loans from disbursement to settlement.
    status: confirmed
    source: owner
```

### Identifier

A business number that uniquely identifies one entity or event **within a scope**.

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | `id:<slug>` |
| `name` | yes | business name |
| `identifies` | yes | the entity or event it identifies |
| `scope` | yes | `global`, or `{per?: [<concept id>, ...], by?: [{column, table?}]}` (at least one): `per`, unique only within each combination of those concepts; `by`, unique only within each value of these physical columns (a discriminator that is no business concept, such as a source system or an environment; the shape of `spellings`) |
| `arises_when` | no | the condition under which the identifier exists: text, or `{condition, state: <concept id>#<state value>}` |
| `spellings` | no | physical spellings: `[{column, table?, codes_unconfirmed?}]`; no `table` means "this column name, wherever it appears"; `codes_unconfirmed: true` means it is taken for this identifier for now, while nobody has confirmed that it is written in the same codes as the other columns |
| `maps_to` | no | correspondences: `[{identifier, cardinality, via?: [table]}]`, cardinality `one_to_one` / `one_to_many` / `many_to_one` / `many_to_many` |
| `format` | no | what a value looks like |

```yaml
identifiers:
  - id: id:verified_customer_no
    name: 认证客户号
    identifies: concept:customer
    scope: global
    arises_when:
      condition: assigned when the customer passes identity verification
      state: concept:customer#verified
    spellings:
      - column: verified_customer_no
  - id: id:app_account_id
    name: 应用账户号
    identifies: concept:app_account
    scope:
      per: [concept:channel]
```

### Code set

A finite set of values and their business meanings, shareable by several attributes.
`id: code:<slug>`, `name`, `values: [{value, meaning, key?, retired?, unconfirmed?}]`,
`definition?`. A value is text or an integer; `0` and `"0"` are the same code. `key` (text or an
integer) is the surrogate key an inline dictionary pairs with the code: a column storing keys
(`holds: [key]`) is translated through it and no longer warns `binding_key_without_key_column`;
pages and queries print 「值=含义（代理键 k）」. A value seen
in the data whose meaning nobody has confirmed carries `unconfirmed: true`, or leaves
`meaning` empty or starting 「待确认」 (followed by the catalog's guess); pages and queries
print it as 「值（含义待确认：guess）」 and `governance.md` lists the code sets holding one.

```yaml
code_sets:
  - id: code:loan_status
    name: 借据状态
    values:
      - {value: "1", meaning: normal}
      - {value: "2", meaning: overdue}
      - {value: "3", meaning: settled, retired: false}
      - {value: "9", meaning: 待确认，疑似核销}
      - {value: "0", meaning: "", unconfirmed: true}
```

`value_kind?` says what the values are: a `code` (the default) stands for a meaning somebody has to say; a `label` is a
name that says itself, so its `meaning` may stay empty and is not counted as unconfirmed. A value that differs from its
set says so with its own `kind`. When the labels name the instances of a concept, `members_of` names that concept. A
column people write freely (several spellings of one thing) gets no code set: write `free_text: true` on the attribute.

```yaml
code_sets:
  - id: code:branch_name
    name: 网点名称
    value_kind: label
    members_of: concept:branch
    values:
      - {value: 城东网点, meaning: ""}
      - {value: 城西网点, meaning: 原名河西网点}
```

When the values live in a code table (a dictionary table) and the catalog does not list
them, `lookup` says where to look them up -- one source per code set. `values` may then
be `[]`, and `empty_code_set` is not reported:

| Field | Required | Meaning |
| --- | --- | --- |
| `table` | yes | `db.table`; case does not matter, `build` writes it lower-case |
| `code_column` | yes | the column holding the code: what a translated column stores |
| `meaning_columns` | yes | `[{column, lang?}]`: the columns holding the meaning, one per language if there are several |
| `key_column` | no | the code table's surrogate key: a fact table may store it instead of the code |
| `filter` | no | `{column: literal}`: when one code table holds several code sets, the constant equality conditions that pick out this set's rows |
| `valid_from` / `valid_to` | no, both or neither | the columns bounding each row's validity window |

```yaml
code_sets:
  - id: code:waiver_reason
    name: 豁免原因
    values: []
    lookup:
      table: demo_dim.dim_code_dict
      code_column: code_val
      meaning_columns: [{column: code_desc, lang: zh}, {column: code_desc_en, lang: en}]
      key_column: dict_key
      filter: {code_type: WaiverReason}
      valid_from: valid_begin
      valid_to: valid_end
```

`lookup` says only "look the code up, by equality, in one table". An expression on the
code side (`substr(...)` before the lookup) and a two-step translation through a mapping
table (the code turned into another table's code first, then looked up) are out of its
scope: write them in the binding's `derivation`.

`lookup` names a **physical code table** (`db.table`) and nothing else. A dictionary defined
inline in SQL (a `VALUES` CTE, a `CASE` mapping, a literal list) is not a table: write its
codes as the code set's `values` and name the task that produces it in `evidence`; do not
give the CTE a name and use it as `lookup.table`. A lookup to a table that does not exist
would make `catalog query table` answer for a table that is not there.

### Concept: entity, event, role

`id: concept:<slug>`, `kind`, `name`, `definition`, `domain`, `synonyms?`, `attributes`,
plus the fields of its kind:

| Kind | What it is | Kind-specific fields |
| --- | --- | --- |
| `entity` | a thing with a stable identity that exists on its own and is referred to again and again | `identifiers` (list), `primary_identifier` (one of them), `states?` |
| `event` | something that happens at a point in time, has participants, and is never changed afterwards (only offset by a reversing event) | `identifiers?`, `occurred_at` (one of its own attributes), `participants: [{role_name, concept, cardinality: one/many}]` |
| `role` | what an entity is within one business context; it does not change the entity | `player` (an entity), `context` (a domain), `condition` (text) |

A missing `definition` is allowed but warned about. `role_name` is a slug
(`[a-z0-9_]+`) because it becomes part of an id (see the build).

```yaml
concepts:
  - id: concept:repayment
    kind: event
    name: 还款
    definition: A customer pays money back against one or more loans.
    domain: domain:lending
    identifiers: [id:repayment_txn_no]
    occurred_at: attr:repayment.repaid_at
    participants:
      - {role_name: payer, concept: concept:customer, cardinality: one}
      - {role_name: loan, concept: concept:loan, cardinality: many}
    attributes:
      - id: attr:repayment.repaid_at
        name: 还款时间
        definition: When the payment was received.
        category: time
        type: timestamp
  - id: concept:borrower
    kind: role
    name: 借款人
    domain: domain:lending
    player: concept:customer
    context: domain:lending
    condition: holds at least one loan whose status is not settled
```

### Attribute

One business property of a concept, written inside the concept. `id:
attr:<concept slug>.<slug>` (the concept slug must be the owning concept's), `name`,
`definition`, `category` (`descriptive` / `state` / `measure` / `time`), `type`, `unit?`,
`code_set?`, `free_text?` (`true`: people write it freely; not together with `code_set`), `derivation?` (how it is computed, in words), `additivity?` (`additive` — adds
up over every dimension / `semi_additive` — over some, not over time, like a balance /
`non_additive` — never, like a ratio or a rate), `synonyms?`, `contrasts?`.

The last two help a reader pick the right attribute while a business definition is still open. Write only what
the material supports, and nothing without a basis:

- `synonyms`: the attribute's other names, a list of texts shaped as a concept's `synonyms`. Only names the
  material really uses for it (a table's column comment, a dictionary, the business's own words); none may equal its
  own `name` or repeat another (case and width aside). A name for another scope, moment or rule is another quantity.
- `contrasts`: how it differs from a measure it is taken for, `[{with: attr:…, how: one sentence}]`. Only between
  measures; `with` is another existing measure attribute, each named once. One side is enough: the context pack shows it
  on both. `how` says what is counted differently (what is included, as of when, whose money), not "in other tables".

Neither has a status of its own: under an attribute whose `status` is `drafted` they are unconfirmed, and the text a
reader sees says so.

```yaml
      - id: attr:loan.principal
        name: 本金
        definition: 借出的钱。
        category: measure
        type: decimal(18,2)
        additivity: additive
        synonyms: [借款金额]
        contrasts:
          - {with: attr:loan.overdue_penalty, how: 只算借出的钱，不含逾期后另收的罚息}
```

An attribute's code sets are its own `code_set`; when it has none, they are the `code_sets`
of the columns bound to it (as `attribute` or `foreign_attribute`), each counted once, in
the order first seen. Every reader of "this attribute's codes" uses this one rule: the A4
「码值」 cell, `catalog query attribute`, the missing-codes gap and the attributes
`code_sets.md` lists under a code set. An attribute that writes a `code_set` keeps exactly
that one; its columns' other sets are not added to it.

### State

The stages of an entity's life cycle, moved by events. Written as the entity's `states`:
the `attribute` that holds the state (one of the entity's own), the `values`, and the
`transitions` — each an `event` moving the entity `from` one value `to` another.

A state attribute belongs to the object it describes, which need not be the table's concept. A
customer status beside the customer number of a loan table is the customer's attribute: the
column binds as `foreign_attribute`, and only then is it found from the customer. A row's own
state stays with the table's concept: whether one repayment succeeded belongs to the repayment
event. A value the material says was taken at the row's moment and never changes afterwards
(the customer's grade when applying) is a fact of the row; it stays there too, and its name
says the moment.

The `name` of a state value is its meaning; a code that already reads as a name is copied; one
nobody has explained yet is written `<code>（含义待确认）` ("meaning to be confirmed"), never
guessed.

```yaml
    states:
      attribute: attr:loan.loan_status
      values:
        - {value: normal, name: 正常}
        - {value: overdue, name: 逾期}
        - {value: settled, name: 结清}
      transitions:
        - {event: concept:repayment, from: overdue, to: normal}
        - {event: concept:fee_waiver, from: overdue, to: settled}
```

### Relation

A business link between two concepts. `id: rel:<slug>`, `kind`, `from`, `to`, `name` (a
verb), `inverse_name?`, `cardinality: {from, to}` with each end one of `"1"`, `"0..1"`,
`"0..*"`, `"1..*"` (quote `"1"` in YAML; a bare `1` is accepted too), `definition?`.
Each end counts *that* end per one instance of the other end: `customer holds app_account {from: "1", to: "0..*"}` reads one customer per account, any number of accounts per customer. The account table carries the customer id as a foreign identifier, so each account has one customer; written the other way round, `catalog validate` warns `relation_cardinality_reversed`.

| Kind | Meaning | Example |
| --- | --- | --- |
| `association` | two independent concepts linked by a verb | borrower owes loan |
| `composition` | one belongs to the other and does not exist without it | customer holds app account |
| `participation` | an entity or role takes part in an event | derived from event participants — do not write these |
| `generalization` | one is a kind of the other | installment loan is a kind of loan |
| `derivation` | one is derived from the other (metrics, later) | — |

Each end's cardinality is how many of that end relate to one of the other end: in
`customer holds app_account {from: "1", to: "0..*"}`, one account has one customer and a
customer has any number of accounts.

`name` and `inverse_name` are bare verb phrases, without the other end's concept: the pages
read a relation as "<name> <the other concept's name>" (拥有的 / 关联的 in a concept page's
overview) and the appendix as "<from> <name> <to>"; read from the target's side, it is
`inverse_name` and the source's name. A self relation (`from` and `to` the same concept) has
its concept at both ends, so with an `inverse_name` both directions are given: the overview
reads "<name> / <inverse_name> <concept name>", the appendix and `catalog query related`
read "<concept> <name> <concept> / <concept> <inverse_name> <concept>"; a self relation
without an `inverse_name` reads one way, with `name`. Borrower → loan takes
`name: 持有` ("holds") and `inverse_name: 持有人为` ("is held by"), which read 「持有 借据」 and 「持有人为 借款人」;
`name: 持有借据` ("holds a loan") reads 「持有借据 借据」.

### Constraint

A condition that must hold. `id: cons:<slug>`, `kind` (`unique` / `cardinality` /
`mandatory` / `value_domain` / `referential` / `temporal` / `state_transition` /
`derivation` / `business_rule`), `on` (a concept, attribute, relation or identifier),
`expression` (text), `strength` (`hard` / `soft`). Optional: `rules` — the table-semantics
rules the constraint carries, each `<db.table>#<rule id>` (`demo_dwd.t#r2`; the digest lists
every table's rules), and `predicate` — the condition as one column test `{column, op,
value}`, `op` one of `=` `!=` `<` `<=` `>` `>=` `in` `not_in` `is_null` `not_null` `like`
(`in` / `not_in` take a list, `is_null` / `not_null` no value). `column` is a column of every
table named in `rules`, so a reader can copy the test into a WHERE on that table. Leave
`predicate` out, and say in `expression` which column of which table is tested and which rows
it governs, when the column is only in a source table, is named differently from one table to
the next, or when the condition governs only some rows.

```yaml
constraints:
  - id: cons:loan_no_unique
    kind: unique
    on: id:loan_no
    expression: no two loans share a loan_no, whatever the channel
    strength: hard
  - id: cons:principal_positive
    kind: value_domain
    on: attr:loan.principal
    expression: principal > 0
    strength: hard
    rules: [demo_dwd.dwd_lending_loan_df#r1]
    predicate: {column: principal_amt, op: ">", value: 0}
```

### Metric

A number the business reads off a concept. `id: metric:<slug>`, `name`, `on` (the concept
counted or added up), `aggregation` (`sum` / `count` / `count_distinct` / `avg` / `min` /
`max` / `ratio` / `other`). Optional: `definition`, `measure` (the attribute aggregated),
`filter` (which instances count, in words), `constraints` (the `cons:` ids that scope it),
`time_window` (in words), `dimensions` (what it may be broken down by: attributes of `on`,
or concepts linked to `on` -- an event's participants, the other end of a relation),
`additivity` (as on an attribute), `unit`, `variant_of`, and the common fields. `on` must be a concept,
`measure` an attribute, each dimension an attribute or a concept linked to `on`, each
constraint a constraint (`metric_on`, `metric_measure`, `metric_dimension`,
`metric_constraint`). An attribute used as `measure` or as a dimension must belong to `on` or
to a concept linked to `on`; a linked role counts with its player, whose attributes its
tables bind as their own.

A number with several definitions is several metrics: one whose formula, filter or factor differs from a base metric
says `variant_of: {metric, difference}`, with `difference` in one sentence. `metric` must be another metric, and
following it must not go round in a circle (`metric_variant`). `context` says under a variant how it differs from its
base, and under the base which variants there are.

```yaml
metrics:
  - id: metric:principal_outstanding
    name: 在贷本金
    on: concept:loan
    measure: attr:loan.principal
    aggregation: sum
    filter: loans not settled
    dimensions: [attr:loan.loan_status, concept:borrower]
    additivity: semi_additive
    unit: CNY
  - id: metric:principal_overdue
    name: 逾期本金
    on: concept:loan
    measure: attr:loan.principal
    aggregation: sum
    variant_of: {metric: metric:principal_outstanding, difference: only loans past due}
    additivity: semi_additive
    unit: CNY
```

### Term

A word people use, and what it refers to. `term`, `refers_to` (any id), `preferred`. Terms
have no id.

```yaml
terms:
  - {term: 借据, refers_to: concept:loan, preferred: true}
  - {term: 对客借据, refers_to: concept:loan, preferred: false}
```

### Representation and binding

The mapping layer, in the files under `mapping/` (`.yaml` or `.json`): which table carries which concept, in what role,
and what each column is. A representation is keyed by its `table` (`db.table`; one
representation per table).

| Field | Required | Meaning |
| --- | --- | --- |
| `table` | yes | `db.table`; case does not matter, `build` writes it lower-case |
| `concept` | yes | the concept it represents |
| `kind` | yes | `core` / `extension` (1:1 with the core) / `dependent` / `event_detail` / `state_history` / `identifier_map` / `role_view` / `summary` / `intermediate` |
| `grain` | yes | `{identifiers: [id], extra: [text], source: declared/inferred/proven}` |
| `time` | yes | `snapshot` / `incremental` / `zipper` / `unknown` |
| `inner_snapshot` | no | when one partition holds several copies: `{column, copies: many/unknown/one}` (below) |
| `scope` | no | which records the table holds, in words; `render` files each line under a kind of filter by keywords (see `scopes.md`) |
| `refresh` | no | update frequency |
| `table_status` | yes | `active` / `deprecated` |
| `replaced_by` | no | the table that replaces a deprecated one |
| `bindings` | yes | `[{column, to, ref?, via?, relation?, derivation?, time_role?, repeats_over?, code_map?, code_sets?, code_sets_by?, holds?, lang?}]` |

The optional `inner_snapshot` (`{column, copies}`) is for a table whose one physical partition itself holds several
copies: one `dt`, say, carries every record once per `week_date`, so a sum that pins only `dt` adds the copies up.
`column` tells the copies apart; `copies` says how many there are:

- `many`: several for sure, so hold the column to one value or group by it before adding up. The basis is a count that
  found the same record under different values (say which columns identify it), or most tasks reading the table pin the
  column to one value;
- `unknown`: there may be several and the material does not settle it; put the question in `notes` too. Several dates
  in one partition are not enough for `many`: an ordinary event date looks the same;
- `one`: the column looks like one of these, but the table keeps a single copy.

`column` must be bound in the same representation, must not be the partition itself, and another column must be bound
with `time_role: partition`; otherwise `validate` reports `inner_snapshot`. Leave the field out everywhere else.
When a table-semantics document has `refresh.inner_snapshot`, `catalog digest` prints an "Inner snapshot" line under Time:
copy it. `catalog_check.py --digest` reports one left out or changed as `inner_snapshot_not_carried`.

A source table (read only, no task in the corpus writes it; table semantics `kind: source`, `Source table` in the
digest) can have a representation too: `extension` or another kind when a written core table of the same concept
exists, `core` when none does; its `grain.source` is only `declared` / `inferred`; its `evidence` names the table or a
task that reads it.

A binding's optional `time_role` says what time the column carries: `valid_from` /
`valid_to` (the validity window of a zipper row), `partition`, `event_time`, `record_time`
(when the row was written) or `business_date` (the business day it counts for).

A binding's optional `repeats_over` says that this table stores one number several times: it lists columns of the table,
and rows that differ only in those columns store the same number, so adding them counts it again. A table of one row per
loan and term that carries the whole principal on every term has `repeats_over: [term_no]` on its principal: take one row
per group of the other grain columns, then add.

- absent: nobody looked, so it is not known;
- an empty list `[]`: somebody looked, and no two rows store one number. One nobody confirmed counts only where the
  table's grain can be relied on: measured unique, or, with no measurement, proven by the SQL (`grain.source: proven`).
  Elsewhere the pack says that nothing proves what makes a row, and `check-sql` reads it as absent, so it is not written
  there at all: `catalog changes apply` refuses it in a change whose basis is `material`, and `catalog_check.py` reports
  one a fragment brought as `empty_repeats_on_shared_grain`;
- written only on a column bound to a measure attribute (`attribute` / `foreign_attribute`); each column must be bound in
  the same table and be in its grain. Where the grain is not all written as columns only the first can be checked, and
  `validate` warns `repeats_over_grain_unknown`.

It does not overlap its neighbours: `additivity` says over which dimensions the quantity itself adds up, wherever it is
stored; `repeats_over` says how this table stores it, so one `additive` principal repeats in the table of terms and not in
the table of loans, and its `additivity` changes for neither. A full copy per partition is said by `time` and `time_role`,
several copies inside one partition by `inner_snapshot`; neither goes into `repeats_over`.

A binding's `to` says what the column is:

| `to` | `ref` | Meaning |
| --- | --- | --- |
| `attribute` | required | an attribute of the represented concept (a role view may also bind its player's) |
| `identifier` | required | an identifier of the represented concept (a role view may also bind its player's) |
| `foreign_identifier` | required | another concept's identifier — a relation, physically; or the represented concept's own identifier (another instance of the same concept), provided the catalog has a relation whose two ends are that concept; an optional `relation: rel:<id>` names the relation this column realises |
| `foreign_attribute` | required | an attribute of another concept X, repeated on this row (a wide table); `via` is required and names the column of this table bound as `foreign_identifier` to an identifier of X. It may also be the represented concept's own attribute, but only another record's of the same concept: the `via` column must be bound as `foreign_identifier` to an identifier of the concept the attribute belongs to (the self-referencing column of the row above); in a role view, a column holding the player's identifier carries the player's attributes this way, never the role's |
| `technical` | none | partition, load time, surrogate keys |
| `unmapped` | none | not decided yet (warned about) |

```yaml
representations:
  - table: demo_dwd.dwd_lending_loan_df
    concept: concept:loan
    kind: core
    grain:
      identifiers: [id:loan_no]
      source: proven
    time: snapshot
    table_status: active
    bindings:
      - {column: loan_no, to: identifier, ref: id:loan_no}
      - {column: customer_id, to: foreign_identifier, ref: id:customer_id}
      - {column: orig_loan_no, to: foreign_identifier, ref: id:loan_no}
      - column: loan_status
        to: attribute
        ref: attr:loan.loan_status
        code_map: {"1": normal, "2": overdue, "3": settled}
      - column: customer_gender_cd
        to: foreign_attribute
        ref: attr:customer.gender
        via: customer_id
      - {column: dt, to: technical}
```

`code_map` holds code meanings specific to this table; a meaning not confirmed yet starts
with 「待确认：」 ("to be confirmed:"), and pages show that prefix as written.

`code_sets` names the code sets this column's values relate to, in lookup order: look in
the first, and when the value is not there, in the next -- the fallback SQL writes as
`coalesce(g1.code_desc, g2.code_desc)`. Falling back in order is a fact about the
**column**, not about any one code set, so it is written on the binding, not in a code set.
It sits beside `code_map`, which holds meanings specific to this table, written into the
catalog. When the bound attribute has a `code_set`, that set should be in `code_sets`, or
a warning says so (`binding_code_sets_miss_attribute`):

```yaml
      - column: reason_cd
        to: attribute
        ref: attr:fee_waiver.reason
        code_sets: [code:waiver_reason, code:waiver_channel]
```

`code_sets_by` says how that list is read. `lookup`, the same as leaving it out, is the lookup
order above. `source` says each source or branch writing the column -- a UNION branch, or one
of several statements writing the table -- uses one of the code sets, its own: the order means
nothing, and a value is never looked up in a second set. Pages and queries then print
「按来源分别查 A、B」 (each source looks up its own of A, B) instead of 「先查 A，查不到查 B」; which
branch uses which set can be said in `derivation`. `code_sets_by` needs `code_sets`, and
`source` needs at least two (over one set both readings are the same); otherwise
`binding_code_sets_by` fails. `lookup` is not written out by `build`. It changes nothing else:
`binding_code_sets_miss_attribute` and `holds` read the list the same either way.

```yaml
      - column: reason_label           # branch 1: CASE over source A's codes; branch 2: over source B's
        to: attribute
        ref: attr:fee_waiver.reason
        code_sets: [code:waiver_reason, code:waiver_channel]
        code_sets_by: source
        holds: [meaning, code]
```

`holds` says what a value of the column is, of those code sets (its `code_sets`, or, when it
names none, the bound attribute's `code_set`): `code`, `meaning` or `key` (the code table's
`key_column`), listed by convention with the translated form first and the raw code last. Absent means `[code]`, which is how every column above reads; writing `[code]`
builds the same document. With more than one form, a value is one of them, whether a lookup
found nothing or one source of the table writes it one way and another source the other way
(whether the code sets themselves are looked up in order or one per source is `code_sets_by`);
which form each source writes is not structured -- write it in `derivation`. `lang` says which language a
stored meaning is in (only with `meaning`; for a code set with a `lookup`, one of its
`meaning_columns[].lang`). The order of `code_sets` and the order of `holds` are independent:
`code_sets: [A, B], holds: [key, code]` is "A's key, else B's, else the raw code".
A column written by several sources that store different forms (one branch the key, another the
raw code) writes `[key, code]` too; there the order of `holds` is only the convention, not an
order of precedence or a fallback, and which branch writes which form goes in `derivation`:

```yaml
      - column: reason_key             # branch 1: the dictionary's dict_key; branch 2: the raw code
        to: attribute
        ref: attr:fee_waiver.reason
        code_sets: [code:waiver_reason]
        holds: [key, code]
```

```yaml
      - column: reason_desc            # coalesce(d.code_desc, t.reason_cd)
        to: attribute
        ref: attr:fee_waiver.reason
        holds: [meaning, code]
        lang: zh
```

A code set's `value` is always the code -- the value its code table, or the SQL's inline
dictionary, is keyed by; an inline dictionary written as `values` (above) keeps the source code in
`value` and the translated label in `meaning` -- even when the columns store the translated meaning or the key: write
that on each such column with `holds`, and give each column its own `code_sets` in the order its
SQL looks them up (a meaning column, a key column and the code column each carry their own).
Edge cases:

- One column written by several sources -- UNION branches, or several statements writing the
  table -- each using its own source's code set: list them all in `code_sets` and write
  `code_sets_by: source`; pages and queries print 「按来源分别查 A、B」. Leave the key out only for a
  real fallback (a lookup in A, then B, on every row).
- One attribute split into per-source code sets: the attribute writes no `code_set`; each
  column writes its own source's set in `code_sets`, and the attribute's codes are all of them
  (the rule under Attribute). A column whose `holds` has `meaning` or `key` then needs its own
  `code_sets`, or it fails `binding_holds_code_set`.
- An attribute with no code set at all (no `code_set` of its own, no `code_sets` on any column bound
  to it; no dictionary is joined and the codes are unknown): a column storing the name with the record
  still writes `holds: [meaning]` (with `lang`), so it reads apart from the code column. Once any column
  gives the attribute a code set, this column must name its own `code_sets`; `key` always needs a code set.
- A CASE branch (such as ELSE) with no source code: invent no code; write the rule in `derivation`
  (and, if useful, the code set's `definition`).
- A code set listing only `values` has no key column: give each value its `key` (the surrogate key
  the inline dictionary pairs with that code) and a `holds: [key]` column is translated; without
  `key` the column warns `binding_key_without_key_column` (the catalog cannot translate that key),
  and `[key]` is still right.
- A column that looks a code table up only to translate a code is a code column: bind it as
  `attribute`. `code_sets` is also accepted on a `foreign_identifier` (its `holds` then needs
  `code_sets`); it shows in queries and `code_sets.md`, not on `identifiers.md`.
- A recode (`Y/N` → `1/0`, a code mapped to another set's code, a two-step mapping to a target code):
  the column stores the target set's code; no `holds`; write the mapping in `derivation`.

The demo's loan table has two columns the format could not express before.
`customer_gender_cd` is the customer's gender, repeated on the loan row next to the
customer number: it is bound as `foreign_attribute`, and `via: customer_id` says which
customer it describes. `orig_loan_no` is the loan a renewal renews — another instance of
the same concept: it is bound as `foreign_identifier` to the loan's own identifier, which
is allowed only because the catalog declares a relation from loan to loan:

```yaml
relations:
  - id: rel:loan_renews_loan
    kind: association
    from: concept:loan
    to: concept:loan
    name: renews
    inverse_name: is renewed by
    cardinality: {from: "0..1", to: "0..1"}
```

A concept may have several self relations (one level apart, two levels apart, …), each with
columns of its own. Then every self-referencing column names the one it realises with
`relation`; otherwise the pages, queries and JOIN evidence attribute it to every self relation
of the concept (and `self_reference_relation_unnamed` warns). With one self relation it may be
left out, and nothing changes:

```yaml
      - {column: orig_loan_no, to: foreign_identifier, ref: id:loan_no, relation: rel:loan_renews_loan}
```

`relation` may also go on a `foreign_identifier` holding another concept's identifier (to say
which of several relations between two concepts it is), including an event participant's
derived `rel:<event slug>.<role_name>`. It accepts only a relation with one end the table's
concept (for a role view, or its player) and the other the concept `ref` identifies (or a role
that concept plays); a self-referencing column accepts only a relation from its concept to itself.

### Report

Some summary tables hold, in one column, the members of a level, their totals, and special rows that count a member
again. Such rows are not instances of one thing, a representation cannot say so, and a plain sum counts twice. The files
under `reports/` register, by table: which rows may be added up, what the other rows repeat, which columns must be
pinned first, and which metric each measure column holds. What is registered is the rows that may be added, not the
totals: leaving out only the totals still adds a special row to the member it repeats.

| Field | Required | Meaning |
| --- | --- | --- |
| `table` | yes | `db.table`; registered once; it may have a representation too, or none |
| `name`, `definition` | no | what the report is called and what it is |
| `time` | yes | `{column, kind}`; `kind`: `snapshot` (each period a whole report, never added across periods) / `incremental` (that period's own figures) / `unknown` (`column` may be left out) |
| `refresh`, `table_status`, `replaced_by` | `table_status` only | as on a representation |
| `views` | yes | one entry for each way the table is laid out; with a single one, write it without `fix` |
| `views[].fix` | no | the columns to pin (or group by) before reading this view, with their values; every view fixes the same columns to different values |
| `views[].dimensions` | no | `[{column, concept?, ref?, relation?, level?, notes?}]`: the concept of the column, which attribute or identifier of it, the relation it belongs by, the level |
| `views[].additive_rows` | no | `[{name, column, values?, rest?, definition?, constraints?, rules?}]`: the rows of one group may be added up; `rest: true` puts every row the view does not name in the group (members that come and go) |
| `views[].other_rows` | no | `[{column, values, covers?, overlaps?, definition?, constraints?, rules?}]`: `covers` names the group it totals, `overlaps` the rows it repeats; `null` in `values` is the row where the column is NULL (a ROLLUP total) |
| `measures` | yes | `[{column, metric or unmapped, slice?, unit?, derivation?, rules?}]`: the metric the column holds, or why no metric is |
| `rules` | no | the table-semantics rules the whole report carries, each `<db.table>#<rule id>`; a rule for a few rows or one column goes on those rows or that column |

A filter that holds for a few rows only goes in those rows' `definition` / `constraints`, not in the metric; the rules it
carries go in `rules` there. A `slice` is
only ever a part of the metric (a shorter `period`, fewer `members: [{of, values}]`); another formula, filter or factor is
another metric (`variant_of`, above).

```yaml
reports:
  - table: demo_ads.ads_lending_weekly
    time: {column: week_dt, kind: snapshot}
    table_status: active
    views:
      - fix: {data_type: org}
        dimensions:
          - {column: org_name, level: 1}
        additive_rows:
          - {name: organisations, column: org_name, rest: true}
        other_rows:
          - {column: org_name, values: [Total], covers: organisations}
          - {column: org_name, values: [North (shared)], overlaps: [North, South]}
    measures:
      - {column: q1_principal, metric: metric:principal_outstanding, slice: {period: Q1 of this year}, unit: CNY}
      - {column: q1_rate, unmapped: a ratio the catalog defines no metric for}
```

Readers: `check-sql` checks the rows added up (below); `context` lists, under a metric, the report columns that already
hold it, and under a table the condition of the rows that add up. A table registered as
a report only, with no representation, is usable too: `search` finds it by its columns, the rows it names and the metrics
it holds (its kind is still `table`); `query table` / `query column` and `context` give its rows and measure columns
(`concept` is `null`, `kind` is `report`, and no join is worked out); `render` adds a page `reports.md`. The data probes
(`catalog probes`) check the named rows with `report_rows` and the totals `covers` states with `report_total`.

## Validation

```bash
scope-lineage catalog validate examples/catalog-demo
scope-lineage catalog validate examples/catalog-demo --json
```

Validation runs in two stages. **Structure**: every file against its JSON Schema (shipped
in the package as `scope_lineage/schemas/catalog-*.schema.json`, one per file kind; unknown
keys are errors, so a misspelt key cannot go unnoticed). **References and warnings** run
only once the structure is clean, because a broken file hides its objects and every
reference to them would otherwise be reported as missing.

Exit code: `0` valid (warnings allowed), `1` errors, `2` the catalog could not be read (no
directory, no manifest, YAML without PyYAML).

### Errors

| Rule | What is wrong |
| --- | --- |
| `parse_error` | the file is not valid YAML / JSON |
| `schema` | the file does not match its schema; the finding names the path, e.g. `concepts[0].kind` |
| `duplicate_id` | an id is declared twice (also: a declared relation id equals a derived participation id) |
| `id_prefix` | the prefix does not match the object type, or an attribute id is not under its concept's slug |
| `identifier_identifies` | `identifies` is not an entity or an event |
| `identifier_scope` | a `scope.per` entry is not a concept |
| `identifier_state` | `arises_when.state` names a concept without states, or a state it does not have |
| `identifier_maps_to` | a `maps_to` target is not an identifier |
| `concept_domain` | `domain` is not a domain |
| `concept_identifier` | an `identifiers` entry is not an identifier |
| `primary_identifier` | `primary_identifier` is not in the concept's `identifiers` |
| `role_player` | a role's `player` is not an entity |
| `role_context` | a role's `context` is not a domain |
| `event_participant` | a participant is not an entity or a role |
| `duplicate_role_name` | two participants of one event share a `role_name` |
| `event_occurred_at` | `occurred_at` is not one of the event's own attributes |
| `state_attribute` | `states.attribute` is not one of the entity's own attributes |
| `state_event` | a transition's `event` is not an event |
| `state_value` | a transition's `from` / `to` is not one of the state values |
| `attribute_code_set` | an attribute's `code_set` is not a code set |
| `duplicate_code_value` | a code set lists the same value twice |
| `code_set_members_of` | `members_of` names no concept, or the code set does not say `value_kind: label` |
| `attribute_free_text` | an attribute has both `free_text: true` and a `code_set` |
| `relation_endpoint` | a relation's `from` / `to` is not a concept |
| `constraint_on` | `on` is not a concept, attribute, relation or identifier |
| `metric_on` / `metric_measure` / `metric_dimension` / `metric_constraint` | a metric's `on` is not a concept, its `measure` not an attribute, a dimension neither an attribute nor a concept linked to `on`, a `constraints` entry not a constraint; an attribute used as `measure` or dimension belongs to neither `on` nor a concept linked to it (a linked role with its player) |
| `replaced_by` | an object that is not deprecated has `replaced_by`; what it names does not exist, is of another kind, or leads round in a circle |
| `metric_variant` | `variant_of` names no other metric, or goes round in a circle |
| `duplicate_report` / `report_reference` / `report_measure` / `report_views` / `report_rows` | a table is registered twice; a metric, concept, relation, attribute or constraint does not exist, or `ref` does not belong to the concept; a measure column is listed twice; the `views` fix different columns, or the same values; a value is both additive and in `other_rows`, `covers` names no group, `overlaps` no row of the view |
| `term_refers_to` | `refers_to` does not exist |
| `representation_concept` | the representation's `concept` is not a concept |
| `representation_grain` | a grain identifier is not an identifier |
| `attribute_synonyms` | an attribute's `synonyms` hold its own name, or one name twice |
| `attribute_contrasts` | `contrasts` on an attribute that is no measure, a `with` that is no existing measure attribute or is the attribute itself, or one named twice |
| `binding_repeats_over` | `repeats_over` on a column not bound to a measure attribute, or naming a column the table does not bind or that is not in its grain |
| `inner_snapshot` | the column of `inner_snapshot` is not bound, is the partition itself, or no column of the representation is bound as the partition |
| `duplicate_table` | a table is represented twice (table names ignore case) |
| `duplicate_column` | a column is bound twice in one representation |
| `binding_attribute` | the attribute is not the represented concept's (or, for a role view, its player's) |
| `binding_identifier` | the identifier is not the represented concept's (or, for a role view, its player's) |
| `binding_foreign_identifier` | `ref` is not an identifier at all (or does not exist) |
| `self_reference_without_relation` | the identifier is the represented concept's own, and no relation has that concept at both ends |
| `binding_relation` | a binding's `relation` is not a relation (or does not exist); its ends are not the table's concept and the concept `ref` identifies; or the column is self-referencing and the relation does not run from its concept to itself |
| `binding_foreign_attribute` | `ref` is not an attribute; or it is the represented concept's own (for a role view, or its player's) while the `via` column is not a `foreign_identifier` naming another record of the attribute's concept — this row's own attribute is bound as `attribute` |
| `binding_foreign_attribute_via` | `via` is not a column of this table, that column is not a `foreign_identifier`, or the identifier it holds does not identify the attribute's concept |
| `binding_code_set` | an entry of a binding's `code_sets` is not a code set |
| `binding_code_sets_by` | a binding has `code_sets_by` and no `code_sets`, or `code_sets_by: source` with fewer than two |
| `binding_holds_code_set` | a binding's `holds` has `meaning` or `key`, and it names no `code_sets` while the bound attribute has no `code_set` -- a meaning or a key of no code set. Not raised when `holds` has only `meaning` and the bound attribute has no code set at all by the rule under Attribute |
| `binding_lang` | a binding has `lang` and its `holds` has no `meaning` |

An identifier "is the concept's" when the concept lists it in `identifiers` or the
identifier `identifies` the concept. A subtype may therefore list its supertype's
identifier (the demo's installment loan lists `id:loan_no`).

### Warnings

| Rule | Meaning |
| --- | --- |
| `drafted_ratio` | how many objects are still `drafted` — nothing unconfirmed should be read as settled |
| `concept_without_definition` | a concept has no definition |
| `relation_without_name` | a relation has no verb |
| `empty_code_set` | a code set lists no values and has no `lookup` |
| `binding_code_sets_miss_attribute` | a binding lists `code_sets`, and the bound attribute's `code_set` is not among them |
| `binding_key_without_key_column` | a binding's `holds` has `key`, and none of its code sets has a `lookup` with a `key_column` or `values` carrying a `key` -- the catalog cannot translate that key |
| `binding_lang_unknown` | a binding's `lang` is not the language of any meaning column of its code sets' `lookup`s (code sets listing their values are not checked) |
| `unmapped_binding` | a column is bound `to: unmapped` |
| `report_column_unbound` | a report names a column the table's representation does not bind: probably misspelt, and a misspelt row column switches the row check off |
| `grain_identifier_unbound` | a representation's grain names an identifier that no column of the table binds (`identifier` or `foreign_identifier`); whose identifier it is is not checked, a summary table's grain may be another concept's |
| `self_reference_relation_unnamed` | a self-referencing column names no `relation` while its concept has two or more self relations — which one it realises cannot be told, so it is attributed to each |
| `relation_cardinality_reversed` | a relation's cardinality (association or composition, not a self relation) is exactly the reverse of the foreign identifiers that carry it: A's tables bind B's identifier and B's bind none of A's, so each A has one B, yet A's end says `1` / `0..1` and B's `0..*` / `1..*`. Bindings that name the relation with `relation` decide alone. A foreign identifier held only on the "one" side (a wide table's "latest such-and-such") warns too; read the definition |
| `fk_without_relation` | a column holds another concept's identifier (`foreign_identifier`, no `relation`), both concepts have tables, and no relation of any kind -- an event's participation included -- is one it could carry (a role's table binds its player's identifiers; an identifier names the roles its concept plays). One warning per pair of concepts, listing the columns. A column naming another instance of its own concept and an event's table (`catalog_check`'s: `missing_participant` for an entity or a role, `event_reference_without_relation` for another event) are not warned. Whether to draft the relation is the drafter's call. A column with a current `reference` observation adds 「; observed: table.column: m of k key(s) found in …, u of n row(s) read not found (partitions, run date)」 -- a figure, not a verdict; without one the text is unchanged |
| `duplicate_attribute_name` | two or more attributes of one concept have the same name (after NFKC and trimming). One warning per group, with ids, tables and whether the definitions are the same. Reported only |
| `unknown_file` | a file the layout does not name; it was ignored |
| `observed_no_match` | a `reference` observation found keys in the column and keys in the reference tables read the same day, and none of them match: the column may not hold the identifier it is bound to |
| `observed_cardinality_contradicted` | a `fanout` observation found a key held by more than one instance of the table's concept (counted by its identifier), and a relation the column carries says one per key on that end |
| `observed_grain_duplicates` | a `grain` observation found a grain key on more than one row of one partition (the message also counts the keys that repeat only across partitions read whole) |
| `observed_grain_repeats_across_partitions` | a `grain` observation found grain keys that repeat across the partitions of a column read whole (`reads_all`) and never inside one. A grain leaves partition columns out, so this is no contradiction by itself: either the grain lacks that column or the identifier is unique only per its value (`scope.by`) |
| `observed_code_unlisted` | a `code_values` observation holds a value none of the column's code sets lists -- judged only for a column whose values are the codes (`holds` absent or `[code]`, no `code_map`) of code sets that list their values (no `lookup`); NULL is no value |
| `observed_spellings_disjoint` | an `overlap` observation found keys in a column bound as an identifier and keys in the reference tables that spell the identifier another way, read the same day, and none of them match: the two columns are bound to one identifier and share no value. This alone is no contradiction: either one of the bindings is wrong, or the tables hold disjoint instances of the identifier (two sources, say) |
| `observed_code_not_in_lookup` | a `lookup` observation found values of the column that are no code of its dictionary tables (filter applied, every partition up to the day read): looking them up finds nothing. Judged only for a column holding the codes (`holds` absent or `[code]`, no `code_map`) of code sets that all have a `lookup`, the column and the code column of one type family. The dictionary read so holds every code only when each of its partitions is whole or none has been removed: a dictionary loading each day's changes whose old partitions were removed lacks old codes, and the warning then fires on a catalog the data agrees with |
| `observed_attribute_values_disagree` | an `agreement` observation found the two columns bound to one `descriptive` or `time` attribute equal on none of the instances read in both, and different on some. The category stands in for "does not move with the day", and only roughly: `measure` and `state` attributes are compared and recorded, never judged, as two tables loaded hours apart may disagree on every instance's balance or state; a `time` attribute that moves every day (a last-update time) may too, and is judged |
| `observed_report_rows_missing` | a `report_rows` observation lacks rows the report names: misspelt, no longer written, or without a row that period. Not judged when the value list is not complete |
| `observed_report_rows_unnamed` | a `report_rows` observation holds rows the report names nowhere, and no group of that column has `rest: true` |
| `observed_report_rows_repeated` | a `report_rows` observation holds a value on more than one row for the same values of the view's other columns: a dimension or a column to pin may be missing |
| `observed_report_total_differs` | a `report_total` observation found a total row that is not the sum of the group it `covers`, by more than rounding can make |
| `observation_stale` | an observation's probe no longer fits the catalog (the inputs that decided its SQL changed); it is kept and not read. Not reported once a current observation of the same check (kind, table, column) is recorded; `catalog probes drop-stale` removes such entries |

Semantic completeness — places where the catalog says less than its own shape asks for:

| Rule | Meaning |
| --- | --- |
| `state_attribute_without_states` | a concept has a `state` attribute with a code set (by the rule under Attribute) and no `states` |
| `measure_without_unit` | a `measure` attribute has no `unit`, and its `notes` do not carry 「待 owner 确认：单位」 (the sentence a drafter writes when the material gives no unit; such a measure is not warned) |
| `contrast_told_twice` | two measures each say in `contrasts` how they differ from the other: readers show one sentence on both, and two written apart can disagree; the message prints both |
| `repeats_over_grain_unknown` | whether the columns `repeats_over` names are in the grain cannot be checked: the table's grain is not all written as columns |
| `zipper_without_validity` | a `zipper` representation has no binding with `time_role: valid_from`, or none with `valid_to` |
| `participation_without_event` | a declared `participation` relation has no event at either end |
| `generalization_cycle` | `generalization` relations run in a circle (named once, from its smallest concept) |
| `relation_without_definition` | a declared relation has no `definition` |

### Report

The text form prints one line per finding: `error` / `warning`, the rule, the file, the
object and the message. `--json` prints the same as `catalog-report/1`:

```json
{
  "doc_format": "catalog-report/1",
  "catalog": "demo-lending",
  "ok": true,
  "references_checked": true,
  "errors": [],
  "warnings": [
    {
      "rule": "unmapped_binding",
      "file": "mapping/party.yaml",
      "at": "demo_dwd.dwd_party_customer_ext_df.ext_json",
      "message": "column not yet bound to anything in the concept layer"
    }
  ],
  "counts": {
    "domains": 3,
    "concepts": 10,
    "concepts_by_kind": {"entity": 5, "event": 4, "role": 1},
    "representations": 9,
    "status": {"drafted": 20, "confirmed": 30, "deprecated": 0}
  }
}
```

(`counts` is abridged here; it also counts identifiers, code sets, attributes, relations,
constraints, metrics, terms and bindings.)

`counts.density` measures how much meaning the catalog carries. Each coverage is
`{count, total, ratio}` (`ratio` rounded to two places, `null` when `total` is 0):
`attribute_unit` (measures with a `unit`, over measures), `attribute_derivation` (attributes
with a `derivation`, over all attributes), `code_set_values` (code sets listing values),
`relation_definition` (declared relations with a `definition`). Plain counts: `states`
(concepts with `states`), `roles`, `metrics`, `constraints`, `constraints_with_rules`. The
text form prints them on one `density:` line.

## Build: `ontology-json/3`

```bash
scope-lineage catalog build examples/catalog-demo --out out/
```

`build` validates first and **refuses to write anything** when there is an error. Otherwise
it writes `out/ontology.json`, whose schema ships as
`scope_lineage/schemas/ontology-v3.schema.json`. Before writing, `build` checks the document
it built (with any `--lineage/--tables` evidence) against that schema; on a mismatch it
lists each path, writes nothing and exits `1` -- the builder and the schema disagree, which
is a scope-lineage bug, not a fault in the catalog:

```json
{
  "doc_format": "ontology-json/3",
  "catalog": {"name": "demo-lending", "description": "...", "format": "catalog-yaml/1"},
  "counts": {"domains": 3, "concepts": 10, "relations": 12, "derived_relations": 7},
  "domains": [],
  "identifiers": [],
  "code_sets": [],
  "concepts": [],
  "relations": [
    {
      "id": "rel:repayment.loan",
      "kind": "participation",
      "from": "concept:repayment",
      "to": "concept:loan",
      "name": "loan",
      "cardinality": {"from": "0..*", "to": "1..*"},
      "derived_from": {"event": "concept:repayment", "role_name": "loan"},
      "status": "confirmed",
      "source": "sql",
      "evidence": []
    }
  ],
  "constraints": [],
  "terms": [],
  "representations": []
}
```

(Lists abridged.) What "normalised" means:

- every object has `status`, `source` (`null` when unknown) and `evidence`; attributes and
  bindings inherit from their concept / representation;
- keys come out in one fixed order per object type; code and state values are text (so is a
  code value's `key`), and every code value carries a boolean `unconfirmed` (flagged `unconfirmed: true`, or a meaning
  that is empty or starts 「待确认」); a cardinality end written `1` is `"1"`; a text
  `arises_when` becomes `{condition}`;
- table names are lower-case (a representation's `table` and `replaced_by`, a spelling's
  `table`, the `via` of `maps_to`, a code set's `lookup` `table`): Hive table names ignore case and the lineage contract
  spells every table in lower case, so the evidence merge and queries match;
- top-level lists are sorted — by `id`, terms by term then target, representations by
  table — so moving an object to another file changes nothing. Lists inside an object
  (attributes, state values, bindings) keep the author's order;
- bindings carry `via` and `relation` through as written; a `foreign_identifier` holding the concept's
  own identifier carries `self_reference: true`; `relation` is an optional addition, and a
  catalog without it builds as before;
- a code set's `lookup` comes out in the key order of the table above (its `filter`
  sorted by column, the literals as text), a binding's `code_sets` in the author's order. Both are optional
  additions and `doc_format` stays `ontology-json/3`; a catalog that writes neither builds
  byte-for-byte the same document as before;
- a top-level `metrics` list (sorted by id; `constraints` and `dimensions` always lists) and
  `counts.metrics` sit beside the constraints; a constraint's `rules` and `predicate`, an
  attribute's `additivity` and a binding's `time_role` are carried as written. All are
  additions: `doc_format` stays `ontology-json/3`;
- a top-level `reports` list (sorted by table; row values as text, `null` kept; the three lists of each view always
  present) and `counts.reports` appear only when the catalog registers a report;
- a binding's `code_sets_by`, `holds` and `lang` follow its `code_sets`, as written;
  `code_sets_by: lookup` and `holds: [code]` are not written out (they are what an absent key
  means), so a catalog without them builds byte-for-byte as before;
- an attribute's `synonyms` and `contrasts` are written only when there are some; a binding's `repeats_over` whenever it
  was written, an empty list included ("looked, does not repeat" is not the same as absent). A catalog without them
  builds byte-for-byte as before;
- each event participant becomes a `participation` relation `rel:<event slug>.<role_name>`
  from the event to the participant, cardinality `{from: "0..*", to: "1"}` for `one` or
  `"1..*"` for `many`, carrying `derived_from` and the event's status and source. Such an
  id must not also be declared by hand.

## Evidence: `--lineage` and `--tables`

The catalog says what a person believes; a lineage corpus and its table cards show what the
warehouse does. `build` can read both and file what they show beside the catalog:

```bash
scope-lineage parse --input-dir examples/catalog-demo-corpus/tasks \
  --schema examples/catalog-demo-corpus/schema_info.json --out out/lineage
scope-lineage tables --lineage out/lineage --out out/tables
scope-lineage catalog build examples/catalog-demo --out out/ \
  --lineage out/lineage --tables out/tables/tables.json
```

[`examples/catalog-demo-corpus/`](../../examples/catalog-demo-corpus/) holds eight synthetic
scheduler tasks that write and read the demo's tables. The evidence lands in one top-level
`evidence` block of `ontology.json`, keyed by the catalog's own names. **No catalog object is
changed**, and without either flag there is no `evidence` key at all, so the document is
byte for byte what it was.

| Where | Key | From | What it says |
| --- | --- | --- | --- |
| `representations["db.table"]` | `producing_tasks` | `--lineage` | the tasks whose statements write the table |
| `representations["db.table"]` | `refresh` | `--lineage` | those tasks' schedule cycle, or the cron when the cycle is missing or the literal `unknown` (any case); `unknown` only with no cron either |
| `representations["db.table"]` | `upstream_tables` / `downstream_tables` | `--lineage` | one hop of table lineage: what the writers read, what the readers write. A session relation a task builds with CACHE TABLE or a temporary view is no table: a statement reading it counts the tables its definition, as it stood when read, read, and the statement building it writes no table, so no session name appears here |
| `representations["db.table"]` | `grain_proof` | `--lineage` | the best grain any writer proves: `confidence` (`proven` / `candidate` / `none`), `keys` (target column names; keys a WHERE pins are left out), `basis`, `task` |
| `representations["db.table"]` | `conflicts` | `--lineage` | `grain_not_proven` (declared `proven`, lineage cannot prove it), `grain_not_exposed` (declared `proven`, lineage proves a key the write does not expose on target columns), `grain_mismatch` (both proven, different columns) or `table_identity_ambiguous` (corpus names that are not one table all match this catalog table, listed in `names`; no other lineage evidence is attached) |
| `representations["db.table"]` | `table_comment` | `--tables` | the table comment on the table card |
| `representations["db.table"]` | `declared_columns` / `used_columns` | `--tables` | how many columns the metadata declares and the corpus uses |
| `bindings["db.table.column"]` | `sources` / `expression` | `--lineage` | the physical source columns and the final expression (at most 200 characters), only for a binding without a hand-written `derivation` |
| `bindings["db.table.column"]` | `declared_only` | `--tables` | the metadata declares the column and no task in the corpus touches it |
| `code_sets["code:..."]` | `table` / `missing_columns` | `--tables` | when the table a code set's `lookup` names has a card that does not declare some of the lookup's columns: which ones (present only then; `build` also prints a `lookup_column_missing` warning on stderr) |
| `relations["rel:..."]` | `joins` | `--lineage` | `count` and up to three `samples` of JOINs linking the two concepts' tables on columns bound to one identifier of theirs; `by_column` (when `count` > 0): how many of them involve each catalog column on either side, `db.table.column` → n; the samples keep one JOIN per column while the limit allows |
| `relations["rel:..."]` | `source_joins` | `--lineage` | JOINs inside a producing task: in a statement writing one end's table, the JOINs made to fill that table's foreign key column; `count` and up to three `samples` (with one more field, `column`: the foreign key filled), and `by_column`: how many fill each foreign key column, `db.table.column` → n, the samples keeping one JOIN per column while the limit allows; counted apart from `joins`, present only when there is such a JOIN |

```json
{
  "inputs": {
    "lineage": {"tasks": 8, "statements": 8, "representations_matched": 7, "relations_checked": 7},
    "tables": {"cards": 15, "representations_matched": 7}
  },
  "representations": {
    "demo_dwd.dwd_lending_loan_df": {
      "producing_tasks": ["dwd_lending_loan_daily"],
      "refresh": ["day"],
      "upstream_tables": ["demo_ods.ods_loan_contract_df", "demo_ods.ods_loan_penalty_di"],
      "downstream_tables": ["demo_ads.ads_collection_overdue_loan_df", "demo_dwd.dwd_lending_borrower_df"],
      "grain_proof": {"confidence": "candidate", "keys": ["loan_no"], "basis": "driving_table_rows", "task": "dwd_lending_loan_daily"},
      "conflicts": [{"rule": "grain_not_proven", "declared_source": "proven", "confidence": "candidate"}],
      "table_comment": "Loan snapshot",
      "declared_columns": 8,
      "used_columns": 8
    }
  },
  "bindings": {
    "demo_dwd.dwd_lending_loan_df.principal_amt": {"sources": ["demo_ods.ods_loan_contract_df.principal"], "expression": "`l`.`principal`"},
    "demo_dwd.dwd_lending_loan_status_his.loan_status": {"declared_only": true}
  },
  "relations": {
    "rel:borrower_owes_loan": {
      "joins": {"count": 1, "samples": [{"task": "ads_collection_overdue_borrower_daily", "statement_id": "stmt:001", "on": "demo_dwd.dwd_lending_borrower_df.customer_id = demo_dwd.dwd_lending_loan_df.customer_id"}], "by_column": {"demo_dwd.dwd_lending_borrower_df.customer_id": 1, "demo_dwd.dwd_lending_loan_df.customer_id": 1}}
    },
    "rel:repayment.loan": {
      "joins": {"count": 1, "samples": [{"task": "ads_collection_overdue_borrower_daily", "statement_id": "stmt:001", "on": "demo_dwd.dwd_lending_loan_df.loan_no = demo_dwd.dwd_lending_repayment_di.loan_no"}], "by_column": {"demo_dwd.dwd_lending_loan_df.loan_no": 1, "demo_dwd.dwd_lending_repayment_di.loan_no": 1}},
      "source_joins": {"count": 1, "samples": [{"task": "dwd_lending_repayment_daily", "statement_id": "stmt:001", "column": "demo_dwd.dwd_lending_repayment_di.loan_no", "on": "demo_ods.ods_repay_txn_di.loan_no = demo_dwd.dwd_lending_loan_df.loan_no"}], "by_column": {"demo_dwd.dwd_lending_repayment_di.loan_no": 1}}
    }
  }
}
```

(Abridged.) How the evidence is matched:

- **Tables** match on their last two dotted segments: the demo's loan task writes
  `spark_catalog.demo_dwd.dwd_lending_loan_df`, and it lands on the representation
  `demo_dwd.dwd_lending_loan_df`. A table the corpus never names gets no entry.
  The limit: the catalog names tables `db.table`, so it cannot tell two catalogs' tables of
  the same name apart. When the names matched to one catalog table are not spellings of one
  table (`cat1.ods.t` and `cat2.ods.t` with `SCOPE_LINEAGE_CATALOG_PREFIXES` unset; `ods.t`
  beside one `cat1.ods.t` is one table), the table gets only the conflict
  `table_identity_ambiguous`, listing those names, and no lineage evidence (no
  `grain_proof`, no binding sources, and JOINs touching it are not counted for relations).
  Configure the catalogs in `SCOPE_LINEAGE_CATALOG_PREFIXES` if they are one table.
- **Grain**: partition columns are left out of both sides before a grain is compared, so a
  catalog grain that names `stat_date` does not disagree with a statement that writes one
  `stat_date` partition. A declared grain whose identifier has no bound column is not
  compared at all.
- **Relations** are counted only when both ends have a representation; a relation checked
  and backed by no JOIN has `count: 0`, one that could not be checked has no `joins` (and no
entry at all unless it has `source_joins`). A JOIN
  counts when one side is a table of each concept and **both** key columns of one key pair
  are bound (as `identifier` or `foreign_identifier`) to the same identifier, one that
  identifies either end: the relation's own concepts, or for a role the player its tables
  bind. A customer id met by a phone number, or two customer ids linking a call to a contact,
  is not a sample of a call–contact relation. Participation relations are counted the same
  way. A relation whose two ends are one concept counts only JOINs with a `self_reference`
  key column realising it (its `relation` names it, or it names none) on at least one side
  (a table joined to itself included): the same instance met in two tables says nothing about
  the relation.
- **JOINs inside a producing task** (`source_joins`) are a second kind of evidence, **never
  added into** `joins`: `joins` answers "is the relation joined this way downstream",
  `source_joins` answers "is the foreign key looked up this way when the table is produced".
  A JOIN counts when the statement writes a table of one end; that table binds a column as
  `foreign_identifier` to an identifier K of the other end; one key column of the JOIN is a
  **lineage source** of that column, and the other key column holds K (bound to K, or a
  registered spelling of K). In the demo the repayment task joins its source's `loan_no` to
  the loan table's `loan_no`, filling exactly the repayment table's foreign key to the loan,
  so `rel:repayment.loan` gets 1. Only the written end needs a table, so a relation with an
  end that has none can have this key too (its entry then has no `joins` and is not counted
  in `relations_checked`). An `identifier` binding is never an anchor (a table's own key does
  not point at the other end); a source table spelling several concepts' identifiers says
  nothing about which concept it represents, and nothing is inferred from it. A relation
  whose two ends are one concept takes only `self_reference` columns; a binding that names a
  `relation` is attributed to that relation alone.
- The `build` summary line names the two apart: `N of M relation(s) backed by a JOIN between
  catalog tables` (`joins`) and `K relation(s) by a JOIN inside a producing task`
  (`source_joins`).
- The corpus is read with the same readers `tables` and `ontology` use; a JOIN side that is
  a CTE is followed down to the physical table its rows come from. A key column is the
  physical column whose value the ON clause compares: a renamed column (`caller_phone AS
  dialed_no`) is reported under its physical name, and a key computed from one column
  (`TRIM`, `CAST`, `COALESCE(x, '')`) as that column. A key computed from several columns
  (`IF(a.id = '' AND b.phone IS NOT NULL, b.id, a.id)`) is none of them — a column its
  condition only reads is never reported as a key — and stands under the name the ON clause
  wrote, on the table of the scope that ON reference names.

### A platform's joins and key measurements: `--table-profiles`

With `--glossary FILE` (the `glossary.json` of `glossary --dictionary`) the build also files what the code
dictionary says of the values read (`value_meanings`).

`build --table-profiles DIR` reads `table-profile/1` files (a platform's export, one file a
table) and files two more things beside the catalog; without the flag nothing changes.

| Where | Key | What it says |
| --- | --- | --- |
| `representations["db.table"]` | `key_uniqueness` | the measurement of the grain key -- the columns bound to `grain.identifiers` plus `grain.extra`, matched to a grain test of exactly that column set: `status` (`unique`, `duplicates`, `keys_null`, `untested`), `duplicate_groups`, `as_of`, `partitions`, and `covers`: `whole_table` for an unpartitioned table, or a partitioned one the catalog declares a `snapshot` (then `premise: snapshot`), `partition_only` otherwise |
| `representations["db.table"]` | `platform`, `platform_downstream` | the levels the platform states for the table (`sensitive_level`, `data_level`), and the tables its downstream SQL writes with task counts; `catalog context` names the sensitivity level in the table's fetch pack |
| `relations["rel:..."]` | `platform_joins` | the platform's joins on a key pair whose two columns are bound to one identifier of either end, counted once per task and key pair: `tasks`, `by_pair[]` (`from_column`, `to_column`, `tasks`, `join_types`), `unresolved_tasks`. A pair whose keys the platform counted on both sides also has `cardinality_check`: `from_unique`, `to_unique`, each end's `covers` (`whole_table` only for an unpartitioned end read whole, else `partition_only`), `partitions` and `as_of`; a check still on several columns once partition columns are dropped is left out (a set unique together says nothing of one column). A self relation counts only joins on a `self_reference` column realising it |
| `relations["rel:..."]` | `basis` | each facet's strongest support: `link` (`owner` > `platform_sql` > `corpus_sql` > `platform_outside` > `carried` > `inferred`), `cardinality` (`owner` > `measured`: a platform join meets one end on its grain key, measured unique over the whole table, or a `cardinality_check` read an end whole and found it unique; a check of one partition raises nothing > `carried` > `inferred`), `meaning` (`owner` or `inferred`: no SQL proves a verb) |
| `relations["rel:..."]` | `outside_joins` | the platform's joins from one end's foreign key column to a table **outside the catalog**: `tasks`, `by_pair[]` (`column`, `outside_column`, `identifier`, `tasks`, `join_types`). The catalog does not hold the other table, so only its column name tells: it counts when it is a spelling of this identifier and of no other. A table also joined on another identifier, joined by one catalog table only, or counted with several rows a key is left out. Kept apart from `platform_joins`, and a weaker basis (`platform_outside`) |
| `table_joins` | -- | for every two different catalog tables, the column pairs platform tasks join on and how many do (`tables`, `tasks`, `by_pair[]`: `left`, `right`, `tasks`), whether or not a relation or an identifier backs them; partition and technical columns left out. The context pack and `check-sql` order the backed pairs by it and never back one with it |
| `representations["db.table"]` | `platform_readers` | how many downstream tasks of the platform read the table (0 is written; no profile, no key). `catalog search` orders the tables of a hit by it, most read first, with the counts, deprecated and intermediate tables last; `catalog context` says it with the table's catalog facts. A hint for choosing between similar tables, not a proof that one answers the question |
| `unmapped_tables` | -- | profiled tables the catalog holds neither as a representation nor as a report: `table`, `comment`, `readers`. `catalog search`, `catalog context` and `check-sql` say such a table exists on the platform but is not in the catalog; no SQL should be written from it |
| `relation_pairs_unassigned` | -- | platform joins between two concepts with several relations that no binding's `relation` tells apart; attributed to none |
| `bindings["db.table.column"]` | `nulls` | the NULL and empty-string rows the platform measured, for any bound column, with the `rows` read, `covers` and `as_of`. When they add up to `rows`, `catalog context` says the column is blank |
| `bindings["db.table.column"]` | `unit_guess` | for a measure the catalog gives no unit: the unit the exporter guessed. A candidate: `catalog context` shows it as one, and it never becomes `unit` |
| `bindings["db.table.column"]` | `measured` | for a column with codes (its code sets, or a `code_map`): each measured value with `rows`, `share` and whether a code set lists it (`listed`); `unlisted_values`; `complete` (every value was seen) and the same `covers` / `premise` as `key_uniqueness`; `not_seen` -- listed values no row holds, `scope: none` only when complete over the whole table, else `none_in_partition`; `multi_code` when values split on a character that is no letter or digit into pieces that are codes (`unknown_pieces` the rest) |
| `bindings["db.table.column"]` | `seen_values` | for an attribute's column without codes: each value's `rows`, with `covers` / `as_of` as above; a `free_text` attribute has them too, to be found by, still not for `=`. `complete: true` when the platform listed every value. A list it cut short is kept when its values hold at least 80% of the non-empty rows, with `complete: false`, `coverage` (that share), `distinct` and `distinct_exact`; a cut list of keys, digests or ciphertext, or one the platform masked, is not kept |
| `bindings["db.table.column"]` | `value_meanings` | for values read that the catalog does not explain: the strongest meaning of each and whose word it is, `basis` -- `dictionary` (the code dictionary, with `--glossary`; `codes` when the column stores its words, `piece_of` is the delimiter when a cell holds several codes) > `dimension` (a table the platform declares) > `dimension_inferred` (one the exporter guessed) > `dimension_same_name` (one read for a column of the same name elsewhere: `from` is that column, `fit` how many of this column's values it holds) > `exporter_inference` (the exporter's guess at the meaning). A same-named column's table is used only when this column has none of its own, at least 90% of its values are in it and two or more of those are longer than one character; a column that does not fit gets nothing. Nobody confirmed the last three; no condition should rest on them alone |

`build --table-profiles` also writes `profile-digest.json` and `profile-digest.md` beside `ontology.json`: the
platform's joins sorted again by the finished catalog (the format is under `catalog digest`). The `direct`, `self`
and `gap` entries left there are the joins nobody has accounted for.

The concept page adds 「依据：连接 …；基数 …；含义 …」 to each relation. `catalog validate
--table-profiles DIR` adds four findings, only with the flag: `grain_not_unique_measured`
(error: the grain key measured not unique over the whole table), `relation_cardinality_measured`
(error: a platform join meets an end on its grain key, measured unique over the whole table,
and that end reads `0..*` / `1..*`; it replaces `relation_cardinality_reversed` on the same
relation), `relation_cardinality_measured_weak` (warning: the key measured with duplicates and
the end reads `1` / `0..1` -- zippers, versions or sources do that too; also a
`cardinality_check` that does not fit the declared cardinality, with its partition in the
message) and `grain_not_measured`
(one warning listing the tables whose grain no test matches), and `code_value_form_mismatch`
(error: every value of a column with codes was seen over the whole table, none is a listed
code, and none is written in the same kinds of characters as one -- the column stores another
form, meanings say, than the codes; values of the same form that are only unlisted are not
reported). `catalog context` carries `measured`, `seen_values` (the first 30, the rest counted in `more`), `nulls`
and, by whose word it is, `value_meanings` into the column's pack as facts,
and says which unlisted values spell a code's meaning.

## Data probes: `catalog probes`

Nothing in a catalog has been checked against the data until someone runs a query. `catalog
probes generate` writes those queries -- read-only SELECTs, checked like `semantic probes check`
checks a question's (C1-C6: one read-only SELECT, only its own tables, every partitioned table
filtered, no identifier or sensitive column in the output, bounded) -- and `catalog probes
record` takes the platform's results back into the catalog's `observations.json`. The tool never
runs a query and never connects to a database.

```text
scope-lineage catalog probes generate onto/ontology.json --packets packets/ \
    --date-partition dt [--date-partition pt_dt] [--kind grain] [--table db.t] \
    [--relation rel:x] [--table-prefix cat] [--sensitive sensitive-columns.txt] --out probes.json
scope-lineage catalog probes record catalog/ --probes probes.json --by NAME result.json [...]
scope-lineage catalog probes drop-stale catalog/
```

| Kind | What it reads | Columns |
| --- | --- | --- |
| `code_values` | the values of a column bound to a code set (not an identifier column) | `value, cnt` (at most 51 rows) |
| `reference` | a `foreign_identifier` column against the keys of the snapshot tables that bind its identifier as their own (the first non-empty of: core tables with it in the grain, tables with it in the grain, core tables, any), read the same day | `rows, non_null, keys, matched_keys, matched_rows, ref_keys` |
| `fanout` | a `foreign_identifier` column whose carried relation says one holder per key: keys held by more than one instance of the table's concept, counted by its identifier column | `keys, shared_keys` |
| `grain` | a representation's grain columns (an identifier `scope.per` another concept adds that concept's column; `scope.by` columns are added) | `rows, null_key_rows, keys, duplicate_keys, partition_duplicate_keys` |
| `overlap` | a column bound as its table's own identifier under another name than the reference tables of that identifier (chosen as for `reference`) give it: its keys against the keys of those tables spelling it otherwise, read the same day | as `reference` |
| `lookup` | a column holding the codes of code sets that all have a `lookup`: its distinct values against the codes of the dictionary tables, each `filter` applied, every partition up to the day (`<=` on each date partition: a code any partition still held counts). Skipped when the column and a code column are of different type families (no cast: one value missing is reported) | as `reference` (values for keys) |
| `agreement` | a column bound to an attribute another table binds too, joined on the instance's identifier: `to: attribute` in a table holding one row per instance (a snapshot keeping no history, its grain one own identifier and nothing else) against the first other such table keyed alike (core first, then by name); `to: foreign_attribute` against the first such table keyed by the identifier its `via` column holds. A key on more than one row of that table is not compared | `rows, both_null, one_null, equal, differ` |
| `report_rows` | each view (its `fix` pinned) and row column of an active report: the values held in the period; `repeated` counts the combinations of the view's other columns holding the value on more than one row | `value, cnt, repeated` (at most 51 rows) |
| `report_total` | each row with `covers`: whether each measure that adds up equals the sum over the group's rows, per combination of the view's other columns; one query reads all such measures | `compared, total_only, members_only, total_repeated`, and for the n-th measure `m<n>_both_null, m<n>_one_null, m<n>_equal, m<n>_rounding, m<n>_differ` (no `m<n>_rounding` for an integer column) |

Each partitioned table is read for one day: every `--date-partition` column is filtered on its own
placeholder (`dt = '${dt}'`; `COLUMN=NAME` names it), the other partition columns are read whole
and listed in `reads_all`. A table with no date partition is skipped, and so is one whose partitions
are not known: only metadata tells them -- a packet target's partition columns, or its schema
saying it has none (a target read from lineage or fields alone, with no partition column, is
not known); an input entry's `partition_columns`, or `partitioned: false`. The catalog's
`time_role: partition` bindings are never read for it (they need not name every partition
column). Keys compare only as integer or text (`string`, `varchar(n)`; the integer side cast to
text when they differ); any other type -- `char(n)`, which pads, included -- or an unknown one, is
skipped. An identifier unique only per another concept (`scope.per`) is not compared on its own:
a `reference` or `overlap` adds, on both sides, the column naming the parent instance -- the one
column bound to another identifier of the parent (the one in the grain when several are), and
the same identifier of the parent on both sides --, a `fanout` and a `grain` add their table's;
with no such column, or a parent that is itself unique only per another, the probe is skipped, and so is a column of a table binding two or more columns to that identifier (roles: the row's parent can be the parent of one of them at most). A key is read only when it and its parent columns are non-null, and `non_null` counts those rows.
An identifier whose `scope.by` entries all name other tables is skipped. In an `agreement`,
values compare when both are numbers (integers and decimals, by value: `1.5` equals `1.50`),
both text (as written), both dates, timestamps or booleans; `float`, `double` and any other
pair are skipped, and two bindings storing the column another way (`holds`, `code_map`,
`code_sets`, `lang`) are not compared. NULL is no value: NULL on both sides counts in
`both_null`, on one side in `one_null`, never in `equal` or `differ`. A `fanout` is not generated on a table that
keeps the history of its instances (`time: zipper`, `kind: state_history`): a key passing from
one instance to the next is no contradiction there. NULL is never a key. Every target not
generated is listed in `skipped` with its reason, and so are three things no probe reads:
`unique` constraints (`identifier_read_by_grain`: on an identifier that is alone the grain of a
table with a `grain` probe, which reads it; `identifier_not_a_grain_alone`: on an identifier no
probe reads alone -- only in grains with other columns, or in none; `no_key_columns`: on anything
else, which names no columns a query can group by), attributes
sharing a name on different concepts (different attributes by the catalog: their values
contradict nothing), and `reference` probes whose identifier has no snapshot table (one day of
an incremental or zipper table is not every instance, and the catalog does not say that no
partition was ever dropped). `--kind unique` lists the first alone.

The two report kinds read one period and one partition: the report's `time.column` must be a date partition and every
other partition column pinned by `fix`, else the probe is skipped. A combination is compared when it holds the total row
exactly once and at least one row of the group; the others are only counted. NULL is left out of a sum; NULL on both
sides and on one side are counted apart, neither as a difference. Integers and decimals compare by value, `float` and
`double` are skipped; a decimal difference no larger than rounding each figure by half a unit of its last place can make
counts in `rounding` and is not warned on. A metric's `additivity` says whether it adds up (one period is read, so
`semi_additive` does too); without it only `sum` and `count` do; a measure with no metric, or one that does not add up,
is listed in `skipped`. A row name holding a quote, a backslash or `${` skips `report_total`.

A probe's `id` hashes its kind and its `about` -- the catalog inputs that decide its SQL (tables,
columns, reference tables, scope columns), never a claim such as a cardinality or a code list.
A partition read up to the day is written with `"op": "<="` in the probe's `partitions` and in
the observation's. Such a read scans every partition of the dictionary up to the day; where a
platform limits the partitions one query reads, point the code set's `lookup.table` at an
unpartitioned view of the dictionary.

`agreement` probes come after the other kinds (only the report kinds follow), those of one table pair next to each other, so a pair can be run
as one batch; run `overlap`, `lookup` and the `reference` and `fanout` probes with `per` first.
`generate` counts the `agreement` probes of `measure` and `state` attributes apart (recorded,
never warned on); `--attribute-category descriptive --attribute-category time` keeps only those
validation judges (other kinds are kept).
`record` adds a result only when `sql_executed` is the probe's SQL with its placeholders filled,
every date placeholder the same day, the columns the probe's, no cell of a contact shape and the
counts consistent (`ref_keys` 0, an empty read, is refused); the same probe, partitions and run
date is kept once, and another result for them is refused. `catalog build` carries the entries as
`observations`, each `current` or `stale`, and `catalog validate` reads the latest current one of
each probe, latest by the day its partitions hold, then by run date (the `observed_*` and
`observation_stale` warnings). Without `observations.json`, or with an empty one, neither output
changes. Code values compare as written: an empty string, another case or padding is a value of
its own.

Record into the directory `catalog build` reads. When that directory is written by `catalog
merge --out`, record into the base directory: merge copies its `observations.json`, and a
directory written again loses what was recorded only there. The file is the tool's: removing an
entry by hand is safe (validation reads what is left), adding or changing one bypasses `record`'s
checks; a file that does not fit its schema is a catalog error and stops `build`. `record`
refuses a note or a `--by` of a contact shape. With observations, `ontology.json` carries row
counts and values read from the data -- it stays as private as the catalog.

### Where readers see the observations

Readers (the pages, `catalog context`, `catalog query`, the browsing service) show the **latest
current** observation of each probe, the one `catalog validate` judges (picked by the same function,
`latest_current`), always with the partitions read and the run date (「dt=20240131，2024-02-01 执行」,
a partition column read whole as 「整读 src」). **A stale observation is never shown**: its SQL is no
longer the one the catalog would write, so its figures answer another question; `governance.md` ends
with a 「数据核对」 section counting the current observations, the checks, those no page shows yet, and
the stale ones.

They give facts, where they were read, and only consequences that follow from the figures alone --
**never what SQL to write**. Every figure is about what was read (「读到的 N 行」): keys not found,
repeated or shared are facts; none of them says only that the read held none, and the words say so.

| Where | What |
| --- | --- |
| a concept page's table 「粒度」 | a tail 「；数据核对：…」: keys on more than one row of one partition read, or found under more than one value of a partition column read whole but once per partition read, or one row each (in what was read) -- the same words on any table, zipper and state-history tables included |
| a concept page's 「承载列的数据核对」, after the relations | one row per relation and checked carrying column: the keys found in the reference tables (a share rounded down to a tenth: short of all never reads 100%, some never reads 0.0% but 「不到 0.1%」), the rows read not found (of which null keys); several reference tables are 「（合起来）」; none found reads 「这一列可能不是这个标识」 (validate's `observed_no_match`); all found says 「只说明读到的分区」; how many keys more than one holder holds; a key compared together with its parent's column (`per`) or scope columns (`by`) says so (「连同父列 p 一起比」), and so does the INNER JOIN sentence |
| `code_sets.md` 「数据中的取值」 | per checked column holding the set's codes: values with rows, null rows; a value no set lists is marked 「清单没有」 by the very function `catalog validate`'s `observed_code_unlisted` uses; a column not judged (meanings, a `code_map`, a lookup, several bindings) says so; a read capped at 50 values says so |
| `identifiers.md` 「数据核对」 | the reference figures of each foreign-key column of the identifier |
| `catalog context` | a table's `grain.observed`, each join column's `observed.reference` / `observed.fanout` (figures only in JSON, a list per kind); the text adds 「数据核对：…（核对读的是 …）」 under the grain and under a join column, with only the strict consequences: in the partitions read, the rows not found meet no row of the reference table in an INNER JOIN (several tables: none of them, and joining one of them loses at least these); joinable tables left unchecked are named; keys several holders share meet more than one row when joined from the other end; keys repeating inside a partition repeat when the grain is taken as one row a key. After a link side's 「每个关联键一行」, a grain check that read repeats adds 「（数据核对：有 p/k 个键不止一行，见上）」 |
| `reports.md` and a report's views in `catalog context` | a line under each view, 「实测：…（分区 …，日期 …）」: whether the named rows were read, rows not named, values on more than one row; whether a total equals the sum of its group. In JSON, `report.views[].observed` |
| `catalog query` (JSON) | a table's `observed.grain`; a column's `observed.reference` / `fanout` / `code_values` (`unlisted` on a judged column). The text is unchanged |
| the browsing service | the same words (`static/checks.js`, tested on the same cases file as the Python side) on a relation's key columns (the holder named by its concept), a table's 「关联」 tab, its 「粒度」 and its columns' meanings |

With no observation, an empty file, only stale ones, or only kinds no reader knows, every output
above (but `governance.md`'s count) is byte for byte what it was (a test compares digests of the
0.30.0 outputs); with observations the outputs only gain (an `observed` key, a line, a line's tail).
One exception: the ask agent's tool results are cut at 200,000 characters, and a large multi-table
pack with check lines may cross it, moving where it is cut. What readers show is registered per kind
(`catalog.observed.KINDS`: the result keys, the `about` keys and partition filters the words say); an
entry of a kind not registered (`overlap`, `lookup` and `agreement` are listed as not shown yet), with
another `about` key or partition filter, or with figures contradicting one another, is counted on the
governance page and not shown, never raised on. A partition read up to the day is written as recorded
(`dt<=20240131`).

## Pages: `catalog render`

```bash
scope-lineage catalog render out/ontology.json --out out/pages \
  [--semantics out/pages/semantics] [--docs <documents>]
```

`render` reads the built document only — never the catalog directory — so the pages show
exactly what was built, evidence included. Headings are Chinese, like the other rendered
documents; names are the catalog's own.

`--semantics` names the directory of table pages `semantic render` wrote (`<db.table>.md`).
With it, every table a concept page lists (数据在哪 / 记录在 in the overview, and the A2
数据清单 inventory in the appendix) links to that table's table-semantics page, the link
computed relative to `concepts/`; a table with no page in the directory stays unlinked.
Without it the pages are byte-for-byte unchanged. The table pages link back to the concept
pages with `semantic render --ontology`; see [table semantics](table-semantics.md). The page of
a code table a code set's `lookup` names opens with 「本表是码值集…的码值来源」 ("this table
holds the codes of ..."), linked to `code_sets.md`.

Linking both ways takes a fixed order: the `--semantics` directory must already exist (exit 2
when it does not), and `semantic render --ontology` reads the built `ontology.json` — so
build, then render the table pages, then render the concept pages:

```bash
scope-lineage catalog build <catalog-dir> --out out/catalog
scope-lineage semantic render <documents> --out out/pages/semantics \
  --ontology out/catalog/ontology.json
scope-lineage catalog render out/catalog/ontology.json --out out/pages \
  --semantics out/pages/semantics
```

`--docs` names the directory of table-semantics documents (`<db.table>.json`, the directory
`catalog context --semantics` takes; not the pages `--semantics` takes). With it `index.md`
also counts what those documents say; without it no number below is shown. The options are
independent: `--semantics` only links, `--docs` only counts.

`index.md` opens with 用之前先看 (what to look at before using the catalog): one fixed
sentence that the page states what the catalog has and lacks structurally, and that whether
answers are right is a matter of acceptance testing; one fixed sentence that question
answering uses the built catalog file together with the table-semantics documents; then the
summary of the governance gaps. With `--docs` the summary gains two rows, and a section
按表看 (by table) follows it:

| Row | How it is counted |
| --- | --- |
| 唯一键有血缘证据的表 (unique key with lineage evidence) | tables whose grain lineage proved (`grain_proof.confidence` is `proven`) out of all tables; and how many of those the table's document calls not unique (`summary.row.unique` is `no`). Shown only when the catalog was built with `--lineage` |
| 单位有材料依据的度量属性 (measure units the material supports) | measure attributes at least one of whose bound columns has a `unit` in its table's document, out of those that can be judged; an attribute none of whose bound columns a document describes cannot be judged and is counted apart |

The by-table section has one row per catalog table, ordered by table name and by nothing
else (no score, no ranking by problems). The table name links to its table-semantics page
when `--semantics` gave one.

| Column | Value |
| --- | --- |
| 表 | the table |
| 概念 | the concept it represents, linked |
| 唯一键的证据 | 已证明 (lineage proved the grain) or 无; only with `--lineage` evidence |
| 表语义的说法 | the document's `summary.row.unique`: 唯一 / 不唯一 / 未知; only with `--lineage` evidence |
| 度量列 | columns bound to a measure attribute (counted from the catalog) |
| 其中单位无材料依据 | of those, the columns whose attribute the material does not support, as a count and a share |
| 未绑定列 | the table's columns bound to `unmapped`, the same source as the gap summary |
| 注意事项 | the number of the document's `summary.watch` items, and how many are of kind `conflict` |

The unit is judged per attribute, by the same rule and the same function that mark a unit in
`catalog context --semantics` (`material_unit`): a column whose unit the context pack marks
as not given by the material is exactly a column counted under 其中单位无材料依据. When the
documents cover only some tables, a cell that needs a document shows `—` for a table without
one, a note under the section says how many tables are covered, and the not-unique count in
the summary counts only the covered tables and says so.

| File | What it holds |
| --- | --- |
| `index.md` | first what to look at before using the catalog (the governance gap summary, and with `--docs` two more rows and a row per table); then the concepts by domain (name, kind, definition, number of tables, status), the identifiers, the code sets (and the tables their values live in), and a summary of the record scopes |
| `concepts/<slug>.md` | one page per concept (`concept:fee_waiver` → `fee_waiver.md`): a one-page overview, then seven sections as its appendix |
| `identifiers.md` | every identifier in full, with the columns bound to it |
| `code_sets.md` | every code set: its values, or the table and condition to look them up by (`lookup`); the attributes it codes (by the rule under Attribute); the columns whose `code_sets` consult it (row 「查它的列」), how each consults them (in order, or each source its own: `code_sets_by`) and what each stores (`holds`) |
| `governance.md` | every gap of every concept, one list per kind of gap; the code values whose meaning is not confirmed; plus the denormalised columns per table (informational, not a gap; those repeating another record of the same concept are marked so) |
| `scopes.md` | every table's record scope grouped by the kind of filter it states; the tables declaring none; the business rules and value domains that cite a table |

A concept page opens with one line naming the kind, the domain and the page's drafted share,
then **一页纸概览** (the one-page overview): plain Chinese, names only (no ids such as `id:…` or
`attr:…`, no English enum words, no table wider than two columns), answering what a reader
asks first. A line with nothing to say is left out; a confirmed item is marked ✓:

| Line | Content |
| --- | --- |
| 是什么 | the concept's definition |
| 怎么认出来 | one bullet per identifier: its name, when it arises (「一开始就有」 without `arises_when`, else the condition and its state), its uniqueness scope in words (「全局唯一」 or 「每个客户×App 一个」), and whether it is the primary one |
| 状态 | the state values in order joined by →, the events moving them written on the arrows (`未认证 —实名认证→ 已认证`); transitions between values that are not neighbours follow in brackets |
| 数据在哪 | an entity's core and extension tables (a role's role-view tables), each with the table comment or the first line of its notes (≤30 characters); a deprecated table reads 「已废弃，改用 …」; an entity with neither lists its summary and identifier-map tables instead, each marked 「汇总表」 or 「标识映射表」, and with none of those either its state-history tables, marked 「状态历史表」; then how many more tables carry the concept's identifiers and over how many domains (see appendix A3). For an event the line is 「记录在」 and lists its event-detail tables; an event with none lists its core and extension tables instead |
| 拥有的 | the compositions whose whole this concept is: 「verb other-name」 |
| 关联的 | the other associations, compositions and generalizations, read from this concept's side: `inverse_name` when the concept is the relation's `to` end, the whole sentence when there is none; a self relation with an `inverse_name` both ways ("<name> / <inverse_name> <concept name>") |
| 参与的事件 | the events the concept takes part in, grouped by the event's domain |
| 扮演的角色 | the roles this concept plays, with their condition (≤30 characters) |
| 参与者 / 发生时间 | events only: each participant as 「role name → concept name」; the name of the occurred-at attribute |
| 承担者 / 成立条件 | roles only |
| 要注意 | at most 5: the constraints on the concept, its attributes or identifiers that are hard or business rules, confirmed first, each as its expression (≤60 characters, cut with …) |

After the overview comes **附录** (the appendix): sections A1–A7 answer the seven things a
reader opens the page for (A1's table
has a 编号 row with the concept id):

| Section | Content |
| --- | --- |
| A1 定义与身份 | definition, kind, status, synonyms; identifiers (arising condition, uniqueness scope, physical spellings, mappings); the state machine (values, transition events); an event's participants, a role's player, context and condition |
| A2 数据清单 | the tables, grouped by representation kind (核心, 扩展, 从属, 事件明细, 状态历史, 标识映射, 角色视图, 汇总, 中间): a note (the table card's comment, the representation's `notes`), grain (identifiers, source, and what lineage proves), time semantics and how to read by them (a snapshot 「按单个 dt 分区取数」, a zipper by its validity window), refresh, record scope, producing tasks, deprecation and replacement; one hop of lineage per table |
| A3 带本概念标识的表 | every column, in the tables of any concept, binding one of this concept's identifiers as `identifier` or `foreign_identifier`: table, the table's concept, column, identifier, and how (a self reference is marked). A concept with no table of its own still shows where it can be joined in; a role has no identifier of its own and points to its player |
| A4 属性 | by category (描述, 状态, 度量, 时间): definition, type and unit, code values (value=meaning; for values in a code table, how to look them up; with several code sets, each after its name, 「A：1=…；B：0=…」), every table column that holds it (with its code map; a column consulting code sets in order reads 「先查 A，查不到查 B」, look in A, then B, and one with `code_sets_by: source` reads 「按来源分别查 A、B」, each source in its own; a column with `holds` adds what it stores, 「存含义（zh）或码」 (stores the meaning, in zh, or the code), after the code sets as 「（码值：查 A；存代理键）」; one another table repeats is marked 「冗余（经 via column）」, one repeated from another record of the same concept 「冗余（同一<concept>的另一条记录，经 via column）」), how it is derived |
| A5 关系 | association, composition and generalization read from this concept's side, with cardinality and JOIN count (a self relation's far end reads 「本概念」 with the columns that carry it — a column naming a `relation` only under that one, a column naming none under every self relation — and one with an `inverse_name` reads both ways); JOINs inside a producing task (`source_joins`), when there are any, as 「生产任务内连接 N 次（如 …，填 <foreign key column>）」, apart from the JOIN count; when the count is 0 or could not be taken, what the catalog itself shows: the tables holding both ends (representing one or binding its identifier; a role through its player's identifiers; a self relation only through a self-referencing column realising it) and the relation's `evidence`; an association or composition (not a self relation) ends with what it rests on in the tables: 「承载列：<table.column>…（n 个）」 (the judgement of `fk_without_relation`; a column naming a `relation` counts for that one only), or 「两端之间没有外部标识列，关系只有定义里的说法」 when there is none, or 「本概念没有表」 / 「对端概念没有表」 when an end has no table (not repeated after 「一端无表现表」); the events it takes part in (its role, how many tables the event has); the roles it plays, or — on a role's page — the player it belongs to |
| A6 约束 | the constraints on the concept, its attributes, identifiers and relations, by kind, with strength and status; the expression is followed by the rules a constraint carries (承接规则) and the catalog tables it comes from (来源表, the judgement `catalog query table` uses) |
| A7 治理缺口 | drafted share, unmapped columns, attributes no table holds, state or coded attributes without values, whether the concept has any table; with evidence also the conflicts, bound columns nobody uses and relations no JOIN backs |

Anything that came from the corpus is labelled 「血缘」; without evidence those cells show
「—」 rather than a guess.

`scopes.md` files every `scope` line under a kind of filter by keywords; a line stating two
kinds is listed under both, and one stating none goes to 「其他」. Chinese keywords match
anywhere, English ones as whole words (an underscore separates words, so `is_deleted` says
`deleted`):

| Kind | kind | Keywords (a selection) |
| --- | --- | --- |
| 有效记录/记录状态 | `validity` | 有效, 生效, 状态, `valid`, `active`, `status` |
| 删除/注销 | `deletion` | 删除, 注销, 作废, `deleted`, `cancelled`, `void` |
| 去重/最新 | `dedup` | 去重, 最新, `distinct`, `latest`, `row_number`, `rn` |
| 分区/快照日期 | `partition` | 分区, 快照, `dt`, `ds`, `partition`, `snapshot` |
| 其他 | `other` | none of the above |

The same page lists the tables that declare no `scope`, and the constraints of kind
`business_rule` / `value_domain` that come from a representation's table: their `rules` name it
(`<db.table>#rN`), or their `evidence` or expression cites it. An expression cites a table by its whole name, which may be followed by
`.column`: a rule about `db.t_order_refund` does not cite `db.t_order`.

## Query: `catalog query`

```bash
scope-lineage catalog query out/ontology.json concept 用户
scope-lineage catalog query out/ontology.json table spark_catalog.demo_dwd.dwd_lending_loan_df --json
```

| Kind | Term | Answer |
| --- | --- | --- |
| `concept` | id, name, synonym or term | identity, identifiers, attributes, states, tables, the page to read, and the concept page's one-page overview (`overview`, the same fields as the page) |
| `table` | `db.table` (a catalog prefix is ignored; the bare table name works when one catalog table has it) | the concept it carries, its time semantics and how to read by them (`usage`), the representation's `refresh` (a 刷新 line; none without it), the table comment and `notes`, its record scope, the business rules and value domains coming from it (`constraints`: its `rules` name the table, or its `evidence` or expression cites it), and what every bound column points at, with evidence (a column bound to an attribute carries the attribute's `type`, printed 「；类型 …」); a denormalised column reads `→ 冗余属性 <attribute> of <concept>（经 <via>）`, a self-referencing one names its relation; for a code table (one a code set's `lookup` names), the code sets it holds and how each is looked up (`code_sets`), and when the table is also represented, the representation's answer gains `code_sets`; exit code `0` |
| `column` | `db.table.column` | the attribute or identifier it holds and its concept (an attribute's `type` too, printed 「；类型 …」; a denormalised attribute with its `via`, plus `other_instance: true` when it is another record's of the same concept; a column with `code_sets` lists them in order, each with how it is looked up, and carries `code_sets_by` when it is `source` (the text reads 「按来源分别查 A、B」); one with `holds` says what it stores, 「存含义（zh）或码」, and carries `holds` and `lang`) — or, in a code table, what kind of column it is (code, meaning, surrogate key, filter, validity: `role`) and which code sets it serves — or the identifier it spells; a self-referencing column carries `self_relations` (the self relations it realises: the one its `relation` names, or all of them) |
| `identifier` | id, name or physical spelling | what it identifies, its scope and spellings, the columns bound to it |
| `attribute` | id, name or term | its concept, its `notes` when it has any (printed 「备注：…」), code values (with a `lookup`, `code_set` also carries how and in which table to look them up; an attribute with no `code_set` of its own answers with `code_sets`, the sets its columns name, each shaped like `code_set` plus its `name`), derivation and every table column |
| `related` | a concept's id, name, synonym or term | one hop: relations read from its side (a self relation with an `inverse_name` both ways), events, participants, roles, player, tables, and the tables carrying its identifiers (`carriers`); every relation and event carries `carried_together` (the tables holding both ends) and `evidence`, printed when no JOIN backs it; with JOINs inside a producing task also `source_joins` (the count), printed as 「生产任务内连接 N 次」 apart from `joins` |
| `carriers` | a concept's id, name, synonym or term | every column, in the tables of any concept, binding one of its identifiers: table, the table's concept, column, identifier, and how |
| `scope` | a kind of filter (`validity`/有效记录, `deletion`/删除, `dedup`/去重, `partition`/分区, `other`/其他; the label or either half of it works too) or a keyword | the tables whose scope lines or cited rules state it, each with those lines (and their kinds), the rules and how to read the table |
| `readers` | `db.table` of any table, in the catalog or not (the bare table name works when one table the catalog knows has it) | which catalog tables read it: those whose lineage evidence lists it in `upstream_tables` (`readers`), each with its concept and the metrics whose measure is bound to one of its columns; then, hop after hop, the catalog tables reading those (`further`, each with `via`, the table it reads); for a catalog table also the tables outside the catalog that read it (`outside_catalog`). Without lineage evidence `lineage: false`: it cannot tell |
| `value` | a stored value as the data writes it (when it is none, what a code means) | the columns that hold it: the code sets listing it with the columns they code, a column's `code_map`, the report rows it names (`report`; `adds_up` says whether they add up with the detail rows), and columns where it was read though the catalog lists it nowhere (`matched_by: seen`); read values that mean it (`meaning`) or are the words of that code (`code`), with `means` saying whose word that is; and columns whose values hold it as a part (`part`, those values in `stored`). Each column's `read` says which partitions were read and whether it was there. With no match, `nearest` lists similar values |

Names match exactly, ignoring case and surrounding spaces, in that order (id, then name,
then synonym, then term); nothing is guessed. Table and column names in `table`, `column`
and an `identifier` spelling ignore case too. The text answer is a few lines; for a `concept`
it leads with the same 是什么 / 怎么认出来 / 数据在哪 (记录在 for an event) as the page's overview:

```text
客户 concept:customer · 实体 · 客户与账户 · 已确认（owner）
  是什么：A person the shop has registered, whether or not they ever borrow.
  怎么认出来：客户号：一开始就有，全局唯一（主标识） ✓；认证客户号：assigned when the customer passes identity verification（进入「已认证」状态时），全局唯一
  数据在哪：demo_dwd.dwd_party_customer_info_df（Customer master, one row per …） ✓；demo_dwd.dwd_party_customer_ext_df；另有 4 张表带本概念的标识，分布在 2 个域
  标识符：客户号 id:customer_id（主）、认证客户号 id:verified_customer_no
  属性：性别、注册时间、认证状态
  状态：未认证、已认证
  表：demo_dwd.dwd_party_customer_ext_df（扩展）、demo_dwd.dwd_party_customer_info_df（核心）
  页面：concepts/customer.md
```

For a concept with no table of its own, `carriers` finds where it can be joined in:

```text
带 渠道 concept:channel 标识的表（渠道编码 id:channel_code）
  - demo_dwd.dwd_party_account_map_df（应用账户）：channel_code → 外部标识符 渠道编码
  - demo_dws.dws_lending_loan_summary_1d（借据）：channel_code → 外部标识符 渠道编码
```

`readers` answers "a source table broke or changed: which catalog tables and metrics does it reach",
also for a source table the catalog does not hold:

```text
读 demo_ods.ods_core_customer_df 的目录表（它本身不在目录里）
  直接读：1 张
  - demo_dwd.dwd_party_customer_info_df（客户）
  再往下（读上面这些表的目录表）：2 张
  - demo_dwd.dwd_lending_borrower_df（借款人），经 demo_dwd.dwd_party_customer_info_df
  - demo_dws.dws_lending_loan_summary_1d（借据），经 demo_dwd.dwd_party_customer_info_df
```

A table no catalog table reads in the lineage evidence, and that is not a catalog table itself, has no match;
the text says that not finding it with query does not mean nobody reads it. A `table` or `readers` term without
a database that several tables share has no match, and the result lists them (`candidates`); the text asks for
the database.

`--json` prints `{"query": {"kind", "term"}, "matches": [...]}` for an agent. Exit code: `0`
something matched, `1` nothing did, `2` the file could not be read (`1` too when it is not an
`ontology-json/3` document).

## Search: `catalog search`

`catalog query` only knows the catalog's own names. With a business word or a whole question in hand, `search`
turns it into those names first:

```bash
scope-lineage catalog search out/ontology.json 每个渠道上个月的还款金额是多少
scope-lineage catalog search out/ontology.json loan_no --kind identifier --limit 5 --json
```

Every concept, metric, attribute, identifier, code set and table is one entry; the entries are ranked by how
close they are to the text and the best `--limit` (10 by default) are returned. Each carries its kind, id,
name, a one-line `summary`, where it lives (`where`) and the fields that matched (`matched_in`).
When the text writes out whole one of the entry's registered other names (a term or synonym pointing at it,
not its own name), the entry gains `named_as` listing them, and the text output adds a line saying the
catalog registers that word as its name: a column found by that name is not to be judged again by its own
name. When the word comes from the attribute's `synonyms` and the attribute is not confirmed yet, `named_as_status`
says so and the text marks it 「（草拟，未确认）」. `--table` (`db.table`, repeatable) keeps only entries that live on those tables: attributes,
identifiers and code sets bound to their columns, metrics measured there, the concepts they carry and the
tables themselves. Use it to look for the other parts of a question on the tables that hold the measure;
nothing found there only says those tables register nothing close, not that a table lacks the column.
`--concept` (a concept id, repeatable) keeps only entries that belong to those concepts: the concept, its
attributes and identifiers, metrics on it, code sets coding its attributes and the tables representing it. An
attribute of another concept does not count even when it is bound on one of its tables. With `--table`, only
entries both keep are left.

| Entry | Text that takes part | `where` |
| --- | --- | --- |
| `concept` | name, synonyms, terms referring to it, id, definition | its representation tables |
| `metric` | name, terms, id, definition and filter | the concept it is computed on |
| `attribute` | name, synonyms, terms, id, definition, the names of the columns bound to it, the meanings of their known values and the values written in words | its concept and the bound table columns |
| `identifier` | name, terms, id, physical spellings, notes | the concept it identifies |
| `code_set` | name, terms, id, the meaning of each value, and the values written in words | the columns that store them |
| `table` | table name, table comment, the name of the concept it carries; with `--semantics`, also what the table-semantics document says it is and is good for | the concept it carries |

A value is "written in words" when it has a CJK character or two letters together; `1` or `Y` takes no part. A value that
is a bare number of four digits or more depends on what stands beside the number and on which column stores it:

- with a unit, a currency or a comparison (`5000元`, `大于5000`, `金额5000`), in a range or a decimal, it is no value;
- when the word right beside it is what a column is called (`2001渠道`, `产品编码2001`) and that column stores it, it is a
  value of that column alone, even if it looks like a year or an amount;
- otherwise one that looks like a date (`2024`, `20240131`) or a round amount (up to six digits, ending in two zeros) is
  not matched. The result's `numbers_unclear` says what it looks like (`reads_as`: `date` / `amount`) and which columns
  store it (`stored_in`), for the asker to settle; nothing is said when no column does. Any other number is taken for a
  code, and so is one that is the whole text, is quoted or is called a code (`编码2008`).

When the
text spells out a whole value, or at least three characters that stand for one (the words beside a code, one code of a
cell of several), the entry carries the stored value in `values_named`. When it spells out what a read value means, the
entry carries `values_meant`, each with whose word it is. With neither, a column whose values were read carries
`values_read`: the 8 with the most rows, and in `near` up to 3 that read most like the text -- candidates, not an answer.

A table registered as a report also matches on the report's name, definition and columns, the rows it names and the
names of the metrics it holds.

The match is lexical and needs no extra dependency: Chinese is cut into windows of two adjacent characters, so a
business word matches inside a longer name; letters and digits are cut into words, ignoring case. A match in a
name scores above one in a definition, a rare word above a common one, a name the text spells out whole above
one it only touches. Words that only frame a question are left out of the text first: a two-character
window made only of question and function characters (每个, 多少, 是否, 哪些), one holding a particle such as
的 or 吗, and a few question verbs (统计, 写出, 说明); a window with any other character stays (还款, 个人).
Only the text is filtered, never the catalog.

A question that names two things should list both. A concept's attributes, identifiers and tables are its
members, and one concept can bring many members that each match more words than the other thing's concept.
So once a concept's members hold two places, its next member waits until every concept the text names (in
that concept's own name, synonym, term or id) is listed; the waiting members then follow by score. A text
about one thing, or a `--kind` list without `concept`, has nothing waiting and keeps plain score order; a
column name still finds its attribute or identifier first. The JSON shape does not change.

A deprecated object (`status: deprecated`, or a table whose `table_status` is `deprecated`; the attributes of a
deprecated concept go with it) is no candidate. When the text is close to some, the result gains `deprecated`, the
closest few (3 at most) each with its `replaced_by`, and the text output adds a line saying what to use instead.

When the text asks for a measure, the result gains `like_measures`, the measures close in meaning side by side (after
the entries in the text output): the column whose name reads most like the question comes first, which does not make it
the one asked about. What is asked is read off the end of a measure's name: the end says what kind of number it is
(还款**金额**, 信用**额度**, repayment **amount**), the words before say which. These are close, each with its reason in
`why`:

- its name is the word asked, or a synonym or term registers it;
- it ends the same, and the word before the end stands in its name, its definition or the name of its concept;
- its definition writes the word asked, or the definition of a measure of that name writes this one's name;
- the catalog's `contrasts` says how it differs from a measure of that name;
- it lies on the most read table of a concept the text names and a metric uses it (not looked for without reader counts).

An end alone (金额) also takes one word in common with the rest of the text, unless the end is itself a concept's name
(额度). A text that writes no measure and only asks how much of a concept (多少钱, 合计) gets the measures that add up on
its most read table. A question of how many things there are lists none, and neither does one with a single measure and
nothing to compare.

Those of the asked name come first, then the order is by how many characters or words a name adds to the one asked and by
how many downstream tasks read its table. At most 8 are listed, `total` counts all and `more` the ones left out; when many
share the name, the others keep some places. Each has `id`, `name`, `definition`, `concept`, its most read column
(`column`; the others are only counted, `more_columns`), what a row of that table is (`row`: the table-semantics document's words,
else the grain columns), `time` and the downstream tasks `readers`; where there is material also `contrasts` (how it
differs from another measure) and `repeats_over` (rows that differ only in these columns store the same amount, so a plain
sum counts it again), each marked when not confirmed. It helps compare and says nothing of which is right: being used more
does not prove a definition.

A table the platform profiled and the catalog leaves out is listed in `unmapped` (「没进目录：…」) only when it is related: the
text spells its name, covers at least half of its comment, or shares with the comment a word that no object of the catalog is
called by. Sharing a word the catalog uses itself does not count.

Scores only order the list and are not comparable across searches. `search` offers
candidates; it does not choose for the reader and never changes the catalog: once chosen, take the id to
`query` or `context`.

```text
1. [概念] 借款人 concept:borrower — A customer while they hold at least one loan that is not settled.
   在：demo_dwd.dwd_lending_borrower_df
```

`--kind` is repeatable and keeps only those kinds; `--json` prints `{"query": {"text", "kinds", "limit"}, "hits": [...]}`.
Exit codes: `0` there are candidates (or only deprecated objects are close), `1` nothing is close, `2` the file or the `--semantics` directory cannot be read.

## Context pack: `catalog context`

Writing one query takes two kinds of knowledge at once: from the catalog, what the table carries, its keys and
time columns, and where it joins; from table semantics, how to read the table, what it is not for, what to
watch, and which questions nobody has answered. `context` gives all of it in one answer, taking from the
table-semantics document only the parts a query depends on:

```bash
scope-lineage catalog context out/ontology.json --semantics docs/ \
  --concept 客户 --table demo_dwd.dwd_party_customer_info_df \
  --column demo_dwd.dwd_party_customer_info_df.gender_cd
```

| Option | What it gives |
| --- | --- |
| `--concept` (id, id without its prefix, name, synonym or term; or a metric's id, id without `metric:`, name or term) | definition, identifiers, representation tables, the constraints on it and on its attributes, identifiers and relations, each metric in full (measure and bound columns, aggregation, filter, time window, dimensions, additivity, unit, the text of the constraints it cites, and its `notes` when it has any); a term no concept matches is tried as a metric, and the metric's concept is packed with that metric first, named in `via_metric` (`{id, name}`) |
| `--table` (`db.table`) | catalog side: the concept carried, grain columns and their source, time shape and refresh (the text's 刷新 line adds the cycle the table-semantics document wrote, 表语义写的周期), time columns with their roles, record scope, for each foreign-identifier column the table and column it joins to (`joins`, with the JOINs the corpus showed and where: only the sample JOINs that involve this column -- a JOIN inside a producing task by the column it fills, one between catalog tables by its two sides --, one entry for the same evidence however many relations carry it, `relations` naming them; `count` is this column's own from the build's `by_column`, and a column whose JOINs kept no sample gets a count-only line; a document built before `by_column` counts this column's samples when they are complete, and when the build cut them short says how many JOINs were not sampled (`unsampled`) and that whether they are this column's is not recorded -- with no sample of this column, one line naming the relation's count (`relation_count`) -- rebuild to know), constraints, the names of the metrics on its concept, disagreements between evidence and catalog; table-semantics side (`semantics`): what it is, what one row is, how to read it, scope lines and the rules they cite (with SQL), good for and not for, things to watch, open questions (an answered one with its answer), the downstream tasks and tables that read it, one line per column; and the tables it is produced from (`upstream`, see "Upstream and same source" below) |
| `--column` (`db.table.column`) | the catalog binding (what it points at, definition, the attribute's `type` for a column bound to an attribute -- an identifier, technical or unmapped column has none, so nothing is printed --, unit, code values, derivation, time role, lineage expression, and the bound attribute's `notes` when it has any, printed 「备注：…」); the table-semantics entry for the column: meaning, derivation, branches, code values, what NULL means, what to watch; and the table-level notes and open questions that name this column (an answered one with its answer) |
| `--columns` (`col[,col...]`) | the same as `--column` for columns of the `--table` values, named without the table and separated by commas; needs a `--table`. With one `--table` every name is that table's. With several, a bare name goes to every requested table that has the column (the catalog binds it on the table, or the table's semantics document describes it; case is ignored), `table.col` pins the requested table of that name and `db.table.col` is taken as written; a name already asked is not asked again |
| `--brief` | a short `--table` pack: every catalog fact, what it is, what one row is, how to read it, scope, good for, not for, things to watch, open questions and the text of the cited rules stay; columns are listed by name grouped by category (entries keep `column` and `category`), cited rules lose their SQL, downstream readers are named by the table they write (by their task when they write none), the text lists the first 10 and the total, and a column joining more than three tables that spell the key alike names them on one line; a join column's sample JOINs whose two tables are both outside the catalog are folded into one count (`seen_outside_catalog`, 「另有 n 条产出任务内部的连接证据两边的表都不在目录里」), while a JOIN involving a catalog table is always listed; a column whose table is in the same pack points to the table's notes instead of repeating them |
| `--focus` | with `--column`/`--columns`: each table's watch items, open questions and cited rules narrowed to its requested columns, keeping the items on how the table must be read and every open question; `semantics.focus` (`columns`, `left_out` counts) says what was left out |

`--table`, `--column`, `--columns` and `--concept` are repeatable and can be mixed. A column of a table named by
`--table` comes in full in the same pack, so one call answers the table and the columns a query touches:

```bash
scope-lineage catalog context out/ontology.json --semantics docs/ \
  --table demo_dwd.dwd_party_customer_info_df --columns gender_cd,register_time --brief --focus
```

`--focus` decides by reference, not by reading prose: a watch item names a column through a `column:<name>`
entry in `refs`, an open question through one in `about` (case is ignored). An item that names no column is about
the whole table and is always kept; a table none of whose columns was requested is left whole. An item that
constrains how the table must be read is kept whatever column it names: a `coverage` watch item (which rows the
table holds -- a deletion or state filter it did or did not apply), one naming a grain column (a dedup key), one
citing a `filter` or `dedup` rule; and every open question is kept (an answered one is kept or left out by `about`
as before). A rule carries no column reference of its own, so it stays while a scope line or a kept item cites it
and leaves only with the items that cited it. When anything was left out the text says so in one line,
`聚焦 …：另有 N 条注意 / 规则 / 待确认问题未列出（去掉 --focus 看全部）——注意 n 条、规则 n 条、待确认问题 n 条，都只点名其他字段`,
and when nothing was, `聚焦 …：注意、规则、待确认问题都已列出，没有略去`: a pack saying N more are not listed
never supports "the catalog has none". `--focus` leaves concepts and `--column` answers as they are; `--brief` leaves concepts, and under `--column` only cuts
other names, contrasts and borrowed values short (below).
Provenance in the table-semantics document (`sources`, `confidence`) and the processing steps stay out of the
pack: they say how the table was built, not how to query it; downstream readers and upstream tables are kept,
because "what does a change here reach" and "are these two tables the same numbers" are asked of a table.

**Upstream and same source.** Each table gains `upstream` (in the text a `## 上游` section after 目录): the
tables it is produced from, one entry a table, from two places -- the lineage evidence's `upstream_tables` (the
tables its producing statements read) and the table-semantics document's upstream lines; `evidence` names which
(`lineage`, `table_semantics`), a line the document wrote carries its `role` and `provides` (`--brief` drops
`provides`), and `in_catalog` says whether the table is in the catalog. When other catalog tables' lineage
evidence reads the same table, the entry carries `also_read_by` and the text a line `- 同源：<t>、<t> 也读 <upstream>`.
Two requested tables that read a common table say so in their link (`same_source`, text
`- 同源：两表都读 …（血缘证据）`). With neither place recording any, the text says so; without lineage evidence the
table carries `lineage: false` and the text says the upstream is unknown. Only facts already in the catalog and
the semantics documents; nothing is inferred. For the reverse question, "who reads this table", use
`catalog query <O> readers <db.table>`. A table with no table-semantics document has `semantics` equal to
`{"present": false}` and the text says so -- a reader must be able to tell "nothing to watch" from "nobody
wrote it down". A column only the table-semantics document knows is still answered by `--column`, with an
empty `catalog`.

**An answered question carries its answer.** A table-semantics question whose `status` is `answered` (one
written back with `semantic confirm`, say) also carries `answer`, `answered_by` and `answered_on` -- those the
document has -- under the table and under a named column, and the text gives the answer on the line after the
question as `  - 回答：…（who，date）`. A question not answered is as before. The answer stays under the open
questions rather than in a section of its own; under `--focus` an answered question is kept or left out by
`about`, and the left-out counts are counted as before.

**Three facts that help while a definition is open.** Each is there only when the catalog has it, and is marked
「（目录草拟，未经确认）」 (in the JSON, listed in `unconfirmed`) when the entry it stands on is not confirmed:

- a column's `synonyms` (别名) and `contrasts` (how it differs from which measure). A contrast shows on both measures
  whichever side it is written on; one written on the other side carries `said_by`, and the text says 「（写在对方上）」:
  the sentence speaks from that side;
- a column's `repeats_over`, a table's `repeats` (its measure columns grouped by the columns they repeat over; kept under
  `--brief`) and a metric's `measure.repeats` (the tables on which its measure repeats). The text says
  「只在 … 上不同的几行存的是同一笔数，直接相加会重复」, and 「已核对：不同的行存的不是同一笔数」 for an empty list;
  an unconfirmed one on a grain that cannot be relied on carries `row_unproven`
  (and `duplicate_groups`, told in the text, where the platform counted some) and says to check before adding. A `non_additive` value (days, rates) is told to be read from one row and
  never added (`repeats_additivity` on a column, `additivity` on a table's groups and a metric). Where the
  catalog says nothing the pack says nothing, which is not "does not repeat".

Under `--brief` at most 5 other names and 3 contrasts are shown and the rest counted (`synonyms_more`, `contrasts_more`).

**A column nobody read values of shows the same attribute's values elsewhere.** When a column has no measured or observed
value while another table's column of the same attribute has, the column gains `values_elsewhere`:
`[{column, complete, when, values, more?, readers?, shares_none?}]`, and the text says which table and column they come from, that this
column was not read, and that nothing proves they apply here. They are a lead for querying the column itself before
writing a condition, not this table's values: they never enter `measured` or `seen_values`, and neither `check-sql` nor
`query value` counts them. Only columns that store the thing alike lend (the same `holds`, `lang` and code sets, no
conflicting `code_map`); a measure, a time and a free text do not. Complete lists come first, then reads of a whole table,
then the tables read most; at most two columns of 12 values, under `--brief` one of 8, the rest counted. When the two share
no value, the second carries `shares_none` and the text says that tables hold different values of the attribute.

**A measure's unit against the material.** With `--semantics`, the unit of a `measure` attribute -- on a
column's binding, and on a metric over that measure (`--concept` with a concept or a metric) -- is compared with
the table semantics. The judgement is the attribute's: when any column bound to it has a `unit` in its table's
document, the unit is supported and printed as before. Otherwise the binding or the metric gains
`material_unit`: `{"given": false}` with a unit, printed `单位：<unit>（材料未给，目录所填未经确认）` (the catalog
filled it in, nobody confirmed it); `{"given": false}` with no unit, printed `单位：材料未给`; and
`{"given": true, "units": [...]}` when the catalog has no unit while the material gives one, printed
`单位：<unit>（目录未填）`. An attribute none of whose bound columns a document describes is not judged.
`doc_format` stays `catalog-context/1`. Where such a mark says the material gives no unit, the sentence 「待 owner 确认：单位」 in the
attribute's or metric's `notes` says the same and is left out of the printed notes; every other sentence stays. Without `--semantics` nothing is compared, so an unconfirmed unit
reads like a confirmed one: ask for a metric with `--semantics` too.

```text
# 表 demo_dwd.dwd_party_customer_info_df

## 目录
- 承载概念：客户（concept:customer），表的种类 core
- 粒度：customer_id（proven）
```

**Where a table's constraints come from.** The constraints listed under a table are those on its concept, and
each comes from the tables its `rules` name or that its `evidence` or expression cites (`tables`; the same
judgement `catalog query table`, `scopes.md` and the concept page use, catalog tables only). Under the table each
gets a `relation`, the first that holds: `this_table` (this table is a source); `upstream` (a source is upstream
of this table in the lineage evidence, followed hop after hop through catalog tables: when this table's rows come
from that table the condition is already carried in, when this table only joins it for extra fields it does not
apply -- the evidence does not say which, so the text says both and names the source); `downstream` (done when a
downstream table is built, not here); `unrelated` (no lineage relation, so whether it holds here is not known).
A constraint with a source on each side is listed upstream, and `also_downstream` names its sources that read this table. A `unique` constraint from
upstream gets its own sentence: the table's grain may differ, so uniqueness may not hold. Without lineage
evidence in the catalog the only relations are `this_table` and `other_table`. The text prints one segment a
relation, each line naming its sources. A constraint from another table on an attribute this table binds no column to is not listed
but counted (one from this table's own rules is always listed, so that segment is what `catalog query table` lists) (`constraints_unbound`, `{relation: n}`). An `unrelated` `derivation` on the concept drafted from one table
(how that table computes one of its own columns) is counted too, not listed (`constraints_unrelated_derivations`, an
integer); the text ends that segment with 「另有 n 条是那些表自己的列的算法，未列出；按概念查看可列出全部」. Nothing is left out when this
table's or the source table's lineage evidence names a table without its database (the lineage may break there).
Filters, thresholds, uniqueness and every other kind stay listed. A constraint naming no table is listed as before with
none of these keys. With `--concept`, each constraint names its `tables` too.

**Two or more tables: how they join.** With two or more `--table` values the pack adds one entry per pair of
requested tables (`links`, and a `# 关联 a ↔ b` section after the table blocks), so the agent does not work out the
join, the side that multiplies rows and the filters by itself:

```bash
scope-lineage catalog context out/ontology.json \
  --table demo_dwd.dwd_lending_loan_df --table demo_dwd.dwd_lending_loan_status_his
```

- **Backed pairs** (`pairs`): the column pairs the catalog backs between the two tables -- both columns hold the same
  identifier (`basis: identifier`) or the corpus recorded a JOIN on exactly that pair (`basis: seen_join`, with the
  relation). It is the judgement `check-sql` makes for `join_not_recorded`, read from one shared module
  (`render/catalog_joins.py`), so the advice and the check cannot disagree.
- **How the platform joins them** (`platform`, only when the build had `--table-profiles`): each backed pair has
  `platform_tasks`, how many tasks join on it; `platform` has the `tasks` joining the two tables and the pairs they use
  that the catalog does not back (`unbacked`). A count says how people join. It proves neither a meaning nor a
  cardinality, and an unbacked pair never enters the skeleton.
- **Rows per key** (`sides`): for each table, whether the skeleton's join columns cover its recorded grain --
  `one` (one row per key), `one_once_filtered` (the grain columns left open are a snapshot's partition or a
  zipper's window columns, which the filters below pin), `several` (names the grain columns left open: a SUM / COUNT over the other
  table's columns is inflated), or `unknown` when the catalog records no grain; it is not guessed.
- **Filters** (`filters`): the partition columns of a `snapshot` table (each partition a full copy, so one is read)
  and each zipper's validity columns, grouped as `check-sql` groups them for `missing_partition_filter`;
  the column of an `inner_snapshot` with `copies: many` is a group of its own. One with `unknown` is no filter: the
  skeleton mentions it in a comment.
- **Partitions that are not filters** (`partitions`): `{table, columns, reading, period_columns}` for each table
  whose partition is not a full copy. `reading` is `write_batch` for an `incremental` table -- the partition is the
  batch that first wrote a row, not the day the event happened, so a period is read across partitions -- or
  `unstated` when the representation's `time` is `zipper`, `unknown` or missing. `period_columns` are the columns
  bound `time_role: event_time` (else `business_date`). The text says it in one line, and the skeleton writes no
  partition predicate for these tables.
- **Skeleton** (`skeleton`): `SELECT * FROM a JOIN b ON … WHERE …` with string placeholders (`'<dt>'`,
  `'<as_of_date>'`, `'<period_start>'` / `'<period_end>'`), so it parses, and one comment line per caution. A
  `write_batch` table gets a comment that its partition is the write batch and, when it has exactly one period
  column, `col >= '<period_start>' AND col < '<period_end>'` on it (with several, the comment names them and no
  predicate is written; with none, the comment points at the table's 「取数」). It uses plain `JOIN` and says the join type is
  the writer's choice. Backed pairs are often different paths (a key and a self reference to it, two different
  parties), so they are not all AND-ed: `ON` takes the pair more than half of the platform's tasks use, or
  without one the pair meeting the most grain columns of the two sides, then
  any pair on unused columns that closes a grain column still open (`in_skeleton`); every other backed pair is a
  comment line, an alternative to choose by the question. Four tasks or more are followed as they are.
  Two or three are followed only when the catalog shows their pair is no coarser than the one the grain gives: it
  meets as many grain columns, and its identifier is the same or names something that belongs to one instance of the
  other's (a loan to one contract). When the catalog cannot tell, the join stays and the counts are still said.
- **No backed pair**: the entry says so, gives no skeleton, and lists in `bridges` the catalog tables that have
  backed pairs with both (one hop, names only; no longer paths are searched).

```text
# 关联 demo_dwd.dwd_lending_loan_df ↔ demo_dwd.dwd_lending_loan_status_his

- 目录支持的关联列对（与 check-sql 的判断相同）：
  - demo_dwd.dwd_lending_loan_df.loan_no = demo_dwd.dwd_lending_loan_status_his.loan_no：同一标识 借据号（id:loan_no）（骨架的 ON 用这一对）
  - demo_dwd.dwd_lending_loan_df.orig_loan_no = demo_dwd.dwd_lending_loan_status_his.loan_no：同一标识 借据号（id:loan_no）
- demo_dwd.dwd_lending_loan_df 一侧：粒度 loan_no；骨架的关联列覆盖了粒度，每个关联键一行
- demo_dwd.dwd_lending_loan_status_his 一侧：粒度 loan_no、start_date；骨架的关联列没覆盖 start_date，按下面的过滤钉住（分区取一个值、拉链取一个时点）后每个关联键一行
- 要过滤：demo_dwd.dwd_lending_loan_status_his 按拉链有效期列 start_date、end_date
```

```sql
-- 关联方式（JOIN、LEFT JOIN 等）由写 SQL 的人决定：目录不说明该用哪一种
-- b（demo_dwd.dwd_lending_loan_status_his）要按粒度里的 start_date（拉链有效期列）钉住（分区取一个值、拉链取一个时点）才每个关联键一行，否则对上多行
-- 另一对有目录依据的关联列：a.orig_loan_no = b.loan_no（同一标识 id:loan_no）；可能是另一条关联路径，意思不同，按问题替换或补进 ON，不要不加判断地 AND 上
-- 拉链有效期的开闭（> 还是 >=、未失效的结束日期怎么写）以表的约定为准
SELECT *
FROM demo_dwd.dwd_lending_loan_df a
JOIN demo_dwd.dwd_lending_loan_status_his b
  ON  a.loan_no = b.loan_no  -- 同一标识 id:loan_no
WHERE b.start_date <= '<as_of_date>'
  AND b.end_date > '<as_of_date>'
```

A single `--table` gets no `links`. A table with a partition column carries `partition` (`{columns, reading,
period_columns}`, `reading` also `full_copy` for a snapshot), and its 「目录」 block says beside the time columns how
to read it: 「每个分区一份全量，只取一个分区」, 「写入批次，不是事件日期，按事件时间列 … 过滤时段」, or that the catalog does
not record which (read the 「取数」 line).

`--json` prints `catalog-context/1`: `{"doc_format", "query", "concepts", "tables", "columns", "missing"}`, plus `links` with two or more tables;
names that were not found are listed in `missing`; `query` also carries `"brief": true` and `"focus": true`
when those options were given, and `query.columns` lists `--columns` as `db.table.column` after `--column`.
A `--columns` name no requested table has is listed once in `missing` with the tables tried
(`{"kind": "column", "term", "tables"}`); a metric whose `on` is no concept of the catalog, as
`{"kind": "concept", "term", "metric": {id, name}}`. Exit codes: `0` at
least one was found, `1` none was, `2` no option was given, `--columns` without a `--table`,
`--focus` without a column, or the file or the `--semantics` directory cannot be read.

## SQL check: `catalog check-sql`

`search` and `context` tell an agent what to query; nothing checked the query it then wrote. `check-sql`
parses the SELECT statements, and the query inside `INSERT ... SELECT` and `CREATE TABLE ... AS SELECT`
(the table written is not a read), with the lineage parser (same dialect, same text repairs, same qualification;
CTEs, subqueries, UNION branches and table aliases resolved to physical tables) and compares them with the
built ontology:

```bash
scope-lineage catalog check-sql out/ontology.json query.sql
echo "SELECT l.loan_no FROM demo_dwd.dwd_lending_loan_df l" | scope-lineage catalog check-sql out/ontology.json - --json
```

Every rule fires only on what the catalog and the query together settle; where they cannot tell, it says
nothing or says `info`:

| Rule | Severity | Fires when | Stays silent when |
| --- | --- | --- | --- |
| `table_not_in_catalog` | info | a physical table has no representation | the table is represented (a CTE name is never taken for a table) |
| `unknown_column` | error | a column is not bound on a table whose column list is complete: the table card count `evidence.representations[t].declared_columns` (`build --tables`) is present and equals the bound columns | the column is bound; the table's list is not known to be complete (then `column_unchecked`) |
| `column_unchecked` | info | a column is not bound on a table the catalog binds only partly, or that has no table card | -- |
| `join_not_recorded` | warning | judged once per JOIN between two reads (JOIN ON, or WHERE across two aliases): none of its equality pairs binds the same identifier (`identifier` / `foreign_identifier`) or appears in a JOIN the corpus evidence recorded; one finding lists every pair asked and the pairs the catalog records between the two tables | at least one pair is recorded (the others, such as a date or an environment, only narrow the join); a pair has a side that reaches no single physical column, or that the catalog does not bind |
| `join_differs_from_platform` | info | a JOIN the catalog backs, on other columns than the pair more than half of the platform's tasks joining the two tables use (the pair the context pack's skeleton takes, two or three tasks counting only for a pair no coarser); the message gives both counts | the build had no `--table-profiles`; no pair has a majority, or only two or three tasks use it and the catalog does not show it to be no coarser; the JOIN holds that pair, or another used as often |
| `missing_partition_filter` | warning | a read of a `snapshot` table with a `time_role: partition` column (each partition a full copy), or a zipper's `valid_from` / `valid_to` columns, has no WHERE or JOIN ON predicate on any column of that group anywhere in the statement that reaches this read | any column of the group is used in a predicate that reaches the read (through a CTE too); the table has no such time role; the partition of an `incremental` table (the write batch: a period is read across partitions), of a zipper, or of a table whose `time` is `unknown` |
| `fan_out_unaggregated` | warning | a SUM or COUNT (not DISTINCT, not windowed) over columns of one directly read table A, while a table B read directly in the same SELECT and joined to A has a recorded grain that the join columns plus B's predicate-pinned columns do not cover; only B decides, A's own grain does not matter | B's grain is covered by the join columns and pinned columns (a zipper's window pins its start) or by the GROUP BY; B is reduced in a subquery first; a SEMI / ANTI join; `COUNT(*)`; B has no recorded grain |
| `measure_repeated` | warning | the binding of a column a SUM adds up lists columns in `repeats_over` (rows that differ only there store one and the same figure), and one of them is neither held to one value nor grouped by, nor were the rows reduced to one a figure first; a subquery that merely leaves the column out, without deduplicating, keeps every row and is reported too | held to one value; grouped by it; grouped away in a subquery first, or left out of a SELECT DISTINCT (a deduplicating UNION counts too); MAX / MIN, COUNT, SUM(DISTINCT) and window aggregates are not judged |
| `measure_repeat_unchecked` | info | four cases. Beside its own object, the grain holds another object of the same kind (a binding with `self_reference`, such as the loan this one was turned into), no `repeats_over` is written, and the query never mentions it or only kept one row of the two objects together: the figure may be the other object's, stored on each row that points to it; names the column (`catalog.linked`), asks to read first whose figure the column holds, and for both statements: the plain sum, and each object counted once (`catalog.keys`, with the number of groups whose MIN and MAX differ). `repeats_over` is there but it cannot be settled: the column has a condition or grouping that cannot be read, or a window is on the way. There is no `repeats_over` (nobody knows whether the figure repeats): beside an identifier, the grain has an attribute column that is neither a time nor a measure, and the query never mentions it; says what a row of the table is and gives the form that counts each figure once (`catalog.keys`, plus the columns that keep the figures apart), to be answered beside the plain sum; it first asks which of the open columns do keep them apart (an instalment number: when all do, the plain sum is right). With `--semantics`, when several such columns are left, the platform counted no repeated row key and the table's document has an `open` question on what tells the rows apart (its `about` names the object's identifier together with one of these columns), the message lists the question ids (`catalog.questions`), no longer lets a column's name settle it, and asks for both forms, with the groupings written out. The platform counted several rows of the recorded row key (`key_uniqueness` is `duplicates`) and the rows reach the SUM as they are: the message gives the number of such keys (`catalog.duplicate_groups`), both readings -- the recorded grain lacks a column and the plain sum is right, or one figure is stored several times -- and the query that tells them apart; a query that kept one row of that key, or of something coarser, by `ROW_NUMBER` is told too (`catalog.kept_one_row`), being too low when the grain lacks a column; so is one that kept one row by columns outside the key (`catalog.kept_by`), which takes them for the row key, but not one numbered by the key together with another column; a key with empty values does not count | the finding above on the same column; with no `repeats_over`: an empty `repeats_over` (known not to repeat), a confirmed `additivity` (`additive` / `semi_additive`) or a confirmed metric that sums the measure, a grain of identifiers alone, a column bound as `technical`, any condition or grouping that uses the column, a table registered as a report |
| `report_view_not_fixed` | warning | a SUM, COUNT or AVG over a column of a table registered as a report that has several layouts (`fix`), and the query pins none | the column is pinned to one value, or grouped by |
| `report_rows_overlap` | warning | the same aggregates add up rows that are not all in one `additive_rows` group; lists those rows and a condition that works | the rows selected are in one group, or a single row; grouped by the row column; DISTINCT, windows, MAX / MIN |
| `report_rows_unchecked` | info | one of the two above would be reported, but the column also has a condition or grouping that cannot be read (a function, a subquery, a join to another table) | -- |
| `code_value_unknown` | warning | a column whose binding or attribute lists code values is compared with `=` or `IN` to a literal not among them; lists the values, and says whether the partitions read hold it | the value is listed (`1` matches `'1'`); the code set's values live in a lookup table; the column stores meanings or keys (`holds`) |
| `free_text_compared` | warning | a column whose attribute is `free_text` compared with `=` or `IN`: its other spellings are missed | another condition such as `LIKE`; the attribute is not `free_text` |
| `unreplaced_parameter` | warning | a WHERE, JOIN ON, HAVING or CASE condition still holds a parameter nobody replaced, also inside a function. In quotes: `${…}`, `$[…]`, `{{ … }}`, `#{…}`, `@@{…}`, `%(…)s`, or the whole value is `$name` or `{name}`; without quotes: `${…}`, `{{ … }}`, `@@{…}`, `$name`, `:name`, `?`. One finding a statement, listing each place. Fill it in to run the query; in a scheduled query handed over for review it is normal | the parameter is outside a condition (a value handed on, a table name, an ordering). An unquoted one with arithmetic in it (`dt = ${yyyyMMdd-1}`), and an unquoted `#{…}`, `$[…]` or `%(…)s`, stop the whole query from parsing, which is reported as a parse error. The value is not judged as a code value either |
| `placeholder_value_compared` | warning / info | a column is compared with `=` or `IN` (`NOT IN` too) to the filler `'待确认'`: as written it matches no row, or excludes none. A warning that lists them when the column has values whose meaning is known (code values, a `code_map`, or values read in the data that the dictionary or a platform-registered dimension table explains); an info when it has none | a real value follows the placeholder comment |
| `value_not_seen` | info | a column whose values the catalog does not list, compared with a value absent from what was read; names the partitions read | no read saw every value; the column has codes (then `code_value_unknown`) |
| `identifier_codes_unconfirmed` | warning | two columns joined as one identifier, one of them spelt with `codes_unconfirmed` | both sides are one column of one table; no such mark on the spelling |
| `partition_value_format` | warning | a partition column (`time_role: partition`) compared with a date literal whose shape (`yyyyMMdd` or `yyyy-MM-dd`) differs from the column's shape in the table semantics: the one shape every literal compared with that column there shares, or, with no such literal, the one date pattern the column's own entry writes | no `--semantics`; no shape or several shapes found; the literal is not a date |
| `inner_snapshot_added_up` | warning | a SUM, COUNT or AVG adds up rows of a table whose `inner_snapshot` says `copies: many`, and nothing holds the column that tells the copies apart to one value or groups by it | held to a literal, or equal to an expression or subquery that reads no other column of the query; grouped by it; rows listed, not added up; MAX / MIN; window aggregates are not judged |
| `inner_snapshot_unchecked` | info | the same, but it cannot be settled: the column has a condition whose values cannot be read (a range), what is added is a computed column or a bare name among several sources, a COUNT DISTINCT, subtotal rows of GROUPING SETS, ROLLUP or CUBE leave the column out, a window reads the column (it may keep the latest copy of each record), or the catalog says `copies: unknown` | as above; a subquery that takes only this column and the partition (it looks up which copies exist); the table already has the finding above |
| `pending_definition` | info | the query holds a `待确认` placeholder (below); written right after `<column> <op>` or `<column> IN (`, it carries the physical table and column that column reaches | the comment does not start with `待确认` and a colon; the marker is inside a string |

Where the full column list lives: the built document records a table's columns only as its bindings, and a
catalog may bind some of a table's columns and not others. The only statement of how many columns a table
has is the table card count that `build --tables` attaches, so without it `unknown_column` never claims a
column is absent. With no `repeats_over` the note is kept narrow: most sums over a table with several grain
columns are right, and a note on each would teach the reader to skip it. The price is that a figure repeated
over two identifiers (an order's amount on every item line), or over a column bound as `technical`, goes
unmentioned; write `repeats_over` on the binding to have it reported. `missing_partition_filter` reads `time_role` and the representation's `time` only: a `dt` column
bound as `technical` without a time role is not taken for a partition, however it is named. A partition whose form
the catalog leaves `unknown` gets no finding at all, not even an `info`: an agent acts on every line it reads, and a
line that cannot say whether a partition predicate is needed pushes it to add one; `context` says in that case to
follow the table's 「取数」.

```text
# 第 1 条语句
- 错误 [unknown_column] 表 demo_dwd.dwd_lending_loan_df 没有列 loan_amount：目录按表卡记录了它的全部 8 列。
- 警告 [code_value_unknown] demo_dwd.dwd_lending_loan_df.loan_status 与 '5' 比较，但目录列出的取值里没有它。可用的值：1=normal、2=overdue、3=settled、9=待确认，疑似核销。
```

`--json` prints `catalog-sql-check/1`: `{"doc_format", "statements", "tables", "placeholders", "findings"}`; each finding has
`rule`, `severity`, `statement` (its position in the script, from 1), the `table` / `column` / `alias` it is
about, a Chinese `message`, and in `catalog` what the catalog records instead (its columns, the recorded join
pairs, the time columns, the many side's grain, the valid values). Statements holding no query at all are
skipped. Exit codes: `0` no error or warning (info allowed), `1` at least one error or warning, `2` the
ontology or the SQL file cannot be read, the SQL does not parse strictly (the message gives the line, the
column and the text around where parsing broke), or it holds no query.

### Placeholders for a missing definition

For a business word the catalog does not define (what counts as "reached", which code values mean "not
contacted", how a category is decided) the agent writes the best founded reading as a condition that runs, and
leaves a placeholder in the query saying which definition is missing. A placeholder is a comment starting with
`待确认` and a colon (`:` or `：`), written beside a predicate or value, with real values after it:

```sql
SELECT COUNT(*) AS cnt
FROM demo_dwd.dwd_party_customer_info_df c
WHERE c.dt = '2024-01-31'
  AND c.gender_cd IN (/* 待确认：性别码除 F、M、U 外还有哪些值 */ 'F', 'M')
  AND c.verify_status = /* 待确认：「有效客户」指已实名的客户吗；这里按已实名（1）算 */ '1'
```

`check-sql` lists each one under `placeholders` in its result (`statement`, `text`, `written`, `table`,
`column`) and gives one `pending_definition` finding (info) each; the exit code does not change. When the
placeholder sits right after `<column> <op>` (`=`, `<>`, `!=`, `<`, `>`, `<=`, `>=`) or `<column> IN (`,
`written` is the column as written and `table` / `column` the one physical column it reaches through
aliases, CTEs and subqueries; a placeholder before the predicate, after the value, beside `1 = 1` or after an
expression is tied to no column, and neither is a name reaching two tables (or a bare name in a scope with
two sources). The comments are read from the token stream, not the tree: sqlglot attaches a comment to a
nearby node (`/* … */ 1 = 1` lands on the whole `AND`, `, /* … */ 'v' AS c` on the projection before it),
so the tree cannot say what it sits next to; the gaps between tokens hold only whitespace and comments, so
the same words inside a string are never read as a placeholder. A `--` line comment counts too.

## Missing definitions: `catalog pending`

A placeholder lives only as long as the conversation, and the same gap is hit again next time. `catalog
pending` keeps them in an append-only JSON Lines file for the catalog's owner:

```bash
scope-lineage catalog pending add pending.jsonl --from-sql query.sql --question "一月底有多少女性和男性客户"
scope-lineage catalog pending add pending.jsonl --missing "注销的客户算不算" --question "上月新增客户数" \
  --table demo_dwd.dwd_party_customer_info_df
scope-lineage catalog pending list pending.jsonl --ontology out/ontology.json --semantics semantics/ [--json]
```

`add` appends one `catalog-pending/1` line per missing definition: `--missing` (with `--term` for the
business word itself, `--table`, `--column`, `--proposed` for a proposed definition) writes one line;
`--from-sql` writes one per placeholder of the SQL file (a placeholder tied to a column records that column
and its table, one tied to nothing every table its statement reads). Both need `--question` (the question
as asked); the date is `--date`, or today when it is not given (taken in that one place, the command line).
Existing lines are never rewritten.
`--gap-type term` (with `--missing` only) marks the line as a word: the asker's name for a catalog object,
with `--proposed` written as `word = object id`. It is written as the line's `gap_type`; the `list` item
carries `gap_type` too (an untyped item has no such key, so the output is as before), and the text output
adds a 「类型：说法」 line. The owner adds a confirmed word to the catalog's `terms`; the tool never writes
the catalog. Exit codes: `0` appended; `1` the SQL has no placeholder, or a
placeholder says nothing (nothing written); `2` bad options, an input cannot be read, or the SQL does not
parse.

```json
{"doc_format": "catalog-pending/1", "date": "2026-11-20", "missing": "性别码除 F、M、U 外还有哪些值", "question": "一月底有多少女性和男性客户", "tables": ["demo_dwd.dwd_party_customer_info_df"], "columns": ["demo_dwd.dwd_party_customer_info_df.gender_cd"], "source": {"sql": "query.sql", "statement": 1, "written": "c.gender_cd"}}
```

`list` folds the lines naming the same missing thing into one item (text equal after NFKC, case folding and
collapsing whitespace -- no fuzzy merging), most hit first, with the questions behind it, the tables and
columns, proposed definitions, dates and line numbers. With `--semantics` it marks the questions a
table-semantics document records `about` the same column (with their `status`); with `--ontology`, the
catalog objects whose own name, synonym, term or id now is the item's text or term -- so the owner sees
which entries are answered. It records and reports; it never edits the catalog or decides a definition.
`--json` prints `catalog-pending-list/1`. Exit codes: `0` every line read; `1` some line is not a
`catalog-pending/1` entry (the rest are still listed); `2` an input cannot be read.

```text
# 待确认的定义：4 条记录，3 项

## 1. 注销的客户算不算（2 次）
- 问到它的问题：一月底有多少女性和男性客户；上月新增客户数
- 涉及：demo_dwd.dwd_party_customer_info_df
- 记录日期：2026-11-20 至 2026-11-21（第 2、3 行）
- 表语义：这一项没有指明列，无法对照已记录的问题
- 目录还没有同名对象

## 2. 性别码除 F、M、U 外还有哪些值（1 次）
- 问到它的问题：一月底有多少女性和男性客户
- 涉及：demo_dwd.dwd_party_customer_info_df.gender_cd
- 记录日期：2026-11-20（第 1 行）
- 表语义已记录的问题：demo_dwd.dwd_party_customer_info_df q1（open）性别码值除了 F、M、U 以外，还会不会出现其他值？
- 目录还没有同名对象

## 3. 豁免（1 次）
- 问到它的问题：上月豁免了多少罚息
- 提议的定义：罚息减免记录
- 记录日期：2026-11-21（第 4 行）
- 表语义：这一项没有指明列，无法对照已记录的问题
- 目录现在有同名对象（核对是否已回答）：[概念] 豁免 concept:fee_waiver
```

The owner answers an item with `reply`, which is one more line appended to the same file; existing lines
are still never rewritten:

```bash
scope-lineage catalog pending reply pending.jsonl --missing "注销的客户算不算" \
  --reply "不算：注销的客户不进新增" --status answered [--by owner] [--date 2026-11-23]
scope-lineage catalog pending list pending.jsonl [--status active|open|answered|resolved|rejected|all]
```

```json
{"doc_format": "catalog-pending/1", "kind": "reply", "date": "2026-11-23", "missing": "注销的客户算不算", "reply": "不算：注销的客户不进新增", "status": "answered", "by": "owner"}
```

`--missing` finds the item by the same rule `list` groups by (NFKC, case folding, collapsed whitespace);
when no entry names it nothing is written and the exit code is `1`. `--status` is one of `answered` (a
definition is given, the catalog does not carry it yet), `resolved` (the catalog carries it) and `rejected`
(it will not be defined); the last two close the item. `--reply`, `--missing` and `--by` must fit on one
line: blank, a line break or a control character, or longer than the limit (2000 characters for `--reply`
and `--missing`, 100 for `--by`) is refused with exit code `2`, as are a bad date and a file that cannot be
read or written. A reply is not a hit: it adds no count, no question and moves no date.

`list` gives every item its latest reply (by line) and status (`open` when none); the default `--status
active` leaves out the closed items and says under the heading how many there are. In the text each item
gains a line 「状态：已答复（date, by, line N）：reply」; in `--json` each item gains `status` and `reply`
(`{reply, status, by, date, line}` or `null`), and the report `replies` (reply lines read), `status` (the
filter) and `closed` (closed items the filter left out). For a file without replies (and a `--status` that
is not a reply status) the text and the JSON are byte for byte what they were. A malformed reply line is
reported as a line that cannot be read, like a malformed entry (exit `1`), and so is a reply naming no
entry. Older versions read a reply line as a line they cannot read. The service's question board counts a
pending item with a reply as answered (the reply's own status is in `reply`); the service has no endpoint
that writes a reply -- replies are written on the command line.

## Serving the answers: HTTP and MCP

`search`, `context`, `query`, `check-sql` and `pending list/add` can also be answered by a long-running
server instead of the command line. The servers live in this repository's [`service/`](../../service/README.md)
directory, packaged separately (`scope-lineage-service`); the core package gains no dependency from them. The
HTTP server uses the standard library only and binds `127.0.0.1` by default; the MCP server speaks stdio,
built on the official Python SDK. Both call the very functions the command line calls
(`scope_lineage.cli_catalog_answers`), so the same input gets the JSON `--json` prints, and the exit codes keep
their meaning (found / nothing found / input unusable). Neither runs SQL; the only file either writes is the
pending file it was started with. A file that changes on disk is read again on the next request, with no
restart.

```bash
pip install -e . -e service
scope-lineage-service http out/ontology.json --semantics semantics/ --pending pending.jsonl
scope-lineage-service mcp out/ontology.json --semantics semantics/
```

The HTTP server also serves a read-only browse page at `/` (open `http://127.0.0.1:8765/` in a browser):
domains, concepts, metrics and tables; a concept's neighbourhood drawn as a graph with the join conditions of
each relation; a table's catalog facts beside its table-semantics document; and a board of the open questions
(the table-semantics documents' and the pending file's). Lists arrive a page at a time, so a large catalog
is never sent whole. The page is built on browse answers in
`scope_lineage.cli_catalog_answers` (`browse_index`, `browse_list`, `neighbourhood`, `table_semantics`,
`table_units`, `questions`) that no command prints: the command line keeps `query`, `context` and `render` for
the same facts. The home view shows the 「用之前先看」 summary of `index.md` and, with `--semantics`, the table
list carries the 「按表看」 columns: both come from the functions that write `index.md`, so the numbers are
the same as `catalog render --docs` gives for the same documents; the list stays in name order unless the
reader sorts it by one of those columns.

An answered table-semantics question on the board carries `answer`, `answered_by` and `answered_on` too. A
browse page that holds answers and notes not yet written back to the documents may hand them to `context` and
`questions` as `page_states` (no command flag): a mapping keyed by `(table, question id)` whose value is
`{"written": false}` (an answer the page overlaid, not written back) or a page note `{"kind", "reason", "by",
"date"}` (with an optional `choice`, `yes` / `no`, and `to` for a redirect). A question noted `partial`,
`deferred` or `redirect` stays `open` and gains `page`; one noted `invalid` or `not_applicable` gets the
status `set_aside`, with `page` too. In the pack's text an answer from the page reads
`回答（页面填写，尚未写回）：…`, the first three notes follow their question in parentheses, and a set-aside
question is listed after the open ones, one line each, as `已搁置：…（reason）`. The board takes the status
filter `set_aside` only when given `page_states` (even an empty one); `all` includes those items, and the
counts and concept facets follow the status filter as they do for the others. The documents gain no key;
without `page_states`, or with an empty one, every output is what it was before they existed (apart from the
answers of answered questions). A note on a question the document already answers has no effect: the
document's answer stands.

A page may also answer a question with a structured value, and `overlay_answers` applies the three shapes a
page produces besides `question:<id>`: `summary.row` with an object of exactly `unique` and `grain_columns`,
`column:<c>.meaning` with a text, and `column:<c>.code_values` with one `{value, meaning}` object (never a
list, which would replace every code value of the column); any other shape -- an observation, a row text, a
row object with other keys -- is refused with `ONLY_PAGE_TARGETS`. With `indexed=True` each refusal carries
`index`, the entry's position, so a caller can tell which of its records a refusal belongs to (a structured
target does not name its question). The overlay has no groups: entries are applied one by one, as `semantic
confirm` applies them. `page_states` then also takes `(table, slot)` keys -- `row`, `column:<c>.meaning`,
`column:<c>.code_values:<value>` -- whose value is `{"written": false}` only; the pack marks the row
`written: false` and a column `unwritten: ["meaning", "code_values:<value>", ...]` (under a table and under a
named column), and its text adds `（页面填写，尚未写回）` after the row, `（页面填写，尚未写回：含义、码值 'X'）` after
the column's line, and the mark after a named column's meaning and code values. Without slot keys nothing
changes.

The page keeps a record's two entries (the structured slot and the `question:` entry that closes the
question) together: when either is refused, neither is overlaid. `semantic confirm` does not: replaying an
exported file under `--require-asked`, a question that was rewritten leaves its `question:` entry unmatched,
while the structured entry, addressed by column name, still applies. Read the unmatched list of the replay.
The service's browse page answers this way (行粒度 / 列含义 / 码值 beside a sentence); its record file, guards and
export are described in [service/README.md](../../service/README.md).

Started with `--ask`, the page also gets an ask panel: a model on the server answers a data question by the
skill's `catalog-answers.md` walk, with the answers above as its only tools, and the page shows the steps, the
SQL, the basis of each condition and each 待确认 placeholder. A gap is recorded only when the asker agrees:
the model has no tool that writes the pending file, and 「记入待确认」 beside a placeholder appends a line only
when the asker clicks it (a definition is optional; a gap the file already holds is not appended again, the
page says 「已有人记过」). It never runs SQL; it costs money and sends catalog text to the model provider, so it is off
by default. `--ask-models FILE` lists several models -- Anthropic, or any endpoint speaking the OpenAI Chat
Completions API, such as a privately hosted model -- and the asker picks one per question; keys come from
environment variables the file names. See [service/README.md](../../service/README.md).

## Drafting: `catalog digest` and `catalog merge`

Once a batch of tables has [table semantics](table-semantics.md) (`table-semantics/1`), a
catalog can be drafted from them without an ad-hoc script each time:

1. `catalog digest` condenses the table semantics into drafting material and, against an
   existing catalog, names the tables and columns it does not cover yet;
2. a person or a model drafts the concepts and relations from it (`concepts/`,
   the `relations` and `identifiers` files); a fragment cannot add a concept or change an
   existing identifier, so every new concept the groups need (an event with its time
   attribute), every new identifier and every new spelling of an existing one is written
   here, and so is every attribute of one group's concept that another group's tables will
   reference (a name or status column beside a foreign identifier column, say). A fragment adds
   attributes only to its own group's concepts: an attribute of another group's concept that
   the catalog lacks goes in the fragment's `notes`, the column is bound to an attribute of its
   own concept for now, and after the merge it becomes a `foreign_attribute`;
3. the tables are split into groups and each group gets one fragment (`catalog-fragment/1`):
   attributes, code sets, constraints, terms, and each table's representation with its
   column bindings;
4. `catalog merge` merges the fragments into a copy of the catalog, reports conflicts,
   validates the result and prints a coverage report;
5. `catalog build` / `catalog render`, then the owner reviews.

The agent skill's full workflow and the fragment prompt are in
`skills/scope-lineage-ontology/references/catalog-fragment-prompt.md`.

### `catalog-fragment/1`

A fragment is what drafting one group of tables produces. Every item has **exactly** the
shape of the catalog file it lands in (the schema's item definitions are copies of the
catalog schemas', and a test keeps them equal), so a merge moves items and never
translates them. The "merged into" column names files by their stem: a file the catalog has
keeps its form (`.yaml` / `.yml` / `.json`), and a new one takes the form of the manifest
`catalog.*` (step 4 of `catalog merge` below).

| Key | Holds | Merged into |
| --- | --- | --- |
| `doc_format` | `catalog-fragment/1` (required) | — |
| `group` | the group name: lower-case letters, digits, `_`, `-` (required) | new representations go to `mapping/<group>.*` |
| `attributes` | `{"concept:<id>": [attribute, ...]}`, shaped like a concept's `attributes` | the `concepts/` file that declares the concept |
| `code_sets` | code sets, shaped like the `code_sets` file's items (with `lookup` when the values live in a code table; a dictionary defined inline in a task's `VALUES` / `CASE` is written as `values`, with the task named in `evidence`, never as `lookup`) | `code_sets.*` |
| `identifiers` | identifiers, shaped like the `identifiers` file's items; only ones that are really missing | `identifiers.*` |
| `constraints` | constraints, shaped like the `constraints` file's items; only ones with evidence | `constraints.*` |
| `metrics` | metrics, shaped like the `metrics` file's items | `metrics.*` |
| `terms` | terms, shaped like the `terms` file's items | `terms.*` |
| `representations` | representations and bindings, shaped like the `mapping/` files' items | `mapping/<group>.*` |
| `reports` | reports, shaped like the `reports/` files' items | `reports/<group>.*` |
| `notes` | questions or conflicts for the owner, as a list of text | printed in the merge report only |

The example
[`examples/catalog-fragments/disbursement.json`](../../examples/catalog-fragments/disbursement.json)
adds a disbursement table to the demo catalog (an excerpt):

```json
{
  "doc_format": "catalog-fragment/1",
  "group": "disbursement",
  "attributes": {
    "concept:disbursement": [
      {"id": "attr:disbursement.pay_method", "name": "放款方式", "definition": "How the money reached the borrower.", "category": "descriptive", "type": "string", "code_set": "code:pay_method"}
    ]
  },
  "code_sets": [
    {"id": "code:pay_method", "name": "放款方式", "values": [{"value": "BANK", "meaning": "bank transfer"}, {"value": "WALLET", "meaning": "in-app wallet"}]}
  ],
  "representations": [
    {
      "table": "demo_dwd.dwd_lending_disbursement_di",
      "concept": "concept:disbursement",
      "kind": "event_detail",
      "grain": {"identifiers": ["id:disbursement_txn_no"], "source": "inferred"},
      "time": "incremental",
      "table_status": "active",
      "bindings": [
        {"column": "disburse_txn_no", "to": "identifier", "ref": "id:disbursement_txn_no"},
        {"column": "pay_method", "to": "attribute", "ref": "attr:disbursement.pay_method"},
        {"column": "remark", "to": "unmapped"},
        {"column": "dt", "to": "technical"}
      ]
    }
  ],
  "notes": ["remark holds free text; is any of it a business attribute?"]
}
```

The schema is `scope_lineage/schemas/catalog-fragment.schema.json`.

### `catalog digest`

```bash
scope-lineage catalog digest out/semantics [--catalog examples/catalog-demo] \
  [--lineage out/lineage [--schema examples/metadata]] [--tables out/tables/tables.json] \
  [--only demo_dwd.dwd_party_customer_info_df ...] [--packets out/packets] \
  [--confirmations out/confirmations] [--leads] --out out/digest
```

Reads every legal `table-semantics/1` document in the directory (the toolchain's own
documents, such as a confirmations file, are passed over; a document that fails its schema
is skipped with a line on stderr) and writes `digest.md` and `digest.json`
(`catalog-digest/1`) in table order. One section per table:

- the one-line summary, and the concept and representation kind the document names;
- what a row is, the grain columns (with their source and whether they are unique), the
  time semantics (`snapshot` / `incremental` / `zipper`) and how to read it, the scope;
- identifier, foreign-identifier, state, time, measure and descriptive columns (each with
  its meaning, and its codes when it has them; in `digest.json` also its `derivation`
  -- or `branches`, `[{branch, text}]`, when write branches compute it differently --,
  `null_meaning` and `watch` when the document has them, and with `--tables` — a
  `tables.json` from `scope-lineage tables` — its physical `type`); technical columns by
  name only;
- the table's `rules` (`[{id, kind, text}]`, `- Rule r1 (filter): ...` in `digest.md`); a
  constraint that carries one names it `<db.table>#<id>` in its `rules`;
- the tables it is built from (with their role) and the tables that read it; what to watch
  and the open questions;
- the answered questions with their answers (`answered_questions`: `[{id, text, answer}]`,
  plus `answered_by` and `answered_on` when recorded; `- Answered q1: <question> -> <answer>
  (<by>, <on>)` in `digest.md`). A table with no answered question has no such key and no
  such line. Only answers written into the documents (`semantic confirm`) count: an answer a
  browsing page still holds in its record file is not read.

With `--catalog` a "catalog coverage" section comes first: tables with no representation,
and columns of represented tables with no binding (table names match ignoring case and a
catalog prefix); a table a code set's `lookup` names counts as a code-set source
(`code_set_sources`: table → code set ids), not as a table with no representation; each
table's section also ends with its standing in the catalog.

When columns of two tables or more name one dimension table in their texts
(`dim.dim_x[key]`, `dim.dim_x.key`), a section "Dimension tables the columns name" lists it,
`dimension_references` in `digest.json` (`[{table, key, spellings, columns, tables}]`): the
columns hold the key of one object, which is a lead to a concept. Read are the document's
`meaning`, and the column comments and long descriptions in the packets and in
`--table-profiles`. Calendars, dictionaries named with a condition (`[type=…]`) and tables
keyed by a combination of columns are left out; names with the same key that differ by a few
letters count as one, with every spelling in `spellings`. With none there is no such key. The
output is deterministic: the same inputs give byte-identical files.

A document that is `packet_stale` (written against another packet), `invalid` (fails a
check of `semantic validate`) or has no packet is still digested, but its table is named on
stderr, one line per flag, as `semantic render` does: the documents are judged against
`--packets` (default: `packets/` beside the documents directory, when it exists); without
packets a line says that nothing was checked. `invalid` holds the documents to the owner's
confirmations as checks 3 and 4 of `semantic validate` do: `--confirmations` is a
`semantic-confirmations/1` file or a directory of them (default: `confirmations/` beside the
documents directory, when it exists; a line on stderr says when they are read). The output
and the exit code do not change.

With `--leads` (which needs `--catalog`), `answer-leads.md` and `answer-leads.json` (`catalog-leads/1`) are written too: what
to read when drafting `synonyms`, `contrasts` and `repeats_over`. `digest.md` and `digest.json` do not change. The
attributes and bindings have to be in the catalog already, so it is usually run on the merged one:

- `names`: an attribute whose columns are described in other words than its name, each wording with its source (the column
  comment with `--tables`, else the opening words of the meaning in the table semantics). One that only adds blanks,
  punctuation, a 的 or a bracketed remark is left out; one that is already another attribute's name or synonym says whose
  (`names_also`, those of the same concept first);
- `alike`: measures of one name that no `contrasts` tells apart, with the concept, definition, derivation, unit and columns
  of each, and what one row of those tables is (`rows`); with `--table-profiles`, also the columns
  that hold only 0 or nothing in the partition measured (`without_number`);
- `repeats`: for a table whose grain has several columns (technical and partition columns aside), the facts on its measure
  columns that bear on repetition: the JOIN and keys the value is brought in through (with `--lineage`), a source table of a
  coarser grain, and the table semantics' own words on repetition or expansion; measures with none are named only
  (`nothing_said_of`), those the semantics names no source column for (often a constant, `no_source_column`) and those never
  added up (`not_added_up`) apart. `grain_unique` is what the table semantics says of the grain, `measured` what the
  platform counted (with `--table-profiles`), and `rows_proven` whether anything shows what makes a row: where nothing
  does, it says why, and no empty list belongs there. `coarser_tables` names the tables of a coarser grain the same
  measures stand on. A table of one grain column is listed when the platform counted rows sharing it: its grain misses a
  column. `catalog_grain` is given when the semantics' grain has a column the catalog's lacks: `repeats_over` may name
  only the catalog's.

Every lead names its source and concludes nothing: a comment may be wrong, two measures of one name may be one, and a
coarser source may already have been split over the rows. What is filled in is not listed again.

With `--lineage` (one `lineage.json`, or a directory searched for them, as `catalog build
--lineage` reads it) each listed column also says, from the statements that write its
table, which joined inputs its value is read through and under which constant conditions
-- the facts a code set's `lookup.filter`, the order of a binding's `code_sets` and a
binding's `holds` are written from, so the drafter need not go back to the SQL for them:

- `lookups`: the joined inputs the value is read through, in the order the expression
  reads them (the argument order of a `COALESCE(d1.x, d2.x, a.c)` fallback). Each is
  `{table, where, reads, key, rule}`: the rows of `table` where every `where` column equals its
  string literal, the column `reads` of those rows, the joined input's physical join columns
  `key` (one per key pair, in pair order; absent when the JOIN compares an expression, so no
  column can be named -- never guessed), and the JOIN's logic block id in the lineage;
- `fallback`: the non-looked-up physical columns the same value falls back to (the raw
  code at the end of a `COALESCE`), only beside `lookups`, and only those reaching the value
  through the same source as some lookup;
- `lookups_by: "source"`: the column is written by several sources -- UNION branches, or
  several statements writing the table -- and they read separately: each lookup gains
  `source` (the UNION branch scope id when one statement writes them all, otherwise
  `<task>/<statement>`, with `/<branch>` when it splits too), and only lookups of one source
  are in fallback order. A UNION splits only when no expression above it combines several
  inputs: a `COALESCE` whose main input is a UNION CTE is still one fallback. A UNION inside a
  joined input is that one input, not a source. The key's name matches the catalog's
  `code_sets_by: source`;
- `other_sources`: with `lookups_by`, `{source: [db.table.column]}` for the physical columns a
  source with no lookup stores directly -- not a fallback. A source that only copies the
  target's own column forward carries what another source wrote and is not listed;
- `key_of`: for a column with no `lookups` of its own, the reads it is the join key of,
  `{table, where, key, rule, read_by}`, `read_by` naming the columns of the same table that read
  through that JOIN. They are ordered the way those columns fall back through them, not in
  JOIN order; when two columns fall back in opposite orders the JOIN order is kept and
  `key_of_order: "unknown"` says so. A read with an empty `read_by` (`read by no column`) is a
  dead join or a row filter, not evidence for a code set, and drafting builds none for it --
  code sets are built only for the `where` combinations some column reads.
- `joined_in`: on a measure column only, the JOINs whose right side the value is brought in
  through, one entry a JOIN: `{rule, keys, fan_out}` -- `rule` the JOIN's logic block id in
  the lineage (the numbering `lookups[].rule` uses), `keys` its left join keys as the columns
  of **this** table they reach by pass-through steps, `fan_out` the fan-out status the
  statement alone gives it (`safe` / `risk` / `unknown`; no table cards, so it may be more
  cautious than the packet's). Only JOINs above the first aggregate on the path count (one
  below is folded by it); an entry is written only when every key reaches a column of this
  table; several statements writing the column add their own entries with `source`
  (`<task>/<statement>`). Nothing is compared or filtered by `fan_out`: keys that do not cover
  the table's row grain mean rows sharing the key carry the same value, and `catalog_check.py`
  makes that comparison. The md says `joined in through <rule> on <keys> (fan-out: <status>)`.
  When drafting, a value that does repeat gets `repeats_over` on the column's binding (the grain
  columns not among the keys); only when the grain is not all written as columns, so that they
  cannot be named, do the measure attribute's `notes` say
  「在 <库.表> 里同 <键> 的多行带同一个值，按 <键> 每组取一行后再加」. Its `additivity` is not changed
  for this -- the value is still additive at its own grain, what is wrong is summing it over this
  table's rows. One the SQL shows does not repeat, on a grain measured unique or proven by the SQL, gets `repeats_over: []` on the binding, or
  `<attribute id> repeats skip: <reason>` in `catalog_changes.md`. `catalog_check.py --digest`
  reports, as `measure_repeats_within_grain`, an `additive` measure attribute with none of these.

What counts: only a value that enters through a JOIN (or passes through a joined
subquery / CTE) has conditions; a condition is a single equality with a string literal, in
the JOIN's `ON`, in the `WHERE` of a joined subquery / CTE, or in the same query's `WHERE`
on the joined alias itself. Numbers (`rn = 1`), `${…}` parameters, `IN` lists and
comparisons on partition columns are not conditions: partitions are judged as the packet
judges them, by `--schema`'s partition columns when given, otherwise by the lineage's
partitioned flag and the `dt`/`ds`/`pt`/`p_date` name rule. A JOIN with no such condition
only supplements a field and is not listed; a value read from an inline `VALUES` list or
another non-table source is not listed either. The wording is neutral -- "reads rows of
<table> where <column> = '<literal>'" -- because the same shape picks a role, a language or
a row version as often as a dictionary type. With `--catalog` as well, a read whose table and
`where` equal a code set's `lookup.table` and `lookup.filter` gains `code_set: <id>`, and a
`reads` that is that code set's meaning or key column gains `reads_as: "meaning"` / `"key"`.
When the read names its `key` and the key does not include the code set's `lookup.code_column`
-- a stored meaning looked up back to its code -- it is not that code set's translation: it gains
`code_set_mismatch: {code_set, code_column}` instead of `code_set` (the md says
`code set <id> looks up by <column> (reverse lookup?)`). A read with no `key` is tagged by table
and filter as before.

A `key_of` entry on a column that is one of the table's grain columns or an `identifier`
column gains `keyed_by: "row_identifier"`, and so does the same read (rule and table) in each
column reading it: the join picks rows describing the same record -- an attribute row of
this entity, a participant of this call -- not a code's translation. The column it reads is
an attribute, not evidence for a code set. A read keyed by a foreign identifier carries no
mark and may still be another entity's attribute row.

`catalog-digest/1` does not move with `key`, `lookups_by`, `source`, `other_sources`,
`code_set_mismatch`, `keyed_by` and `joined_in`; two meanings narrow: `fallback` is a true fallback of the
same source only, and `code_set` needs a matching join column when the key is known.

```json
{
  "column": "c_desc",
  "meaning": "type description",
  "lookups": [
    {"table": "demo_dim.dim_code_dict", "where": {"code_type": "TypeA"}, "reads": "code_desc", "key": ["code_val"], "rule": "logic:ROOT:join:002", "code_set": "code:type_a", "reads_as": "meaning"},
    {"table": "demo_dim.dim_code_dict", "where": {"code_type": "TypeB"}, "reads": "code_desc", "key": ["code_val"], "rule": "logic:ROOT:join:001"}
  ],
  "fallback": ["demo_ods.ods_order_df.c"]
}
```

A column one UNION branch reads off a dictionary key while the other stores its code:

```json
{
  "column": "st_id",
  "meaning": "status key",
  "lookups_by": "source",
  "lookups": [
    {"table": "demo_dim.dim_code_dict", "where": {"code_type": "TypeOut"}, "reads": "dict_key", "key": ["code_val"], "rule": "logic:union:main:b01:join:001", "source": "union:main:b01"}
  ],
  "other_sources": {"union:main:b02": ["demo_ods.ods_order_b_df.st"]}
}
```

`digest.md` gives each such column one line under "Joined inputs read (from the lineage)".
A table no statement in the lineage writes is digested as usual with nothing added, and the
command prints how many there were. Without `--lineage` the output is byte-identical to
what it was; the lineage, packets, table semantics and catalog build are not changed by it.

Exit codes: `0` written; `1` no legal document, a document was skipped (the rest is still
written), a table named by `--only` has no document, a `--lineage` directory holds no
`lineage.json`, or `--tables` declares another format; `2` the directory, `--catalog`,
`--lineage`, `--tables` or `--schema` cannot be read, or `--schema` is given without `--lineage`.

**With a platform's export (`--table-profiles DIR`).** `digest` also writes `profile-digest.json`
and `profile-digest.md` beside the digest (`--glossary` adds the dictionary's meanings and
attribute families, `--dictionary` the owner's condition definitions; both only with
`--table-profiles`). They hold facts only, each with where it comes from: the platform's joins
between the run's tables, counted once per task and key pair with partition and technical
columns dropped, sorted by what `--catalog` already says -- `direct` (both columns bound to one
identifier of either end, no relation yet), `self` (one concept joined to itself through a
self-referencing column no self relation reads), `via` (a third concept's identifier: a path,
not a relation), `gap` (no pair bound to one identifier) and `unmapped` (a table not yet
represented); a pair whose keys the platform counted has `key_check` (`unique`, `covers` and
`partition` a side; `partition_only` is an observation of that partition); joins to tables outside the run and the catalog
(`missing_tables`, with `identifier` and `relations` when they can support a relation the catalog has); key pairs
spelled differently on the two sides, with the values' shape (`identifier_alignment`);
columns whose every value was seen and no code set covers (`codeable_columns`); measured
values a bound code set does not list (`unlisted_values`); cells that may hold several codes
(`multi_code_cells`); attribute families, condition definitions and source coverage. The page
lists the first 40 missing tables and aligned pairs; the JSON holds all. Without the flag
nothing changes.

### `catalog merge`

```bash
scope-lineage catalog merge examples/catalog-demo \
  examples/catalog-fragments/disbursement.json --out out/merged
scope-lineage catalog merge <catalog-dir> <group>.json ... --in-place
scope-lineage catalog merge <catalog-dir> <group>.json ... --in-place --atomic
```

1. Every fragment is read and checked against its schema first; if one fails, nothing is
   written. A base catalog whose files do not parse or do not fit their schemas is not
   merged either.
2. The base catalog is copied to `--out` (a new or empty directory; hidden files are not
   copied). An `--out` equal to the base is refused unless `--in-place` is given; an
   `--out` inside the base is refused too.
3. Fragments are merged in command-line order. Each item is looked up by its key across the
   whole catalog and the fragments merged before it: attributes, code sets, identifiers
   and constraints by `id`, terms by `term` + `refers_to`, representations by `table`. An
   equal item counts as unchanged; **the same key with different content is a conflict**,
   listed in the report, and the later item is not applied. Attributes go into the file
   that declares their concept; an unknown concept is an error and its attributes are not
   applied; an attribute id already declared on another concept is a conflict too.
4. Only the files that changed are rewritten (YAML read with YAML 1.2 booleans and written
   back safely; JSON written back as JSON); every other file stays byte-identical. Comments
   in a rewritten YAML file are lost.
   A file the catalog does not have yet (`constraints`, `mapping/<group>`) is created in the
   manifest's form: an all-JSON catalog gets `.json` files and the merge never needs PyYAML.
5. `catalog validate` runs in-process on the result and its errors and warnings are
   printed; last comes the coverage report: for each table in the fragments, whether it has
   a representation and how many columns bind to each target (`identifier`,
   `foreign_identifier`, `attribute`, `foreign_attribute`, `technical`, `unmapped`).
6. `--atomic` (with `--out` or `--in-place`) does steps 2-5 in a hidden staging copy beside
   the target and puts the result in place only when there are no conflicts, no unknown
   concepts and no validation errors: `--in-place` replaces the changed files one by one,
   `--out` receives the whole staged directory. Otherwise nothing is written (`--out` is not
   created, the base is untouched), the same report is printed and stderr says
   `--atomic: nothing written`. Without `--atomic` the result is written in every case.

```text
Merged 1 fragment(s) into out/merged: added attribute=1, code_set=1, constraint=1, term=2, representation=1; 1 unchanged; 0 conflict(s), 0 unknown concept(s)
  files written: code_sets.yaml, concepts/lending.yaml, constraints.yaml, mapping/disbursement.yaml, terms.yaml
note    (disbursement) remark holds free text; is any of it a business attribute?
Catalog demo-lending (catalog-yaml/1): 0 error(s), 3 warning(s)
...
Coverage: 1 table(s) in the fragments, 1 with a representation, 1 unmapped column(s)
  demo_dwd.dwd_lending_disbursement_di  concept:disbursement  event_detail  8 column(s): identifier=1 foreign_identifier=2 attribute=3 technical=1 unmapped=1
```

| Exit code | Meaning |
| --- | --- |
| `0` | merged, and the result validates without errors (warnings allowed) |
| `1` | a fragment or the base catalog fails its schemas (nothing written); or there are conflicts, unknown concepts, or validation errors after the merge (written, so they can be read in place; with `--atomic`, nothing written) |
| `2` | a fragment or the base catalog cannot be read; `--out` is the base (without `--in-place`), inside it, or not empty |

## Writing YAML safely

- The catalog reads YAML with 1.2 booleans: only `true` / `false` are booleans, so `on:`
  (a constraint key) and codes such as `no` or `off` stay text.
- Quote cardinality ends (`"1"`) and code values that must keep leading zeros (`"01"`).
- A date written bare (`2026-01-31`) is read as the text `"2026-01-31"`.
