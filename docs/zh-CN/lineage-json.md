[English](../en/lineage-json.md) | 中文

# `lineage.json` 输出契约与字段说明

本文说明**语句文档**契约（`schema_version: "1.0"`）——自 0.2.0 起它不再作为独立文件
输出，而是作为任务文档 `statement_lineage.<statement_id>` 的条目完整内嵌；本文的字段
定义对每个条目逐字适用。任务文档本身（任务级有序状态契约）见
[Task Lineage 2.0](task-lineage-v2.md)，权威 Schema 为
`scope_lineage/schemas/lineage-v2.schema.json`；本契约的权威 Schema
`lineage.schema.json` 仍随包发布，每个内嵌条目写盘前都会按它校验。
不确定自己的场景该读哪一层，先读[按业务场景选层次](contract-selection.md)：
字段血缘、加工步骤分析读语句文档即可；涉及语句顺序、DELETE/TRUNCATE、最终表状态读任务级。

## 1. 它到底输出什么

`lineage.json` 不是一组简单的“输入表 → 输出表”边，而是一份 SQL 任务的结构化事实文档。它同时回答五类问题：

1. **任务事实**：写入哪张表、使用什么语句、分区方式是什么；
2. **结构事实**：SQL 被拆成哪些 CTE、子查询、UNION 分支和 ROOT 查询块；
3. **逻辑事实**：每个查询块执行了哪些 JOIN、过滤、聚合、窗口和字段表达式；
4. **字段事实**：每个目标字段经过哪些 scope，最终来自哪些物理字段或生成值；
5. **可信度事实**：血缘是否完整、哪里存在歧义、还缺什么证据。

权威 JSON Schema 位于：

```text
scope_lineage/schemas/lineage.schema.json
```

文档用于解释字段语义和消费方法，Schema 用于判断结构是否合法。两者冲突时，以当前版本 Schema 和实际序列化代码为准。

## 2. 从 SQL 到事实：一个最小例子

输入：

```sql
INSERT OVERWRITE TABLE mart.customer_summary PARTITION (dt='${bizdate}')
SELECT
  c.customer_id,
  COUNT(DISTINCT o.order_id) AS order_count
FROM ods.customer c
LEFT JOIN dwd.order_detail o
  ON c.customer_id = o.customer_id
WHERE c.dt = '${bizdate}'
GROUP BY c.customer_id;
```

`lineage.json` 会表达为：

```json
{
  "schema_version": "1.0",
  "task_id": "customer_summary",
  "target_table": "mart.customer_summary",
  "stmt_kind": "INSERT_OVERWRITE",
  "parse_status": "ok",
  "syntax_status": "strict_ok",
  "target_partition_spec": {"dt": "${bizdate}"},
  "target_partition_columns": ["dt"],
  "target_partition_mode": "static",
  "source_tables": ["dwd.order_detail", "ods.customer"],
  "scope_graph": {
    "nodes": ["ROOT", "dwd.order_detail", "ods.customer"],
    "edges": [
      {"from": "ods.customer", "to": "ROOT"},
      {"from": "dwd.order_detail", "to": "ROOT"}
    ]
  },
  "end_to_end_lineage": [
    {
      "column": "order_count",
      "transform": "AGGREGATE",
      "trace_complete": true,
      "physical_sources": [
        {"table": "dwd.order_detail", "column": "order_id", "transform": "AGGREGATE"}
      ]
    }
  ]
}
```

这个片段省略了完整 `scopes` 和 `field_mapping_chains`。真实输出还会保留 JOIN 条件、过滤字段、GROUP BY、原始表达式、字段变换步骤和诊断摘要。

## 3. 顶层对象：key 和 value

### 3.1 完整顶层字段表

| Key | Value 类型 | 必填 | 含义与使用方式 |
| --- | --- | --- | --- |
| `schema_version` | string | 是 | 语句文档固定为 `1.0`。消费者先检查 major 版本。 |
| `task_id` | string | 是 | 本条写表语句的任务标识；批量输入和多语句任务可能基于输入名生成独立标识。**不要用它关联 v1 与 v2 产物**：多写入脚本下 v1 按写入序号加后缀（`task#0`、`task#1`），v2 按脚本位置（`task#1`、`task#3`），同一个 `task#1` 在两份产物里指向不同语句。关联键是下面的 `statement_id`。 |
| `statement_id` | string | 条件输出 | 脚本位置形式 `stmt:NNN`（如 `stmt:002`），与 v2 `statement_sequence[].statement_id` **对同一条语句取值相同**——这是 v1 与 v2 产物之间**唯一被指定的关联键**。经脚本文本解析（CLI、`parse_all_scope_lineage`、`parse_scope_lineage` 传 SQL）时输出；调用方直接传入已解析 AST（`tree=`）时不输出——那时脚本位置不可知，猜一个会静默匹配到错误的语句。 |
| `statement_index` | integer | 条件输出 | 零基脚本位置，计入脚本中**全部**语句（含 SET、DELETE 等未建模语句），与 v2 `statement_sequence[].statement_index` 同口径。与 `statement_id` 同出现、同缺席。 |
| `target_table` | string | 是 | SQL 实际写入的目标，如 `mart.customer_summary`。`INSERT OVERWRITE DIRECTORY` 写的是文件路径而不是表，此时取值形如 `directory:/warehouse/export/daily`，带 `directory:` 前缀。**消费者登记仓库表时应先排除这类取值**；这类语句的血缘照常产出；因为目标不是表，`target_field_binding` 取 `{"status": "not_applicable", "reason": "directory_target"}`。 |
| `stmt_kind` | enum string | 是 | `INSERT_OVERWRITE`、`INSERT`、`CTAS`、`MERGE` 或 `UNKNOWN`。注意字段名不是 `statement_type`。 |
| `is_session_scoped_relation` | boolean | 否 | 仅在为 `true` 时出现。该语句产出的关系只存活于会话、不落存储：`TEMP VIEW`、`GLOBAL TEMP VIEW`、`CACHE [LAZY] TABLE` 都属此列；任务里写入 `CREATE TEMPORARY TABLE` 所建表的语句也算。**消费者不应据此登记仓库中新增了一张表**，统计表级覆盖时也应先排除。判据取自 AST 事实而非命名模式：不带 `TEMPORARY` 的 `CREATE VIEW` 会注册进 catalog 并跨会话存活，因此**不**带此标记。`is_cached_relation` 是本字段在 CACHE 语法上的既有子集，含义不变。 |
| `parse_status` | enum string | 是 | `ok` 表示形成了可校验 Lineage 文档；`failed` 表示解析失败，不能消费正常血缘。 |
| `syntax_status` | enum string | 是 | `strict_ok`、`recovered` 或 `failed`。`recovered` 表示解析器经过恢复，必须同时读诊断。 |
| `syntax_errors` | array<object> | 是 | 语法错误或恢复证据。元素可含 `description`、`line`、`col` 和上下文片段。 |
| `skipped_statements` | array<object> | 条件输出 | v1 未作为投影写入建模的顶层语句。包含稳定的 `statement_id`、零基 `statement_index`、`statement_kind`、`category`、`model_status`、`reason`、`normalized_sql` 和支持范围说明；行变更应改用 v2 建模。**`category` 为 `control_statement`（如 `SET`）或 `empty_statement` 的语句是设计上忽略的，只记录、不再发 `unsupported_statement` 告警**——要知道被忽略了什么，读本字段（它只出现在 `lineage.json`，不在 `diagnostics.json` 里）。<br>单语句 API `parse_scope_lineage` 只建模脚本中的**第一条**写表语句：之后的写语句以 `category: additional_write_statement`、`model_status: not_modeled` 记录在此（附 `target_table`），并发一条 `additional_write_statements_not_modeled` 告警列出未建模的目标。这些语句本身是受支持的——要全部建模，用 `parse_all_scope_lineage`（CLI 即此口径）或契约 2.0。 |
| `statement_comments` | array<string> | 是 | 语句头部注释块的原文，按书写顺序逐条（去首尾空白、相邻重复合并）。**恒存在**：空数组表示这条语句没有头部注释，而缺键无法与"该生产者不携带注释"区分。脚本头部注释块写在 `SET` 等未建模语句之上时，它属于脚本而不属于任何被建模的语句：这种注释按书写顺序并入**第一条**写入语句的本字段、排在该语句自己的头部注释之前，重复只发一次；写在两条写入语句之间的注释不会被搬家。注释是作者的自由文本，不是 SQL 事实，也可能包含不该外发的信息——见 §18。 |
| `target_partition_spec` | object | 是 | 分区名到分区值的映射。动态分区的 value 可以为 `null`。 |
| `target_partition_columns` | array<string> | 是 | 目标表分区列名。 |
| `target_partition_mode` | enum string | 是 | `none`、`static`、`dynamic` 或 `mixed`，描述的是 **`PARTITION(...)` 子句的写法**：给了值是 `static`、没给值是 `dynamic`、没有该子句是 `none`。**它与会话配置 `spark.sql.sources.partitionOverwriteMode` 无关**，也不表示这次覆写会删掉多少数据——两者名字相近但含义不同。覆写的实际影响范围由 v2 的 `effect.rowset_effect` 表达，见 task-lineage-v2.md。 |
| `target_field_binding` | object | 条件输出 | 提供目标表 DDL/Schema 时输出，说明目标字段是否按权威顺序绑定；此外，只要这条语句本来就没有绑定可做，不论调用方传了什么元数据都会输出（`status: "not_applicable"`，带自己的 `reason`）。见 §11。 |
| `target_binding_absent_reason` | enum string | 条件输出 | **仅在没有 `target_field_binding` 时出现**，现在只剩两种元数据缺口：`metadata_not_provided`（调用方未传 `--target-ddl-metadata`）与 **`target_table_not_found`（传了目录但缺这张表——这一种有风险**：Spark 的 `INSERT ... SELECT` 按位置写入，未绑定的投影可能落到错的列）。本来就没有绑定可做的三种情形——CTAS、MERGE、写文件路径——不再走这个键，改为输出 `target_field_binding.status: "not_applicable"`；原先匹配 `statement_defines_its_own_columns` / `binding_not_applicable_for_statement` / `target_is_not_a_table` 的消费者请改读 `target_field_binding.reason`（§11.1）。<br>两处**不会出现**该键：解析失败的语句（`parse_status: "failed"`），以及少数在解析早期返回、未走到绑定环节的语句——消费者不能假定该集合对产物封闭。<br>MERGE 的注意点：传了目标 DDL 时 `*` 分支的列名取自该 DDL、按目标顺序；未传时回落到源列名。两者都归为 `merge_target`，产物中不区分。 |
| `merge_spec` | object | 条件输出 | **仅 MERGE 语句出现**：ON 条件与各 WHEN 子句的条件。`on` 是整个 ON 的原文；`key_pairs[]` 是 ON 顶层 AND 合取里「一个目标列 = 一个源列」的等值配对（`{target, source}`，按目标在前给出，不论作者先写哪一侧）；其余合取项原文留在 `other_on_conditions[]`；`whens[]` 逐个 WHEN 子句给出 `index`（与输出列的 `merge_when_index` 对应）、`clause`（`matched` / `not_matched` / `not_matched_by_source`）、`condition`（该子句自己的附加条件原文，没有时为 `null`）、`action`（`update` / `insert` / `delete`）和 `star`（`UPDATE SET *` / `INSERT *`）。新增键，`schema_version` 不变。见 §6.1。 |
| `task_dependencies` | object | 是 | 从任务 JSON 保留的上游、下游任务声明，以及依赖来源摘要。 |
| `source_tables` | array<string> | 是 | 解析得到的全部物理输入表去重列表。适合表级检索和初步影响分析。 |
| `related_metadata` | object | 是 | 输入表、输出表的字段类型、注释及元数据完整性观察结果。 |
| `partition_columns` | array<string> | 否 | 兼容性字段；记录解析过程中识别的分区列。新消费者优先使用 `target_partition_columns`。 |
| `scopes` | object/map | 是 | key 是 scope ID，value 是该查询块的完整事实。它是最详细的 SQL 结构层。 |
| `scope_graph` | object | 是 | `nodes[]` 是 scope/物理表节点，`edges[]` 表示数据从 `from` 流向 `to`。 |
| `field_mapping_chains` | array<object> | 是 | 每个目标字段的有序变换链，解释字段如何跨 scope 到达最终目标。 |
| `scope_profile` | object | 是 | 从 scope 事实生成的确定性简表，适合索引、检索和给 AI 提供低成本上下文。 |
| `end_to_end_lineage` | array<object> | 是 | 每个最终目标字段到物理字段、常量或行集来源的汇总血缘。 |
| `diagnostics` | object | 是 | 完整诊断的摘要：warning 数、缺口数、类型分布、样本和统计。 |

