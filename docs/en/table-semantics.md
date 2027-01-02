English | [中文](../zh-CN/table-semantics.md)

# Table semantics (`table-semantics/1`): packet, validate, confirm, render

Table semantics answers, for one target table and in words a business reader uses: what
the table is, what one row is, how it is refreshed and how to read a day or a range, which
records it keeps, where its data comes from and who uses it, what each column means and
how it is computed, which code values a column holds, and what to watch out for.

The document is written by a model and held to the facts by machine. Core does the
deterministic work and never calls a model:

- `scope-lineage semantic packet` gathers every fact a writer needs about one table into a
  **material packet** — the table's metadata, each producing task with its SQL, the input
  tables, and the lineage facts the semantic profile already derives;
- `scope-lineage semantic validate` checks a written `table-semantics/1` document against
  its JSON Schema and against the packet (thirteen cross checks, and a fourteenth on the prose alone), and lists per item what to
  rewrite;
- `scope-lineage semantic confirm` writes a person's answers back into the documents, and
  can be replayed after every write; `scope-lineage semantic facts` prints those answers as
  plain lines for a writer; `scope-lineage semantic probes check` checks, without running them,
  the platform queries written for the open questions;
- `scope-lineage semantic render` renders the documents as one page per table and an
  index, linked both ways with the ontology catalog's concept pages;
- `scope-lineage semantic status` reads a run directory back, reports each table's stage
  and batches the tables the next step still needs; `scope-lineage semantic fixed` records
  that a revision finished.

Writing the document (the prompt, the rewrite loop) belongs to the agent skill: the prompt
is `skills/scope-lineage-ontology/references/table-semantics-prompt.md`, and the skill's `SKILL.md`
gives the order of the steps.

A hand-written example document for a demo table lives in
[`examples/table-semantics/`](../../examples/table-semantics/), beside a confirmations file
for it; both are synthetic, like the demo corpus they describe.

## Where it sits

| Step | Who | Command | Output |
| --- | --- | --- | --- |
| 1. packet | machine | `semantic packet` | `<out>/<db.table>/packet.md` and `packet.json` |
| 2. write | model, through the agent skill | — | one `table-semantics/1` JSON per table |
| 3. validate | machine | `semantic validate` | a text summary, or a `--json` report whose failure list is the rewrite prompt |
| 4. render | machine | `semantic render` | one page per table, `<db.table>.md`, and `index.md` |
| 5. confirm | a person answers, the machine applies | `semantic confirm` | the documents with `confirmed` marks |
| throughout | machine | `semantic status` | each table's stage and flags; `--next` batches the next step |

## Five minutes on the demo

Every input is synthetic and ships with the repository:

```bash
scope-lineage parse --input-dir examples/catalog-demo-corpus/tasks \
  --schema examples/catalog-demo-corpus/schema_info.json --out out/lineage
scope-lineage semantic packet --lineage out/lineage \
  --tasks examples/catalog-demo-corpus/tasks \
  --schema examples/catalog-demo-corpus/schema_info.json \
  --domain-profile examples/domain-profile/domain-profile.json --out out/packets
scope-lineage semantic validate examples/table-semantics --packets out/packets
scope-lineage semantic confirm examples/table-semantics \
  --confirmations examples/table-semantics/confirmations.json --out out/confirmed
scope-lineage semantic validate out/confirmed --packets out/packets --json > out/validation.json
scope-lineage catalog build examples/catalog-demo --out out/catalog
scope-lineage semantic render out/confirmed --out out/pages/semantics \
  --validation out/validation.json --ontology out/catalog/ontology.json
scope-lineage catalog render out/catalog/ontology.json --out out/pages \
  --semantics out/pages/semantics
```

`validate` prints one line per document (`demo_dwd.dwd_party_customer_info_df: 53/53
checks passed (100.0%)`) and a total. The example's `packet_digest` pins the packet as the
installed SQLGlot renders it; with another SQLGlot version the digest check may report the
example as stale while every other check still passes. The demo corpus names its tables by the
`_df` / `_di` convention, so it is packed with the example domain profile, which turns that
convention on (see [Domain profile](domain-profile.md)).

## `semantic packet`

### Inputs

| Option | Required | What it is |
| --- | --- | --- |
| `--lineage` | yes | one `lineage.json`, or a tree of them — the same walk `describe` uses, with each document's `diagnostics.json` |
| `--tasks` | yes | the task JSON directory the lineage was parsed from; read with `parse`'s own task reader, for each task's SQL |
| `--schema` / `--schema-fallback` | no | schema metadata, the same options and loaders as `parse`; without them the columns and comments come from the lineage |
| `--tables` | no | a `tables.json` from `scope-lineage tables`; without it the table cards are built from `--lineage` first |
| `--only` | no | one or more target tables (`db.table`; a catalog prefix is ignored); an unknown name exits 1 |
| `--glossary` | no | a `glossary.json` from `scope-lineage glossary`; every target and input column then lists the value meanings the dictionary confirms (`confirmed_values`), see "Confirmed facts" |
| `--metadata-patch` | no | a reviewed `metadata-patch/1` file, repeatable; laid over the lineage and `--schema` comments in memory, each patched comment marked `comment_source: "patch"`; a file that cannot be read exits 2 |
| `--out` | yes | the output directory: one `<db.table>/` per target table |
| `--domain-profile` | no | a `domain-profile/1` file; its `table_name_convention` says which table-name suffixes mark a full-snapshot or an incremental table (`name_convention` below). Without one no suffix means anything. A file that cannot be read exits 2. See [Domain profile](domain-profile.md) |

A packet is written for every table a task finally writes (session views and temporary
tables are not target tables). A task whose JSON is missing from `--tasks` is packed
without SQL; the summary line counts them as `tasks_without_sql`.

With `--only` the corpus is not profiled as a whole. A document that writes or reads a
table names it, so only the lineage documents whose bytes contain a requested table's name
are parsed: with `--tables`, just the ones that write or read it; without, those plus the
producers of its input tables, from which the cards are built. The packet is the same as a
full run's; the summary line's task count says how many documents were read.

### Source tables

A table that tasks only read and no task in the corpus writes is a **source table** (its table card has an empty
`produced_by` and a non-empty `consumed_by`). Source tables are not packed by default; named with `--only`, one gets a
packet with `"kind": "source"` and `readers` in `packet.json`, and a `packet.md` that says so at the top:

- section 1 is its metadata, sections 2, 3 and 4.1–4.3 are empty, and 4.4 lists the tasks that read it;
- section 6, "tasks that read it", lists per reader the columns it reads, the reader's filter / join / dedup rules on
  this table, and the columns the reader writes from it (traced through subqueries and CTEs to the source column).
  A task that reads the table in several statements is one reader: its 读到的列 (`read_columns`) are the columns
  every one of those statements reads, their usages merged the way 第 3 节 merges statements (first seen first, each
  usage once), and its 读法 (`role_in_task`) is the most specific role any of them gives the table, in the order of
  the profile's `inputs[].role_in_task` (4.4's `roles` lists them all).
  These are the reader's own conditions, not the source table's scope. A condition the reader puts on one of this
  table's columns only above a ranking / LIMIT layer (its own packet's 4.2 notes 「作用于选行层之后的中间结果」) is
  listed too: its 本表的列 cell reads 「—（见说明）」, `readers[].rules[]` carries `columns_after_row_selection`, and
  the 说明 cell gives the same note, and its 分区过滤 cell is always 「—」 -- it is not the reader's filter on this table. A reader column (`readers[].columns[]`)
  carries `comment`, the metadata comment of the column the reader writes (the part its table card summary opens
  with); the 摘要 cell reads 「元数据注释原文「…」；写法：…」 from it, or 「无元数据注释；写法：…」 when the comment is
  unknown.

