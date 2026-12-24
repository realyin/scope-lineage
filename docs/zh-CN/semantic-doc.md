[English](../en/semantic-doc.md) | 中文

# semantic.json / semantic.md 任务语义描述（semantic-json/1、semantic-md/1）

`scope-lineage describe` 把一条写语句的 `lineage.json`（以及同目录的 `diagnostics.json`）
派生成一份**确定性的任务语义骨架**：`semantic.json`（主产物）与它的渲染 `semantic.md`。
它回答的问题与 [mapping.md](mapping-doc.md) 不同——mapping.md 回答"这一列从哪来"，
semantic 回答"这个任务在做什么、输出表的一行代表什么、每个字段是什么含义"。

## 定位：派生视图，不是业务定义

- semantic.json / semantic.md 是版本化契约的**派生视图**（与 mapping.md 同级）：
  其中每一条内容都来自 `lineage.json` / `diagnostics.json`，可按 `scope_id`、
  `logic_block_id`、`mapping_chain_id` 回链，文档本身不携带契约之外的"孤儿事实"。
- **事实本体永远在 `lineage.json`**。semantic.json 是给 Agent / RAG 按路径取片段用的压缩视图，
  semantic.md 是给人整读的渲染；两者由同一个 dict 产生，不会各自漂移。
- 文档里的每一条内容都打了来源标签，一共四种：

| 标签 | 含义 | 典型出处 |
| --- | --- | --- |
| `SQL事实` | SQL 里直接写着的：过滤条件、连接键、分组键、窗口定义、表达式、来源字段 | 第 3/4/5 节的动作行、规则表、加工步骤行 |
| `元数据事实` | 表/字段注释、字段类型、分区列——来自 `related_metadata` | 第 1 节目标表行、第 5 节目标注释与类型、第 6 节元数据覆盖 |
| `SQL事实+元数据事实` | 一行里既有 SQL 来源又有该来源的注释 | 第 5 节的"来源"行 |
| `结构推断` | 从 SQL 结构**可证明**的结论：输出形态、粒度、候选键、放大风险、窗口意图、结构角色 | 第 2 节全部、第 3 节窗口意图、第 5 节结构角色 |

- **`结构推断` 不是业务定义。** "按 `customer_id` 分组、按 `event_time` 降序、只保留第 1 行"
  是可证明的结构事实；"取客户最新状态"是业务归纳，不在本产物内。Core 刻意不输出业务实体命名、
  表类型的业务称呼（宽表/名单表/指标表）、模块命名、"这个任务的业务目标是…"，也不从字段名后缀
  猜角色——这些缺席是设计，不是缺口。业务画像由 Agent 按
  [`skills/scope-lineage/references/semantic-profile-prompt.md`](../../skills/scope-lineage/references/semantic-profile-prompt.md)
  生成，并另标 `LLM推断` / `待业务确认`。
- 稳定性分级：
  1. 文档中引用的契约 ID（`scope_id`、`logic_block_id`、`mapping_chain_id`、表名列名）与
     `lineage.json` 同级稳定，可作连接键 join 回 JSON；
  2. `semantic.json` 的键名与 `semantic.md` 的行语法只保证在同一 `doc_format` 主版本内稳定
     （当前 `semantic-json/1`、`semantic-md/1`）；结构变更会递增该版本号；
  3. 中文措辞与排版可能在不递增版本号的情况下微调，机器不应依赖任何未在本文档"行语法"一节
     列出的文本形态——要机器读就读 `semantic.json`。

## 用法

```bash
# 单条语句：semantic.json 与 semantic.md 写在 lineage.json 旁
scope-lineage describe --lineage /path/to/task/lineage.json

# 语料目录：递归查找 lineage.json；--out 镜像输入目录结构
scope-lineage describe --lineage /path/to/corpus --out /path/to/docs

# 只要 JSON；或只渲染部分章节（像复杂示例那样的宽任务只保留第 5 节的紧凑清单）
scope-lineage describe --lineage lineage.json --format json
scope-lineage describe --lineage lineage.json \
  --sections overview,shape,fields_table,confidence

# 接上语料三层：表卡、值词典、概念层（--ontology 只接受 ontology-json/2）
scope-lineage describe --lineage /path/to/corpus --out /path/to/docs \
  --tables tables.json --glossary glossary.json --ontology ontology.json
```

Python API（消费契约文档 dict，与文件写出同一条路径）：

```python
from scope_lineage import build_semantic_profile, render_semantic_markdown

profile = build_semantic_profile(lineage_document, diagnostics_document)
markdown = render_semantic_markdown(profile)                       # 全部七节
short = render_semantic_markdown(profile, sections=["overview", "fields_table"])
```

- 输入与 `render` 完全一致：`--lineage` 接受一个 `lineage.json` 或一棵递归查找它的目录树，
  同目录的 `diagnostics.json` 自动配对，`--out` 镜像输入目录结构。
- 两种契约形状都接受：**语句文档**（`schema_version: "1.0"`）与**任务文档**
  （`schema_version: "2.0"` 且 `artifact_kind: "task_lineage"`）。其他版本在目录模式下跳过并计数
  （运行摘要里的 `skipped_unknown_version=N`），单文件模式直接报错（退出码 1）。
- 读不出来的文档只丢它自己：`lineage.json` 或同目录 `diagnostics.json` 不是合法 JSON、或顶层
  不是对象时，目录模式在 stderr 各写一行并计入 `skipped_unreadable=N`，其余任务照常描述；
  单文件模式一行报错、退出码 2。
- `--format` 取 `json`、`md` 或两者（默认 `json,md`）；其他值直接报参数错误。
  `--sections` 只影响 `semantic.md`，`semantic.json` 永远是完整的；给了未知节名时报错退出（1）。
- 同目录没有 `diagnostics.json` 时照常渲染，但第 6 节会明确写"无 diagnostics 文档"，
  并计入运行摘要的 `missing_diagnostics=N`，而不是沉默。

## 增量运行：`--incremental` / `--no-cache` / `--cache-from`

一份语料只改了一两个任务，重跑却要把每个任务重新读一遍、重新算一遍。`--incremental` 让这一遍
只落在指纹变了的任务上：

```bash
scope-lineage describe --lineage /path/to/corpus --out /path/to/out --incremental
```

- 它在 `--out` 下写两样可丢弃的东西：`.scope-lineage-corpus-index.json`（每个任务
  `lineage.json` / `diagnostics.json` 的 sha256，加一份「影响推导的选项」的 sha256）与
  `.cache/`（每个任务描出来的那份/那两份文档——`describe` 没有语料级合并，文档本身就是它的事实）。
- `describe` 没有语料级合并，一个任务就是一份产物：指纹、选项和已写出的
  `semantic.json` / `semantic.md` 都没变的任务被整个跳过，产物被删掉或改过就重描一遍。
- **换一份语料也能复用**（Q7）：`--cache-from <目录>` 再指一处事实缓存——另一次运行的
  `--out`，或它下面的 `.cache/`。另一份语料已经描过的同一个任务（`lineage.json` /
  `diagnostics.json` 字节相同、选项摘要也相同），它的 `semantic.json` / `semantic.md`
  直接照抄过来，不重新渲染；借来的文件同时抄进本次运行自己的 `.cache/`。可重复，按给出的
  顺序、在本地缓存之后依次尝试；它本身即蕴含 `--incremental`，`--no-cache` 仍然优先。
  语料路径**不进**选项摘要：同一个任务在哪个目录下解析，都该描出同一份文档。
- 事实文件先按任务名（它在 `--lineage` 下的路径）找，找不到再按 `lineage.json` 的 sha256 找：
  每份缓存在 `.cache/by-content/index.json` 里按内容列出自己的文件，所以子集语料里叫 `task_a`、
  超集语料里叫 `domain_a/task_a` 的同一个任务照样能借，单文件运行留下的事实也能借。两份语料完全
  可能各有一个同名而内容不同的任务；能不能借用由文件里记着的指纹与选项摘要说了算，不由怎么找到的
  说了算——同名不同内容的任务照样重描。
- `--metadata-patch` 在场时不跳过任何任务：`patch_unmatched` 回答的是「这条确认在
  **整份语料**里都没匹配上」，只有每个任务都真的描过才成立。
- 选项变了就整份作废、全部重算：`--overrides` 文件的**内容**、`--format`、读回来的
  `glossary.json` / `tables.json` / `ontology.json`、以及工具版本，任何一项对不上，索引就当没有。
  由别的子命令写下的索引或缓存（`command`、`doc_format` 对不上）同样当没有。
- 摘要行末尾多出 `reused=N, recomputed=M, removed=K`：复用了几个、重算了几个、语料里少了几个。
  给了 `--cache-from` 时第一项写成 `reused=N (borrowed=B)`，B 是从别处借来的那几个。
- 不给 `--incremental` 就是原来的全量跑，既不读也不写索引与缓存；`--no-cache` 先把这两样
  删掉再全量跑。

## semantic.json 结构（semantic-json/1）

语句文档的 profile 是一个扁平的七块结构，键序固定：

