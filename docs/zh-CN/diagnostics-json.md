[English](../en/diagnostics-json.md) | 中文

# `diagnostics.json` 输出契约与字段说明

本文说明**语句级**诊断（`schema_version: "1.0"` 的形状）。自 0.2.0 起对外写出的
diagnostics.json 是任务级汇总（`schema_version: "2.0"`）：按任务聚合并包含
`analysis_status`、`metadata_coverage`，以及 `statement_diagnostics.<statement_id>`
——每个条目就是本文描述的语句级形状；参见
[Task Lineage 2.0](task-lineage-v2.md) 及
`scope_lineage/schemas/diagnostics-v2.schema.json`。

## 1. 它解决什么问题

静态 SQL 解析不可能在所有输入上都得到唯一、完整的答案。常见原因包括：

- `SELECT *` 缺少 Schema，无法知道实际字段集合；
- 同名字段来自多个 JOIN 输入，SQL 又没有 qualifier；
- alias 没有绑定到唯一输入；
- 上游 scope 没有输出被引用字段；
- 平台 SQL 使用了恢复解析或自定义语法；
- 表达式只解析到逻辑 scope，还没有证明最终物理来源。

`diagnostics.json` 用于保存这些边界。它让下游区分：

- **已证明事实**：可以进入知识图谱和自动影响分析；
- **可用但有提醒**：血缘存在，但值得治理或人工关注；
- **事实缺口**：不能生成确定结论，需要补 SQL、Schema、alias 或解析能力。

它与同目录 `lineage.json` 来自同一次 parse，必须配对消费。

权威 Schema：

```text
scope_lineage/schemas/diagnostics.schema.json
```

## 2. 顶层 key/value

| Key | Value 类型 | 必填 | 含义 |
| --- | --- | --- | --- |
| `schema_version` | string | 是 | 语句级形状固定为 `1.0`。 |
| `fallback_used` | boolean | 否 | 是否使用了解析降级路径；缺省等价于 `false`。它不是“结果一定错误”，但要求进一步检查 warning 和 Lineage 状态。 |
| `warnings` | array<object> | 否 | 完整警告清单；缺省或空数组表示没有 warning。 |
| `stats` | object | 否 | SQL 结构统计，用于复杂度索引和质量观测。 |
| `lineage_fact_gaps` | array<object> | 否 | 无法形成确定血缘事实的完整缺口清单。 |

成功且无 warning/缺口的最小文件可以只有：

```json
{
  "schema_version": "1.0",
  "stats": {
    "scope_count": 2,
    "physical_table_count": 1
  }
}
```

可选 key 不出现与值为空语义相同。例如没有 `warnings` 不表示文件生成失败。

## 3. `warnings[]`：提醒和治理信号

每个 warning 至少包含：

| Key | Value | 含义 |
| --- | --- | --- |
| `type` | string | 稳定的机器可分组类型。 |
| `scope` | string | 发生 warning 的 scope ID；全局问题可能使用特殊标识。 |
| `msg` | string | 面向人的证据说明，通常包含相关字段或表达式片段。 |

示例：

```json
{
  "type": "star_not_expanded",
  "scope": "ROOT",
  "msg": "SELECT * could not be expanded: no schema; missing_schema_sources=ods.raw_events"
}
```

### 3.1 Warning 与事实缺口的区别

- warning 表示“需要注意”，不一定阻断字段血缘；
- fact gap 表示某项来源事实没有被证明，必须限制下游自动化；
- 同一个任务可以既有 warning，又没有 fact gap。例如 magic number 不会阻止追溯字段来源；
- `star_not_expanded` 会降低字段完整性，但表级来源仍可能有效。

### 3.2 常见 warning 类型

实际类型会随 1.x 增加，消费者应按字符串容忍新类型。常见类型包括：