### 3.2 为什么同时有 `scopes`、`field_mapping_chains` 和 `end_to_end_lineage`

三者不是重复字段：

| 层级 | 回答的问题 | 典型消费者 |
| --- | --- | --- |
| `scopes` | 这段 SQL 在每个查询块里具体做了什么？ | SQL 解释、逻辑审查、代码导航 |
| `field_mapping_chains` | 某个字段按什么顺序穿过多个查询块？ | 证据展示、字段变换解释、调试 |
| `end_to_end_lineage` | 最终字段确定来自哪些物理字段？ | 影响分析、搜索索引、知识图谱边 |

只读取 `end_to_end_lineage` 可以快速建图；需要解释“为什么”时，再沿 `field_mapping_chains` 和 `scopes` 回看证据。

## 4. 标识符和引用规则

### 4.1 Scope ID

常见 ID：

| 形式 | 含义 |
| --- | --- |
| `ROOT` | 最终写入目标表的顶层 SELECT/MERGE 投影。 |
| `cte:<name>` | CTE 查询块，如 `cte:order_summary`。 |
| `subq:<name>` | 子查询查询块。 |
| `union:<name>` | UNION 组合查询块。 |
| `union:<name>:b01` | UNION 的第一个分支。 |
| `<database>.<table>` | scope graph 中的物理表节点。 |

`scopes` 是一个 JSON object，不是数组：

```json
{
  "scopes": {
    "cte:order_summary": {"kind": "cte", "depends_on": ["dwd.order_detail"]},
    "ROOT": {"kind": "root", "depends_on": ["cte:order_summary", "ods.customer"]}
  }
}
```

这里 key `cte:order_summary` 是稳定引用，value 是该查询块的事实。`scope_graph.edges[].from/to`、字段来源中的 `scope`、逻辑 ID 中的 scope 片段都会引用这些 ID。

### 4.2 其他稳定引用

| ID | 示例 | 用途 |
| --- | --- | --- |
| `input_ref_id` | `input:ROOT:001` | 区分同一 scope 中每一次 FROM/JOIN 输入，避免同表多次引用混淆。 |
| `logic_block_id` | `logic:ROOT:join:001` | 定位 JOIN、filter、aggregate、window 等逻辑块。 |
| `mapping_chain_id` | `mc:001` | 文档内简短映射链 ID。 |
| `chain_id` | `chain:ROOT:customer_id:position:0` | 带目标 scope、字段和位置的语义 ID。 |
| `gap_id` | `lineage_gap:0001` | `diagnostics.json` 中事实缺口 ID。 |

## 5. `scope_graph`：查询块依赖图

结构：

```json
{
  "scope_graph": {
    "nodes": ["ROOT", "cte:order_summary", "dwd.order_detail"],
    "edges": [
      {"from": "dwd.order_detail", "to": "cte:order_summary"},
      {"from": "cte:order_summary", "to": "ROOT"}
    ]
  }
}
```

- `nodes[]`：物理表和逻辑 scope 的全集；
- `edges[].from`：数据提供方；
- `edges[].to`：消费该数据的查询块。

这张图保留了中间结构。简单表血缘只会得到 `dwd.order_detail → mart.customer_summary`，scope 图则能表达 `dwd.order_detail → cte:order_summary → ROOT`，让 AI 知道聚合发生在哪一层。

## 6. `scopes.<scope_id>`：每个查询块的详细事实

### 6.1 Scope value 的主要字段

| Key | Value | 含义 |
| --- | --- | --- |
| `kind` | enum string | `physical_table`、`cte`、`subquery`、`union`、`union_branch` 或 `root`。 |
| `role` | string | 确定性结构角色：`aggregate`、`dedup`、`window`、`join`、`filter`、`label`、`pass_through`、`transform`、`union`、`union_branch`；这是 SQL 结构摘要，不是业务域判断。`dedup` 只在两个条件同时成立时给出：窗口是**排名窗口**（`ROW_NUMBER` / `RANK` / `DENSE_RANK` / `NTILE`），且它的输出列被本 scope 或**读它的那个 scope** 用 `=` / `<=` / `<` 钉到一个小常量（≤ 10；WHERE、HAVING 与 JOIN ON 都算）。其余带窗口的 scope 是 `window`——累计聚合、`LAG` / `LEAD`、以及没人过滤的排名，都只是多加一列，不去重也不改行数。 |
| `depends_on` | array<string> | 直接依赖的物理表或其他 scope ID。 |
| `alias_in_parent` | string | 该 scope 在父查询中的别名。 |
| `writes_to` | string | ROOT scope 写入的目标表。 |
| `raw_sql` | string/null | 规范化后的当前查询块 SQL。 |
| `raw_sql_available` | boolean | 当前 scope 是否有可复用 SQL 文本。 |
| `raw_sql_quality` | object | SQL 文本是否干净、是否含占位符或恢复证据。 |
| `source_coverage` | object | `raw_sql` 中实际来源是否覆盖声明来源，是否存在缺失或额外表。 |
| `input_edges[]` | array<object> | FROM/JOIN/lateral view 输入的简明边。 |
| `input_source_refs[]` | array<object> | 每次输入的稳定身份、物理来源解析和绑定轨迹。 |
| `alias_source_bindings[]` | array<object> | SQL alias 到输入引用、scope 或物理表的绑定。 |
| `expression_source_bindings[]` | array<object> | 表达式中的 qualifier/字段如何绑定到来源。 |
| `logic_blocks[]` | array<object> | JOIN、过滤、聚合、窗口等可引用逻辑单元。 |
| `outputs[]` | array<object> | 当前 scope 的详细输出字段事实。 |
| `field_usage[]` | array<object> | 每个输入来源有哪些字段被逻辑块或输出字段使用。 |
| `columns[]` | array<object> | 兼容性投影视图；新消费者优先读取信息更完整的 `outputs[]`。 |
| `set_op` / `branches[]` | string / array<string> | 出现在 `kind=union` 的 scope 上：集合运算符和按顺序排列的输入分支。`set_op` 取 `UNION_ALL`、`UNION`（去重）、`EXCEPT` 或 `INTERSECT`。同一运算符的链合成一个 scope；运算符不同的嵌套链（`UNION ALL` 下的 `UNION` 链、`EXCEPT` 左侧的 `UNION`）自身是一个 `kind=union` 的分支，带自己的 `set_op` 和 `branches[]`。`EXCEPT` / `INTERSECT` 只有第一个分支提供列值，其余分支只决定哪些行留下，由 `set_operation_semantics_partial` 事实缺口报告。`set_op` 为 `EXCEPT` / `INTERSECT` 的 scope 上，输出列的 `transform` 仍是 `UNION`：它表示「集合运算的输出列」，值只取自第一个分支。 |
| `union_branch_alignment` | object | UNION 分支、字段位置和对齐状态。仅相关 scope 输出。 |
| `joins[]` | array<object> | 兼容性 JOIN 结构，保留左右输入、类型、ON 表达式和字段。精确关系优先读 `logic_blocks[].join_relation_detail`。 |
| `filters[]` | array<object> | 兼容性 WHERE 条件和引用字段。精确条件拆分优先读 `filter_predicate_detail`。 |
| `group_by[]` / `having[]` | array | 分组和聚合后过滤的结构化子句事实。 |
| `grouping_kind` | string | 只在 GROUP BY 不是普通分组时出现：`cube`、`rollup`、`grouping_sets`、`with_cube`、`with_rollup`，几种写法同时出现时为 `mixed`。此时 `group_by[]` 列出子句里写到的全部键，包括 CUBE / ROLLUP / GROUPING SETS 里面的。这几种写法会加出小计行，小计行的汇总键为 NULL，所以语义画像把它们的键给成 `candidate`，不给 `proven`。没有这个键表示普通 GROUP BY 或没有 GROUP BY。 |
| `order_by[]` | array<object> | 排序表达式、字段和方向。窗口内部排序同时位于 `window_specification`。 |
| `distinct` | boolean | 当前 SELECT 是否使用 DISTINCT。 |
| `lateral_views[]` | array<object> | LATERAL VIEW/UDTF 的结构化事实。 |

