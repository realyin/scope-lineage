[English](../en/input-formats.md) | 中文

# Core 输入格式

Scope Lineage Core 接收 SQL 内容以及两类可选元数据。它不会连接调度平台或元数据平台；调用方
负责导出文件，Core 负责将文件规范化后解析成版本化事实。

## 输入如何改变输出价值

| 输入 | 是否必须 | 主要影响的输出 | 不提供时的结果 |
| --- | --- | --- | --- |
| SQL 文本 | 是 | 全部 scope、逻辑块、表和字段血缘 | 无法解析。 |
| 任务 JSON 包装 | 否 | `task_id`、`task_dependencies`、批量输出路径 | 仍可解析 SQL，但没有调度任务依赖。 |
| 源表 Schema | 否 | `SELECT *` 展开、字段绑定、类型/注释、`related_metadata` | 显式列仍可解析；星号可能降级并产生 warning。 |
| 目标表 DDL/Schema | 否 | `target_field_binding`、最终目标字段名和位置 | 使用 INSERT 列表或 SQL 投影名，不宣称经过权威位置校正。 |
| catalog 前缀配置 | 否 | `target_table`、`source_tables`、物理字段来源中的表身份 | 默认保留 SQL 中的完整 catalog 表名。 |

输入越完整，Core 能证明的字段事实越多；但元数据不会覆盖 SQL 事实。例如 Schema 可以说明表有哪些列，不能替代 SQL 中实际使用的 JOIN、过滤和表达式。

多个来源可以按权威顺序组合：

~~~bash
scope-lineage parse \
  --input-dir exported_tasks \
  --schema rich-table-metadata \
  --schema-fallback schema_info.csv \
  --out /tmp/lineage
~~~

`--schema-fallback` 可重复。它只补充权威 `--schema` 中缺失的表；同表字段定义冲突时不会静默
合并或覆盖 DDL 顺序，v2 会在 `diagnostics.json.metadata_coverage.metadata_conflicts` 中记录。

## SQL 输入

### 单个 SQL 文件

```bash
scope-lineage parse --sql-file task.sql --out /tmp/lineage
```

文件可以包含一条或多条语句。只有受支持的写表语句生成产物，多条写表语句使用
同一个任务目录：各写语句作为 `statement_lineage` 的 `stmt:NNN` 条目记录在一份 lineage.json 中。

### 单个任务 JSON

推荐使用当前调度平台导出结构：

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

Core 当前消费：