| Type | 说明 | 建议动作 |
| --- | --- | --- |
| `star_not_expanded` | 缺少 Schema 或无法确定来源列，`SELECT *` 没有展开。 | 补源表 Schema；字段级覆盖率不要按完整计算。 |
| `star_except_column_not_found` | `SELECT * EXCEPT (...)` 排除了一个该星号并不产出的列。sqlglot 接受这种写法，Spark 会分析失败。 | 修正 SQL；该语句在 Spark 上跑不通，血缘按「排除不生效」给出。 |
| `star_modifier_not_supported` | 星号带了 `REPLACE` / `RENAME` / `ILIKE`。Spark 语法只允许 `EXCEPT`（`SqlBaseParser.g4`：`ASTERISK exceptClause?`），其余是别的引擎的构造，sqlglot 的基类解析器一律接受。 | 修正 SQL；工具不建模这些修饰符，展开按无修饰符处理。 |
| `star_modifier_not_applied` | 星号带了 `EXCEPT`，但该星号本身没能展开（缺 Schema），排除因此无从施加。 | 补源表 Schema；占位列代表「全部列」，其中仍含本应被排除的列。 |
| `unresolved_alias` | 表达式 qualifier 没有绑定到输入。 | 检查 SQL alias、自定义语法或解析支持。 |
| `duplicate_alias` | 同一 scope 重复使用 alias，字段来源可能歧义。 | 修正 SQL，或结合字段/Schema 证据消歧。 |
| `column_not_found` | 字段不在任何已知来源中（表达式里的子查询：既不在它自己的来源里，也不在按 Spark 外层引用规则逐层找到的外层查询来源里）。 | 检查字段名和 Schema 完整性。 |
| `ambiguous_unqualified` | 未限定字段匹配多个输入。 | 给 SQL 字段增加 qualifier；不得任选来源。 |
| `lateral_alias_ambiguous` | 投影里的名字和同一 SELECT 里更早的别名同名，按别名读了；但有个来源的列未知，可能也有这一列，而 Spark 会先读源列。`msg` 写明列名。 | 给该来源补 Schema（或在 SQL 里给列加限定）；证明有这一列后，输出读源列。 |
| `constant_row_filter_matches_no_row` | `JOIN ... ON` 或 `WHERE` 把常量行集（多行 `VALUES`，或对字面量的 `INLINE` / `STACK`）的列钉成字面量，但这次读取能看到的行没有一行满足；`msg` 写明条件、行集 scope 与别名。为免把字段血缘清空，保留该读取能看到的全部行，不设 `row_filter`。 | 对照行集的取值检查条件（常见原因是笔误或过时的码值）；条件对上之前，该字段的常量来源是个超集。 |
| `merge_delete_ignored` | `WHEN ... THEN DELETE` 是行级操作，不产出 `ROOT` 输出字段；`msg` 指明它来自 `MATCHED` 还是 `NOT MATCHED BY SOURCE` 分支。 | 无需处理；字段级覆盖率不要把该分支算作缺失。 |
| `merge_branch_not_representable` | 该写入来自 `WHEN NOT MATCHED BY SOURCE`——Spark 三种 WHEN 子句中的第三种，契约 1.0 的 `merge_branch` 枚举只命名两种。 | 读 `merge_branch_qualifier` 取子句种类；不要把 `merge_branch` 的缺席理解为「这不是一条 MERGE 写入」（语句种类见顶层 `stmt_kind`）。 |
| `identifiers_quoted_for_parse` | 列名与 SQL 关键字撞名（如 `not`、`like`、`out`、`using`）且原文未加引号，工具为完成解析给这些标识符补了反引号；`msg` 列出补引号的全部标识符。 | 无需处理，血缘正常。建议在源 SQL 中给这些列名加引号，避免依赖工具修补。 |
| `parameter_names_quoted_for_parse` | 表名的一部分里嵌着调度参数（`db.src_${region}`、`db.${p}_src`），sqlglot 无法把它读成一个名字；工具为完成解析把整段加了反引号（`` db.`src_${region}` ``），表 id 因此保留参数原样，按下文「表名里还留着调度参数」报告。`msg` 列出补引号的全部名字。只在名字位置（带点的名字，或紧跟 `FROM` / `JOIN` / `TABLE` / `INTO` / `VIEW`）改写，值里的 `${...}` 不动。 | 无需处理此条；按 `input_incomplete` 提供参数已替换的 SQL 重跑。 |
| `task_template_sql_used` | 任务 JSON 带调度模板（`meta.task_sql`），`parse` 读的是模板而不是运行实例（`meta.sql`）。表名里的参数，参数表（`meta.task_parameters`）给了标识符的值、代入后每张表都还在且语法没有变差的，按记号代入（字符串和注释里的同名参数不动）；`bound_parameters` 是 `{参数名: 代入处数}`，`msg` 同样写出，一个都没代入时为空对象。没代入的参数照下文「表名里还留着调度参数」报告。`semantic packet --tasks` 按这一条决定材料包读模板还是实例。 | 无需处理。参数在表名之外还裸用（不在字符串里）时也会被代入，代入处数比表名里的多时，到 SQL 里核对。要读实例，用 `parse --instance-sql`。 |
| `multi_table_insert_split` | 只在任务文档里出现。sqlglot 解析不了 Hive 的 FROM 开头多表写入（`FROM src INSERT ... SELECT ... INSERT ... SELECT ...`），工具在解析前把它改写成每个目标一条 `INSERT ... SELECT <投影> FROM <共享 FROM> <该分支的子句>`；`statement_id` 是其中第一条，`msg` 列出目标表。语句编号、`table_state_graph` 和行号都按拆开后的语句计；脚本行数不变。 | 无需处理，每个目标都有自己的血缘。对照源脚本数语句时，按每个目标一条计。 |
| `session_scoped_relations_present` | 本脚本产出了只存活于会话、不落存储的关系（`TEMP VIEW` / `GLOBAL TEMP VIEW` / `CACHE [LAZY] TABLE` / `TEMPORARY TABLE`），`msg` 列出全部关系名。 | 按 catalog 对账前，先把这些关系从 `final_table_states` 和表级覆盖统计里排除；字段血缘本身有效，两跳各自保留。 |
| `filter_in_join_on_clause` | JOIN ON 中包含常量比较等行过滤。 | 影响逻辑解释时区分 join key 与 condition filter。 |
| `join_keys_not_split` | JOIN 的等值键无法从 ON 条件中拆分（限定符无法分边的自连接、`ON TRUE` 等），按原文保留连接条件。 | 改读该 join 的 `condition_expression` / mapping.md §6「连接条件（未拆分）」行，不要把空键列表当作「无连接键」。 |
| `magic_number` | 表达式包含缺少解释的数值常量（类型参数不算，如 `DECIMAL(18, 2)` 的精度）。 | 上层业务知识生成时请求口径说明。 |
| `complex_aggregate_with_case` | 聚合中嵌套 CASE。 | 指标解释应保留 CASE 分支，不只记录 SUM/COUNT。 |
| `duplicate_table_in_union` | 同一物理表是多个 UNION 分支的 **FROM/JOIN 来源**。只被某个分支的过滤子查询读到（如 `NOT EXISTS`）不计入；`EXCEPT` / `INTERSECT` 也不计入，两侧读同一张表是反连接/半连接的集合写法。 | 确认分支是否复制后忘记换来源；反连接排重是正常写法，不再触发。 |
| `expansion_truncated` | 表达式展开撞上保护上限（`max_chars` 或 `max_substitutions`），`expanded_expression` 被截断并以 `/* expansion truncated at <guard>=<limit> */` 结尾；`msg` 给出字段、闸门和数字。来源事实完整，因此它是 warning 而不是缺口。 | 需要完整文本时沿该 output 的 `unexpanded_refs[]` 继续展开；`max_substitutions` 可用 `parse --expansion-limit N` 重跑。不要据此判定血缘不完整。 |
| `target_field_binding_fallback` | 目标字段权威绑定没有完整应用。 | 查看 `lineage.json.target_field_binding.issues[]`。 |

