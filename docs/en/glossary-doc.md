[中文](../zh-CN/glossary-doc.md) | English

# glossary.json / glossary.md term and value dictionary (glossary-json/1)

`scope-lineage glossary` scans a **whole corpus** (a tree of `lineage.json` files) and
aggregates it into one dictionary organised by column name: which comments each name
carries, which constants the SQL compares it against, and which value sets the SQL has
proven closed. It answers the question one task cannot: `describe` can only say "this
field filters on `pay_status = 'PAID'`", while the dictionary can say "`pay_status`
appears in 9 tables, its comments say these three things, and the corpus has seen 4
distinct values in total".

## What it is: a corpus-level derived view, not a business glossary

- The dictionary has exactly **two** sources of content: the comments the contract
  carries (column, table and SQL comments) and the constants the contract carries. Core
  never guesses a meaning from a value's spelling, never translates, never paraphrases.
- `meaning` is filled only by a human (`glossary.overrides.json`), and is then marked
  `source: "override"`; `meaning_candidates` means "some comment's text **literally
  contains** this value, or the column's own comment **enumerates** it", which is a lead,
  not a conclusion.
- **An observed value set is a floor, not a ceiling.** Only two things produce a
  `closed_set`: an `IN` list, and a CASE with an ELSE whose every THEN and ELSE is a
  constant. Everything else is `null` -- "the corpus has only seen 3 values" is not
  "this column only has 3 values".
- It is the early delivery of the phase-two ontology's (`ontology-json/2`)
  `value_domains` + `synonyms` slice, with aligned slots: the same (column, value,
  evidence, task count, completeness) five-tuple its `in_set` constraint carries.

## Usage

```bash
# one corpus -> one dictionary
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict

# with the meanings a human has confirmed
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict \
  --overrides /path/to/glossary.overrides.json

# also write a fill-in 取值含义 form (.md for a person, the same-named .json as --overrides)
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict \
  --template /path/to/dict/glossary.overrides.template.md --template-top 20

# hang the ontology on it: the dictionary gains a concept layer (N6)
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict \
  --ontology /path/to/onto/ontology.json

# bind an owner's code dictionary to the columns (measured values count with --table-profiles)
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict \
  --dictionary /path/to/dictionary.json --table-profiles /path/to/profiles

# JSON only
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict --format json

# hand the dictionary to describe, and field semantics carry value meanings
scope-lineage describe --lineage /path/to/task --glossary /path/to/dict/glossary.json
```

Python API (consumes contract document dicts, the same path the files take):

```python
from scope_lineage import build_glossary, render_glossary_markdown

glossary = build_glossary(lineage_documents, artifact_root="corpus", overrides=overrides)
markdown = render_glossary_markdown(glossary)
```

- `--lineage` is exactly what `render` / `describe` / `tables` accept: one `lineage.json`
  or a directory tree searched recursively for them; both contract shapes are accepted
  (statement documents `1.0` and task documents `2.0`); other versions are skipped and
  counted in directory mode, and are a hard error (exit 1) for a single named file.
- `--out` is required and receives `glossary.json` and `glossary.md`; `--format` takes
  `json`, `md`, or both.
- A `--overrides` path that does not exist, is not valid JSON, or is not a JSON object
  exits 2 -- silently ignoring a file a human has reviewed is worse than failing.
- `--ontology` (N6) is optional and points at an `ontology.json`
  (`ontology-json/2`) written by `scope-lineage ontology`; the same three checks and the
  same exit 2. **The concept layer exists only when it is given**: `concept_terms[]`,
  the `concepts[]` back-link inside `terms[]`, the extra overrides key
  `concept:<concept id>.<attribute>=<value>`, the concept sections of the fill-in form,
  and the 「按概念」 section of `glossary.md`. Without it the artifacts are **byte for
  byte** what they were. The dictionary reads exactly one thing out of the ontology:
  `concepts[].attributes[].sources[]`, which says which (table, column) pairs are one
  concept attribute.
- `corpus.artifact_root` records the `--lineage` value **verbatim**. Pass a relative path
  when you want reproducible bytes.

## Incremental runs: `--incremental` / `--no-cache` / `--cache-from`

One or two tasks changed, and the rerun still reads and re-derives every task in the
corpus. `--incremental` narrows that pass to the tasks whose fingerprints moved:

```bash
scope-lineage glossary --lineage /path/to/corpus --out /path/to/dict --incremental
```

- It writes two disposable things under `--out`: `.scope-lineage-corpus-index.json` (the
  sha256 of each task's `lineage.json` / `diagnostics.json`, plus one sha256 over the
  options that steer the derivation) and `.cache/` (the facts each task contributed
  before the corpus-level merge).
- The cache holds **only the fields the corpus-level merge reads**. The reader-facing
  half of a semantic profile -- `stages`, `confidence`, each field's step-by-step
  `derivation` -- is never merged and so is never stored. Which fields count is each
  builder's own list (`PROFILE_FIELDS_READ`, beside the code that reads it); editing
  one invalidates the whole index and recomputes everything.
- The stored facts are **versioned**: `payload_version` (`corpus-cache/3` today). A
  cache file or an index of another version is ignored and recomputed -- an older
  version held something else, not the same thing with fewer keys.
- **The corpus-level merge still runs over every task**: only the per-task half is
  reused, which is what makes an incremental run byte-identical to a full one.
- **Another corpus's cache can be reused too** (Q7): `--cache-from <dir>` names a further
  fact cache -- the `--out` of another run, or the `.cache/` inside it. The same task parsed
  into another directory (re-parsed, or walked again as part of a larger corpus) is borrowed
  rather than re-derived when its `lineage.json` / `diagnostics.json` bytes and the options
  digest match, and the borrowed file is copied into this run's own `.cache/`, so the next
  run finds it locally and the lending directory can go away. Repeatable, tried in the order
  given and after this run's own cache; it implies `--incremental`, and `--no-cache` still
  wins. The corpus path is **not** part of the options digest: the same task has to derive
  the same facts wherever it was parsed.
- A fact file is found by the task's name (its path under `--lineage`) and, failing that,
  by the sha256 of its `lineage.json`: each cache lists its files by content in
  `.cache/by-content/index.json`, so a task walked as `task_a` by a subset run and as
  `domain_a/task_a` by the superset run is still borrowed, and so is a task from a
  single-file run. Two corpora may hold different tasks under one name; what decides a
  borrow is the fingerprint and the options digest recorded inside the file, not how it
  was found, so a task of the same name and other contents is recomputed.
- A changed option invalidates the whole index and recomputes everything: the **content**
  of the `--overrides` file, `--format`, the `glossary.json` / `tables.json` read back,
  and the tool version. An index or a cache file written by another subcommand (a
  `command` or `doc_format` that disagrees) is ignored the same way.