- `meta.task_name`，缺失时依次使用 `meta.task_id` 和文件名；
- `meta.sql`，实际运行的脚本；没有 SQL 的任务见[工作流与没有 SQL 的任务](#工作流与没有-sql-的任务)；
- `meta.upstream_tasks`、`meta.downstream_tasks`，写入 `lineage.json.task_dependencies`；
- `meta.task_id`、`meta.task_name`、`meta.project_name`（缺失时 `meta.project_code`）、`meta.owner`、
  `meta.schedule`、`meta.schedule_cycle`、`meta.description`、`meta.expect_date`，以中立键名写入
  `lineage.json.task_meta`（契约 2.0 顶层），值全部转成字符串、空白转 `null`；
  `meta.upstream_tasks`、`meta.downstream_tasks` 另以任务名数组写入同一个 `task_meta`（B4，去重保序，
  空列表不发布），与写入 `task_dependencies` 的是同一份登记，只是那里保留完整记录。

**`meta.owner_email` 按名排除，不进入任何产物。** 它是个人联系方式，对数据没有解释力，而产物会在系统之间
流转；需要联系人时请回到任务系统。未列出的 `meta` 键（如 `instance_id`、`project_dir`）同样被忽略，
导出方加字段不会连带加宽契约。完整键表见 [task-lineage-v2.md](task-lineage-v2.md)。

`.sql` 输入没有 `meta`，产物里因此**没有** `task_meta` 键——缺席表示没有输入提供元信息，而不是这个任务
没有负责人或调度。

`meta.description` 是其中唯一的自由文本，人写它的方式和写注释一样，**默认按与 SQL 注释同一套规则做联系方式遮蔽**：
邮箱替换为 `<email>`、手机号替换为 `<phone>`、身份证号替换为 `<id>`，句子其余部分原样保留；其余各项是导出方产出的
标识、名称和调度表达式，不做改写。`--schema` / `--target-ddl-metadata` 读进来的列注释与表级文字走同一套遮蔽
（E1）——列注释同样是人写的自由文本。`parse --no-redact-comments` 同时关闭 description、元数据注释与 SQL 注释的
遮蔽，`parse --strip-comments` 只丢弃 SQL 注释、不影响 `task_meta` 与元数据注释。遮蔽是形态匹配，不保证穷尽——细则见
[lineage-json.md](lineage-json.md) §18.3。

最终采用的任务名也会成为输出目录的一个组件。任务名可以含空格和 Unicode，但绝对路径、`.`、
`..`、NUL、`/`、`\` 会被拒绝，不会被当成路径解释。依赖证据里的 `source_file` 在单文件模式下
只记录输入文件名，在目录模式下记录相对 `--input-dir` 的 POSIX 风格路径，绝不会写入调用方的
本机绝对路径。

依赖对象会尽量规范化为以下 value：

| 输入 key | 输出位置 | 含义 |
| --- | --- | --- |
| `task_id` | `dependency.task_id` | 调度平台任务 ID。 |
| `task_name` | `dependency.task_name` | 任务显示名。 |
| `project_name` | `dependency.project_name` | 可选项目名。 |
| `task_group` | `dependency.task_group` | 可选任务组。 |
| 表名字段 | `dependency.dependency_table` | 依赖关联的表；字段名由输入适配器识别。 |
| 完整输入对象 | `dependency.raw_record` | 保留原记录，便于追溯，不用于替代规范化字段。 |

其他平台字段可以保留在输入中，但当前不会复制到 Core 输出。旧的顶层
`{"task_name": "...", "sql": "..."}` 格式仍受支持，但没有 `meta` 时不会产生声明式任务依赖。

### 任务 JSON 里的调度模板与参数表

`meta.sql` 是任务的一次运行：调度参数都已替换，调度平台填进去的值和作者写死的常量长得一样。任务 JSON 可以
在它之外带两个字段：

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

- `meta.task_sql`：调度平台保存的脚本，`${name}` 参数没有替换。它是非空字符串时，`parse` 读它而不是 `meta.sql`；
  没有这个字段（或为空）时与以前完全相同。有它时 `meta.sql` 仍然必须有。
- `meta.task_parameters`：参数表，写成对象 `{名字: 定义}`，或列表，每项 `{"name", "value"}`（`paramKey` /
  `paramValue` 作为这两个键的别名也接受），可带一句使用者自己写的 `description`。定义原样保留，工具不解读它
  （日期写法是调度平台的）。只在有 `meta.task_sql` 时才读。

只代入**解析器认定出现在表名里**的参数：模板原样解析；表 id 里带 `${name}`、参数表给的值是标识符或点分标识符
（`^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$`，如 `dwd` 或 `cat.dwd`）的，在 SQL 里按记号把这个参数代入——字符串字面量和注释里的同名参数不动，反引号里
的照样代入——再解析一遍。代入前带这个参数的每张表，代入后都以「参数换成值」的名字出现、且语法状态没有变差，
才保留；否则撤销，照旧报「输入信息不全」（[diagnostics-json.md](diagnostics-json.md)）——点分值代入后名字超过
`catalog.库.表` 三段（如 `cat.${db}.t` 配 `db=a.b`）的就在这一步撤销。是纯数字、没给，或是保留字（代入后表会消失
或解析降级）的，都不代入。参数名区分大小写。不在任何表 id 里的参数（值里的
`'${bizdate}'`、`t.${col}`、`extract(day from ${d})`）一律不动。

已知边界：一个参数既在表名里、又在别处裸用（不在字符串里）时，两处都会被代入。

用了模板时，`diagnostics.json` 的 `warnings[]` 有一条 `task_template_sql_used`，写明每个被代入的参数代入了几处。
`semantic packet --tasks` 按这一条决定材料包读哪份 SQL：有这一条的读模板（同样代入），没有的（升级前解析的，
或用了开关的）读 `meta.sql`，所以材料包里的 SQL 原文总与血缘出自同一份。材料包第 2 节在「期望日期」之后多一行
「调度参数」，日期字面量写成写死的值、不带与期望日期的偏移（见 [table-semantics.md](table-semantics.md)）。

`parse --instance-sql` 整体切回读 `meta.sql`，产物与没有这两个字段时逐字相同；`semantic packet` 不需要对应的开关。

`meta.task_sql` 不是字符串、参数表形状不对、同一个名字给了两个不同的定义：都是输入错误，不静默回退。没有 `meta`
的旧式任务 JSON 不认这两个字段。两个字段都不会进 `lineage.json` 的 `task_meta`。

### 工作流与没有 SQL 的任务

工作流导出成一个任务 JSON 时 `meta.sql` 是空的：脚本在 `meta.subtasks[]` 里，每项的形状与 `meta` 相同；
`meta.workflow_dag`（`nodes` 有 `id`、`label`，`edges` 有 `source`、`target`）说明先后。`parse` 把每个子任务当作一个任务：

- 任务名是 `<工作流>__<子任务>`，两个子任务同名时再加 `__<task_id>`；`task_meta` 带 `workflow_name`，登记了才有
  `workflow_task_id`；
- 子任务没写的负责人、项目、调度、说明、期望日期取工作流的；
- 上下游任务先取 DAG，再取它自己登记的；最前和最后的子任务取工作流的上下游；
- 读不了的子任务单独算输入失败，其余照常解析。

哪里都没有 SQL 的任务（多半是数据同步）不算失败：会打印出来，在摘要行计作 `no_sql`，批量时列进 `--out` 下的
`tasks_without_sql.json`；它没有血缘。SQL 丢了才算失败：导出报了错、有 `task_sql` 却没有 `sql`、工作流没带子任务。
什么都没解析出来时退出码非 0。

### 任务目录

```bash
scope-lineage parse --input-dir exported_tasks --out /tmp/lineage
```

若导出目录有意混放其他 JSON，应显式筛选，不要让非任务文件拖成批次失败，也不要猜它的结构：

```bash
scope-lineage parse \
  --input-dir exported_tasks \
  --include-glob '*_info.json' \
  --exclude-glob '*_archived_info.json' \
  --out /tmp/lineage
```

两个 glob 参数都可重复，只对 `--input-dir` 生效。不传时仍递归处理全部 `*.json`，保留“错误可见”
的默认行为。

`--input-dir` 本身也可重复：一份语料分散在多棵树下时，一次运行全部读入。

```bash
scope-lineage parse \
  --input-dir exported_tasks/domain_a \
  --input-dir exported_tasks/domain_b \
  --out /tmp/lineage
```

各目录按给出的顺序遍历；同一个文件被多个目录同时命中（父目录与其子目录、或同一棵树的两种写法）
只解析一次，归属第一个命中它的目录。glob 对每个目录分别生效。每个文件的相对父目录是相对**它
自己那个** `--input-dir` 算的，`task_dependencies[].source_file` 也一样——所以两棵树里同名的相对
路径仍然会按输出冲突处理，而不是静默覆盖。

Core 递归读取目录内的 `*.json`，并保留源文件的相对父目录。两个输入若在同一相对目录使用相同
任务名，会被视为输出冲突，不会静默覆盖。

## catalog 前缀配置

Spark/Hive 环境可能用三段表名 `catalog.database.table`。Core 默认保留完整名称，因为无法仅凭
三段结构安全判断第一段究竟是 catalog，还是业务命名的一部分。

如果确认以下两种写法表示同一张物理表：

```text
warehouse_catalog.ods.customer_base
ods.customer_base
```

可以在本次命令中声明允许剥离的首段 catalog：

```bash
scope-lineage parse \
  --input-dir exported_tasks \
  --catalog-prefixes warehouse_catalog,spark_catalog \
  --out /tmp/lineage
```

固定部署环境或 Python API 调用可以使用环境变量：

```bash
export SCOPE_LINEAGE_CATALOG_PREFIXES="warehouse_catalog,spark_catalog"
```

配置优先级和行为如下：

| 配置 | 行为 |
| --- | --- |
| 传入 `--catalog-prefixes` | 使用命令行逗号分隔列表，并覆盖环境变量。 |
| 未传命令行参数，但设置环境变量 | 使用 `SCOPE_LINEAGE_CATALOG_PREFIXES`。 |
| 两者均未设置 | 不剥离任何 catalog，保留 SQL 中的完整表名。 |
| 显式传入空字符串 | 使用空列表，即本次运行不剥离 catalog。 |

例如配置 `warehouse_catalog` 后，`lineage.json` 中的表身份会统一为：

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

注意：

- 只配置确认属于 catalog 的首段名称，不要配置 `ods`、`dwd` 等 database 名；
- 同一批输出必须使用同一策略，否则同一物理表可能产生两个身份；
- 这是部署/批次级解析策略，不是某个 SQL 任务的业务属性，因此不放进任务 JSON；
- Schema 和目标表元数据仍可以填写完整表名，但它们不会替代本配置来决定 Lineage 中是否保留 catalog。

所有层都按同一条规则（表身份）读表名：去掉标识符引号、统一小写（目标表也一样，`INSERT INTO MART.Y` 和
`mart.y` 是同一张表），首段 catalog 只在配置了时才剥。没配置的三段名保持原样，所以 `cat1.ods.t` 和
`cat2.ods.t` 在血缘、表卡和字典里都是两张表。只差限定级别的写法，在恰好只有一个候选时仍然能找到对应的表：
键为 `ods.t` 的 Schema 能描述读 `lake.ods.t` 的语句，读裸名 `orders` 的语句并入 `ods.orders` 的表卡。
有两个候选时（`ods.t` 旁边同时有 `cat1.ods.t` 和 `cat2.ods.t`）两个都不选。`tables`、`glossary`、
`catalog` 同样读 `SCOPE_LINEAGE_CATALOG_PREFIXES`；`--catalog-prefixes` 只作用于 `parse`。
目录（catalog）自己的表名是 `db.table`，所以目录匹配取规范化后表名的最后两段。

## 源表 Schema 元数据

`--schema` 接收一个 JSON/CSV 文件，也可以接收一个包含富 JSON 的目录，用于源字段解析、
`SELECT *` 展开，以及字段类型和注释补全。推荐使用带字段序号和 DDL 的富 JSON；CSV 仅作为
兼容候补。

### 推荐：带 Schema 和 DDL 的 JSON

每张表一份 JSON；传目录时会读取目录中的表元数据文件并按版本时间选择每张表的最新版本：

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

列还可以带 `columnDesc`（或 `column_desc`、`description`）：比注释更长的说明，比如每个码的含义。它比注释说得多时，
`semantic packet` 把它放在注释旁边；血缘输出不带它。几个来源都有时，`--schema` 优先于 `--schema-fallback`。

源表顺序按以下层级确定：

1. `ddl` 能成功解析时，DDL 字段顺序优先；
2. 没有 DDL 时，按 `schema[].columnIndex` 排序，序号必须从 0 开始且连续；
3. 富 JSON 的结构无效时直接报元数据错误，不会静默退回猜测顺序。

表级键也会被读取，归一化成 `table_metadata`（`table_name_cn`、`table_desc`、`domain`、
`domain_path`、`project`、`project_code`、`owner`、`table_label_layer`、`physical_type`、
`is_partitioned`），随契约的 `related_metadata.*.table_metadata` 输出，并支撑 semantic 的
输入表注释与表卡的"这张表是什么"。键名中立：`table_alias`/`table_comment`/`comment` 都可以给
出中文表名，`buzi_domain`/`domain` 都可以给出业务域。含 `@` 的值（邮箱，例如 `tbl_pic`）在加载
时被丢弃；表级事实的候选键因此被丢弃时，`diagnostics.json.metadata_coverage.metadata_conflicts`
记一条 `reason: "privacy_refused"`，`issues[]` 只写键名（`table_desc contains @, refused by
privacy rule`），不写原值。时间戳与质量率不进表级事实。完整键表见
[`lineage.json` §12.2](lineage-json.md#122-related_metadata)。

`--schema` 还兼容聚合式轻量 JSON。它没有显式字段序号或 DDL，`columns[]` 数组顺序就是字段
顺序：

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

字段 value 至少需要 `name`；`type` 和 `comment` 可选。Schema 中的 table key 应使用 SQL
可解析的完整表名，例如 `ods.customer_base`。轻量 JSON 还兼容下面的简写：

```json
{
  "ods.customer_base": [
    {"name": "customer_id", "type": "bigint"},
    {"name": "customer_name", "type": "string"}
  ]
}
```

完整富 JSON 多表示例见
[`examples/metadata/schema_info.json`](../../examples/metadata/schema_info.json)。

### 候补：CSV

兼容 CSV 表头：

```csv
table_name,column_name,column_type,column_comment
ods.customer_base,customer_id,bigint,Synthetic customer identifier
ods.customer_base,customer_name,string,Synthetic display name
```

`type`/`data_type`/`column_type` 和 `comment`/`column_comment` 是兼容别名。同一张表在 CSV
中的行序会被当作字段顺序，所以它仍能展开 `SELECT *`；但 CSV 没有显式 `columnIndex`，也没有
DDL 交叉校验。只有导出端能够保证行序时才应依赖这一能力。

富 JSON 的结构与 `--target-ddl-metadata` 相同，所以同一个包含全部表元数据的目录可以同时传给
两个参数。`--schema` 将其中的表作为源字段候选；`--target-ddl-metadata` 只对当前 SQL 的目标表
执行权威位置绑定。

## 目标表 DDL/Schema 元数据

`--target-ddl-metadata` 接收一个 JSON 文件或目录。目录中每张目标表使用一份 JSON：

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

DDL 与 Schema 的字段集合必须一致。存在同一表的多份元数据时，Core 使用 `query_time` 或
`ddl_update_time` 选择唯一最新版本；无法排序或结构冲突会明确失败。

目标结构的优先级如下：

1. `ddl` 能成功解析时，以 DDL 中的字段顺序和分区定义为权威事实；
2. `schema[]` 按字段名与 DDL 交叉校验，并补充类型、注释和显式位置；
3. 没有 DDL 时，按 `schema[].columnIndex` 排序，序号必须从 0 开始且连续；
4. CSV 不支持目标表权威绑定，只能作为源表 `--schema` 的候补格式。

关键 key/value：

| Key | Value | 用途 |
| --- | --- | --- |
| `table_name` | `database.table` | 与 SQL 目标表匹配的规范名称。 |
| `full_table_name` | catalog 完整表名 | 保留 catalog 信息并辅助匹配。 |
| `schema[]` | 字段对象数组 | 提供权威字段顺序、类型和分区标记。 |
| `schema[].columnName` | string | 最终目标字段名。 |
| `schema[].columnIndex` | integer | 从 0 开始的权威字段位置。 |
| `schema[].isPartition` | 0/1 或 boolean | 标记分区字段；静态分区不占 SELECT 投影位置。 |
| `ddl` | CREATE TABLE string | DDL 解析成功时优先作为字段权威来源。 |
| `query_time` / `ddl_update_time` | 可排序时间 | 多版本元数据选择依据。 |
| `data_source` | string | 元数据来源标识，便于追溯。 |

## 元数据补丁（metadata-patch/1）

`--metadata-patch` 接收一份**人工确认过的**注释补丁（可重复，后面的文件覆盖前面的）。它是
待确认清单的回写终点：业务方答了"这个字段是什么意思"，而团队又写不进数仓的 catalog 时，
答案落在这份本地文件里，而不是丢失在一份 markdown 里。**它不修改任何源元数据文件。**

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

| Key | Value | 用途 |
| --- | --- | --- |
| `doc_format` | `metadata-patch/1` | 可省略；写了就必须是这个值，否则退出码 2。 |
| `tables` | `{"db.table": {…}}` | 表级事实，键名与富 JSON 元数据同一套（`table_name_cn`、`table_desc`、`domain` …），并进 `table_metadata`。 |
| `columns` | `{"db.table.column": {…}}` | 列注释；只认三段式的键，`表.列` 两段式不收（无法区分表名与列名，猜错就是把注释写到别处）。 |
| `confirmed_by` / `date` | string | 谁在哪天确认的；原样保留在补丁文件里，供复核。 |

规则：

- **补丁优先**：同一列同时有 schema 注释与补丁注释时，产物里是补丁的那条；
- **只改注释，不改结构**：补丁不带类型、不增列——列宽是数仓的事实，`SELECT *` 靠它展开；
- **带标记**：被写过的列多 `comment_source: "patch"`，被写过的表多 `table_metadata.patch_applied: true`；
- **注释同样遮蔽**：补丁里的列注释与 `table_name_cn` / `table_desc` 在读入时就过一遍与 schema 注释相同的遮蔽（`<email>` / `<phone>` / `<id>`），`parse --no-redact-comments` 一并关掉；
- **表名匹配**与 schema 一致：大小写不敏感，`catalog.db.table` 与 `db.table` 是同一张表；
- **没命中的键只报告不报错**：运行结束打印 `unmatched=N` 并列出键，拼错的键不会被静默吞掉；
- **读不进来的条目同样报告**：不足三段的列键（`a.amt`）、含 `@` 的表级事实（被隐私规则拒绝）打印为 `rejected=N (键 (原因)、…)`（`describe` 写作 `patch_rejected=N`），只写键和原因，不回显原文；
- 文件不存在、不是合法 JSON、顶层不是对象、或 `doc_format` 是别的值时退出码为 2。

`describe --metadata-patch` 接收同一份文件，对已经写好的 `lineage.json` 在内存里做同样的覆盖
再派生视图——不重跑 parse 也能看到答案落地，磁盘上的产物不会被改写。两条路径产出同一份
`semantic.json`（含 `lineage_digest`）。回写文件怎么从画像生成，见
[术语与值域字典](glossary-doc.md)。

## 列样例值（samples/1）

`scope-lineage tables --samples` 接一份**别人导出的**列样例值，Core 自己永远不连数据库取数。
一份表头为 `table,column,value[,count]` 的 CSV、一个装着这种 CSV 的目录，或一份 `samples/1`
JSON 都可以：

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

| Key | Value | 用途 |
| --- | --- | --- |
| `table` | `db.table` 或全限定名 | 按表身份规则匹配：忽略引号和大小写，剥掉已配置的 catalog；只差限定级别的写法，在文件里不可能是别的表时才算匹配。 |
| `column` | 列名 | 忽略大小写；表或列在语料里不存在时进 `samples_applied.unmatched[]`。 |
| `value` | 任意标量 | 去首尾空白后脱敏、超过 64 字符截断；空值跳过。 |
| `count` | 整数，可省 | 给了就按它从大到小排；整列都没给就按文件顺序。 |

规则：

- **一定脱敏**：邮箱、手机／国际号码、身份证号按形状掩码，与 SQL 注释同一套规则，**没有关掉
  它的开关**——样例值是本工具见过的最容易带个人信息的输入；
- **每列最多 N 个不同的值**：默认 5，`--samples-top` 可改；
- **没命中的键只报告不报错**：运行结束打印 `samples_unmatched=N` 并列出 `表.列`；
- 文件不存在、CSV 表头不对、JSON 不是 `samples/1`、`count` 不是整数时退出码为 2。

产物里对应 `columns[].samples[]`、`coverage.columns_sampled` 与顶层 `samples_applied`，
详见[表卡文档](tables-doc.md)。

## 平台表画像（table-profile/1）

可选输入：数据平台对一张表的实测，以及平台上其他 SQL 怎么读它；每表一份，Schema 是
`scope_lineage/schemas/table-profile.schema.json`。本体 skill 的 `scripts/table_detail_to_profile.py <导出目录> <输出目录>`
从平台的表详情导出转出（每表一个目录，含 `表语义_<库.表>.json`，以及可选的 `实测/downstream_join/_tt.json`、
`_join_analysis.json`）。负责人、任务负责人、邮箱都不进文件，敏感列与脱敏列不留取值；探查没读到行的不留实测；
去掉零宽字符；连接条件只在别名能说明属于本表时才算本表的。导出的格式版本不认识时退出码 2。

数出来的与推断的分开放。下面这些键都是可选的，以前转出的画像仍然合法：

| 键 | 说什么 |
| --- | --- |
| `columns[].description` | 平台登记的字段长说明，邮箱、电话、证件号和负责人姓名已遮盖。是登记的文字，不是实测 |
| `platform.primary_key` | 平台标为主键的列。是登记的，不是实测；标记既不是 true 也不是 false 的列进 `dropped` |
| `columns[].dimension` | 导出方为这一列读的维表：`meanings` 是这一列出现过的码的含义；`other_meanings` 是同一批码里这一列没出现的，`filter` 是取这批码的条件，两者只用来给别处的同名列补含义 |
| `columns[].distribution` | 数值列的近似 `p25`、`p50`、`p95`、`mean` |
| `columns[].top_values` | 低基数列里至少出现两次的值与行数；不是全部取值（全部取值在 `values`，`complete: true`） |
| `join_checks.verified[]` | 平台数过的关联：`target`、`pairs`、`cardinality`（本表对对方，`one_to_one` / `one_to_many` / `many_to_one` / `many_to_many`）、两侧键是否唯一与 NULL 行数、各读了哪个分区。只对读到的分区成立；`target_whole_table: true` 才是对方整表 |
| `join_checks.not_verified[]` | 没测成的关联与原因（`status`、`reason`）；说明不了多或一 |
| `columns[].candidates.unit` | 导出方**推断**的单位：`value`、`source`、`model`、`confidence`、`evidence` |
| `columns[].candidates.meanings` | 导出方**推断**的码值含义：`values`（值 → 含义）与同样的来源字段；只是把值重说一遍的、数据里没出现的值不收 |
| `platform.description` | 表的长说明，脱敏方式与列相同；没人填过的模板进 `dropped` |
| `columns[].declared` | 平台的其他标记：`is_unique`、`is_null`、`is_enum`。是登记的，不是实测；只收 true 和 false，其余进 `dropped`。`is_null` 指「可以为空」还是「见过空值」，导出方没有说明 |
| `grain_tests[].source` | 谁提出测这个列组，如 `platform_key`、`downstream_join_key`、`exporter_inference` |
| `quality_checks[]` | 平台质量任务：查什么（`description`）、登记的分区取值（`expected_partitions`）。不说明查过了 |
| `source_conflict` | 质量任务登记的来源对实测来源：`expected`、`measured`、`missing`、`unexpected` |
| `snapshot_leads[]` | 时间列最新值占多少行（`latest`、`rows_at_latest`、`rows`、`distinct`）。行数是数出来的，「这列记的是加工时间」只是线索 |
| `risks[]` | 导出方规则列出的风险，与 `snapshot_leads` 重复的不收 |
| `columns[].candidates.category`、`.additivity` | 导出方**推断**的列类别与能否相加，来源字段同上；`source: exporter_rule` 表示出自规则，不是模型 |
| `columns[].candidates.business_date`、`.sensitive` | 导出方怀疑是业务日期或敏感列，以及谁怀疑（`sources`） |
| `candidates` | 导出方对整张表的推断：`grain`、`pitfalls[]`、`join_advice[]`；可能带出敏感列取值的文字进 `dropped` |

`candidates` 里的一律是候选，不是事实：读它的地方都标「候选」，也从不据此把单位或含义当作已确认。

加 `--schema-out <目录>` 时，脚本还会把每张表的列（列名、类型、注释、长说明、分区列）写成富表元数据，每表一份
`{"table_name", "schema": [...]}`。把这个目录作 `--schema-fallback` 传给 `parse`、`tables`、`domain-profile evidence`
或 `semantic packet`：它只补 `--schema` 里没有的表，`--schema` 有的表一律以 `--schema` 为准。

`semantic packet --table-profiles <输出目录>` 读它们（见表语义参考）；接受这个选项的其他命令见本体目录参考。
不带这个选项时什么都不变。

## 码值字典（code-dictionary/1）

可选输入：owner 的码值字典，存储的码与含义，不挂具体表和列；Schema 是 `scope_lineage/schemas/code-dictionary.schema.json`。
本体 skill 的 `scripts/enum_csv_to_dictionary.py <csv> <out.json>` 从表头为 `序号,表分层,分类,ods枚举值,枚举说明` 的 CSV
转出：每个「序号 + 分层」一个码值集；空值行和完全重复的行丢弃并计数；含条件写法（`a = 'x'`、`in (...)`、`is null`…）的
序号单独存为「定义」，不当码值集；一个值有两种含义时两种都保留。

## 失败策略

默认情况下，任一输入读取失败或任一语句 `parse_status=failed` 都返回非零退出码。已经成功解析
的其他输入仍会写盘，便于定位批量任务中的局部问题。只有调用方明确接受部分结果时才传入
`--allow-partial`；该选项不会把失败状态改成成功，也不会删除诊断。

## 输入错误与血缘不确定性的区别

- 文件不存在、JSON 无法读取、SQL 丢失（见[工作流与没有 SQL 的任务](#工作流与没有-sql-的任务)），`meta.task_sql` 不是字符串或 `meta.task_parameters` 形状不对：输入错误，CLI 返回失败；
- SQL 语法无法形成支持的写表语句：`parse_status=failed`；
- SQL 可以解析但缺 Schema、alias 或唯一字段来源：可能仍有 Lineage 产物，同时通过 warning、`trace_complete=false` 或 fact gap 表达不确定性；
- `--allow-partial` 只决定批量命令是否因局部失败返回非零，不会提高任何血缘事实的可信度。
