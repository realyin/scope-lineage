[中文](../zh-CN/mapping-doc.md) | English

# The `mapping.md` field mapping document (mapping-md/1)

`scope-lineage render` turns a `lineage.json` (plus the `diagnostics.json` beside it) into
`mapping.md`, a field mapping document readable by both humans and machines.

> The rendered document itself is written in Chinese — its section titles and line labels are
> fixed Chinese strings, and they are part of the format. This page quotes them verbatim where the
> grammar depends on them.

## Positioning: a derived view, not a contract

- mapping.md is a **derived view** of the versioned contract: every fact in it comes from
  `lineage.json` / `diagnostics.json`, and the document carries no "orphan facts" from outside
  the contract.
- **The facts themselves always live in `lineage.json`.** Long-lived machine integrations should
  consume the JSON contracts directly; mapping.md targets reading, retrieval chunking (RAG
  chunks), and lightweight parsing.
- Stability tiers:
  1. the contract ids the document references (`mapping_chain_id`, `chain_id`, `logic_block_id`,
     scope_id) are as stable as `lineage.json` itself and can be used as join keys back into the
     JSON;
  2. the line grammar is only guaranteed stable within one `doc_format` major version (currently
     `mapping-md/1`); a line-grammar change increments that version number;
  3. section wording and layout may be adjusted without incrementing the version number, so
     machines must not depend on any text shape not listed in the "Line grammar" section below.

## Usage

```bash
# One statement: mapping.md is written next to lineage.json
scope-lineage render --lineage /path/to/task/lineage.json

# A corpus directory: lineage.json is found recursively; --out mirrors the input tree
scope-lineage render --lineage /path/to/corpus --out /path/to/docs

# Only one field's transformation steps; only some sections; add fully expanded expressions
scope-lineage render --lineage lineage.json \
  --field paid_amount --sections overview,steps --expanded
```

Python API (consumes contract document dicts, the same code path as file rendering):

```python
from scope_lineage import render_mapping_markdown

markdown = render_mapping_markdown(lineage_document, diagnostics_document)
```

- Both contract shapes are accepted: a **statement document** (`schema_version: "1.0"`) and a
  **task document** (`schema_version: "2.0"` with `artifact_kind: "task_lineage"`). For a task
  document the renderer emits one `## <statement_id>` section per write statement, in
  `statement_sequence` order, each holding that statement's complete mapping document; entries no
  `statement_sequence` row points at are rendered after the ordered ones. Any other version is
  skipped and counted in directory mode (`skipped_unknown_version=N` in the run summary) and
  raises an error in single-file mode.
- A document that cannot be read costs only itself: when a `lineage.json` or its sibling
  `diagnostics.json` is not valid JSON, or its top level is not an object, directory mode writes
  one line per file to stderr, counts it as `skipped_unreadable=N` in the run summary, and renders
  the rest of the tree; single-file mode prints one line and exits 2, the code `--lineage <missing
  path>` already answers with.
- When there is no `diagnostics.json` in the same directory, rendering proceeds as usual, but
  section 9 states "无 diagnostics 文档" ("no diagnostics document") explicitly rather than staying
  silent.

## Document structure mapped to lineage.json fields

| Section | `--sections` name | Content | Fact source |
| --- | --- | --- | --- |
| 1. 概览 (Overview) | overview | Task, target table, statement kind, partitioning, parse status, target-binding summary | Top-level fields, `target_field_binding`; a statement with no binding to make is written as 「不适用（…）」 from its `reason`, a missing-metadata case gets its reason in Chinese from `target_binding_absent_reason`, and only `target_table_not_found` (the one case that risks landing in the wrong column) is marked ⚠ |
| 2. 来源表 (Source tables) | sources | Physical source tables: table column count (full schema width), used column count (what this task actually references; row-set dependencies such as `COUNT(*)` do not count), metadata completeness; after the table, the predicates applied to each table's columns (WHERE conjuncts and non-key JOIN ON predicates), grouped by table | `source_tables`, `related_metadata.input_tables`, `logic_blocks[].filter_predicate_detail.conjuncts[]`, `join_relation_detail.condition_filters[]` |
| 3. 来源表关系 (Source-table relations) | relations | An overview of physical-table relations + UNION merging (scope-level join details are in section 6) | `logic_blocks[].join_relation_detail`, `union_branch_alignment` |
| 4. 字段映射总表 (Field mapping table) | mapping | One row per target field, end to end (the "generated source" column appears only when there are constant fields) | `end_to_end_lineage[]` |
| 5. 加工步骤明细 (Transformation steps) | steps | The step-by-step chain per field | `field_mapping_chains[].ordered_steps[]` |
| 6. 加工逻辑汇总 (Logic summary) | logic | What each scope does: summary, filter conditions, that scope's join details | `scope_profile.steps[]` + `logic_blocks[].join_relation_detail` |
| 7. scope 结构图 (Scope graph) | graph | A mermaid data-flow diagram | `scope_graph` |
| 8. 任务依赖 (Task dependencies) | deps | The declared upstream and downstream tasks; when any are declared, the section opens with a fixed note stating they are scheduler declarations, not lineage evidence (actual table reads are in section 2, field consumption in section 4) | `task_dependencies` |
| 9. 不确定性与缺口 (Uncertainty and gaps) | gaps | Only what affects lineage conclusions: incompletely traced fields, fact gaps, a warning-count pointer | `end_to_end_lineage[].trace_complete`, `diagnostics.json` |