```jsonc
{
  "doc_format": "semantic-json/1",
  "schema_version": "1.0",          // 源契约版本
  "statement_id": "stmt:001",       // 源文档没有脚本位置时省略该键
  "lineage_digest": "8c292a40a47f1439",
  "task": { "task_name": "…", "target_table": "…", "target_table_comment": null,
            "target_table_domain": null, "target_table_project": null,
            "target_table_owner": null,
            "stmt_kind": "INSERT_OVERWRITE",
            "partition": {"columns": ["dt"], "mode": "static", "spec": {"dt": "${bizdate}"}},
            "instance_dates": ["20260814"],
            "driving_tables": [{"table": "…", "via_scopes": ["subq:b", "subq:a"],
                                "lateral_view_scopes": ["subq:b", "subq:a"]}],
            "structural_summary": "…", "target_metadata_source": "target_ddl",
            "header_comments": ["任务：客户画像快照", "口径：只计已支付订单"],
            "meta": {"task_name": "…", "task_id": "…", "project": "…", "owner": "…",
                     "schedule": "0 30 2 * * ?", "schedule_cycle": "DAY",
                     "description": "…", "expect_date": "…", "source_file": "…"} },
  "inputs": [ { "table": "…", "comment": null, "comment_source": "metadata",
                "domain": null, "project": null,
                "owner": null, "layer": null,
                "role_in_task": "driving", "driving": true, "roles": ["driving"],
                "used_columns": [{"name": "…", "type": "…", "comment": "…", "usages": ["join_key"]}],
                "metadata_complete": true, "table_column_count": 5, "read_by_scopes": ["ROOT"] } ],
  "output_shape": { "shape": "enriched_projection", "shape_evidence": ["logic:ROOT:join:001"],
                    "grain": {"keys": [{"scope_id": "cte:agg", "name": "org_code",
                                         "expression": "CASE WHEN … END",
                                         "physical_sources": [{"table": "…", "column": "…"}]}],
                              "basis": "group_by", "via_scopes": [],
                              "confidence": "structural", "evidence": ["…"]},
                    // basis = unknown 且驱动路径上有展开时，grain 多一个 candidate：
                    // {"keys": [...], "row_source": "ods.…"|null, "basis": "candidate",
                    //  "confidence": "hypothesis", "reason": "…", "evidence": ["subq:b"]}
                    "candidate_keys": ["org_code"], "unexposed_keys": [],
                    "key_evidence": [], "key_confidence": "proven",
                    "partition_columns": ["dt"],
                    "fan_out_risks": [{"logic_block_id": "…", "scope_id": "ROOT",
                                       "join_type": "LEFT_OUTER",
                                       "right": "…", "status": "safe", "reason": "…",
                                       "path": "grain"}],
                    // describe --tables 改判过的风险多一个 basis: "table_card"
                    "tag": "结构推断" },
  "stages": [ { "scope_id": "cte:latest_status", "name": "latest_status", "kind": "cte",
                "role": "dedup", "direct_inputs": ["…"], "direct_source_tables": ["…"],
                "upstream_physical_tables": ["…"],
                "actions": [{"type": "derive", "column": "gap_h", "text": "日期差（天）：a − b",
                             "expression": "…", "fields": [], "evidence": "cte:agg"},
                            {"type": "window", "intent": "keep_latest_per_group", "text": "…",
                             "expression": "…", "fields": [{"table": "…", "column": "…", "comment": "…"}],
                             "consumed_by": "logic:ROOT:join:001",
                             "evidence": "logic:cte:latest_status:window:001", "tag": "结构推断"}],
                "outputs": ["…"], "output_count": 3,
                "pattern_signature": "role=dedup|kind=cte|inputs=tables:1,scopes:0,union:no|…" } ],
  "rules": [ { "rule_id": "rule:001", "kind": "filter", "scope_id": "…", "expression": "…",
               "is_partition_filter": true, "fields": [], "scope_fields": [],
               "sql_comments": ["仅生效状态"],   // 仅当该逻辑块上写了注释
               "value_meanings": [{"column_ref": "ods.a.product_code", "value": "01",
                                   "sql_literal": "'01'",
                                   "meaning": {"text": "消费贷", "status": "confirmed"}}],
               "evidence": "logic:…", "tag": "SQL事实" },
             { "rule_id": "rule:002", "kind": "join_condition", "scope_id": "ROOT",
               "join_type": "LEFT_OUTER",
               "null_semantics": "右侧无匹配时保留左行，右侧字段为空",
               "key_pairs": [{"left": "a.segment", "right": "d.segment"}],
               "physical_key_pairs": [{"left": "ods.a.segment", "right": "dim.d.segment"}],
               "extra_conditions": [], "extra_condition_fields": [],
               "fields": [], "scope_fields": [], "evidence": "logic:…", "tag": "SQL事实" } ],
  "fields": [ { "column": "paid_amount_30d", "column_label": "mart.t.paid_amount_30d",
                "summary": "近 30 天已支付金额：按 customer_id 聚合：SUM(pay_amount)，仅计 pay_status = 'PAID'，再空值回填为 0；来源 dwd.order_detail.pay_amount（Paid amount）",
                "target_comment": "…", "target_comment_source": "patch",
                "sql_comments": ["近 30 天已支付金额（元）"],
                "type": "decimal(18,2)", "transform": "EXPRESSION",
                "structural_role": "measure", "nullable_by_join": true,
                "metric_spec": {"subject": {"scope_id": "cte:agg", "tables": ["dwd.order_detail"],
                                           "text": "dwd.order_detail 的记录"},
                                "time_range": [{"column": "dwd.order_detail.stat_date",
                                                "expression": "stat_date = ${bizdate}",
                                                "kind": "parameter", "scope_id": "cte:agg",
                                                "path": "grain"}],
                                "time_dependent": true,
                                "inclusion": [{"expression": "pay_status = 'PAID'",
                                               "text": "仅计 pay_status = 'PAID'",
                                               "scope_id": "cte:agg", "where": "aggregate_case",
                                               "path": "grain"}],
                                "aggregation": {"function": "SUM", "argument": "pay_amount",
                                                "argument_comment": "Paid amount",
                                                "group_keys": [{"name": "customer_id",
                                                                "target_column": "customer_id"}],
                                                "text": "按 customer_id 汇总 SUM(pay_amount)"},
                                "unit": {"type": "decimal(18,2)", "hint": null, "hint_source": null},
                                "null_handling": {"nullable_by_join": true, "default": "0",
                                                  "default_source": "COALESCE"},
                                "refresh": {"cycle": "DAY", "cron": "0 30 2 * * ?",
                                            "source": "task_meta"},
                                "post_aggregation": ["空值回填为 0"],
                                "evidence": ["logic:cte:agg:group_by:001", "mc:007"]},
                "value_domain": [{"value": "PAID", "sql_literal": "'PAID'",
                                  "kind": "literal",
                                  "seen_in": ["rule:003"], "closed_set": true,
                                  "meaning": {"text": "已支付", "status": "confirmed"}}],
                "sources": [], "generated_sources": [],
                "derivation": [{"step_no": 1, "scope_id": "union:u:b01", "step_type": "expression",
                                "branch": {"index": 1, "label": "ods.a"},
                                "grain": "preserved", "text": "…", "expression": "…"}],
                "expression": "…", "trace_complete": true, "ambiguous": false,
                "mapping_chain_id": "mc:007", "tag": "SQL事实+元数据事实" } ],
  "confidence": { "metadata_coverage": {"sql_comment_counts": {"header": 2, "output": 1, "logic": 1},
                                        "patch": {"tables": 1, "columns": 3}},
                  "confirmations": {"values_confirmed": 2, "rule_values_confirmed": 4,
                                    "terms_confirmed": 1,
                                    "columns_patched": 3, "tables_patched": 1},
                  "trace_incomplete_fields": [], "ambiguous_fields": [],
                  "diagnostics_available": true, "fact_gap_count": 0, "fact_gap_types": {},
                  "warning_counts": {},
                  "findings": [{"kind": "nondeterministic_function", "severity": "warn",
                                "text": "…", "evidence": ["mc:007"]},
                               {"kind": "hardcoded_date_literal", "severity": "info",
                                "text": "…", "evidence": ["rule:001"]}],
                  "inferred_items": {"fields[].structural_role": 52, "output_shape.shape": 1} }
}
```

### 任务文档的外层 wrapper

任务文档（`schema_version: "2.0"`）不把七块摊平在顶层，而是包一层任务级信息，每条写语句一个
完整的语句 profile：

| 键 | 内容 |
| --- | --- |
| `doc_format` | 固定 `semantic-json/1` |
| `artifact_kind` | 固定 `task_semantic`，用于与语句 profile 区分 |
| `task_id` | 任务标识（来自契约顶层 `task_id`） |
| `lineage_digest` | 源任务文档的内容摘要 |
| `produced_tables` | 最终产出表清单，来自 `final_table_states`，已排除会话内关系与 `directory:` 写入 |
| `warning_counts` | 全脚本警告的按类型计数：顶层（脚本级）与每条语句 `statement_diagnostics` 的**并集**去重后计数；没有 diagnostics 文档时为 `null` |
| `statements` | 每条写语句一个语句 profile，键与上面的七块结构完全相同 |

### 每块写什么、词表是什么