- The summary line gains `reused=N, recomputed=M, removed=K`: how many tasks were reused,
  re-derived, and have disappeared from the corpus. With `--cache-from` the first counter
  reads `reused=N (borrowed=B)`, `B` being the tasks borrowed from another corpus.
- Without `--incremental` the run is the full one it always was, reading and writing
  neither index nor cache; `--no-cache` deletes both first and then runs in full.

## glossary.json structure (glossary-json/1)

```jsonc
{
  "doc_format": "glossary-json/1",
  "corpus": {"artifact_root": "…", "task_count": 12, "statement_count": 17,
             "lineage_digests": {"<task_id>": "8c292a40a47f1439"}},
  "terms": [
    {"column": "pay_status",
     "comments": [{"text": "Payment status", "tables": ["ods.app_order", "ods.web_order"], "count": 2}],
     "tables_total": 3, "tables_without_comment": ["ods.pos_order"], "conflict": false,
     "meaning": null}
  ],
  "values": [
    {"column_ref": "ods.app_order.pay_status", "column": "pay_status",
     "value": "PAID", "sql_literal": "'PAID'", "kind": "literal",
     "observations": [{"task": "order_daily", "statement_id": "stmt:001",
                       "context": "filter_eq", "evidence": "rule:003",
                       "expression": "pay_status = 'PAID'"}],
     "task_count": 2,
     "closed_set": {"values": ["PAID", "REFUND"], "basis": "in_list"},
     "meaning_candidates": [{"text": "PAID means settled", "source": "comment_mention",
                             "evidence": "column:ods.app_order.pay_status"}],
     "meaning": {"text": "Settled", "source": "override",
                 "confirmed_by": "owner", "date": "2026-09-18"}},
    {"column_ref": "cte:latest_dim.rn", "logical": true, "column": "rn",
     "value": "1", "sql_literal": "1", "kind": "literal",
     "observations": [{"task": "…", "statement_id": "stmt:001",
                       "context": "join_condition", "evidence": "rule:002",
                       "expression": "rn = 1"}],
     "task_count": 1, "closed_set": null, "meaning_candidates": [], "meaning": null}
  ],
  "parameters": [{"column_ref": "ods.app_order.dt", "expression": "dt = '${bizdate}'",
                  "kind": "parameterized", "task_count": 6}],
  "overrides_applied": {"terms": 1, "values": 2, "blank": 0,
                        "unmatched": ["pay_status='GONE'"],
                        "ignored_fields": [], "rejected": []}
}
```

| Key | Content |
| --- | --- |
| `corpus` | What was scanned: `artifact_root` verbatim, the task count, the write-statement count, and each task's contract digest (the same digest function mapping.md / semantic.md use, so you can confirm the dictionary and a profile came from one snapshot) |
| `terms[]` | Comments merged across tables by **column name**; one entry per name, sorted by name |
| `concept_terms[]` | **Present only with `--ontology`**: terms and values merged by **concept attribute**; one entry per (concept, attribute), sorted by (concept id, attribute); **provisional concepts are not in this layer** |
| `concept_terms_summary` | Also only with `--ontology`: `{concepts, attributes, attributes_spanning_multiple_tables}` -- how many concepts and attributes the layer covers, and how many of those attributes span 2 or more tables |
| `values[]` | One entry per (column reference, value, `kind`); sorted by (column name, column reference, value, `kind`). `value` is the normalized, unquoted form and `sql_literal` is the literal the author wrote |
| `parameters[]` | Columns pinned by a `${…}` variable or a function call: they pin the column, but they are not its values |
| `overrides_applied` | How many human confirmations took effect (`terms` / `values`), how many keys are still blank (`blank`), which keys matched nothing in the corpus (`unmatched`), which confirmations were refused (`rejected`), and which fields this release does not read (`ignored_fields`) |

### Terms (terms[])

| Key | Meaning |
| --- | --- |
| `comments[]` | One entry per distinct comment text, `tables[]` being the tables that wrote it (deduped, sorted by name) and `count` their number; ordered by (table count descending, text) |
| `tables_total` | How many tables in the corpus hold this column (inputs and targets both count; two catalog spellings of one table count once) |
| `tables_without_comment[]` | Tables that hold the column but wrote no column comment -- the "still undocumented" list |
| `conflict` | `true` when one column name has 2 or more different comment texts; the dictionary **keeps both side by side** rather than deciding for the authors |
| `concepts[]` | Present only with `--ontology`: the concept attributes this column name feeds, as `{concept, attribute}`, deduped in (concept id, attribute) order; provisional concepts do not count, and a name belonging to no concept gets an empty array |
| `meaning` | The human-confirmed column meaning; `null` until somebody confirms one |

### The concept layer (concept_terms[], N6)

`terms[]` can only merge by column NAME -- and a shared name is a coincidence until
something says it is not. The ontology is that something:
`concepts[].attributes[].sources[]` in `ontology.json` says "these columns of these
tables are one attribute of one concept". Given `--ontology`, the dictionary merges a
second time along that statement:

```jsonc
"concept_terms": [
  {"concept": "concept:order", "name": "Order", "attribute": "pay_status",
   "columns": [{"table": "ods.app_order", "column": "pay_status"},
               {"table": "ods.web_order", "column": "pay_status"}],
   "representation_count": 2,
   "comments": [{"text": "Payment status", "tables": ["ods.app_order", "ods.web_order"], "count": 2}],
   "conflict": false,
   "values": ["…the entries of those columns in values[], referenced as they are…"]}
],
"concept_terms_summary": {"concepts": 9, "attributes": 214,
                          "attributes_spanning_multiple_tables": 31}
```

| Key | Meaning |
| --- | --- |
| `concept` / `name` | The concept id and the name the ontology gave it (which may still be a stem -- the ontology marks that itself, in `name_tier`) |
| `attribute` | The attribute's stem (the ontology's `attributes[].stem`) |
| `columns[]` | The (table, column) pairs this attribute is written on, each table under the spelling the dictionary itself chose (dotted-suffix normalization), sorted by (table, column) |
| `representation_count` | How many representation tables write this attribute. `1` means it reaches exactly one column today -- published as usual, but a concept key answers no more for it than a table key would; `2` or more is the kind of question a concept key actually collapses |
| `comments[]` / `conflict` | The same merge `terms[]` does, taken over **this attribute's columns** instead of over every same-named one; a column the corpus never saw contributes nothing |
| `values[]` | The `values[]` entries of those columns, **referenced as they are** (scope-level references excluded): an overrides confirmation applied afterwards is visible here too |

**Provisional concepts (`tier: provisional`) are not in this layer.** The ontology gives
one to every table no key could place, and it stands for that one table: its attributes
are that table's columns under longer names, which `terms[]` already said. Publishing
them on a wide corpus buries the attributes that really do span several tables -- the
only questions a concept key collapses. A concept somebody *could* place keeps **every**
one of its attributes, single-table ones included, with `representation_count` saying how
far each reaches today: the attribute is real, its concept key just saves nothing yet.