MERGE 的 `ROOT` 是 Core 合成的写入作用域，不对应 SQLGlot 的单一查询 scope。契约 1.0
中，`scopes.ROOT.raw_sql` 保存规范化后的 `USING` 行集 SQL，以便在不同 SQLGlot 版本间
保持稳定；它不表示完整 MERGE 语句。各个 `WHEN MATCHED` / `WHEN NOT MATCHED` 分支的
写入表达式应读取 `ROOT.columns[]` / `ROOT.outputs[]` 中的 `merge_branch` 和
`merge_when_index`。

Spark 有**三种** WHEN 子句，而 `merge_branch` 的枚举只命名其中两种。第三种
`WHEN NOT MATCHED BY SOURCE` **不发 `merge_branch`**，改由 `merge_branch_qualifier`
承载（取值 `not_matched_by_source`），同时发一条 `merge_branch_not_representable` 告警
说明缺席的原因。`merge_when_index` 照常给出。发一个枚举里现有的名字会让消费者按错误的
行集语义计算：`not_matched` 指的是「目标中不存在、从源插入」，而该子句写的恰恰是
「目标中存在、源中没有对应行」。

分支还决定**赋值右侧的名字解析域**，这与 Spark 一致：`MATCHED` 同时可见目标与源
（两边同名且未限定 → `ambiguous_unqualified`，不任选来源）；`NOT MATCHED` 只见源；
`NOT MATCHED BY SOURCE` 只见目标，其中出现源别名限定的引用在 Spark 中无法解析，
Core 记 `dangling_column_ref_dropped` 而不产出来源边。如果写入值包含标量子查询，ROOT 字段先引用该子查询的稳定 scope
输出，再由 scope 链展开到物理字段；不会把子查询内部字段误绑定到 `USING` scope。
标量子查询中引用 MERGE 目标行的相关字段会作为目标表的物理自引用保留，并出现在
`source_tables` 中。

MERGE 的 ON 条件和各 WHEN 子句的条件不是输出列，放在顶层 `merge_spec`。它说明合并按哪些列配对、每个 WHEN 子句在什么条件下做什么，消费者不必回到 SQL 原文去找。`key_pairs` 只收「一个目标列 = 一个源列」的等值项；字面量钉值、对键做函数、没有限定名分不出哪一侧的列，一律原文留在 `other_on_conditions`，不做猜测。`whens[].condition` 是 `WHEN MATCHED AND ...` 里 `AND` 之后的部分：matched 但不满足这一条件的行既不更新也不插入。SQL 文本与其他表达式键一样带作者注释，受 `--strip-comments` 与注释遮蔽约束（§18）。

```json
"merge_spec": {
  "on": "`target`.`order_id` = `source`.`order_id` AND `source`.`dt` = '20260101'",
  "key_pairs": [{"target": "order_id", "source": "order_id"}],
  "other_on_conditions": ["`source`.`dt` = '20260101'"],
  "whens": [
    {"index": 0, "clause": "matched", "condition": "`target`.`dt` = '20260101'", "action": "update", "star": false},
    {"index": 1, "clause": "not_matched", "condition": null, "action": "insert", "star": true}
  ]
}
```

CTE 名按所在查询块的词法作用域绑定。例如，一个嵌套查询声明 `WITH staging AS (...)`
不会隐藏兄弟查询块中名为 `staging` 的无库名前缀物理表；后者仍会进入 `source_tables`。

### 6.2 `input_edges[]` 与 `input_source_refs[]`

`input_edges[]` 适合画结构图：

```json
{
  "source_id": "cte:order_summary",
  "source_type": "scope",
  "position": "join",
  "alias": "summary",
  "join_type": "LEFT_OUTER",
  "join_condition": "`base`.`customer_id` = `summary`.`customer_id`"
}
```

`input_source_refs[]` 适合精确绑定和追踪：

```json
{
  "input_ref_id": "input:ROOT:003",
  "source_id": "cte:order_summary",
  "source_type": "scope",
  "physical_source_ids": ["dwd.order_detail"],
  "source_resolution": {
    "status": "resolved",
    "cardinality": "single_source",
    "physical_source_tables": ["dwd.order_detail"]
  },
  "field_resolution_required": true,
  "binding_status": "resolved",
  "binding_trace": [],
  "trace_status": "complete"
}
```

同一物理表被 JOIN 两次时，不能只按表名绑定字段；应使用 `input_ref_id` 区分输入实例。

## 7. `logic_blocks[]`：SQL 处理逻辑

每个逻辑块至少有：

| Key | Value | 含义 |
| --- | --- | --- |
| `logic_block_id` | string | 可稳定引用的逻辑 ID。 |
| `logic_type` | string | 如 `join`、`filter`、`aggregate`、`group_by`、`window`、`row_expansion`。`row_expansion`：本 scope 让一行变多行的构造，每个一块——SELECT 列表里的生成函数（`subtype` 为函数名：`explode`、`explode_outer`、`posexplode`、`posexplode_outer`、`inline`、`inline_outer`、`stack`、`json_tuple`、`variant_explode`、`variant_explode_outer`，名字表依 Spark 4.0.0 `FunctionRegistry`）、`TRANSFORM … USING` 脚本（`transform`）、FROM / JOIN 关系上的 UNPIVOT（`unpivot`）；`raw_expression` 为原文，id 为 `logic:<scope>:row_expansion:<n>`。LATERAL VIEW 仍是自己的 `lateral_view` 块，不重复发；未登记的表函数（自定义 UDTF）工具认不出，不发。新增取值，`schema_version` 不变。 |
| `raw_expression` | string/null | 接近原 SQL 的表达式。 |
| `normalized_expression` | string/null | 便于比较和检索的规范化表达式：全部小写、空白折叠，**字符串常量也被转成小写**，只用于比较和去重，不要拿来展示。 |
| `display_expression` | string | 可选，仅当别名解析改变了文本时出现：把 `raw_expression` 里本 scope 的本地 FROM 别名改写为真实表名后的展示用表达式。字符串常量、注释、大小写和空白都保持原文。展示条件时读它；比较、去重读 `normalized_expression` / `fingerprint`。 |
| `fingerprint` | string/null | 类型加规范表达式形成的去重指纹。 |
| `fields[]` | array<object> | 表达式直接引用的字段，元素至少含 `scope` 和 `column`。 |
| `output_fields[]` | array<string> | 该逻辑生成或影响的 scope 输出字段。 |
| `input_sources[]` | array<string> | 逻辑涉及的输入 scope/物理表。 |
| `field_usage[]` | array<object> | 字段被哪个逻辑块、哪个输出使用。 |
| `expression_features` | object | 函数、运算符及 CASE/CAST/window/aggregate/UDF 等布尔特征。`functions` 只收**函数调用名**，不收 `IN` / `NOT` / `AND` 这类后面也跟括号的 SQL 关键字，字符串字面量和注释里的内容同样不算，写在类型位置的名字（`CAST(x AS DECIMAL(18, 2))` 的 `DECIMAL`）也不算；`has_udf` 为真仅当其中有一个名字函数目录放不进去。函数目录是固定名单（手写的 Spark/Hive 内置函数，加上从 `constraints-dev.txt` 锁定的 sqlglot 版本冻结下来的语法注册名），不随安装的 sqlglot 版本变化，所以同一条 SQL 在支持的各 sqlglot 版本上 `has_udf` 相同。`operators` 同样不看字符串字面量和注释（`/* rate * 100 */` 里的 `*`、`'2024-01-01'` 里的 `-` 都不算）。 |
| `final_target_columns[]` | array<string> | 该逻辑最终影响的目标字段。 |
| `comments[]` | array<string> | 该逻辑块**自身表达式内**的 SQL 注释原文。无注释时不发本键。别名注释不在块表达式内，发布在对应 `outputs[].comments` 上。 |

不同逻辑类型还会有专用 detail：