warning 不是固定封闭枚举；机器处理应对已知类型设策略，对未知类型保留并展示。

## 4. `stats`：解析结构统计

公开 Core 当前常见统计：

| Key | Value | 含义与价值 |
| --- | --- | --- |
| `scope_count` | integer | 逻辑 scope 与物理来源节点总规模。 |
| `physical_table_count` | integer | 物理输入表数量。 |
| `cte_count` | integer | CTE 数量。 |
| `subquery_count` | integer | 子查询数量。 |
| `union_count` | integer | UNION scope 数量。 |
| `union_branch_count` | integer | UNION 分支数量。 |
| `max_depth` | integer | scope 依赖最大深度。 |
| `case_when_count` | integer | CASE WHEN 数量。 |
| `window_function_count` | integer | 窗口函数数量。 |
| `join_count` | integer | JOIN 数量。 |
| `aggregate_function_count` | integer | 聚合函数数量。 |

这些值可以用于检索排序和复杂度分桶，例如优先让 Agent 分析 `max_depth` 高、JOIN/UNION 多的任务；它们不能单独证明 SQL 风险或业务重要性。

## 4.5 先看 `metadata_coverage`，再看 `lineage_fact_gaps`

> **本节只适用于契约 2.0。** v1 的 `diagnostics.json` 只有 `schema_version`、`warnings`、`stats`
> 和（存在缺口时的）`lineage_fact_gaps`，**没有** `metadata_coverage` 与 `analysis_status`——
> 在 v1 产物里找这两个键会一无所获。v1 下判断"缺口是不是元数据造成的"，读 `lineage.json` 的
> `related_metadata.input_tables[*].metadata_complete`。

