---
name: scope-lineage
description: >-
  Answer Spark/Hive SQL lineage questions with verifiable evidence using the scope-lineage
  CLI: parse SQL files or scheduler task JSON into field-level lineage artifacts, explain
  how a target column is derived step by step, find which tasks/columns depend on a table
  or column (impact analysis), and generate human-readable mapping.md documents. Use this
  skill whenever the user mentions 血缘 / lineage / 字段来源 / 加工步骤 / 影响分析 /
  mapping 文档 / 字段映射 / 任务画像 / 语义描述 / 表语义 / 字段含义 / 实体关系 / 本体 / 表关系 /
  ER 图 / 验收 / 问题集 / 判分 / 加表 / 看待办 / 待确认问题 / 缺口, asks "这个字段怎么算出来的", "这个任务在做什么", "谁依赖这张表",
  "这个 SQL 读了哪些表", "这批任务里的表是什么关系", or wants to analyze,
  document, or audit warehouse SQL transformations — even if they do not name the
  scope-lineage tool. Data questions against an ontology catalog (问数、取数 SQL、问表、问字段)
  are the scope-lineage-ask skill.
---

# Scope Lineage

Turn Spark/Hive SQL into evidence-backed answers about field-level lineage. The
`scope-lineage` CLI does the parsing; this skill's job is to wire its inputs correctly,
extract answers from its artifacts efficiently, and keep the answers honest.

Relative paths in this file (`scripts/query.py`, `references/...`) resolve against THIS
file's own directory — if you are reading it from a clone at some other location, prefix
them with that directory; the working project you are answering questions about does not
need to contain these files.

## Entry: route the request first

This skill is the data agent's one entry in Claude Code (for the catalog owner). It adds no capability: read the
request, pick ONE branch below, start the reply with one line naming it, e.g. `分流：问数 → scope-lineage-ask`, `分流：建设 → scope-lineage-ontology（next_step.py）`, `分流：看待办 → catalog pending list`,
then follow that branch's procedure. Requests about lineage itself (字段来源、影响分析、mapping) skip this and use the
table under "Workflows by question type".

| Branch | The person wants | Hand to |
| --- | --- | --- |
| **问数** | a number or SQL from the catalog (问数、取数、统计某个数), what a table / column / concept means (问表、问字段), or a SQL reviewed or explained against the catalog the `scope-lineage-ask` skill (`../scope-lineage-ask/SKILL.md`): its walk, including the multi-turn rules (one sub-agent per question, the brief) |
| **建设** | 加表、建本体、重跑某一步、接着上次的运行往下跑、扩展目录 | the `scope-lineage-ontology` skill: run its progress script (`next_step.py`) on the run directory and do the step it prints |
| **看待办** | 看待办、待确认问题、缺口、负责人要回答什么 | `scope-lineage catalog pending list <P> --ontology <O> --semantics <S>`; if the service is running (`scope-lineage-service http`, default `http://127.0.0.1:8765`), also `GET /api/questions?status=open` for the table-semantics open questions; summarise for the owner: top items by hits, which already have a catalog object or a reply |
| **不清楚** | none of the above is clear, or two fit equally | ask one short question and nothing else: 「你是要问数（查一个数或问表/字段）、加表建本体，还是看待办？」 |

Rules that hold on every branch: a question never changes the ontology or table semantics (问数 only reads; changes go
through the 建设 branch); a gap is recorded with `pending add` only after the asker agrees; 看待办 only reads and reports
-- replies are the owner's, written with `catalog pending reply` when the owner says so.

## Start here: task JSON + table schema → business semantics and ontology

If you are handed a directory of task JSON and a table-schema directory and asked for task
semantics, table semantics or a business ontology, do not improvise from the workflows below:
**use the `scope-lineage-ontology` skill** (`../scope-lineage-ontology/SKILL.md` in this
repository). That skill holds the S0–S13 procedure itself -- its runbook, step files,
templates, prompts and scripts -- and runs it as a loop driven by its progress script, with
independent write / review / fix sub-agents and the S10g omission check. `scope-lineage ontology` alone gives key-fold candidates, never the business ontology.

## Three rules that make answers trustworthy

1. **Never load a whole lineage.json into context.** Lineage artifacts can be large.
   Always extract with `scripts/query.py` (or an equally targeted read). Full-file reads
   waste the context and bury the answer.
