English | [中文](../zh-CN/tables-doc.md)

# tables.json / tables.md corpus-level table cards (tables-json/1, tables-md/1)

`scope-lineage tables` walks every `lineage.json` under one corpus directory, builds one
[semantic profile](semantic-doc.md) per task, and merges the producing and consuming sides
of **the same table** into one card: who writes it, what one of its rows represents, which
columns it has, who reads it, which columns they read and how.

One task's `semantic.json` answers "what does this task do". A table card answers the
question a single task can never answer — **"what is this table"**. The upstream task has
already proved its output's grain and keys; the downstream task no longer has to guess.

## Position: a corpus-level derived view, not a business definition

- A table card is a **derived view** of the versioned contract, a sibling of
  [mapping.md](mapping-doc.md) and [semantic.json](semantic-doc.md): every line comes from
  some task's `lineage.json` and links back by task name, `statement_id` and column name.
- Every line on a card traces to a concrete statement in the corpus. Core does exactly
  three things here: **merge, count, and restate in structural words**. It does not name a
  table in business terms, judge its type (wide table / dimension / metric table), or guess
  what a column means — those absences are the design.
- Stability tiers match the semantic document: contract ids, table names and column names
  are join keys; `tables.json` key names are stable within `tables-json/1`; wording and
  layout may be adjusted, so machines should read the JSON, not the Markdown.

## Usage

```bash
# A corpus directory: lineage.json is found recursively, artifacts are written to --out
scope-lineage tables --lineage /path/to/corpus --out /path/to/tables

# Machine-readable JSON only
scope-lineage tables --lineage /path/to/corpus --out /path/to/tables --format json

# With exported sample values (a CSV, a directory of them, or a samples/1 JSON)
scope-lineage tables --lineage /path/to/corpus --out /path/to/tables \
  --samples /path/to/samples.csv --samples-top 5

# With the schema: a consumer's partition reads judged as semantic packet --schema judges them
scope-lineage tables --lineage /path/to/corpus --out /path/to/tables --schema /path/to/schema

# Across corpora: fold in a tables.json another corpus already produced (repeatable)
scope-lineage tables --merge /path/to/a/tables.json --merge /path/to/b/tables.json \
  --out /path/to/tables
```

Three artifacts:

| File | Read by | Content |
| --- | --- | --- |
| `tables.json` | machines / RAG | the main artifact, `doc_format: "tables-json/1"` |
| `tables.md` | people | index: table / producing tasks / consuming tasks / comment present / business domain / key confidence |
| `tables/<db.table>.md` | people / RAG chunked per table | one card per table, six fixed sections |

Python API (consumes semantic profiles, the same path the files are written through):

```python
from scope_lineage import build_semantic_profile, build_table_cards
from scope_lineage import render_table_card_markdown, render_table_index_markdown

profiles = [build_semantic_profile(document, diagnostics) for document, diagnostics in corpus]
cards = build_table_cards(profiles, artifact_root="/path/to/corpus")
index = render_table_index_markdown(cards)
card = render_table_card_markdown(cards["tables"][0])
```

- `--lineage` behaves exactly as it does for `render` / `describe`: one `lineage.json` or a
  tree searched recursively for it, with the sibling `diagnostics.json` paired
  automatically; documents of an unknown version are skipped and counted in directory mode.
  With `--merge` it may be left out (merge-only mode); leaving out both is an argument
  error (exit code 2).
- `--merge` takes a `tables.json` written over **another** corpus, and repeats; see
  "Merging across corpora" below.
- `--out` is required: a table card is a corpus-level artifact, so there is no "next to the
  lineage.json" place to put it.
- `--format` takes `json`, `md` or both (default `json,md`); anything else is an argument
  error (exit code 2).
- `--samples` takes a file of sample values **somebody exported** (see "Sample values"
  below); `--samples-top` is how many distinct values each column publishes (default 5).
  Without `--samples` the artifacts are byte-identical to what they were before this
  feature existed.
- `--schema` (plus `--schema-fallback`, repeatable) takes the same metadata as `parse --schema`.
  With it, a consumer's `partition_filter` usage of the table is judged the way
  `semantic packet --schema` judges it: one condition at a time, the metadata's partition
  columns first, and a JOIN's ON that picks partitions counts too -- the same answer as a
  packet's section 3, its 4.2 and a source packet's readers. Without `--schema` the
  artifacts are byte-identical to what they were before this option existed; see what
  `consumer_usage_counts` then counts, below. With `--merge` alone (no `--lineage`) there
  is no consumer statement to judge: `--schema` is ignored, and each merged card keeps the
  counts it was written with.