A column name belonging to no (non-provisional) concept attribute stays in `terms[]`
alone -- the concept layer does not invent a concept for it.

### Value observations (values[])

`column_ref` is a physical column `<db.table>.<column>` where it can be; **when the
contract cannot pierce to one**, it is `<scope_id>.<column>` with `logical: true` -- a CTE
id is not a table name, and writing it where a table goes would invent one. The
attribution rule: a physical table is claimed only when **exactly one** of the rule's
`fields[]` carries that column name, otherwise the entry falls back to the scope level
(with two joined tables both holding `status`, either choice is a guess).

The `<db.table>` of a physical `column_ref` is the corpus's primary spelling of that table,
grouped by the table identity (the rule the table cards use): a bare `orders` read is filed
under the `ods.orders` the corpus also writes, and `cat1.ods.t` and `cat2.ods.t` are two owners
unless their catalogs are configured in `SCOPE_LINEAGE_CATALOG_PREFIXES`. Before this rule the
owner was the last two segments, which filed one catalog's codes under the other's table.

`sql_alias` (WI-B) appears only where the write is **bound by DDL position**, the
observation lands on a target column, the alias the author wrote differs from the column
name at that position, and that alias is one a person wrote (not a `_col_N` placeholder);
its value is the author's alias verbatim. It is the same test as `semantic.json`'s
`fields[].sql_alias` and `alias_position_mismatch`. Both `glossary.md`'s column section
and the fill-in form's append 「（SQL 别名 `<alias>`，按 DDL 位置写入）」 to their heading --
without it the reader cannot find that column name anywhere in their own SQL.

The `context` vocabulary (`observations[].context`):

| Value | Where it comes from |
| --- | --- |
| `filter_eq` / `filter_neq` | A WHERE / HAVING conjunct `col = constant` / `col <> constant` |
| `filter_in` | `col IN (…)`, one entry per list item, all sharing one `closed_set` |
| `filter_rlike` | `col LIKE 'pattern'` / `col RLIKE 'pattern'` -- **the whole pattern is one observation**, never split on `|`: splitting would invent two values the SQL never compares against. Its `kind` is `pattern`, not `literal` |
| `case_condition` | `col = constant` inside a CASE branch's WHEN condition |
| `case_then` | A CASE's THEN / ELSE constants, attributed to the column that CASE **produces**. WI-C: where the result branches are **not all** scalar constants (a cap such as `CASE WHEN gap > 0 THEN 0 ELSE gap END`), a **numeric** literal branch is a computation default rather than a business code and yields no observation, while a **string** branch of the same CASE is still recorded (`closed_set` still `null`). An all-constant CASE is untouched |
| `union_constant` | A constant projected inside one UNION branch, attributed to **the column that branch projects it as** (see below) |
| `constant_projection` | A constant projection outside any UNION branch, attributed the same way: to the output column of the step that produces it |
| `join_condition` | A JOIN's extra condition (`ON … AND d.rn = 1`) |

Other rules:

- The `kind` vocabulary has four entries: `literal`, `pattern`, `parameterized`,
  `function`. Only the first two reach `values[]`; a `${…}` variable (`parameterized`) or
  a function call (`function`) is not a value of the column and goes to `parameters[]`; a
  column-to-column comparison (`a.x = b.y`) has no constant on either side and reaches
  neither list.
- `pattern` (WI-2.4b) is the match shape on the right of a `LIKE` / `RLIKE`:
  `col LIKE '%UNIT_OUT_%'` names the **shape** this column's values have, not a value it
  ever holds. It is still an observation about the column, so it stays in `values[]`, but
  its `closed_set` is always `null` and it takes no part in any closed-set decision --
  listing it beside the enumerated values would say something the SQL never said.
  `LIKE '${prefix}%'` stays `parameterized`: being a substitution is the bigger fact
  about it.
- A value is stored **with its SQL quotes stripped**: `value` is `PAID`, the author's
  `'PAID'` stays in `sql_literal`, and the predicate as written stays in
  `observations[].expression`. Numbers are unchanged (`0` is `0`). One value the corpus
  spells `'0'` here and `0` there therefore merges into one entry, whose `sql_literal` is
  the first spelling in sorted order. The markdown and the overrides keys follow the same
  rule: **display `sql_literal`, key on `value`**.
- **A projected constant belongs to the column that step projects it as** (WI-2.10 A).
  Every `constant` step of a field chain (`field_mapping_chains[].ordered_steps[]`)
  carries an `output_field` -- `union:xxx:b01.data_source`, or `<target table>.<column>`
  at the root -- and the observation is filed there. Following that output column
  downstream, **while every step on the way is a pass-through (`DIRECT` / `UNION`)** the
  constant still is what the target column holds, so it is published as
  `<target table>.<column>`; as soon as one step **consumes** it (an aggregate, an
  arithmetic step, a CASE reading it) the observation stays on the scope-level column
  that produced it, flagged `logical: true`.
  The counter-example came from a real corpus: the chain of
  `x = SUM(CASE WHEN data_source = 'contract' THEN amt END)` legitimately contains the
  step `'contract' AS data_source`, so attributing every constant step to the chain's
  **target** published `contract` / `inner` as values of a `decimal` amount column. They
  are values of `data_source`.
- **The declared-type guard** (WI-2.10 A): a quoted literal only reaches a physical
  column declared numeric or temporal when the text inside the quotes is itself of that
  type -- `'Y'` is not a value any `decimal(15,2)` column ever held. A column whose type
  the metadata does not give admits everything: this layer does not guess. The same rule
  runs on the describe side (`value_domain`) and where the dictionary is collected.
- `NULL` is not published as a value (it is an absence, not a code), but it does count
  towards a CASE's exhaustiveness: `ELSE NULL` closes the branch set just the same.
- `closed_set` is published only when the corpus's closure claims for that column
  **agree**: two tasks with different `IN` lists give `null`, because contradictory
  evidence is not a closed set.
- An `IN` list closes the column only for **the statement that filtered with it** (F3):
  when `describe --glossary` applies the dictionary to another task that reads the same
  source column without that filter, the field's `value_domain` still lists the values
  but `closed_set` is no longer `true`; the ontology's `in_set` constraint likewise counts
  only an exhaustive CASE as `complete`.