2. **Uncertainty travels with the answer.** Every artifact marks what it could NOT
   prove: `trace_complete: false`, `lineage_fact_gaps`, `AMBIGUOUS` sources, warnings.
   When these are present, say so and say why ("the trace stops at X because the schema
   for Y is missing") — presenting a partial trace as complete defeats the tool's whole
   purpose, which is that its answers can be trusted.
3. **Metadata wiring decides answer quality.** Parsing without schema/DDL metadata
   silently degrades (`SELECT *` stays unexpanded, projections bind to wrong columns).
   Read `references/metadata-inputs.md` before any parse of real tasks, and check for a
   local defaults file (below).

## Setup check (first use in a session)

```bash
scope-lineage --version 2>/dev/null \
  || python3 -c "import importlib.metadata as m; print(m.version('scope-lineage'))"
```

The minimum version depends on the workflow (`--version` itself exists from 0.2.1; the
fallback covers 0.2.0):

| Workflow | Needs |
| --- | --- |
| parse, derivation chain, impact, cross-task trace, render | >= 0.2.0 |
| describe, `tables`, `glossary`, `ontology` (key-fold candidates) | >= 0.3.0 |
| concept-level impact (`concept-impact`, key-fold `ontology-json/2` only), `catalog build` / `query` / `render` / `validate`, table semantics (`semantic *`), `catalog digest` / `merge`, acceptance (`questions *`) | >= 0.5.0 |
| confirmed answers in material packets (`semantic packet --glossary` / `--metadata-patch`) | >= 0.6.0 |
| code-set lookups in a catalog (a code set's `lookup`, a binding's `code_sets`, `code_sets_by`, `holds`, `lang`) | >= 0.7.0 (0.6.0 rejects them as schema errors) |
| lookup facts in the drafting digest (`catalog digest --lineage` / `--schema`) | >= 0.7.0 (0.6.0 rejects the flags) |
| the table-semantics loop this skill describes (`semantic fixed`, `semantic validate --only`, `table-semantics-status/2`, prompts `@8` / `@8` / `@5`) | >= 0.7.0 |
| prompts `@9` / `@9` / `@6` (they read the 0.8.0 packet's new facts) | >= 0.8.0 |
| prompts `@10` / `@10` / `@7` (a rewrite's corrections list, the validity-window sentence the 0.9.0 validator accepts, a fix log the next rewrite reads) | >= 0.9.0 |
| prompts `@11` / `@10` / `@8` (a snapshot partition read conditionally when the material says the source deletes old rows; a fix keeps `sources` / `confidence` in step with reworded items) | >= 0.9.0 |
| prompts `@12` / `@11` / `@8` (the packet's `join_condition` / 未读 labels and five new governance leads; review severity anchors), a catalog with `metrics`, constraint `rules` / `predicate`, attribute `additivity`, binding `time_role` | >= 0.11.0 |
| filters that bind a bare `WHERE` column to its source when a SELECT alias shares its name (0.11.0 and older rewrote it into the alias expression) | >= 0.11.1 |
| row conditions on constant columns closed rather than gaps, GROUP BY keys bound to source columns first, unbound `${…}` table names reported as `input_incomplete`, check 9's date-filter shapes (`period` / `snapshot_pick` / `cutoff`), and a runbook that runs from a pip install (`SKILL` / `SCHEMAS`) | >= 0.11.2 |
| writing SQL from the catalog (`catalog search` / `context` / `check-sql` / `pending`, the walk in the `scope-lineage-ask` skill) | the release after 0.13.0 (0.13.0 has none of the four) |
| a task JSON's scheduling template and parameter list (`meta.task_sql` / `meta.task_parameters`, `parse --instance-sql`), the packet's 调度参数 line and the `parameter_equality` date-filter shape, prompts `@13` / `@12` / `@8` | 0.16.0 (0.15.0 reads `meta.sql` only; the prompts still work on its packets) |
| the owner's confirmations held by validation and replayed after every write (`semantic facts`, `confirm --require-asked`), observations from platform queries (`summary.row.observed`, `observed_values`, `input:`), `semantic probes check` and step S9b, the digest's answered questions, prompts `@16` / `@14` / `@9` | 0.17.0 (0.16.0 validates without the confirmations files and knows no observations) |
| a confirmation's `evidence` (the platform query it rests on) and drafting observations from pasted platform results (`semantics.probe_results`) | 0.18.0 (0.17.0 refuses an entry that carries `evidence`) |
| `catalog query readers`, `context`'s 上游 / 同源 sections and `--focus` keeping how a table is read, `check-sql --semantics` (`partition_value_format`, `placeholder_value_compared`), the pack's drafted-additivity mark, partition value format and shared-attribute notes | 0.19.0 (0.18.0 has none of these and refuses `check-sql --semantics`: drop the flag there) |
| `catalog query` answering ids without their prefix or a column name (`resolved`, `nearest`), `context` taking bare and `column x` spellings and showing a column's same-source usage (`same_source`), code sets' stored values in `catalog search` | 0.20.0 (0.19.0 answers 无匹配 to those spellings and shows no same-source usage) |
| an event with no event-detail table listing its core and extension tables under 「记录在」 (concept page, `catalog query concept`), prompt `table-semantics-prompt@17` | 0.21.0 (0.20.0 lists nothing there; the prompt itself needs no newer core) |
| an entity with no core or extension table listing its summary and identifier-map tables under 「数据在哪」, each marked (`note` on the overview's `data` items) | 0.24.0 (0.23.0 lists nothing there) |
| an entity whose only own tables are state-history tables listing them under 「数据在哪」 (marked 「状态历史表」); `row_filter` on lineage source refs read under a pinning JOIN, and constant rows from `INLINE` / `STACK` | 0.25.0 (0.24.0 lists nothing there and traces such reads to every row, or to none for `INLINE` / `STACK`) |
| `semantic packet` packing a table tasks only read (`"kind": "source"`), or one no task reads from its metadata alone; `table-semantics/1` documents with `"kind": "source"` | 0.26.0 (0.25.0 refuses such a table and such a document) |
| `catalog search --concept <id>` (search scoped to concepts), `catalog pending add --gap-type term` (`gap_type`), `check-sql` naming the question's items the SQL left out | 0.27.0 (0.26.0 rejects `--concept` and `--gap-type`) |
| the packet's FULL OUTER JOIN branches (`outer_branches`), metadata comment and intermediate-write labels (`comment`, `write_layer`), filters above a row-selecting layer (`after_row_selection_fields`, `columns_after_row_selection`), session relations read through to their tables (`session_scoped`, `session_unresolved`), the `row_expansion` logic block, `union_segments`; `catalog validate`'s `relation_cardinality_reversed`, `fk_without_relation`, `duplicate_attribute_name` | 0.28.0 (0.27.0 lists a CACHE TABLE or temporary view as an upstream table and has none of these keys) |
| `catalog probes generate` / `record` / `drop-stale` and `observations.json` (`catalog-probes/1`, `catalog-observations`, ontology `observations`, the `observed_*` / `observation_stale` warnings), `tables --schema`, the packet's `partition_basis: "no_table"` | 0.30.0 (0.29.0 has no `catalog probes`, rejects `tables --schema` and never writes `no_table`) |
| `catalog probes` kinds `overlap` / `lookup` / `agreement` and `per`-scoped checks (`--attribute-category`), recorded checks in pages and `catalog context` (`observed`), the profile's `scope_fields[].generated` / `renamed_from`, filters on a UNION's column followed into each branch | 0.31.0 (0.30.0 refuses those kinds in `observations.json`, shows no checks and writes neither key) |
| platform table details and code dictionaries: `semantic packet --table-profiles` (packet section 7, `profile_values_digest`), `glossary --dictionary`, `catalog build` / `validate` / `digest --table-profiles` (`platform_joins`, `basis`, `key_uniqueness`, `measured`, `profile-digest`, `relation_cardinality_measured`, `grain_not_unique_measured`, `code_value_form_mismatch`), the context pack's measured values and sensitivity level | 0.32.0 (0.31.0 rejects `--table-profiles` and `--dictionary`) |
| Hive scripts: `USE db` qualifying later unqualified tables (temporary views and cached relations excepted), `SET var = value` substituted into `${var}` (`hive_variables_substituted`), `ADD JAR` / `CREATE FUNCTION` / `MSCK` / `ANALYZE` / `ADD PARTITION` ignored, `DROP PARTITION` a `row_mutation`, a `${…}` scheduler expression in a table name kept whole and in its case, two-argument `last_value` / `first_value` (`hive_window_arguments_normalized_for_parse`) | 0.33.0 (0.32.0 reports these statements unsupported or leaves the names unqualified) |
| `catalog changes preview` / `apply` / `undo` / `log` / `replay`, `catalog query value`, `reports/`, `inner_snapshot`, `value_kind`, `free_text`, `variant_of` and `replaced_by` in a catalog, `refresh.inner_snapshot` in a document, the packet's `reader_filters` and unit evidence, `semantic status` `leads_unread`, the `check-sql` findings on reports, copies in one partition and free text, every write to a temporary table marked `is_session_scoped_relation` | 0.34.0 (0.33.0 has none of these and refuses a catalog or document that has the new fields) |
| `catalog build --glossary` (`value_meanings`), cut value lists kept with `complete: false` and `coverage`, `glossary --dictionary` binding `by_meaning` / `by_pieces`, `dimension_same_name`, the profile's `dimension.other_meanings` / `dimension.filter`, `numbers_unclear` and stored values found by their words in `catalog search`, a worded value as its own meaning in `semantic validate` | 0.35.0 (0.34.0 rejects `--glossary` on `catalog build` and refuses a profile that has the new dimension fields; it reads the new ontology without this output) |
| `catalog build --table-profiles` writing `profile-digest.json` beside the ontology, `table_joins`, `outside_joins`, the basis `platform_outside`, join counts in the context pack, `join_differs_from_platform` in `check-sql` | 0.36.0 (0.35.0 refuses an ontology that has the new evidence) |

When unsure which workflows the session will need, require >= 0.11.2 (the runbook's S0, in
`scope-lineage-ontology`). A table-semantics run directory made with an older release: rebuild its packets; every document whose packet changed
is then `packet_stale` and is rewritten whole (runbook S3 and S4). Since 0.13.0 the runbook, its
templates and scripts live in `../scope-lineage-ontology/`, not in this skill; a run started with
0.12.x resumes after the one-line `env.sh` edit its step file 00-before.md (section 0.1) gives.
Not installed → `pipx install 'scope-lineage[catalog]'` (or `pip install 'scope-lineage[catalog]'`):
the `catalog` extra brings PyYAML, which `catalog` and the acceptance commands (`questions`) need to
read `.yaml` / `.yml` files; when every catalog, question set and grades file is JSON, plain
`scope-lineage` is enough. Too old → upgrade in place. This check is not optional: a stale install silently produces the
removed pre-0.2.0 per-statement format, every downstream step here then misbehaves, and
the artifacts look superficially fine. (`scripts/query.py` detects such artifacts and
says so, but by then the parse has already been wasted.)

**Local defaults**: if `~/.scope-lineage/defaults.json` exists, use its values as the
default metadata flags — it holds the team's private metadata paths, which never appear
in this skill. Format:

```json
{"schema": "<path>", "schema_fallback": ["<path>"], "target_ddl_metadata": "<path>",
 "catalog_prefixes": "<comma,separated>"}
```

If it does not exist and the user is parsing real tasks, ask where their schema and
target-DDL metadata live rather than parsing bare (see rule 3).

## Workflows by question type

Each workflow is one file under `workflows/`. Find the row that matches the question, read that one file, and follow it.
Paths inside those files (`scripts/...`, `references/...`) are relative to this skill directory, like the paths here.
A workflow that names another by its quoted heading means the file with that heading in the table.

| When the question is | Read | Heading in that file |
| --- | --- | --- |
| 解析一个 SQL 或任务的血缘 | [`workflows/parse.md`](workflows/parse.md) | "解析这个 SQL / 任务的血缘" — parse |
| 某个字段是怎么加工出来的 | [`workflows/chain.md`](workflows/chain.md) | "字段 X 是怎么加工出来的" — derivation chain |
| 谁依赖某张表或某一列 | [`workflows/impact.md`](workflows/impact.md) | "谁依赖表 T / 列 C" — impact analysis |
| 跨任务追溯上下游 N 层 | [`workflows/trace.md`](workflows/trace.md) | "跨任务追溯上下游 N 层" — cross-task trace |
| 生成 mapping 文档 | [`workflows/render.md`](workflows/render.md) | "生成 mapping 文档" — render |
| 这个任务在做什么；生成任务语义骨架、业务画像、术语与值域确认 | [`workflows/describe.md`](workflows/describe.md) | "这个任务在做什么 / 生成业务画像" — describe |
| 要业务本体（概念、关系、事件）时先看：该走哪条路 | [`workflows/business-ontology.md`](workflows/business-ontology.md) | "整理这批任务的实体关系 / 本体 / 这批表对应哪些业务概念" — business ontology: where to start |
| 键折叠候选（旧 `ontology` 命令）：结构扫描、概念层评审 | [`workflows/key-fold.md`](workflows/key-fold.md) | 键折叠候选（旧 ontology）— key-fold candidates |
| 某个概念改了会影响谁 | [`workflows/concept-impact.md`](workflows/concept-impact.md) | "这个概念改了会影响谁" — concept-level impact |
| 一张表是什么意思；给一批表写表语义 | [`workflows/table-semantics.md`](workflows/table-semantics.md) | "这张表是什么意思 / 给这批表写表语义" — table semantics |
| 从表语义起草本体目录 | [`workflows/catalog-drafting.md`](workflows/catalog-drafting.md) | "从表语义起草本体目录" — drafting procedure (digest → fragments → merge) |
| 页面能不能用；给页面打分 | [`workflows/acceptance.md`](workflows/acceptance.md) | "这些页面能不能用 / 给页面打分" — 验收 |
| 结果可信吗；血缘为什么断了 | [`workflows/diagnostics.md`](workflows/diagnostics.md) | "这个结果可信吗 / 为什么断了" — diagnostics |

## Reference files

- `references/artifact-guide.md` — the artifact's structure: which JSON path answers
  which question. Read when you need something query.py does not surface.
- `references/metadata-inputs.md` — the three metadata flags, what each one feeds, and
  the silent degradation when one is missing. Read before parsing real tasks.
- `references/diagnostics.md` — every warning/gap type, its meaning, and honest
  phrasing for reporting it. Read when artifacts show warnings or gaps.
- `references/semantic-profile-prompt.md` — how to turn a `describe` skeleton into a
  `business_profile.md` plus its `business_profile.check.md`: the three-piece delivery (task
  semantic card / field dictionary / open-questions list) plus the A/B/C appendix capped at
  1/3 of the body, the `[推断]` `[待确认]` marking rule, the structural-word-to-plain-language
  table, the length budget per piece, and the self-consistency pass. Read when the user asks
  what a task does in business terms, not just where a field comes from.
- `references/business-profile-template.md` — the blank skeleton of those three pieces and
  the A/B/C appendix, with `{…}` placeholders. Fill it rather than inventing a layout.
- `references/business-profile-check-template.md` — the blank skeleton of
  `business_profile.check.md`: input file verification, source tags and evidence, inferred
  items, the self-consistency result and the generation self-check. Written beside the
  profile, never merged into it.
- `references/glossary-review-prompt.md` — how to work the 取值含义待填模板: the three
  kinds of evidence that let an Agent answer a value itself (the column's own comment
  enumerates it, a CASE in the corpus labels it 1:1, a human confirmed the same value on
  the same column name elsewhere), the two that look like evidence and are not (a comment
  mention, a shared bucket label), the per-column conflict check, each answer written back
  with a mandatory `basis`, and how to turn the rest into at most 8 questions a business
  owner can answer — one of which may bind a whole code table by listing every key. Read when the user asks
  what a corpus's codes mean, or before filling in a generated template.
- `references/ontology-review-prompt.md` — how to turn the key-fold candidates' 待人工判定
  items into a question list a business owner can answer in five minutes, and how the
  answers are filed back into `ontology.overrides.json`. Read when the user asks about the
  keys and join cardinalities of a batch of tasks (for the business ontology, see the
  catalog references below).
- `references/concept-review-prompt.md` — the concept layer's own review round: the fixed
  order (the provisional concepts first, then kind → name → merges → splits → roles), the
  six kinds of evidence that let an Agent answer one itself, the five kinds worth a
  business owner's time, and how the answers are filed back into
  `concepts.overrides.json`. Read when the user wants the key-fold concepts reviewed; which
  business concepts a corpus is about is answered by the catalog, not by this round.
- `../scope-lineage-ask/` — answering data questions from an ontology catalog (问数: the SQL for a number,
  what a table / column / concept means, a SQL checked against the catalog). Its walk and the "what is X"
  reference moved out of this skill. Start from its `SKILL.md`.
- `../scope-lineage-ontology/` — the table-semantics → ontology-catalog procedure (0.13.0 moved it
  out of this skill): the runbook and its step files, the sub-agent templates T1–T10, the table
  semantics write / review / fix prompts, the catalog fragment prompt and its examples, the
  acceptance answer / grade prompts, and the scripts `init_run.py`, `runlib.sh`, `fill.py`,
  `next_step.py`, `catalog_check.py`, `make_corrections.py`. Start from its `SKILL.md`.
- `../../docs/en/workflow.md` (`../../docs/zh-CN/workflow.md` for the Chinese version) — the
  end-to-end order of everything above: what `parse` / `tables` / `glossary` / `describe` /
  `ontology` (key-fold candidates) / `semantic` / `catalog` need from each other, a runnable five-minute pass over `examples/`, where each of
  the three review workflows fits, and how confirmed answers flow back through
  `glossary.overrides.json` / `ontology.overrides.json` / `metadata-patch.json`. Read when the
  user asks how the whole thing is used, or when you are unsure which command comes next.
- `scripts/confirmations.py` — the write-back half: reads the answered 待确认清单 out of a
  `business_profile.md` and merges it into `glossary.overrides.json` /
  `metadata-patch.json`. Run it after the business owner answers, then re-run `glossary`
  and `describe` with those two files.