- Deterministic: the same corpus produces the same bytes whatever order it was walked in.

## Incremental runs: `--incremental` / `--no-cache` / `--cache-from`

One or two tasks changed, and the rerun still reads and re-derives every task in the
corpus. `--incremental` narrows that pass to the tasks whose fingerprints moved:

```bash
scope-lineage tables --lineage /path/to/corpus --out /path/to/tables --incremental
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
- **A page this command published earlier and no longer publishes is removed**, with or
  without `--incremental`: a card for a table no task touches any more. Only
  `tables/*.md` directly under `--out` is ever deleted, and only a file this command's own
  record names -- the index's `written` list, or the `tables.json` the earlier run wrote beside
  the pages. A file you put there, or one another command published into a shared `--out`,
  stays. A `--format json` run does not touch the markdown.

## Merging across corpora: `--merge`

A corpus can only prove what its own tasks wrote. The statement that proved a table unique
by some key is often in another batch of tasks entirely, and until the two `tables.json`
documents are one, everything downstream has to settle for "this JOIN may fan out".
Merging is not a convenience: it is the only way a card, a `safe` verdict or an ontology
relation gets to stand on evidence from **more than one corpus**.

```bash
# Merge only: no corpus to walk, just cards to fold together
scope-lineage tables --merge /path/to/a/tables.json --merge /path/to/b/tables.json \
  --out /path/to/merged

# Walk a corpus and fold somebody else's cards in (the files first, this corpus last)
scope-lineage tables --lineage /path/to/corpus --merge /path/to/a/tables.json \
  --out /path/to/merged
```

- **The grouping rule is unchanged**: the card's own dotted-suffix rule, `aliases` unioned,
  the most qualified spelling as the primary name. A table with half a card in each
  document (the producer in A, the consumers in B) comes out as one whole card.
- `produced_by[]` / `consumed_by[]` are unioned and deduplicated by
  `(task, statement_id, corpus)` — **the same task name in two corpora is two tasks**:
  those are two walks of two trees, and nothing here assumes they are the same code. Every
  entry therefore gains a `corpus` (the source document's `corpus.artifact_root`, or
  `corpus:N` when the document recorded none), so borrowed evidence can always say which
  tree to look in for the task behind it.
- **Entries go to the card of the spelling their statement used**: when an alias becomes
  ambiguous in the merge (corpus 1 folded a bare `t` into `ods.t`, corpus 2 brings `dwd.t`),
  `t` gets its own card holding only the entries whose `as` is `t`; entries that wrote or
  read `ods.t` stay on the `ods.t` card. On the merged card an entry's `as` is re-stated
  against the new primary name. A `tables.json` written before `as` existed (a card with
  `aliases` and no entry carrying `as`) cannot say which spelling an entry used, so its
  entries are listed on both cards, as before.
- `columns[]` are unioned: **the order comes from the first document that declared them**
  (that is some catalog's declared order), and a column only a later document knows about
  is appended. `used_in_corpus` is OR-ed, `consumer_usage_counts` are summed, and `samples`
  are unioned in first-seen order, capped at the widest top-N any document published — a
  card keeps the values but not their counts, so a merge cannot re-rank by frequency and
  must not publish a wider column than either document did.
- `coverage` is recomputed and `findings` are re-derived over the **merged** evidence: a
  table nobody read in A stops being `never_consumed_in_corpus` as soon as B's reader is on
  the same card, and producers from two corpora that disagree on the candidate keys still
  raise `producer_key_conflict`, with each side's `corpus` on the `evidence[]`.
- The document gains a top-level `merged_from[]`, one entry per original corpus (`corpus`
  and `task_count`). `corpus.artifact_root` is `null` — there is no single tree to walk
  again, and `merged_from` is the list that replaces it — and `corpus.lineage_digests` is
  keyed by `<corpus>/<task>`, because two corpora may hold a task of the same name at two
  different revisions and quietly keeping one of them would be a lie.
- **Merging one document is the identity**: a document that was not merged with anything
  carries neither `corpus` on its entries nor `merged_from`, and is byte-identical to what
  it was before this feature existed. Merging in two steps and merging in one publish the
  same `merged_from`.
- Deterministic: the result is sorted by table name, whatever order `--merge` was given in.
  That order decides only which document is "the first one" — the table comment, the
  business placement and the column order come from it.
- Sections 4 and 5 of the card markdown each gain a `语料` (corpus) column once a card has
  been merged; an unmerged card does not carry it.
- **`--merge` always folds in everything.** `merge_table_cards` has one more argument, and
  it is for the ontology only: `needed` (Q6) narrows the merge to the table names a corpus
  actually wrote, so borrowing a large foreign batch costs the corpus rather than the
  batch. That path is `ontology --tables` (see [ontology-doc.md](ontology-doc.md),
  "Cross-corpus evidence"); this one is not — the `tables.json` written here is for readers
  with no corpus in hand, and a card missing from it is simply missing.

Python API:

```python
from scope_lineage.render.table_cards import merge_table_cards

merged = merge_table_cards(first_tables_json, second_tables_json)
```

## tables.json structure (tables-json/1)

```jsonc
{
  "doc_format": "tables-json/1",
  "corpus": {"artifact_root": "…", "task_count": 5, "lineage_digests": {"<task>": "…"}},
  "merged_from": [{"corpus": "…", "task_count": 5}],   // only after a --merge
  "samples_applied": {"sources": ["…/samples.csv"], "columns_sampled": 1,
                      "unmatched": ["mart.t.no_such_column"]},   // only with --samples
  "tables": [
    {
      "table": "spark_catalog.mart.customer_daily",   // normalized primary name (longest spelling)
      "aliases": ["mart.customer_daily"],             // the other spellings seen in the corpus
      "comment": null,                                 // metadata fact; absent means null
      "domain": null, "project": null, "owner": null, "layer": null,  // table-level metadata facts
      "kind": "physical",
      "produced_by": [
        {"task": "…", "statement_id": "stmt:001",
         "corpus": "…",                                 // only after a merge
         "as": "mart.customer_daily",                   // only when the statement's spelling differs from table
         "stmt_kind": "INSERT_OVERWRITE",
         "partition": {"columns": ["dt"], "mode": "static", "spec": {"dt": "'20250101'"}},
         "grain": {"basis": "group_by", "keys": ["customer_id"],
                   "evidence": ["logic:ROOT:group_by:001"]},  // evidence: only when the producer recorded any
         "candidate_keys": ["customer_id"], "key_confidence": "proven",
         "fields": [{"column": "…", "comment": null, "summary": "…", "structural_role": "measure"}],
         "refresh": {"cycle": "day", "cron": "…", "source": "task_meta"},
         "header_comments": ["…"], "lineage_digest": "…"}
      ],
      "consumed_by": [
        {"task": "…", "statement_id": "stmt:001", "role_in_task": "driving", "roles": ["driving"],
         "columns": [{"name": "customer_id", "usages": ["join_key"]}],
         "read_by_scopes": ["ROOT"]}
      ],
      "columns": [
        {"name": "customer_id", "type": "string", "comment": null,
         "produced_summary": "…", "consumer_usage_counts": {"join_key": 2, "filter": 1},
         "used_in_corpus": true,
         "samples": ["C-001", "C-002"]}             // only with --samples, and only when this column got values
      ],
      "coverage": {"column_comment_ratio": 0.0, "table_comment": false, "producers": 1, "consumers": 2,
                   "columns_used": 2, "columns_declared": 3, "columns_sampled": 1},
      "findings": [{"kind": "never_consumed_in_corpus", "text": "…",
                    "evidence": [{"task": "…", "statement_id": "stmt:001"}]}]
    }
  ]
}
```

- `produced_by[].as` / `consumed_by[].as` (optional): the spelling (normalized) the
  statement used for the table, present only when it differs from the card's `table` (the
  statement that wrote `mart.customer_daily` above). `tables --merge` reads it to put each
  entry on the right card.
- Each `produced_by[]` entry comes from that task's semantic profile (`task`,
  `output_shape`, `fields`); `refresh` comes from the task JSON's `meta`
  (`schedule_cycle` / `schedule`) and stays `null` when none was supplied — a cadence is
  never guessed from a partition column or a table name. The 更新频率 column of the
  Markdown shows the cycle, or the cron when the cycle is missing or the literal `unknown`.
- `produced_by[].grain.keys` names each logical key by its target column; a key the SELECT
  never projected (`GROUP BY id, upper(k)` writing only an aggregate) is written as the
  expression it groups by, `` UPPER(`a`.`k`) ``, never as `None`. `grain.evidence` (optional,
  present only when non-empty) is the producer's own `output_shape.grain.evidence`: the
  logic blocks behind the grain, or the reason its walk stopped; a reader's
  `card.grain_text` quotes the first entry when the producer could not decide its grain.
- A MERGE producer's `grain`, `candidate_keys` and `key_confidence` are its written batch's
  (M1; they used to be `unknown` / `[]` / `none`). They still say nothing about the table:
  a merging producer is an appending one, so the card's `key_claim` is defeated.
- `produced_by[].batch_write_keys` (M4), present only when non-empty: the target columns
  that producer's batch is deduplicated or grouped on -- a MERGE's USING dedup keys, else its
  `candidate_keys`, partition columns left out. A batch key, not the table's key; a
  window reading the table in another task is compared with it
  (`window_partition_narrower` in [semantic-doc.md](semantic-doc.md)).
- `produced_by[].validity_window` (round-3 G6), present only when that producer writes a
  validity window: the profile's `output_shape.validity_window` copied as is
  (`{start, end, partition, default?, condition?}`, see [semantic-doc.md](semantic-doc.md)) --
  the end column is `LEAD(start) OVER (PARTITION BY partition ORDER BY start)`. Another
  task reading the table at a point in time decides its fan-out with it (see "Cards decide
  a fan-out" below).
- `consumed_by[].columns` lists only the columns a logic block **actually reads**;
  `columns[]` is the union of every field the metadata declares
  (`related_metadata.*.declared_columns[]`, in DDL order) with the produced fields and the
  consumed columns, so even a read-only table has a full column list and an eighty-column
  table is not cut down to the four columns this corpus happened to touch.
- `columns[].used_in_corpus` says whether any task in the corpus wrote or read the column.
  A `false` column keeps an empty `consumer_usage_counts` and a `null` `produced_summary`:
  it is "declared by the metadata, never touched by this corpus", not "used by nobody".
  `coverage.columns_used` / `coverage.columns_declared` are the same fact as two counts;
  `columns_declared` is `null` (not 0) when no document declared the table.
- `consumer_usage_counts` uses `filter`, `partition_filter`, `join_key`, `join_condition` (a physical column a JOIN's extra ON condition reads under its own name; a derived column's inputs do not count), `group_by`,
  `window_partition`, `window_order` and `output`, published in that order; a key whose
  count is zero is not published.
- What `partition_filter` counts: with `--schema`, the packet's judgment (see `--schema`
  above). Without it, only the lineage's whole-WHERE name rule -- a WHERE that reads nothing
  but `dt`, `ds`, `pt`, `bizdate`, `biz_date` -- so `dt = x AND st = 0`, a partition column
  outside that list and a JOIN's ON that picks partitions are counted as `filter` /
  `join_condition`, while a listed name the metadata says is no partition column is counted;
  so the count can differ from the partition reads a packet marks -- usually lower, higher in
  that last case.
  Section 3's consumer-usage column and section 5's "how it is used" column read these
  same usages.

### Table-name normalization

One corpus commonly records the same table at several qualification levels (`mart.t` where
it is read, `catalog.mart.t` where it is written). Cards group those by the **dotted-suffix**
rule (the same semantics as `_same_table` in `skills/scope-lineage/scripts/query.py`), take
the **most qualified spelling as the primary name**, and publish the rest under `aliases`
rather than dropping them.

Suffix merging happens **between qualified names only**. An unqualified name is never the
bridge: `ods.t` and `dwd.t` are two tables, and one script that wrote a bare `t` may not
merge them into one card. A bare name joins a card only when **exactly one** dotted table
in the corpus matches it by suffix; when several do, it gets a card of its own and that
card's `findings` carry `ambiguous_bare_name`, for a person to confirm which table the
script actually reads and writes.

The same holds one level up. Names are normalized first (quotes dropped, lower case, a leading
catalog dropped only when `SCOPE_LINEAGE_CATALOG_PREFIXES` names it), so a quoted `` `ODS`.`Orders` ``
writer and an `ods.orders` reader are one card, while `cat1.ods.t` and `cat2.ods.t` stay two
cards when their catalogs are not configured. An `ods.t` written beside both could be either:
it gets its own card with `ambiguous_bare_name` (the finding keeps its name although the name
is qualified).

### Sample values (`--samples`)

Core does not connect to a database, so "what does a value of this column look like" can
only be answered by a file **somebody else exported**. `--samples` accepts three shapes: a
CSV whose header is `table,column,value[,count]`, a directory holding such CSVs (searched
recursively for `.csv`/`.json`), or a `samples/1` JSON.

```csv
table,column,value,count
mart.customer_daily,country_code,US,30
mart.customer_daily,country_code,JP,20
mart.customer_daily,country_code,CN,10
```

```json
{
  "doc_format": "samples/1",
  "samples": [
    {"table": "mart.customer_daily", "column": "country_code", "values": ["US", "JP", "CN"]}
  ]
}
```

- **The table name is matched by the table identity**: quotes and case ignored, a configured
  catalog dropped, and a spelling that differs only by qualification matched when the file
  holds no other table it could be -- so `spark_catalog.MART.t` on a card finds rows for
  `mart.t`, but rows for `cat1.mart.t` and `cat2.mart.t` stay with their own cards. Column
  names ignore case too.
- **At most N distinct values per column** (default 5, `--samples-top`): ordered by `count`
  descending where the file gave counts, otherwise in file order; a repeated value takes
  one slot, not two.
- **Redaction is always on and there is no flag that turns it off**: sample values are the
  most PII-prone input this tool ever reads, so every value is trimmed and then passed
  through the same shape masking SQL comments get (email → `<email>`, mobile or
  international number → `<phone>`, ID number → `<id>`), and a value longer than 64
  characters is cut with `…`. It is *shape* matching, neither exhaustive nor certain — do
  not export a genuinely sensitive column.
- **A row that matches nothing is reported, not dropped**: a key the file names but no
  table or column in the corpus answers to lands in `samples_applied.unmatched[]`
  (`table.column`, in the file's own spelling), and the CLI prints
  `samples_columns=N, samples_unmatched=N` with the keys listed.
- A missing file, a directory with nothing readable in it, a wrong CSV header, a JSON that
  is not `samples/1` and a non-integer `count` all exit with code 2 and one sentence — not
  a traceback.
- Three things appear on the card: `columns[].samples[]` (**absent** for a column that got
  no values), `coverage.columns_sampled`, and the top-level `samples_applied`. The card
  Markdown's section 3 gains a "Sample values" column rendered as
  `` `'US'`、`'JP'`、`'CN'` ``. Without `--samples` none of them appear.

### What never becomes a table

- **Session-scoped relations**: a `CREATE TEMPORARY VIEW` and friends live only inside the
  script and no other task can read them; the rule is the one the task document's
  `final_table_states` / `produced_tables` already applies;
- **`directory:` targets**: writing a directory is not writing a table, and no catalog
  declares one.

Neither becomes a card, and neither shows up in another table's `aliases`.

## The six sections of `tables/<db.table>.md`

| Section | Question it answers | Source of the facts |
| --- | --- | --- |
| 1 What this table is | table comment, business placement (domain / project / owner / layer, shown only when the metadata states it), alias spellings, producing/consuming statement counts, and 「本语料用到 n/N 个字段」 (only when `columns_declared` is known) | metadata facts + the producing statements' header comments (`SQL注释`, quoted verbatim) |
| 2 What one row represents | each producing statement's grain, logical keys, candidate keys, key confidence | structural inference (evidence is the `statement_id`) |
| 3 Columns | column / type / comment / sample values (only with `--samples`) / one produced-side sentence / consumer usage counts; a column the corpus never touched shows `—` for its usage, and above 20 of them they move below the used ones under a one-line note | metadata facts + SQL facts + structural inference + exported sample values |
| 4 Who produces it | task, statement, write mode, partition, refresh cadence; a merged card gains a corpus column | SQL facts + task metadata |
| 5 Who consumes it | task, statement, role (the same vocabulary as `inputs[].role_in_task`, including B2's `filter_partner` — see [semantic-doc.md](semantic-doc.md)), which columns, how they are used; a merged card gains a corpus column | SQL facts + structural inference (the role) |
| 6 Governance leads | multiple producers, key conflicts, never read, never written | SQL facts (evidence is `<task>/<statement_id>`) |

Line tags follow [semantic.md](semantic-doc.md): `（元数据事实）`, `（SQL事实）`,
`（结构推断；证据 …）`, `（SQL注释）`. The file name replaces `/`, spaces and anything else
a file system refuses with `_`.

Each card also carries `key_claim`: what its producers' keys say about **the table** (the shape of `key_claim` in `semantic-doc.md`; `null` when no producer offers a key). The `subject` is `table_state`; a whole-table overwrite gives `R-REPLACE-STATE`, a partition overwrite `R-PARTITION-STATE` with the partition columns in `content`; `defeaters` name what withdrew the proof -- `appending_producer` (a producer appends or merges) or `producer_key_conflict` (the producers disagree on the key) -- and then `status` is no longer `proven`. A merge recomputes it over the merged `produced_by`.

`findings[].kind` has exactly five values, each meaning "this is observable in the corpus"
rather than a verdict:

| kind | Meaning |
| --- | --- |
| `ambiguous_bare_name` | the name carries no database qualifier and several tables in the corpus could be it; they were not merged, and a person has to confirm which one |
| `multiple_producers` | more than one write statement writes this table; which result a reader sees depends on scheduling order |
| `producer_key_conflict` | the producing statements disagree about the candidate key, so a person has to settle the definition |
| `never_consumed_in_corpus` | no task in the corpus reads it; it may be an external hand-off, or an unread output |
| `never_produced_in_corpus` | no task in the corpus writes it, so what one of its rows represents cannot be proved here |

## describe consuming the cards: `describe --tables`

```bash
scope-lineage tables   --lineage /path/to/corpus --out /path/to/tables
scope-lineage describe --lineage /path/to/corpus/one_task/lineage.json \
  --tables /path/to/tables/tables.json
```

With `--tables`, `semantic.json` gains three things (matched on the normalized table name),
and a fourth is **rewritten**: `output_shape` (see "Cards decide a fan-out" below):

```jsonc
{
  "task": {
    "downstream_consumers": [{"task": "…", "role_in_task": "driving", "columns": ["customer_id"]}]
  },
  "inputs": [
    {"table": "mart.customer_daily",
     "card": {"produced_by_task": "…", "grain_text": "分组聚合后的一行；逻辑键 customer_id；…",
              "candidate_keys": ["customer_id"], "key_confidence": "proven",
              "comment": null, "refresh": {"cycle": "day", "cron": "…", "source": "task_meta"}}}
  ],
  "confidence": {
    "metadata_coverage": {"table_cards": {"inputs_with_card": 1, "inputs_total": 3, "consumers": 2}}
  }
}
```

`semantic.md` gains two things: section 1's input table grows a "一行是什么（来自生产任务）"
column, and the target-table lines are followed by a "下游消费：…" line.

- When no task in the corpus writes an input table, that input's `card` is `null` and the
  table cell reads "⚠ 本语料内无生产任务" — **"no corpus was supplied" and "the corpus
  proves nobody writes it" are different answers and never render alike**.
- When there IS a producing task but that task could not decide its own grain,
  `card.grain_text` reads `生产任务 <task> 未能判定粒度（<why the upstream grain walk
  stopped>）` rather than opening with 「未知」 — "no producer" and "a producer that could
  not tell" are two different answers as well.

### Cards decide a fan-out

One statement can never prove a physical table unique by the join keys, so a JOIN onto one
could only end at `unknown` / 「物理表无主键事实」. A table card holds another task's proof, so
`describe --tables` hands the cards to **the build itself**
(`build_semantic_profile(..., table_cards=...)`): there is one fan-out verdict, and a card is
simply its fourth source of evidence. Everything derived from `output_shape` — a field's
`candidate_key` role, the `inferred_items` counts — therefore sees the same answer:

| Condition | Result |
| --- | --- |
| The JOIN's right side is a physical table whose card has `key_confidence: "proven"` and whose `candidate_keys` are a subset of that JOIN's right-side key columns | that risk becomes `safe`, its `reason` reads 「生产任务 `<task>` 已证明 `<keys>` 唯一（表卡）」, and it carries `basis: "table_card"` |
| The same, but the card's `key_confidence` is `candidate` | still `safe`, but the `reason` says 「表卡候选键，未证唯一」 and the statement's whole `key_confidence` is capped at `candidate` -- only when this JOIN comes after the GROUP BY / DISTINCT / ranking dedup that makes the grain (downstream of it); before it, the grouping still proves the output key unique (B12) and `proven` is not capped |
| The card's `key_confidence` is `proven_unexposed` or `none`, or the join keys do not cover the candidate keys | nothing is re-decided; the original verdict stands |
| The card holds a key, but the JOIN has no usable key pair at all (an ON clause joined by OR, say) | nothing is re-decided, the verdict stays `unknown`; the `reason` reads 「该 JOIN 无可证明的连接键，右侧唯一性无从判定」 rather than 「物理表无主键事实」 -- the table has a key fact, what is missing is this JOIN's key |
| Some producer appends (`INSERT INTO`) or merges (`MERGE`) into the table, or the producers disagree on the candidate keys | re-decided `unknown`, the `reason` saying why: the key is unique within one batch only / which version is read depends on the schedule (F2) |
| The JOIN's right side is not the physical table but a subquery or CTE holding one table's rows -- every scope down to the table reads one input and only filters, and the join columns reach the table unchanged (G5a-2) | the card of that table is asked as above, with the WHERE equalities on the way as pins; a card with no answer leaves the original verdict |
| Such a row subset reads the table at one point: the top-level WHERE conjuncts on the way hold `start <= X` and `end > X` (also written `X >= start`, `X < end`) for one literal or `${…}` X; one producer on the card carries `validity_window`, the ON clause's right-hand columns cover its `partition`, this statement's metadata declares start and end of one type, and no producer of another task writes either column (round-3 G6) | decided before the rows above. A whole-table overwrite writing the window gives `safe`; a MERGE gives `unknown`, because it matches on (partition, start) and nothing proves that pair unique in the table. The `reason` reads 「表卡：<task>/<statement> 以 LEAD(start) OVER (PARTITION BY partition ORDER BY start) 写 end，有效期首尾相接；本侧按 start <= X < end 读」, then the conclusion and its condition (「若表中 (partition, start) 不重复，每个 partition 至多一行有效、不放大；不成立时（(partition, start) 重复）右侧同一 partition 可能多行有效、会放大（写入方 MERGE 此时多行匹配，结果取决于引擎）」); when the card's producers' `batch_write_keys` hold columns the window does not partition by, it adds 「写入键比窗口分区多出 <columns>」 and the consequence, and when ON holds such columns, 「ON 另按 <columns> 关联……则关联不到」. `basis` is `table_card`; the `claim`'s rule is `R-VALIDITY-WINDOW` (`conditional` for a MERGE, with `conditions` `[["validity_rows_unique", [partition…, start]]]`, on the premise `A-WRITERS-CLOSED`). A validity table whose old versions are closed by a hash comparison is not covered: one SQL statement cannot prove its intervals do not overlap |
| A producer writes by partition, and the JOIN neither matches the partition columns in ON nor pins the right table's partition columns to a constant in WHERE | re-decided `unknown`, the `reason` saying the key is unique within each partition only; matched or pinned, the verdict is `safe` as before (F2) |

`candidate_keys`, `unexposed_keys`, `key_evidence` and `key_confidence` are all derived from
the final risk set — they were always functions of "every JOIN on the grain path is `safe`".
Without `--tables`, `output_shape` is byte for byte what it was before cards existed.
- Without `--tables`, those three keys **do not appear at all**, and `semantic.json` /
  `semantic.md` are byte-identical to what they were before table cards existed. Pass
  `--tables` when you want the empty-value semantics.
- A `--tables` path that does not exist (exit code 2) or is not a `tables-json/1` document
  (exit code 1) is an error, never a silent fallback to "no cards".

## What this does not do

- It does not name a table or column in business terms, infer a table type, or guess what a
  code value means (value domains and terms belong to the glossary layer);
- It does not sample a database: `columns[].samples[]` can only come from a `--samples` file, never from a query Core ran itself;
- It does not compute a transitive closure across corpora — `--merge` folds together facts
  each corpus already stated, it does not trace chains between them; for lineage tracing
  see `query.py trace` in the [Agent skill](agent-skill.md).