| 块 | 关键子键 | 取值词表（以实现为准） |
| --- | --- | --- |
| `task` | `target_table_comment`、`target_table_domain` / `target_table_project` / `target_table_owner`（目标表的业务归属，取自元数据的表级事实，`null` 表示元数据没说）、`partition`、`instance_dates[]`、`driving_tables[]`、`structural_summary`、`target_metadata_source`、`header_comments[]`、`meta` | `partition.mode`：`static` / `dynamic`，另有 `no_clause`：INSERT 没有 PARTITION 子句、写的却是分区表时，契约只记子句写法（`none`、无分区列），调用方若给了目标表元数据的分区列（目前只有 `semantic packet --schema`），且目标列已绑定到目标表（`target_field_binding.status` 为 `applied`），画像就按元数据的分区列读这条写入：`partition.columns` 取这些列、`mode` 为 `no_clause`、`binding` 照抄绑定方式（`ddl_position` / `schema_position` 按位置，`insert_column_list` 按 INSERT 列清单），`output_shape.partition_columns` 也是这些列，于是它们的 `structural_role` 是 `partition`、不进候选键，与带动态 PARTITION 子句的写法一致；没绑上、目标表不分区或调用方没给元数据时不变（`describe`、`tables`、`ontology`、`catalog` 不给元数据，所以这些命令里仍是 `columns: []`、`mode: null`），`lineage_digest` 始终按契约原文计算；`target_metadata_source`：`schema` / `target_ddl` / `null`（两侧都没描述该表）；`header_comments[]` 是契约 `statement_comments` 的原样副本（语句头部注释，作者原话，恒存在、可为空；脚本头部注释块写在 `SET` 等未建模语句之上时，契约已把它并入第一条写入语句，因此也在这里出现）；`meta` 是契约 2.0 顶层 `task_meta` 的原样副本（含 B4 的 `upstream_tasks` / `downstream_tasks` 两个任务名数组：那是**调度登记**，与语料证明的 `downstream_consumers` 不是一回事），`.sql` 输入或无任务元信息时为 `null`——`null` 表示没有输入提供，不表示这个任务没有负责人或调度。两者都是**引用**而不是本视图的断言：注释与元数据里的列注释可能互相矛盾，产物不替作者裁决；`instance_dates[]`（WI-2.9）是本实例的等值日期过滤钉住的**日期形字面量**去引号去重升序后的集合（`['20260814']`），`[]` 表示没有任何过滤钉住一天——由 `${…}` 变量替换，或根本没有日期过滤，**不表示读取全部日期**；判定只看常量的写法（`yyyyMMdd` / `yyyy-MM-dd` / `yyyy/MM/dd` 前缀），与 `hardcoded_date_literal` 读的是同一批比较，两者不会指向不同的天；`driving_tables[]`（B2）是**每一条输出行的来源物理表**，每条为 `{table, via_scopes[], lateral_view_scopes[]}`：从 ROOT 出发只走 FROM 项（JOIN 右侧永不算 FROM 项，RIGHT JOIN 换边、FULL JOIN 两侧都算、UNION 取全部分支），遇到 LATERAL VIEW **不停**（展开放大的是主表的行，不是换了一张主表），落到物理表为止；`via_scopes[]` 与 `grain.via_scopes` 同向（自 ROOT 向下，不含 ROOT），`lateral_view_scopes[]` 是这条路径上带 LATERAL VIEW 的 scope。**每种形态都有驱动路径**（P3）：聚合 / 去重的 ROOT 从聚合 / 去重 scope 的最左 FROM 项照样往下走，MERGE 走 USING 那一侧——行**数**由键集决定，行的**来源**仍是某张表，读者问的「这张表的行从哪来」问的正是后者（旧版这三种形态恒为 `[]`，真实语料里大多数语句因此答不出来）；它不改变任何角色取值，聚合来源表的 `role_in_task` 仍是 `aggregate_source`，同一条路径的按表标记是 `inputs[].driving`（见下一行）；`structural_summary` 因此按形态开头：投影形态写「行来源 <表>（经 <scope> → <scope> 两次 LATERAL VIEW 展开）；补充 <ROOT 直接读取的其余表>」（句子按数据流方向自表向上写，与 `via_scopes[]` 相反），聚合形态写「按 <粒度键> 汇总，行来自 <表>（经 …）；补充 …」，空分组集（`grain.basis` 为 `single_row`）写「全表汇总，行来自 …」，去重形态写「按 <键> 去重，行来自 …」，键多于 3 个时只列前 3 个并写「等 N 列」（整份键列表在 `output_shape.grain.keys`）；判不出驱动路径时退回旧的「ROOT 直接读取 …」写法 |
| `inputs[]` | `comment`（表注释，按 `table_name_cn` → `table_desc` → `comment` → `table_comment` 取第一个有值的）、`domain` / `project` / `owner` / `layer`（表级元数据事实，恒存在、缺则 `null`）、`role_in_task`（最具体的一个）、`driving`（P3，仅在为 `true` 时出现）、`roles`（全部）、`used_columns[].usages`、`metadata_complete`、`table_column_count` | 角色（R7）：`driving`、`merge_source`、`aggregate_source`、`dedup_source`、`union_branch`、`filter_partner`、`enrich`、`rowset_only`；`driving` 以 `task.driving_tables[]` 的驱动路径为准（B2）：路径判得出时，路径之外的表拿不到 `driving`，RIGHT JOIN 的左侧因此退回 `enrich`；`filter_partner`（B2）是驱动路径上 INNER / SEMI / ANTI JOIN 的另一侧——它既补列又会把连不上的主表行**丢掉**，写成 `enrich` 等于否认后一件事；EXCEPT / INTERSECT 首个分支之后的各分支所读的表也是 `filter_partner`（不是 `union_branch`）——它们不贡献行，只决定首个分支的哪些行留下；`driving` 除 ROOT 直读的主表外，还包含**下层 scope 的 FROM 项**：某个非 ROOT scope 的 FROM 项（按 `_scope_from_item` 规则，只做 JOIN 右侧的输入不算）所属物理表，只要该 scope 在 ROOT 的驱动路径上（UNION 取全部分支，EXCEPT / INTERSECT 只取首个分支），或它的输出列正是 ROOT 的 GROUP BY 键，就同样是 `driving`——GROUP BY 键全来自某张表却因 ROOT 不直读而被标成 `enrich`，会把读者引到查找表上；MERGE 语句不适用（R2 判不出形态，其来源仍是 `merge_source`）；`driving`（P3）是**另一件事**：它不是角色，而是「这张表在 `task.driving_tables[]` 的驱动路径上」这一条事实的按表标记，每种形态都给（聚合 / 去重 / MERGE 也给），**仅在为 `true` 时出现**——缺席表示这张表不在路径上，不表示本视图判过它；要找主表读它或 `task.driving_tables[]`，不要改读 `role_in_task`：一张聚合来源表同时是 `role_in_task: aggregate_source` 与 `driving: true`，两件事都为真；用途：`filter`、`partition_filter`、`join_key`、`join_condition`（JOIN 的附加 ON 条件按原名读到的物理列；派生列的输入不算）、`group_by`、`window_partition`、`window_order`、`output`；`used_columns[].term_meaning`（WI-2.12）是语料字典里**已人工确认**的该列名含义 `{text, status}`，与该列自己的 `comment` 并排而不替换它，没有确认过就整键缺席 |
| `output_shape` | `shape`、`set_op`、`grain`、`candidate_keys`、`unexposed_keys`、`key_evidence`、`key_confidence`、`partition_columns`、`fan_out_risks[]` | 形态（R2）：`aggregated`、`deduplicated`、`union_merge`（ROOT 只读集合运算 scope；EXCEPT / INTERSECT 也归这一类，但行取自首个分支、不是各分支之和，semantic.md 写作「差集型」「交集型」，粒度阻断原因也照实写）；`set_op`（决定 4.4）只在 `shape` 为 `union_merge` 时出现，取 ROOT 所读集合运算 scope 的 `set_op`：`UNION_ALL` / `UNION` / `EXCEPT` / `INTERSECT`（混合链取最外层运算符，`A UNION B UNION ALL C` 是 `UNION_ALL`），只读 JSON 的消费者据此区分差集、交集与合并，semantic.md 的形态行也读它；血缘里没有 `set_op`（旧契约）或 ROOT 读多个集合运算 scope 时不发这个键、`enriched_projection`、`filtered_projection`、`unknown`；`grain.basis`（R3）：`group_by`、`distinct`、`window_partition`、`driving_table_rows`、`single_row`、`unknown`——`single_row`（B10）是**聚合但分组集为空**（`SELECT COUNT(1) … FROM t`，整条语句没有 GROUP BY 子句）：整张输出一行，`grain.keys` 为空而 `key_confidence` 恒为 `proven`（空键集平凡唯一），`candidate_keys` 为空；UNION ALL 若干个这样的聚合**不是**单行，粒度链路上的 UNION 阻断照旧把它答成 `unknown`；`grain.via_scopes`：从 ROOT 递归下探时**穿透过**的 scope_id 列表（不含 ROOT、不含终止的那一层），空列表表示 ROOT 直读；`grain.candidate`（B3）只在 `basis = unknown` 且驱动路径上确有 LATERAL VIEW 展开、而**展开之前那一层的粒度本身判得出**时出现，形如 `{keys[], row_source, basis: "candidate", confidence: "hypothesis", reason, evidence[]}`：`keys[]` 是展开前的粒度键加上各次展开产生的列，`row_source` 只在展开前是 `driving_table_rows`（那一层没有键可列）时给出那张表、否则为 `null`，`evidence[]` 是带 LATERAL VIEW 的 scope。`grain.basis` **仍然是 `unknown`**，`candidate_keys` / `key_confidence` 一概不受它影响——它是结构提示的行形状，不是证明；驱动路径上有多张主表（UNION、FULL JOIN）时不给候选，行数是各分支之和而不是乘积；`grain.keys[]` 是**逻辑键**对象（见下表），`candidate_keys[]` 是**目标表列名**；`key_confidence`：`proven`（GROUP BY / DISTINCT / `row_number()` 窗口 `= 1` 的键——`rank()` / `dense_rank()` 的 `= 1` 保留所有并列第一的行，只判形态为去重、不证明键；**分组所在 scope 下游**的每个 JOIN 都 `safe`，且每个键都直投到目标列——B12：分组之前（含分组所在 scope 自己）的 JOIN 放大的是被聚合的行，它把数值做大而不会给输出多加一行，分组集在输出里照样唯一，因此不压低键置信；「下游」= ROOT 加上 `grain.via_scopes` 里排在分组 scope 之前的那些 scope，被这样忽略掉的非 `safe` 风险在 `key_evidence[]` 里留一句「`<scope>` 的关联放大发生在分组之前，不影响输出键唯一性」，风险本身照发；`driving_table_rows` / `unknown` 没有这层保护——它们没有任何操作把行变唯一，链路上任何一处放大照旧使它 `none`）/ `proven_unexposed`（键本身成立，但至少一个键没写进目标表——**目标表列无法唯一标识一行**，治理发现）/ `candidate`（主表行粒度，连接键候选且都已输出）/ `none`（此时 `candidate_keys` 为空）；`fan_out_risks[]`：粒度链路上**每个** scope 的 JOIN，带 `scope_id`——MERGE 同样走这条链路（自 ROOT 经 USING 来源往下），并发布链路给出的粒度（M1）：每个 USING 行至多更新或插入目标表的一行，所以 MERGE 写入的批次是 USING 行一一对应的子集，`grain` / `candidate_keys` / `key_confidence` / `key_claim`（主语 `write_batch`）说的都是这一批——不是整张表，表里还留着 MERGE 没碰的行；写入没有直投、但 matched 分支的 ON 等值把它对到某个目标列的键（`ON tgt.k = src.sk`、按 `sk` 去重），记为那个目标列，`key_evidence[]` 写明；`shape` 仍是 `unknown`。会重复来源行的 JOIN 与 INSERT 一样以 `path = grain` 列出；UNION、LATERAL VIEW、增行构造（契约的 `row_expansion` 块：SELECT 列表生成函数、TRANSFORM、UNPIVOT）或裸列多源歧义使某个 scope 的粒度判不出时，`grain` 照旧是 `unknown`，但链路不停：它接着走进该 scope 的每个输入（UNION 的每个分支、LATERAL VIEW 展开的那一层；不进 JOIN 的右侧，右侧由那个 JOIN 自己的判定负责），其中的 JOIN 同样以 `path = grain` 列出；链路在聚合 scope 给出粒度后不再往下，聚合之下的 JOIN 只改聚合值、不复制输出行，不在这条链路上；同一 scope 先 GROUP BY、再在 SELECT 列表展开时，该 scope 粒度为 `unknown`；ROOT 有 SELECT 列表展开时，不认 ROOT 的 GROUP BY 与 `rn = 1` 去重（DISTINCT 在展开之后，照认），ROOT 有 UNPIVOT 时，不认 ROOT 之下算好的排名加 ROOT 的 `= 1` 过滤（UNPIVOT 后在 ROOT 本层算的排名照认）；`status`：`safe` / `risk` / `unknown`——判定发生在**右侧 scope 的逻辑层**：右侧 GROUP BY 项（或 `row_number()` 窗口的 PARTITION BY 项）在该 scope 的输出列名（未投影时用其表达式原文）被 `join_key_pairs[].right.column` 的集合覆盖才是 `safe`，否则 `risk`（只算右侧 `bare: true` 的键对：`ON t.region = substr(u.user_id,1,2)` 不证明右侧按 `user_id` 唯一；连接 `rn = 1` 的过滤也只认经本次 JOIN 右侧那个输入读到的那一条，兄弟 CTE 或另一个别名上的 `rn = 1` 不算）；右侧本层有 SELECT 列表展开（生成函数、TRANSFORM）时直接 `risk`，reason 写「右侧 <scope> 含 <名>（一行展开为多行），按连接键唯一未证」；证明因链上的增行构造停下时，通用的 risk reason 后面写明是哪个 scope 的哪种展开。另有三种右侧也判 `safe`：右侧本层不分组，但沿下方一条「每层只读一个 scope、不含 JOIN / 分组 / DISTINCT / UNION / LATERAL VIEW / 增行构造」的链下到一个 GROUP BY scope，它的分组键（先扣掉被等值钉死的，见下）经裸列投影（允许改名；列后的 `/* */` 注释不算派生）抬到右侧后被连接键覆盖——reason 写「右侧取自 <scope> 按 … GROUP BY 的行，键集原样传到右侧并被连接键覆盖」，断言规则 `R-GROUPBY-KEY`；`row_number()` 窗口不在右侧 scope 自身，而在它下方同样的链上，分区键经裸列投影（允许改名）抬到右侧后被连接键覆盖，且链上窗口之上有一层保留 `= 1`（#21-b）；右侧沿同样的链下到一个内联 VALUES 列表，先按链上各层 WHERE 与 ON 顶层合取里只读右侧的 `列 = 字面量` 筛掉不满足的行（写在 OR 里、读了左侧或不是等值的条件一律不算，只会少筛、不会误判），剩下的行在连接键上互不相同——键单元格必须是字面量，整数字符串按数值比较，`'1'` 与 `'01'` 算相同——reason 写「右侧为内联 VALUES 列表，N 行在 … 上互不相同（按 … 过滤后）」，断言规则 `R-VALUES-DISTINCT`（#21-c）；**判定前先扣掉被等值钉死的键**（B9）：右侧 scope 自己的 WHERE（或它在驱动路径上原样透传该列的上游 scope 的 WHERE）的**顶层 AND 合取项**里出现 `col = <标量字面量 | ${…}>` 时，这一列在该 scope 内不可能变化，因此不计入唯一键集——`<>`、`IN (a, b)`、`BETWEEN`、`LIKE` 与「和另一列比较」都不算，嵌在 OR 里的等值也不算（契约只按 AND 拆合取项，一个 OR 整体不是等值式），键本身写成 CASE 等表达式时也不算（它只是**读**了那一列）；被扣掉的列发在 `fan_out_risks[].pinned_keys[]`，每条为 `{scope_id, column, value}`，reason 写成「右侧按 … GROUP BY，键集被连接键覆盖（dt 被等值过滤钉死为 '20260815'，不计入键集）」；扣完键集为空时右侧至多一行，同样 `safe`；键的物理穿透列只作为 reason 末尾的附注（`（键的物理来源 …）`），**不参与判定**——一个 CASE 键穿到 4 列、另一个穿到其中 2 列时，物理集合会把「右侧按 3 个键唯一」误读成「被 2 个连接键覆盖」；`path`：`grain`（粒度链路，影响输出行数）/ `argument`（某个指标的**参数路径**上的 JOIN——不改变输出行数，但会重复指标读到的行，把数值放大）/ `anchor`（**任何**聚合 scope——本层有 GROUP BY 或聚合函数，与阶段视图的「聚合」动作同一判定——的**输入子树**里既不在驱动路径也不在参数路径上的 JOIN：它的行喂给聚合、不复制输出行，右侧未证按连接键唯一时聚合前的行可能重复。这是结构定义；旧版只取「某个指标锚定到的聚合 scope」的输入子树并减去该指标自己的粒度路径，指标粒度路径上的 JOIN 与没有指标锚定的聚合（如 UNION 前一分支的聚合）之下的 JOIN 都没人判。这三条路径都不沾的旁路 JOIN 仍然不列）；**只有 `path = grain` 的风险参与 `candidate_keys` / `key_confidence` 的判定**：参数路径与锚定子树上的放大改的是指标取值而不是行身份，让它压低键置信等于用另一个问题撤销这条语句能给出的最强结论，风险本身照发；`basis` 只在 `describe --tables` 用表卡改判过这条风险时出现，取 `table_card`（见 [tables-doc.md](tables-doc.md)「表卡参与 fan_out 判定」），此时 `candidate_keys` / `key_confidence` 也按新的风险集合一并算出 |
| `output_shape.merge` | 只在 MERGE 语句上出现：`on`、`merge_keys[]`（`{target, source}`）、`other_on_conditions[]`、`whens[]`、`matched_target_pins`、`using_scope`、`using_grain`、`dedup_keys[]`、`coverage`、`extra_keys[]`、`joins_after_dedup[]`、`union_branches[]`、`using_writer_keys[]`、`table_key`、`insert_only_columns[]`、`update_columns[]`、`update_nullable_by_join[]`、`update_nullable_by_join_branches`、`update_filled_on_miss[]` | #22。MERGE 的 `shape` 仍是 `unknown`，`grain` 是写入批次的粒度（M1，见 `output_shape`）；这一块给出行形态说不出的部分：`on`、`merge_keys`、`other_on_conditions`、`whens` 原样转述契约的 `merge_spec`（见 [lineage-json.md](lineage-json.md)，`merge_keys` 即其 `key_pairs`）；`using_grain` 是从 USING 来源（ROOT 的 FROM 项）起步的粒度链路给出的 `{basis, evidence}`；链路找到去重（GROUP BY / DISTINCT / `row_number() = 1`）时，`dedup_keys[]` 是去重键**从定义它的 scope 起**逐层抬到 USING 输出列的结果，每条 `{column, derived}`——裸列投影（允许改名）是该列本身，单来源表达式（如 `concat('p_', env) AS env`）记 `derived: true`；`coverage`：`covered`（去重键都是合并键的 source 列）/ `dedup_wider`（有去重键不在合并键里，`extra_keys[]` 列出——同一个合并键在 USING 侧仍可能有多行：matched 更新会撞上多行，not matched 会重复插入）/ `no_dedup`（USING 只有驱动表的行）/ `unknown`（判不出，或从 USING 到去重之间有未证明 safe 的 JOIN——这些 JOIN 列在 `joins_after_dedup[]`）。粒度链路另有一条规则（H3）：非 ROOT 的 scope 对其 FROM 项上的 `row_number()` 窗口保留 `= 1` 时，粒度为 `window_partition`、键为窗口的分区项，`grain.via_scopes` 含这一层过滤 scope；它所在 scope 的 JOIN 照常是 fan-out 风险。`union_branches[]`（M3）在 USING 链路停在 UNION 时出现：逐个分支单独走查，每条 `{branch, scope, basis, dedup_keys?, coverage?, joins_after_dedup?}`，键按 UNION 的位置映射到 USING 输出列；`coverage` 本身仍是 `unknown`，因为各分支各自按某键唯一，不代表两个分支不会带同一个键。`matched_target_pins`（第三轮 M3）是**每个** matched WHEN 的条件都把目标表某列钉成的同一个值，`{列: 值}`（值按 SQL 写法，如 `'20260101'`）：只认条件顶层 AND 合取项里的 `<目标>.<列> = <字面量或 ${…}>`，目标按 ROOT 上目标表输入边的别名、全名或短名认；范围、OR、源侧列、与另一列比较都不算；有一个 matched WHEN 不钉这一列，就不出这一列——此时只有该值的已有行会被更新，同一合并键落在别的值上的已有行既不更新、也不会再插入。`using_writer_keys[]`（第三轮 M4b）在 `coverage` 为 `no_dedup`（USING 只是一张表 T 的行）时出现：取写 T 的那一方（同任务的另一条语句，或表卡上另一任务的生产语句）的本批写入键（去掉 T 的分区列）与合并键的 source 列比较，每条 `{label, keys, extra}`，`extra` 是写入键里合并键没有的列——同一合并键在 USING 侧可能有多行；只在比较确定时才比：USING 到 T 一路没有 JOIN、ON 里没有键对之外的条件、每个合并键的 source 都是 T 的一个裸列。它是写入方的批次键，属推断，不是 T 的已证明主键。`table_key`（M1）是 MERGE 对**目标表**提示的键，`{keys, status}`：有 INSERT 分支时为合并键的 target 列加上 `extra_keys`，`status: hypothesis`（只是推断——没有去重时 not matched 的键会按 USING 行数重复插入）；只有 UPDATE 分支时 `keys: []`、`status: update_only`（不新增行，不决定表的行粒度）。M2 三项，都只在非空时出现：`insert_only_columns[]`（既更新又插入的 MERGE：INSERT 写、UPDATE 不写的列，合并键的 target 列除外——首次插入时写定，之后不变）、`update_columns[]`（只更新的 MERGE：它改的列，其余列保持原值）、`update_nullable_by_join[]`（matched UPDATE 里取值经可能连不上的 LEFT JOIN 而来、且**每个** UNION 分支都如此（`nullable_by_join` 且没有 `nullable_by_join_branches`）的列，表达式读目标表自身列的除外，如 `coalesce(src.c, tgt.c)`：关联未命中时会把已有值覆盖成 NULL；常量 NULL 不算）。第三轮 M2 再加两项，同样只在非空时出现：`update_nullable_by_join_branches`（`{列: [分支号]}`，只有部分 UNION 分支可能写入 NULL 的列，分支号与 `union_branches[].branch` 同一套）、`update_filled_on_miss[]`（M2b，`[{column, value, branches?}]`：matched UPDATE 的列在某个分支里取自 LEFT JOIN 的可空侧、紧接着在做关联的 scope 里被 COALESCE / NVL 回填成字面量 `value`、之后只有直传——关联未命中时会把已有值覆盖成这个值，与覆盖成 NULL 是同一种风险；`branches` 只在取值经过 UNION 时出现） |
| `output_shape.validity_window` | 只在本语句写出有效期窗口时出现：`start`、`end`、`partition[]`、`default`、`condition` | 第三轮 G6。目标表的结束列 `end` 取自 `LEAD(start, 1[, default]) OVER (PARTITION BY partition… ORDER BY start ASC)`：`start` 与每个分区列都是目标表自己的裸列，LEAD 读的正是它排序的那一列，偏移为 1；窗口读目标表的**全部**行（到表为止每一层只读一个输入、没有任何逻辑块，窗口所在 scope 只开窗）；取值原样到达 `end`（途中一层 `COALESCE(…, 字面量)` 记为 `default`）。写法只认两种：整表 `INSERT OVERWRITE`，且把 `start` 与分区列原样写回；或 MERGE，ON 恰好是分区列与 `start` 的同名等值，每个 WHEN 都是无附加条件的 matched UPDATE——此时 `condition` 为 `validity_rows_unique`：MERGE 按（分区, 开始）匹配，这一对在表里不重复没有证明。同一任务里此后有语句再写 `start` 或 `end` 时不出现；别的任务的写入方由读侧按表卡核对。含义：同一分区内按 `start` 排序，第 i 行的 `end` 等于第 i+1 行的 `start`，按 `start <= X AND end > X` 读时每个分区至多一行。表卡原样转录为 `produced_by[].validity_window`，读侧的 fan_out 判定见 [tables-doc.md](tables-doc.md)「表卡参与 fan_out 判定」（`fan_out_risks[].claim.rule` 为 `R-VALIDITY-WINDOW`）。以 hash 比对关闭旧版本的写法不产出这个键 |
| `output_shape.key_claim`、`fan_out_risks[].claim` | 断言对象 `{kind, subject:{kind, ref}, content, status, rule, evidence, conditions, assumptions, defeaters}`；`key_claim` 在不认领任何键时为 `null`，`claim` 只在判定背后有断言时出现 | 断言模型（WP6）：`key_confidence` 与风险 `status` 不变，旁边说明它们**关于什么**——`subject.kind` 是 `write_batch`（本语句写入的这一批）、`query_rows`（某个查询块的输出）或 `read_view`（这次 JOIN 实际读到的行）；`rule` 是 `render/claims.py` 登记的推导规则；`status` 为 `proven` / `conditional` / `hypothesis` / `unknown`，`conditional` 时 `conditions` 写出未满足的条件（如 `partition_columns_pinned`、`keys_written`；`partition_columns_pinned` 只列仍未固定的分区列——已在 WHERE 或 ON 里等值固定（ON 里只认契约绑定到右侧输入的字段）、或已作连接键对齐的不列入）；`assumptions` 是所依赖的前提（如 `A-WRITERS-CLOSED`）；`defeaters` 是撤销证明的反证 |
| `output_shape.grain.keys[]` / `unexposed_keys[]` | `scope_id`、`name`、`expression`、`physical_sources[]` | 一个 GROUP BY 项 / 窗口 `PARTITION BY` 项 / DISTINCT 输出列 = **一个**逻辑键，无论它的表达式穿透到几个物理列：`scope_id` 是产生该键的 scope，`name` 是该 scope 的输出列名（GROUP BY 项不是投影列时为 `null`），`expression` 是原表达式，`physical_sources[]` 是穿透到的 `{table, column}` 列表；`pinned`（B9）只在这个键被它自己的 scope 等值过滤钉死为一个值时出现，形如 `{"value": "'20260815'"}`——键**留在** `grain.keys` 里（读者要看见这一行覆盖的是哪一天），但不进 `candidate_keys`、也不因为没写进目标表而算 `proven_unexposed`：一个不可能变化的列标识不了任何一行。`unexposed_keys[]` 是其余键里没有直投到任何目标列的那些 |
| `stages[]` | 拓扑序，每 scope 一项：`role`、三种来源清单、`actions[]`、`pattern_signature` | 动作类型按 SQL 生效顺序排列：`join`、`filter`、`merge_when`、`aggregate`、`having`、`window`、`distinct`、`union`、`lateral_view`、`derive`、`case_when`；`merge_when`（决定 2.2）是 MERGE 的一个 `WHEN ... AND <条件>`，文字写成「<子句>且 <条件> 时，<动作>（只决定走哪个 WHEN 分支，不过滤整条语句的行）」，从不写「只保留」；`derive` 是该 scope 输出列里 `transform` 为 `EXPRESSION` 的普通表达式派生（算术、函数调用），每列一条并带 `column`，`evidence` 取该列的 `source_logic_blocks[0]`、契约没给时取 `scope_id`；`actions[].sql_comments[]` 是该动作对应逻辑块上的注释原文（`derive` 动作取该输出列的注释，别名注释不在块表达式内），无注释时不写该键；窗口意图（R6）：`keep_latest_per_group`、`keep_first_per_group`、`keep_arbitrary_per_group`、`rank_within_group`、`pick_first_in_group`、`pick_last_in_group`、`adjacent_row_offset`、`running_aggregate`；`keep_arbitrary_per_group`（M5）是排序项全部是裸列、且都被窗口输入用等值钉成单值的去重（B9 的钉住判定：窗口所在 scope 及其下层），排序不起作用；范围条件或多一个排序项时仍是 `keep_latest` / `keep_first`。keep_latest / keep_first 去重的第一个排序项是对应单个物理 `string` 列的裸列时，文字追加「（排序列 X 为 string，按字典序；与时间先后一致取决于格式统一）」（G1c）；聚合动作的分组键与关联动作的连接键都按**逻辑名**书写（GROUP BY 项的 `expression_sql` 去限定符、连接键的 scope 级 `qualifier.column`），物理穿透结果只在 `actions[].fields[]`；`pattern_signature` 含直接输入的种类（`inputs=tables:N,scopes:M,union:yes\|no`）与 `derive=N`，不含任何名字 |
| `rules[]` | 扁平规则清单：`kind`、`expression`（SQL 原文去掉 `/* … */` 注释；注释只在 `sql_comments[]`，`fields[].expression`、`derivation[].expression`、`stages[].actions[].expression` 与连接的 `extra_conditions[]` 同此口径）、`fields[]`（带注释）、`is_partition_filter`、`sql_comments[]`、`commented_out_sql[]`、`evidence`。过滤 / HAVING 规则的 `sql_comments[]` 是它自己那一条合取项的注释（契约的 `conjuncts[].comments`；没有这个键的旧契约退回读合取项表达式里的注释），再加上写在 WHERE / HAVING 本身上的注释——那是对整个条件说的，分给每条规则；写在某一条谓词旁边的注释不再挂到兄弟谓词上。规则的注释本身是注释掉的 SQL 时（`and s <> 'D'`、`,b.x as y`、`dt = 'x' and`，按代码头判断：截到内嵌的 `--` 和第一个非 ASCII 字符为止，去掉开头 / 结尾的逗号或 AND / OR），进 `commented_out_sql[]` 而不进 `sql_comments[]`——保留，因为写在条件旁边时它记录了被删掉的条件；字段侧仍丢弃这类注释（WI-2.8 D9）。两个键为空时都不出现 | `kind`：`filter`、`having`、`join_condition`、`case_branch`、`merge_when`；`merge_when`（决定 2.2）是 MERGE 的一个 WHEN 条件，整条条件一条规则（不按合取项拆），另带 `merge_when_index`（契约块的同名键，等于 `merge_spec.whens[].index`）、`clause`（`matched` / `not_matched` / `not_matched_by_source`）与 `action`（`update` / `insert` / `delete`），不带 `is_partition_filter`——它只决定一行走哪个分支、不是行过滤，读「语句保留哪些行」的消费者（本体非空约束、指标路径过滤、等值钉住、材料包的业务日期过滤）都不读它；结构摘要把它计作「MERGE 分支条件 N 处」而不计入「过滤 N 处」；连接规则另有 `key_pairs[]`（**scope 级短形式**，与 mapping.md 第 6 节一致：`{left, right}` 为 ON 原文写法的 `qualifier.column`）/ `physical_key_pairs[]`（穿透到物理列后的结果，UNION 下一个逻辑键对会展开成多对）/ `fields[]`（键对两侧的物理端点；一侧穿透不到物理列时——内联 VALUES 码表、`count(*)` 或常量列——只列另一侧的物理键，`physical_key_pairs[]` 仍只收两侧都是物理列的配对）/ `extra_conditions[]` / `extra_condition_fields[]` / `null_semantics`（该连接类型对未命中行的固定说法：`LEFT_OUTER` / `INNER` / `RIGHT_OUTER` / `FULL_OUTER` / `CROSS` 各一句，其余类型为 `null`；有 `outer_branches` 时改为分支结论那一句；LEFT / RIGHT JOIN 补空一侧的行被同一层的 WHERE 全部丢弃时（WHERE 的顶层合取项里有一条对补空侧的列，在该列为 NULL 时必不成立，如 `=`、`IN (字面量)`、`LIKE`、`BETWEEN`、`IS NOT NULL`），改为「经同一层的 WHERE 后：右侧无匹配的左行被丢弃，效果同内关联」（RIGHT 对称）；semantic.md 的「关联：」行同此）/ `outer_branches`（只在 FULL JOIN、且同一层的 WHERE 与 QUALIFY 至少决定了一类行时出现：`{left_aliases, right_aliases, left_only, right_only, matched, null_key_kept?, write_layer?, decided_by}`。三类行——只在左侧有、只在右侧有、两侧都有——按三值逻辑各判 `kept`（每一行都过）、`dropped`（没有一行过）或 `conditional`（看别的列）；`null_key_kept` 列出只在本侧连接键非空时才成立的单侧结论（键为空的行除外）；`decided_by` 是同层过滤规则的 `rule_id`。只在能证明时发布：两侧各恰是一个输入（单表或单个子查询，不是连接结果），同层没有别的 JOIN；WHERE 里一列属于哪一侧按契约对它的绑定（`conjuncts[].fields[].input_ref_id`），绑不到两个输入之一的列按「任意」处理；只有 ON 顶层的裸列 `=` 键算匹配行的键非空。「保留」只指过了同一层的 WHERE 与 QUALIFY（HAVING 不参与），外层查询或之后的语句仍可能去掉这些行。`write_layer: true` 表示这一层就是写入目标的那一层：ROOT、只有一个 join 与 filter / case_when，SQL 只有 `SELECT … FROM … JOIN … WHERE`、WHERE 里无子查询；材料包只把这样的结论带到下游透传表）；CASE 规则另有 `branches[]` / `else`，以及只在**可证明没有任何下游读它的输出**时出现、恒为 `false` 的 `consumed`（#21-e：输出列没有 `downstream_fields`、`target_columns`、`final_target_columns`，没有任何 scope 的 `field_usage` 读它——ON 子句里的读取也算——且每个读这个 scope 的 scope 都列出了读哪些列、没有 `*`；判不准就不写）；`value_meanings[]`（WI-2.12，只在 `describe --glossary` 命中时出现，命中不到一条就整键缺席）是这条规则把列钉住的每个 code：`{column_ref, value, sql_literal, meaning}`，按 `(column_ref, value)` 去重、按规则写出的顺序排列，`meaning` 在没人回答时为 `null`。只收 `=` / `IN` / `<>` 与 CASE **条件**里的常量——`LIKE` / `RLIKE` 的匹配模式不是业务码，连接键比较的是两列而不是常量；`column_ref` 的归属与字典同一套规则（规则字段里恰好一列同名才写表名，否则写 scope 级引用，scope 级引用只认本任务观察到的条目）；`after_row_selection_fields`（只在过滤规则上、只在有时出现）是条件经窗口 / LIMIT / OFFSET / 抽样 / 无 SQL 的层读到的表列（`[{table, field}]`，来自契约同名键，见 [lineage-json.md](lineage-json.md)）：条件读了这些列，但不是这些表上的过滤，所以它们不在 `fields` 里；`scope_fields[]`（穿不到物理列的 scope 级引用 `{scope, column}`）在过滤 / HAVING 规则上另带 `generated: true`（h7-cteconst，只在为真时出现；新增键）：契约把这一列解析为只由生成值构成（该列输出的 `expression_resolution` 为 `resolved`、`source_kind: generated`——字面量、加引号的调度参数、只由它们算出的表达式、`CURRENT_DATE()` 一类系统值；不读任何表列、不是行集），条件在这里不比较任何表的列；材料包据此判一条每个引用都带此标记的过滤不在任何表上（`partition_basis: no_table`）；过滤 / having 规则的 `scope_fields[]` 另带 `renamed_from`（h7-casecutoff，新增键，非空才出现）：被引用的列以**别的名字**原样交出的表列（`biz_dt AS d`；原样透传——`DIRECT`、单来源、不是 `*`，UNION 列逐个分支——途中有没有排名 / LIMIT 层都算），形状与 `fields` 相同（`[{table, column, comment}]`），读条件的人由此知道条件里写的哪个名字代表哪一列表列；窗口、聚合、表达式列读了表列，但不是哪一列改了名，不带此键 |
| `fields[]` | 每目标字段一项，按 `target_column_ordinal` 排序：`summary`、`target_comment`、`sources[]`、`derivation[]`、`structural_role`、`nullable_by_join`、`nullable_by_join_branches[]`、`trace_complete` | 结构角色（R5）：`candidate_key`、`partition`、`measure`、`event_time`、`conditional_label`、`constant`、`attribute`、`derived`；`conditional_label` 只看**该字段自身最后一个** CASE/IF 步（链路会把分组键与度量两条线交织在一起，「任一步是常量 CASE」会让别的线的标签给这个字段命名），且要求它每个 THEN 与 ELSE 都是字面常量（或 NULL、带符号的数字字面量）——`CASE WHEN x > 0 THEN 0 ELSE x END` 这类封顶有一个分支返回列，算 `measure`（链含聚合）或 `derived`；`derivation[].grain`：`changed` / `preserved` / `unknown`；`derivation[].branch` 仅在该步发生在某个 UNION 分支里时出现，值为 `{index, label}`（分支序号与该分支的来源表）；`summary` 是**一句无标签的人话**，模板 `<目标注释｜（注释未知）>：<各 derivation 步骤用"，再"连接｜全链路仅投影时"直接取自 <表>.<列>（<注释>）">；来源 <表>.<列>（<注释>）…`。含 UNION 分支加工时，分支是**并列**关系而不是顺序步骤，改写成 `分支 1（来自 <表>）：…；分支 2（来自 <表>）：…；合并后 …`（最多 3 个分支，其余计数）；`generated_sources[]` 在句子里写成 `常量 'F_00'` / `系统值 current_date()`，JSON 里保持 `{source_type, value, transform}` 结构，它只复述本条目其它键已有的事实，且**不加反引号**（自由文本不是 catalog 断言）；`nullable_by_join` 仅在**能严格证明**该字段的取值经某个 OUTER JOIN 的可空侧到达、且其后每一步都原样传递时出现并恒为 `true`，证不出来就不写；补空一侧被同一层的 WHERE 全部丢弃的 LEFT / RIGHT JOIN 不算可空侧（见 `null_semantics`）；链路经过 UNION 时按分支逐个判定，**至少一个分支**能证明就为 `true`（第三轮 M2 起的口径：此前文档说「全部取值」，实际行为是把各分支压成一条链偶然得出的结果，会误报也会漏报），此时 `nullable_by_join_branches[]` 列出可空的分支号（与 `output_shape.merge.union_branches[].branch` 同一套编号，按 UNION scope 的输入顺序），只在不是全部分支时出现——没有这个键就是整列；`summary` 的后缀相应写「（UNION 分支 N 关联未命中时为空）」；`sql_comments[]` 是推导链上**承载本值**的各步输出列上的 SQL 注释原文（去重保序，上游在前）：从末步往上游只穿过直传 / UNION 与清洗型 IF / CASE / COALESCE（各取值位置只是该步唯一输入列或字面量），遇到其他计算步骤收它自己的注释、不再往它的输入走——计算步骤输入列的注释说的是另一个量（第三轮 G3 起；CAST、TRIM 不算清洗），无注释时不写该键；注释体本身是一段被注释掉的 SQL（`cast(null as string) as x` 这类旧写法）时**不进这个键**，也不进 `summary` 的 `；注释：` 后缀——判定保守：解析不出 SQL 形态、或没有一个 ASCII SQL 关键词时一律当成说明文字，原文仍留在契约的 `comments` 里；`summary` 末尾在**该字段自己的别名注释**存在时追加 `；注释：<原文>`——只追加别名注释而不是整条链，且这段是**引用**：它是句子里唯一不由契约推导出来的部分，反编造属性检查在扫描前先把它切掉；`value_domain[]`（WI-2.4）是这个字段观察到的取值，每条为 `{value, kind, seen_in[], closed_set, meaning}`——只在非空时出现，不传 `--glossary` 时只含本语句自己证明的取值且 `meaning` 恒为 `null`；按（`value`、`kind`）去重、按首次出现顺序排列，`kind` 取 `literal`（枚举值）或 `pattern`（`LIKE` / `RLIKE` 的匹配模式，`closed_set` 恒 `null` 且不参与封闭集判定）；`value` 去掉 SQL 引号、`sql_literal` 保留作者写的字面量；`closed_set` 是**整列**的结论（同一字段要么全 `true` 要么全 `null`）；只收该列自己输出的常量与**全链路透传**来源列被 `=` / `IN` 钉住的值，CASE 条件里的常量属于被判断的那一列，且数值/日期型目标列只接受同类型字面量。详见 [glossary-doc.md](glossary-doc.md)。`semantic.md` 的 `- 取值：` 行最多列 12 个枚举值（超过写「等 N 个，完整见 semantic.json value_domain」），匹配模式单独排在行尾的「匹配模式：…」里；`term_meaning`（WI-2.12）只在该字段 `target_comment` 为空、而字典里这个列名有人工确认含义时出现，形如 `{text, status: "confirmed"}`——它是术语不是注释，`semantic.md` 里写成独立的 `- 术语：…（人工确认）` 行，`- 目标注释：` 行照旧写「注释未知」；`sql_alias`（WI-B）只在三个条件同时成立时出现：`target_field_binding.method` 为 `ddl_position` 或 `schema_position`（#25a：没有 DDL、按元数据文件列序写入同样是按位置写入）、该投影的 SQL 别名与 DDL 同位置列名不同、且这个别名是作者写的（不是 `_col_N` / `_cN` 占位名，判定与 `alias_position_mismatch` 同一套），值为作者写的别名原文；`semantic.md` 的字段清单行与字段小节标题都会在列名后追加「（SQL 别名 `<别名>`，按 DDL 位置写入）」——否则一行顶着 DDL 列名展示作者按别名写的表达式，读者只会以为文档写错了；`lookup_keys[]`（#15）只在字段的值取自「关联侧穿透不到物理列」的行集（内联 VALUES 码表、常量列、`count(*)` 列等）时出现：值没有物理来源，决定取哪一行的是关联另一侧的物理键。从推导链上读这种行集的那一步出发，在同一 scope 里沿「两侧都穿透不到物理列」的关联向左回溯（如先 `a.k = b.src` 再 `b.dst = c.code`），收集到达的物理键，写成 `<表>.<列>`，去重保序；`derivation[].text` 在一步投影直接调用了函数目录（`function_catalog`，契约 `has_udf` 的同一份名单）不认识的函数时带「UDF 黑盒」——投影没有逻辑块，按这一步的表达式本身判定；一个内联 VALUES 列的常量步骤字面量超过 3 个时写成「内联 VALUES 的一列（N 个字面量，前 3 个：…）」，`expression` 仍是全部字面量 |
| `fields[].metric_spec` | 仅指标字段有：`subject`、`time_range[]`、`time_dependent`（仅为真时出现）、`inclusion[]`、`aggregation`、`unit`、`null_handling`、`refresh`、`post_aggregation[]`、`evidence[]` | 出现条件：`structural_role` 为 `measure` / `event_time`，或加工链里有 **AGGREGATE 步**（末步变换看不出的聚合也算；被标量函数包住的聚合同样算——`DATE_FORMAT(MAX(t), 'yyyy-MM-dd')` 的步类型是标量调用，`aggregation` 取表达式内**最外层**的聚合调用，窗口帧里的聚合不算，它不改变行数）。**聚合 scope** = 链上最后一个 aggregate 步所在 scope。口径读**两条路径**：**粒度路径（`path: "grain"`）** = 聚合 scope 加上它逐层 FROM 项下探到的 scope（JOIN 右侧永不算 FROM 项，UNION 取全部分支），决定统计对象与粒度；**参数路径（`path: "argument"`）** = 该聚合步 `expression_resolution` 指认的上游 scope（`source_scope_id` / `scope_output_trace[].to_scope_id`；无聚合步时取链末步）再逐层下探得到的 scope，去掉粒度路径已走过的部分——指标参数取自 JOIN 右侧时，**那一侧自己的日期过滤才是这个指标的时间口径**。两条路径都不沾的旁路 JOIN 右侧仍然排除，它的过滤进不了口径。`time_range[]` 取两条路径上**判定为日期列**的过滤合取项（判定依据三选一：元数据声明 date/timestamp、契约的 `is_partition_filter` 或列属 `target_partition_columns`、常量写成日期字面量或 `${…}`），`kind` 取 `literal` / `instance_date` / `parameter` / `expression` / `range`（带引号的 `'${bizdate}'` 也算 `parameter`；**`instance_date`**（WI-2.9）是等值钉住一个**日期形字面量**的 `literal`——一个任务实例本来就对应某一天，md 写成「实例日期 20260814」而不是「字面量」，写成别的形状的字面量仍是 `literal`）；`inclusion[]` 取两条路径上**其余**过滤合取项（`where: filter`）、这些路径上 JOIN 的附加条件（`join_condition`）与聚合调用内 CASE 的 WHEN 条件（`aggregate_case`，复述成「仅计 …」），HAVING 不算（它过滤的是已成形的组）；`aggregation.group_keys[].target_column` 复用 WI-1e 的「逻辑键落目标列」判定，落不到写 `null`；`unit.hint` 取自封闭词表 `金额` / `笔数` / `天数` / `时间` / `天` / `月` / `秒`，`hint_source` 为 `comment`（注释字面含 金额/元/笔数/次数/天/时间）/ `function`（COUNT；**日期差表达式**——`DATEDIFF` 给 `天`、`MONTHS_BETWEEN` 给 `月`、`UNIX_TIMESTAMP(a) - UNIX_TIMESTAMP(b)` 给 `秒`，外层套 MAX/MIN/AVG/SUM 时递归识别，`DATE_ADD(x, DATEDIFF(…))` 这类「差值再造日期」不算；或声明为时间类型的列上的 MAX/MIN）/ `type`（目标列本身是 date/timestamp）/ `null`；`time_dependent`：字段推导链或聚合参数里出现 `CURRENT_TIMESTAMP` / `CURRENT_DATE` / `NOW()` / 无参 `UNIX_TIMESTAMP()`（sqlglot 规范化后即 `CURRENT_TIMESTAMP()`）/ `RAND` / `UUID` 时为 `true`，口径卡「时间范围」行末追加「（含运行时刻函数，结果随跑批时间漂移）」；为假时**不写这个键**（写 `false` 会读成「查过且干净」）；`time_range[].mismatch`：同一列名在 grain 与 argument 两侧被钉到**不同字面量**时，两条都标 `true`，md 该行末写「（<另一条> 另一侧取前 N 日）」——方向与 N 只在两侧都写成 `yyyyMMdd` / `yyyy-MM-dd` 时算得出，否则只写「另一侧取另一天」；WI-2.9 起这句是**口径事实**而不是告警，对应的 `partition_literal_mismatch` finding 也降为 `info`；同一条路径上的两个合取项不算不一致（同一个关系被过滤两次）；`subject.argument_tables[]` 只在指标参数**全部**来自粒度路径以外的表时出现，统计对象仍是主表的记录，只是取值来自别处（md 写「<主表> 的记录，指标值取自 <参数来源表>」）；`null_handling.nullable_by_join` 除字段自身链路的判定外，还认**参数来源**：聚合参数由某个 OUTER JOIN 的可空侧（LEFT 的右侧 / RIGHT 的左侧 / FULL 两侧）进来、且聚合步及其之后没有 COALESCE / CASE ELSE 回填时为 `true`（COUNT 除外，空组答 0 而不是 NULL），此时 `null_handling.nullable_argument` = `{scope_id, join_type, side}` 指认那个 JOIN，`fields[].nullable_by_join` 同步为 `true`；字段带 `nullable_by_join_branches` 时 `null_handling.nullable_by_join_branches` 照抄，指标卡写「UNION 分支 N 关联未命中时为空」；`null_handling.default` 只读**两条能确认属于这个字段**的表达式：该字段自身的末段表达式与它自己的聚合调用（加工链是多条线交织的一个有序表——度量的步骤与分组键的步骤混在一起——整条扫一遍会把邻列的兜底写成这个指标的默认值）；其中 COALESCE 家族调用的末位参数在这两条表达式里不限层级，CASE 的 ELSE 只认**末段表达式顶层**且 ELSE 是标量常量的那一种；ELSE 是列或表达式、CASE 嵌在别的调用里（那是那个调用的参数）都写 `null`；`refresh` 取自 `task.meta`：`schedule_cycle` 或 `schedule` 有一个非空就发 `{cycle, cron, source: "task_meta"}`，两者都没有时为 `null`——周期绝不从分区列或表名推断；`post_aggregation[]` 是聚合步之后那些非透传步骤的 R4 复述原话；聚合调用被标量函数包住时，外层那一层写成 `外层 DATE_FORMAT(…, 'yyyy-MM-dd')` 排在最前——它发生在同一个表达式里而不是后续步骤里，否则读者看到的就是个裸 `MAX` |
| `confidence` | `metadata_coverage`（含 `sql_comment_counts`）、`trace_incomplete_fields`、`ambiguous_fields`、`diagnostics_available`、`fact_gap_count` / `fact_gap_types`、`warning_counts`、`findings[]`、`inferred_items` | `fact_gap_count` / `fact_gap_types` / `warning_counts` 取**顶层 + 本语句 `statement_diagnostics.<statement_id>`** 的并集（v2 诊断文档把语句自己的警告放在后者，只读顶层会把有警告的语句写成"无"）；缺口在两处都有记录，只计一次，顶层写明属于别的语句的不计；`findings[]` 每条为 `{kind, severity, text, evidence[]}`，`severity` 取 `warn`（要人处理）或 `info`（真但不用处理，WI-2.9：`hardcoded_date_literal` / `partition_literal_mismatch` / `table_comment_missing` 三个恒为 `info`；一个任务实例本来就对应某一天，分区日期写死是设计而不是缺陷）。**`severity` 是逐条的，不是按 `kind` 查表得来的**（B11）：`alias_position_mismatch` 恒为 `warn`；`target_binding` 只在同一条语句也有 `alias_position_mismatch` 时为 `warn`，否则为 `info`（按位置写入可能是整个数仓的写法，把它逐条报成线索等于没报）；`metadata_conflicts` 的 `resolution = kept_authoritative` 为 `info`（两份元数据描述同一张表、加载侧留下了权威的那份，这是加载的事实而不是这个任务的事实），其余 `resolution` 仍为 `warn`；`nondeterministic_function` 在受影响字段全是**审计列**（结构角色为 `constant` 且表达式就是那一个调用，如 `insert_time = current_timestamp()`，取值不进入任何过滤、关联、分组或派生指标）时为 `info`，text 末尾写明「仅用于审计列 …」，否则为 `warn`，`kind` 取 `duplicate_alias`（#25b，`warn`：同一个 scope 的 `alias_source_bindings` 里一个别名指向两个以上不同来源，text 写「同一 SELECT（作用域 …）里别名 … 同时指 …；列按「只有一个来源有此列」消歧」，`evidence[]` 是 scope id；跨 scope、跨语句同名不算）、`empty_string_on_non_string`（D #29，`warn`：过滤、关联或 CASE 规则里有 `列 = ''` / `<>` / `!=`，而这一列按名字恰好对应规则里的一个物理列、元数据声明的类型不是 string / varchar / char；text 只说类型不一致、结果取决于引擎的隐式转换（可能恒不成立，也可能报错），请核实清洗是否生效，`evidence[]` 是 rule_id）、`numeric_compare_on_string`（G1a，`warn`：过滤、关联或 CASE 规则里用 `=` / `<>` / `!=` / `<` / `<=` / `>` / `>=` 把列与不带引号的数字比较，这一列按名字恰好对应规则里的一个物理列、声明类型是 string / varchar / char；分区过滤不算；每张输入表合成一条，列出列名与字面量；text 只说类型不一致、结果取决于引擎怎么转换（非数字或超出范围时可能为 NULL），`evidence[]` 是 rule_id）、`string_compare_on_numeric`（W8，`warn`：上一条的反向——过滤、关联或 CASE 规则里用 `=` / `<>` / `!=` / `<` / `<=` / `>` / `>=` / `IN` 把列与非空字符串字面量比较，这一列按名字恰好对应规则里的一个物理列、声明类型是数值（int / bigint / decimal / double 等）；空字符串归 `empty_string_on_non_string`；分区过滤不算；每张输入表合成一条，列出列（带类型）与字面量；`evidence[]` 是 rule_id）、`literal_outside_comment_codes`（第三轮 G7a，`warn`：过滤、关联或 CASE 规则里把列与非空字符串字面量用 `=` / `<>` / `!=` / `IN` 比较，这一列按名字恰好对应规则里的一个物理列；它的列注释去掉全部 `【…】` 标注块后能按形状读出至少两个码，而字面量既不是其中之一、也不作为子串出现在注释里；每条规则合成一条；text 写「<列> 与 '<值>' 比较，但列注释列出的取值是 …，不含 '<值>'：注释过时，或这条比较可能永不成立」，`evidence[]` 是 rule_id；材料包同样转录）、`window_partition_narrower`（M4，`warn`：不是以 `= 1` 消费的去重窗口、所在 scope 没有 JOIN、PARTITION BY / ORDER BY 项都是裸列，而区分其输入行的键里有列既不在分组也不在排序里——键取自本语句内窗口输入自己的去重或分组，否则取写这张物理表的那方的 `batch_write_keys`：同任务的另一条语句，或另一任务在表卡上的生产语句（`describe --tables`），从不取窗口所在语句本身；text 只写结构事实「窗口 … 按 … 分组、按 … 排序；写 … 的 … 本批写入键是 …（推断为输入行的区分键），其中 … 不在窗口分组与排序里」，`evidence[]` 是窗口的 logic_block_id）、`alias_position_mismatch`（`target_field_binding.method` 为 `ddl_position` 或 `schema_position`（#25a：没有 DDL、按元数据文件列序写入同样是按位置写入） 且至少一个投影的 SQL 别名与 DDL 同位置列名不同——写错列或元数据列序过期，`evidence[]` 是这些字段的 `mapping_chain_id`；作者没写别名的投影不算错位：`SELECT a, 0, current_date()` 的后两列拿到的是 sqlglot 生成的占位名，判定先看契约的 `end_to_end_lineage[].name_is_generated`，位置绑定已把名字绑掉、该键缺席时再看占位形态 `_col_N` / `_cN`）、`partition_literal_mismatch`（多张输入表同名列的等值字面量不一致；`evidence[]` 还带上 `metric_spec.time_range` 里因此被标 `mismatch` 的字段的 `mapping_chain_id`）、`nondeterministic_function`（字段推导链、过滤条件或聚合参数里出现 `CURRENT_TIMESTAMP` / `CURRENT_DATE` / `NOW()` / 无参 `UNIX_TIMESTAMP()` / `RAND` / `UUID`——依赖作业运行时刻或随机值而非数据日期，补跑历史会得到不同结果；整条语句一条 finding，text 里按「字段 <目标列>」「规则 <rule_id>」列出，`evidence[]` 为对应的 `mapping_chain_id` 与 logic block id）、`hardcoded_date_literal`（分区/日期过滤用字面量而非 `${…}` 变量或函数）、`metadata_conflicts`（来自 2.0 诊断的 `metadata_coverage.metadata_conflicts`；`reason = privacy_refused` 的一条写成「<表>：表级元数据 <键> 的值含 @，按隐私规则未采用」，只列键名，`warn`）、`target_binding`（`target_field_binding.status` / `method`，回退时附 `fallback_reason` 的中文口径，或 `target_binding_absent_reason`；本来就没有绑定可做的语句不产出 finding——该口径改由 `confidence.target_binding_not_applicable` 承载，第 6 节的目标列绑定单行读它）、`table_comment_missing`（缺表注释的输入表与目标表）；`inferred_items` 是本文档结构推断项**按路径模式聚合后的计数**（`{"fields[].structural_role": 52, "output_shape.grain": 1, …}`），用于"哪些是推断"的自查——逐下标列出 52 条同类路径只是把一个计数写长；`metadata_coverage.sql_comment_counts` 是 `{header, output, logic}` 三个计数，说明本文档能用到多少作者批注，**只计数不判断**：没有注释的语句不是治理问题，因此它不进 `findings[]` |

