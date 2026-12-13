[中文](README.zh-CN.md) | English

# Examples

Every file here is synthetic data, but the input structure matches the current production corpus.
The examples fall into three groups:

```text
examples/
├── sql/                    # Spark SQL files handed straight to Core
├── tasks/                  # task JSON exported by a scheduler (recursive directories supported)
├── catalog-demo/           # an ontology catalog (catalog-yaml/1) for scope-lineage catalog
├── catalog-demo-corpus/    # the task JSON and schema that give that catalog its lineage evidence
├── catalog-fragments/      # a catalog fragment (catalog-fragment/1) adding one table to that catalog, for catalog merge
├── table-semantics/        # a hand-written table-semantics/1 document for a demo table, and confirmations for it
├── table-semantics-source/ # a hand-written kind: source document for a demo table that tasks only read
├── domain-profile/         # a domain-profile/1 file: qualifiers, concept words, table-name suffix convention
├── ontology-collab-repo/   # a GitLab repository template for several people building one catalog, one business domain each (spec in Chinese)
├── metadata/
    ├── schema_info.json    # recommended: field indexes, DDL, types, and comments
    ├── schema_info.csv     # fallback: a compatible format read in row order
    └── target_tables/      # one DDL/Schema JSON per target table
└── sample_data/            # synthetic CSV used only to explain the sample logic; Core reads no row data
```

## Coverage

| Example | Main syntax and lineage problems |
| --- | --- |
| `sql/customer_profile_daily.sql` | Several CTEs, JOIN, window function, CASE, aggregation, static partition |
| `sql/order_channel_metrics.sql` | UNION ALL, normalizing several sources, aggregation, conditional metric |
| `sql/customer_profile_merge.sql` | MERGE, matched update, not-matched insert |
| `sql/select_star_with_schema.sql` | Schema-dependent `SELECT *` expansion |
| `sql/multi_statement_publish.sql` | Several write statements inside one task |
| `sql/subscription_account_snapshot.sql` | A complex desensitized sample with 19 source tables, 20 JOINs, multi-level subqueries, conditional aggregation, a window function, and 112 target fields |
| `sql/named_window_ranking.sql` | Named windows (`OVER w`, `WINDOW w AS (...)`), a window built on another |
| `sql/qualify_latest_status.sql` | `QUALIFY ROW_NUMBER() ... = 1` keeping the latest row per key |
| `sql/latest_order_by_struct.sql` | Members of a `MAX_BY(NAMED_STRUCT(...), ts)` result keep the aggregate and its ordering column |
| `sql/pivot_pay_status.sql` | PIVOT with an implicit grouping column and two aggregates (`<value>_<alias>` columns) |
| `sql/struct_access_nested_member.sql` | A three-segment STRUCT path read through a table alias (`c.contact.addr.city`): the source is the struct column, the trace is complete |
| `catalog-demo/` | A synthetic ontology catalog (`catalog-yaml/1`) for a fictional lending shop: every element and binding type once; see [the catalog format](../docs/en/ontology-catalog.md) |
| `catalog-demo-corpus/` | Eight synthetic scheduler tasks writing and reading the demo catalog's tables (one target spelt with a catalog prefix, one table only read), for `catalog build --lineage/--tables` and `semantic packet` |
| `catalog-fragments/` | One `catalog-fragment/1` file adding a disbursement table's attributes, code set, constraint, terms and representation to the demo catalog; `catalog merge` merges it without validation errors; see [drafting](../docs/en/ontology-catalog.md) |
| `table-semantics/` | A hand-written `table-semantics/1` document for `demo_dwd.dwd_party_customer_info_df` that passes `semantic validate` against the demo corpus's packet, and a `semantic-confirmations/1` file for it; see [table semantics](../docs/en/table-semantics.md) |
| `table-semantics-source/` | A hand-written `kind: source` document for the demo source table `demo_ods.ods_core_customer_df` that passes `semantic validate` against its source packet; kept apart so it is not loaded with `table-semantics/`; see Source tables in [table semantics](../docs/en/table-semantics.md) |
| `domain-profile/domain-profile.json` | A synthetic retail `domain-profile/1` file: extra check-12 qualifiers, the `_df` / `_di` table-name suffix convention the demo corpus follows, and concept words; pass it with `--domain-profile` to `semantic packet`, `semantic validate` and `ontology`; see [domain profile](../docs/en/domain-profile.md) |
| `tasks/**/*.json` | Real `meta/query_time/data_source` wrappers, task dependencies, and directory batch input |

## Running them

Parse a bare SQL file:

```bash
scope-lineage parse \
  --sql-file examples/sql/customer_profile_daily.sql \
  --schema examples/metadata/schema_info.json \
  --target-ddl-metadata examples/metadata/target_tables \
  --out /tmp/scope-lineage/sql
```

Parse one scheduler task JSON:

```bash
scope-lineage parse \
  --task-file examples/tasks/customer/customer_profile_daily.json \
  --schema examples/metadata/schema_info.json \
  --target-ddl-metadata examples/metadata/target_tables \
  --out /tmp/scope-lineage/task
```

Parse a whole task directory recursively:

```bash
scope-lineage parse \
  --input-dir examples/tasks \
  --schema examples/metadata/schema_info.json \
  --schema-fallback examples/metadata/subscription_account_snapshot/source_tables \
  --target-ddl-metadata examples/metadata/target_tables \
  --out /tmp/scope-lineage/corpus
```

Parse the complex subscription-billing account snapshot sample:

```bash
scope-lineage parse \
  --task-file examples/tasks/subscription/subscription_account_snapshot.json \
  --schema examples/metadata/subscription_account_snapshot/source_tables \
  --schema-fallback examples/metadata/target_tables/demo_mart.subscription_account_snapshot_metadata.json \
  --target-ddl-metadata examples/metadata/target_tables/demo_mart.subscription_account_snapshot_metadata.json \
  --contract-version 2.0 \
  --out /tmp/scope-lineage/subscription-account
```

The matching synthetic row data lives in `examples/sample_data/subscription_account_snapshot/`. It
is used by later documentation to explain charge classification, two-level aggregation, and the
final metric computation; it is not a runtime input to Core's static analysis.

The task JSON fields that matter directly to parsing are `meta.task_name`, `meta.sql`,
`meta.upstream_tasks`, and `meta.downstream_tasks`. The remaining fields are kept in the examples to
represent the real upstream export format faithfully; Core does not copy platform attributes such
as owner or schedule period into `lineage.json`.

Every public asset is either fully synthetic or desensitized demonstration content that preserves
the structure; none of it contains real table names, field names, row data, people, emails,
projects, or local paths.