Section numbering is fixed (filtering with `--sections` does not renumber), so sections can be
cited.

## Line grammar (mapping-md/1)

Machine readability comes from the document's own stable grammar, not from a second JSON.

### Front matter

The document head is a **flat** YAML front matter block: one `key: value` per line, where the
value is always a JSON scalar (directly `json.loads`-able). It contains no timestamp and no
renderer version, so rendering the same input is byte-identical. The keys are fixed:

```yaml
---
doc_format: "mapping-md/1"
schema_version: "1.0"
task_name: "..."
target_table: "..."
stmt_kind: "..."
lineage_digest: "..."
---
```

`lineage_digest` is a 16-hex-character content digest of the source lineage document
(key-sorted compact JSON, SHA-256 prefix) — the back-link anchor. It is a pure function of the
document content, so byte-determinism holds: same `lineage.json` → same digest; a different
snapshot → a different digest. Recompute it with
`scope_lineage.render.mapping_markdown.lineage_document_digest` to confirm which `lineage.json` a
mapping document was rendered from.

`task_name` takes its value from the top-level `task_id` key of `lineage.json` — that contract key
actually carries a name-based statement identifier (batch/multi-statement inputs derive suffixes
such as `_1`), not the scheduler's numeric task_id, so the document labels it by what it really
means.

### Step lines

One line per transformation step in section 5, with this grammar (a Python regex, sharing its
source with `scope_lineage.render.mapping_markdown.STEP_LINE_PATTERN`):