**这是读 2.0 诊断文档的必要顺序，不是建议。**

字段级缺口不区分原因：工具解析不了某种 SQL、和这次运行根本没拿到源表的列，产出的记录**长得一模一样**
（`missing_reasons: ["no_physical_source_fields"]`）。按缺口数排优先级时，第二种会把第一种彻底淹没。

因此当**源表**缺少列元数据时，产物会在两处直说：

- `analysis_status.blocking_reasons` 里出现 `metadata_incomplete`，且**排在 `lineage_fact_gap` 之前**——
  先给原因，再给症状；
- `warnings[]` 里有一条 `type: "metadata_incomplete"`，写明缺了哪几张源表。

看到 `metadata_incomplete` 时，**这份文档里的字段级缺口不能计入工具能力缺口**，应先补齐元数据重跑。

> 只统计源表。目标表没有 schema 条目是常态（目标 DDL 由 `--target-ddl-metadata` 单独传入），
> 而且它不可能是源侧引用解析失败的原因——把它算进来会给本来与元数据无关的缺口扣上元数据的帽子。

表名里还留着调度参数（`INSERT OVERWRITE TABLE cat.${db_name}.t`）属于**输入信息不全**，不是缺元数据：参数绑定
之前，这条 SQL 指的不是任何一张真实的表。表 id 保留参数原样（`cat.${db_name}.t`），产物在四处直说：

- `analysis_status.blocking_reasons` 以 `input_incomplete` 开头；
- `lineage_fact_gaps[]` 里每条语句、每张这样的表各有一条 `table_name_parameter_unbound` 缺口，带 `table`、
  `parameters`，`root_impact: true`；
- `warnings[]` 里有一条 `type: "input_incomplete"`；
- `metadata_coverage.unbound_parameter_tables` 列出这张表（只在非空时出现），它不在 `missing_tables` 里。
  批量的 `metadata_gaps.json` 把它列在 `unbound_parameter_tables` 下，`parse` 会打印一行 `Input incomplete:`。