两条贯穿全文的诚实规则：缺失的注释一律写 `null`（md 里渲染成"注释未知"），**绝不翻译、不同义扩写、
不按字段名猜**；连接键穿透到生成列时，该生成列的上游字段进 `rules[].extra_condition_fields`
（带 `via_generated_column: true`）而不是 `fields[]`——否则等于声称 `event_time` 是连接键。

### 语料表卡：`describe --tables`

传了 [`tables.json`](tables-doc.md) 之后，profile 再多三处，**都按归一表名匹配**：

- `inputs[].card`：这张输入表的**生产任务**证明的东西——`produced_by_task`、`grain_text`
  （一句结构化的"一行代表什么"）、`candidate_keys`、`key_confidence`、`comment`、`refresh`；
  语料内没有任务写它时为 `null`。
- `task.downstream_consumers[]`：谁读本语句的目标表，每条给 `task` / `role_in_task` / `columns`；
  本语句自己不算在内。
- `confidence.metadata_coverage.table_cards`：`inputs_with_card` / `inputs_total` / `consumers`
  三个计数，说明表卡回答了输入侧的多少。

没有传 `--tables` 时这三个键**根本不出现**，`semantic.json` 与 `semantic.md` 与表卡功能上线之前
逐字节一致——"没给语料"和"语料证明没人写"是两个答案，不会渲染成同一句。