```
^- 步骤 (?P<no>\d+)/(?P<total>\d+)：
  (?P<inputs>`[^`]*`(?:、`[^`]*`)*) → (?P<output>`[^`]*`)；
  (?P<step_type>[a-z_]+)(?:；粒度=(?P<grain>[a-z_]+))?；表达式：(?P<expression>.*)$
```

(It is really one line; the line breaks here are only for layout.)

- Every input/output field id sits in its own single-backtick code span, joined with `、`; extract
  field ids from a span with `FIELD_ID_SPAN_PATTERN` (`` `([^`]*)` ``).
- The content after the `表达式：` ("expression:") label is **taken greedily to end of line** and
  is wrapped in a code span (a longer backtick fence is used when the expression contains
  backticks, i.e. the standard markdown rule). So `；`, `→`, and `|` inside a SQL literal cannot
  break the grammar.
- Real newlines inside rendered values are always normalized to the literal `\n`, keeping "one
  fact per line".
- `粒度=` ("grain=") appears on **every** step line with one of three values: `changed` (an
  aggregation changed the row grain), `preserved` (the step provably kept the grain — plain
  projections, window functions, CASE), or `unknown` (the expression could not be classified, or
  the contract carries no `grain_effect` for the step). A provably unchanged grain and an unknown
  one are different facts, and the document keeps them distinguishable.
- The expression prefers the contract's `display_expression` (FROM aliases already resolved to real
  table names), falling back to the verbatim `expression_sql` when it is unavailable.

### Evidence lines and relation lines

- Each field subsection ends with an evidence line:
  `- 证据：mapping_chain_id=<id>；chain=<chain_id>`.
- Section 3 answers "how are the **physical tables** related": join keys are pushed through to
  physical fields and then aggregated by (left table, right table), with key columns shown as short
  field names (the table names are already in the row's first two columns); when the same pattern
  repeats across several scopes it is merged into one row counting "N 处" ("N occurrences");
  CTE-to-CTE joins and joins whose key push-through yields nothing new **do not enter this
  section** (they are plumbing between intermediate results, and the details are in section 6);
  when an equality key between two physical tables cannot be split out, a `⚠ 未拆分` ("not split")
  row is kept. UNION merge relations are in the same section.
- After the section 2 table comes the answer to "**what was table A filtered on**": the contract's
  own AND-split predicates (WHERE conjuncts and the non-key `condition_filters` of JOIN ON),
  grouped by physical table, one line each:
  `  - <expression code span>（<WHERE|JOIN ON> @ <occurrences>[；跨表 <other tables>][；经 <scope>.<column> 直传][；另涉及 <scope>.<column>]）`.
  Entries with the same table, predicate and notes are merged across scopes into one line (the
  same condition repeated in every UNION branch is one fact): up to three occurrences are all
  listed (`@ a、b、c`), more collapse to `@ <first scope> 等 N 处` ("and N places in total").
  A column of an intermediate result is followed to a physical table only through a **DIRECT
  single-source pass-through** (annotated `经 … 直传`, "via … pass-through"). In a WHERE condition a
  UNION [ALL] column is followed branch by branch under the same rule: a branch that hands a
  physical column up unchanged files the condition under that table (`经 … 直传（UNION 分支）`,
  "via … pass-through, UNION branch"; different branch tables of one UNION read through one alias are not `跨表` to each
  other -- a row comes from one branch, even when the condition reads two of the UNION's
  columns; one UNION read through two aliases (a self-join, `u a JOIN u b … a.dt > b.dt`) is,
  as the two rows may come from different branches -- while a table reached other than through that UNION is, even a branch table; a UNION column in a
  JOIN ON condition is not followed, as before), and a branch that
  does not adds `另涉及 <scope>.<column>`; a LIMIT / OFFSET on the UNION itself is a row-selecting
  layer, INTERSECT / EXCEPT are not followed (nested in a UNION or not), and neither is a UNION
  with a LIMIT / OFFSET on a UNION nested in it (the contract's `filter_predicate_detail` judgment).
  Window, aggregate and expression columns are never guessed — such predicates are listed separately under
  `- 其他过滤（作用于中间结果列，未直传到物理表）：` ("other filters, on intermediate-result
  columns"). A WHERE or JOIN ON condition whose pass-through crosses a layer that selects rows by
  other rows (a window function, QUALIFY included, LIMIT, OFFSET, TABLESAMPLE, or a layer with no
  readable SQL; the same judgment as the contract's `after_row_selection_fields`) is not attributed to
  the table either: it is listed under 其他过滤 with `<scope>.<column>（在选行层之后，列出自 <table>，不是该表上的过滤）`
  ("after a row-selecting layer, comes from <table>, not that table's filter"), for a condition above
  that layer chooses among the rows the layer already chose, not among the table's. Column references inside a subquery belong to the subquery's own WHERE (`a.id IN
  (SELECT id FROM b …)` filters a, not b); a predicate touching several physical tables is listed
  under each of them with a `跨表` ("cross-table") note; HAVING filters groups rather than table
  rows and stays in section 6; a table with no predicate reads `- <table>：无直接过滤条件`, and a
  statement with none at all has the single line `- 过滤条件：无（…）`.
- Scope-level join details hang **under the corresponding scope name in section 6**, starting with
  `- <JOIN 类型> JOIN：\`左\` ⋈ \`右\`（@ <scope_id>；logic_block_id=<id>）`; left and right are the
  objects actually joined in the SQL (physical tables or CTE/subquery scopes), with no forced
  push-through — pushing through when two CTEs from the same origin are joined degenerates into a
  meaningless self-equality pair. When scope_profile folds a union branch away, its join details
  fall back to the parent union scope's subsection (the inline `@ <scope_id>` keeps the real
  attribution); when neither is present they land in a catch-all "其他连接" ("other joins")
  subsection, so no join fact is ever lost. A join that reads the statement's own target table
  carries one extra line: `- 目标表自引用：分区偏移 N 天（…）` when the day offset is provable
  from literal partition dates, or `- 目标表自引用：分区偏移未证实（无可比字面日期）` when it
  is not (from `join_relation_detail.target_self_reference`).
- The equality-key line prefers the short scope-level form (a column with the same name on both
  sides is abbreviated to a single column name; different names use `alias.column = alias.column`);
  physical push-through is appended as `（物理：表.字段 = 表.字段）` ("physical: …") only when it
  adds information (the physical fields differ on the two sides).
- The verbatim ON text is kept only when equality keys **could not be split out** (self-joins,
  `ON TRUE`, and the like, marked ⚠); when the split succeeds, keys plus extra conditions cover the
  ON completely and the original text can be looked up in `lineage.json`.
- Cells of the relation overview table **never hold arbitrary expressions**; a `|` inside a cell is
  escaped as `\|`.

### warnings.md (warnings-md/1)

**Advisory parse warnings do not go into mapping.md** — they describe the parsing process, do not
change proven facts, and mixed into the mapping document they would drown out what actually affects
the conclusions. A statement with warnings gets an extra `warnings.md` in the same directory:

- front matter: `doc_format: "warnings-md/1"`, `schema_version`, `task_id`, `target_table`;
- grouped by warning type, each group titled `## <type>（N 条）`, the first line of a group being a
  one-sentence Chinese gloss of that type (known types come from a built-in glossary; unknown types
  show only the type name), and each entry rendered as `- @ <scope>：` plus the verbatim message in
  a code span;
- when there are no warnings at all, the file is not generated.

Section 9 of mapping.md keeps a one-line pointer that counts the warnings **per type**, sorted by
count descending and then type name (`- 解析警告：N 条（<type> n、<type2> n2；语义提示见同目录
warnings.md）`) — warning types differ in how much they matter to the reader (a
`filter_in_join_on_clause` is not a `magic_number`), so the pointer no longer flattens them into
one undifferentiated "advisory" total. Otherwise the section keeps only what affects lineage
conclusions: incompletely traced fields and `lineage_fact_gaps`.

A gap is one line, in the section of the statement it belongs to. A task-level `diagnostics.json`
records a statement's gap twice (at the top level with its `statement_id`, and under
`statement_diagnostics.<statement_id>`); rendering merges the two. A top-level gap that names no
statement is listed in every statement's section.

### Uncertainty markers

The `⚠` prefix is used consistently, and a guess is never rendered as a fact:

- section 4, status column: `⚠ trace_incomplete`;
- section 5, chain level: `- ⚠ trace_status=<status>: <reason>`;
- section 3, self-joins and similar: the join-key column reads `⚠ 未拆分` ("not split"), and the
  condition in the details uses the neutral label "连接条件（未拆分）" ("join condition (not
  split)") — equality keys and filter conditions are not distinguished there, and it must not be
  read as "a non-equality extra condition";
- section 9: no diagnostics document, and the list of incompletely traced fields.
- the `AMBIGUOUS` sentinel (an unqualified column several sources could equally supply;
  candidates live in `lineage.json` `end_to_end_lineage[].ambiguities`): section 5 step and
  source-field lines keep the raw contract id `AMBIGUOUS.<column>` (line-grammar stability
  first), and the same subsection always carries `- ⚠ trace_status=incomplete` with an
  `ambiguous_unqualified:<column>` reason; section 6 renders it in the input list as
  `AMBIGUOUS（⚠ 裸列多源歧义）` ("unqualified multi-source ambiguity"); section 7 styles the
  node with an amber background (classDef ambiguous), uses the same label, and the legend
  gains `黄底=未定来源（裸列歧义）` ("amber = undetermined source").

### Chunk self-containment

Each field gets one `###` subsection whose title carries the full identity (dispatched
in this precedence order: directory write > unbound > merge branch > normal):

- a normal write: `### 字段 <target table>.<field>`;
- a MERGE field with the same name in several branches:
  `### 字段 <target table>.<field>（merge:<branch> 分支 <index>）`;
- a directory write (`target_table` carrying the `directory:` prefix):
  `### 字段 <field>（写入目录 <path>）`, without inventing a pseudo table name;
- an unbound target column (the chain's `final_output_fields` is empty — the output
  name is not a reliable target column name and no target metadata bound it): a
  generated placeholder name (contract key `name_is_generated: true`) renders as
  `### 字段 <field>（匿名投影，未绑定目标列）` ("anonymous projection, unbound"), and
  the rest (such as a purely numeric alias) as `### 字段 <field>（未绑定目标列）`.
  Neither composes `<target table>.<field>` — the target table never declared that
  column name, so composing it would fabricate a physical field id.

After chunking on `###`, any single subsection still locates itself when retrieved alone.

## Determinism

Rendering the same pair of input documents twice is byte-identical: fields are sorted by
`target_column_ordinal` (falling back to `output_ordinal`), relations by `logic_block_id`, and graph
nodes by name. The property is locked by the golden baseline tests
(`tests/core/fixtures/lineage_contract/<case>/mapping.md`).