参数嵌在名字中间（`FROM db.src_${region}`）同样适用：表 id 是 `db.src_${region}`，`warnings[]` 另有一条 `parameter_names_quoted_for_parse` 说明为解析补了引号。

处理办法是提供参数已替换好的 SQL 重跑，或在任务 JSON 里给出调度模板和参数表（`meta.task_sql`、`meta.task_parameters`，见 [input-formats.md](input-formats.md)），由 `parse` 代入表名里的参数。值里的参数（`dt = '${dt}'`）不是表名，不受影响。

如果不做这层区分，一次缺失全部源表元数据的运行可能产生大量字段级缺口，而 `blocking_reasons`
只写 `lineage_fact_gap`；下游报告就会把输入缺失误读为解析能力不足。补齐元数据后这些缺口会消失。

要确认某批缺口是否由元数据缺失造成，最快的判定是：同一条 SQL 再跑一次 `schema=None`，若缺口数与分布和本次一致，说明这次运行的元数据没有生效。

整批跑完不用逐个打开产物：`parse` 的结尾摘要在 `partial_tasks=N` 之外，还会按同一份
`analysis_status.blocking_reasons` 打出
`partial_reasons=lineage_fact_gap:2,unsupported_statement:1`——每个任务每种原因计一次，
按出现次数从多到少、同数按名称排序（因此同一份语料两次运行打出同一行）；一个任务列了两种原因就
两边各计一次，所以各项之和可能大于 `partial_tasks`。没有 partial 任务时这一项不打印。

## 5. `lineage_fact_gaps[]`：未证明事实

Schema 对 gap value 保持可扩展，因为不同解析缺口需要携带不同证据。Core 当前生成的公共字段如下：

| Key | Value | 含义 |
| --- | --- | --- |
| `gap_id` | string | 文档内唯一 ID，如 `lineage_gap:0001`。 |
| `gap_type` | string | 缺口大类。 |
| `gap_bucket` | string | 按表达式形态或绑定阶段划分的处理桶。 |
| `gap_sub_bucket` | string | 更具体的缺口子类。 |
| `scope_id` | string | 问题所在 scope。 |
| `object_type` | string | 受影响对象，如 `output`、`output.union_branch_mapping` 或 `aggregation_detail.aggregate_items`。 |
| `object_name` | string | 受影响字段或表达式名称。 |
| `expression_sql` | string/null | 无法完整解析来源的表达式。 |
| `expression_resolution_status` | string | 表达式解析状态，如 unresolved/partially resolved。 |
| `source_kind` | string | 当前来源类别，未确定时通常为 `unresolved`。 |
| `missing_reasons[]` | array<string> | 解析器观察到的直接原因。它是集合，不保证只有一项。裸列多源歧义一定带 `ambiguous_unqualified`；`no_physical_source_fields` 表示「没有走到任何物理字段」，可能同时出现，也可能不出现（来源是 CTE 等内部 scope 时没有）。判断歧义请检查是否包含 `ambiguous_unqualified`，不要比较整个列表。没有连接条件的 JOIN（CROSS JOIN、逗号连接）的 `condition_expression_resolution` 也带 `no_physical_source_fields`，它说的是条件不存在，与输出列无关。 |
| `needed_fact` | string | 要关闭缺口需要补充的事实。 |
| `root_impact` | boolean | 是否影响最终目标字段。 |
| `owner_hint` | string | 建议由 parser fact backfill、内部补全或 review 处理。 |
| `evidence_path` | string | 指向 `lineage.json` 中对应事实的路径。 |
| `evidence_summary` | object | scope 输入数、候选来源、目标影响等摘要。 |
| `downstream_impact` | object | 受影响的 scope 输出和最终目标字段。 |
| `derived_from_recovered_syntax` | boolean（可选） | 仅在 `syntax_status = "recovered"` 时出现且恒为 `true`。表示这条缺口来自一次被修补的解析——解析器丢掉了放不下的 token，缺口描述的是**截断本身**，不是这条 SQL 的事实。统计能力缺口时应先排除这些。此时唯一可靠的结论是「这条语句没解析成功」，应回到 SQL 本身；统计能力缺口时须排除这些任务。 |