### 语料概念层：`describe --ontology`

传了一份 [`ontology.json`](ontology-doc.md)（**只接受 `ontology-json/2`**，旧版本直接报错退出并
写明两边的 `doc_format`——`/1` 的 `relations[]` 指的是表级证据，按 `/2` 读会把它当成概念关系）
之后，profile 再多五处，**都按归一表名匹配**，且每一处都只是**复述**本体已经发布的结论，本视图
不新增任何概念判断：

- `task.concepts[]`：本语句读或写的每张表所属的概念，每条为 `{concept, name, kind, role,
  membership_basis, table, direction}`，`direction` 取 `read` / `write`；**按概念去重**，
  同一个概念既被读又被写时只发一条、取**写入**那条（「本任务产出客户的一份表示」是更强的事实，
  读的那一侧在对应 `inputs[]` 上照样看得见），位置仍留在它第一次出现的地方。
- `task.output_concept`：目标表代表的概念与它在其中的角色，`{concept, name, kind, role}`；
  本体不建模这张表时为 `null`。
- `inputs[].concept`：这张输入表的**身份概念**（同样四个键）——它**是什么**，而不是它顺带引用
  了什么：`membership_basis` 为 `reference` 的成员永远不会被当成身份。本体不建模这张表时为 `null`。
- `fields[].concept_attribute`：该目标列的物理来源列（按 `sources[]` 顺序取第一条能被概念层
  安放的）在概念层里的位置，`{concept, name, attribute}`；这一列正是该概念的身份键时**另加**
  `is_concept_key: true`（先问键再问属性）。`count(1)`、常量等没有物理来源的列两个键都不出现。