| Detail key | 内容 |
| --- | --- |
| `join_relation_detail` | `join_type`、`left_input`、`right_input`、`left_alias`、`right_alias`、`join_key_pairs[]`、`condition_filters[]`、`trace_status`、`missing_reasons[]`。区分真正的关联 key 与 ON 中附加过滤。`right_input` / `right_alias` 是本次 JOIN 加入的来源及它在这次 JOIN 里的别名——同一来源被关联多次时，每次 JOIN 各是各的别名。`left_input` / `left_alias` 是本 scope 的第一个 FROM 来源及其别名，不一定是 ON 条件实际引用的那一侧（链式自关联时 `left_alias` 取紧挨着的上一跳）；每个关联 key 真正的左右两侧以 `join_key_pairs[].left` / `.right` 为准；两侧各带 `bare`（布尔，可选）：这一侧在等式里是否就是一个裸列（`t.region = substr(u.user_id,1,2)` 的右侧是 `false`）。非裸列的等式照样记为键对，`trace_status` 与 warning 不受影响；但唯一性判定（fan-out、本体的表关系）只认右侧 `bare: true` 的键对。旧版产出没有这个字段时，读取方按键对的 `expression` 自行判断，解析不了按 `false` 处理。当该 JOIN 读取本语句自己的目标表时，另带 `target_self_reference`——引用别名，且当目标分区与引用侧分区谓词都是字面日期时给出可证明的天数偏移（`partition_offset_days`、`offset_proven: true`）；无法证明时保持 `offset_proven: false` 而不猜测。负偏移即典型的"取昨日兜底"形态——工具只陈述偏移，语义命名留给消费方。 |
| `filter_predicate_detail` | WHERE/HAVING/QUALIFY 条件拆分后的 `conjuncts[]`、字段解析、子查询依赖和分区过滤判断。合取项（及块级）的 `expression_resolution` 在语句收尾时重算：引用子查询 / CTE 别名的列，沿原样透传（`DIRECT`、单来源、不是 `*`）逐层穿到物理表，写进 `physical_source_fields`——这条条件就算那张表上的过滤。引用的列若被血缘解析为只由生成值构成（`'${dt}' AS dt`：该列输出的 `expression_resolution` 为 `resolved` / `generated`），它的 `generated_sources` 并入这条合取项的 `generated_sources`，别名算已绑定（h7-conjstatus）——与条件里直接写的字面量同一待遇；只由这类引用构成的合取项是 `resolved` / `generated`，与表列同在时是 `mixed`。一个别名只在经它的引用全部穿透或全是生成值时才算绑定：有一条两者都不是，它的 `alias_not_bound_to_input_source:<别名>` 原因就保留，即使同一别名的其他引用已经解析。UNION [ALL] 的列逐个分支照此穿（h7-untracedread）：UNION 逐行叠放各分支的行，列上的过滤放在 UNION 之上或放进每个分支挑的是同样的行，所以原样交出物理列的分支，这条条件就是那张表上的过滤；交不出的分支（常量、表达式、窗口）不记，这时引用没有全部穿透，别名原因保留、`status` 为 `partially_resolved`。持有 UNION SQL 的那一层在往下走时判断（UNION 本身带 LIMIT / OFFSET 算按其他行选行），其下没有自己 SQL 的 `union` scope 不再判；INTERSECT / EXCEPT 不穿，嵌套在 UNION 里的也不穿；UNION 里嵌套的 UNION 带 LIMIT / OFFSET 时（`a UNION ALL (b UNION ALL c LIMIT 5)`，契约把嵌套的分支摊平进同一个 `union` scope，LIMIT 管哪几支已分不出）整列不穿。途中任一层按其他行选行（窗口函数含 QUALIFY、LIMIT、OFFSET、TABLESAMPLE，或该层没有 SQL 可读）时不穿：选出的行与在表上过滤不同。这种列另记在 `after_row_selection_fields`（`[{table, field}]`，只在有时出现；新增键，`schema_version` 不变）：条件读到了这张表的这一列，但不是该表上的过滤。`predicate_type` 说明是哪个子句：`logic_type=filter` 的块上是 `where` 或 `qualify`，`logic_type=having` 的块上是 `having`。QUALIFY 块（id 为 `logic:<scope>:qualify:<n>`）在窗口函数算完之后过滤行；只列 WHERE 条件的消费者要跳过它。每个合取项带 `comments[]`，只收属于这一条的注释：它自己 `expression` 里的注释，前面再加上独占一行写在连接它的 `AND` 上方（或紧跟在这个 `AND` 后面）的注释——sqlglot 把这种注释挂在 `AND` 节点上，任何合取项的原文里都没有它，因此交给它下面那一条。行尾注释挂在该行最后一条谓词上。写在 `WHERE` / `HAVING` 本身上的注释（第一条谓词上方的 `WHERE -- 说明`）不属于任何合取项，只留在块的 `comments[]` 里。没有注释时不发该键；新增键，`schema_version` 不变。MERGE ROOT 上每个 `WHEN ... AND <条件>` 记成一个过滤块，`predicate_type` 为 `merge_when`（MERGE 的 ON 条件记在 `scopes.ROOT.joins[]`，`join_type` 为 `MERGE`，不生成 `join` 逻辑块）。`merge_when` 块另带 `merge_when_index`（等于该子句的 `merge_spec.whens[].index`；无条件的 WHEN 不生成块，所以块号不等于子句序号）。它只决定一行走哪个 WHEN 分支，不过滤语句的行：只列 WHERE 条件的消费者要跳过它，和 QUALIFY 一样。 |
| `aggregation_detail` | `group_by_items[]`、`aggregate_items[]`、`having` 及每项的表达式来源。 |
| `window_specification` | 窗口函数、`partition_by[]`、`order_by[]`、窗口后过滤和 trace 状态。写在 QUALIFY 里的窗口函数单独成一个窗口块：`output_field` 为 null（它不是输出列），`filter_after_window[]` 里是检验它的那条 QUALIFY 合取项。命名窗口（`OVER w` 加 `WINDOW w AS (...)`）先被内联，所以这里的分区和排序与直接写在 `OVER` 里相同。 |

例如，同样出现 `customer_id`，JOIN key、WHERE filter 和 SELECT 输出的用途不同；`logic_blocks` 会保留这种上下文，而不是把它们压成一个无语义字段集合。

## 8. `outputs[]`：scope 输出字段

一个输出字段的典型结构：

```json
{
  "name": "paid_amount_30d",
  "output_ordinal": 2,
  "transform": "AGGREGATE",
  "expression": "SUM(CASE WHEN pay_status = 'PAID' THEN pay_amount ELSE 0 END)",
  "expanded_expression": "SUM(CASE WHEN `dwd.order_detail`.`pay_status` = 'PAID' THEN `dwd.order_detail`.`pay_amount` ELSE 0 END)",
  "expression_type": "aggregate_expression",
  "expression_role": "metric_calculation",
  "grain_effect": "changed",
  "sources": [
    {"scope": "dwd.order_detail", "column": "pay_status"},
    {"scope": "dwd.order_detail", "column": "pay_amount"}
  ],
  "source_logic_blocks": ["logic:cte:order_summary:aggregate:002"],
  "downstream_fields": [{"scope": "ROOT", "column": "paid_amount_30d"}],
  "final_target_columns": ["mart.customer_profile_snapshot.paid_amount_30d"],
  "consumer_readiness": {"status": "ready", "blocked_reasons": []}
}
```

主要 key：

| Key | 含义 |
| --- | --- |
| `name` | 当前 scope 的输出名。 |
| `output_ordinal` | 从 0 开始的输出位置；重复字段名或 MERGE 多分支时不能只按 name 区分。 |
| `transform` | 粗粒度变换：`DIRECT`、`EXPRESSION`、`AGGREGATE`、`WINDOW`、`CONDITIONAL`、`CONSTANT`、`UNION`、`EXPAND_ALL`。 |
| `expression` | 当前 scope 中的 SQL 表达式。例外：多行 `VALUES`（如 `SELECT * FROM VALUES (...), (...) AS t(...)`、多行 `INSERT ... VALUES`；对字面量的 `INLINE(ARRAY(STRUCT(...), ...))` 或 `STACK(n, ...)`，无论写在 `SELECT` 列表还是 `LATERAL VIEW` 里，也一样）作用域的列，写成逐行取值的清单 `(<第1行>, <第2行>, …)`，每行一项、不去重——这是一列可能取的值，不是一个元组值；`sources[]` 是各行取值（去重），变换类型取各行一致的分类，不一致时为 `EXPRESSION`。单行 `VALUES` 仍是那一个值。在钉住其列的 `JOIN ON` / `WHERE` 下读取该行集时可能只看到部分行：见第 12 节的 `row_filter`。 |
| `display_expression` | 可选，仅当别名解析改变了文本时出现：把 `expression` 里本 scope 的本地 FROM 别名改写为真实表名后的展示用表达式——别名全部指向同一物理源时去掉限定符（裸列），跨多源时各列限定为真实表名。字符串常量、注释和大小写保持原文。只是展示形式，`expression` / `expression_resolution` 这两项血缘事实不受影响；mapping.md 渲染步骤表达式时优先读它。 |
| `expanded_expression` | 尽可能展开到物理来源限定名后的表达式。 |
| `expansion_truncated` | 仅为 true 时出现：该表达式在展开保护上限处被截断，文本以 `/* expansion truncated at <guard>=<limit> */` 结尾。被截断的只有文本——来源事实、链路和端到端血缘仍然完整。 |
| `expansion_limit` | 与 `expansion_truncated` 同时出现：`{guard, limit}`，停在哪道闸、停在哪个数。 |
| `expression_resolution` | 解析状态、物理/生成/行集来源、缺失原因和跨 scope trace。 |
| `expression_type` | 结构类型，如 direct、conditional、aggregate、window、arithmetic、constant、UDF。 |
| `expression_role` | 用途，如 direct projection、standardization、cleaning、metric calculation、record selection。 |
| `grain_effect` | `preserved`、`changed`、`may_change` 或 `unknown`。 |
| `sources[]` | 直接输入字段；可带 qualifier、binding scope、input ref。 |
| `source_logic_blocks[]` | 生成该字段的逻辑块 ID。 |
| `downstream_fields[]` | 消费该输出的后续 scope 字段。 |
| `target_columns[]` / `final_target_columns[]` | 当前目标和最终物理目标字段。 |
| `consumer_readiness` | 是否已具备安全下游消费所需事实；blocked 时列出原因。 |
| `merge_branch` / `merge_when_index` | MERGE 场景中字段属于哪个 WHEN 分支。`merge_branch` 在 `WHEN NOT MATCHED BY SOURCE` 上**缺席**（见 §7），`merge_when_index` 始终给出。 |
| `merge_branch_qualifier` | 枚举无法命名的 WHEN 子句种类，目前只有 `not_matched_by_source`。被枚举命名的两种分支上不出现。 |
| `comments[]` | 写在该投影上的 SQL 注释原文：别名节点自身的在前，表达式子树内其余按遍历序。无注释时不发本键。自由文本，不参与任何标识符解析——见 §18。 |