示例：

```json
{
  "gap_id": "lineage_gap:0001",
  "gap_type": "alias_binding_missing",
  "gap_bucket": "alias_binding",
  "gap_sub_bucket": "alias_binding_unresolved",
  "scope_id": "ROOT",
  "object_type": "output",
  "object_name": "customer_id",
  "expression_sql": "x.customer_id",
  "expression_resolution_status": "unresolved",
  "source_kind": "unresolved",
  "missing_reasons": ["alias_not_bound_to_input_source:x"],
  "needed_fact": "input alias to source binding",
  "root_impact": true,
  "owner_hint": "parser_fact_backfill",
  "evidence_path": "lineage.scopes.ROOT.outputs[0]",
  "evidence_summary": {
    "has_target_impact": true,
    "scope_input_count": 2,
    "candidate_source_ids": ["ods.customer", "ods.order"],
    "candidate_output_fields": [],
    "expression_ref_count": 1
  },
  "downstream_impact": {
    "output_fields": ["customer_id"],
    "target_columns": ["mart.customer_summary.customer_id"]
  }
}
```

### 5.1 `gap_type`

| Type | 缺少什么 |
| --- | --- |
| `alias_binding_missing` | alias 到输入 scope/表的绑定。 |
| `scope_output_mapping_missing` | 上游 scope 输出字段到当前引用的映射。 |
| `expression_source_unresolved` | 表达式的物理或生成来源。 |
| `expression_resolution_incomplete` | 部分来源已知，但表达式解析尚不完整。 |
| `expression_expansion_bounded` | 表达式展开达到保护上限，且该输出的来源本身也未解析完；可沿 `evidence_summary.unexpanded_refs` 继续追踪。来源已完整时不再是缺口，改为 `expansion_truncated` warning（见 §3.2）。 |
| `multi_table_insert_unsupported` | 只在任务文档里出现。一条无法拆分的 FROM 开头多表写入（见 `multi_table_insert_split` 警告）：`targets` 列出它写的全部表，`reason` 说明原因——`target_read_by_shared_from`（某个目标也被共享 FROM 读取，Hive 只读一次源，拆成依次执行的 INSERT 含义就变了）、`branch_without_select` 或 `split_does_not_parse`。`root_impact` 为 `true`；这些目标都没有血缘。 |
| `set_operation_semantics_partial` | 一个 `EXCEPT` / `INTERSECT` scope（`scope_id`）：输出列及其取值来自左支，已完整追踪；其余输入删掉或保留哪些行，没有建模成行条件。`evidence_summary` 给出 `set_op`、`value_branches`、`row_membership_branches`、`row_membership_tables`。`root_impact` 为 `true`，`downstream_impact` 两个列表为空：影响的是每一行，而不是某一列的取值。 |

### 5.2 `gap_bucket`

| Bucket | 典型问题 |
| --- | --- |
| `alias_binding` | qualifier 没有对应输入。 |
| `upstream_output_mapping` | 引用了上游 scope 未证明的输出。 |
| `bare_unqualified_field` | 裸字段在多个或零个输入中无法唯一绑定。 |
| `qualified_expression_unresolved` | 有限定名的表达式仍未解析到来源。 |
| `other_expression_unresolved` | 其他表达式来源缺口。 |
| `capacity_guard` | 表达式达到大小/替换次数保护上限；这不是 alias 绑定失败。 |