- `output_shape.grain.concept_text`：把粒度写成「一行 = 一个客户 × 日期」。三条规矩管住它
  「只是在复述粒度」这件事：概念层至少安放了**一半**粒度键才发这个键——四个键只认出一个，
  那不是粒度的另一种说法，那是四分之一个粒度；每个业务词**只写一次**，最多写 6 个
  （`CONCEPT_GRAIN_TERM_LIMIT`）——数仓把三张表按同一个 id 建键时，原来会写出
  「… × 投放单元id × 投放单元id × 投放单元id」，一件事说三遍还把整行撑长；一个概念
  **连同它自己的 id 列**一起算一个词（某个键是 `concept:unit` 的身份、另一个键是别的表上
  同一个 `unit` stem 时，「一个投放单元 × 投放单元id」是同一件事说了两遍，只有前者是概念）。
  **只要没把每个粒度键都写出来**——安放不了的、被折掉的、被上限截掉的——句末一律接
  「等 N 列」，N 是粒度键的真实个数：折叠省掉的正是这个数，它是唯一不能省的东西，
  完整键表在 `grain.keys[]` 里。属性用它自己的注释命名，没有注释才退回折叠后的 stem，
  绝不另造一个词。

**暂定概念（M1）在上面四处出现时一律带 `provisional: true`**，只在为真时出现：一张还没人说它
是什么的表被发布成概念，是给评审轮的提问，不是对业务的断言，读者必须能一眼分辨。