### 投影里的名字既是源列、又是前面的别名

`SELECT fee AS amt, amt AS fee FROM ods.x` 里第二个 `amt` 既可能是列 `ods.x.amt`，也可能是紧挨着前面定义的别名。
Spark 先匹配来源的列，只有没有任何输入有这个名字时才退回同层别名（原文「A local column reference takes
precedence, over a lateral column alias」，见
[Databricks 名字解析](https://docs.databricks.com/en/sql/language-manual/sql-ref-name-resolution.html)；SPARK-27561）。
工具按同一规则：Schema（或派生表、CTE 列出的列）能证明某个来源有这一列时，输出读的是这一列（`fee` ← `ods.x.amt`）。
没有任何来源有这个名字时仍然是同层别名（`SELECT a + 1 AS b, b + 1 AS c`，源表没有 `b`，`c` = `a + 1 + 1`）。
来源的列未知时（该表没有 Schema、`SELECT *` 的 CTE），照旧按别名读，同时语句带一条 `lateral_alias_ambiguous`
警告，写明是哪个名字。此前一律按别名读，所以这种形态的输出来源会变化，见 CHANGELOG 的 **Breaking** 条目。

HAVING 和 QUALIFY 按同一规则（同页原文「HAVING prefers the table column over the SELECT list alias」，QUALIFY 相同）：
`SELECT g, MAX(fee) AS amt FROM ods.x GROUP BY g HAVING amt > 0` 里，若能证明 `ods.x` 有 `amt` 列，过滤块读作
`x.amt > 0`，而不是 `MAX(x.fee) > 0`。没有任何来源有这个名字、或元数据定不下来时，仍按别名读（这里不加警告）。
ORDER BY 优先别名，不变。

### `SELECT * EXCEPT (...)`

星号的排除列表**会被应用**：被排除的列不出现在任何输出面（`columns[]` / `outputs[]` / `field_mapping_chains[]` / `end_to_end_lineage[]` / `related_metadata`）。

两点需要留意：

- 排除会改变投影**数量**，而目标 DDL 绑定是按位置做的。排除后投影数与目标列数相符时绑定会被启用；不符时整体降级为 fallback。两种变化都是修正——此前多出来的那一列会被当作真实输出列参与绑定。
- Spark 语法只允许 `EXCEPT` 一种星号修饰符。`REPLACE` / `RENAME` / `ILIKE` 是别的引擎的构造，工具不建模，只发 `star_modifier_not_supported` 告警。


### 8.1 聚合 STRUCT 成员投影

当上游输出通过 `MAX/MIN(STRUCT(...))` 或 `MAX/MIN(NAMED_STRUCT(...))` 选出一个
STRUCT，而下游继续访问其中一个成员时，`expanded_expression` 会保留聚合和成员投影，不能
压平为普通叶子字段。例如：

```sql
MAX(NAMED_STRUCT(
  'update_time', `ods.layer`.`update_time`,
  'layer_name', `ods.layer`.`layer_name`
)).layer_name
```

其输出需要同时保留：

- 完整的 `MAX(NAMED_STRUCT(...)).layer_name` 加工语义；
- `update_time` 这一选行/比较输入；
- `layer_name` 这一返回值和比较输入；
- 从外层输出回到上游聚合输出的 `scope_output_trace`。

普通非聚合 STRUCT 成员访问仍可展开为被选择的叶子字段。该区别防止消费者把“从聚合选中的
STRUCT 中取字段”误读成普通直接投影。

### 8.2 字段分类枚举

`transform` 是兼容的粗粒度分类：

| Value | 含义 |
| --- | --- |
| `DIRECT` | 直接字段投影。 |
| `EXPRESSION` | 普通表达式派生。 |
| `AGGREGATE` | 聚合表达式。 |
| `WINDOW` | 窗口表达式。 |
| `CONDITIONAL` | CASE WHEN / IF 条件表达式。 |
| `CONSTANT` | 常量或系统生成值。 |
| `UNION` | UNION 位置对齐后的输出。 |
| `EXPAND_ALL` | `SELECT *` 或 `alias.*` 未完全展开时的占位。 |

#### `WINDOW` 里混着三种角色，不要当作同一种依赖

一个窗口字段的来源，`transform` 都标成 `WINDOW`，但它们对结果值的作用完全不同：

| 角色 | `SUM(amt) OVER (PARTITION BY id ORDER BY dt)` 中 | 是否决定数值 |
| --- | --- | --- |
| 值参数 | `amt` | 是 |
| 分区键 | `id` | 否，只决定该行落在哪一组 |
| 排序键 | `dt` | 否，只决定组内次序 |

三列都会以 `transform: "WINDOW"` 出现在 `sources[]` 里。所以当一个窗口按很多列分区时，
这些列会同时成为来源——**这是如实记录**：换掉任一分区列，分组就变，窗口结果也可能变。

角色是落盘的，但它挂在**定义窗口的那一列**上，不在下游字段上。`columns[].window` 给出
`partition_by[]` 与 `order_by[]`，只有 `transform` 为 `WINDOW` 的那一列才有这个结构。

要判断某个下游字段的哪些来源属于窗口上下文，沿 `sources[]` 往上走到带 `window` 的那一列：

```
ROOT.begin_date        transform=EXPRESSION       ← 本层只有 1 个直接来源
  └ subq:s2.start_dt   DIRECT
     └ subq:s1.start_dt   EXPRESSION              ← date_add(dt, rn - 1)
        ├ subq:s0.dt   DIRECT                     ← 值来源
        └ subq:s0.rn   WINDOW   window={partition_by[15], order_by[1]}
```

`rn` 的 15 个 `partition_by` 列与 1 个 `order_by` 列是**上下文**；`start_dt` 真正的值来源是 `dt`。
注意 `begin_date` 在本层只有一个直接来源——那 16 个上下文列是 `end_to_end_lineage`
把整条链压平之后才出现的。

`row_number()`、`rank()` 这类窗口没有值参数，属于"值完全由分区与排序决定"。此时该下游字段的
值来源要到窗口之外的表达式里找——上例中就是 `date_add(...)` 里的 `dt`，它以 `DIRECT`/`EXPRESSION`
而非 `WINDOW` 出现。

这不是缺陷而是口径：分区键确实影响结果，Core 如实记录，由消费方区分"值从哪来"与
"分组/排序上下文是什么"。

`expression_type` 提供更适合新消费者的结构分类：

| Value | 含义 |
| --- | --- |
| `direct_projection` | 直接字段投影。 |
| `conditional_expression` | CASE WHEN / IF。 |
| `type_cast` | CAST 或类型转换。 |
| `function_expression` | COALESCE、TRIM、SUBSTR 等普通函数。 |
| `aggregate_expression` | SUM、COUNT、AVG、MIN、MAX 等聚合。 |
| `window_expression` | ROW_NUMBER、RANK 等窗口表达式。 |
| `arithmetic_expression` | 加减乘除等算术派生。 |
| `constant_expression` | 常量或系统值表达式。 |
| `udf_expression` | 非内置函数或 UDF。 |
| `unknown_expression` | 当前无法稳定分类。 |

`expression_role` 表示表达式在数据加工中的用途：

| Value | 含义 |
| --- | --- |
| `direct_projection` | 原样引用。 |
| `field_derivation` | 通用字段派生。 |
| `standardization` | 编码、状态或格式标准化。 |
| `cleaning` | 空值、异常值或文本清洗。 |
| `type_conversion` | 类型转换。 |
| `metric_calculation` | 指标计算。 |
| `record_selection` | 去重、排序取数等记录选择辅助。 |
| `constant_fill` | 常量填充。 |
| `unknown` | 无法从结构稳定判断用途。 |

`grain_effect` 表示表达式对行粒度的局部影响：

| Value | 含义 |
| --- | --- |
| `preserved` | 表达式本身不改变明细粒度。 |
| `changed` | 聚合等行为已经改变粒度。 |
| `may_change` | 窗口/去重等行为可能影响记录选择。 |
| `unknown` | 当前证据不足。 |

消费时不要只看 `transform`。字段解释优先组合 `expression_type`、`expression_features`、`expression_role` 和 `grain_effect`；判断整个模型粒度还必须查看 GROUP BY、窗口、DISTINCT 和 scope 上下文。

### 8.3 `field_usage[]`：输入字段被怎样使用

```json
{
  "source_id": "dwd.order_detail",
  "source_type": "physical_table",
  "used_fields": ["customer_id", "order_id", "pay_amount"],
  "used_field_details": [
    {"name": "pay_amount", "type": "decimal(18,2)", "comment": "Paid amount"}
  ],
  "used_by_logic_blocks": ["logic:cte:order_summary:aggregate:002"],
  "used_by_output_fields": ["paid_amount_30d"],
  "source_metadata": {}
}
```

| Key | 含义 |
| --- | --- |
| `source_id` / `source_type` | 直接输入的 scope/物理表身份和类型。 |
| `used_fields[]` | 当前 scope 实际使用的字段名。 |
| `used_field_details[]` | 可用时补充字段类型、注释等 Schema 详情。 |
| `used_by_logic_blocks[]` | 哪些逻辑块读取了这些字段。 |
| `used_by_output_fields[]` | 哪些 scope 输出字段直接使用了这些字段。 |
| `source_metadata` | Core 可用的通用来源元数据；没有输入时为空对象。 |

它适合回答“这张表的某个字段在当前查询块中是 JOIN key、过滤字段，还是输出表达式输入”。跨 scope 的最终目标影响仍应使用 mapping chain 或 end-to-end lineage。

### 8.4 `columns[]`：兼容性解析视图

`columns[]` 更接近解析器原始列模型，通常包含 `name`、`transform`、`expression` 和 `sources[]`，并可能保留特定变换附加值，如 `agg_function`、`case_branches`、`window` 或 UNION branches。`display_expression` 与 `outputs[]` 上的同名键规则相同。

新消费者优先读取 `outputs[]`，因为它补齐了表达式解析、逻辑块引用、下游字段、最终目标和 consumer readiness。`columns[]` 主要用于：

- 兼容早期消费者；
- 调试 parser 的原始列解析；
- 查看某些 transform 特有的附加结构。

目标字段绑定成功时，ROOT `columns[]` 还可能包含 `parsed_name`、`target_column_ordinal`、`target_field_resolution`、`target_field_corrected` 和 `target_metadata_table`，语义与端到端字段中的同名审计 key 一致。

## 9. `field_mapping_chains[]`：字段逐步变换链

这是“为什么得到这条端到端血缘”的主要证据。

```json
{
  "mapping_chain_id": "mc:001",
  "chain_id": "chain:ROOT:customer_id:position:0",
  "chain_type": "field_mapping",
  "target_scope_id": "ROOT",
  "target_field": "customer_id",
  "target_position": 0,
  "chain_status": "resolved",
  "root_source_fields": ["ods.customer_base.customer_id"],
  "final_output_fields": ["mart.customer_profile_snapshot.customer_id"],
  "ordered_steps": [
    {
      "step_no": 1,
      "scope_id": "ROOT",
      "step_type": "direct_projection",
      "input_fields": ["ods.customer_base.customer_id"],
      "output_field": "mart.customer_profile_snapshot.customer_id",
      "expression_sql": "`base`.`customer_id`",
      "expanded_expression": "`ods.customer_base`.`customer_id`",
      "transform": "DIRECT",
      "grain_effect": "preserved"
    }
  ],
  "missing_reasons": [],
  "trace_status": "complete"
}
```

关键消费规则：

- `ordered_steps[]` 按 `step_no` 表示字段从上游到目标的变换顺序；
- `root_source_fields[]` 只包含已经证明的根物理字段；
- `trace_status=incomplete` 时查看 `missing_reasons[]`，不能把链当成完整证据；
- 链上出现 `expansion_truncated: true`（附 `expansion_limit`）时，只说明 `expanded_expression` 的文本停在保护上限处；`trace_status` 和 `root_source_fields[]` 照常可信，按对应 output 的 `unexpanded_refs[]` 继续取剩余文本，同一事件在语句级 diagnostics 里是一条 `expansion_truncated` warning；
- `target_position` 用于区分同名输出和保持 INSERT 位置语义。

## 10. `end_to_end_lineage[]`：最终字段血缘

每个元素对应一个最终输出位置：

| Key | Value | 含义 |
| --- | --- | --- |
| `column` | string | 绑定后的最终目标字段名。 |
| `parsed_column` | string | SQL 原始投影名；目标 DDL 纠正字段名时与 `column` 不同。 |
| `name_is_generated` | boolean | 仅为 true 时出现：`column` 是解析器生成的占位名（如 `_col_6`，SQL 里的匿名投影）且**未**被目标元数据绑定——消费方不得把它当真实列名。绑定完成后名字是真实目标列，本键不出现，原占位名可从 `parsed_column` 回看。字段映射链的 `target_field` 同名发布处有同语义的同名键。 |
| `output_ordinal` / `target_column_ordinal` | integer | SQL 输出位置和目标字段位置。 |
| `target_field_resolution` | enum string | `ddl_position`、`schema_position` 或 `insert_column_list`。 |
| `target_field_corrected` | boolean | 是否根据目标元数据纠正了 SQL 投影名。 |
| `target_metadata_table` | string | 使用了哪张目标表元数据。 |
| `transform` | string | 最终字段的粗粒度变换类型。 |
| `expression` | string/null | 最终投影表达式。 |
| `trace_complete` | boolean | 是否已经追溯到确定来源。 |
| `trace_incomplete_reasons[]` | array<string> | 不完整原因。 |
| `physical_sources[]` | array<object> | 已证明的 `{table, column, transform}` 物理来源。 |
| `generated_sources[]` | array<object> | 常量、系统值等非物理字段来源。 |
| `rowset_sources[]` | array<object> | 窗口或行集级语义来源。 |
| `source_kind` | enum string | `physical`、`generated`、`mixed`、`rowset` 或 `unresolved`。 |
| `ambiguities[]` | array<object> | 无法唯一选择来源的位置和候选链。候选不是已证明来源。 |

### 10.1 物理来源、生成来源和行集来源

- `physical_sources`：真实表字段，例如 `ods.customer.customer_id`；
- `generated_sources`：常量、NULL、系统值等，例如固定字符串标签；
- `rowset_sources`：窗口函数等依赖行集合而非单一字段的来源；
- `mixed`：同时依赖多种来源。

### 10.2 歧义不能合并成事实

当 `trace_complete=false` 且有 `ambiguities[]` 时：

```json
{
  "column": "id",
  "trace_complete": false,
  "trace_incomplete_reasons": ["ambiguous_unqualified"],
  "physical_sources": [],
  "ambiguities": [
    {
      "scope": "ROOT",
      "column": "id",
      "candidate_count": 2,
      "candidates": [
        {"scope": "ods.customer", "column": "id", "trace_complete": true},
        {"scope": "ods.order", "column": "id", "trace_complete": true}
      ]
    }
  ]
}
```

下游不能把两个 candidate 都写入 `physical_sources`，也不能任意选一个。正确做法是保留歧义状态，并结合 `diagnostics.json` 请求 Schema、alias 或 SQL 修正。

层间一致性保证：`root_source_fields` 含 `AMBIGUOUS.<列>` 的字段映射链，其
`trace_status` 必为 `incomplete`（`missing_reasons` 含 `ambiguous_unqualified:<列>`），
与本节 `trace_complete=false` 一致——即便该链的表达式展开碰巧解析出了唯一物理来源，
那也是限定推断的产物而非已证明的归属，链层不得据此声明 complete。

## 11. `target_field_binding`：目标字段位置绑定

当提供 `--target-ddl-metadata` 时，SQL 的第 N 个投影可按目标 DDL/Schema 的第 N 个非静态分区字段绑定：

| Key | 含义 |
| --- | --- |
| `status` | `applied`、`fallback`、`not_applied` 或 `not_applicable`。 |
| `reason` | 仅 `not_applicable` 时出现：这条语句为什么没有可做的绑定。取值见下面的口径表。该状态下本对象只有 `status` 与 `reason` 两个键，其余键都不输出。 |
| `fallback_reason` | `fallback` 时必出现：这次为什么保留了 SQL 投影名。取值见下面的口径表。 |
| `method` | `ddl_position`、`schema_position`、`insert_column_list` 或 `sql_projection`。 |
| `metadata_table` / `metadata_source_file` | 采用的目标元数据和来源文件。 |
| `projection_count` | SQL 投影数量。 |
| `target_column_count` | 可绑定目标字段数量。 |
| `corrected_column_count` | 被目标元数据纠正名称的字段数。 |
| `static_partition_columns[]` | SQL 已给定值的静态分区列，不占 SELECT 投影位置。 |
| `dynamic_partition_columns[]` | 需要由 SELECT 投影提供值的动态分区列。 |
| `issues[]` | 无法应用或降级时的原因。 |

它的价值是避免 `SELECT expr AS 临时别名` 被误认为最终目标字段名，并保留纠正证据。

### 11.1 `fallback_reason` 与 `reason`：绑定为什么没做成

`status: "fallback"` 说的是"目标元数据没用上"，这些口径说的是"该去做什么"。每个取值都由
同一条记录的 `issues[]` 归类而来——具体是哪一列、差几列仍然只在 `issues[]` 里，本次归类
不改动它：

| `fallback_reason` | 含义 |
| --- | --- |
| `no_target_metadata` | 目标表元数据缺失或解析不出来，没有权威顺序可依。 |
| `projection_target_count_mismatch` | 投影列数与目标列数不一致。 |
| `target_column_names_not_unique` | 可绑定的目标列里有重名，按位置无法唯一命名。 |
| `star_projection_unexpanded` | 投影还是 `*`：缺的是来源表结构，缺口在上游而不在目标 DDL。 |
| `insert_column_list_unknown_column` | `INSERT` 列清单里有目标元数据没有声明的列——要么 DDL 过期，要么语句写了不存在的列。 |
| `unsupported_statement_kind` | 该语句种类没有本契约建模的位置写入语义。 |
| `other` | 本枚举尚未命名的原因，此时读 `issues[]`。 |

`status: "not_applicable"` 不是缺口：没有东西缺失，也不需要补任何元数据。它替代了从前
"整块不输出"的做法——本来就没有绑定可做的语句现在把这件事说出来，而不是留一个缺键：

| `reason` | 含义 |
| --- | --- |
| `ctas_defines_columns` | CTAS：建表即定列。 |
| `merge_target` | MERGE：目标列在本机制之外解析。 |
| `directory_target` | 写入文件路径，没有目标表。 |
| `no_write_target` | 这条语句没有写入目标。 |

## 12. `task_dependencies` 与 `related_metadata`

### 12.1 `task_dependencies`

```json
{
  "upstream_tasks": [
    {
      "dependency_id": "taskdep:upstream:001",
      "direction": "upstream",
      "task_id": "task-1001",
      "task_name": "order_detail_daily",
      "dependency_type": "declared",
      "dependency_table": null,
      "source": "task_info.meta.upstream_tasks",
      "source_file": "customer_profile_daily.json",
      "raw_record": {}
    }
  ],
  "downstream_tasks": [],
  "source_summary": {
    "source_format": "task_info_meta",
    "upstream_count": 1,
    "downstream_count": 0,
    "has_declared_task_dependencies": true
  }
}
```

这里的任务依赖来自输入任务 JSON 声明，不等同于解析 SQL 推导的表依赖。知识图谱可以分别建立
“任务依赖边”和“表/字段血缘边”。`source_file` 保留来源证据但不暴露机器身份：单任务文件只记
文件名，批量目录则记相对输入根目录的 POSIX 风格路径。

### 12.2 `related_metadata`

- `input_tables`：key 是输入表名，value 包含 `column_details[]`（**本任务使用的**字段
  子集，不是全表；仅被 `COUNT(*)` 等行集依赖引用的表其列表为空）、字段类型/注释、
  `metadata_complete`，以及 `table_column_count`（schema 中该表的**全表列宽**，
  schema 不识该表时缺席——有了它读者才能区分"用了少数几列"和"表的全宽"）；
- `output_tables`：key 是目标表名，value 为对应目标元数据——`--schema` 认识该表时用它，否则回落到 `--target-ddl-metadata` 提供的目标表 DDL/Schema 元数据（字段 `type`/`comment` 取自其中，只保留本语句实际写出的列；表级的 `full_table_name`/`source_file`/`structure_source` 进 `table_metadata`）；新增键 `metadata_source` 说明这份元数据来自哪一侧，取值 `schema` 或 `target_ddl`，两侧都没有时该键缺席；
- `declared_columns`：元数据声明的**全部字段**，按 DDL 顺序，每项为
  `{name, type, comment, used}`——`used` 为 `true` 表示该列在本语句的 `column_details[]`
  里（输入表即本语句读到、输出表即本语句写出）。元数据不认识这张表时该键**缺席**（不是空
  数组）：「没人描述过这张表」与「这张表没有字段」是两回事。`column_details[]` 保持原样，
  仍是使用子集；注释的脱敏与元数据补丁与 `column_details[]` 完全一致，两份列表出自同一批
  字段对象；
- `metadata_complete`：表示调用方提供的元数据是否足以覆盖已知字段，不表示真实 catalog 永远完整。元数据认识这张表、却与本语句写出的列名一个都对不上时，`column_details[]` 为空，`metadata_complete` 为 `false`（描述了零个写出列，不算覆盖），`metadata_source` 仍说明是哪一侧回答的，并附加键 `metadata_note: "no_output_column_matched"`——「读到了 DDL 但一列都没对上」与「没人提供元数据」是两种状态，修法不同。

每张表的 `table_metadata` 是**开放对象**，只在元数据描述了表级事实时出现，additive：

| Key | 含义 | 来源键（依次尝试） |
| --- | --- | --- |
| `table_name_cn` | 表的中文名/可读名 | `table_name_cn`、`name_cn`、`table_alias`、`table_comment`、`comment` |
| `table_desc` | 表的描述 | `table_desc`、`description`、`desc`、`comment` |
| `domain` | 业务域 | `domain`、`buzi_domain`、`业务域` |
| `domain_path` | 业务域路径 | `domain_path`、`buzi_domain_tree_names` |
| `project` / `project_code` | 项目名 / 项目编码 | `project`、`project_name` / `project_code` |
| `owner` | 负责人（用户名） | `owner`、`owner_name` |
| `table_label_layer` | 分层 | `table_label_layer`、`layer`、`data_layer`、`data_level` |
| `physical_type` | 物理类型 | `physical_type`、`table_physical_type` |
| `is_partitioned` | 是否分区表（布尔） | `is_partitioned`、`is_partition` |
| `full_table_name` / `source_file` / `structure_source` | 目标表 DDL/Schema 导出的来源标识 | 仅 `--target-ddl-metadata` 回答时出现 |

隐私：含 `@` 的值（邮箱，例如导出里的 `tbl_pic`）在加载时被丢弃，任何产物都不会带上；
时间戳与质量率不是"这张表是什么"的事实，同样不进 `table_metadata`。

`parse --metadata-patch <file>`（可重复）把一份**人工确认过的**元数据补丁应用到本节：补丁里的
列注释覆盖 schema 与目标 DDL 给的注释（补丁优先），表级事实并进 `table_metadata`。两处都是
additive 且**带标记**的——被补丁写过的列多一个 `comment_source: "patch"`，被补丁写过的表多一个
`table_metadata.patch_applied: true`，`field_usage[].used_field_details[]` 与
`field_usage[].source_metadata` 同步同样的注释与标记。没传补丁时这两个键都不出现：一条没有
`comment_source` 的注释就是元数据本来的注释。补丁文件格式见
[输入格式](input-formats.md)，补丁键在语料里没有对应表/列时只报告不报错。

来源引用（`scopes[].columns[].sources` 等处）的补充键 `rowset`：仅为 true 时出现，
表示该 `column="*"` 引用是 **行集依赖**（`COUNT(*)`、`ROW_NUMBER()` 等零列读取的
表达式）——它不代表"全部列流动"；后者是 `SELECT *` 无法展开时的回落星号（无此键）。
消费方不得把带 `rowset` 键的星号当成列使用。

读取常量行集（多行 `VALUES`，或对字面量的 `INLINE` / `STACK`）的来源引用可能带 `row_filter`
键：`{scope, rows, conditions}`。当读取它的 `SELECT` 在 `JOIN ... ON` 或 `WHERE` 里把该行集的
列钉成字面量（`g.kind = 'TypeA'`、`g.kind IN ('A', 'B')`）时出现：`scope` 是行集 scope，`rows`
是这次读取能看到的行（从 1 起，按行集列 `(<第1行>, <第2行>, …)` 表达式的顺序），`conditions`
是起作用的合取项。经由该引用的血缘（`root_source_fields`、`end_to_end_lineage`、读取方输出的
`expression_resolution` 与 `expanded_expression`）只保留这些行提供的值；行集 scope 本身仍保留
全部行。只认顶层 `AND` 合取项中形如 `<别名>.<列> = <字面量>` 或 `<别名>.<列> IN (<字面量>…)`
的条件；ON 里的条件只对 JOIN 不保留的一侧起作用（`INNER JOIN` 的任一侧、`LEFT JOIN` 的被连接
一侧；`RIGHT` / `FULL` 从不）；静态判断不了的单元格或比较保留该行。条件只作用于绑定在本 `SELECT` 的引用（标量或 `IN` 子查询再次读取该行集时看到全部行；子查询里对外层别名的关联引用仍被过滤），经过一个本身已被过滤的中间层读取时只算该层的行。没有任何行满足的条件保留
全部行，并加一条 `constant_row_filter_matches_no_row` 警告，而不是把血缘清空。

## 13. `scope_profile`：适合 AI 检索的确定性简表

`scope_profile.steps[]` 每项包含：

| Key | 含义 |
| --- | --- |
| `scope_id` / `name` / `kind` / `role` | 查询块身份和结构角色。 |
| `operations[]` | 该 scope 出现的操作，如 `join`、`filter`、`aggregate`、`window`。MERGE ROOT 上的 `WHEN ... AND <条件>` 记为 `merge_when` 而不是 `filter`：它们决定源行走哪个分支，不删行。 |
| `direct_inputs[]` | 直接输入的 scope 或物理表。 |
| `direct_source_tables[]` | 当前 scope 直接读取的物理表。 |
| `physical_source_tables[]` | 穿透上游 scope 后涉及的全部物理表。两个列表用同一个判定：不是本语句 scope 的名字就是表，带不带库名都算；在任务级文档里，同一脚本中更早的语句定义的临时视图或缓存关系是会话关系，两个列表都不收（它仍在 `direct_inputs` 里）。 |
| `output_columns` | 输出字段数。 |
| `logic` | joins、filters、aggregations、window functions、CASE、DISTINCT、UNION 等简明结构。MERGE ROOT 的 WHEN 条件列在 `merge_when_conditions` 下（没有时不发该键），不进 `filters`。 |
| `business_summary` | 基于结构模板生成的确定性摘要；不应当作完整业务定义。 |

用于 RAG 时，可以先索引 `scope_profile` 和 `end_to_end_lineage`；只有命中任务后再加载完整 `scopes`，减少上下文体积。

## 14. `diagnostics`：Lineage 内的质量摘要

```json
{
  "fallback_used": false,
  "warning_count": 3,
  "warning_types": {"magic_number": 1, "filter_in_join_on_clause": 1},
  "lineage_fact_gap_count": 0,
  "lineage_fact_gap_types": {},
  "lineage_fact_gap_samples": [],
  "stats": {"scope_count": 6, "join_count": 2},
  "full_diagnostics_file": "diagnostics.json"
}
```

它只用于快速筛选。需要完整 warning 和所有事实缺口时，读取同目录 [`diagnostics.json`](diagnostics-json.md)。

## 15. 常见使用场景和读取路径

| 场景 | 建议读取 |
| --- | --- |
| 表级影响分析 | `source_tables`、`target_table` |
| 字段级影响分析 | `end_to_end_lineage[].physical_sources`、`column` |
| 解释指标计算方式 | ROOT `outputs[]` → `field_mapping_chains[]` → 相关 `logic_blocks[]` |
| 查询某字段在哪里过滤 | `scopes.*.logic_blocks[logic_type=filter].fields[]` |
| 找 JOIN key | `logic_blocks[].join_relation_detail.join_key_pairs[]` |
| 判断是否改变粒度 | `outputs[].grain_effect`、`aggregation_detail`、`window_specification` |
| 构建知识图谱 | scope graph + task dependencies + end-to-end physical source edges |
| 给 Agent 构建任务摘要 | `scope_profile` + `end_to_end_lineage` + diagnostics summary |
| 回答“为什么不确定” | `trace_incomplete_reasons`、`ambiguities`、`diagnostics.json.lineage_fact_gaps` |

## 16. 查询示例

列出目标字段及物理来源：

```bash
jq -r '.end_to_end_lineage[] |
  [.column, (.physical_sources | map(.table + "." + .column) | join(",")), (.trace_complete|tostring)] |
  @tsv' lineage.json
```

列出所有 scope 和直接依赖：

```bash
jq -r '.scopes | to_entries[] | [.key, .value.kind, (.value.depends_on|join(","))] | @tsv' lineage.json
```

列出所有过滤表达式：

```bash
jq -r '.scopes | to_entries[] as $scope |
  $scope.value.logic_blocks[]? |
  select(.logic_type == "filter") |
  [$scope.key, .logic_block_id, .raw_expression] | @tsv' lineage.json
```

Python 消费并校验：

```python
import json
from pathlib import Path

from scope_lineage import validate_lineage_document

document = json.loads(Path("lineage.json").read_text(encoding="utf-8"))
validate_lineage_document(document)

for field in document["end_to_end_lineage"]:
    if not field["trace_complete"]:
        continue
    sources = [f'{item["table"]}.{item["column"]}' for item in field["physical_sources"]]
    print(field["column"], sources)
```

除 JSON Schema 形状校验外还有两层校验，回答不同的问题：

- `validate_cross_references(document)`：引用的每个 id 是否都存在（返回违例列表）。语句文档里检查
  `scope_graph.edges`、`columns[].sources[].scope`、每个 scope 的 `depends_on` 和 `joins[].left_scope` /
  `right_scope`（须是 scope 或 scope_graph 节点；MERGE 的目标表可以作 join 的一侧）、
  `source_type` 为 `scope` 的 `input_edges[].source_id`（须是 scope），以及
  `outputs[].source_logic_blocks`（须是同一 scope `logic_blocks` 里的 id）。任务文档另外检查
  `end_to_end_lineage` 的 `value_sources`、`row_membership_sources`、`value_condition_sources`、
  `window_context_sources` 里每个 `source_state` 都是 `table_state_graph` 的节点；
- `validate_contract_invariants(document)`：**多路径推导的同一事实是否互相一致**——
  链层与 e2e 层的追溯完整性、物理来源与 `source_tables` 的包含关系、哨兵值语义等。
  各层单独看都合理但合取矛盾的缺陷（如 AMBIGUOUS 根链声明 complete）只有这层能抓住。
  任务文档除了逐个检查内嵌的语句文档，还检查自己的 `end_to_end_lineage`：`trace_complete: true`
  的行，其 value / row_membership / value_condition 来源里不能出现 `table` 为 `UNKNOWN` 或
  `AMBIGUOUS` 的条目——占位名只能出现在声明追溯不完整的行里。

命令行一次跑全三层（对已有产物做存量体检）：

```bash
scope-lineage validate --lineage /path/to/corpus
```

有任何违例时逐条打印并以非 0 退出。

## 17. 安全消费规则

1. 先检查 `schema_version`、`parse_status` 和 `syntax_status`；
2. `parse_status=failed` 时，空 `scopes` 不代表 SQL 没有血缘；
3. `syntax_status=recovered` 时必须展示恢复风险；
4. `trace_complete=false` 的字段不能进入“已证明血缘”集合；
5. `ambiguities[].candidates` 是候选，不是多来源事实；
6. `generated_sources` 不应伪装成物理表字段；
7. 缺 Schema 时，`SELECT *` 可能保留 `EXPAND_ALL`/`*` 降级表示；
8. 完整质量判断必须配对读取同次运行的 `diagnostics.json`；
9. 1.x 消费者必须容忍新增可选字段；删除、改名或语义改变需要升级 major。

写盘前 Core 会执行 JSON Schema 和交叉引用校验：悬空 scope、字段或图边不会被发布成成功产物。

## 18. SQL 注释：采集范围与隐私

注释是**作者写给人看的文字**，不是 SQL 事实。契约默认采集它，因为它常常是一条语句里语义密度最高的部分；同样因为如此，它也可能带出该语句本身从不陈述的信息。

### 18.1 四处采集点

| 契约位置 | 采集自 | 空值表现 |
| --- | --- | --- |
| `statement_comments[]` | 语句顶层节点上的注释，即头部注释块；外加并入的脚本头部注释块 | 恒存在，空时为 `[]` |
| `script_comments[]`（仅契约 2.0 任务文档顶层） | 第一条写入语句**之前**那些未建模语句（`SET`、`USE`、`ADD JAR`、`CREATE TEMPORARY FUNCTION`、`DROP/CREATE TABLE IF NOT EXISTS` 等）上的注释 | 恒存在，空时为 `[]` |
| `scopes.<id>.outputs[].comments[]` | 该投影表达式子树内的注释，别名节点自身优先；MERGE 的输出取该赋值的注释（`UPDATE SET` 取整个 `目标列 = 值`，`INSERT ... VALUES` 取对应的值） | 无注释时不发该键 |
| `scopes.<id>.logic_blocks[].comments[]` | 该逻辑块自身表达式内的注释 | 无注释时不发该键 |
| `scopes.<id>.logic_blocks[].filter_predicate_detail.conjuncts[].comments[]` | WHERE / HAVING 一个合取项的注释：它表达式里的，加上写在连接它的 `AND` 上方的 | 无注释时不发该键 |

脚本头部注释块是最常被问到的那段话——「这个任务到底干什么」——而它通常写在 `SET` 之上。`SET` 不被建模，于是这段话本来谁也收不到。它被采集一次，发在两处：任务文档顶层的 `script_comments[]`（一个任务只说一遍，多条写入不会被读成每条都有这段说明），以及第一条写入语句的 `statement_comments[]`（单独读一条语句的消费者也能看到）。写在两条写入语句**之间**的注释不适用本规则：它已经挂在它上方的那条写入语句上，搬走就会张冠李戴。

四处都做同一套规范化：去首尾空白、丢弃空串、合并**相邻**重复。只合并相邻重复——同一句话写在 CASE 的两个分支上是关于两个分支的两条事实，跨列表去重会把它说成作者只写了一次。

字符串字面量与反引号标识符里的 `--`、`/* */` 不会被当成注释：`WHERE note = '-- not a comment'` 是普通 Spark SQL，看不见引号的实现会把作者的数据当成作者的批注发布出去。

### 18.2 注释不是事实

消费者不应把注释当作可校验的血缘证据：

1. 注释不参与表名、字段名解析，也不改变任何结构判定；
2. 注释与元数据里的列注释可能互相矛盾——两者分别发布，产物不替作者裁决；
3. 派生视图（`semantic.json` / `semantic.md`）里的注释一律带 `SQL注释` 标签并原样引用，且**不放进代码片段**：代码片段在那份文档里的语法含义是「逐字的 SQL 标识符或表达式」。

### 18.3 默认遮蔽联系方式

注释里最常见的个人信息是联系方式，**默认开启遮蔽**：解析阶段就把注释文本里的三类形态替换掉，句子的其余部分原样保留。

| 形态 | 替换为 | 说明 |
| --- | --- | --- |
| 邮箱地址 | `<email>` | 按地址本身可用的字符界定，不吞掉紧邻的中文或标点 |
| 手机号 | `<phone>` | 中国大陆 `1[3-9]` 开头的 11 位号码，以及 `+86 138...` 这类国际写法：国家码加号码共 9–15 位，后面不能紧跟数字；号码段正好是 8 位日期（`T+1 20260802`、`UTC+8 20260802`）不遮 |
| 身份证号 | `<id>` | 18 位（末位可为 `X`）或 15 位形态，且中间的出生日期须是真实日期、出生年在 1900 到当前年之间；第 18 位校验码不校验 |

遮蔽发生在**采集时**，作用于注释文本本身，因此上述各个注释键和渲染表达式（如 `logic_blocks[].raw_expression`）里内联的那一份得到的是同一份已遮蔽文本；`task_meta.description` 同样过一遍——它也是人写的自由文本。

**元数据里的注释走同一条规则（E1）**：`--schema` / `--target-ddl-metadata` 读进来的列注释与表级文字也是人写的、也随产物发布，因此在 `related_metadata` 组装处一次性过同一个遮蔽——`related_metadata.*.column_details[].comment`、`declared_columns[].comment`、`table_metadata.table_desc` / `table_name_cn`，以及 `scopes[].inputs[]` 里同源的那一份（`used_columns[].comment`、`source_metadata`）。`--no-redact-comments` 同时关掉这两类。`table_metadata` 的其余键（业务域、项目、负责人、分层、来源文件）是导出侧的标识与分类，不做改写——改一位数字是损坏事实，不是保护人。

**人工确认回写的注释也一样**：`--metadata-patch` 里的 `columns[].comment` 与 `tables[].table_name_cn` / `table_desc` 在读入补丁时就过一遍同一个遮蔽。补丁是在解析之后才覆盖上去的，若不在此处遮蔽，唯一逃过遮蔽的就恰好是人工写下的那条注释——而复核文件正是有人会顺手写上联系方式的地方。`--no-redact-comments` 同样关掉它。

SQL 表达式本身不被改动：`WHERE id_no = '110101199003078219'` 是这条语句操作的数据，改了就改变了 SQL 的含义。

**遮蔽是形态匹配，不是识别，也不保证穷尽。** 写法稍有不同的号码会漏过去（分隔符、全角数字、写成文字的地址），而一串业务编码只要恰好符合身份证形态（6 位非零开头的地区码 + 合法出生日期）也会被遮掉——位数本身不构成形态，所以 `123456789012345` 这样的流水号原样保留。它降低误发概率，不构成合规保证；要求"注释绝不出境"时用 §18.4 的整体关闭。

契约不因此新增任何键：被遮蔽的注释仍是一条注释，`<email>` 就是这条注释的原文。

需要原文时关闭遮蔽：

```bash
scope-lineage parse --sql-file task.sql --out out/ --no-redact-comments
```

### 18.4 关闭采集

```bash
scope-lineage parse --sql-file task.sql --out out/ --strip-comments
```

`--strip-comments` 在解析阶段整体丢弃注释：上述各个键随之为空或缺席，**并且**渲染表达式（如 `logic_blocks[].raw_expression`）里内联的那一份也一并消失。它是一个完整的开关，不是只清空新键的半开关。它与 `--no-redact-comments` 相互独立：注释都丢了，也就没有什么可遮蔽的。

需要注释进入产物但不希望它离开本地时，正确做法是限制产物的流转范围，而不是依赖消费者自觉跳过这些键。
