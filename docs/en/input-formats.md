[中文](../zh-CN/input-formats.md) | English

# Core Input Formats

Scope Lineage Core accepts SQL content plus two kinds of optional metadata. It does not connect
to a scheduler or a metadata platform; the caller exports the files, and Core normalizes them and
parses them into versioned facts.

## How inputs change the value of the output

| Input | Required | Output it mainly affects | Result if omitted |
| --- | --- | --- | --- |
| SQL text | Yes | Every scope, logic block, table, and field lineage | Nothing can be parsed. |
| Task JSON wrapper | No | `task_id`, `task_dependencies`, batch output paths | SQL still parses, but there are no scheduler task dependencies. |
| Source-table Schema | No | `SELECT *` expansion, field binding, types/comments, `related_metadata` | Explicit columns still parse; stars may degrade and raise a warning. |
| Target-table DDL/Schema | No | `target_field_binding`, final target field names and positions | The INSERT column list or the SQL projection names are used, with no claim of authoritative positional correction. |
| Catalog-prefix configuration | No | Table identity in `target_table`, `source_tables`, and physical field sources | The fully qualified catalog table name from the SQL is preserved. |

The more complete the input, the more field facts Core can prove; but metadata never overrides SQL
facts. A Schema can state which columns a table has — it cannot stand in for the JOINs, filters,
and expressions the SQL actually uses.

Several sources can be combined in authority order:

~~~bash
scope-lineage parse \
  --input-dir exported_tasks \
  --schema rich-table-metadata \
  --schema-fallback schema_info.csv \
  --out /tmp/lineage
~~~

`--schema-fallback` is repeatable. It only fills in tables missing from the authoritative
`--schema`; when the same table has conflicting field definitions it does not silently merge them
or override the DDL order — v2 records this under
`diagnostics.json.metadata_coverage.metadata_conflicts`.

## SQL input

### One SQL file

```bash
scope-lineage parse --sql-file task.sql --out /tmp/lineage
```

The file may contain one statement or many. Only supported write statements produce artifacts,
and several write statements share one task directory: each write statement is recorded as a
`stmt:NNN` entry of `statement_lineage` inside one lineage.json.

### One task JSON

Use the current scheduler export structure:

```json
{
  "meta": {
    "task_id": "task-1002",
    "task_name": "customer_profile_daily",
    "task_type": "Spark SQL",
    "input_tables": ["ods.customer_base"],
    "output_tables": ["mart.customer_profile_snapshot"],
    "upstream_tasks": [
      {"task_id": "task-1001", "task_name": "customer_base_daily"}
    ],
    "downstream_tasks": [],
    "sql": "INSERT OVERWRITE TABLE ..."
  },
  "query_time": "2026-08-02 10:00:00",
  "data_source": "scheduler_api"
}
```

Core currently consumes:

- `meta.task_name`, falling back to `meta.task_id` and then the file name;
- `meta.sql`, the script that ran; a task without one is described under [workflows and tasks with no SQL](#workflows-and-tasks-with-no-sql);
- `meta.upstream_tasks` and `meta.downstream_tasks`, written to `lineage.json.task_dependencies`;
- `meta.task_id`, `meta.task_name`, `meta.project_name` (falling back to `meta.project_code`),
  `meta.owner`, `meta.schedule`, `meta.schedule_cycle`, `meta.description`, and `meta.expect_date`,
  written under neutral key names to `lineage.json.task_meta` (contract 2.0 top level), each value
  turned into a string, with blanks becoming `null`; `meta.upstream_tasks` and
  `meta.downstream_tasks` are additionally written into that same `task_meta` as arrays of task
  names (B4; deduplicated, order kept, an empty list publishing no key) — the same registration
  `task_dependencies` carries, which keeps the whole record.

**`meta.owner_email` is excluded by name and reaches no artifact.** It is a person's contact address,
it explains nothing about the data, and artifacts travel between systems; to reach a person, go back
to the task system. `meta` keys not listed here (such as `instance_id` or `project_dir`) are ignored
as well, so an exporter adding fields does not widen the contract with them. The full key table is in
[task-lineage-v2.md](task-lineage-v2.md).

A `.sql` input has no `meta`, so its artifact carries **no** `task_meta` key — absence means no input
supplied metadata, not that the task has no owner or schedule.

`meta.description` is the one free-text field here — a person writes it the way they write a
comment — so **by default it goes through the same contact-detail masking the SQL comments do**: an email
becomes `<email>`, a phone number `<phone>`, an ID number `<id>`, and the rest of the sentence is kept as
written. The others are identifiers, names and schedule expressions the exporter produced, and are
not rewritten. The comments loaded from `--schema` / `--target-ddl-metadata` go through the same masking
(E1), because a column comment is free text a person wrote as well. `parse --no-redact-comments` turns
masking off for the description, the metadata comments and the SQL comments alike; `parse --strip-comments`
drops the SQL comments only and leaves `task_meta` and the metadata comments alone. Masking is shape
matching and is not exhaustive — see [lineage-json.md](lineage-json.md) §18.3.

The chosen task name is also one output-directory component. It may contain spaces and Unicode,
but absolute names, `.`, `..`, NUL, `/`, and `\` are rejected instead of being interpreted as
paths. For dependency evidence, `source_file` is the input basename in single-file mode and the
POSIX-style path relative to `--input-dir` in directory mode; it never records the caller's
absolute local path.

Dependency objects are normalized into these values where possible:

| Input key | Output location | Meaning |
| --- | --- | --- |
| `task_id` | `dependency.task_id` | Scheduler task ID. |
| `task_name` | `dependency.task_name` | Task display name. |
| `project_name` | `dependency.project_name` | Optional project name. |
| `task_group` | `dependency.task_group` | Optional task group. |
| Table-name field | `dependency.dependency_table` | The table the dependency relates to; the input adapter recognizes the field name. |
| The whole input object | `dependency.raw_record` | The original record, kept for traceability; not a substitute for the normalized fields. |

Other platform fields may stay in the input but are currently not copied into Core's output. The
legacy top-level `{"task_name": "...", "sql": "..."}` format is still supported, but without
`meta` it produces no declared task dependencies.

### A task's scheduling template and parameter list

`meta.sql` is one run of the task: every scheduler parameter is already replaced, so a value the
scheduler filled in reads exactly like a constant the author wrote. A task JSON may carry two more
fields beside it:

```json
{
  "meta": {
    "task_name": "order_daily",
    "sql": "INSERT OVERWRITE TABLE mart.order_df PARTITION (dt = '20260101') SELECT id FROM ods.order_src WHERE dt = '20260101'",
    "task_sql": "INSERT OVERWRITE TABLE ${db}.order_df PARTITION (dt = '${bizdate}') SELECT id FROM ods.order_src WHERE dt = '${bizdate}'",
    "task_parameters": [
      {"name": "bizdate", "value": "<the scheduler's own expression>", "description": "the business day"},
      {"name": "db", "value": "mart"}
    ]
  }
}
```

- `meta.task_sql`: the script as the scheduler stores it, with its `${name}` parameters. When it is a
  non-empty string, `parse` reads it instead of `meta.sql`; without it (or when it is empty) nothing
  changes. `meta.sql` is still required beside it.
- `meta.task_parameters`: the parameter list, as an object `{name: definition}` or a list of
  `{"name", "value"}` items (`paramKey` / `paramValue` are accepted for the two keys), each with an
  optional `description` the user writes. A definition is kept verbatim and never interpreted (a date
  expression is the scheduler's own). It is read only when `meta.task_sql` is there.

Only a parameter the **parser** finds in a table name is bound: the template is parsed as written;
for each `${name}` in a table id whose value in the list is a plain or dotted identifier
(`^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$`, e.g. `dwd` or `cat.dwd`), the parameter is replaced on the token stream -- the same parameter in
a string literal or a comment is left alone, one inside backticks is replaced -- and the script is
parsed again. The binding is kept only when every table that held the parameter now appears under
the bound name and the syntax status got no worse; otherwise it is undone and reported as incomplete
input, as before ([diagnostics-json.md](diagnostics-json.md)); a dotted value that would leave a name of
more than three parts (`catalog.db.table`, e.g. `cat.${db}.t` with `db=a.b`) is undone there. A value that
is all digits, missing, or a reserved word (the table would drop out or the parse degrade) is not bound. Parameter names are
case-sensitive. A parameter in no table id (`'${bizdate}'` in a value, `t.${col}`,
`extract(day from ${d})`) is never touched.

Known boundary: a parameter used both in a table name and bare elsewhere (not in a string) is replaced
in both places.

With the template, `diagnostics.json`'s `warnings[]` carries one `task_template_sql_used` entry naming
how many places each bound parameter was replaced. `semantic packet --tasks` reads that entry to decide
which SQL a packet quotes: the template (bound the same way) when it is there, `meta.sql` when it is
not (a lineage parsed before this release, or with the switch), so a packet always quotes the SQL its
lineage was built from. Section 2 of the packet gets one more line, 调度参数, after the 期望日期 line,
and its date literals are listed as fixed values with no offset from the expected date
(see [table-semantics.md](table-semantics.md)).

`parse --instance-sql` reads `meta.sql` throughout, and its artifacts are byte-identical to those of a
task JSON without the two fields; `semantic packet` needs no matching switch.

`meta.task_sql` that is not a string, a malformed parameter list, or one name given two different
definitions is an input error, never a silent fallback. A legacy task JSON without `meta` does not
read the two fields. Neither field reaches `lineage.json`'s `task_meta`.

### Workflows and tasks with no SQL

A workflow exported as one task JSON has an empty `meta.sql`; its scripts are in `meta.subtasks[]`, each
shaped like a `meta` object, and `meta.workflow_dag` (`nodes` with `id` and `label`, `edges` with `source`
and `target`) says what runs after what. `parse` reads every subtask as a task of its own:

- its name is `<workflow>__<subtask>`, with `__<task_id>` appended when two subtasks share a name. Its
  `task_meta` carries `workflow_name` and, when registered, `workflow_task_id`;
- owner, project, schedule, description and expected date are the workflow's where the subtask gives none;
- its upstream and downstream tasks come from the DAG, then from what it registers itself. The first
  and last subtasks take the workflow's own;
- a subtask that cannot be read is an input failure by itself; the others are still parsed.

A task with no SQL anywhere (a data sync, usually) is not a failure: it is printed, counted as `no_sql` in
the summary line and, in a batch, listed in `tasks_without_sql.json` in `--out`. It has no lineage. SQL
that was lost is a failure: the export reports an error, `task_sql` is there without `sql`, or a workflow
comes without its subtasks. A run that parsed nothing ends non-zero.

### Task directory

```bash
scope-lineage parse --input-dir exported_tasks --out /tmp/lineage
```

If the export directory intentionally contains other JSON documents, filter explicitly instead
of letting malformed inputs fail the batch or silently guessing their shape:

```bash
scope-lineage parse \
  --input-dir exported_tasks \
  --include-glob '*_info.json' \
  --exclude-glob '*_archived_info.json' \
  --out /tmp/lineage
```

Both glob flags are repeatable and apply only to `--input-dir`. Without them, every recursively
discovered `*.json` remains an input, preserving the fail-visible default.

`--input-dir` is repeatable too, so a corpus spread across several trees is one run:

```bash
scope-lineage parse \
  --input-dir exported_tasks/domain_a \
  --input-dir exported_tasks/domain_b \
  --out /tmp/lineage
```

The directories are walked in the order given; a file named by more than one of them (a parent
and its own subdirectory, or one tree spelled two ways) is parsed once, under the first directory
that named it. The globs apply to each directory. A file's relative parent is taken against **its
own** `--input-dir`, and so is `task_dependencies[].source_file` — so the same relative path in
two trees is still an output conflict rather than a silent overwrite.

Core reads `*.json` recursively and preserves each source file's relative parent directory. Two
inputs that use the same task name inside the same relative directory are treated as an output
conflict rather than silently overwritten.

## Catalog-prefix configuration

Spark/Hive environments may use three-part table names, `catalog.database.table`. Core preserves
the full name by default, because the three-part shape alone is not enough to decide safely
whether the first segment is a catalog or part of a business naming convention.

If you have confirmed that these two spellings mean the same physical table:

```text
warehouse_catalog.ods.customer_base
ods.customer_base
```

you can declare which leading catalog may be stripped for this run:

```bash
scope-lineage parse \
  --input-dir exported_tasks \
  --catalog-prefixes warehouse_catalog,spark_catalog \
  --out /tmp/lineage
```

A fixed deployment environment or a Python API call can use the environment variable instead:

```bash
export SCOPE_LINEAGE_CATALOG_PREFIXES="warehouse_catalog,spark_catalog"
```

Precedence and behavior:

| Configuration | Behavior |
| --- | --- |
| `--catalog-prefixes` passed | Use the comma-separated command-line list, overriding the environment variable. |
| No command-line flag, environment variable set | Use `SCOPE_LINEAGE_CATALOG_PREFIXES`. |
| Neither set | Strip no catalog; keep the full table name from the SQL. |
| Explicitly passed an empty string | Use an empty list, i.e. strip no catalog for this run. |

For example, after configuring `warehouse_catalog`, table identity in `lineage.json` is unified as:

```json
{
  "source_tables": ["ods.customer_base"],
  "end_to_end_lineage": [
    {
      "physical_sources": [
        {"table": "ods.customer_base", "column": "customer_id"}
      ]
    }
  ]
}
```

Note:

- configure only leading names you have confirmed to be catalogs; do not configure database names such as `ods` or `dwd`;
- one batch of output must use one policy, or the same physical table can end up with two identities;
- this is a deployment/batch-level parsing policy, not a business attribute of a SQL task, so it does not belong in task JSON;
- Schema and target-table metadata may still carry fully qualified names, but they do not stand in for this setting when deciding whether lineage keeps the catalog.

Every layer reads table names by this one rule (the table identity): identifier quotes are
dropped, case is folded (the target table too, so `INSERT INTO MART.Y` and `mart.y` are one
table), and a leading catalog is dropped only when it is configured. A three-part name that is
not configured is kept whole, so `cat1.ods.t` and `cat2.ods.t` are two tables in lineage, table
cards and the glossary. A spelling that differs only by qualification still finds its table
when exactly one candidate could be it: Schema keyed `ods.t` describes a `lake.ods.t` read, and
an `orders` read joins the `ods.orders` card. With two candidates (`ods.t` beside `cat1.ods.t`
and `cat2.ods.t`) neither is chosen. `tables`, `glossary` and `catalog` read
`SCOPE_LINEAGE_CATALOG_PREFIXES` the same way; `--catalog-prefixes` applies to `parse`.
The catalog's own tables are `db.table`, so a catalog match keeps the last two segments of the
normalized name.

## Source-table Schema metadata

`--schema` accepts a JSON/CSV file, or a directory of rich JSON, used for source-field
resolution, `SELECT *` expansion, and field type/comment enrichment. Rich JSON with field indexes
and DDL is recommended; CSV is a compatibility fallback only.

### Recommended: JSON with Schema and DDL

One JSON per table; when a directory is passed, the table metadata files in it are read and the
latest version per table is selected by version time:

```json
{
  "table_name": "ods.customer_base",
  "full_table_name": "spark_catalog.ods.customer_base",
  "table_alias": "Customer base table",
  "table_desc": "Synthetic customer master detail",
  "buzi_domain": "Customer",
  "project_name": "Customer profile",
  "owner_name": "demo_owner",
  "data_level": "ODS",
  "is_partition": 1,
  "schema": [
    {
      "columnName": "customer_id",
      "columnType": "bigint",
      "columnComment": "Synthetic customer identifier",
      "columnIndex": 0,
      "isPartition": 0
    },
    {
      "columnName": "customer_name",
      "columnType": "string",
      "columnComment": "Synthetic display name",
      "columnIndex": 1,
      "isPartition": 0
    }
  ],
  "ddl": "CREATE TABLE spark_catalog.ods.customer_base (customer_id BIGINT, customer_name STRING) USING iceberg",
  "query_time": "2026-08-14 10:00:00",
  "data_source": "catalog_api"
}
```

A column may also carry `columnDesc` (or `column_desc`, `description`): a longer text than its comment, such as
what each code means. `semantic packet` shows it beside the comment when it says more; no lineage output
carries it. Where several sources describe a column, `--schema` wins over `--schema-fallback`.

Source-table order is decided by this hierarchy:

1. when `ddl` parses successfully, the DDL field order wins;
2. without a DDL, sort by `schema[].columnIndex`, which must start at 0 and be contiguous;
3. when the rich JSON's structure is invalid, a metadata error is raised — it never silently falls back to a guessed order.

Table-level keys are read too and normalized into `table_metadata` (`table_name_cn`,
`table_desc`, `domain`, `domain_path`, `project`, `project_code`, `owner`,
`table_label_layer`, `physical_type`, `is_partitioned`). They travel in the contract's
`related_metadata.*.table_metadata` and feed the semantic view's input-table comments and the
table card's "what is this table". Key names are vocabulary-neutral: `table_alias`,
`table_comment` and `comment` all supply the readable name, `buzi_domain` and `domain` both
supply the business domain. A value containing `@` (an address, such as `tbl_pic`) is dropped
at load time; when a table-level key is dropped this way,
`diagnostics.json.metadata_coverage.metadata_conflicts` records one entry with `reason:
"privacy_refused"` whose `issues[]` names the key only (`table_desc contains @, refused by
privacy rule`), never the value. Timestamps and quality rates are not table-level facts. For the full key
table see [`lineage.json` §12.2](lineage-json.md#122-related_metadata).

`--schema` also accepts an aggregated lightweight JSON. It has no explicit field index and no DDL;
the `columns[]` array order is the field order:

```json
{
  "tables": [
    {
      "table_name": "ods.customer_base",
      "columns": [
        {"name": "customer_id", "type": "bigint"},
        {"name": "customer_name", "type": "string"}
      ]
    }
  ]
}
```

A field value needs at least `name`; `type` and `comment` are optional. The table key in a Schema
should use the full table name as the SQL can resolve it, e.g. `ods.customer_base`. The
lightweight JSON also accepts this shorthand:

```json
{
  "ods.customer_base": [
    {"name": "customer_id", "type": "bigint"},
    {"name": "customer_name", "type": "string"}
  ]
}
```

For a complete multi-table rich-JSON example see
[`examples/metadata/schema_info.json`](../../examples/metadata/schema_info.json).

### Fallback: CSV

Compatible CSV header:

```csv
table_name,column_name,column_type,column_comment
ods.customer_base,customer_id,bigint,Synthetic customer identifier
ods.customer_base,customer_name,string,Synthetic display name
```

`type`/`data_type`/`column_type` and `comment`/`column_comment` are compatible aliases. Row order
within one table in the CSV is taken as the field order, so it can still expand `SELECT *`; but
CSV has no explicit `columnIndex` and no DDL to cross-check. Rely on this only when the exporter
can guarantee row order.

The rich JSON's structure is identical to `--target-ddl-metadata`, so one directory containing all
table metadata can be passed to both flags. `--schema` treats its tables as source-field
candidates; `--target-ddl-metadata` performs authoritative positional binding only for the current
SQL's target table.

## Target-table DDL/Schema metadata

`--target-ddl-metadata` accepts a JSON file or a directory. In a directory, each target table gets
one JSON:

```json
{
  "table_name": "mart.customer_snapshot",
  "full_table_name": "spark_catalog.mart.customer_snapshot",
  "schema": [
    {
      "columnName": "customer_id",
      "columnType": "bigint",
      "columnIndex": 0,
      "isPartition": 0
    }
  ],
  "ddl": "CREATE TABLE ...",
  "query_time": "2026-08-02 09:00:00",
  "data_source": "catalog_api"
}
```

The DDL's and the Schema's field sets must agree. When several metadata records exist for one
table, Core selects a single latest version by `query_time` or `ddl_update_time`; an unsortable
set or a structural conflict fails explicitly.

Target structure precedence:

1. when `ddl` parses successfully, its field order and partition definitions are the authoritative fact;
2. `schema[]` is cross-checked against the DDL by field name and adds types, comments, and explicit positions;
3. without a DDL, sort by `schema[].columnIndex`, which must start at 0 and be contiguous;
4. CSV does not support authoritative target binding; it is only a fallback format for the source-table `--schema`.

Key key/values:

| Key | Value | Purpose |
| --- | --- | --- |
| `table_name` | `database.table` | The canonical name matched against the SQL target table. |
| `full_table_name` | fully qualified catalog name | Preserves catalog information and helps matching. |
| `schema[]` | array of field objects | Supplies authoritative field order, types, and partition markers. |
| `schema[].columnName` | string | The final target field name. |
| `schema[].columnIndex` | integer | Authoritative zero-based field position. |
| `schema[].isPartition` | 0/1 or boolean | Marks partition fields; static partitions occupy no SELECT projection slot. |
| `ddl` | CREATE TABLE string | The preferred authoritative field source when the DDL parses. |
| `query_time` / `ddl_update_time` | sortable timestamp | The basis for choosing among multiple metadata versions. |
| `data_source` | string | Metadata provenance marker, for traceability. |

## Metadata patch (metadata-patch/1)

`--metadata-patch` takes a **reviewed** comment patch (repeatable; a later file wins). It is
where the open-questions list is written back to: when the business owner has answered "what
does this field mean" and the team cannot write to the warehouse's catalog, the answer lands
in this local file instead of being lost in a markdown document. **It modifies no source
metadata file.**

```json
{
  "doc_format": "metadata-patch/1",
  "tables": {
    "mart.order_daily": {
      "table_name_cn": "订单日汇总",
      "table_desc": "每个渠道每天一行",
      "confirmed_by": "owner",
      "date": "2026-09-19"
    }
  },
  "columns": {
    "mart.order_daily.pay_status": {
      "comment": "支付状态",
      "confirmed_by": "owner",
      "date": "2026-09-19"
    }
  }
}
```

| Key | Value | Purpose |
| --- | --- | --- |
| `doc_format` | `metadata-patch/1` | Optional; when present it must be this value, otherwise exit code 2. |
| `tables` | `{"db.table": {…}}` | Table-level facts in the same vocabulary rich JSON metadata uses (`table_name_cn`, `table_desc`, `domain`, …), merged into `table_metadata`. |
| `columns` | `{"db.table.column": {…}}` | Column comments; only three-part keys are accepted — `table.column` is refused, because table and column cannot be told apart and a wrong guess writes the comment elsewhere. |
| `confirmed_by` / `date` | string | Who confirmed it and when; kept verbatim in the patch file for review. |

Rules:

- **The patch wins**: when a column has both a schema comment and a patched one, the artifact carries the patch;
- **Comments only, never structure**: no types, no new columns — the table's width is the warehouse's fact and `SELECT *` expands by it;
- **Marked**: a patched column gains `comment_source: "patch"`, a patched table gains `table_metadata.patch_applied: true`;
- **Masked like any other comment**: a patched column comment and a patched `table_name_cn` / `table_desc` go through the same redaction as a schema comment (`<email>` / `<phone>` / `<id>`) as the patch is read; `parse --no-redact-comments` turns it off with the rest;
- **Table matching** follows the schema's rule: case-insensitive, and `catalog.db.table` is the same table as `db.table`;
- **An unmatched key is reported, not an error**: the run prints `unmatched=N` and lists the keys, so a typo is never swallowed;
- **A refused entry is reported too**: a column key with fewer than three parts (`a.amt`) and a table fact containing `@` (refused by the privacy rule) are printed as `rejected=N (key (reason), …)` (`patch_rejected=N` under `describe`), by key and reason only, never the refused text;
- Exit code 2 when the file is missing, is not valid JSON, is not a JSON object, or declares another `doc_format`.

`describe --metadata-patch` takes the same file and applies it in memory to a `lineage.json`
that is already on disk before deriving the view — an answer lands without re-parsing, and the
artifact itself is never rewritten. Both paths produce the same `semantic.json`, `lineage_digest`
included. How the file is generated from a profile is documented in
[the term and value dictionary](glossary-doc.md).

## Column sample values (samples/1)

`scope-lineage tables --samples` takes a file of column sample values **somebody else
exported**; Core never connects to a database to read data itself. A CSV whose header is
`table,column,value[,count]`, a directory of such CSVs, or a `samples/1` JSON all work:

```csv
table,column,value,count
mart.customer_daily,country_code,US,30
mart.customer_daily,country_code,JP,20
```

```json
{
  "doc_format": "samples/1",
  "samples": [
    {"table": "mart.customer_daily", "column": "country_code", "values": ["US", "JP"]}
  ]
}
```

| Key | Value | Purpose |
| --- | --- | --- |
| `table` | `db.table` or a fully qualified name | matched by the table identity: quotes and case ignored, a configured catalog dropped; a spelling that differs only by qualification matches when it could be no other table in the file. |
| `column` | column name | case ignored; a table or column the corpus does not know lands in `samples_applied.unmatched[]`. |
| `value` | any scalar | trimmed, then redacted, then cut above 64 characters; an empty value is skipped. |
| `count` | integer, optional | when given, values are ordered by it descending; a column with no counts keeps file order. |

Rules:

- **Always redacted**: emails, mobile and international numbers and ID numbers are masked
  by shape, under the same rule SQL comments use, and **there is no flag that turns it
  off** — sample values are the most PII-prone input this tool ever reads;
- **At most N distinct values per column**: 5 by default, `--samples-top` to change it;
- **A key that matches nothing is reported, not rejected**: the run prints
  `samples_unmatched=N` and lists the `table.column` keys;
- A missing file, a wrong CSV header, a JSON that is not `samples/1` and a non-integer
  `count` all exit with code 2.

On the artifacts this becomes `columns[].samples[]`, `coverage.columns_sampled` and the
top-level `samples_applied`; see the [table card guide](tables-doc.md).

## Platform table profiles (table-profile/1)

An optional input: what a data platform measured about a table and how the platform's
other SQL reads it, one file a table, schema `scope_lineage/schemas/table-profile.schema.json`.
The ontology skill's `scripts/table_detail_to_profile.py <export dir> <out dir>` writes them
from a platform's per-table export (one folder a table holding `表语义_<db.table>.json` and,
optionally, `实测/downstream_join/_tt.json` and `_join_analysis.json`). Owners, task owners
and e-mail addresses never reach the file, and sensitive or masked columns keep no values;
a probe that read no rows keeps no measurement; zero-width characters are removed; a join
condition counts as the table's only when its alias says so. An export format version the
script does not know exits 2.

What was counted is kept apart from what was guessed. These keys are all optional, and
profiles written before them stay valid:

| Key | What it says |
| --- | --- |
| `columns[].description` | the column's long description as the platform words it, with e-mail addresses, phone and ID numbers and the owners' names masked. Declared text, not a measurement |
| `platform.primary_key` | the columns the platform marks as the primary key. Declared, not measured; a mark that holds neither true nor false is listed in `dropped` |
| `columns[].dimension` | the dimension table the exporter read for the column: `meanings` explains the codes the column holds; `other_meanings` holds the rest of the selection and `filter` what selected it, both used only to explain same-named columns elsewhere |
| `columns[].distribution` | a numeric column's approximate `p25`, `p50`, `p95` and `mean` |
| `columns[].top_values` | a low-cardinality column's values seen at least twice, with rows; not every value (`values` with `complete: true` is) |
| `join_checks.verified[]` | a join the platform counted: `target`, `pairs`, `cardinality` (this table to the target, `one_to_one` / `one_to_many` / `many_to_one` / `many_to_many`), whether each side's key is unique, its NULL rows, and the partition read on each side. It holds for the partitions read; only `target_whole_table: true` speaks of the whole target |
| `join_checks.not_verified[]` | a join that got no answer and why (`status`, `reason`); it says neither many nor one |
| `columns[].candidates.unit` | the unit the exporter **guessed**: `value`, `source`, `model`, `confidence`, `evidence` |
| `columns[].candidates.meanings` | the code meanings the exporter **guessed**: `values` (value to meaning) and the same source fields; a guess that only repeats the value, or names a value the data does not hold, is dropped |
| `platform.description` | the table's long description, masked as the columns' are; a template nobody filled in is listed in `dropped` |
| `columns[].declared` | the platform's other marks, `is_unique`, `is_null` and `is_enum`. Declared, not measured; only true and false are taken, anything else is listed in `dropped`. The exporter does not say whether `is_null` means may be NULL or was seen NULL |
| `grain_tests[].source` | who proposed testing the key set, such as `platform_key`, `downstream_join_key` or `exporter_inference` |
| `quality_checks[]` | the platform's quality tasks: what each checks (`description`) and the partition values it expects (`expected_partitions`). It does not say the check passed |
| `source_conflict` | the sources the quality task expects against those measured: `expected`, `measured`, `missing`, `unexpected` |
| `snapshot_leads[]` | how many rows hold a time column's latest value (`latest`, `rows_at_latest`, `rows`, `distinct`). A count; that the column records a load time is only a lead |
| `risks[]` | the risks the exporter's rules name, without those repeating `snapshot_leads` |
| `columns[].candidates.category`, `.additivity` | the column's kind and whether it may be summed, as the exporter **guessed**, with the same source fields; `source: exporter_rule` is a rule, not a model |
| `columns[].candidates.business_date`, `.sensitive` | the exporter suspects a business date or a sensitive column, and who does (`sources`) |
| `candidates` | the exporter's guesses about the table: `grain`, `pitfalls[]`, `join_advice[]`; a text that may quote a sensitive column is listed in `dropped` |

Everything under `candidates` is a candidate, not a fact: whatever reads it marks it 「候选」,
and no unit or meaning counts as confirmed because of it.

With `--schema-out <dir>` the script also writes each exported table's columns (name, type,
comment, long description, partition columns) as rich table metadata, one `{"table_name", "schema": [...]}` file a
table. Pass that directory as `--schema-fallback` (to `parse`, `tables`, `domain-profile
evidence` or `semantic packet`): it supplies only the tables `--schema` lacks, and `--schema` wins
for every table it has.

`semantic packet --table-profiles <out dir>` reads them (see the table-semantics reference). Other
commands that take the option are covered in the ontology catalog reference. Without the option
nothing changes.

## Code dictionary (code-dictionary/1)

An optional input: the owner's dictionary of stored codes and their meanings, not tied to a
table or column, schema `scope_lineage/schemas/code-dictionary.schema.json`. The ontology
skill's `scripts/enum_csv_to_dictionary.py <csv> <out.json>` writes it from a CSV headed
`序号,表分层,分类,ods枚举值,枚举说明`: each group and layer becomes one set; blank-value
and duplicate rows are dropped and counted; a group holding condition rows (`a = 'x'`,
`in (...)`, `is null`...) is kept as a definition, not a code set; a value with two meanings
keeps both.

## Failure policy

By default, any input that fails to load or any statement with `parse_status=failed` returns a
non-zero exit code. Other inputs that parsed successfully are still written to disk, so a local
problem inside a batch can be located. Pass `--allow-partial` only when the caller explicitly
accepts partial results; the option does not turn failed states into successes and it deletes no
diagnostics.

## Input errors versus lineage uncertainty

- A missing file, unreadable JSON, SQL that was lost (see [workflows and tasks with no SQL](#workflows-and-tasks-with-no-sql)), a `meta.task_sql` that is not a string, or a malformed `meta.task_parameters`: an input error, and the CLI fails;
- SQL syntax that forms no supported write statement: `parse_status=failed`;
- SQL that parses but lacks a Schema, an alias, or a unique field source: lineage artifacts may still exist, with the uncertainty expressed through warnings, `trace_complete=false`, or a fact gap;
- `--allow-partial` only decides whether a batch command returns non-zero on a local failure; it raises the credibility of no lineage fact.