`semantic.md` 相应多三处：第 1 节多一行「- 涉及概念：客户（实体，写入：汇总）、消息发送（事件，
汇总读取）」（概念层覆盖不到本语句的表时写明「本语料的概念层未覆盖本语句涉及的表」，与"没传
`--ontology`"整行不出现区分开）；第 2 节的粒度行在 `concept_text` 存在时改用它（`依据…`、
`basis=…`、物理来源照旧）；第 5 节「完整字段清单」在**至少有一列被安放**时多一列「所属概念」
（写 `客户·cust_name`，该列是身份键时写 `客户·键`，其余写 `—`，暂定概念后缀 `（暂定）`）。

没有传 `--ontology` 时这五个键**根本不出现**，`semantic.json` 与 `semantic.md` 与概念层上线
之前逐字节一致。

### 确认回写：`describe --metadata-patch`

传了一份 [`metadata-patch/1`](input-formats.md) 之后，本视图再多四处，回答的是同一个问题——
**这句话是仓库的元数据说的，还是人答出来的**：

- `inputs[].comment_source`：`metadata` / `patch`；该输入表**没有**表注释时该键不出现
  （一个"来源是元数据"的空注释在回答文档回答不了的问题）；
- `fields[].target_comment_source`：同样两个取值，同样只在该字段有目标注释时出现；
- `confidence.metadata_coverage.patch`：`{tables, columns}`，本语句里被补丁写过的表数与列数；
  一条补丁都没命中时该键不出现；
- `confidence.confirmations`：`{values_confirmed, rule_values_confirmed, terms_confirmed,
  columns_patched, tables_patched}`，**恒存在**——全 0 也是事实，"这个任务还没有人确认过任何
  东西"正是回写闭环要改变的那个状态。前三个计数由 `--glossary` 填（字段取值含义、规则取值含义、
  列名术语），后两个由补丁填。`rule_values_confirmed`（WI-2.12）单独计数而不并进
  `values_confirmed`：同一个 code 写在输出字段上与写在 `WHERE` 里是读者在两个地方各问一次的
  问题，而仓库里的业务码多数只出现在后者。

`semantic.md` 里，来自补丁的注释在原文之后加一个后缀 `（人工确认）`——第 3 节输入表表格的
「表注释」列与第 5 节字段小节的 `- 目标注释：` 行各一处。行尾的 `元数据事实` 标签只为"确实有这条
注释"背书，谁说的写在注释里面。

`parse --metadata-patch` 与 `describe --metadata-patch` 走同一个函数，两条路径产出的
`semantic.json` 逐字节相同（含 `lineage_digest`）。不传补丁时前三个键都不出现。
业务方的答案怎么变成这份补丁，见 [术语与值域字典](glossary-doc.md) 的「回写闭环」。

## semantic.md 的七节与 `--sections` 名

| 节 | `--sections` 名 | 内容 | 事实来源 |
| --- | --- | --- | --- |
| 1. 任务概览 | overview | 目标表与表注释、语句类型与分区、目标表元数据来源、「本实例取数日」一行（`task.instance_dates` 非空时才出现，措辞注明日期随实例替换，多天时附「（相差 N 天）」）、结构摘要一句、「涉及概念」一行（仅 `describe --ontology`）、任务元信息一行（项目 / 负责人 / 调度周期 / 调度表达式 / 期望日期 / 任务描述，末尾按 B4 追加「上游任务 N 个」「下游任务 N 个」——只写个数不写名字，名字在 `task.meta` 里；缺哪项就不写哪项，全缺则整行不出现）、SQL 头部注释引用块（`> ` 逐行原文，标题「SQL 头部注释（原文，作者说法，非 SQL 事实）」，无注释时整块不出现）、输入表表格（注释、角色、使用列/全宽、元数据完整性、读取 scope） | `task`、`inputs` |
| 2. 输出表形态与粒度 | shape | 形态、粒度的逻辑键与依据（含穿透路径、物理来源）、键/候选键（**目标表列名**，按 `key_confidence` 措辞）、键那行下面每条 B12 说明一行「- 说明：`<scope>` 的关联放大发生在分组之前，不影响输出键唯一性」（取自 `output_shape.key_evidence[]`，没有就不出这行；`key_evidence[]` 里其它的注记不走这行）、分区列、粒度链路上逐 JOIN 的行数放大风险；`path` 为 `argument` 的 JOIN 另起一行小标题「影响指标取值的关联：」单列——它不改变行数，改变的是指标数值；被钉死的粒度键在粒度行里写成 `ROOT.dt（钉死为 '20260815'）`，`grain.basis = single_row` 时粒度行写「一行 = 全表汇总」、键行写「输出只有一行，无需键即可唯一标识」；`grain.concept_text` 存在时（仅 `describe --ontology`）粒度行的键那半句改写成「一行 = 一个客户 × 日期」，`依据…`、`basis=…` 与物理来源照旧；`grain.candidate` 存在时粒度行在「未能判定」之后接「；候选：一行 = `<表>` 的一行 × `<展开列>`（<原因>）[推断]」——`[推断]` 是给画像写作方的记号，照抄时把这个记号一起抄走 | `output_shape` |
| 3. 加工链路 | stages | 拓扑序逐阶段：角色、直接输入 / 直接读取物理表 / 上游物理表、动作行（有注释时行末追加 `（注释：…；SQL注释）`；WI-2.12：过滤 / HAVING / 关联的复述在注释之前追加 `（取值：'01'＝消费贷；…）`，只列字典已答的 code，超过 3 个写「等 N 个，见规则表」）、输出列 | `stages` |
| 4. 规则清单 | rules | 过滤 / HAVING / 连接条件 / CASE 分支，一条一行，带涉及字段的注释、`SQL注释` 列（作者写在该条件上的原话，无则 `—`）与证据 id；WI-2.12：本语句有被字典答过的 code 时，「条件」列之后多一列「取值含义」（已确认写 `'01'＝消费贷`，候选写 `'07'＝? 经营贷`，该条没有答案写 `—`），一条都没答过时整列不出现 | `rules` |
| 5. 字段语义 | fields（子开关 fields_table） | **先**出"完整字段清单"紧凑表（`#` / 字段 / 一句话语义 / 结构角色 / 口径 / 追溯，另按需插入「所属概念」列，见下，"口径"是聚合调用与时间范围的一句压缩，非指标字段写 `—`），**再**逐字段一个 `###` 小节：第一行 `- 语义：<summary>`（无标签），指标字段紧接一张固定七行的"口径"小卡（统计对象 / 时间范围 / 纳入条件 / 聚合 / 单位·类型 / 空值 / 更新频率；槽位为空时写明"未在聚合路径上发现日期过滤"这类原因，而不是省掉该行；来自参数路径的日期过滤在"时间范围"行末标"（参数来源侧）"，"空值"行在参数可空时写成"参数来自 LEFT JOIN 右侧（<scope>），关联不上时为空"；"更新频率"行在 `task.meta` 给出调度时写成"每日（cron …）"、否则写"未知（任务元信息未提供）"），随后 `- 注释：…（SQL注释）` 一行（该字段推导链上的作者原话，无则整行不出现）、目标注释、类型、来源、结构角色、逐步加工、最终表达式、追溯状态；有取值观察时在注释行后加一行 `- 取值：`（已确认写含义、候选写 `? `、都没有写「待确认」，整列封闭时行尾追加封闭说明）；WI-2.12：目标注释为空而字典有已确认术语时，`- 目标注释：` 之后多一行 `- 术语：<含义>（人工确认）`，「完整字段清单」也相应多一列「术语」（有术语的写 `<含义> ✓`，其余写 `—`），无术语时该列不出现；N5：`describe --ontology` 把至少一列安放进概念层时，「完整字段清单」在「一句话语义」之后多一列「所属概念」（写 `客户·cust_name`，身份键写 `客户·键`，其余写 `—`，暂定概念后缀 `（暂定）`），一列都没安放到时该列不出现 | `fields` |
| 6. 可信度与边界 | confidence | 元数据覆盖、追溯不完整字段、AMBIGUOUS、事实缺口、警告计数、目标列绑定一行、本文档的结构推断项统计，末尾"治理线索"小节**只逐条渲染 `severity = warn` 的 `findings[]`**（一条都没有时写"治理线索：无"），`info` 级的汇成一行"信息项：N（见 semantic.json findings）"（N 为 0 时不写这行）；有警告时指向 `scope-lineage render` 生成的 `warnings.md`（`describe` 自己不写这个文件） | `confidence`、`diagnostics.json` |
| 7. 给 Agent 的说明 | agent | 固定三行：本文档是事实骨架；业务画像另按 prompt 生成；未标 `元数据事实` 的中文含义都不是业务定义 | 固定文本 |