- `meaning_candidates[]` has three routes: the first two read a comment (and one comment answers by whichever hits first), the third reads the SQL.
  Candidate comments come from three places: that column's comment (falling back to
  `declared_columns[]` where `column_details[]` does not carry the column), that table's
  comment, and the SQL comment written on that condition or field; `evidence` says which
  of the three it was (`column:<table>.<column>` / `table:<table>` / a rule id).
  **`source` says which ROUTE produced the candidate** (P5b), which is what decides
  whether it may be answered from:
  1. **`comment_enum` -- the column's own comment enumerates the value** (B6):
     `0-未生效，1-生效` is a code
     table somebody wrote into a comment, and the half belonging to this value is the
     candidate -- `text` is that half (`生效`), and the
     form's 注释线索 column shows it. Separators are `，,;；|/、`, the brackets
     `()（）[]【】` and a space; a code and
     its meaning are joined by `-`, `:`, `=`, `：` or a space. Only the column's **own**
     comment is read (source or target table), in every observation context (`filter_eq` /
     `filter_in` / `case_condition` / `case_then` / `constant_projection` /
     `union_constant`). The space-only form needs **at least two pairs** to count as a
     table -- `产品编码，99 表示无效` is one sentence, not a table. Brackets became
     separators in P5b: `余额类别(Int-利息，…，IntFee-息费)` is how a comment writes a code
     table when it also has to say what the column is, and reading the bracket as ordinary
     text glued `余额类别(Int` into one token (losing the first pair) and left a stray `)`
     on the last meaning. A code is up to 8 letters, digits and underscores; a longer one is
     believed only in upper-case constant style (upper-case letters, digits, underscores, at
     most 32 characters, such as `LONG_CODE_X`), so a condition such as `flag_type=on时` is
     not a code. Such a long code right after a pair with a joiner and glued to its meaning
     (`…,b2-乙,LONG_CODE_X外部`, a common way to write a table's last item) is split too, and
     the meaning may hold no ASCII letter or digit; a short code glued to a word (`id关联`) is
     not split.
  2. **`comment_mention` -- the comment literally contains the value**: the value with its
     quotes stripped must
     occur in the comment text (case-insensitively). **A value shorter than 2 characters
     never matches** -- `0` occurs in almost any sentence, and one wrong candidate costs
     more than ten missed ones. `text` carries **only the clause the value sits in**
     (P5b): cut at `，,。;；`, and windowed around the value with a `…` at the cut once it
     runs past 40 characters. A mention is a lead for a person, and a table cell does not
     hold a paragraph.
  3. **`case_label` -- a CASE in the corpus maps the value to a label** (P5): in
     `CASE WHEN status = 'AA' THEN '有效'`, `有效` is the candidate --
     `evidence` is that CASE rule's id, and it is appended after the comment
     candidates (so a `value_domain` still shows the metadata's answer first). Only a
     branch whose **THEN is a string literal** counts: a THEN that is a column or an
     expression is a value the row carries rather than a name somebody chose, and a label
     equal to the value itself or shorter than 2 characters (`THEN 'X'` merely re-codes it)
     is refused as well. A compound condition (`WHEN a = 'AA' AND b = 'GG'`) labels the
     combination and not either value -- it produces no observation to label in the first
     place -- while a branch written as an `IN` list gives every value it lists the same
     label. This candidate also carries `fan_out` (P5b): how many distinct values that one
     branch maps to this label. `fan_out: 1` is the corpus **translating** the code; more
     than one is the corpus **bucketing** codes, and `text` becomes
     `分类桶：<label>（同桶 N 个值）` -- `WHEN s IN ('AA','BB','CC') THEN '进行中'` says
     those three codes share a bucket, not what any one of them means. It may also carry
     `conditional: true` with a `condition` (Q1b): **another branch of the same CASE tested
     this value beside a second predicate** (`WHEN col = 'v' AND report_dt >= '20260101'
     THEN '线上'`, followed by a plain `WHEN col = 'v' THEN '线下'`). The compound branch
     labels the combination and produces no observation, so the plain one used to print as
     a clean one-to-one translation -- it is the second half of a two-part rule. **Every**
     candidate that CASE gives the value is then marked `conditional: true`, `condition`
     holds the extra predicate, `text` is prefixed 「有条件：」, and it is not evidence.
  4. **`code_alias` -- the "label" is itself a code from another coding system** (Q1):
     `WHEN part_code = 'CU_OS_S1_1_1' THEN 'S1_1_1'` translates one coding system into
     another and defines neither. `text` becomes `同义码：<label>`, and it is not evidence.
  A candidate also carries `single_branch: true` when `fan_out` is 1 but the labelling
  system it came from is **sorting** rather than translating -- either because it buckets
  the column's **other** values (Q1), or because its **ELSE is a label of its own** (Q1b).
  `CASE WHEN col = 'X' THEN '线上' ELSE '线下' END` splits the column into two classes and
  the ELSE covers every other value, so `线上` is one side of a classification rather than
  the meaning of `X`. Only the ELSE decides: a **scalar constant that is not `NULL`**
  classifies (`ELSE NULL` says the other values have no label at all, `ELSE gap` is the
  row's own value). The exception: when that system gives **every observed value of the
  column** a THEN branch of its own, the ELSE is a default no row reaches, the CASE is an
  exhaustive mapping, and its labels stay confirmable.
  All of them produce a **candidate** only: `glossary --template` still lists the value,
  because a candidate is not a confirmation.

### Parameterised values (parameters[])

`{column_ref, expression, kind, task_count}`, where `kind` is `parameterized` (a `${…}`
variable, including one written inside quotes as `'${bizdate}'`) or `function` (a call
such as `date_sub(current_date(), 1)`). `expression` is the predicate with qualifiers and
backticks removed.

### The code dictionary (dictionary_applied, `--dictionary`)

Present only with `--dictionary` (a `code-dictionary/1` file; the ontology skill's
`enum_csv_to_dictionary.py` writes one from an owner's CSV). A dictionary names its sets by
a business word, not by a table, so each physical column is bound by its values, with no
threshold:

- a column is a candidate of a set when one of its comments contains the set's name
  (NFKC, blanks and bracketed asides dropped);
- its known values are the SQL literals in `values[]` and, with `--table-profiles`, the
  values measured in it ('' and NULL aside);
- the set sharing strictly the most known values is bound (`bound[]`: `set`, `overlap`
  as shared / known, `values[]` with the dictionary's meanings, `unlisted_values[]` the
  dictionary does not have); a tie is bound only when every tied set gives each shared
  value the same meaning (`agreeing[]` names the others), else `ambiguous[]` lists every
  reading;
- no shared value: `unbound[]` with the known values; no known value: `name_only[]`.
- `by_meaning[]` (only when there is one): the column stores the dictionary's words. Comments do not matter: two or more
  of its values are, whole, meanings of one set (words under three characters do not count). Each value lists all its
  `codes`; sets that match as many are in `agreeing`. Compare the column with the words, not the code.
- `by_pieces[]` (only when there is one): a comment names the set and the values, cut at one delimiter, hold two of its
  codes or more: `delimiter`, `pieces`, `unknown_pieces`.
- Neither changes `bound` nor enters a packet, so no document turns stale; `catalog build --glossary` reads them.

`conflicts[]` lists a bound meaning that differs from a human-confirmed one; `families[]`
lists a dictionary group bound on columns of two or more tables (one business attribute,
however the columns are spelt). Columns are named `db.table.column`, a catalog prefix
dropped. No `values[].meaning` changes: the block only says what the dictionary would
say. `semantic packet --glossary` hands bound values to the writer as a column's
`dictionary_values`.

## overrides: how a human answer gets written back

```json
{
  "terms": {
    "pay_status": {"meaning": "支付状态", "confirmed_by": "owner", "date": "2026-09-18"}
  },
  "values": {
    "ods.app_order.pay_status='PAID'": {"meaning": "已支付", "confirmed_by": "owner", "date": "2026-09-18"},
    "pay_status='REFUND'": {"meaning": "已退款"},
    "ods.app_order.pay_status='CLOSED'": {"meaning": "已关闭",
                                          "basis": "列注释把该取值枚举为已关闭",
                                          "note": "与上游口径一致",
                                          "confirmed_by": "agent:glossary-review",
                                          "date": "2026-09-21"}
  }
}
```

| Rule | Detail |
| --- | --- |
| Two key forms | Qualified (`ods.app_order.pay_status='PAID'`) matches that one column; bare (`pay_status='PAID'`) matches **every** same-named column in the corpus |
| The concept key `concept:<id>.<attribute>=<value>` (N6) | Recognized only with `--ontology`. It matches **every** source column of that concept attribute that observed the value (a scope-level reference never). The resolution order is **a key that names a table > a concept key > a family key**: a table key is a statement about that table, a concept key rests on somebody's assertion that these columns are one thing, and a family key rests on a shared spelling alone. Matches count towards `overrides_applied.values` as usual, and `overrides_applied.concept_expansions` reports how far the one answer travelled as `{"key", "applied_to"}`; a key naming a concept or an attribute this ontology does not have is reported in `overrides_applied.concept_unmatched` (`{"key", "reason"}`, the reason being `unknown_concept` or `unknown_attribute`) and still goes to `unmatched` |
| The family key `*.<column>=<value>` (Q1) | `*.pay_status='PAID'` matches the same-named physical column of **every** table that observed the value (a scope-level reference never). The order is the rule itself: **a key that names a table wins there**, and the family key answers only the tables it did not cover -- applying them in file order would make the answer depend on which line the reviewer typed first. Matches count towards `overrides_applied.values` as usual, and `overrides_applied.family_expansions` reports how far the one answer travelled as `{"key", "applied_to"}`; a family key that matches nothing still goes to `unmatched` |
| Table matching | The same rule the dictionary uses internally: suffix matching, so `ods.t` and `catalog.ods.t` are one table |
| Value matching | Quotes are stripped on both sides, so `'PAID'` and `PAID` are the same value; **prefer the unquoted `pay_status=PAID`**, which is what `values[].value` holds |
| Merge precedence | An override always beats a candidate: on a match `meaning.source` is `override`, and `meaning_candidates` is kept as it was |
| Keys that match nothing | Go to `overrides_applied.unmatched` (sorted) and are **never dropped silently** -- a typo in a file a human reviewed is exactly what the reviewer cannot see |
| `basis` / `note` (P5) | Free text, published only when the reviewer wrote it: `basis` is published as `meaning.confirmed_basis` (printed by `glossary.md` as 「（依据：…）」) and `note` under its own name, both after `confirmed_by` / `date` |
| A confirmation signed `agent:` (P5) | **Must carry a `basis`**, or the whole entry is refused and reported under `overrides_applied.rejected` (`{"key", "reason": "missing_basis"}`) -- an Agent's answer is read off the corpus, and one that cannot say what closed the question is an inference written down as a fact. `unmatched` keeps its bare-string shape: a refused key is not a typo, it names something real |
| Fields this release does not read (P5) | Anything other than `meaning` / `text` / `confirmed_by` / `date` / `basis` / `note` goes to `overrides_applied.ignored_fields` (`{"key", "fields"}`, sorted by key) while the rest of that confirmation takes effect -- usually a misspelled slot name |

## The fill-in form: `glossary --template`

Once the profile's open-questions list was capped at **five items** (WI-2.9), "what does
this code mean" stopped being asked one question at a time -- it was never really a
question, it is a **form**. `--template` generates that form:

```bash
scope-lineage glossary --lineage corpus --out dict \
  --template dict/glossary.overrides.template.md --template-top 20
# the owner writes the meanings into the .md and the same-named .json, then
scope-lineage glossary --lineage corpus --out dict --overrides dict/glossary.overrides.template.json
```

One `--template` path writes two files: the `.md` is what a person fills in (one section
per column, one row per value) and the same-named `.json` is what `--overrides` reads
straight back (`doc_format: "glossary-overrides-template/1"`, `values` keyed on
`<table.column>=<unquoted value>`, an empty `meaning`, and today's `date`). Both files ask
about the same values. A path ending in `.json` names that JSON file, and the form is written
beside it as the same-named `.md`. A path whose two files would be the dictionary's own
(`--template <out>/glossary.md` or `<out>/glossary.json`) is refused with exit code 2 before
anything is written.

`--template` still needs `--out`: the form is **a ranking of the dictionary**, not a
replacement for it. Without `--out` the command stops with exit code 2 and prints that
reason.

**Which values reach the form** (nothing else is asked, WI-2.10 B):

| Rule | Detail |
| --- | --- |
| `kind = literal` only | A `pattern` is a `LIKE` / `RLIKE` match shape rather than a value, and nobody can give a shape a business meaning |
| Physical columns only | A `logical: true` reference, or any `column_ref` containing `:`, is a scope id, and as an overrides key it would match nothing |
| No switches | `Y` / `N` / `yes` / `no` / `true` / `false` (case-insensitively) answer "yes or no", which the reader already knows -- **unless the column's own comment enumerates the value** (P5b, it carries a `comment_enum` candidate): which is which has then been written down, and the row closes by reading |
| No bare numbers | `rn = 1` and `flag = 0` are positions and switches -- **excluded even inside a proven closed set**, because `IN (0, 1, 2)` only pins a position to a set. The same exception applies: `0-未生效，1-生效` in the comment makes them askable |
| No date-shaped literals | `'20260814'` is an instance date, not a code (see `instance_date` in the semantic doc) |
| No self-describing values | `线下` and `已放款` are already words, and defining one means writing it again (P5b): a value of **two or more CJK characters with no `[0-9A-Za-z_]` in it** is published in the dictionary but left out of the form, while mixed values like `SF_S1_1_1` and `A1` stay askable |
| No column left with fewer than two values | One value is not a code system, and the answer describes no set -- a statement about what earns a place in the form, not about what may be asked, so the uncapped form (`--template-top 0`) keeps them (WI-D) |
| Nothing already confirmed | A value whose `meaning` already carries text is not asked twice |

**Every row also says what evidence it has** (P5): the **候选来源** column beside 注释线索
holds `comment_enum` / `comment_mention` / `case_label` / `case_label(桶 N)` /
`case_label(单值分支)` / `case_label(有条件)` / `case_label(体系 k/N)` / `code_alias` /
`same_name_confirmed` / `—`, possibly preceded by a `⚠ 矛盾`.
Exactly three of them are evidence a reviewer (or an Agent
working from `skills/scope-lineage/references/glossary-review-prompt.md`) may **answer the
value from**: `comment_enum` (the column's own comment enumerates it), `case_label` (a CASE
in the corpus labels it one-to-one), or `same_name_confirmed` (a **human** has confirmed the
same value on the same column name elsewhere). None of the rest is:
`comment_mention` is a sentence that happens to say the value, which is a lead for a human (P5b);
`case_label(桶 N)` means this value and N-1 others were put in one bucket, and a bucket name
is a category rather than this value's meaning (P5b); `case_label(单值分支)` means the CASE
that produced this label buckets the column's **other** values or names them all at once in
its ELSE, so it is sorting rather than translating (Q1, Q1b); `case_label(有条件)` means the
label holds only where another predicate of the same CASE holds (Q1b); `code_alias` means the
"label" is itself a code from another coding system
(Q1). `case_label(体系 k/N)` says the column carries N labelling systems and this candidate
came from the k-th -- the column's heading then reads `⚠ N 套标签体系`, and **no value of
that column may be answered on its own** (Q1). `same_name_confirmed` counts a
human confirmation only -- an Agent's own answer spreading along same-named columns would be
an inference proving itself. The `—` rows are the ones somebody has to be asked about.

**`⚠ 矛盾` comes first when it comes** (Q1b): the column's own comment enumerates this value
as one answer while a CASE in the corpus labels it one-to-one as a different one (compared
after trimming and case-folding; a label **contained in** the comment's half counts as
agreeing). Neither half closes the row then -- it goes to the ask-a-human list with both
answers laid out. The review prompt has always said so; the form now decides it for the
reviewer instead of leaving it to be read off two columns by hand.

**One code table copied into many tables is asked once** (Q1): when the same
`(column name, value)` pair is askable in **3 or more** tables, the form stops printing one
row per table and prints one section instead, ``## `*.<column>`（出现在 N 张表）``, listing
the values once under the family key `*.<column>=<value>`; the values it covers no longer
appear in the per-table sections, and a line under the heading says so. The same-named
`.json` uses the same keys, so the two documents still ask the same questions. Two tables
are not a family -- the same column name on two tables may legitimately mean two things,
which is exactly the cross-table conflict a person has to be asked about.

**Two tables are enough when the ontology says they are one thing** (N6): with
`--ontology`, a value askable on **2 or more** representation tables of one concept
attribute collapses into
``## `concept:<id>.<attribute>`（<concept name>·<attribute>，出现在 N 张表）``, asked under
the concept key `concept:<id>.<attribute>=<value>`. A family needs three tables because a
shared name is a coincidence the reviewer still has to rule out; a concept needs two
because the ontology has already asserted that these columns are one attribute -- the
second table is not a coincidence. **Concept sections come before every family and
per-table section**, and the values they cover no longer appear in either, so each value
is still asked exactly once, under the strongest key that covers it. A concept row's
注释线索 and 候选来源 are the union over the attribute's source columns, with the same
`（来自 <table>）` note.

**A family row's evidence is the union over its member tables** (Q1b): usually only **one**
table of a family had the code table written into its comment, and the row asks about the
whole family. So a value's 注释线索 and 候选来源 in a family section are the union over the
members -- the strongest kind wins the cell and `（来自 <table>）` names the member that
supplied it -- and the family row is confirmable whenever **any** member row is, so a family
key can be closed on evidence too. The per-table entries in `glossary.json` are untouched,
and `overrides_applied.family_expansions` means exactly what it did.

**Order and size**: the first version ranked closed sets first and then by observation
count, and a real corpus spent its whole first page on `Y` / `N`, `1` / `0` and
scope-level columns -- the exclusions above are that finding. **Columns carrying evidence
now come first** -- since Q1 "evidence" means the three answerable routes above:
`comment_enum`, a **confirmable** `case_label` (`fan_out` 1, not a lone branch of a sorting
CASE, not conditional, not a `code_alias`, and not overturned by a `⚠ 矛盾`), and
`same_name_confirmed`. A column whose only clue
is a mention, a bucket, a lone branch or a synonym ranks with the ones that carry nothing,
because that is what it is. The rest runs over
**columns**, scored

```
distinct values × 2 + Σ task_count + 3×(has filter_in) + 2×(has case_then) + 2×(comment clue)
```

where a comment clue is one of `编码` / `代码` / `类型` / `状态` / `标记` / `code` / `type` /
`status` / `flag` in the column's corpus comment. It is a **ranking signal only** and never
becomes a value's meaning -- "this column is probably worth asking about" and "I know what
this value means" are different claims. Ties break on the column name, values inside a
column order by task count, observation count and spelling, so two runs over one corpus
produce identical bytes. `--template-top` still caps the number of **values** (default 20);
the cut may land inside a column, and every column before it is whole. `0` means **no cap**:
the form asks about every askable value, single-value columns included.

**What it did not ask about is in the header**: `generated.excluded_values` and
`generated.excluded_scope_columns`, rendered in the markdown as one line,
`> 排除了 N 个开关/数字/日期/中文自述型取值与 M 个 scope 级列。` A form that asks about three columns
has to let a reader tell "the corpus held nothing else" from "everything else was skipped".

**A blank entry is not an answer**: the form ships entirely blank and comes back half
filled, which is normal. When `--overrides` reads a key whose `meaning` is an empty
string it **skips it and counts it under `overrides_applied.blank`** rather than writing
it in as a confirmed empty meaning -- "nobody has said" and "somebody said nothing" are
different claims.

## The write-back loop: how an answer reaches the dictionary and the metadata

Every item of a profile's third piece (the open-questions list) carries a 回写目标 line, and
that line is what routes it. Once the business owner has answered:

```bash
# 1. 业务方在 business_profile.md 的每条待确认项里填 `- 答案：…`
# 2. 把答案分流成两份回写文件（--dry-run 只打印）
python3 skills/scope-lineage/scripts/confirmations.py apply <画像>/business_profile.md \
  --by owner --overrides dict/glossary.overrides.json --patch dict/metadata-patch.json

# 3. 重跑字典与画像，已确认项就不再是问题
scope-lineage glossary --lineage corpus --out dict --overrides dict/glossary.overrides.json
scope-lineage describe --lineage corpus --glossary dict/glossary.json \
  --metadata-patch dict/metadata-patch.json
```

| Write-back target | Which file | Written as |
| --- | --- | --- |
| `术语:<term>` | `glossary.overrides.json` | `terms["<term>"] = {meaning, confirmed_by, date}` |
| `值域:<column>=<value>` | `glossary.overrides.json` | `values["<column>=<value>"] = {meaning, confirmed_by, date}` |
| `值域:concept:<id>.<attribute>=<value>` (N6) | `glossary.overrides.json` | `values["concept:<id>.<attribute>=<value>"] = {meaning, confirmed_by, date}`: one answer written back to every source column of that concept attribute |
| `值域:*.<column>=<value>` (Q1) | `glossary.overrides.json` | `values["*.<column>=<value>"] = {meaning, confirmed_by, date}`: one answer written back to every table that observed the value |
| `字段注释:<table.column>` | `metadata-patch.json` | `columns["<table.column>"] = {comment, confirmed_by, date}` |
| `表注释:<table>` | `metadata-patch.json` | `tables["<table>"] = {table_name_cn, confirmed_by, date}` |

The script's rules:

- **Merge, never overwrite**: a key the target file already holds is kept and counted under
  `kept_existing` — two reviewers can each answer a round without either erasing the other;
- **An unanswered item is skipped and counted**: `- 答案：（待填）`, an empty answer, or no
  answer line at all counts as `unanswered` — a question nobody answered is not a blank answer;
- **A write-back target that is not one of the four is skipped and counted** (`no_target`):
  the template's four-way line left as written is not an answer, and guessing one of the four
  would file the answer under the wrong key;
- `--by` is recorded as each entry's `confirmed_by`, `date` defaults to today and `--date` overrides it;
- **No empty file is created** when nothing was written — an empty file reads as "every
  confirmation was cleared".

In the next round the skeleton already carries those answers as facts, and the prompt requires
that **no `Q` be generated for them** again:

| Skeleton key | Filled by | Meaning |
| --- | --- | --- |
| `fields[].value_domain[].meaning.status = "confirmed"` | `glossary --overrides` | This value's meaning is confirmed |
| `fields[].target_comment_source = "patch"` | `describe --metadata-patch` | The target field's comment came from a write-back |
| `inputs[].comment_source = "patch"` | Likewise | The input table's readable name came from a write-back |
| `confidence.confirmations` | Both | `{values_confirmed, terms_confirmed, columns_patched, tables_patched}`, the four counts of confirmed items |

The patch file's own format, its matching rules and `parse --metadata-patch` are documented in
[Core input formats](input-formats.md).

## describe consumption: fields[].value_domain

`describe` always publishes `fields[].value_domain`, **including without `--glossary`** --
it then holds only what this one statement proves, with every `meaning` `null` (one
statement cannot know what a value means). Passing `--glossary` swaps in the corpus-level
observations along with the meanings a human confirmed.

A `--glossary` path that does not exist or is not valid JSON (exit code 2), or that does
not declare `doc_format: "glossary-json/1"` (exit code 1), is an error -- the same rule
`--tables` follows. Both are JSON objects, so handing `--glossary` the
`glossary.overrides.json` by mistake used to be accepted silently, and the result was a
document with no value domains at all, which reads exactly like a corpus that observed
nothing.

```jsonc
"value_domain": [
  {"value": "PAID", "sql_literal": "'PAID'", "kind": "literal",
   "seen_in": ["rule:003", "mc:004"], "closed_set": true, "meaning": {"text": "已支付", "status": "confirmed"}},
  {"value": "REFUND", "sql_literal": "'REFUND'", "kind": "literal",
   "seen_in": ["rule:003"], "closed_set": true, "meaning": {"text": "Payment status; REFUND means refunded", "status": "candidate"}},
  {"value": "%UNIT_OUT_%", "sql_literal": "'%UNIT_OUT_%'", "kind": "pattern",
   "seen_in": ["rule:007"], "closed_set": null, "meaning": null}
]
```

| Rule | Detail |
| --- | --- |
| When it appears | Only when non-empty; a field with no observed value carries no such key |
| One entry per value | Deduplicated by (`value`, `kind`): a value several observations prove (two CASE branches, two branch scopes) is written once, and the evidence is merged into `seen_in` (deduplicated, order preserved). A field's domain is a **set** of values; how often each was seen belongs in `seen_in` |
| Entry order | The order the values were **first observed**; never re-sorted |
| `kind` | `literal` (an enumerated value) or `pattern` (a `LIKE` / `RLIKE` match shape). A `pattern` always has `closed_set: null`, takes no part in the closed-set decision, and never reaches the `summary` suffix |
| Matching by source column | A field inherits its source physical column's values only when **every step of the chain** is `DIRECT` / `UNION` (the field's own `transform` and that source's `sources[].transform`; one non-pass-through step anywhere breaks it), and only the observations that pin the column with `=` / `IN` or match its shape with `LIKE` / `RLIKE` travel. `CASE WHEN pay_status = 'PAID' THEN 'Y' ELSE 'N' END` reads `pay_status`, but `'PAID'` is emphatically not a value of `paid_flag` |
| Matching by target table + column name | The `case_then` / `union_constant` / `constant_projection` observations match by **target table (normalized by dotted suffix) and column name**, which is how a CASE's enum reaches the same-named target field. Matching by column name alone published every label any task ever wrote into a `status` as a value of every other `status`, and `mart.orders.status` says nothing about `mart.tickets.status`. An observation that stayed on a scope and never reached a named target column (a CASE inside a CTE) belongs to no table and keeps speaking to the same-named field of its own statement only |
| Type guard | A target column declared numeric (`decimal` / `int` / `bigint` / `double` …) or temporal (`date` / `timestamp`) admits same-typed literals only: a quoted `'Y'` never lands on an amount column, while a quoted `'0'` / `'2026-01-01'` still counts |
| `closed_set` | `true` means this value belongs to a set the SQL proved closed; `null` means **not proven closed**, never "proven open". The verdict is the **column's**: every value of one field is either all `true` or all `null`. Two proofs make it `true` -- the column's own last-step CASE is exhaustive (an ELSE, and every branch a constant), or a pass-through source column carries a closed `IN` list |
| `closed_for` | Only on `value_domain` entries whose `closed_set` is `true`: the claim the closure rests on (the shape of `key_claim` in `semantic-doc.md`). With `rule` `R-CASE-OUTPUT` the `subject` is the batch that writes the column (`write_batch`); with `R-IN-FILTER` it is the rows of the statement that wrote the `IN` filter (`query_rows`) |
| `sql_literal` | The literal the author wrote. The `- 取值：` line of `semantic.md` shows it, while `value_domain[].value` and the overrides keys use the unquoted form |
| `meaning.status` | `confirmed` (human) or `candidate` (a literal comment hit) |
| `summary` suffix | Only a **confirmed** meaning is appended to the sentence (`；取值：'PAID'（已支付）`, at most 3): a candidate is "some comment happens to contain this value", and putting it into the line a reader stops at would read as a definition |
| `confidence.metadata_coverage.glossary` | `{values_total, confirmed, candidate, rule_values_total, rule_values_confirmed, field_values_total, field_values_confirmed, enumerable_total, enumerable_confirmed}`; absent when the statement has no value observation at all. `values_total` is the deduped **union of field values and rule-referenced values**, keyed by `(column name, value, kind)` — a code pinned by a `WHERE` and carried unchanged into the output column of the same name is **one** question to answer, not two; `confirmed` / `candidate` count over the same union. `enumerable_total` narrows that union to the **codes somebody can be asked to name**, and it is the denominator the coverage ratio in the profile's generation record (来源标签与证据) is taken over (`enumerable_confirmed / enumerable_total`): a physical column's literal, observed in a `filter_eq` / `filter_in` / `case_then` / `union_constant` / `constant_projection` context, not shaped like a date, and — for a bare number — written as an `IN` member, a CASE label or a projected constant rather than only pinned by `=`. A batch date and a `= 0` guard are observed values that no owner will ever confirm, and counting them made that ratio read as permanent failure. Q1 also makes it apply **the same askable rule the form does** (`glossary_values.askable_value`: a switch, a bare number, a date-shaped literal and a CJK-prose value are all unaskable unless the column's own comment enumerates them) -- written twice, the two drifted apart, and a reader saw a denominator larger than the set of rows the form actually printed. When the dictionary carries a concept layer (`glossary --ontology`), the block also gains `concept_attributes_total` / `concept_attributes_with_confirmed_values` (N6): how many concept attributes **this task touches**, and how many of them already have at least one confirmed value. Counted over the column names this task uses rather than over the corpus -- a corpus-wide count says the same number for every task and answers nobody's question about this one -- and the two keys are **absent**, not zero, when there is no concept layer |

Section 5 of `semantic.md` gains one `- 取值：` line per field subsection: a confirmed
meaning is written plainly, a candidate is prefixed `? `, and neither gives 「待确认」.
When every **enumerated** value in the column is closed, the line adds
「（该列取值已被 SQL 证明封闭）」 -- and because `closed_set` is the column's verdict, one
column can no longer hold some closed values beside some unproven ones.
The trailing `SQL事实` tag vouches for the values only --
a meaning is not a SQL fact, so its three-state marker is written inside the value.

WI-2.4b adds two bounds to that line:

- at most 12 enumerated values; past that it writes
  「等 N 个，完整见 semantic.json value_domain」 -- the line is a summary, `semantic.json`
  is the record;
- a `pattern` is never listed beside the enumerated values. It trails the line under its
  own 「匹配模式：…」 label and carries no 「待确认」 marker, because a match shape is not a
  code waiting for somebody to define it.

### The rule and term layers: `rules[].value_meanings` and `term_meaning` (WI-2.12)

A warehouse keeps most of its business codes off the output columns: in
`WHERE product_code IN ('01','07')`, in a join's extra condition, in a CASE **condition**.
A `value_domain` hangs off an output column, so a corpus could confirm all seventeen codes
and a task's document would still explain four fields — the answer never reached the line
the code is written on. With `--glossary`:

| Where it lands | What it carries |
| --- | --- |
| `rules[].value_meanings[]` | Every code this rule pins a column to, as `{column_ref, value, sql_literal, meaning}`. Only the constants of `=` / `IN` / `<>` and of a CASE **condition**; a `LIKE` / `RLIKE` shape is not a business code and a join key compares two columns. Deduped by `(column_ref, value)`, in the order the rule writes them, `meaning` null while nobody has answered — what is missing is the answer, not the question |
| How it is attributed | Exactly as the collecting side attributes it: a physical table name only when exactly one of the rule's `fields[]` carries the name (reusing the `values[]` by-column index and the dotted-suffix normalisation), a scope-level reference otherwise. A scope-level reference **only matches entries this very task observed**: `cte.flag` in another task is another CTE that happens to share a spelling |
| `inputs[].used_columns[].term_meaning` | The dictionary's **human-confirmed** meaning for that column NAME from `terms[]`, `{text, status}`, published beside the column's own `comment` |
| `fields[].term_meaning` | The same `{text, status}`, but only where the field's `target_comment` is **empty**: a term is not a comment, and filling that slot would publish a comment the metadata does not have |
| `confidence.confirmations.rule_values_confirmed` | How many codes the rule layer has answered, counted apart from the field layer's `values_confirmed` |

Three matching changes in `semantic.md`: a restated filter / join in section 3 ends in
「（取值：'01'＝消费贷）」 (only the answered ones, 「等 N 个，见规则表」 past three);
section 4's rule table gains a 「取值含义」 column after 「条件」 (absent as a whole when
nothing was answered); and a field subsection in section 5 gains a
`- 术语：…（人工确认）` line after `- 目标注释：`, with a matching 「术语」 column in the
「完整字段清单」.

## The sections of glossary.md

One section per column name (`## <column name>`), holding in order: the term lines (the
merged comments, a `⚠` conflict note, the tables missing a comment, the column meaning),
the value table (value / column reference / kind / task count / context / closed set /
meaning), and the parameterised-value lines. A column name with neither a comment nor a
single constant comparison is named once, in the trailing "other columns" section.

With `--dictionary` a section **「码值字典」** follows the summary: the counts, one row per
bound column (set, overlap, other agreeing sets, values the dictionary lacks), the
ambiguous and unbound columns, conflicts with a human answer, and the families.

With `--ontology` one more section sits between the summary and the column sections:
**「按概念」** (N6), one row per concept attribute, naming the concept (id and name), the
attribute, its table count (`representation_count`), its columns, the merged term (a
comment conflict still marked `⚠`), and the attribute's values as "confirmed / total";
the two lines above the table say how many concepts and attributes it covers, how many
of them span 2 or more tables, and that provisional concepts are not among them. It is the same facts read the other way round
-- not "what does this column name mean" but "what does this concept call this thing, and
how much of it has anybody answered" -- and it is the table a reviewer reads to decide
which single `concept:<id>.<attribute>=<value>` key to write.

Same input, same bytes: the document carries no timestamp, every list and table is sorted
on a stable key, and the order the corpus was read in does not change the result.

## What it does not do

- It does not name fields in business terms, does not guess what a code means, and does
  not present an observed value set as a complete enumeration;
- it does not connect to a database to sample values;
- it does not decide a comment conflict for the authors -- both readings stand side by
  side, for a human to answer.