A table no task reads may be named too when the metadata knows it (an ontology input on the owner's list): its
section 6 is empty and the summary line says `metadata only`.

Packing refuses (exit code 1) when neither the corpus nor the metadata knows the name (`the corpus neither writes nor
reads a table named …, and the metadata has no such table`), when the table card names a producing task the lineage
given does not have (another batch writes it: pack it with that batch's lineage), when a source table has no metadata (`no metadata for source table …: a table only read
needs --schema columns`), and when some task's SQL writes the table but its lineage has no such write (`… is written
by task … but its lineage has no write (…)`; comments and string literals are ignored). The summary line gains
`source_tables=N`, followed by one `source table: <table>` line each.

A source table's document says `"kind": "source"`, has no `task` / `tasks` / `steps` (the schema refuses them) and
empty `rules` and `upstream`. See `examples/table-semantics-source/demo_ods.ods_core_customer_df.json`.

### What a packet holds

`packet.json` (`table-semantics-packet/1`) and `packet.md` hold the same facts; the
validator reads the JSON, a model reads the markdown.

| `packet.md` section | `packet.json` key | Content |
| --- | --- | --- |
| 1. 目标表 | `target` | table comment, layer, domain, where the metadata came from (`schema` / `lineage` / `fields`), every column in table order with type, comment and whether it is a partition column |
| 2. 生产任务 | `tasks[]` | per producing task: id, schedule, cycle, description, declared upstream and downstream tasks, the script's header comments, the statements that write this table, and the SQL |
| 3. 输入表 | `inputs[]` | per input table: comment, layer, roles in this table's statements, the tasks that produce it, every column with how it is used, and the time facts below |
| 4. 血缘事实 | `lineage` | `columns[]` (per target column: each producing statement's transform, physical source columns, expression and derivation steps), `rules[]` (filters, joins, dedups, windows, unions and CASE branches, numbered `p1…`), `keys[]` (shape, grain basis, candidate keys, `key_confidence`, `proven`), `partition[]`, `upstream_tables` (the tables the producing statements read; a session relation the same task built with CACHE TABLE or a temporary view is replaced by the tables its definition, as it stood when read, read -- followed down a chain of them, for a session relation is no table; one left unresolved because its definition reads no table or the chain loops or runs too long keeps its own name and is listed in `unresolved_session_relations`), `upstream_tasks`, `downstream[]` (consumer task, the tables it writes, whether lineage or task registration says so) |
| 5. 目标列顺序 | — | the column order the document must follow |

The lineage facts are the semantic profile's (`describe`'s builder), read with the table
cards so downstream consumers and joins another task proved unique are known. The profile
is an input here, not a deliverable.

The layout of `packet.md` changes the markdown only, never `packet.json`, so `packet_digest`
does not move and no written document goes stale over it:

- The 4.2 rules table has a 位置 column after 类型: `stmt:00N / <scope>` (the task name first
  when the packet has several tasks). Rows with the same expression are told apart by it --
  which statement, which subquery.
- Section 3's 分区读取 and 日期列上的过滤 list each condition once, followed by the rules it
  comes from, e.g. `（p2、p5）`.
- Section 3's 分区读取, when a condition fixes some partition column and not another, goes on
  with 「；未限定的分区列：`src`（注释：…）」, quoting the comment as written and drawing no
  conclusion -- whether reading every value multiplies rows depends on the data. A read with
  no partition condition at all says nothing more; 全量快照 already covers it.
- Section 3's 本表用到 cell of an input column read in (most often through `select *`) but
  used by no output, condition or key says 「读入未用（select * 等）」; a column the task does not read at all says 「未读」, never blank. A one-line legend at the top of section 3 explains the three.
- A 4.1 步骤 cell whose step chain is longer than 300 characters first says 「计算步骤：…（略去
  N 个直接投影 / 合并步骤；完整步骤见同目录 packet.json 该列 producers[].steps）」: the chain
  without its two pass-through kinds, direct projections and merges, each step text once
  (with 「M 个重复步骤」 noted). Only when those computing steps are still longer than 300
  characters does it say 「末层：<last step>（共 N 步；…）」, cutting a last step that is itself
  too long. A chain of nothing but direct projections and merges, longer than 300 characters,
  says 「全部 N 步都是直接投影 / 合并，没有计算步骤（来源见「来源列」；完整步骤见同目录 packet.json
  该列 producers[].steps）」 instead of 「末层」. So every row is bounded; the author's comments
  and the 「头注释：… 才加入」 note stay.
- In a UNION column, 「计算步骤」 drops the direct projections, so a branch that only reads a
  column vanished and the cell read as if every row held the constant another branch writes.
  When the producer carries `union_segments` and the cell would say 「计算步骤」, it says
  「按分支：分支 b01（<label>）：…。分支 b02：…（完整步骤见…）」 instead: each branch whole when it
  fits, else 「内层按分支：…」 when the branch holds a union of its own, else the same three short
  forms, a branch of pass-throughs naming its first step (the table and column it reads). A cell
  that fits, or says 「全部 N 步都是直接投影」 or 「末层」, is unchanged, so two columns of the same
  shape in one table may read differently; that is intended.
- A 4.1 任务 / 语句 cell notes 「（N 支：merge:matched 分支 0、…）」 when several MERGE branches
  write the same value; in a MERGE with both a matched and a not matched branch, a column only
  the not_matched INSERT writes notes 「（仅 not_matched INSERT 写入；matched UPDATE 不改，见
  4.3）」.
- When 4.1 or 4.2 holds a one-argument `FROM_UNIXTIME` / `UNIX_TIMESTAMP`, a line under the
  section heading says its format is the default `'yyyy-MM-dd HH:mm:ss'`. SQLGlot leaves out a
  format argument equal to the default, so a call whose SQL wrote that format keeps one
  argument in the lineage; the meaning is the same.
- 4.2's 说明 gives, right after the rule's text, how far each date literal of the task in the
  rule's expression sits from the expected run date, e.g. 「日期字面量 '20250115'（期望日期
  −1 天）」 -- the same reading as 2.x's `date_literals`: an offset, never which literal is the
  batch date. For a task whose SQL is its scheduling template there is no offset: it reads
  「写死的日期字面量 '20250115'」, a value nothing replaced, the same on every run.

Each input carries the facts check 9 needs: `partition_read` (`equality` for a single
partition; `multi_equality` when every partition filter is an equality, an `IN` list of
literals, or equalities on one partition column joined by OR (`dt = 'a' OR dt = 'b'`), and
they come to more than one value, i.e. several fixed partitions; `range` otherwise; `none`
when unfiltered. It is judged on the parsed condition, not on its characters: an equality is
a top-level `partition column (a bare column, qualified or not) = a literal, a parameter or a
day computed from constants alone` (such as `CONCAT(SUBSTRING('${dt}', 1, 6), '05')`); `NOT`, a
function around the partition column, `IS NULL`, `LIKE`, an OR that mixes in another column
or a bound, and a side that reads a column or a query are not, and read as `range`; comments
play no part. Known limitations: a one-to-one function around the column (`CAST(dt AS
STRING) = …`, `TO_DATE(dt) = …`) reads one partition but is read as `range` too; an unquoted
parameter (`@dt`, `${dt}`) is listed as `${dt}` among the 「读 N 个固定分区」 values, a quoted
`'${dt}'` as written) with the `partition_filters` behind
it, `date_filters` (non-partition filters on a date- or time-like column), and
`name_convention` (`full` or `incremental` when the table name ends in `_<suffix>` of the
caller's `--domain-profile` `table_name_convention`, `unknown` otherwise; always `unknown`
without a configured convention) — a naming convention, the warehouse's rather than the
package's, published so a reader sees what the check assumed. `full_snapshot` is `equality` read of a `full` name; when it is false, `packet.md`
says why: `不适用（非分区表）` (not partitioned), `未证明（未见分区条件）` (no partition
condition seen), `否（读 N 个固定分区 …）` (several fixed partitions; for a `full` name it adds
that each partition is a snapshot holding one row per record), `否（读多个分区 / 范围）`
(several partitions or a range) or `未证明（表名约定 …）` (the name convention is not `full`).

A partition condition written in a JOIN's ON (`LEFT JOIN t c ON a.k = c.k AND c.dt = '…'`)
reads partitions as a WHERE does when it compares a column of the right side, qualified by
its alias, with a constant; the right side is one physical table; the column is a
partition column (decided as in the table below); and the join does not keep every right
row (a RIGHT or FULL OUTER join's ON never removes a right row, so it does not count).
Such a join rule carries `partition_reads: [{table, expression, basis}]` (only when there
is one), and `packet.md`'s rules table shows 是（右表 …） in its 分区过滤 column.

Each `date_filters` entry carries the `statement_id` it sits in and its `shape`: `X <= C`
(or `<`) paired with `Y > C` (or `>=`) on another column, same statement, same constant,
is `as_of` (a zipper table read as of one day); an upper bound alone is `upper_bound`;
`IS [NOT] NULL` is `null_check`. Anything else (`=`, `>=`, `>`, BETWEEN, a shape not
recognised) is split by what it compares with: a day-level comparison with the batch (the
input's partition value, a run parameter `${…}`, the current date) is `window`; the batch's
year, quarter or month is `period`; an equality with a day a rule computes (a CASE over the
batch, the latest value a subquery finds) is `snapshot_pick` (one day's snapshot of the
input); a fixed literal only is `cutoff` (history from a point on). When the metadata says
nothing about whether the input is partitioned (no partition columns, no partitioned flag),
a condition that is wholly one column equal to one scheduling parameter (`dt = '${dt}'`,
quoted or not, on either side; not an `IN (…)` list, nothing computed, no inequality) is
`parameter_equality` (等于调度参数) before any of the above: it takes the one slice the
parameter names, and whether the input is partitioned, or which day the parameter is, the
tool does not know. A condition on the
input's partition column reads partitions and is no business-date filter, even inside an
IN subquery or an OR. Only a `window` selects a batch's rows by date, and only a `window` makes check 9
doubt `snapshot`; `parameter_equality` does not, like every other shape (a reader that
knows only the older values and treats an unknown shape as `window` should be updated).
Only a condition comparing the date column with a value (a literal, a run parameter, the current date,
a day computed from those, or a subquery) is collected; a date column compared with another column
(`a.end_dt >= b.start_dt`) is no date filter, stays out of `date_filters` and is still a filter rule in 4.2.
A date column a subquery or CTE renames (`biz_dt AS d`) is judged where the condition writes it under
that name (the profile's `scope_fields[].renamed_from`, h7-casecutoff): in `CASE WHEN m.p = 'x' THEN
m.d < c.cur_d ELSE TRUE END` `d` is compared with another column, and `m.p = 'x'` comparing a value does
not make it a date filter. Only a column handed up unchanged under another name counts: a window or count
over the date column (`ROW_NUMBER() … ORDER BY biz_dt`, `COUNT(DISTINCT biz_dt)`) is not the date column,
and its comparison with a value says nothing about it. An older profile without the key is still judged by
the whole condition.

Whether a filter reads partitions is decided per conjunct, because the lineage's own flag
is a name rule over a whole `WHERE` clause (`dt = x AND status = 0` marks neither half).
Each filter rule carries `partition_filter` and the `partition_basis` it rests on:

| `partition_basis` | When |
| --- | --- |
| `metadata` | every column of the filter has a partition fact in the schema metadata (`isPartition` on the column, or the DDL's `PARTITIONED BY`); a column flagged there is a partition column whatever its name |
| `partition_name` | the metadata marks the table partitioned (`is_partition`) without naming the column, and the filter compares a `dt` / `ds` / `pt` / `p_date` column with a constant or a `${...}` parameter |
| `lineage` | neither: the lineage's flag stands |
| `no_table` | the filter is shown to be on no table: it reads no column at all (`1 = 1`, a comparison of run parameters); every column it reads is a subquery's or CTE's column the lineage resolves to generated values alone (`'20260101' AS dt`, a quoted run parameter, an expression of literals: the semantic profile's `scope_fields[].generated`); or it reads one column of a subquery or CTE that the lineage reads above a ranking / LIMIT layer: it picks no table's partitions and `partition_filter` is false. Written only where the lineage's flag said yes; a rule the flag already denied keeps `lineage` |

The `lineage` basis is taken in two cases: the metadata has no entry for the table (no
`--schema`, or the table is not in it), and the metadata says the table is **not**
partitioned (`partitioned: false`) without naming partition columns. The lineage's flag is
then still the name rule over the whole `WHERE`: `dt = x AND status = 0` reads no partition
(`partition_read` `none`), while `dt = x` alone reads one (even when the metadata says the
table is unpartitioned).
The lineage's flag sits on the whole `WHERE`, so the `1 = 1` of `1 = 1 AND dt = x`, the
condition of `(… LIMIT 10) h WHERE h.dt = x` and `c.dt = x` on a CTE's `'20260101' AS dt` carried it too; they are on no table, 第 3 节
and `partition_filters` cannot list them, and 4.2 no longer says they read partitions
(`no_table`). A column the lineage could not trace to a table (a UNION column a branch
computes from a table column, a `SELECT *`'s output, an unqualified name two tables have) is not shown to be on
no table, and keeps the flag; a UNION column whose branches hand a table column up unchanged
is pierced to each branch's table by the lineage and judged by the metadata (h7-untracedread).

The same facts mark `partition` on the target's and the inputs' columns. The
`partition_filter` usage (「分区过滤」) of an input column in 第 3 节 follows the same judgment:
only the columns compared by the conditions `partition_filters` lists (the table's own
partition filter rules, and the ON conditions that pick its partitions) carry it, so 第 3 节,
4.2's 分区过滤 and `partition_filters` never disagree; so do a source packet's readers'
`read_columns`. The profile's findings `numeric_compare_on_string` and
`string_compare_on_numeric` leave a partition filter out; in a packet they tell one by the
same judgment (a `describe` profile on its own has no packet judgment and keeps the
lineage's flag).

Every rule row is made first and numbered once; every note naming a `pN` comes after, and
no note adds or drops a rule. A window that does not dedup (a ranking never filtered to
`= 1`, a LEAD) is a row too, `kind` `window`, its 说明 the profile's own words (「仅组内排名，
未见 = 1 过滤」). A filter inside a LEFT JOIN's right side (the right scope and every scope
it reads), a partition filter included, carries `right_of: [p…]`, those joins: it drops no
target row, it decides which right rows take part in the match -- a partition filter, which
partitions the right side reads. A scope that also feeds the driving rows (a
CTE read as `FROM c a` and as `LEFT JOIN c a1`) does not count; nor does the right side of a
join whose own scope's WHERE filters on it (an anti-join's `WHERE r.k IS NULL`), where the
right side decides which target rows survive. `right_side_kind`, on a non-partition filter
only, names two structural kinds:
`rank_first` (the filter keeps a ranking's `= 1`, decided by the profile's R6) and `values`
(the filter's scope reads an inline VALUES list down a single-input chain); whether the
rule's `tables` are empty is not asked. The 说明 column joins its parts in one order: the
rule's text → date offsets → where it sits (`right_of`, 「在 pN 右侧：不丢目标行，决定右侧哪些行
参与匹配」, for a partition filter 「……决定右侧读哪些分区」) → notes → 相邻的注释掉的 SQL（不生效） → 未被消费 → findings.

Three more facts serve the meaning checks (10–13). Each join rule carries `right` (the
right side: a `db.table`, or the profile's scope id such as `subq:p`), `right_aliases`
(the aliases the ON clause and the scope give it), `right_tables` (the physical tables
behind it) and `fan_out`, the profile's verdict on whether the right side is unique on the
join keys (`{status, reason, path}`, `status` one of `safe` / `risk` / `unknown`; `null`
for a join on no path the profile walked); `packet.md` shows it in the rules table's
行数放大 column. When a join reads, at one point in time, a table whose end date is written
by `LEAD(start)` (round-3 G6, see "Cards decide a fan-out" in [tables-doc.md](tables-doc.md)),
the `reason` states the validity window, the condition under which each partition has at most
one valid row, and what follows when it fails; with a MERGE writer the `status` stays `unknown`. A verdict off the grain path (`path` `argument` / `anchor`) carries
`verdict_aggregate`, the aggregating scope it sits under, and the cell reads 「status（位于聚合 X
之下：不复制输出行，可能让聚合值重复计入）：reason」; a `risk` / `unknown` verdict whose right side
holds a ranking nobody filters lists those `window` rows in `unfiltered_ranking: [p…]`
(「右侧的 pN 算了排名但没有 = 1 过滤，未去重」). A join whose `fan_out` is `null` is never written as off the output path:
when it sits inside the right side of joins that have a verdict (in the right scope or any
scope it reads), `inside: [p…]` lists every such join (「在 pN 右侧内部；行数影响已计入这些关联的判定」);
failing that, when it sits below an aggregating scope, `below_aggregate: <scope>` names it
(「不复制输出行，可能放大聚合值；工具未判定」); otherwise it reads 「工具未判定」. Each column producer carries `case_outputs`: for a column whose last
computing step is one CASE or IF with only string or number outputs (NULL and `''` aside), one entry per
value with the branch conditions (`when`), the source values those conditions compare with
(`source_values`, `null` when a condition is not an equality or `IN` list) and whether
the ELSE returns it (`catch_all`). When the branches return literals but the ELSE
computes its value (`CASE WHEN s = '1' THEN 'X' ELSE s END`), the CASE is read the way the
glossary reads it: string branches are listed (an open set, the ELSE supplies the rest)
and number branches, computation defaults rather than codes, are dropped; each entry then
carries `else`, `source` when the ELSE is a column the branch conditions compare (as is,
`CAST`, or `COALESCE` with a literal) and `computed` for anything else (a date stamped
on new rows, say). A CASE with a
computing branch still has no `case_outputs`. Each task carries `header_facts`, the lifecycle
(`生命周期` / `保留` / `lifecycle` followed by a number of days or `永久`) and data volume
(`数据规模` / `数据量` followed by a number) its header comment states, read from the
published header and from the comment lines that open the script; `packet.md` prints them
as 头注释. A task writing several tables has one header: when its 库表名 / 表名 line names
**another** table the same task writes, `header_facts` gains `about: <that table>` and
check 13 no longer asks this table's document for those facts; a header naming a table
the task does not write (an old name, say) stays with this table. An
`alter table … add columns (…)` in the header naming this table, or the table of the
header's 库表名 line, is recorded as `header_facts.added_columns: [{date?, table, columns}]`
(only columns the target has; `date` the date stamp before the ALTER on its line or on the
line above); `packet.md` prints 头注释加列记录 under 2.x, and 4.1 says on each such column
「头注释：… 才加入，此前写入的行该列可能为空」.

The remaining facts are for the writer only; no check reads them, and each appears only
when it has content:

| Where | Key | Content |
| --- | --- | --- |
| `tasks[]` | `expect_date` | the expected run date from the task metadata |
| `tasks[]` | `date_literals` | every whole-date string literal (`'YYYYMMDD'` / `'YYYY-MM-DD'`) in the SQL outside comments: `{literal, count, days_from_expect_date}`. A corpus exported from run instances carries the batch-date parameter as a literal; the offset is given, no conclusion that it is a parameter is drawn. For a task whose SQL is its scheduling template an entry is `{literal, count}` only: nothing in a template was replaced, so a literal is a fixed value, and section 2 of `packet.md` says 写死的日期字面量（模板里没有被参数替换，不随运行日变化） with no offset |
| `tasks[]` | `scheduling_parameters` | present only for a task `parse` read from its scheduling template (`meta.task_sql`, see [input-formats.md](input-formats.md)): `{in_sql, bound}`. `in_sql` is each `${name}` the SQL still holds outside comments (in code, strings or quoted names), with `definition` quoted verbatim from `meta.task_parameters` (`null` when the list has none -- 参数表未给定义), `count`, and the user's own `description` when given; `bound` is each table-name parameter `parse` replaced, with how many places. A parameter left only in a comment is in neither. `packet.md` says it as one line 调度参数 after the 期望日期 line; what a definition means is the scheduler's, and the packet does not read it. With the run instance the key is absent and section 2 is as before |
| `tasks[]` | `sql_from_template` | `true` when the task's SQL is its scheduling template, parameters left in it or not; with none left and none bound, section 2 says SQL 取自调度模板，没有参数 instead of SQL 里没有 `${…}` 参数. Absent with the run instance |
| `tasks[]` | `upstream_unmatched` | the registered upstream tasks whose name matches no table the task reads over all its statements; a task named `tbl`, `db_tbl` or ending in `_db_tbl` matches. A name heuristic: it says "does not match", not "not read" |
| `tasks[]` | `writes` | present when the script writes more than once: `{statement_id, statement_index, table}` of every write statement of the task, in script order (intermediate tables included). `packet.md` puts a line `-- [stmt:NNN] 写 <table>` above each write statement in the SQL block; a statement whose text does not name the table gets none |
| `inputs[]` | `session_scoped`, `session_unresolved` | `session_scoped: true`: this input is a session relation the same task built with CACHE TABLE or a temporary view, no table; `packet.md` titles its section 「（会话关系）」, gives no partition read, full snapshot, naming convention or producing task, and says the tables it read are in 4.4 or in this section (when read through an intermediate statement of the task). `session_unresolved: true` (only with the former): the tables behind it could not all be resolved (its definition reads no table, or the chain loops or runs too long), and `packet.md` says so. A real table of the same name (the `t` of `CREATE TEMPORARY VIEW t AS … FROM t`) is a table and stays in 4.4 |
| `lineage` | `unresolved_session_relations` | present only when there is one: the names in `upstream_tables` that are session relations left unresolved; `packet.md`'s 4.4 adds 「其中 … 是没解开的会话关系，不是表」 after the upstream tables, and check 6 accepts none of them |
| `inputs[]` | `via` | a table read by an earlier write of the same task that feeds the target's statements through an intermediate table (transitively) is an input too: `[{task, statement_id, writes}]` names the statement reading it and the intermediate table it writes. When that statement's FULL JOIN has branch verdicts (the profile rule's `outer_branches`) marked `write_layer`, the `via` item also carries `outer_branches: [{join, left_aliases, right_aliases, left_only, right_only, matched, null_key_kept?, also_written_by?}]`: the FULL JOIN's layer is the layer writing the intermediate table (nothing but `SELECT … FROM … JOIN … WHERE`), and these are the kinds of row the WHERE and QUALIFY of that layer keep; `also_written_by` names the task's other statements writing that table, whose rows the verdicts do not cover. It is not in `lineage.rules`, so checks 5 and 10 do not read it. `packet.md` adds in brackets after the pointer 「上游语句 `stmt:NNN` 的 FULL JOIN `…` 在写入层，经同一层的 WHERE 后：…」, and 「；本表另由 `stmt:NNN` 写入，这些行不受此限」 when another statement writes the table. Its partition reads, date filters and column usages are given as for a direct input; its roles are not merged (they are the intermediate table's). `packet.md` adds 「经同任务中间语句读入：`stmt:NNN` 写 `<table>`」 to the role line |
| `inputs[]` | `producer_header` | what the SQL header of each corpus task producing the input states: primary key, storage design, partition design, lifecycle, volume, as `[{task, primary_key?, storage?, partition_design?, lifecycle?, volume?}]`. The author's claim, not a SQL fact; absent for an input the target writes itself and when the header describes another table of that task |
| `lineage.partition[]` | `select_values` | for a dynamic partition column (`PARTITION (dt)`) the SELECT fills with constants only (`'${bizdate}' AS dt`, one per UNION branch), those constants as `{column: [literal…]}`. A MERGE has no PARTITION clause: `columns` are the target table's partition columns from the metadata, `mode` is `merge_row_values` (each written row lands in the partition its values name), and the constants are read from the not matched (INSERT) branch only. An INSERT with no PARTITION clause into a table the metadata says is partitioned has `mode` `no_clause`, `columns` the metadata's partition columns, each read as dynamic: once the fields were bound to the target (`target_field_binding.status` is `applied`), `select_values` holds the constants written into it and `binding` says how (`ddl_position` / `schema_position` by position, `insert_column_list` by the INSERT's column list); 4.3 states the basis per binding (by position 「取值按 SELECT 与目标表列的位置对应推定（Spark 的写入规则，工具未在引擎上核对）」, by the list 「取值按 INSERT 列清单对应」), and a column fed by a column 「按行取值」. Unbound, no value is taken by alias: every partition column is in `unbound_columns` and 4.3 says 「取值未知」. These columns' `producers[].role` is `partition`, and they stay out of the candidate keys |
| `lineage.partition[]` | `merge_columns` | with `merge_row_values` only: `{partition column: {update, key, pinned?}}`. `update` is `none` (no UPDATE clause), `keeps` (the column is in `insert_only_columns`, or missing from an UPDATE-only MERGE's `update_columns`: an updated row stays in its partition) or `writes` (the UPDATE writes it too: a row whose value changes moves to another partition); `key` says it is a merge key's target column (ON keeps it equal on a matched row); `pinned` is the value every matched WHEN condition pins it to (the profile's `matched_target_pins`): only that partition's rows are updated, and a same-key row elsewhere is neither updated nor inserted again. The 4.3 「分区写入」 line of `packet.md` says these per column, and says for a pinned one that no old partition is rewritten |
| `inputs[]` | `producer_columns` | how each corpus task producing the input writes the columns this table joins, filters or windows on: its table card's `produced_by[].fields` summaries, `[{task, statement_id, column, summary, comment?}]`; another task's SQL, summarised, never this task's. `comment` is the metadata comment the summary opens with (the one the summary was built from, carried from the table card); `packet.md` reads 「元数据注释原文「…」；写法：…」 from it, or 「无元数据注释；写法：…」 when the comment is unknown. A summary that does not open with its `comment` is printed as it is, unmarked (a known limitation). Absent for an input the target writes itself |
| `lineage.downstream[]` | `columns` | the columns of this table the downstream task joins and filters on (its table card's `consumed_by[].columns`): `{join_key: [...], filter: [...]}`; `packet.md`'s 4.4 gains a column 按哪些列读（关联 / 过滤） |
| `reader_filters` | `readers`, `conditions[]` | present when another task with lineage reads the table (never on a source table, whose section 6 has every rule): `readers` are those tasks, `conditions[]` the conditions they filter it by, `{expression, columns, other_tables?, tasks}`, each once, columns more readers filter on first. What an ON compares with a constant on its right table is listed too; a condition on partition columns alone is not. `not_listed`, only when there are some, names the readers with a condition that cannot be listed (above an aggregate, ranking, LIMIT or session view, on a computed column, or in any other ON): they must not be read as having none. `packet.md` shows up to 40 of them as 4.4.1, eight task names a row. Not part of `packet_digest` |
| `lineage.columns[].producers[]` | `literal_outputs` | the values the column's SQL writes as literals (SQL spelling: `''`, `'web'`, `0`, `NULL`): when only pass-throughs follow the last computing step of the chain, a constant, the last argument of a COALESCE / NVL, the literal outputs of a CASE / IF; each UNION branch by its own last computing step. A literal only in a condition is none, and a NULL a missed LEFT JOIN brings is `nullable_by_join`'s. `constant_only: true` says every branch ends in a constant, so these are all the column holds |
| `lineage.columns[].producers[]` | `union_segments` | where each branch's steps are in `steps` when the column's value leaves by a UNION: `[{branch, label?, from, to, segments?}]`, `from` / `to` half-open; `segments` nests a branch's own union. Cut from the contract's scopes and step types only (after the union only direct projections / merges, each branch once, the last one right before the union); absent when a computation sits above the union, a union is read twice, or two unions stand side by side. Not `literal_outputs`' cut, which goes to every leaf branch |

A join rule whose `tables` would be empty (the ON's only equality has several columns on a
side, `IF(COALESCE(a.x, '') = '', a.y, a.x) = d.k`, which the lineage does not pair as a
key) falls back to the tables its ON conditions touch plus the right side. A transitional
fallback: once the lineage pairs such an equality, it no longer fires.

The packet also copies these facts of the semantic profile, each likewise only when it has
content:

| Where | Key | Content |
| --- | --- | --- |
| `lineage.columns[].producers[]` | `branches` | MERGE branches of one statement writing one column with the same content (the expressions differing only in quotes, whitespace or case) are one producer; this lists the profile's names of the branches folded, and `packet.md` writes 「（2 支：merge:matched 分支 0、…）」. Branches writing different values stay one row each |
| `lineage.columns[].producers[]` | `computed_by` | for a column whose last step is `DIRECT`, the kinds of computation its chain makes besides passing values on, in order and without repeats (an aggregate names its functions, `aggregate(SUM)`); `packet.md`'s 加工 reads 「DIRECT（末层）；链上：…」 |
| `lineage.columns[].producers[]` | `sql_alias` | in a positional write (by DDL or metadata column order) whose SQL alias differs from the target column, the alias the SQL wrote; `packet.md` writes 「`col`（SQL 别名 `x`，按位置写入）」 |
| `lineage.columns[].producers[]` | `lookup_keys` | for a value read off a constant row set (an inline VALUES list, a constant column …), the physical join keys that choose its row; not a source of the value |
| `lineage.columns[].producers[]`, `lineage.rules[]` | `sql_comments` | the SQL comments the author wrote on the expression (the expression itself carries none) |
| `lineage.rules[]` | `commented_out_sql` | SQL switched off beside the condition (a filter somebody removed, say), kept apart from the notes; `packet.md`'s 说明 says 「相邻的注释掉的 SQL（不生效）：…」 |
| `lineage.columns[].producers[]` | `steps` | a step the profile's vocabulary cannot word (a UDF, `MD5(…)`) reads 「表达式 …」 instead of `None` |
| `lineage.rules[]` | `columns_after_row_selection` | on a filter rule: the table columns the condition reads through a window function, a LIMIT / OFFSET, a sample or a layer whose SQL is not readable (a row-selecting layer), as `db.table.column`; `tables` and `columns` are then empty -- the condition reads these columns (§3 lists a `filter` usage, and the state-column lead counts them as referenced) but is not those tables' filter, nor a partition read. `packet.md`'s 4.2 说明 says 「作用于选行层之后的中间结果（不是表上的过滤；…），引用 …」 |
| `lineage.rules[]` | `consumed` | only `false`: a CASE / IF whose output provably nobody reads; `packet.md`'s 说明 says 「未被消费」 |
| `lineage.rules[]` | `outer_branches` | on a FULL JOIN row: the profile rule's `outer_branches`, what the WHERE and QUALIFY of the same layer keep of the three kinds of row (see `rules[]` in [semantic-doc.md](semantic-doc.md)), `decided_by` renumbered as this packet's p numbers; `packet.md`'s 说明 says 「经 pN 后：只在 h 侧有的行保留；只在 c 侧有的行丢弃（c 侧连接键为空的行除外）；两侧都有的行按条件取舍」 |
| `lineage.keys[]` | `grain_columns` | the target column each grain key lands on, the profile's `grain_key_columns`: `[{logical, column?, via, pinned?}]`, `via` being `exposed` (passed through to a target column), `derived` (through a single-source expression), `merge_on` (through a MERGE's ON equality) or `unexposed` (not written to the target). `grain_keys` are the logical keys' names in the scope that decides the grain; this key is present only when some key does not land on a target column of its own name, so its absence means every grain key is its target column. The 4.3 cell 「粒度键（目标列）」 of `packet.md` names the target columns from it, marking a derived key, one tied by ON and one not written |
| `lineage.keys[]` | `merge` | a MERGE statement's profile `output_shape.merge`: the merge key `merge_keys`, other ON conditions, each WHEN clause, the USING side's grain, and how its dedup compares with the merge key, `coverage` (`covered` / `dedup_wider` / `no_dedup` / `unknown`, with `extra_keys` for `dedup_wider`); `joins_after_dedup` as rule ids (each of `union_branches[]` too); besides, `matched_target_pins`, `using_writer_keys`, `table_key`, `insert_only_columns`, `update_columns`, `update_nullable_by_join`, `update_nullable_by_join_branches`, `update_filled_on_miss` and `union_branches` (see [semantic-doc.md](semantic-doc.md)). `packet.md` adds under 4.3: the merge key, the WHEN clauses (a row failing a clause's condition is neither updated nor inserted), the dedup against the merge key (branch by branch for a UNION USING side; an undecided grain reads 「USING 粒度未判定」, never "no dedup"; where one merge key may have several USING rows -- `no_dedup`, `dedup_wider`, between UNION branches -- what the statement's own WHEN clauses then do: a matched UPDATE / DELETE meets several USING rows for one target row, a not matched INSERT inserts a missing key more than once; no engine is named), a line for a USING side read from a table whose writer keys its batch on columns the merge key lacks (`using_writer_keys`), the inferred table key (not proven; an UPDATE-only MERGE 「本语句不决定目标表的行粒度」), the columns a matched UPDATE leaves alone, changes or may overwrite with NULL (with the UNION branches when only some branches may), and the columns a miss overwrites with a filled-in literal (`update_filled_on_miss`, with branches and value). `proven` is always `false` on a MERGE row: the profile proves the written batch, not the table |
| `lineage` | `findings` | the profile's governance findings `alias_position_mismatch`, `duplicate_alias`, `empty_string_on_non_string`, `numeric_compare_on_string`, `string_compare_on_numeric`, `literal_outside_comment_codes` and `window_partition_narrower` (hung on its window's `window` row by logic block), then those the packet finds itself: `marker_column_unused` (an input has a marker column that no condition and no output of the task reads; generic names only: a logical-delete flag in the `is_deleted` style, a cancel flag in the `is_cancel` / `is_void` / `is_invalid` style, and a change-type column in the `record_type` / `op_type` / `change_type` style -- the last only when its comment names at least two data-manipulation verbs (INSERT, UPSERT, UPDATE, DELETE, 新增, 插入, 更新, 修改, 删除), one of them a delete, which keeps out a business "operation type"; one lead per task, a sentence per kind) and `declared_key_not_used` (an input column's comment declares a unique key as a `$` template of the table's columns, and the task deduplicates or merges that table by part of it; not said again for a statement whose MERGE already reports `dedup_wider`; a template naming one column of the table (`唯一键 ($id)`, not the commented column) is said when the dedup or merge key holds neither it nor the commented column), `partition_format_mismatch` (a partition condition fixes the column to a whole date literal in another format than the one its comment documents -- a pattern such as `YYYY-MM-DD` / `yyyymmdd` or an example date, dashed against undashed; one per task, table and column, with its rules), `merge_same_key` (`info`: two or more MERGEs write the table on one ON key set, so a later one may update the rows an earlier one wrote, and move them when it writes a partition column) and `state_column_unfiltered` (`info`, a weak lead: an input has a column that may hold a state -- its name contains status / effective or has state / valid as a word, or its comment says 状态 / 是否有效; date and time columns and the markers above are left out -- which no condition and no output of the task reads; one lead per task). Each `{kind, severity, task, statement_id, text, rules?}`, `rules` naming the rules it is about; `packet.md` lists them after 4.3, and in the 说明 of each rule named |
| `target.columns[]`, `inputs[].columns[]` | `comment_markers` | the full-width markers of the comment (`【key:value】`, the key starting with an ASCII letter), split out as `[{key, value?}]`. Their meaning is the data owner's and the tool gives none; the comment is unchanged |
| top level | `comment_marker_keys` | how often each marker key occurs, with one example column; `packet.md` lists them in its opening lines, saying a marker is no business fact until its meaning is recorded |
| `target.columns[]`, `inputs[].columns[]` | `comment_refs` | the comment's `[db.table.col]` / `[db.table]` / `[table.col]` references as `{ref, status, near?}`, `status` being `in_run` (a corpus task reads or writes the table, by the table cards), `metadata_only` (only the metadata knows it) or `unknown`; an `unknown` one may list in `near` the run's tables whose names, past their first layer prefix, extend one another -- a lead, not proven the same table |
| `target.columns[]`, `inputs[].columns[]` | `description` | the column's long description, masked as comments are, only when it says more than the comment. It comes from the metadata (`columnDesc` / `column_desc` / `description`, see `--schema`), else from the table's platform profile. It is declared text, as a comment is: check 3 accepts a code it spells out, and 7.7 reads a unit it states. `comment` is unchanged, and no lineage output carries it; `packet.md` shows it in a 「平台长说明」 column |
| `target.columns[]`, `inputs[].columns[]` | `description_refs` | the table and column references of the description, as `comment_refs`; `db.table[col]` and `db.table[part=value]` are read too |

With `--only`, a `--schema` directory is read for the packet's tables only; another table a
comment references is read on demand, so the references read as they do in a full run.

### Confirmed facts

What the owner has already answered, a writer should neither guess again nor ask again.
Two kinds of answer reach the packet when their option is given:

- **Confirmed comments** (`--metadata-patch`). The patch is applied to every lineage
  document first — the same function `describe --metadata-patch` uses, the lineage on disk
  is never rewritten — and then laid over the `--schema` metadata: in a packet the metadata
  wins over the lineage, so patching the lineage alone would let the very comment the patch
  corrects win. A table's patched facts are merged into its metadata, a column's comment
  is replaced by name (ignoring case); a table `--schema` does not know keeps the
  (already patched) lineage comments. Where the comment the packet shows is the patch's
  answer, that table (`target`, `inputs[]`) or column carries `"comment_source": "patch"`,
  right behind `comment`; a patch that gave only a description while the comment is still
  the metadata's table name marks nothing. The summary line reports `patch_unmatched` as
  `describe` does, naming each patch key no table or column answered to; with `--only`
  only the documents read count.
- **Confirmed value meanings** (`--glossary`). Every dictionary `values[]` entry whose
  `meaning` is filled (written by `glossary --overrides`) lands on the target and input
  columns its `column_ref` names — the table by dotted suffix, so a catalog prefix does not
  matter, the column by name, ignoring case — as
  `"confirmed_values": [{"value", "meaning"}]` (who confirmed it, and when, stays in the
  dictionary), in dictionary order, the first entry of a value winning; `logical: true`
  entries (a scope's columns) and entries without a `meaning` are skipped.

`packet.md` appends 「（已确认，元数据补丁）」 to a patched comment, gives a column table
an extra 已确认码值 column (`0=否；1=是`) when one of its columns has confirmed values, and
opens with a line telling the writer to use them as written, with `sources` `confirmed`,
never `unconfirmed`, never as a question. Checks 3 and 12 read the same facts. Both keys
appear only when there is something to say: without the two options a packet, its
`packet_digest` included, is byte for byte what it was.

### Owners and emails

A packet is handed to a model, so it never carries a person: every owner key
(`owner`, `owner_email`, `target_table_owner`, …) is dropped wherever it appears, every
comment is masked the way `parse` masks comments by default (email, phone, ID number), the
SQL's comments are masked the same way, and a last pass masks any email address left
anywhere in the packet, SQL included. `confirmed_values[]` carries the value and its
meaning only, never the dictionary's confirmer.

### The digest

`packet_digest` is sixteen hex digits over every fact in the packet (`reader_filters`, 4.4.1, is left out: it is the
readers' own choice, and a reader moving its filter does not make this table's document stale). The same inputs give
the same digest; any change to the metadata, the SQL or a lineage fact changes it. A
document copies the digest of the packet it was written from, and check 8 compares it with
the current packet.

### Platform measurements (`--table-profiles`)

`--table-profiles DIR` reads one `table-profile/1` file a table (the ontology skill's
`scripts/table_detail_to_profile.py` writes them from a platform's per-table export; the
schema ships as `scope_lineage/schemas/table-profile.schema.json`). A table it names gets:

- `profile` in packet.json: the conclusions a document is written from -- which key sets
  are unique and whether their keys hold NULL or '', which columns hold a complete value
  list (for a table without partitions, the values too), NULL and '' together, the
  exporter's flags, date issues, the source values, the platform's join conditions that
  belong to the table, and whether a platform task dedups it before joining. Only these
  enter `packet_digest`: row counts, shares, dates and task numbers do not, so re-exporting
  a table changes the digest only when a conclusion changed.
- `profile.json` beside it: the profile and `values_digest`, the digest of a partitioned
  table's complete value sets. Those speak of the measured partition only; they bind a
  document only when it judges each partition a full snapshot (`refresh.time: snapshot`,
  `confidence: high`): it then copies `values_digest` into `profile_values_digest`, and
  check 8 holds it to it. It also has `unit_evidence` when a column has any (below), and
  `leads` with `leads_digest`: the columns with material that bears on the document but makes
  none stale -- `dates` (in a partitioned table, a date column other than the partition columns
  that holds more than one value in the partition) and `units` (a comment or the SQL states the
  unit). Only names are kept, never a count, so a daily re-export changes nothing; with neither
  kind both keys are absent. A document read against them copies `leads_digest` into
  `profile_leads_digest`; see the `leads_unread` flag.
- packet.md section 7: every measurement with its partition and date, and how the
  platform's other SQL reads the table. A date column shows its first and last value and
  how many distinct ones the partition holds (「约」 when estimated). A numeric column shows approximate quantiles and its
  most frequent values, one holding only 0 reads 「该分区内全为 0」, and a join the platform
  counted reads its cardinality with the partition of each side. The exporter's guesses are
  marked 「候选」, apart from the rest.

**Declarations and leads in section 7.** A profile may also hold what the platform declares
and what the exporter suspects. Each part appears only when the profile has it:

- 7.1 says who proposed each tested key set, puts a declared primary or unique key beside the
  grain measured for the same columns (partition columns aside) -- it agrees, it conflicts,
  or it was never tested -- and names the exporter's choice of grain as an unconfirmed
  candidate. Where the two conflict the measurement holds.
- 7.3 sets the sources the platform's quality task expects against those measured: declared
  and not read, read and not declared.
- 7.4 gives the share of rows that hold a time column's latest value, where it is half of them or
  more (the others stay in `profile.json`): a count, and only a lead
  that the column records a load time.
- 7.8 lists the platform's quality checks (what they check, not that they passed) and the
  partition values they expect; then, as candidates and leads, the exporter's column category,
  additivity, business dates and sensitive columns, its pitfalls and its risks. Join advice is
  counted there and kept in `profile.json`.

Nothing in 7.8 is confirmed: a document states it only when a comment, the SQL or a
measurement supports it, and cites that. An empty probe shows the declarations only.

**Unit evidence (7.7 and `unit_evidence[]`).** For each numeric column, whatever speaks of its
unit is compared: the column's comment and its long description; the table's comment (for amounts only); the source
columns' comments carried along the SQL and converted by the constants it multiplies or
divides by (a source in 万元 times 10000 is in 元); the exporter's guess; and the size of the
values. `status` is `suggested` (comments or SQL name a unit and agree; `confidence: high` when
the column's own comment does), `conflict` (two units, or values that do not fit the unit, such
as a quarter of them below the smallest coin) or `candidate` (only a guess; a bare times 10000
whose source states no unit; or some sources state none). Sizes only ever hint at a conflict
and never name a unit, and nothing here is confirmed. Its limits: sources are followed inside
the table's own producing tasks, a source's unit must be in its comments, and a product or
quotient of two columns, a count or an unknown function ends the trail.

Quantiles, frequent values, counted joins, declared keys, expected sources, quality checks, candidates, leads and unit evidence are not in
packet.json, and so not in `packet_digest`.

A profile whose probe read no rows concludes nothing but its status. A table no profile
names, and every packet built without the option, is byte-identical to before.

## The `table-semantics/1` format

One JSON document per target table. The schema is shipped as
`scope_lineage/schemas/table-semantics.schema.json` and rejects unknown keys.

```json
{
  "doc_format": "table-semantics/1",
  "table": "demo_dwd.dwd_party_customer_info_df",
  "packet_digest": "ec811d2e60ec6088",
  "generator": {"prompt": "table-semantics-prompt@0", "model": "hand-written example"},
  "summary": {"what": "...", "row": {}, "refresh": {}, "scope": [], "upstream": [],
              "downstream": [], "good_for": [], "not_for": [], "watch": [], "questions": []},
  "columns": [],
  "steps": ["..."],
  "rules": [],
  "task": {"name": "dwd_party_customer_info_daily", "purpose": "...", "outputs": ["demo_dwd.dwd_party_customer_info_df"]},
  "concept": {"concept": "concept:customer", "representation_kind": "core"}
}
```

| Key | Content |
| --- | --- |
| `table` | `db.table`, no catalog prefix |
| `packet_digest` | copied from the packet |
| `generator` | the prompt (and optionally the model) that wrote it |
| `summary` | the one-page summary, all ten keys required (arrays may be empty) |
| `columns[]` | every target column, in table order |
| `steps[]` | the processing in one to seven sentences |
| `rules[]` | filters, joins, dedups, derivations and unions: business wording plus the SQL quoted as written |
| `task` or `tasks[]` | the producing task(s): `name`, `purpose`, `outputs`, optionally `cycle`, `upstream_tasks`, `downstream_tasks` — exactly one of the two keys |
| `concept` | optional link to the ontology catalog: `concept:<id>` and the table's representation kind |
| `confirmed[]` | written by `semantic confirm`: every applied confirmation (`target`, `by`, `date`; an `input:` record also `columns`) |
| `observed_inputs[]` | written by `semantic confirm` only, from `input:<db.table>` confirmations: what a platform query found about an input table this table reads (see Observed facts under `semantic confirm`) |
| `kind` | optional, only `source`: a source table's document (see Source tables); it then has no `task` / `tasks` / `steps`, while every other document needs `steps` and one of `task` / `tasks` |

### Sources and confidence

Every item that states something carries `sources`, drawn from `comment`, `sql`,
`sql_comment`, `metadata`, `task`, `inferred` and `confirmed`, and, from packet section 7,
`profile` (a platform measurement), `dictionary` (the owner's code dictionary), `dimension`
(a dimension table's rows) and `platform_sql` (the platform's other SQL); it may carry `confidence`
(`high` / `medium` / `low`) and a `watch` sentence for a conflict or a risk. The sourced
items are `summary.row`, `summary.refresh`, each `summary.scope[]` and `summary.upstream[]`,
each column, each code value and each rule. A packet's `confirmed_values` and its comments
marked `comment_source: "patch"` are facts the owner confirmed; an item written from them
is sourced `confirmed`.

### The one-page summary

| Key | Content |
| --- | --- |
| `what` | one sentence: what the table is |
| `row` | what one row is: `text`, `grain_columns`, `grain_source` (`declared` / `inferred` / `proven` / `observed`), `unique` (`yes` / `no` / `unknown`; under `observed` only within the observed partitions), `note` for the risk when it is not unique; `observed` is written by `semantic confirm` only |
| `refresh` | `cycle`, `time` (`snapshot` / `incremental` / `zipper` / `unknown`) and `how_to_read`: how to take one day and how to take a range. Optional `inner_snapshot` (`{column, copies, sources}`), when one partition holds several copies of the records: `column` is the plain column that tells them apart, `copies` is `many` / `one` / `unknown`; `catalog digest` carries it and the representation copies it |
| `scope[]` | which records the table keeps, in business words, citing rules through `rule_refs` |
| `upstream[]` | each input table's `role` (`main` / `enrich` / `filter` / `dedup` / `union_branch` / `lookup` / `other`) and what it `provides` |
| `downstream[]` | consuming `task` and optionally the `table` it writes |
| `good_for[]` / `not_for[]` | typical uses and their limits |
| `watch[]` | conflicts, risks, deprecations and coverage gaps, each with a `kind` and optional `refs` such as `column:x` or `rule:r2` |
| `questions[]` | at most eight open questions for the owner: `id` (`q1`…), `text`, `about`, `status` (`open` / `answered`), and once answered `answer`, `answered_by`, `answered_on` |

### Columns and rules

A column holds `column`, `meaning` (the business name), `category` (`identifier`,
`foreign_identifier`, `descriptive`, `state`, `measure`, `time`, `technical`),
`derivation` (in business words; `branches[]` when branches differ), `source_columns`
(`db.table.column` references the derivation reads), `code_values[]` (`value`, `meaning`,
`sources`, `unconfirmed: true` for a guess, and `observed: none` / `none_in_partition` for a value packet section 7 did not measure), optionally `unit`, `null_meaning` and
`watch`, plus `sources` and `confidence`. `observed_values` is written by `semantic confirm`
only: the values a query found, beside the code values and never one of them. Readers show
an empty-string value as 「''（空串）」 (`'' (empty string)` in the digest), never as nothing.

A rule holds `id` (`r1`…), `kind` (`filter`, `join`, `dedup`, `derive`, `union`, `other`),
`text`, `sql` (the SQL fragment as written in the script) and `sources`.

### What the schema leaves to the checks

The schema checks shape only. Two counts a model often gets wrong are deliberately left to
check 7 so they land in the rewrite list instead of failing the whole document: an empty
`sources`, and more than eight questions.

## `semantic validate`

```bash
scope-lineage semantic validate <documents> --packets <packet dir> [--only <db.table> ...] [--json] [--domain-profile <file>] [--confirmations <path>]
```

`--domain-profile` reads a `domain-profile/1` file whose `qualifier_terms` are added to check
12's generic qualifiers; a file that cannot be read exits 2.

`--confirmations` names the owner's confirmations: a `semantic-confirmations/1` file, or a
directory of them (every `*.json` directly in it whose `doc_format` is
`semantic-confirmations/1`, in file-name order; other files are passed over). Without the
flag, `confirmations/` beside `<documents>` is read when it exists -- the run layout keeps
`<run>/docs` and `<run>/confirmations` side by side. Checks 3, 4, 6 and 10 then hold each
document to what was confirmed and observed for its own table (see the table below).
Observations are taken from the confirmations only -- a document's `observed*` slots are
what `semantic confirm` wrote there, never evidence -- and three cases differ for a
document or table with observations: no confirmations at all (an observation slot cannot
be checked: warn 「无法核对观测来源」), confirmations with no entry for the table -- an
empty confirmations directory too, such as the run's `confirmations/` nobody answered into
(each observation slot fails) -- and entries for the table (each slot must be the
confirmation's).
A slot that is not the confirmation's, or an observed input table that is not a lineage
input, is no writer's to fix: the message says to replay the confirmations and, if they
still disagree, 「拿回确认文件改」. Without observations the first two cases check what they
always did. Confirmations that were read
are announced on standard error (`confirmations: <path> (N file(s), M entry(ies), from
--confirmations|default)`) and the `--json` report gains a top-level `confirmations` object
(`path`, `files`, `entries`); the text summary on standard output keeps its form. With no
confirmations file found, nothing is announced and every output of a document without
observations is byte for byte what it is without this feature. A
file that is not readable JSON or that its schema refuses exits 2. `semantic status`,
`semantic fixed`, `semantic render` and `catalog digest` read the same confirmations the same
way, so a document gets one verdict whichever command judges it.

Every `*.json` under `<documents>` is read; the toolchain's own other documents
(`semantic-confirmations/1`, packets, reports) are skipped, anything else is checked. A
document that fails the schema is reported with its errors and not cross-checked. A valid
document is checked against `<packet dir>/<table>/packet.json`.

`--only` checks only the documents of these tables (`db.table`, a catalog prefix is ignored), spelt as `semantic packet`'s and `semantic status`'s `--only`; the report and its summary line count the chosen tables only. A file that is not readable JSON or names no `table` is passed over without an error, so writers working in parallel each check their own tables without tripping over another's half-written file. A named table with no document prints `--only: no document for …` on standard error and exits 1. Do not redirect an `--only` run into `validation.json`: it would overwrite the full report.

`--only` takes every word after it. Write the directory before it, or end the tables with `--`
(`--only <db.table> ... -- <documents>`). When the directory comes last anyway, the last word
after `--only` is taken back as the directory if it holds a `/` or names an existing directory
and at least one table stays before it; any other last word is a usage error (exit 2) that
says where to put the directory. `semantic status`, `semantic fixed` and `catalog digest`
read `--only` and their directory the same way.

The fourteen checks (thirteen against the packet, the fourteenth on the prose alone), and a fifteenth beside a packet built with `--table-profiles`:

| # | Check | Fails when | Warns when |
| --- | --- | --- | --- |
| 1 | `coverage` | a target column is missing, a column is extra or repeated, or the order differs from the table's | — |
| 2 | `source_columns` | a source column is neither in that column's lineage nor in any input table (the column's lineage is its producers' sources plus their `lookup_keys`: for a value read off a constant row set such as an inline dictionary, the physical keys deciding which row is read) | it is only in an input table's metadata, not in the column's lineage |
| 3 | `code_values` | a code value not marked `unconfirmed` appears neither in the related comments and long descriptions nor in the SQL, and the dictionary does not confirm it on the column or a source column it reads (`confirmed_values`). The value must stand alone, not inside a longer word or number; only in a comment (the column's, a source column's, the SQL header's) may a value ending in a digit run straight into letters (the `2` of `1普通2VIP回访`). An empty value (`""`, or blanks) is no text to find: it passes only when a producer of the column writes `''` (`literal_outputs`: a COALESCE / NVL fallback, a constant, a CASE / IF branch), not when `''` is only compared in a condition. A column every producer of which is `constant_only` holds its constants and nothing else: each of its code values, `unconfirmed` too, must be one of them, and a column that only writes NULL has none. A packet without `literal_outputs` has no such column. With confirmations, a value the owner confirmed for this table and column needs no comment or SQL behind it; every confirmed value must then be in the column, not `unconfirmed`, with the confirmed meaning (compared after NFKC and folding whitespace), and the message says to write it as confirmed, never to mark it `unconfirmed`. The constant column and the empty value still come first: a confirmed value such a column never writes fails as a confirmation that contradicts the SQL, to take back to the owner. An observed value is never a code: one seen only in the data, written as a code without `unconfirmed`, still fails (the message adds 「观测到它，但含义没有依据」). With observations: values on an identifier column, or an `observed_values` slot that is not the confirmation's | with a confirmed observation of the column (`observed_on` only when the column passes that single source column through by direct projections -- a CASE or computed column is not compared): one warning per column for the observed values off the code list (「有观测取值、没有码值表」 when it has none; a `time` or `measure` column without a code list is not reported); a code value the observation asked about and did not see (`absent`) is not reported -- a few partitions cannot tell a code is gone, and the page shows 「没有出现 …」; an `observed_values` slot without confirmations to check it against |
| 4 | `grain` | a grain column is not a target column, or `grain_source: proven` has no proven key in the packet. With a confirmed row: a confirmed `grain_columns` differs from the document's set, a confirmed `unique` from its value, or either is confirmed and `grain_source` is `inferred`. With observations: `grain_source: observed` without `row.observed`, or with a `unique` other than the observation's, or grain columns that do not contain the counted ones (unique) or equal them (not unique); `observed` or `row.observed` when the confirmations have no row observation for the table; a `row.observed` that is not the confirmation's; `inferred` with a confirmed row observation (the replay writes `observed`). An observation never makes `proven` | the claimed grain columns differ from the proven key; a `declared` grain the confirmed observation contradicts (「声明与观测不一致」: `unique` yes against no, or other columns than those counted; `unique: unknown` on the counted columns contradicts nothing); an `observed` grain whose `text` and `note` do not say 观测; `observed` without confirmations to check it against |
| 5 | `rules` | a non-partition filter is not cited by any `rules[].sql`, a quoted `sql` is not found in the task SQL (normalized), or a `rule_refs` entry names no rule. A quote cites a filter when it, or one of its AND conjuncts (comments dropped), equals the filter in some form; when the quote is a whole statement (a SELECT, an INSERT … SELECT), so does each conjunct of every WHERE / HAVING / ON in it, nested subqueries included; a longer quote that merely contains the filter's text (a CASE branch, a MERGE condition) cites nothing. A filter with `right_of` and a `right_side_kind` of `rank_first` or `values` need not be cited; one with `right_of` alone must be, by a rule, and the message says to keep it out of `summary.scope`. The fix quotes that one condition, not the whole WHERE | the packet has no SQL to check a quote against |
| 6 | `neighbours` | an upstream table is not in the packet's 4.4 or 第 3 节 (a session relation never counts: a §3 entry marked `session_scoped`, a 4.4 name listed in `unresolved_session_relations`), or a downstream task (or the table it is said to write) is not known; an `observed_inputs` table is not a lineage input, or `observed_inputs` is not the confirmations' (per input table and set of columns) | the downstream task is known but the tables it writes are not; `observed_inputs` without confirmations to check it against |
| 7 | `sources` | a sourced item has an empty `sources`, or there are more than eight questions | — |
| 8 | `digest` | `packet_digest` differs from the packet's (stale), or there is no packet for the table | — |
| 9 | `time` | `refresh.time` is `incremental` while every input is a full snapshot read by one partition and no filter touches a business date (a full snapshot is a table-name reading, so this needs a configured `table_name_convention`; the message says it rests on the name convention); the column of `refresh.inner_snapshot` is not in the table, or is a partition column | `refresh.time` is `snapshot` while the write filters on a business date (only date filters shaped `window` count); `refresh.inner_snapshot` says `many` and `how_to_read` never names the column, says `unknown` and no open question asks about it, or the metadata marks no partition column |
| 10 | `fan_out` | the right side of a join whose `fan_out.status` is not `safe` and whose `fan_out.path` is `grain` (or absent) is named — by table (`db.table` or bare), by an alias no other right side in the packet carries, or by its join rule's number (pN) — neither in `summary.row.note` nor in a `summary.watch` item of kind `risk` (one item per right side, however many times it is joined) | it is named only by an alias another right side carries too (an alias is unique within one SELECT only; UNION branches and subqueries reuse `b`, `c`): the sentence may be about the other join, so one warning per right side, asking for the table or the pN; a sentence of the note or a watch calls such a LEFT join harmless to the row count (无影响, 不影响行数, 不会放大 …); one warning per place. A phrase right after a negation is no such claim (不保证不放大, 不一定不放大, 未必不影响行数); a sentence that names no such join but says 左关联 is read as meaning every unproven LEFT join, unless it names a join proven unique (`safe`) and the clause holding the phrase has none of 都, 均, 全部, 所有, 一律, 任何, 皆. Nor is a phrase made under a condition with its failing case said: a condition word before the phrase in the sentence (若, 如果, 假如, 倘若, 假设, 只要, 只有, 一旦, 除非, 当 / 在 … 时, and "X 成立时 / 满足时 / 唯一时 / 不重复时"; 不成立时 / 不唯一时 is no condition word) and the rows multiplying after it (会 / 可能 + 放大, 膨胀, 重复, or 关联出多行 / 多条); or a next sentence opening with 若 / 如果 / 一旦 … 不成立 / 不唯一 / 不满足, or with 不成立时 / 不满足时 / 不唯一时 / 重复时, that says the rows multiply (重复时 counts only as the very opening: a next sentence naming its subject first, "… 重复时", does not); or a condition word before the phrase and a next sentence opening with 否则, 不然 or 反之 that says so. A failing case naming a join the sentence has not named up to the phrase still warns, and a trailing reservation alone (「注释推出，SQL 未证明」) is no failing case. A join off the grain path (below an aggregate) is held to neither. With confirmations, an observation of the right side relaxes the harmless warning alone, never the naming: a sentence calling such a join harmless does not warn when the join's right side is a single table T (`right_tables` is `[T]`: a physical table or a subquery reading one table), the confirmations hold an `input:T` observation that found T unique on columns among the join's columns on T, the sentence says 观测 and names the observed partition (one of its values, an end of its range, or 全表 for an unpartitioned read), no clause holding the phrase speaks of every join (都, 所有 …), every clause holding the phrase keeps to the observed partition (该分区, 这些分区, one of its values or ends, 全表: 「别的分区同样不放大」 does not), the sentence claims no proof (已证明, 保证, 一定, 必然; 不保证, 不一定 are no claim), and every join it speaks of has such an observation of its own -- all the joins it names, less those onto a right side it names by another join's pN (a pN picks among the joins onto its own right side only; another right table the sentence names by table or alias still counts). A sentence in the observation form 「观测（查询 …」 about an unproven join the confirmations hold no observation of (on its keys, single-table right side) warns, one warning per place. An observation that found duplicates relaxes nothing; the failure to name the join adds 「观测到 N 个重复键（分区 …）」. Without confirmations the check is as before |
| 11 | `derived_codes` | a literal a column's CASE / IF returns (`case_outputs`) is missing from its `code_values` (one failure per value; NULL, `''` and TRUE / FALSE are not codes; an entry with `else: computed` is information only and is not asked for) | a code value whose meaning is success-like (成功 / 正常 / 通过 / 有效, unless a negating character right before it or a negating phrase such as 未能 / 无法 / 不曾 / 没能 a few characters before takes it back) comes from a branch that gathers several source values or the ELSE (several tasks writing the column merge every branch that lists its source values; one that cannot list them erases no one else's), and neither the column's `watch` nor a `summary.watch` with `refs` `column:<name>` says so |
| 12 | `documented_meaning` | a code value marked `unconfirmed`, or whose meaning starts with 待确认 once parenthetical asides are dropped (`待确认（猜测：…）` does, `已实名（是否含补录待确认）` does not), is explained by the column's comment or a source column's comment (`0-申请 1-成功` pairs; glued pairs such as `0未推送，1已推送` count only two or more at a time, of one code width, with distinct labels none opening with 天 / 元 / 年 / 月 / 日 / 个 / 次 / %, so `近30天活跃标志` does not, or a `正常、锁定、删除` list whose label the SQL quotes), or the dictionary confirms it on the column or a source column (`confirmed_values`; the fix: write the dictionary's meaning, sourced `confirmed`); a state whose documented or confirmed meaning is itself 待确认 may say so | a qualifier (`增值税`, `税`, `手续费`, `测试`, plus the `--domain-profile` `qualifier_terms`) standing as a word in the main input's comment or a source column's comment, absent from the target's comments, is missing from `summary.what` (main input) or from every affected column's meaning / derivation (one warning per term) |
| 13 | `header_facts` | — | the SQL header states a lifecycle (`header_facts.lifecycle`) or a data volume (`header_facts.volume`) that neither `summary.refresh.how_to_read` nor a watch mentions; not checked when the header describes another table of the task (`header_facts.about`) |
| 14 | `placeholder` | — | a free-text field holds a format placeholder nothing filled in: `%s`, `%d`, `%(name)s`, `{}`, `{{` / `}}`, or `{name}` (an ASCII identifier, not `${name}`); one warning per placeholder. Read: the summary's sentences (`what`, `row.text` / `note` / `watch`, `refresh.cycle` / `how_to_read` / `watch`, `scope[]`, `upstream[].provides`, `good_for`, `not_for`, `watch[].text`, `questions[].text` / `answer`), `steps[]`, `rules[].text` / `watch`, and each column's `meaning`, `null_meaning`, `watch`, `unit` and `branches[]`; never `rules[].sql` or `derivation`. Skipped inside a field: text in backticks or quotes, and a `{A}` right after `∈`, `in` or `属于` (a set). A document with none gets one `pass`, so every clean document's count of checks is one higher than before this check existed |
| 15 | `profile` | — | only beside a packet built with `--table-profiles` that has a usable measurement of the table (not listed otherwise, not even as not reported): a code value the complete measured values lack and not marked `observed`; a value marked `observed` that the measurement holds; `observed: none` where the measurement covers one partition of a table the document does not judge a full snapshot; measured values a state or descriptive column (or one with code values) leaves out, NULL and '' aside; `unique: yes` against duplicates measured on the grain columns, `unique: no` against a whole-table measurement that found none; a primary key the platform declares (`platform.primary_key`) and the measurement finds unique, when it is a strict part of the written grain or the written grain has measured duplicates (partition columns aside); a value that is words itself written as 「含义未知」 (one a column); a list cut short called the whole measured list; a `unit` on a column whose unit evidence conflicts, or a money unit other than the suggested one (not where the column's `sources` has `confirmed`) |

Check 9 exists because a daily full snapshot described as incremental leads a reader to
add partitions together and count every row once per day.

Check 14 only finds a placeholder; it comes from the script a writer used to fill the
document. It is not among the WARNs a writer may keep, so the writer replaces it.

Checks 1–9 hold a document's form to the packet: every column covered, every source
cited, every quote found. Checks 10–13 hold what it means, because a page can pass all of
the first nine and still mislead: a join that repeats rows left unsaid, a derived code
value left out, a value the comment already explains left as a question, a qualifier
such as 增值税 or 测试 dropped, a ten-day lifecycle not passed on. They read the packet
facts described under "What a packet holds" (`fan_out`, `case_outputs`, `header_facts`)
and the comments; a packet built before those facts existed has none, and those checks
then find nothing to look at. The generic qualifier list is `QUALIFIER_TERMS` in
`scope_lineage/semantics/checks_documented.py` (增值税, 税, 手续费, 测试); a business's own
qualifiers come from `--domain-profile`. A Chinese term counts only where it reads as a
qualifier: the character after it is no Chinese character or one of
前后额率费金款价收支发票数用客户账订单环标 (税后收入, 收入税率, 测试客户), or the character
before it is one of 含扣除免去计减剔退 (含税总金额) -- so 纳税人识别号, 税务登记号, 税号 and
测试结果 are not qualified by 税 or 测试. A latin
term matches as a whole word, case-insensitively. A term inside a longer one found in the
same comment (税 in 增值税) is reported once, as the longer term.

The normalization for check 5 lower-cases, drops identifier quotes, table qualifiers,
whitespace and a leading `WHERE` / `AND` / `ON`, so the lineage's `` `latest`.`rn` = 1 ``,
a quoted `WHERE rn = 1` and the script's `latest.rn=1` compare equal. A dot inside a string
literal is no qualifier and is kept: `x = 'p.q'` is not `x = 'q'`. A quote that writes a
qualifier is held to it: `a.is_deleted = 0` cites the filter on `a` and not
`b.is_deleted = 0`; the qualifier may be the filter's own or the name of the table its column
is read from. A quote without qualifiers still compares loosely.

The lineage renders every predicate through SQLGlot, while `rules[].sql` quotes the script
as written, so check 5 compares both in one space. A fragment counts in two forms: its
loose text, and — when SQLGlot parses it in the lineage's dialect — the text SQLGlot renders
for it, once as is and once without the aliases SQLGlot's `qualify` writes itself inside a
subquery: a projection named after its output name or, lacking one, after its position
(``1 AS `1` ``, `k AS k`, `AVG(amt) AS _col_0`), and a table named after itself. An alias
that renames (`1 AS flag`) stays. The task SQL counts as its loose text, its rendered text, and one unit per `WHERE`,
`HAVING` and `ON` predicate and per conjunct of each, rendered as written and with every
column a subquery or CTE computes replaced by the expression behind it. A quote is found
when any of its forms occurs in the script or equals a unit; a filter is cited when one of
its forms meets a form of a quote or of a unit the quote equals. So the script's
`nvl(x, 0) = 1`, `substr(n, 1, 2) = 'AB'` and `x is not null` cite the lineage's
`COALESCE(x, 0) = 1`, `SUBSTRING(n, 1, 2) = 'AB'` and `NOT x IS NULL`, and a quoted
`a.dt = '${bizdate}'` cites `DATE_FORMAT(time_inst, 'yyyyMMdd') = '${bizdate}'` when the
subquery `a` computes `dt` that way. A fragment or script SQLGlot cannot parse keeps the
loose text match; an unparsed quote is tried again without a dangling leading or trailing
`AND` / `OR`, and failing that cut at each top-level `AND` (one inside parentheses, a string
or a `BETWEEN x AND y` is not a cut), and a quote wrapped in parentheses is compared by the
conjuncts inside them.

### Report

A table's pass rate is the share of checked items that did not fail; a warning is listed
but does not count against it. The text summary prints each table's line; when some checks
ran and found nothing to check, the next line (无可查条目) lists them by number; then come the
failures, one per line, `[N name]` being the check's number and name in the table of checks,
in the form a rewrite prompt can take as it stands:

```text
demo_dwd.dwd_party_customer_info_df: 47/52 checks passed (90.4%), 5 fail, 1 warn
  无可查条目：10 fan_out、11 derived_codes、13 header_facts
  FAIL [1 coverage] columns: 缺少目标表的列 verified_customer_no（表内第 2 列）；补上这一列
  WARN [2 source_columns] columns[0].source_columns[1]: ...
  FAIL [9 time] summary.refresh.time: 写了 incremental，但上游 demo_ods.ods_core_customer_df 都按单一分区取全量快照，...
Validated 1 document(s): 0 clean, 1 with failures, 0 with warnings only, 0 with schema errors
```

`--json` prints the same as a `table-semantics-validation/1` document:

```json
{
  "doc_format": "table-semantics-validation/1",
  "tables": [
    {
      "table": "demo_dwd.dwd_party_customer_info_df",
      "file": "demo_dwd.dwd_party_customer_info_df.json",
      "schema_errors": [],
      "counts": {"pass": 45, "warn": 1, "fail": 5},
      "pass_rate": 0.902,
      "checks": {"coverage": {"pass": 5, "warn": 0, "fail": 1}},
      "not_reported": [
        {"number": 10, "check": "fan_out"},
        {"number": 11, "check": "derived_codes"},
        {"number": 13, "check": "header_facts"}
      ],
      "failures": [
        {"check": "coverage", "status": "fail", "at": "columns", "message": "...", "number": 1}
      ]
    }
  ],
  "summary": {"documents": 1, "clean": 0, "tables_with_failures": 1,
              "tables_with_warnings_only": 0, "tables_with_schema_errors": 0, "pass_rate": 0.902}
}
```

- `checks` holds only the checks that produced items this time, keyed by name; a check
  that is absent had nothing to check (no unproven join, no CASE / IF output column, for
  instance), or the packet is too old to carry the facts it reads. The report does not
  tell the two apart.
- `not_reported` lists those checks by number (`number` is the # of the table of checks).
  It is empty when the cross checks did not run: a schema error, or no packet for the table.
- `failures[].number` is the number of the check an item belongs to, the same as the
  `[N name]` of the text summary, so counting by number needs no lookup of names.
- A failed `digest` item also has `reason_code`: `no_packet` (no packet for the table) or
  `stale` (the document's `packet_digest` is not the packet's). `semantic render --validation`
  decides `no_packet` / `packet_stale` by this field; a report written before it existed is
  read by the message's `no packet` prefix.

### Exit codes

| Code | When |
| --- | --- |
| 0 | every document is schema-valid and fails no cross check (warnings allowed) |
| 1 | at least one document has a schema error or a failed cross check (a stale `packet_digest` and a missing packet included; the report is printed all the same), or the directory holds no JSON |
| 2 | the documents directory or `--packets` does not exist, or a confirmations file cannot be read or fits no schema |


**Source documents**: when the packet is a source table and the document does not say `kind: source` (or the other
way round), validation fails at `kind` (`reason_code: stale`): rewrite it from the packet. A source document runs the
same numbered checks, a few of them judged for a source: no `rules`, `summary.upstream`, `observed_inputs` or
`source_columns`, and no `proven` grain; sources only `comment` / `metadata` / `inferred` / `confirmed`, and a scope
never `inferred` (a reader's filter is the reader's condition); a code value only from comments and confirmations,
never from a reader's SQL.
## Independent review and revision

`semantic validate` guarantees form: every column is written, sources are in the lineage, rules quote the SQL, time semantics match the partitions, row-multiplying joins are named. It cannot guarantee meaning — when a derived column is NULL, whether a page shows target codes or source codes, whether a backfilled 0 means "zero" or "no value", whether the reading notes contradict the usage notes. A real acceptance run found pages that passed every check and were still wrong on exactly these points.

So two steps follow writing, both in the agent skill:

1. **Independent review** (`skills/scope-lineage-ontology/references/table-semantics-review-prompt.md`): a separate model call reads only the packet, the document and the confirmed facts, works through a sixteen-item checklist and lists factual errors by severity as "document says / material shows / change to". The reviewer may read sibling tables' packets to check what the document says about them. Item 16 treats the packet's row-multiplication and grain verdicts as the tool's judgement, not fact: where the SQL contradicts one, the SQL wins, and the review lists each such case in a closing section of its own; a join marked 「在 pN 右侧内部」 is checked through pN's verdict, and a document that calls a 「工具未判定」 join harmless must quote the SQL that shows it. Items 13 and 5 name what is most often written as fact: whether a source record is updated in place, what a downstream known only by its task name does with the table, whether the partition day is the business day, and whether an `= ''` clean-up on a numeric or date column takes effect. After a packet rebuild and a full rewrite, the first review is also given the old review, kept as `reviews/<db.table>.prior.md`, and the old document, copied to `reviews/<db.table>.prior.json`, and judges each old finding: still applicable under the new packet or not, and avoided or made again by the new document (when the old review carries a fix record and the old document's digest matches it, a finding made again is further marked as fixed then lost in the rewrite, or never fixed) (the prompt's 「材料包重建后的重写：带上旧审读」 section). The writer reads neither the old review nor the old document; it gets the corrections list `skills/scope-lineage-ontology/scripts/make_corrections.py` draws from them and the fix log: the high and medium findings the last fix corrected, to follow, and the rest, to check against the new packet first.
2. **Revision** (`skills/scope-lineage-ontology/references/table-semantics-fix-prompt.md`): verify each finding, apply it (a tool verdict the review shows the SQL overrules is rewritten per the SQL, naming the packet's verdict and quoting the SQL, and a check-10 warning that sentence draws is kept rather than worded around), re-read the whole page to remove contradictions, keep inference apart from fact, run `semantic validate` again, and as the last step record that the revision finished with `semantic fixed` (below).

Two lessons: the review must be a separate call — a writer re-checking its own page does not find its blind spots; and a revision easily fixes one sentence while leaving the old claim elsewhere on the page, so the whole-page re-read is not optional. When a second review is wanted, it follows the review prompt's 「修订后再审读」 section: its inputs are the packet (possibly rebuilt), the revised document and the previous review, and it checks only whether each previous finding was fixed, the four areas of page consistency / inference vs fact / confirmed facts / sibling tables, and any facts new or changed in a rebuilt packet; the severity rules do not change, and the review still opens with front matter (`reviewed_doc_digest` is the revised document's digest as `scope-lineage semantic digest` prints it, `reviewed_packet_digest` the packet read this round). Never give the acceptance questions to the writing, review or revision calls.

## `semantic status`: batch runs that resume

With a few dozen tables, writing, review and revision are handed to the model in batches (each
table and step is its own model call; a batch is how many run at once), and
a run can be interrupted halfway. `semantic status` reads a run directory back and says where
each table stands and which tables the next step still needs. It only reads files and calls
the validator in-process; it never calls a model and never changes a file.

### The run directory

```text
<run>/packets/<db.table>/packet.json   semantic packet --out <run>/packets
<run>/docs/<db.table>.json             the table-semantics/1 documents the model writes and fixes
<run>/reviews/<db.table>.md            the independent review, opening with front matter
<run>/reviews/<db.table>.prior.md      the old review kept across a rewrite; status does not read it
<run>/reviews/<db.table>.prior.json    the old document kept across a rewrite, for the reviewer only; status does not read it
<run>/reviews/<db.table>.fixlog.txt     the fixer's per-finding replies, one section per review digest; status does not read it
<run>/reviews/<db.table>.prior.fixlog.txt   the fix log kept across a rewrite, for the corrections script only; status does not read it
<run>/pages/<db.table>.md              semantic render <run>/docs --out <run>/pages
<run>/confirmations/*.json             the owner's semantic-confirmations/1 files
```

Each directory can be moved with `--packets`, `--docs`, `--reviews` and `--pages` (for
example to put the pages at `<pages>/semantics` under the `catalog render` output). The
tables are those that appear in any of the packets, documents or reviews; with `--only` they
are exactly those tables, and a table with nothing in the run is `no_packet`. The
toolchain's other documents in the documents directory (confirmations, validation reports,
status reports, batch files) are skipped, as `validate` skips them. Each document is
validated against the run's confirmations as `semantic validate` validates it: `--confirmations`,
else `<run>/confirmations` when it exists. When confirmations were read, the `--json` report's
`directories` gains `confirmations`; without, the report is unchanged.

### Stages

Every table is at one of seven stages, each requiring the one before:

| Stage | Condition |
| --- | --- |
| `no_packet` | no `packet.json` |
| `packet` | a packet, no document |
| `drafted` | a document flagged `invalid` or `packet_stale` |
| `valid` | the document meets its schema and fails no cross check (warnings allowed), and no review applies to it |
| `reviewed` | a review with high or medium findings the document still has to answer: a review of this very document (`reviewed_doc_digest` is the document's digest), or a revision without a fix record (`fix_unconfirmed`); or a review without front matter |
| `fixed` | a review of this very document with no high or medium finding; or a fix record (`fixed_doc_digest`, written by `semantic fixed`) for this very document |
| `rendered` | `fixed`, and the page is not older than the document (by modification time) |

The document digest is the first sixteen hex digits of SHA-256 over the document's canonical
JSON (sorted keys, no whitespace, UTF-8) — the same algorithm as `packet_digest`
(`scope_lineage/semantics/digests.py`), so re-indenting or reordering keys keeps it and
changing any value changes it. `scope-lineage semantic digest <doc.json>` prints it, and so
does each table's `doc_digest` in the status report.

### Flags

| Flag | Condition | Effect |
| --- | --- | --- |
| `packet_stale` | the document's `packet_digest` is not the current packet's | stage `drafted`; rewrite from the new packet |
| `invalid` | a schema error, an unreadable file, or a failed cross check other than check 8 (`digest`) | stage `drafted`; rewrite from the failure list |
| `review_packet_stale` | the review names the packet it read (`reviewed_packet_digest`), and it is not the packet the document is written against | back to `valid`; review again |
| `review_stale` | the document changed after the review and no fix record ties the change to it: the review asked for no high or medium change, or it names no packet (a review written before `table-semantics-review@5`) | back to `valid`; review again |
| `fix_unconfirmed` | the review read the current packet and has high or medium findings; the document changed after it, but has no fix record for this version: the revision was interrupted, or the document changed again after the record | stage `reviewed`; `--next fix` dispatches it again |
| `review_unparsed` | the review file has no complete front matter | stage `reviewed`, and no step dispatches it again; add the front matter or delete the review to review again |
| `review_malformed` | beside `review_unparsed`: the front matter is complete, but `reviewed_doc_digest` or `reviewed_packet_digest` is not sixteen lower-case hex digits (a copied placeholder such as `<doc_digest>` or `TODO`) | as `review_unparsed`; write the real digests or delete the review to review again |
| `render_stale` | `fixed`, and the page is older than the document | stage `fixed`; render again |
| `leads_unread` | a document that is not `drafted`: its `profile_leads_digest` is not the `leads_digest` of `profile.json` (or is absent), and some of those columns are unanswered -- a `units` column has no `unit`; `dates` count only when `refresh.time` is `snapshot` and there is no `inner_snapshot` | none -- it only informs, and puts the table in no batch: the entry's `unread_leads` and the last line of the text name the columns, and whoever runs the tables decides whether to write it again. A packet built by an older version has no `leads` until it is built again |
| `doc_misfiled` | a document file is named for another table than the `table` it holds (both tables are flagged), or two files hold this table | none -- a warning at any stage. The table the file is named for looks unwritten (`packet`), and of two files the first by path is read; put each document back as `docs/<db.table>.json` with that `table` |

### How a review is judged

A valid document with a review is judged by these rules in order; the first that holds
decides. `d` is the document's digest, `dp` its `packet_digest` (by now the packet's own —
otherwise the table is `drafted packet_stale`):

1. the review read `d` (`reviewed_doc_digest`): `reviewed` with high or medium findings,
   else `fixed`;
2. the review names a packet (`reviewed_packet_digest`) other than `dp`:
   `valid review_packet_stale`;
3. the fix record (`fixed_doc_digest`) is `d`: `fixed`, whatever the review found —
   low findings a revision took up included;
4. the review names no packet: `valid review_stale`. Without the key a revision and a
   rewrite from another packet look the same, so such a review is never handed to a fix;
5. high or medium findings: `reviewed fix_unconfirmed`;
6. low findings only: `valid review_stale`.

A revised document that fails validation is `drafted` before any of this. The fix record
only says the reviser declared the revision done and the document was valid then; whether
each finding was fixed correctly is the next review's call.

Boundary: when a re-review leaves only low findings — a low finding it calls half-fixed included —
rule 1 makes the table `fixed` and `--next` never hands it out again, which is the "low findings
are not fixed" convention. To close them anyway, dispatch one more revision and finish it with
`semantic fixed` as usual (the re-review carries `reviewed_packet_digest`, so the record is
written) and the table stays `fixed`; editing the document without the record sends it back to
`valid review_stale` under rule 6, and it is reviewed again.

### `semantic fixed`: the fix record

```bash
scope-lineage semantic fixed <run> --only <db.table> ... [--packets <dir>] [--docs <dir>] [--reviews <dir>]
```

The last step of a revision. For each table it judges the run as `status` does, and writes
`fixed_doc_digest: <document digest>` into the review's front matter (replacing an earlier
record; nothing else in the file changes) only when all of these hold: the table has a
packet, a document that is neither `invalid` nor `packet_stale`, and a review with complete
front matter; the review names the packet it read and that is the document's
`packet_digest`; and the document is not the version the review read. Otherwise it writes
nothing for that table and says why on standard error. A new review overwrites the file
and drops the record with it. The model never writes the record by hand; besides this
command, only `semantic confirm` moves an existing acceptance to the confirmed document (see
`semantic confirm`).

| Exit code | Condition |
| --- | --- |
| 0 | every table's record was written |
| 1 | at least one table was refused (the others were still written) |
| 2 | the run directory does not exist, no `--only`, or a confirmations file cannot be read |

### The review's front matter

A review is markdown a model writes, and it must open with a block like this
(`semantic digest` gives the digest):

```yaml
---
reviewed_doc_digest: 2a9b25086e81590f
reviewed_packet_digest: ec811d2e60ec6088
high: 1
medium: 2
low: 0
---
```

`reviewed_doc_digest` and the three counts are required; the digest is sixteen lower-case
hex digits and the counts are non-negative whole numbers. Anything less is treated as no front
matter (`review_unparsed`), with `review_malformed` beside it when a digest is a placeholder;
a `reviewed_packet_digest` that is written must be such a digest too. `reviewed_packet_digest` is the `packet_digest` of the packet the
reviewer read, copied from `packet.md`; `table-semantics-review@5` and later always write it, and a
review without it still parses but is judged by rule 4 above. `fixed_doc_digest` is added
by `semantic fixed` only; a value that is not sixteen lower-case hex digits counts as no
record. The parser needs no YAML library: one `key: value` per line.

### Output

```bash
scope-lineage semantic status <run> [--only <db.table> ...] [--json [<path>|-]] [--confirmations <path>]
scope-lineage semantic status <run> --next {draft,review,fix,render} [--batch-size 5] [--out <path>]
scope-lineage semantic fixed <run> --only <db.table> ... [--confirmations <path>]
scope-lineage semantic digest <doc.json> ...
```

By default it prints one line of stage counts, then one line per table (its stage and flags), then one line per flag naming its tables (`leads_unread` adds the columns in brackets, a date column with its number of values):

```text
Status of 3 table(s): no_packet 0, packet 1, drafted 1, valid 1, reviewed 0, fixed 0, rendered 0
  demo_dwd.dwd_lending_borrower_df     packet
  demo_dwd.dwd_lending_loan_df         drafted packet_stale
  demo_dwd.dwd_party_customer_info_df  valid
  packet_stale: demo_dwd.dwd_lending_loan_df
```

`--json` writes the `table-semantics-status/2` report (`-`, or no path, for standard output):

```json
{
  "doc_format": "table-semantics-status/2",
  "directories": {"packets": "run/packets", "docs": "run/docs", "reviews": "run/reviews", "pages": "run/pages"},
  "tables": [
    {
      "table": "demo_dwd.dwd_party_customer_info_df",
      "stage": "valid",
      "flags": [],
      "packet_digest": "ec811d2e60ec6088",
      "doc_digest": "2a9b25086e81590f",
      "doc_packet_digest": "ec811d2e60ec6088",
      "schema_errors": 0,
      "failures": 0,
      "review": null
    }
  ],
  "summary": {
    "tables": 1,
    "stages": {"no_packet": 0, "packet": 0, "drafted": 0, "valid": 1, "reviewed": 0, "fixed": 0, "rendered": 0},
    "flags": {"packet_stale": [], "invalid": [], "review_packet_stale": [], "review_stale": [], "fix_unconfirmed": [], "review_unparsed": [], "review_malformed": [], "render_stale": [], "leads_unread": [], "doc_misfiled": []}
  }
}
```

`review` is the parsed front matter (`reviewed_doc_digest`, `reviewed_packet_digest`,
`fixed_doc_digest`, `high`, `medium`, `low`; the two optional keys are `null` when absent),
or `null` with no review or one that does not parse; `unread_leads` is there only with
`leads_unread` (`{"dates": [{"column", "distinct"}], "units": [column]}`); `failures` counts the failed cross checks
other than check 8.

### `--next`: batches and resuming

`--next <step>` lists the tables that step still needs, sorted by name, `--batch-size` to a
batch, as `table-semantics-next/1` (on standard output without `--out`):

```json
{"doc_format": "table-semantics-next/1", "step": "review", "batches": [["demo_dwd.dwd_party_customer_info_df"]]}
```

| Step | Tables selected |
| --- | --- |
| `draft` | `packet` and `drafted`: no document yet, a stale one, or one that fails validation |
| `review` | `valid`, including those flagged `review_packet_stale` or `review_stale` |
| `fix` | `reviewed` with front matter: the review has high or medium findings and the document has not changed, or changed without a fix record (`fix_unconfirmed`) |
| `render` | `fixed`, including those flagged `render_stale` |

A table that is past a step never comes back for it, so after an interruption, running
`status --next` again resumes where the run stopped. A `no_packet` table is in no batch;
build its packet first. `render` is one deterministic command and is batched only to keep
the orchestration uniform; rendering the whole documents directory at once is fine too. A
table still `drafted` after two `draft` rounds has a failure left to the owner (the rewrite
rule: stop forcing a spot that failed two rounds running); the orchestrator should take it
out of the round and tell the user rather than dispatch it forever.

### Exit codes

| Exit code | Condition |
| --- | --- |
| 0 | reported (stale or failing tables still exit 0) |
| 2 | the run directory does not exist, `--json -` and `--next` without `--out` both want standard output, or a confirmations file cannot be read |

## `semantic confirm`

```bash
scope-lineage semantic confirm <documents> --confirmations <file or dir> [--out <dir> | --reviews <dir>] [--require-asked] [--only <db.table> ...]
```

`--confirmations` is one file or a directory of them, read as `semantic validate` reads it
(file-name order, entries in order). The confirmations file is a `semantic-confirmations/1` document (schema:
`scope_lineage/schemas/semantic-confirmations.schema.json`). Each entry names one table,
one target, the answer (`value`), who gave it (`by`) and when (`date`, `YYYY-MM-DD`):

```json
{
  "doc_format": "semantic-confirmations/1",
  "confirmations": [
    {
      "table": "demo_dwd.dwd_party_customer_info_df",
      "target": "question:q1",
      "value": "不会。注册系统只允许 F、M、U 三个值。",
      "by": "demo-reviewer",
      "date": "2026-09-26"
    }
  ]
}
```

| Target | `value` | Effect |
| --- | --- | --- |
| `question:<id>` | the answer text | `status: answered`, `answer`, `answered_by`, `answered_on` |
| `column:<c>.meaning` | the meaning text | replaces `meaning`; the column's `sources` gains `confirmed` |
| `column:<c>.code_values` | a list of `{value, meaning}`, or one such object | a list replaces the code values, one object is merged into them; each confirmed value gains `confirmed` and `unconfirmed: false` |
| `summary.row` | an object of row fields, or the row text | merged into `summary.row`; its `sources` gains `confirmed`. An object that sets `grain_columns` or `unique` but not `grain_source` turns an `inferred` or `observed` grain into `declared` (a `declared` or `proven` one stays). An object that sets `observed` or `grain_source: observed` is unmatched |
| `summary.row.observed` | an observation with `grain_columns` (the columns the query counted), `unique` (`yes` / `no`), `within` (`each_partition` / `all_observed`), optionally `keys`, `duplicate_keys` | written to `summary.row.observed`, no `confirmed` in `sources`. An `inferred` or `observed` grain becomes `observed` with the observation's `unique`, and its grain columns become the counted ones -- unless the observation says unique and the document's grain columns contain them, which are then kept; a `declared` or `proven` grain only gains the observation |
| `column:<c>.observed_values` | an observation with `complete`, optionally `values` (at most 50 `{value, count}`), `absent`, `distinct`, `nulls`, `observed_on` | written to the column's `observed_values`; the code values are left alone. Unmatched on an identifier column with `values` or `absent`, or when `observed_on` is not one of the column's `source_columns` |
| `input:<db.table>` | an observation with `columns`, `unique`, `within`, optionally `keys`, `duplicate_keys` | one item of `observed_inputs[]` per input table (a catalog prefix ignored) and set of columns, a later one replacing it; its `confirmed[]` record carries the columns, so two sets of columns on one table are two records |

Every applied confirmation is logged under `confirmed[]` (once per target, person and date),
and applying the same confirmations twice changes nothing the second time: no byte of the
documents, no new `confirmed[]` entry, and the summary line counts 0 changed tables. So a run
can replay its confirmations after every write or revision; onto a rewritten document they
put the confirmed slots back (code value meanings with `unconfirmed: false`, row fields,
column meanings, question answers), and checks 3 and 4 of `semantic validate` then pass on
them. A confirmation whose table, question or column does not
exist, whose value has the wrong shape, or whose value would make the document fail the
schema is **not applied and not dropped**: the summary line counts it as `unmatched` and
names it with the reason. Without `--out` the changed documents are rewritten in place;
with `--out` every document is written there and the originals are left alone. A malformed
confirmations file exits 2, and so does `--reviews` with `--out`. `--only` takes the
documents of those tables and only their confirmations -- the replay after one table was
written, which leaves every other document's bytes alone and reports nothing about other
tables; a table it names with no document exits 1 and writes nothing.

A `question:<id>` entry may also carry `asked`, the question's text as the person saw it
(the browse page's export always does), and `replace`. With `asked`, the answer is held to
the question that was asked, since a rewrite may give an id to another question:

| On disk | Result |
| --- | --- |
| the question no longer reads as `asked` (compared after NFKC and folding whitespace; letter case counts) | unmatched: `question was rewritten` |
| answered with this very `value`, `by` and `date` | skipped: nothing changes, nothing is logged; the summary line ends `(unmatched=K, skipped=S)` and each is listed as `skipped:` |
| answered with anything else | unmatched: `question already answered differently`, unless the entry has `replace: true`, which overwrites it |
| open | applied |

`asked` on any other target is unmatched. An entry without `asked` is applied as before
(an answered question is overwritten) and `replace` is ignored; when nothing is skipped
the summary line is unchanged. With `--require-asked` such an entry is unmatched instead
(`no asked: a replay cannot tell which question this answers …`), whatever its question:
a rewrite renumbers questions, so a replay after every write could pin the answer on
another question. A run's replays pass it; other targets are unaffected.

Answers to a table's questions are not a revision a fixer has to look at. When documents
are confirmed in place, the run's reviews are read -- `--reviews`, or `reviews/` beside
`<documents>` when it exists -- and a changed table whose review accepted the document as it
was (`semantic status` would have called it `fixed` or `rendered`), and whose every changing
entry was a `question:` target, gets its fix record moved to the confirmed document:
`fixed_doc_digest` becomes the new digest, and a line
`<db.table>  fixed_doc_digest <digest>  <review>` is printed. The table then stands at
`fixed render_stale`, so `--next render` picks it up and `--next fix` does not. An entry
that changed the row, a column's meaning or its code values can leave the prose around them
saying otherwise, so such a table's record is not carried: a line
`<db.table>  fix record not carried: <targets> changed; …` is printed and the table stands
at `reviewed fix_unconfirmed` (`valid review_stale` when its review had no high or medium
finding), handed to one revision that replays the confirmations before `semantic fixed`
records it. Entries already in place change nothing, so a replayed directory decides on what
is new. A table its review did not accept keeps its review untouched (its fix is still to be
made); with `--out` no review is touched.

### Observed facts

The three observation targets (`summary.row.observed`, `column:<c>.observed_values`,
`input:<db.table>`) carry what a platform query found, not what a person said. An
observation is **not a definition**: it speaks of the partitions the query read on the day
it ran, and a document never turns it into `proven` or "unique" without that limit. It is
kept under the target table that read it, whose own read conditions it carries, and it is
never carried over to another target table. Every value shares one evidence shape
(`observation` in the schema):

```json
{
  "query": "probe_1",
  "on": "2026-11-20",
  "rows": 120,
  "partition": {"column": "dt", "values": ["20261119"]},
  "requested": "20261120",
  "filter": "src = 'a'",
  "engine": "spark"
}
```

`query`, `on`, `rows` and `partition` are required; `partition` is `values`, or `from` / `to`
with a `count`, or `{"column": null}` for a whole table; `requested` names the partition first
asked for when the query fell back to the latest available one. The limits hold in the
schema and on replay: `rows` is at least 1 (an empty table has no duplicate and proves
nothing); only counts (`rows`, `keys`, `duplicate_keys`, `distinct`, `nulls`) and at most 50
values with their counts, each at most 64 characters without control characters; never
detail rows; an identifier column (`identifier`, `foreign_identifier`) takes counts only;
`unique: yes` with duplicate keys counted, or a value with a contact shape (an email, a phone
number, an ID number), is unmatched. A value seen in the data is not a code value: when its
meaning is unknown, the writer may still add it as `unconfirmed: true` and ask about it.

Precedence on the row: `proven` (lineage) > `declared` (a comment or the owner) >
`observed` > `inferred`. The observation slots are written by `semantic confirm` only,
like `confirmed[]`. `table-semantics/1` and `semantic-confirmations/1` are extended, not
versioned: a document or confirmations file without observations reads as before, and one
with observations needs a version of the tool that knows them.

Any confirmation entry may carry `evidence`, the platform query it rests on, by reference
only: `{"probe": "<item id in question-probes/1>", "partition": {"column": "dt", "values":
["20261122"]}, "on": "2026-11-25", "sha256": "<sha256 of the probes file>"}`. The result's
rows are never in it, nor in the documents or the run directory: the browse page keeps
what a person confirmed in its answers file. `semantic confirm` keeps `evidence` in the
confirmations file and judges nothing by it; the document gains no key from it, and an
entry without it applies exactly as before. The browse page writes it on the observation
entries it drafts from a pasted result (the service's `--probes`) and on an answer a
person backed with a query's result. `scope_lineage.semantics.probe_results` drafts those
entries: only the result JSON a query run hands back (`sql_id, status, run_on, bizdate,
sql_executed, columns, rows, note`), only the two fixed shapes, the result's columns
exactly the query's own output columns, and `sql_executed` the item's SQL with its
placeholders filled in; anything else is refused with the reason.

## `semantic facts`

```bash
scope-lineage semantic facts --confirmations <file or dir> --table <db.table> [--table <db.table> ...] [--documents <dir>]
```

Prints what the owner confirmed for each table, in the order given, as plain lines: the text
a writing or review prompt takes as its confirmed facts. `--confirmations` is read as
`semantic confirm` reads it; the per-table state is the one `semantic confirm` would leave
(a later entry wins, a list of code values replaces the confirmed set, one object is merged
into it). For each table: a header line, then one fact per line -- the row fields (grain
columns, grain source, uniqueness, row text, note), the column meanings, the code values,
the answered questions that carry `asked`, with the question's text (an answer without it
cannot say which question it answers after a rewrite, and is left out) -- each
ending with who confirmed it and when; `unique` and `grain_source` are said in words with the
field's value after them (`是（unique: yes）`, `声明（grain_source: declared）`); line breaks
inside a confirmed text become spaces.
A table with none prints `无`; when no table asked for has any, the whole output is `无`, the
text a prompt took before there were confirmations. For the example confirmations (its
answer to `q1` carries no `asked`, so it is not printed):

```text
表 demo_dwd.dwd_party_customer_info_df 已确认的事实：
- 按粒度列唯一：是（unique: yes）（demo-reviewer 于 2026-09-26 确认）
- 行的说明：同一个 dt 分区内按客户号唯一，业务方已确认。（demo-reviewer 于 2026-09-26 确认）
- 列 verify_status 的含义：实名认证状态（demo-reviewer 于 2026-09-26 确认）
- 列 gender_cd 的码值「F」：女（demo-reviewer 于 2026-09-26 确认）
- 列 gender_cd 的码值「M」：男（demo-reviewer 于 2026-09-26 确认）
- 列 gender_cd 的码值「U」：未知（demo-reviewer 于 2026-09-26 确认）
```

The observations (see Observed facts under `semantic confirm`) follow, one line each: the
row's, then each column's, then each input table's, each ending with who recorded it and
when. Every line starts 「观测：」 and says where and by which query: 「在分区 dt=20261119
内（查询 probe_1，2026-11-20 执行，120 行）」, with a range 「dt 20261116–20261122 共 7 个分区」,
a fallback 「原定 …，回退到最近可用分区」, the query's condition 「条件 …」 and `observed_on`
「取自 …」 when there are any. A row or an input table is 「按 (columns) 计数无重复（N
个键）」 or 「计数有重复（N 个键里 M 个重复）」 -- never 「唯一」 -- and the row's line closes with
「只说明这些分区，不是定义」; a column lists its values with their row counts, 「已列全」 or
「未列全」, 「没有出现 …」 for the values asked about and not seen, the distinct and null counts
(counts only on an identifier column) and 「观测不给含义，不是码值表」. With `--documents <dir>`
(a directory of table-semantics documents) the row's line also says 「计数列 (…) 不是文档的行粒度列
(…)」 when the columns the query counted are not the document's grain columns. Without any
observation the output is byte for byte what it was.

```text
- 观测：本表在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）按 (customer_id) 计数无重复（120 个键）；只说明这些分区，不是定义（demo-reviewer 于 2026-11-21 记录）
- 观测：列 gender_cd 在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行，取自 demo_ods.ods_core_customer_df.gender）出现 F（60 行）、M（50 行）、X（10 行），已列全；没有出现 U；去重 3 个、空值 0 个；观测不给含义，不是码值表（demo-reviewer 于 2026-11-21 记录）
- 观测：输入表 demo_ods.ods_core_customer_df 在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）按 (cust_no) 计数无重复（120 个键）；按这几列关联它时在该分区内不放大，别的分区没观测（demo-reviewer 于 2026-11-21 记录）
```

| Exit code | Condition |
| --- | --- |
| 0 | printed (a table with no confirmed fact included) |
| 2 | `--confirmations` or `--documents` does not exist, a confirmations file cannot be read or fits no schema, or `--table` is missing |

## `semantic probes check`

```bash
scope-lineage semantic probes check <question-probes.json> --packets <packet dir> \
  [--docs <documents>] [--sensitive <file>] [--json]
```

Many open questions are settled by the data: is a key unique in a partition, which values
does a column hold. A `question-probes/1` file lists, per open question of a table, its
sub-questions, and for each one the data can answer, one SELECT for a person to run on
the platform. **The tool never runs a query and never connects to a platform**: `probes
check` reads each query's syntax tree (sqlglot, Spark dialect) and holds it to the packet
and, with `--docs`, to the documents. Running the query and bringing its result back as an
observation (see Observed facts under `semantic confirm`) are the person's.

### The `question-probes/1` file

```json
{
  "doc_format": "question-probes/1",
  "placeholders": {"${bizdate}": "20260101"},
  "items": [
    {
      "id": "p1",
      "table": "demo_dwd.dwd_party_customer_info_df",
      "question": "q1",
      "asked": "性别码值除了 F、M、U 以外，还会不会出现其他值？",
      "part": 1,
      "ask": "Which values does gender_cd hold in one partition?",
      "class": "data",
      "shape": "value_set",
      "sql": "SELECT gender_cd AS value, COUNT(*) AS cnt FROM demo_dwd.dwd_party_customer_info_df WHERE dt = '${bizdate}' GROUP BY gender_cd ORDER BY cnt DESC LIMIT 51",
      "partitions": [{"table": "demo_dwd.dwd_party_customer_info_df", "column": "dt", "want": "${bizdate}", "fallback": "latest_available"}],
      "engine": "spark",
      "lands": "column:gender_cd.observed_values",
      "how_to_read": "51 rows back: the list is not complete"
    },
    {
      "id": "p2",
      "table": "demo_dwd.dwd_party_customer_info_df",
      "question": "q1",
      "asked": "性别码值除了 F、M、U 以外，还会不会出现其他值？",
      "part": 2,
      "ask": "What does a value outside F, M, U mean?",
      "class": "human",
      "note": "only the table's owner knows"
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `id` | unique in the file; an observation's `query` names it |
| `table`, `question`, `asked` | the table, the question's id in its document, and the question's text when the item was written |
| `part`, `ask` | the sub-question's number (from 1) and its text |
| `class` | `data` (a query answers it), `human` (a person does), `corpus` (the task SQL or the documents already say) |
| `shape` | `uniqueness` and `value_set` have fixed output columns; any other word (such as `conditional_count`) is evidence for an answer only |
| `sql` | one SELECT, placeholders as `${name}`, each with an example value in `placeholders` |
| `partitions` | one item per partitioned table read: `table`, `column`, the value wanted (`want`) and the `fallback` when it is not there yet (`latest_available` or `none`) |
| `full_scan` | why the query reads a partitioned table without a partition filter |
| `engine` | the engine to run the query on (a platform may route a query elsewhere) |
| `filter` | one line: the task's own read conditions the query applies beyond its partitions (such as `unique_id IS NOT NULL`, or a row-number dedup); the observation drafted from a landing item carries it |
| `lands` | the observation target the result may become: `summary.row.observed`, `column:<c>.observed_values` or `input:<db.table>`; absent or null when it lands nowhere |
| `how_to_read`, `note` | how to read the result (data items); who or what answers it (human and corpus items) |

### Checks

| Check | Fails when |
| --- | --- |
| C1 | the query does not parse, or uses a placeholder with no example value |
| C2 | it is not exactly one read-only SELECT (or a set operation of SELECTs): DML, DDL or a command anywhere fails |
| C3 | it reads a table that is neither the item's table nor one of its inputs in the packet (a catalog prefix ignored), or a column that does not resolve against them |
| C4 | a partitioned table is not filtered on a partition column in the SELECT that reads it (WHERE or the join's ON) and `full_scan` does not say why; a filtered one is not named in `partitions`; a `partitions` item names a table not read or a column that is not a partition column. `full_scan` with every table filtered warns |
| C5 | a top-level output column shows the values of a sensitive column (below), traced through derived tables and CTEs; `SELECT *` in the output |
| C6 | the query returns more than one row (grouped, `DISTINCT`, or detail rows) without a `LIMIT` of at most 50 -- 51 for a `value_set`, whose 51st row says the list is not complete |
| C7 | with `--docs`: the table has no document, the document has no such question, or the question no longer reads as `asked` (NFKC and whitespace folded, as `semantic confirm` compares); an answered question warns |
| C8 | two items share an id; a data item has no `sql`, `shape` or `how_to_read`; a human or corpus item has no `note`, or has `sql` or `lands` |
| C9 | an item with `lands`: the output columns or their expressions are not the fixed ones of its shape (below); the query keeps only some rows of a partition -- a predicate on a column that is not a partition column, or a dedup (a window column filtered) -- and `filter` does not say so. An own-row uniqueness count over fewer columns than the document's grain warns: `duplicate_keys` 0 proves the grain unique, a positive count says nothing about it |

A data item without `engine` warns. Inside `COUNT` / `COUNT_IF`, a comparison or a
window's `PARTITION BY` / `ORDER BY`, a column shows no value, so counting an identifier
passes C5.

### Fixed output columns (C9)

A result lands in a slot only through fixed output columns, and the name alone proves
nothing: each expression is classified by its form, so `COUNT(DISTINCT k) AS rows` fails.

- `uniqueness` (`summary.row.observed` counts the item's table, `input:<db.table>` that
  input of the packet): exactly `rows, keys, duplicate_keys`, one row, all three over that
  table and `keys` / `duplicate_keys` by the same key columns.
  - `rows`: `COUNT(*)` (or `COUNT(1)`) over the table's rows, or `SUM(n)` over a subquery
    grouped by the keys with `n = COUNT(*)`;
  - `keys`: `COUNT(DISTINCT k, ...)` over the table's rows, or `COUNT(*)` over the
    subquery grouped by the keys;
  - `duplicate_keys` (keys with more than one row): over the grouped subquery,
    `SUM(CASE WHEN n > 1 THEN 1 ELSE 0 END)`, `SUM(IF(n > 1, 1, 0))`,
    `COUNT(CASE WHEN n > 1 THEN 1 END)`, `COUNT_IF(n > 1)` or
    `COUNT(*) FILTER (WHERE n > 1)` (`n >= 2` reads the same); or `COUNT(*)` over a
    subquery grouped by the keys `HAVING COUNT(*) > 1`. `COUNT(*) - COUNT(DISTINCT k)`
    counts surplus rows, not keys, and fails.
  - A column of a one-row derived table (`SELECT a.rows, b.duplicate_keys FROM (...) a
    CROSS JOIN (...) b`) and a scalar subquery are read through to what computes them. A
    derived table that only filters or projects the rows counts as the table's rows.
    Whether the parts read the same partitions is not compared.
- `value_set` (`column:<c>.observed_values`): exactly `value, cnt`; `value` is the one
  `GROUP BY` column -- the target column `c`, or its single direct pass-through source
  column: in the packet's lineage `c` has one producer, whose `sources` is exactly that input
  column, with no `case_outputs`, nothing `computed_by` and every step a direct projection
  (the rule check 3 compares observed values by). A condition column or a computed source
  holds other values and fails. `cnt` is `COUNT(*)`; no `HAVING`; `LIMIT 51`.

The target must fit the shape and the packet: a `uniqueness` target for a `value_set`, a
column the table does not have, or an input that is not in the packet fails.

### The sensitive-column list

The tool carries no list of sensitive names: the run brings its own, one per line, a
column name (any table) or `db.table.column` (a catalog prefix ignored), `#` starting a
comment. `--sensitive <file>` names it; without the flag `sensitive-columns.txt` in the
run directory (beside `--packets`) is read when it exists. A list read is announced on
stderr. The identifier columns of the documents (`identifier`, `foreign_identifier`) and
their source columns are always blocked; with no list, only they are, and one warning
says so (with no `--docs` either, nothing is blocked).

```text
# sensitive-columns.txt
contact_no
demo_ods.ods_core_customer_df.verified_no
```

### Report

The text report lists every finding as `FAIL|WARN <id> (<table> <question> part <n>)
<check>: <message>` and ends with `RESULT: PASS|FAIL (<n> failure(s), <n> warning(s))`.
`--json` prints `question-probes-check/1`: `summary` (items by class, failures, warnings,
flagged full scans, the checks run -- C7 only with `--docs`), `warnings` (the file-level
one about the sensitive list), `schema_errors` (`{at, message}`; a file off the schema is
not checked further) and `items` (each item's `id`, `table`, `question`, `part`, `class`
and its `findings`, `{check, level, message}`).

| Exit code | Condition |
| --- | --- |
| 0 | no check failed (warnings allowed) |
| 1 | a check failed, or the file does not fit `question-probes/1` |
| 2 | the probes file cannot be read, `--packets` or `--docs` does not exist, or the sensitive-column list cannot be read or has a line that is not a column name |

## `semantic render`

```bash
scope-lineage semantic render <documents> --out <dir> \
  [--validation <report.json>] [--ontology <ontology.json>] [--packets <packet dir>]
```

Renders every legal `table-semantics/1` document under `<documents>` as one page,
`<dir>/<db.table>.md`, and writes `<dir>/index.md`. The toolchain's other documents
(confirmations, packets, reports) are passed over; a document that does not fit the schema
is reported on stderr and not rendered, and the exit code is 1.

| Option | Required | Meaning |
| --- | --- | --- |
| `<documents>` | yes | The directory of `table-semantics/1` documents |
| `--out` | yes | The output directory |
| `--validation` | no | A `table-semantics-validation/1` report written by `semantic validate --json`: the page marks the failed items and ends with a 校验 section, the index shows the pass rate |
| `--ontology` | no | An `ontology.json` written by `catalog build`: each table's domain and concept come from the catalog, the concept linked to `../concepts/<slug>.md` |
| `--packets` | no | The `--out` of `semantic packet` (default: `packets/` beside `<documents>`, when it exists); only for the warning below |
| `--confirmations` | no | The owner's confirmations the warning's validation reads, as `semantic validate` reads them (default: `confirmations/` beside `<documents>`, when it exists) |

A document that is `packet_stale` (written against another packet), `invalid` (fails a
check of `semantic validate`) or has no packet is still rendered, but its table is named on
stderr, one line per flag: `warning: packet_stale (written against another packet: rewrite
it whole): <db.table>, ...`. The flags follow `semantic status`'s rules, judged against the
packets; without packets they are read from the `--validation` report, and with neither a
line says that nothing was checked. The pages and the exit code do not change.

### The table page

The page follows the order of a hand-made sample page:

| Part | Content |
| --- | --- |
| Title line | The table name; under it the domain (with `--ontology` the domain of the table's concept, else the database name), 「本表是 <concept> 的 <representation kind>表」, and how many items on the page are confirmed; with a report, the pass rate too |
| 一页纸 | What the table is, what a row is (grain columns, where the grain comes from, whether it is unique), refresh and how to read, which records it keeps (citing its rules), where the data comes from (each upstream table and its role), who uses it, good for / not for, what to watch (each with its kind), open questions (an answered one with its answer, who answered and when) |
| 字段 | Five groups: identifiers (标识与关联), states and codes (状态与码值 — every column with code values is here, with an extra 码值 column), amounts (金额 — the unit after the meaning) and time (时间), each a 字段 / 含义 / 口径 / 来源 table; descriptive and technical columns (描述与技术列) as one line. A 口径 spells out each branch (`线上：…；线下：…`), then the general wording, then when the column is empty |
| 加工过程 | The producing task (its cycle and purpose), then the steps |
| 规则（原文） | Each rule's id and kind, its business wording and its SQL |
| 来源说明 | What the source words and the marks mean; the prompt the page was written with and the packet digest it was written against |
| 校验 | Only with `--validation`: the pass rate, and each failed item and warning with its check, its place and how to fix it |

The marks on a page:

| Mark | Meaning |
| --- | --- |
| ✓ | The item's `sources` include `confirmed` (written by `semantic confirm`), or the question was answered; shown beside what it confirms (a column's meaning, a code value, a rule, …) |
| ⚠ | The item carries a `watch`, whose text follows; a column or rule named only by the summary's watch list (`column:<name>`, `rule:<id>`) shows 「⚠（见要注意）」 |
| ✗n | The report's n-th failed item falls on this item (numbered in report order); a failure about the whole table (a missing column, an uncited filter, a stale digest) is listed in the 校验 section only |
| `值（含义待确认）` | A code value marked `unconfirmed: true` (or whose meaning starts with 待确认) |
| （中置信）（低置信） | The item's `confidence` is not `high` |

Observations (see Observed facts under `semantic confirm`) are shown as observations, each
with its partition, query and date, never as "unique" outright: an `observed` grain reads
「来源为观测，在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）按 (customer_id)
计数无重复（120 个键），只说明这些分区，不是定义」 instead of 「全表唯一」 (a `declared` or `proven`
grain keeps its words and the observation follows them); a column's observed values close
its 口径 (「观测：…；观测不给含义，不是码值表」, marking values off the code list and codes not
seen when the query read the column itself); each observed input table is a 「上游观测：」
line under 数据从哪来. The other readers say it the same way: `catalog digest` carries
`grain.observed`, a column's `observed_values` and the table's `observed_inputs`, and its
Markdown Grain line reads `observed in <partition> on <date> (...): no duplicate by (...) --
not a definition`; the context pack's `row` gains `grain_source` and `observed` (its text
says the observation where it would say 「唯一：yes」), its columns carry `observed_values` and
its semantics `observed_inputs`; the catalog index (`catalog render --docs`) writes
「无重复（观测：分区 …，… 执行）」 where it would write 「唯一」; the service page shows the same
words. Without observations every one of these outputs is byte for byte what it was.

### The index

`index.md` lists every table by domain, then by concept: the table (linked to its page),
what it is (`summary.what`), the validation pass rate (— without a report, 未校验 when the
report does not cover the table) and the number of open questions (still `open`); the
by-concept tables add the representation kind. With `--ontology` the domain is that of the
concept the table represents and each concept heading links to its concept page; without
it the database name stands in for the domain and the concept is the document's own
`concept`, shown as its id without a link. Tables that represent no concept are listed last
under 未关联概念. No company's table-name convention is used for grouping.

### Links to and from the concept pages

The catalog decides which concept a table belongs to: a table the catalog lists as a
representation takes the catalog's concept and representation kind; only a table the
catalog does not list falls back to the document's own `concept`. A table page links to
`../concepts/<slug>.md`, the concept page `catalog render` writes, so `--out` belongs in a
subdirectory of the `catalog render` output, such as `<pages>/semantics`. The other
direction is `catalog render --semantics <pages>/semantics`; see the
[ontology catalog](ontology-catalog.md). Linking both ways, run `catalog build`, then
`semantic render --ontology`, then `catalog render --semantics`: `semantic render` reads the built
`ontology.json`, and `catalog render` needs the `--semantics` directory to exist already (exit 2
when it does not). Both flags are optional; without them both
outputs are byte-for-byte what they were before this feature.

### Exit codes

| Code | When |
| --- | --- |
| 0 | Every document was rendered (a packet_stale or invalid one included: it is named on stderr) |
| 1 | A document does not fit the schema (the rest are still rendered), no document could be rendered, or `--validation` / `--ontology` declares the wrong `doc_format` |
| 2 | The document directory, `--validation` or `--ontology` does not exist or cannot be read, or a confirmations file cannot be read |

## Relation to the ontology catalog and to `describe`

The two layers answer different questions. Table semantics is about one table, one
column, one piece of SQL; the [ontology catalog](ontology-catalog.md) is about business
concepts that span many tables. Table semantics is raw material for the catalog: its
`concept` key names the concept this table represents (`concept:<id>`) and the kind of
representation (the catalog's representation `kind`, such as `core`), so a table page and a
concept page can link to each other (`semantic render --ontology` and
`catalog render --semantics`), and a cross-table problem the catalog finds (a column
that actually holds another identifier) comes back to the table's document as a `watch`.

The [task-semantic description](semantic-doc.md) (`describe`, the semantic card) is no
longer the deliverable for a reader: its builder is the source of the packet's lineage
facts, and the table-semantics document written from that packet is what a reader gets.