- 章节编号固定：`--sections` 只是隐藏章节，**从不重编号**，所以"第 5 节"在任何一份文档里都指同一件事。
- `fields_table` 不是第八节，而是第 5 节的**子开关**：传它（而不是 `fields`）会保留"完整字段清单"
  表格、去掉逐字段小节——宽任务给人读时正需要这个。传 `fields_table` 时 `fields`
  自动生效，不必同时写。

## 行语法（semantic-md/1）

机器可读性由 `semantic.json` 提供；md 的行语法只保证下面这几条。

### front matter

语句文档的文档头是一个**扁平**的 YAML front matter 块：每行 `key: value`，value 一律是 JSON
标量（可直接 `json.loads`）。不含时间戳、不含渲染器版本，保证同输入渲染字节一致。键固定为：

```yaml
---
doc_format: "semantic-md/1"
schema_version: "1.0"
task_name: "..."
target_table: "..."
stmt_kind: "..."
lineage_digest: "..."
---
```

`lineage_digest` 与 mapping.md 用的是同一个函数
（`scope_lineage.render.mapping_markdown.lineage_document_digest`，键排序紧凑 JSON 的 SHA-256
前 16 位），所以同一份 `lineage.json` 派生出的 mapping.md 与 semantic.md 摘要相同——可据此确认
两份派生文档来自同一快照。

任务文档的头不是 front matter：先一行 `# 任务语义描述：<task_id>`、一行"共 N 条写入语句；
最终产出表：…"，随后每条写语句一个 `## <statement_id>` 小节，节内是该语句的完整文档
（含它自己的 front matter）。

### 标签后缀与证据 id

每一行都以来源标签结尾，四个标签共用一套语法：

```
（<标签>[；证据 <id>[, <id>]]）
```

- `<标签>` 取 `SQL事实`、`元数据事实`、`SQL事实+元数据事实`、`结构推断`、`SQL注释` 之一。
- `SQL注释` 是唯一一个**不由本文档推导**的标签：它标记的文字是 SQL 作者写的原话，本文档只负责原样引用。带该标签的内容**从不放进 code span**——code span 在本文档里的语法含义是「逐字的 SQL 标识符或表达式」，把自由文本放进去会被人和反编造检查都读成一个真实标识符。
- `证据` 后是逗号分隔的契约 id：`logic_block_id`、`mapping_chain_id`、`scope_id`、
  或表名。没有可引的 id 时整个"；证据 …"部分省略，只留 `（<标签>）`。
- 动作行同时带 `evidence` 与 `consumed_by` 时两个 id 都列出（窗口意图要靠下游的 `= 1` 过滤
  才成立，证据链必须写全）。
- 表达式一律放在 code span 里，围栏长度随表达式内含的反引号增长；表格单元格内的 `|`
  转义为 `\|`；渲染值中的真实换行归一化为字面量 `\n`，保证"一行一个事实"。

### 不确定性记号

固定用 `⚠` 标注，绝不把猜不出来的东西写成事实：

- 第 2 节：`⚠ 有放大风险`（`risk`）/ `⚠ 未知`（`unknown`）；形态判不出时 `⚠ 粒度：未能判定（basis=unknown）`；键成立但没写进目标表时 `⚠ 键：…未输出到目标表；目标表列 … 不能唯一标识一行（key_confidence=proven_unexposed）`；
- 第 1 节输入表元数据列：`⚠ 不完整` / `⚠ 未知`；
- 第 5 节：步骤行 `⚠ 粒度=unknown`、追溯行 `⚠ 追溯：不完整——<原因>`、完整字段清单的追溯列 `⚠`；
- 第 6 节：`⚠ 追溯不完整字段`、`⚠ AMBIGUOUS 字段`、`⚠ 无 diagnostics 文档`、
  目标表列注释不可用时 `⚠ 不可用——字段语义退化为来源注释加加工复述`。

### 折叠与截断规则

长文档会折叠，但**折叠从不丢 id**：

| 规则 | 阈值 | 行为 |
| --- | --- | --- |
| 第 3 节阶段折叠 | 阶段数 > 12 | `pattern_signature` 相同的阶段合并成一张表（表里列出**全部**拓扑序号与 `scope_id`、角色、直接输入、动作摘要、输出列数，标题写"阶段 2、5、6 等 3 个同模式阶段"），并把其中第一个展开为 `####` 小节作代表；ROOT 永远单独展开 |
| 第 3 节来源边界行 | 恒定 | `上游物理表（来源边界）` 与本阶段的直接输入相同、或与上一阶段相同时省略该行（JSON 不动） |
| 第 3 节 `derive` 动作 | 同 scope 内 > 8 条 | 折叠为"派生 N 列：a、b、c…（前 3 条展开）"，其余动作行不再逐条列出 |
| 第 4 节同构规则族 | 同 `kind` / `scope`、把数字字面量替换成 `N` 后表达式相同的 ≥ 3 条 | 合并成一行"rule:021–032（12 条）：`<模板表达式>`（N 取 9…20）"；每条含多个数字时不猜哪个是 N，写"各条取值见 semantic.json rules[]" |
| 第 5 节连续透传步骤 | ≥ 2 步 | 连续的 `direct_projection` / 单分支 `union` 折叠为"第 k–m 步：直接透传（经 scopeA → scopeB → …）"；同属 UNION 分支的一段写成"各分支直接透传（经 A、B）"，**不用箭头**——各分支是并列关系，不是先后 |
| 折叠表的动作摘要 | 120 字符 | 超出部分截断为 `…`，完整动作在代表阶段或 `semantic.json` 里 |
| 阶段输出列 | 20 列 | 超出只写列数与前 20 个列名 |
| CASE 分支复述 | 6 个分支 | 超出折叠为"N 个分支，前 3 个：…"，完整分支在 `rules[].branches[]` |
| 结构推断项清单 | 恒定 | 第 6 节只按 `semantic.json` 路径分组计数，完整清单在 `confidence.inferred_items` |

`semantic.json` **从不折叠**：任何被 md 折叠或截断的内容都能在 JSON 里拿到全量。

### chunk 自包含

第 5 节每个字段一个 `###` 小节，标题用 `column_label` 携带完整身份
（`### 字段 <目标表>.<字段>`）；目标为 `directory:` 写入时按目录命名，不拼造伪表名；未绑定目标列
时不拼 `<目标表>.<字段>`——命名规则与 mapping.md 一致，按 `###` 切块后任一小节单独检索仍能自我定位。
第 3 节每个阶段一个 `###` 小节，标题带 `scope_id` 与角色，同样可单独切块。

## 节选：examples 实跑产物

下面是 `examples/tasks/customer/customer_profile_daily.json` 经 `parse` → `describe` 后
`semantic.md` 第 2 节的**原样输出**（非手写示例）：

```markdown
## 2. 输出表形态与粒度

- 形态：关联补充型投影（enriched_projection）（结构推断；证据 logic:ROOT:join:001, logic:ROOT:join:002）
- 粒度：一行对应 `ods.customer_base` 的一行（依据主表行，basis=driving_table_rows）（结构推断；证据 ods.customer_base）
- 候选键：目标表列 `customer_id`——仅为候选，输入中无主键声明（分区内）（key_confidence=candidate）（结构推断）
- 分区列：`dt`；分区列不计入候选键（元数据事实）
- 行数放大风险：
  - LEFT_OUTER JOIN `cte:latest_status`：安全（safe）——右侧 row_number 按 customer_id 分区并以 = 1 过滤（logic:ROOT:join:001）（结构推断；证据 logic:ROOT:join:001）
  - LEFT_OUTER JOIN `cte:order_summary`：安全（safe）——右侧按 dwd.order_detail.customer_id GROUP BY，键集被连接键覆盖（结构推断；证据 logic:ROOT:join:002）
```

读法：两条 JOIN 都判成 `safe`，是因为右侧分别被证明按连接键唯一（一个 `row_number() = 1`、
一个 `GROUP BY` 键集被连接键覆盖）；只承认这类可证明形态，右侧是物理表时一律 `unknown`
——物理表不声明主键，没有事实可依。

参数路径上的 JOIN 单独列在下面一组，因为它要的动作不同：粒度链路上的放大多出来的是**行**，
参数路径上的放大多出来的是**被求和的行**，输出行数一点不变、数值却偏大。

```markdown
- 行数放大风险：
  - LEFT_OUTER JOIN `subq:v`：⚠ 有放大风险（risk）——右侧未被证明按连接键唯一（结构推断；证据 logic:ROOT:join:001）
- 影响指标取值的关联：
  - `subq:v` 中的 INNER JOIN `subq:g`：⚠ 有放大风险（risk）——右侧未被证明按连接键唯一（结构推断；证据 logic:subq:v:join:001）
```

## 确定性与 golden

同一对输入文档 describe 两次字节一致：字段按 `target_column_ordinal`（缺失时回退
`output_ordinal`，再回退原序）排序，阶段按拓扑序，规则按"scope 拓扑序 + scope 内
`logic_block_id` 序"编号成 `rule:001`…，输入表按表名排序；文档里没有时间戳、没有渲染器版本、
没有 LLM 调用、没有网络请求、没有新依赖。该性质由 golden 基线测试
（`tests/core/fixtures/lineage_contract/<case>/semantic.json` 与 `semantic.md`）锁定，
另有属性测试保证文档中出现的每个表名/列名都能在源 `lineage.json` 里找到——反编造。

## 与 mapping.md 的分工

两份文档都由同一份契约渲染，不会互相漂移，但视角不同：

- [mapping.md](mapping-doc.md) 逐 scope 给技术细节：字段映射总表、逐步加工链、scope 逻辑汇总、
  mermaid 结构图。问"这一列到底从哪来、中间经过哪些 scope"读它。
- semantic.md 按拓扑序复述动作并拼上注释：输出形态与粒度、阶段动作、规则清单、字段语义。
  问"这个任务在做什么、输出表一行代表什么、这个字段什么含义"读它。
- 第 3/4 节与 mapping.md 第 6 节有事实重叠，这是两个视角看同一批 `logic_blocks`，不是两份事实源。
- 选层次的完整判据见[读语句级还是任务级？](contract-selection.md)；
  产物结构见 [`lineage.json` 输出契约](lineage-json.md) 与
  [`diagnostics.json` 输出契约](diagnostics-json.md)。