落到 `capacity_guard` 的缺口会说清它停在**哪个数**上：`evidence_summary.expansion_limit` 给出
`{guard, limit, raised_by}`，`needed_fact` 把同一句话写成散文。替换次数这一档由
`parse --expansion-limit N` 抬高（默认见 `--help`），抬高的代价是产物更大；大小上限
（`max_chars`）没有开关——留在原地的那个引用本身就是继续追下去的指针。

这道闸只在**来源也没解析出来**时留下缺口。来源已经完整、只是文本装不下时，它是一条
`expansion_truncated` warning：`analysis_status` 保持 `complete`，`expanded_expression` 带截断标记发布，
output 和 `field_mapping_chains[]` 上带 `expansion_truncated` / `expansion_limit`。两种形态都算作"撞上这道闸"，
一次 `parse` 里有几个任务撞上，会在结尾摘要里以 `capacity_guard=N` 报出（为 0 时不打印）。

### 5.3 如何决定是否可用于自动化

建议至少采用以下门禁：

```text
parse_status == ok
AND syntax_status == strict_ok（或调用方明确接受 recovered）
AND 目标字段 trace_complete == true
AND 目标字段不存在 root_impact=true 的 lineage_fact_gap
```

不能只看 `warnings` 数量，也不能因为 `physical_sources` 非空就忽略 `trace_complete=false`。

## 6. 与 `lineage.json.diagnostics` 的关系

`lineage.json` 只保存摘要：

```json
{
  "diagnostics": {
    "fallback_used": false,
    "warning_count": 3,
    "warning_types": {"magic_number": 1},
    "lineage_fact_gap_count": 1,
    "lineage_fact_gap_types": {"alias_binding_missing": 1},
    "lineage_fact_gap_samples": [{"gap_id": "lineage_gap:0001"}],
    "stats": {"scope_count": 6},
    "full_diagnostics_file": "diagnostics.json"
  }
}
```

| 需求 | 读取位置 |
| --- | --- |
| 列表页显示质量徽标 | `lineage.json.diagnostics` |
| 按 warning/gap 类型做聚合 | 摘要即可；需要完整对象时读伴随文件 |
| 展示全部 warning 和证据 | `diagnostics.json` |
| 定位所有受影响字段 | `diagnostics.json.lineage_fact_gaps[]` |
| 自动门禁单个字段 | Lineage 的 trace 状态 + 完整 fact gaps |

## 7. 消费示例

列出所有 warning：

```bash
jq -r '.warnings[]? | [.type, .scope, .msg] | @tsv' diagnostics.json
```

列出影响最终目标的事实缺口：

```bash
jq -r '.lineage_fact_gaps[]? |
  select(.root_impact == true) |
  [.gap_id, .gap_type, .scope_id, .object_name, .needed_fact] |
  @tsv' diagnostics.json
```

Python 质量门禁：

```python
import json
from pathlib import Path

from scope_lineage import validate_diagnostics_document

diagnostics = json.loads(Path("diagnostics.json").read_text(encoding="utf-8"))
validate_diagnostics_document(diagnostics)

blocking_gaps = [
    gap
    for gap in diagnostics.get("lineage_fact_gaps", [])
    if gap.get("root_impact") is True
]
if blocking_gaps:
    raise RuntimeError(f"lineage has {len(blocking_gaps)} target-impacting fact gaps")
```

## 8. 安全解释规则

1. `fallback_used=true` 不等于失败，但必须显示降级状态；
2. warning 是提醒，不应全部升级成阻断；
3. fact gap 是未证明事实，不得由 AI 静默猜测补全；
4. `evidence_path` 用于回到 Lineage 定位，不是文件系统路径；
5. `owner_hint` 是处理建议，不是业务责任人的身份；
6. 未知 warning/gap 类型必须保留，不能因消费者不认识而丢弃；
7. `diagnostics.json` 与 `lineage.json` 必须来自同一输出目录和同一次解析；
8. 1.x 可以增加可选诊断字段，消费者应容忍未知 key。
