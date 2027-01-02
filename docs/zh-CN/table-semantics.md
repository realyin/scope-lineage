[English](../en/table-semantics.md) | 中文

# 表语义（`table-semantics/1`）：材料包、校验、确认、渲染

表语义针对一张目标表，用业务读者的话回答：这张表是什么、一行是什么、怎么更新、怎么取一天和一段时间、
收哪些记录、数据从哪来给谁用、每个字段什么意思怎么算、字段有哪些码值、要注意什么。

文档由模型写、由机器对照事实校验。Core 只做确定性的工作，从不调用模型：

- `scope-lineage semantic packet` 把写一张表所需的全部事实收成一份**材料包**——表的元数据、每个生产任务
  及其 SQL、输入表、语义画像已经推出的血缘事实；
- `scope-lineage semantic validate` 用 JSON Schema 和材料包（十三项交叉校验，外加只看文字的第 14 项）检查写好的
  `table-semantics/1` 文档，逐条列出要重写的地方；
- `scope-lineage semantic confirm` 把人的回答写回文档，每次写作之后都可以重放；`scope-lineage semantic facts`
  把这些回答逐条打印出来，交给写作者；`scope-lineage semantic probes check` 不执行地检查为待确认问题写的平台查询；
- `scope-lineage semantic render` 把文档渲染成每表一页和一页索引，并与本体目录的概念页互相链接；
- `scope-lineage semantic status` 读回一个运行目录，报告每张表走到哪一步，并把下一步要处理的表分好批；
  `scope-lineage semantic fixed` 记录一次修订已经做完。

写文档（提示词、重写循环）属于 Agent 技能：提示词在 `skills/scope-lineage-ontology/references/table-semantics-prompt.md`，
编排步骤见技能的 `SKILL.md`。

[`examples/table-semantics/`](../../examples/table-semantics/) 里有一份为演示表手写的示例文档和一份
配套的确认文件；两者和它们描述的演示语料一样，都是虚构的。

## 位置

| 步骤 | 谁来做 | 命令 | 产出 |
| --- | --- | --- | --- |
| 1. 材料包 | 机器 | `semantic packet` | `<out>/<db.table>/packet.md` 与 `packet.json` |
| 2. 写作 | 模型，经 Agent 技能 | — | 每表一份 `table-semantics/1` JSON |
| 3. 校验 | 机器 | `semantic validate` | 文字摘要，或 `--json` 报告（其中的失败清单就是重写提示） |
| 4. 渲染 | 机器 | `semantic render` | 每表一页 `<db.table>.md` 与 `index.md` |
| 5. 确认 | 人回答，机器套用 | `semantic confirm` | 带 `confirmed` 标记的文档 |
| 贯穿 | 机器 | `semantic status` | 每张表的阶段与标记；`--next` 给出下一步的分批 |

## 五分钟跑通演示

所有输入都是仓库自带的虚构样例：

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

`validate` 每份文档打印一行（`demo_dwd.dwd_party_customer_info_df: 53/53 checks passed
(100.0%)`），最后是合计。示例的 `packet_digest` 对应当前安装的 SQLGlot 渲染出的材料包；换一个 SQLGlot
版本，摘要检查可能把示例报为过期，其余检查照样通过。演示语料按 `_df` / `_di` 约定给表命名，所以打包时带上示例领域配置，
由它开启这条约定（见[领域配置](domain-profile.md)）。

## `semantic packet`

### 输入

| 选项 | 必填 | 含义 |
| --- | --- | --- |
| `--lineage` | 是 | 一个 `lineage.json` 或一棵目录——与 `describe` 同一套遍历，连同每份文档旁的 `diagnostics.json` |
| `--tasks` | 是 | 解析血缘所用的任务 JSON 目录；用 `parse` 自己的任务读取器读，取每个任务的 SQL |
| `--schema` / `--schema-fallback` | 否 | 元数据，与 `parse` 同一套参数和加载器；不给时列和注释取自血缘 |
| `--tables` | 否 | `scope-lineage tables` 写出的 `tables.json`；不给时先从 `--lineage` 建表卡 |
| `--only` | 否 | 一张或多张目标表（`db.table`，忽略目录前缀）；名字不存在时退出码 1 |
| `--glossary` | 否 | `scope-lineage glossary` 写出的 `glossary.json`；每个目标列和输入列带上字典已确认的码值含义（`confirmed_values`），见「已确认的事实」 |
| `--metadata-patch` | 否 | 审过的 `metadata-patch/1` 文件，可重复；在内存里覆盖到血缘和 `--schema` 的注释上，被覆盖的注释标 `comment_source: "patch"`；文件读不了时退出码 2 |
| `--out` | 是 | 输出目录：每张目标表一个 `<db.table>/` |
| `--domain-profile` | 否 | `domain-profile/1` 文件；其中的 `table_name_convention` 说明哪些表名后缀表示全量快照表、哪些表示增量表（见下文 `name_convention`）。不给时任何后缀都不算数。文件读不了时退出码 2。见[领域配置](domain-profile.md) |

语料里每张被任务最终写入的表都会生成材料包（会话视图和临时表不算目标表）。`--tasks` 里找不到任务 JSON 的
任务照样打包、只是没有 SQL；摘要行以 `tasks_without_sql` 计数。

给了 `--only` 时不再为整个语料建画像。写或读一张表的文档一定写着它的名字，所以只解析字节里含有所请求表名的
血缘文档：有 `--tables` 时只留写或读这张表的文档；没有时再加上它各输入表的生产文档，用这些文档建表卡。材料包与
全量运行完全一致；摘要行的任务数就是读了多少份文档。

### 源表

只被任务读、语料里没有任务写的表叫**源表**（表卡 `produced_by` 为空、`consumed_by` 不为空）。默认不为源表打包；用
`--only` 点名时照样生成材料包，`packet.json` 带 `"kind": "source"` 和 `readers`，`packet.md` 开头写明「源表」：

- 第 1 节是它的元数据，第 2、3 节与 4.1–4.3 为空，4.4 列出读它的任务；
- 第 6 节「读它的任务」逐个读者列出读到的列、读者在这张表上的过滤 / 关联 / 去重规则，以及读者从它写出的列（经子查询与 CTE 追到源列）。
  一个任务在几条语句里读这张表时算一个读者：「读到的列」（`read_columns`）是每条语句读到的列的并集，用法按第 3 节合并多条语句的办法
  合并（先出现的先列，每个用法一次）；「读法」（`role_in_task`）取这些语句里最具体的角色，与画像 `inputs[].role_in_task` 的次序相同（全部角色见 4.4 的 `roles`）。
  这些是读者自己的口径，不是源表的范围。读者在排名、LIMIT 一类选行层**之上**才读到本表某列的条件（读者自己的材料包 4.2 注明
  「作用于选行层之后的中间结果」）也列在规则表里：`本表的列` 一格写「—（见说明）」、`readers[].rules[]` 带 `columns_after_row_selection`，
  说明一格写同一句注记，「分区过滤」一格总是「—」；它不是读者在这张表上的过滤。读者列的 `readers[].columns[]` 带 `comment`（读者写出列的元数据注释，即读者表卡摘要开头那一段），
  「摘要」一格据此写「元数据注释原文「…」；写法：…」，注释未知时写「无元数据注释；写法：…」。

语料里没有任务读、只有元数据的表也可以点名（负责人清单里的本体输入）：材料包第 6 节为空，摘要行写 `metadata only`。

拒绝打包（退出码 1）的情形：语料里没有任务读写、元数据里也没有这个表名（`the corpus neither writes nor reads a table named …, and the metadata has no such table`）；
表卡写着有生产任务、本次血缘里却没有（另一批写的：用那一批的血缘打包）；源表
没有元数据（`no metadata for source table …: a table only read needs --schema columns`）；某个任务的 SQL 写这张表、
血缘里却没有这次写入（`… is written by task … but its lineage has no write (…)`，判断时先去掉注释和字符串）。
摘要行多一个 `source_tables=N`，其后每张源表一行 `source table: <表>`。

源表的文档写 `"kind": "source"`，不写 `task` / `tasks` / `steps`（Schema 拒绝），`rules`、`upstream` 为空。示例见
`examples/table-semantics-source/demo_ods.ods_core_customer_df.json`。

### 材料包里有什么

`packet.json`（`table-semantics-packet/1`）与 `packet.md` 装的是同一批事实；校验读 JSON，模型读 markdown。

| `packet.md` 小节 | `packet.json` 键 | 内容 |
| --- | --- | --- |
| 1. 目标表 | `target` | 表注释、层、域、元数据来源（`schema` / `lineage` / `fields`），按表内顺序的每一列及其类型、注释、是否分区列 |
| 2. 生产任务 | `tasks[]` | 每个生产任务：编号、调度、周期、描述、登记的上下游任务、脚本头注释、写本表的语句，以及 SQL |
| 3. 输入表 | `inputs[]` | 每张输入表：注释、层、在本表语句里的角色、生产它的任务、每一列及用法，以及下面的时间事实 |
| 4. 血缘事实 | `lineage` | `columns[]`（每个目标列：每条生产语句的加工方式、物理来源列、表达式与推导步骤）、`rules[]`（过滤、关联、去重、窗口、合并与 CASE 分支，编号 `p1…`）、`keys[]`（形态、粒度依据、候选键、`key_confidence`、`proven`）、`partition[]`、`upstream_tables`（生产语句读的表；读的是同任务用 CACHE TABLE 或临时视图建的会话关系时，换成它当时那一版定义读的表，沿会话关系链穿到底——会话关系不是表；定义不读任何表、链成环或过长而没解开的，保留会话名本身，并列在 `unresolved_session_relations`）、`upstream_tasks`、`downstream[]`（下游任务、它写的表、依据是血缘还是任务登记） |
| 5. 目标列顺序 | — | 文档必须遵守的列顺序 |

血缘事实来自语义画像（`describe` 的构建器），并带上表卡一起读，因此知道下游消费者、也知道别的任务证明唯一
的关联。画像在这里是输入，不再是交付物。

`packet.md` 的版式只改 markdown、不动 `packet.json`，`packet_digest` 也就不变，已写的文档不会因此过期：

- 4.2 规则表在「类型」之后有「位置」一列，写 `stmt:00N / <scope>`（材料包有多个任务时前面加任务名）；表达式
  相同的几行靠它区分是哪条语句、哪个子查询。
- 第 3 节的「分区读取」与「日期列上的过滤」，同一条件只列一次，后附它出自哪些规则，如 `（p2、p5）`。
- 第 3 节的「分区读取」：有分区列被条件限定、另有分区列没被限定时，后接「；未限定的分区列：`src`（注释：…）」，
  注释原样引用，不下结论——读全部取值会不会放大行数取决于数据。一个分区条件都没有时不写，「全量快照」已说明。
- 第 3 节输入列的「本表用到」：读进来（多半经 `select *`）却没有任何输出、条件或键用到的列写
  「读入未用（select * 等）」；本任务根本没读的列写「未读」，不留空。第 3 节开头一行图例说明这三种写法。
- 4.1 的「步骤」格：整条步骤链超过 300 个字符时，先写「计算步骤：…（略去 N 个直接投影 / 合并步骤；完整步骤见
  同目录 packet.json 该列 producers[].steps）」——去掉直接投影与合并这两类直传步骤，同文步骤只列一次（另注
  「M 个重复步骤」）；计算步骤仍超过 300 个字符时，才只写「末层：最后一步（共 N 步；…）」，最后一步
  本身也过长时截断。整条链全是直接投影 / 合并、又超过 300 个字符时，写「全部 N 步都是直接投影 / 合并，没有计算
  步骤（来源见「来源列」；完整步骤见同目录 packet.json 该列 producers[].steps）」，不再写「末层」。所以每行有界；
  作者注释与「头注释：… 才加入」照写。
- 4.1 的「步骤」格，UNION 列：上面「计算步骤」会去掉直接投影，只取列的一支就整支不见，格里只剩另一支的常量，
  读起来像整列都是那个值。所以列带 `union_segments`、本来要写「计算步骤」时，改写「按分支：分支 b01（<来源>）：…。分支 b02：…
  （完整步骤见…）」：每支放得下就整段写；放不下且这一支里还有 UNION，就写「内层按分支：…」；否则同样用三种缩写，
  全是直接投影的一支写它第一步（取哪张表的哪一列）。没超限的格、写「全部 N 步都是直接投影」或「末层」的格不变，
  所以同一张表里形状相同的列，可能一个全写、一个按分支写，这是有意的。
- 4.1 的「任务 / 语句」格：MERGE 几个分支写同一个值时注「（N 支：merge:matched 分支 0、…）」；有 matched 与
  not matched 两个分支的 MERGE 里只由 not_matched INSERT 写入的列，注「（仅 not_matched INSERT 写入；matched UPDATE
  不改，见 4.3）」。
- 4.1、4.2 里有只带一个参数的 `FROM_UNIXTIME` / `UNIX_TIMESTAMP` 时，节标题下有一行说明：格式是默认的
  `'yyyy-MM-dd HH:mm:ss'`。SQLGlot 生成 SQL 时省略等于默认值的格式参数，所以 SQL 原文写了这个格式的调用在
  血缘里只剩一个参数；含义不变。
- 4.2 的「说明」在规则文字之后写规则表达式里本任务日期字面量与期望日期的偏移，如「日期字面量 '20250115'（期望
  日期 −1 天）」。口径同 2.x 的 `date_literals`：只给偏移，不说哪个是批次日。SQL 取自调度模板的任务没有偏移，写「写死的日期字面量 '20250115'」：模板里没有被参数替换的值，不随运行日变化。

每张输入表带上第 9 项检查要用的事实：`partition_read`（只取一个分区为 `equality`；每个分区过滤都是等值、全由
字面量组成的 `IN`、或同一分区列的若干等值用 OR 连起来（`dt = 'a' OR dt = 'b'`），合起来不止一个值时为
`multi_equality`，即读几个固定分区；其余为 `range`；不过滤为 `none`。按解析后的条件判断，不按字符：等值指顶层是
「分区列（裸列，可带限定名）= 字面量、参数或只由常量算出的一天（如 `CONCAT(SUBSTRING('${dt}', 1, 6), '05')`）」；
`NOT`、函数包住分区列、`IS NULL`、`LIKE`、OR 里混了别的列或不等式、右侧引用列或子查询都不算，判 `range`；注释不参与判断。
已知限制：一对一的函数包住分区列（`CAST(dt AS STRING) = …`、`TO_DATE(dt) = …`）其实只读一个分区，也保守判 `range`；
不带引号的参数（`@dt`、`${dt}`）在「读 N 个固定分区」的取值里写成 `${dt}`，带引号的 `'${dt}'` 照原文）及其依据 `partition_filters`；`date_filters`（落在日期、时间类列上的非分区过滤）；`name_convention`
（表名以调用方 `--domain-profile` 的 `table_name_convention` 里的 `_<后缀>` 结尾时为 `full` 或 `incremental`，其余
`unknown`；没有配置约定时一律 `unknown`）——这是数仓的命名约定，不是本工具的规则，公开出来让读者看到检查的前提。`full_snapshot` 即以 `equality` 方式读取的 `full` 表；它为假时，`packet.md` 写明原因：
`不适用（非分区表）`、`未证明（未见分区条件）`、`否（读 N 个固定分区 …）`（`full` 表另加「每个分区是一份快照，
同一记录在每份里各一行」）、`否（读多个分区 / 范围）` 或 `未证明（表名约定 …）`。

写在 JOIN 的 ON 里的分区条件（`LEFT JOIN t c ON a.k = c.k AND c.dt = '…'`）和 WHERE 一样算分区读取：条件把右表的
别名列与常量比较、右侧是一张物理表、该列是分区列（判断方式同下表），且关联不保留右表全部行（RIGHT / FULL OUTER
的 ON 不裁剪右表，不算）。这样的关联规则带 `partition_reads: [{table, expression, basis}]`（有才出现），
`packet.md` 规则表的「分区过滤」一列写「是（右表 …）」。

每条 `date_filters` 带所在语句 `statement_id` 与形状 `shape`：同一语句里同一常量的 `X <= C`（或 `<`）配
`Y > C`（或 `>=`）是 `as_of`（拉链按某日取有效记录），单独的上界是 `upper_bound`，`IS [NOT] NULL` 是
`null_check`。其余（`=`、`>=`、`>`、BETWEEN、认不出的形状）再按它比的是什么分：和批次（这个输入的分区值、
运行参数 `${…}`、当前日期）按天比较的是 `window`；取批次所在年、季、月的是 `period`；等于一个按规则算出的
日期（批次上的 CASE、子查询取的最新值）的是 `snapshot_pick`（取输入某一天的快照）；只和固定字面量比的是
`cutoff`（截取历史）。元数据对这个输入是否分区什么也没说（不知道分区列、也没有分区标记）时，整个条件就是一列
等于一个调度参数（`dt = '${dt}'`，参数带不带引号、写在哪一边都算；`IN (…)`、带运算的、不等号都不算）的，先于上面
的分法判成 `parameter_equality`（等于调度参数）：它取参数指定的那一份，该输入有没有分区、参数指哪一天，工具都
不知道。输入分区列上的条件是读分区，不算业务日期过滤，即使它在 IN 子查询或 OR 里。只有 `window` 算按批次日逐日
筛选，检查 9 只对它怀疑 `snapshot`；`parameter_equality` 和其余形状一样不算（只认旧取值的读者会把不认识的形状
当成 `window`，要按新取值更新）。只收把日期列和值（字面量、运行参数、当前日期、由它们算出的日期，或子查询）比较的条件；
日期列与另一列比较（`a.end_dt >= b.start_dt`）不是日期过滤，不进 `date_filters`，仍作为过滤规则出现在 4.2。经子查询 / CTE 改了名的日期列（`biz_dt AS d`），按条件里写它的那个名字判（画像 `scope_fields[].renamed_from`，h7-casecutoff）：`CASE WHEN m.p = 'x' THEN m.d < c.cur_d ELSE TRUE END` 里 `d` 与另一列比较，不因同一条件里 `m.p = 'x'` 比的是值就算日期过滤。只认原样交出、换了名字的列：对日期列开窗或计数（`ROW_NUMBER() … ORDER BY biz_dt`、`COUNT(DISTINCT biz_dt)`）得到的不是这一列，它与值比较不替日期列作判断；没有这个键的旧画像仍按整条条件判。

过滤是否在取分区，逐个合取项判断，因为血缘自己的标记是对整个 `WHERE` 子句的列名规则（`dt = x AND status = 0`
两半都不会被标记）。每条过滤规则带 `partition_filter` 与它依据的 `partition_basis`：

| `partition_basis` | 条件 |
| --- | --- |
| `metadata` | 过滤涉及的每一列在元数据里都有分区事实（列上的 `isPartition`，或 DDL 的 `PARTITIONED BY`）；在那里被标为分区的列，不论叫什么都算分区列 |
| `partition_name` | 元数据标明表是分区表（`is_partition`）但没有指出哪一列，且过滤把 `dt` / `ds` / `pt` / `p_date` 列与常量或 `${...}` 参数比较 |
| `lineage` | 两者都没有：沿用血缘的标记 |
| `no_table` | 过滤可证不在任何表上：一列都没读（`1 = 1`、只比较调度参数）；读到的每一列都是血缘解析为只由生成值构成的子查询 / CTE 列（`'20260101' AS dt`、加引号的调度参数、只由常量算出的表达式，语义画像 `scope_fields[].generated`）；或只读一个子查询 / CTE 的列、而血缘说这一列是在排名 / LIMIT 一类选行层之上读到的：不取任何表的分区，`partition_filter` 为假。只在血缘的标记说「是」时写这个依据；标记本来就是「否」的，规则原样保留 `lineage` |

`lineage` 依据在两种情况下出现：元数据里查不到这张表（没带 `--schema`，或表不在元数据里），以及元数据写明表
**不分区**（`partitioned: false`）却没有分区列。这时血缘的标记仍是整个 `WHERE` 的列名规则：`dt = x AND status = 0`
读成不取分区（`partition_read` 为 `none`），只写 `dt = x` 则读成取一个分区（即使元数据说表不分区）。
血缘的标记写在整个 `WHERE` 上，`1 = 1 AND dt = x` 的 `1 = 1`、`(… LIMIT 10) h WHERE h.dt = x` 的条件、CTE 里 `'20260101' AS dt` 那一列上的 `c.dt = x` 也带着它；这些条件不在任何一张表上，第 3 节和 `partition_filters` 都列不进去，所以 4.2 也不说它们取分区（`no_table`）。血缘追不到表的列（分支由表列算出来（不是原样交出）的 UNION 列、`SELECT *` 的输出列、两张表都有的未限定列名）不算可证，仍沿用标记；分支原样交出表列的 UNION 列，血缘已穿到各分支的表，按元数据判（h7-untracedread）。

目标表和输入表各列的 `partition` 也按同样的事实标注。第 3 节输入列用法里的 `partition_filter`（「分区过滤」）
也按这一判断标注：只标 `partition_filters` 列出的条件（本表自己的分区过滤规则，及 ON 里取本表分区的条件）
所比较的列，所以第 3 节、4.2 的「分区过滤」与 `partition_filters` 不会两说；源表材料包「读它的任务」的
`read_columns` 也一样。画像的治理线索 `numeric_compare_on_string`、`string_compare_on_numeric` 不报分区过滤，
进材料包的这两类线索也按这一判断认分区过滤（单独的 `describe` 画像没有材料包的判断，仍按血缘的标记）。

规则先全部出行、只编号一次，之后才做所有引用 `pN` 的标注，标注不增删规则。不去重的窗口（没有 `= 1` 过滤的
排名、LEAD 等）也出一行，`kind` 为 `window`，「说明」是画像的原话（如「仅组内排名，未见 = 1 过滤」）。位于某个
LEFT JOIN 右侧之内（右侧 scope 及它读取的全部 scope）的过滤（含分区过滤）带 `right_of: [p…]`，列出这些关联：
它不丢目标行，只决定右侧哪些行参与匹配；分区过滤则决定右侧读哪些分区。同时喂给驱动行的 scope（一个 CTE 既作 `FROM c a` 又作 `LEFT JOIN c a1`）
不算；关联所在 scope 自己的 WHERE 又过滤右侧（反连接的 `WHERE r.k IS NULL`）时，右侧决定哪些目标行留下，
它右侧的过滤也不算。`right_side_kind` 只标非分区过滤，标出两类结构：`rank_first`（过滤是排名窗口的 `= 1`，判法即画像的
R6）与 `values`（过滤所在 scope 沿单输入链读到内联 VALUES 列表）；不看规则的 `tables` 是否为空。「说明」一列
的拼接顺序固定：规则文字 → 日期偏移 → 位置（`right_of`，「在 pN 右侧：不丢目标行，决定右侧哪些行参与匹配」，
分区过滤为「……决定右侧读哪些分区」）→ 注释 → 相邻的注释掉的 SQL（不生效）→ 未被消费 → 治理线索。

另有三类事实供含义检查（第 10–13 项）使用。每条关联规则带 `right`（右侧：`库.表`，或画像的 scope 编号，
如 `subq:p`）、`right_aliases`（ON 子句与 scope 给它的别名）、`right_tables`（它背后的物理表）和
`fan_out`——画像对右侧是否按关联键唯一的判定（`{status, reason, path}`，`status` 为 `safe` / `risk` /
`unknown`；画像没有走到的关联为 `null`）；`packet.md` 在规则表的「行数放大」一列里给出。按某一时点读一张有效期由
`LEAD(开始)` 写成的表时（第三轮 G6，见 [tables-doc.md](tables-doc.md)「表卡参与 fan_out 判定」），`reason` 写出有效期窗口、
「每个分区至多一行有效」成立的条件及其不成立时的后果；写入方是 MERGE 时 `status` 仍为 `unknown`。判定不在 grain 路径上
（`path` 为 `argument` / `anchor`）时，`verdict_aggregate` 写出它所在的聚合 scope，格子写「status（位于聚合 X
之下：不复制输出行，可能让聚合值重复计入）：reason」；判定为 `risk` / `unknown` 且右侧有未过滤的排名窗口时，
`unfiltered_ranking: [p…]` 列出这些 `window` 行（「右侧的 pN 算了排名但没有 = 1 过滤，未去重」）。`fan_out` 为 `null`
的关联不写成「不在输出路径上」：它位于有判定的关联的右侧之内时（右侧 scope 及它读取的全部 scope 里），带
`inside: [p…]` 列出所有这样的关联（「在 pN 右侧内部；行数影响已计入这些关联的判定」）；否则位于某个聚合 scope 的
输入之下时带 `below_aggregate: <scope>`（「不复制输出行，可能放大聚合值；工具未判定」）；都不是时写「工具未判定」。每个列的生产语句带
`case_outputs`：该列最后一步计算是一个输出全为字符串或数字字面量（NULL 与 `''` 除外）的 CASE 或 IF 时，每个值一条，写明分支条件
（`when`）、这些条件比较的来源值（`source_values`；条件不是等值或 `IN` 列表时为 `null`）以及是否由 ELSE 返回
（`catch_all`）。分支都返回字面量、ELSE 却是计算得出的值（`CASE WHEN s = '1' THEN 'X' ELSE s END`）时，
照 glossary 对同一个 CASE 的读法：字符串分支照列（不是闭集，其余值由 ELSE 给出），数字分支是计算默认值、不算码值，丢弃；
每条另带 `else`——ELSE 是分支条件比较的来源列本身（原样、`CAST`、或与字面量 `COALESCE`）时为 `source`，
其他计算为 `computed`（如新行写入的日期戳）。分支本身有计算的 CASE 仍不给 `case_outputs`。每个任务带 `header_facts`：头注释写明的生命周期（`生命周期` / `保留` / `lifecycle` 后跟天数
或 `永久`）与数据规模（`数据规模` / `数据量` 后跟数字），从血缘发布的头注释和脚本开头的注释行里读取；
`packet.md` 以「头注释」一行列出。一个任务写多张表时头注释只有一份：它的「库表名 / 表名」行点名的是同任务写的
**另一张**表时，`header_facts` 加 `about: <那张表>`，第 13 项不再向本表要这些事实；点名的表不是本任务写的
（例如旧表名）时仍归本表。头注释里的 `alter table … add columns (…)` 点名本表或头注释「库表名」那张表时，记为
`header_facts.added_columns: [{date?, table, columns}]`（只收目标表确有的列；`date` 取同一行 ALTER 之前或上一行的
日期）；`packet.md` 在 2.x 写「头注释加列记录」，4.1 在这些列的步骤前写「头注释：… 才加入，此前写入的行该列可能为空」。

其余事实只供写作者参考，没有检查读取，都是有内容才出现：

| 位置 | 键 | 内容 |
| --- | --- | --- |
| `tasks[]` | `expect_date` | 任务元数据里的期望运行日期 |
| `tasks[]` | `date_literals` | SQL 里（注释除外）每个整日期字符串字面量（`'YYYYMMDD'` / `'YYYY-MM-DD'`）：`{literal, count, days_from_expect_date}`。语料导出的若是运行实例 SQL，批次日参数会以字面量出现；这里只给偏移，不下「是参数」的结论。SQL 取自调度模板的任务只有 `{literal, count}`：模板里没有参数被替换，字面量是写死的值，`packet.md` 第 2 节写「写死的日期字面量（模板里没有被参数替换，不随运行日变化）」，不给偏移 |
| `tasks[]` | `scheduling_parameters` | 只在 `parse` 读的是任务调度模板（`meta.task_sql`，见 [input-formats.md](input-formats.md)）时出现：`{in_sql, bound}`。`in_sql` 是 SQL 里（注释除外：代码、字符串、加引号的名字里）仍有的每个 `${name}`，`definition` 照 `meta.task_parameters` 原样（参数表没给时为 `null`，即「参数表未给定义」）、`count`，使用者给了 `description` 的带上；`bound` 是 `parse` 代入表名的每个参数和代入了几处。只留在注释里的参数两边都不列。`packet.md` 在「期望日期」一行之后用一行「调度参数」写出；定义是什么意思由调度平台决定，材料包不解读。读运行实例时没有这个键，第 2 节与以前相同 |
| `tasks[]` | `sql_from_template` | SQL 取自调度模板时为 `true`，模板里留没留参数都算；参数一个都没留、也没代入表名时，第 2 节写「SQL 取自调度模板，没有参数」，不写「SQL 里没有 `${…}` 参数」。读运行实例时没有这个键 |
| `tasks[]` | `upstream_unmatched` | 登记的上游任务里，按任务名对不上本任务（所有语句）读取的任何表的那些。任务名等于 `表`、`库_表` 或以 `_库_表` 结尾算对上；这是名称启发式，只说「对不上」，不说「没读」 |
| `tasks[]` | `writes` | 脚本写入不止一条时出现：任务每条写入语句的 `{statement_id, statement_index, table}`，按脚本顺序（含写中间表的语句）。`packet.md` 据此在 SQL 块里每条写入语句前加一行 `-- [stmt:NNN] 写 <表>`；语句原文里找不到该表名时不加 |
| `inputs[]` | `session_scoped`、`session_unresolved` | `session_scoped: true`：这个输入是同任务用 CACHE TABLE 或临时视图建的会话关系，不是表；`packet.md` 的节标题写「（会话关系）」，不写分区读取、全量快照、命名约定、生产任务，正文说它读的表列在 4.4 或本节（经同任务中间语句读入时）。`session_unresolved: true`（只与前者同现）：它背后的表没能全部解开（定义不读任何表，或会话关系链成环、过长），`packet.md` 照此说明。与它同名的真表（`CREATE TEMPORARY VIEW t AS … FROM t` 里的 `t`）是表，在 4.4 照常列出 |
| `lineage` | `unresolved_session_relations` | 只在有时出现：`upstream_tables` 里没解开的会话关系名；`packet.md` 4.4 在上游表后注明「其中 … 是没解开的会话关系，不是表」，检查 6 不接受它们 |
| `inputs[]` | `via` | 同一任务里写目标表之前、经中间表喂给目标语句（可传递）的写入语句读的表，也列为输入：`[{task, statement_id, writes}]` 说明是哪条语句读它、写进哪张中间表。那条语句的 FULL JOIN 有分支结论（画像规则的 `outer_branches`）且标了 `write_layer` 时，`via` 项另带 `outer_branches: [{join, left_aliases, right_aliases, left_only, right_only, matched, null_key_kept?, also_written_by?}]`：FULL JOIN 所在那一层就是写中间表的那一层（只有 `SELECT … FROM … JOIN … WHERE`），同一层的 WHERE 与 QUALIFY 留下哪几类行；`also_written_by` 是同一任务里另外写这张中间表的语句，分支结论不管它们写的行。它不进 `lineage.rules`，校验第 5、10 项不读它。`packet.md` 在指针后括号里写「上游语句 `stmt:NNN` 的 FULL JOIN `…` 在写入层，经同一层的 WHERE 后：…」，有别的写入语句时再加「；本表另由 `stmt:NNN` 写入，这些行不受此限」。分区读取、日期过滤与列用法照直接输入一样给出；角色不合并（那是中间表的角色）。`packet.md` 在「在本表的作用」行后写「经同任务中间语句读入：`stmt:NNN` 写 `<表>`」 |
| `inputs[]` | `producer_header` | 语料里生产该输入的任务，其 SQL 头注释写的主键、存储设计、分区设计、生命周期、数据规模：`[{task, primary_key?, storage?, partition_design?, lifecycle?, volume?}]`。是作者说法，不是 SQL 事实；输入即目标表本身、或头注释点名的是该任务写的另一张表时不出现 |
| `lineage.partition[]` | `select_values` | 动态分区列（`PARTITION (dt)`）由 SELECT 只写常量时（`'${bizdate}' AS dt`，每个 UNION 分支一条），这些常量：`{列: [字面量…]}`。MERGE 没有 PARTITION 子句：`columns` 取目标表元数据的分区列，`mode` 为 `merge_row_values`（按写入行的分区列值落分区），常量只取 not matched（INSERT）分支。INSERT 没有 PARTITION 子句、目标表元数据有分区列时，`mode` 为 `no_clause`，`columns` 取元数据的分区列，每列都按动态分区读：目标列已绑定到目标表（`target_field_binding.status` 为 `applied`）时，`select_values` 取写进该列的常量，另带 `binding`（`ddl_position` / `schema_position` 按位置，`insert_column_list` 按 INSERT 列清单），4.3 按绑定方式写依据（按位置写「取值按 SELECT 与目标表列的位置对应推定（Spark 的写入规则，工具未在引擎上核对）」，按列清单写「取值按 INSERT 列清单对应」），由列取值的写「按行取值」；没绑上时不按别名取值，全部分区列列在 `unbound_columns`，4.3 写「取值未知」。这些列的 `producers[].role` 是 `partition`，也不进候选键 |
| `lineage.partition[]` | `merge_columns` | 只在 `merge_row_values` 时出现：`{分区列: {update, key, pinned?}}`。`update` 为 `none`（没有 UPDATE 子句）、`keeps`（列在 `insert_only_columns` 里，或只更新的 MERGE 的 `update_columns` 没有它：被更新的行留在原分区）或 `writes`（UPDATE 也写它：值变了行就换分区）；`key` 表示它是合并键的目标列（ON 保证 matched 行上值不变）；`pinned` 是每个 matched WHEN 条件都把它钉成的值（画像的 `matched_target_pins`），此时只有该分区的已有行会被更新，其他分区的同键行既不更新也不再插入。`packet.md` 4.3 的「分区写入」按列写这些后果，带 `pinned` 的写明旧分区不被本语句改写 |
| `inputs[]` | `producer_columns` | 语料里生产该输入的任务怎么写本表关联、过滤、开窗所用的那些列：表卡 `produced_by[].fields` 的摘要，`[{task, statement_id, column, summary, comment?}]`；是别的任务的 SQL 摘要，不是本任务的。`comment` 是摘要开头那段元数据注释（拼摘要时用的那一条，从表卡带下来），`packet.md` 据此写「元数据注释原文「…」；写法：…」，注释未知时写「无元数据注释；写法：…」；摘要开头与 `comment` 对不上时原样输出、不加标记（已知局限）。输入即目标表本身时不出现 |
| `lineage.downstream[]` | `columns` | 语料里该下游任务按本表哪些列关联、过滤（表卡 `consumed_by[].columns`）：`{join_key: [...], filter: [...]}`；`packet.md` 4.4 多一列「按哪些列读（关联 / 过滤）」 |
| `reader_filters` | `readers`、`conditions[]` | 有血缘的其他任务读本表时才有（源表没有，它的第 6 节已列出全部规则）：`readers` 是这些任务，`conditions[]` 是它们过滤本表的条件 `{expression, columns, other_tables?, tasks}`，相同的只列一次，较多读者过滤的列排在前面。关联右表在 ON 里与常量的比较也列；只限定分区列的条件不列。`not_listed` 只在有时出现：还有条件列不出来的读者（写在聚合、排名、LIMIT 或会话视图之后，针对算出来的列，或在其他关联条件里），不能当成没有限定。`packet.md` 写成 4.4.1「下游过滤本表的条件」，最多显示 40 条，每条最多写 8 个任务名。不进 `packet_digest` |
| `lineage.columns[].producers[]` | `literal_outputs` | 本列 SQL 字面写出的值（SQL 写法：`''`、`'web'`、`0`、`NULL`）：链上最后一步计算之后只有直传时，取常量、COALESCE / NVL 的末参数、CASE / IF 各分支的字面量；UNION 每个分支各按自己的最后一步计算。只出现在条件里的字面量不算，LEFT JOIN 未命中带来的 NULL 归 `nullable_by_join`。`constant_only: true` 表示每个分支最后都是常量，列只取这些值 |
| `lineage.columns[].producers[]` | `union_segments` | 列的值经由一个 UNION 离开时，各分支在 `steps` 里的区间：`[{branch, label?, from, to, segments?}]`，`from` / `to` 左闭右开；分支里还有自己的 UNION 时用 `segments` 嵌套。只按契约的作用域和步骤类型切（UNION 之后只剩直接投影 / 合并、各分支恰好一次、最后一支紧挨 UNION），UNION 之上还有计算、同一 UNION 读两次、两个 UNION 并列时不出。与 `literal_outputs` 的切法不同：那里按每个叶子分支 |

关联规则的 `tables` 为空时（ON 里唯一的等式一侧引用多列，如 `IF(COALESCE(a.x, '') = '', a.y, a.x) = d.k`，
血缘不把它当关联键），回退为 ON 条件涉及的表加右侧物理表。这是过渡做法：血缘把这类等式配成关联键之后不再触发。

语义画像已有的下列事实也照抄进材料包，同样有内容才出现：

| 位置 | 键 | 内容 |
| --- | --- | --- |
| `lineage.columns[].producers[]` | `branches` | 同一条 MERGE 语句的几个分支写同一列、内容相同（表达式只差引号、空白、大小写）时合成一个生产者，这里列出被合并分支在画像里的名字；`packet.md` 写「（2 支：merge:matched 分支 0、…）」。写的值不同的分支仍各占一行 |
| `lineage.columns[].producers[]` | `computed_by` | 末层加工为 `DIRECT` 的列，链上直传以外的计算类型，按顺序去重（聚合附函数名，如 `aggregate(SUM)`）；`packet.md` 的「加工」写「DIRECT（末层）；链上：…」 |
| `lineage.columns[].producers[]` | `sql_alias` | 按位置写入（DDL 或元数据列序）且 SQL 别名与目标列名不同时，SQL 写的别名；`packet.md` 写「`列`（SQL 别名 `x`，按位置写入）」 |
| `lineage.columns[].producers[]` | `lookup_keys` | 值取自常量行集（内联 VALUES、常量列等）的列，决定读哪一行的物理关联键；不是取值来源 |
| `lineage.columns[].producers[]`、`lineage.rules[]` | `sql_comments` | 作者写在表达式上的 SQL 注释（表达式本身已去掉注释） |
| `lineage.rules[]` | `commented_out_sql` | 条件旁边被注释掉的 SQL（如删掉的一条过滤），与说明分开；`packet.md` 的「说明」写「相邻的注释掉的 SQL（不生效）：…」 |
| `lineage.columns[].producers[]` | `steps` | 画像无法用词表描述的步骤（UDF、`MD5(…)` 等）写成「表达式 …」，不再出现 `None` |
| `lineage.rules[]` | `columns_after_row_selection` | 过滤规则：条件经窗口函数、LIMIT / OFFSET、抽样或读不到 SQL 的层（选行层）读到的表列，`库.表.列`；此时 `tables` 与 `columns` 为空——条件读了这些列（§3 记 `filter` 用法，状态列线索也算它被引用），但不是这些表上的过滤，也不算分区读取。`packet.md` 4.2 的「说明」写「作用于选行层之后的中间结果（不是表上的过滤；…），引用 …」 |
| `lineage.rules[]` | `consumed` | 只有 `false`：CASE / IF 的输出可证明没有任何下游读取；`packet.md` 的「说明」写「未被消费」 |
| `lineage.rules[]` | `outer_branches` | FULL JOIN 行：画像规则的 `outer_branches`，同一层的 WHERE 与 QUALIFY 对三类行的去留（见 [semantic-doc.md](semantic-doc.md) 的 `rules[]`），`decided_by` 换成本包的 p 号；`packet.md` 的「说明」写「经 pN 后：只在 h 侧有的行保留；只在 c 侧有的行丢弃（c 侧连接键为空的行除外）；两侧都有的行按条件取舍」 |
| `lineage.keys[]` | `grain_columns` | 每个粒度键落到的目标列，即画像 `grain_key_columns` 的结果：`[{logical, column?, via, pinned?}]`，`via` 为 `exposed`（透传到目标列）、`derived`（经单源表达式）、`merge_on`（经 MERGE 的 ON 等值）或 `unexposed`（未写入目标表）。`grain_keys` 是决定粒度的 scope 里的逻辑键名，只在有键不落在同名目标列上时才出这个键；缺键表示每个粒度键都与目标列同名。`packet.md` 4.3 的「粒度键（目标列）」一格据此写目标列，派生、经 ON 对应与未写入的各自注明 |
| `lineage.keys[]` | `merge` | MERGE 语句的画像 `output_shape.merge`：合并键 `merge_keys`、其他 ON 条件、各 WHEN 子句、USING 侧粒度、去重键与合并键的比较 `coverage`（`covered` / `dedup_wider` / `no_dedup` / `unknown`，`dedup_wider` 时 `extra_keys`）；`joins_after_dedup` 写成规则编号（`union_branches[]` 各分支的也一样）；另有 `matched_target_pins`、`using_writer_keys`、`table_key`、`insert_only_columns`、`update_columns`、`update_nullable_by_join`、`update_nullable_by_join_branches`、`update_filled_on_miss`、`union_branches`（见 [semantic-doc.md](semantic-doc.md)）。`packet.md` 在 4.3 下写：合并键、WHEN（条件不满足的行既不更新也不插入）、去重键与合并键的比较（USING 是 UNION 时逐分支写；粒度未判定时写「USING 粒度未判定」，不写「无去重」；同一合并键可能有多行时——`no_dedup`、`dedup_wider`、UNION 分支之间——按本语句有的 WHEN 子句写后果：有 matched UPDATE / DELETE 时会遇到多个 USING 行匹配同一目标行，有 not matched INSERT 时目标里没有的合并键会重复插入；不点名具体引擎）、USING 读写入方自己的表而写入方的本批写入键比合并键多出列时（`using_writer_keys`）的那一行、推断的目标表候选键（未证明；只更新时写「本语句不决定目标表的行粒度」）、UPDATE 不改 / 只改 / 可能写入空值的列（只有部分 UNION 分支可能写空时写出分支号）、关联未命中时写回填值的列（`update_filled_on_miss`，带分支号与回填值）。MERGE 行的 `proven` 恒为 `false`：画像证明的是本批写入，不是目标表 |
| `lineage` | `findings` | 画像的治理线索 `alias_position_mismatch`、`duplicate_alias`、`empty_string_on_non_string`、`numeric_compare_on_string`、`string_compare_on_numeric`、`literal_outside_comment_codes`、`window_partition_narrower`（按窗口的逻辑块挂到它的 `window` 行），之后是材料包自己比对出的几类：`marker_column_unused`（输入表有标记列，本任务没有任何条件或输出读它。只认通用命名：逻辑删除标记 `is_deleted` 一类、作废标记 `is_cancel` / `is_void` / `is_invalid` 一类，以及变更类型列 `record_type` / `op_type` / `change_type` 一类——后者还要求列注释里出现至少两种数据操作动词（INSERT、UPSERT、UPDATE、DELETE、新增、插入、更新、修改、删除）且其中有删除，挡住业务上的「操作类型」；同一任务合成一条，按类别分句）、`declared_key_not_used`（输入列注释以 `$` 模板声明由本表几列组成的唯一键，本任务在该表上按其中一部分去重或合并；该语句的 MERGE 已报 `dedup_wider` 时不出。模板只指本表一列（`唯一键 ($id)`，且不是注释所在列）时，去重或合并的键既不含它、也不含注释所在列也出）、`partition_format_mismatch`（分区条件把分区列固定成整日期字面量，与列注释写的格式不一致：注释只写了一种格式——`YYYY-MM-DD` / `yyyymmdd` 一类模式或一个示例日期——而字面量是另一种，带横线与不带横线之分；每个（任务、表、列）一条，带规则编号）、`merge_same_key`（`info`：两条以上 MERGE 按同一组 ON 合并键写进本表，后执行的一条可能再次更新前一条写入的行，写分区列时还会换分区）、`state_column_unfiltered`（`info`，弱线索：输入表有疑似状态列——列名含 status / effective，或以 state / valid 为词，或注释含「状态」「是否有效」；日期 / 时间列与上面的标记列不算——本任务没有任何条件或输出引用它；同一任务合成一条）。每条 `{kind, severity, task, statement_id, text, rules?}`，`rules` 是线索所指的规则编号；`packet.md` 在 4.3 之后列出，有规则编号的也写进该规则的「说明」 |
| `target.columns[]`、`inputs[].columns[]` | `comment_markers` | 注释里的全角标记（`【键:值】`，键以 ASCII 字母开头）原样拆成 `[{key, value?}]`。含义属于数据负责人，工具不解释；注释原文不变 |
| 顶层 | `comment_marker_keys` | 各标记键的出现次数与一个示例列；`packet.md` 开头一行列出，并提示含义未登记前不得当业务事实 |
| `target.columns[]`、`inputs[].columns[]` | `comment_refs` | 注释里的 `[库.表.列]` / `[库.表]` / `[表.列]` 引用：`{ref, status, near?}`，`status` 为 `in_run`（语料里有任务读写这张表，按表卡判断）、`metadata_only`（只有元数据）或 `unknown`；`unknown` 时 `near` 列出去掉第一个分层前缀后名字互为前缀的本运行表，只是线索、未证实同一张表 |
| `target.columns[]`、`inputs[].columns[]` | `description` | 该列的长说明，按注释的方式脱敏，只在比注释多说了什么时出现。取自元数据（`columnDesc` / `column_desc` / `description`，见 `--schema`），元数据没有时取这张表的平台画像。它和注释一样是登记的文字：第 3 项检查认它写明的码值，7.7 读它写明的单位。`comment` 不变，血缘产物里不带它；`packet.md` 用「平台长说明」一列显示 |
| `target.columns[]`、`inputs[].columns[]` | `description_refs` | 长说明里的表和列引用，格式同 `comment_refs`；另外认 `库.表[列]` 和 `库.表[分区=值]` |

给了 `--only` 时 `--schema` 目录只读材料包涉及的表；注释引用的其他表按需再读，所以引用的判定与全量运行一致。

### 已确认的事实

负责人已经回答过的，写作者不该再猜、更不该再问。两类答案在给了相应选项时进入材料包：

- **确认过的注释**（`--metadata-patch`）。补丁先套到每份血缘文档上——与 `describe --metadata-patch` 同一个
  函数，磁盘上的血缘不改——再覆盖到 `--schema` 的元数据上：材料包里元数据优先于血缘，只补血缘的话，被纠正的
  旧注释反而会赢。表的补丁事实整条并入该表的元数据，列按名字（不区分大小写）换注释；`--schema` 不认识的表照旧
  取血缘里（已套过补丁）的注释。材料包显示的注释正是补丁给出的那条时，这张表（`target`、`inputs[]`）或这一列
  带 `"comment_source": "patch"`，紧跟在 `comment` 之后；补丁只给了说明、表注释仍取自元数据里的表名时不标。
  摘要行照 `describe` 的样子报 `patch_unmatched`，列出没有答到任何表或列的补丁键；给了 `--only` 时只算读到的文档。
- **确认过的码值含义**（`--glossary`）。字典 `values[]` 里 `meaning` 已填（`glossary --overrides` 写入）的条目，
  按 `column_ref` 的表（后缀匹配，目录前缀不影响）与列名（不区分大小写）落到目标列和输入列上，成为
  `"confirmed_values": [{"value", "meaning"}]`（谁确认、何时确认留在字典里）：按字典顺序，同一个值只取第一条；
  `logical: true`（scope 里的列）与没有 `meaning` 的条目跳过。

`packet.md` 在补丁给出的注释后加「（已确认，元数据补丁）」，列表里有已确认码值时多一列「已确认码值」
（`0=否；1=是`），开头多一行提示：照写，`sources` 写 `confirmed`，不标 `unconfirmed`，不再提问。第 3、12 项
检查按同样的事实判断。两个键只在有内容时出现：不给这两个选项，材料包（连同 `packet_digest`）与之前逐字节相同。

### 负责人与邮箱

材料包要交给模型，所以从不带人：任何负责人键（`owner`、`owner_email`、`target_table_owner` 等）出现在哪
都删掉；每条注释按 `parse` 默认的方式脱敏（邮箱、电话、证件号）；SQL 里的注释同样脱敏；最后再扫一遍，
材料包里任何位置（包括 SQL）剩下的邮箱地址都会被遮盖。`confirmed_values[]` 只带码值和含义，不带字典里的确认人。

### 摘要

`packet_digest` 是对材料包全部事实计算的十六位十六进制摘要。输入相同摘要就相同；元数据、SQL 或任何血缘事实
变了，摘要就变。`reader_filters`（4.4.1）不算在内：它是读者自己的口径，读者改过滤条件不会让这张表的文档过期。文档照抄它所依据的材料包的摘要，第 8 项检查拿它与当前材料包比较。

### 平台实测（`--table-profiles`）

`--table-profiles DIR` 读每表一份 `table-profile/1`（本体 skill 的 `scripts/table_detail_to_profile.py` 从平台的
表详情导出转出；Schema 是 `scope_lineage/schemas/table-profile.schema.json`）。被它点到的表多出：

- packet.json 的 `profile`：文档据以写成的结论——哪些列组唯一、键是否含 NULL 或空串，哪些列是全量取值（表无分区时
  连值一起），NULL 与空串并存，导出方的标记，时间列脏值，来源取值，平台连接条件里属于本表的过滤，平台任务是否先去重
  再连本表，以及 `declared_keys`（`{primary_key?, unique?}`：平台上被标成主键、唯一的列；是声明，没有标就没有这个键）。
  只有这些进 `packet_digest`：行数、占比、日期、任务数都不进，所以重导表详情，只有结论变了摘要才变。
- 旁边的 `profile.json`：画像本身和 `values_digest`（有分区的表的全量取值集合的摘要）。这些取值只说明探查的分区，
  只约束判本表每个分区为全量快照（`refresh.time: snapshot`，`confidence: high`）的文档：文档把 `values_digest`
  照抄进 `profile_values_digest`，第 8 项检查据此核对。
  本表有单位依据的列时另有 `unit_evidence`（见下）。
  另有 `leads` 和 `leads_digest`：哪些列有会影响写法、却不让文档过期的材料——`dates`（有分区的表里，除分区列外，
  一个分区内不止一个取值的日期列）、`units`（注释或 SQL 写明了单位的列）。只记列名、不记数值，所以每天重导不会变；
  两类都没有就没有这两个键。对照过的文档把 `leads_digest` 照抄进 `profile_leads_digest`，见 `leads_unread` 标记。
- packet.md 第 7 节：全部实测（带分区与日期），以及平台上其他 SQL 怎么读这张表。数值列给近似分位数与出现最多的值；
  日期列给起止和该分区内有几个不同取值（估算的写「约」）；只有
  0 一个值的写「该分区内全为 0」；平台数过的关联写基数和两侧各读的分区。导出方的推断单独标「候选」。

**第 7 节里的声明与线索。** 画像还可以带平台的声明和导出方的怀疑，有哪样才写哪样：

- 7.1 写每个被测列组是谁提出的；把平台声明的主键、唯一列放在同一列组（不计分区列）的实测旁边，写明相符、不符还是没测过；
  导出方挑的粒度写成未确认的候选。声明与实测不符时以实测为准。
- 7.3 把平台质量任务登记的来源与实测来源对照：登记了没测到的、测到了没登记的。
- 7.4 给时间列最新值占多少行（占一半以上才写，其余在 `profile.json`）：占比是数出来的，「这列记的是加工时间」只是线索。
- 7.8 先列平台登记的质量检查（说明它查什么，不说明查过了）和登记的分区取值；再把导出方推断的列类别、可加性、业务日期、
  敏感列，以及它给的坑和风险列成候选与线索。连接建议只报条数，原文在 `profile.json`。

7.8 没有一条经过确认：注释、SQL 或实测支持时才写进文档，并引那处依据。空表只显示声明。

**单位依据（7.7 与 `unit_evidence[]`）。** 每个数值列把能找到的依据放在一起比：列注释与列的长说明；表注释（只管金额列）；来源列的
注释沿 SQL 带过来，按乘除的常数换算（来源是「万元」，乘 10000 得「元」）；导出方的推断；以及数值量级。`status` 三种：
`suggested`（注释或 SQL 给出且一致；`confidence` 为 `high` 时依据是本列自己的注释）、`conflict`（依据给出不同单位，或数值与
单位不合，例如四分之一的值不到一分钱）、`candidate`（只有推断；只看到乘 10000 而来源单位没人写明；或部分来源没写明）。
量级只能提示冲突，从不给出单位；没有一条算已确认。局限：只沿本表自己的加工任务找来源，来源表的单位要写在它的注释里；
两列相乘、相除、计数或不认识的函数之后不再追。

分位数、高频值、关联基数、登记的来源、质量检查、候选、线索与单位依据都不进 packet.json，也就不进 `packet_digest`。

探查没读到行的画像只给出状态。没有被画像点到的表、不带这个选项建的材料包，与以前逐字节相同。

## `table-semantics/1` 格式

每张目标表一份 JSON。Schema 随包发布在 `scope_lineage/schemas/table-semantics.schema.json`，不认识的键一律拒绝。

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

| 键 | 内容 |
| --- | --- |
| `table` | `db.table`，不带目录前缀 |
| `packet_digest` | 从材料包照抄 |
| `generator` | 写它的提示词（可选再加模型） |
| `summary` | 一页纸，十个键都必填（数组可以为空） |
| `columns[]` | 目标表每一列，按表内顺序 |
| `steps[]` | 加工过程，一到七句话 |
| `rules[]` | 过滤、关联、去重、派生、合并：业务说法加上照抄的 SQL 原文 |
| `task` 或 `tasks[]` | 生产任务：`name`、`purpose`、`outputs`，可选 `cycle`、`upstream_tasks`、`downstream_tasks`——两个键只能出现一个 |
| `concept` | 可选，链接本体目录：`concept:<id>` 与本表的表现类型 |
| `confirmed[]` | 由 `semantic confirm` 写入：每条已套用的确认（`target`、`by`、`date`；`input:` 的记录另带 `columns`） |
| `observed_inputs[]` | 只由 `semantic confirm` 按 `input:<db.table>` 确认写入：平台查询对本表所读输入表的观测（见 `semantic confirm` 下的「观测事实」） |
| `kind` | 可选，只能是 `source`：源表文档（见「源表」）；这时不写 `task` / `tasks` / `steps`，其余文档必须写 `steps` 与 `task` 或 `tasks` |

### 来源与置信

每个陈述性条目都带 `sources`，取值 `comment`、`sql`、`sql_comment`、`metadata`、`task`、`inferred`、
`confirmed`，以及来自材料包第 7 节的 `profile`（平台实测）、`dictionary`（owner 的码值字典）、`dimension`（维表的行）、
`platform_sql`（平台上的其他 SQL）；可以带 `confidence`（`high` / `medium` / `low`），以及写矛盾或风险的 `watch`。带来源的条目是
`summary.row`、`summary.refresh`、每条 `summary.scope[]` 与 `summary.upstream[]`、每一列、每个码值、每条规则。
材料包里的 `confirmed_values` 与 `comment_source: "patch"` 的注释是负责人确认过的事实，据此写的条目来源写 `confirmed`。

### 一页纸

| 键 | 内容 |
| --- | --- |
| `what` | 一句话：这张表是什么 |
| `row` | 一行是什么：`text`、`grain_columns`、`grain_source`（`declared` / `inferred` / `proven` / `observed`）、`unique`（`yes` / `no` / `unknown`；来源为 `observed` 时只指观测的分区），不唯一时在 `note` 写风险；`observed` 只由 `semantic confirm` 写 |
| `refresh` | `cycle`、`time`（`snapshot` / `incremental` / `zipper` / `unknown`）与 `how_to_read`：怎么取一天、怎么取一段。可选 `inner_snapshot`（`{column, copies, sources}`）：一个分区里又叠了多份快照时，`column` 是区分各份的普通列，`copies` 写 `many` / `one` / `unknown`；`catalog digest` 带上它，目录的表现照抄 |
| `scope[]` | 收哪些记录，业务说法，用 `rule_refs` 引用规则 |
| `upstream[]` | 每张输入表的 `role`（`main` / `enrich` / `filter` / `dedup` / `union_branch` / `lookup` / `other`）与它 `provides` 什么 |
| `downstream[]` | 下游 `task`，可选它写的 `table` |
| `good_for[]` / `not_for[]` | 典型用法与边界 |
| `watch[]` | 矛盾、风险、废弃与覆盖缺口，每条带 `kind`，可选 `refs`（如 `column:x`、`rule:r2`） |
| `questions[]` | 给负责人的待确认问题，最多八个：`id`（`q1`…）、`text`、`about`、`status`（`open` / `answered`），回答后有 `answer`、`answered_by`、`answered_on` |

### 字段与规则

字段包括 `column`、`meaning`（业务名）、`category`（`identifier`、`foreign_identifier`、`descriptive`、
`state`、`measure`、`time`、`technical`）、`derivation`（业务说法的口径；多分支时用 `branches[]`）、
`source_columns`（口径读到的 `db.table.column`）、`code_values[]`（`value`、`meaning`、`sources`，猜测的
标 `unconfirmed: true`，材料包第 7 节实测里没有的值标 `observed: none` / `none_in_partition`），可选 `unit`、`null_meaning`、`watch`，以及 `sources` 与 `confidence`。
`observed_values` 只由 `semantic confirm` 写：查询看到的取值，与码值并列，从不算码值。读者把空串取值写成
「''（空串）」（digest 里是 `'' (empty string)`），不留空。

规则包括 `id`（`r1`…）、`kind`（`filter`、`join`、`dedup`、`derive`、`union`、`other`）、`text`、`sql`
（脚本里的 SQL 原文片段）与 `sources`。

### Schema 留给交叉检查的部分

Schema 只查结构。模型常出错的两个数量故意留给第 7 项检查，让它们进入重写清单、而不是让整份文档失败：
`sources` 为空，以及问题超过八个。

## `semantic validate`

```bash
scope-lineage semantic validate <documents> --packets <packet dir> [--only <db.table> ...] [--json] [--domain-profile <file>] [--confirmations <path>]
```

`--domain-profile` 读一份 `domain-profile/1` 文件，其中的 `qualifier_terms` 加到第 12 项的通用限定词上；文件读不了时退出码 2。

`--confirmations` 指定 owner 的确认：一个 `semantic-confirmations/1` 文件，或放这类文件的目录（目录下直接的每个
`*.json`，`doc_format` 是 `semantic-confirmations/1` 的才读，按文件名顺序；其他文件跳过）。不给时，`<documents>`
旁边有 `confirmations/` 就读它——运行目录里 `<run>/docs` 与 `<run>/confirmations` 并列。第 3、4、6、10 项随后按每份文档
自己那张表的确认与观测来查（见下表）。观测只从确认文件取——文档里的 `observed*` 槽位是 `semantic confirm` 写进去的，
不作依据；对带观测的文档或表分三种情形：完全没给确认（观测槽位无从核对，WARN「无法核对观测来源」）、给了确认但本表
没有条目（每个观测槽位 FAIL；确认目录在而一个确认文件都没有也算这种，比如没人回答过的运行目录 `confirmations/`）、本表有条目（每个槽位必须与确认相同）。槽位与确认不同、观测的输入表不是血缘输入表，
都不是写作者能改的：报错让先重放确认，还对不上就「拿回确认文件改」。没有观测时，前两种情形的判定与以前相同。读到确认时，标准错误打印一行（`confirmations: <路径> (N file(s), M entry(ies),
from --confirmations|default)`），`--json` 报告顶层多一个 `confirmations` 对象（`path`、`files`、`entries`）；
标准输出的文字汇总格式不变。一个确认文件都没找到时，不打印这一行，不带观测的文档的所有输出与没有这项功能时逐字节相同。确认文件读不了或不合
Schema 时退出码 2。`semantic status`、`semantic fixed`、`semantic render` 和 `catalog digest` 用同样的规则读同一份
确认，所以同一份文档不论由哪个命令判定，结论都一样。

读取 `<documents>` 下每个 `*.json`；工具链自己的其他文档（`semantic-confirmations/1`、材料包、报告）跳过，
其他一律检查。Schema 不通过的文档报出错误、不做交叉检查。合法的文档与 `<packet dir>/<table>/packet.json`
对照。

`--only` 只检查这些表的文档（`库.表`，目录前缀忽略），写法与 `semantic packet`、`semantic status` 的 `--only` 相同；报告与汇总行只统计选中的表。读不了的 JSON 和没写 `table` 的文件直接跳过、不报错，这样并行写作的子代理各自校验自己的表，不会被别人写到一半的文件拖累。某张指定的表找不到文档时，标准错误打印 `--only: no document for …`，退出码为 1。带 `--only` 的输出不要重定向到 `validation.json`，否则会覆盖全量报告。

`--only` 会收下它后面的所有词。把目录写在它前面，或者用 `--` 结束表名
（`--only <db.table> ... -- <documents>`）。目录仍写在最后时：`--only` 后面最后一个词含 `/` 或是已存在的目录、
并且它前面至少还有一张表，就把它当作目录收回；最后一个词是别的，按用法错误退出（退出码 2），报错说明目录该放哪里。
`semantic status`、`semantic fixed` 和 `catalog digest` 对 `--only` 与目录的读法相同。

检查共十四项（前十三项对照材料包，第十四项只看文字）；用 `--table-profiles` 建的材料包另有第十五项：

| # | 检查 | 失败条件 | 警告条件 |
| --- | --- | --- | --- |
| 1 | `coverage` | 缺目标表的列、多出或重复的列、顺序与表内不一致 | — |
| 2 | `source_columns` | 来源列既不在该列的血缘里，也不在任何输入表里（该列的血缘是它各 producer 的来源列加查码关联键 `lookup_keys`：从内联字典这类常量行集读值时，决定读哪一行的物理键） | 只在输入表元数据里，不在该列的血缘里 |
| 3 | `code_values` | 未标 `unconfirmed` 的码值在相关注释、长说明和 SQL 里都找不到，字典也没有在该列或它读取的来源列上确认它（`confirmed_values`）。码值要单独出现，不能是更长的词或数字的一部分；只有在注释（列注释、来源列注释、SQL 头注释）里，以数字结尾的码值后面可以直接跟字母（`1普通2VIP回访` 里的 `2`）。空值（`""` 或只有空白）不按文字找：只有该列某个 producer 会写出 `''`（`literal_outputs`：COALESCE / NVL 的回填、常量、CASE / IF 的分支）才通过，`''` 只出现在条件里不算。每个 producer 都是 `constant_only` 的列只会有这些常量：它的每个码值（含 `unconfirmed` 的）都必须是其中之一，只写 NULL 的列没有码值。没有 `literal_outputs` 的材料包没有这样的列。有确认时，owner 为这张表这一列确认过的码值不需要注释或 SQL 依据；反过来，每个确认过的码值都必须出现在该列、不标 `unconfirmed`、含义与确认一致（NFKC、合并空白后比较），报错让写作者照确认写，不会引导标 `unconfirmed`。常量列与空值两条仍然优先：这种列不会写出的确认值判失败，报错说确认与 SQL 矛盾、交回 owner。观测到的值从不算码值：只在数据里见到、写成码值又不标 `unconfirmed` 的照旧失败（报错加「观测到它，但含义没有依据」）。有观测时：标识类列带取值，或 `observed_values` 槽位与确认不同 | 该列有确认的观测时（`observed_on` 只在该列直接投影传递那一个来源列时才比，CASE 或计算出来的列不比）：观测到、码值表里没有的值每列一条（没有码值表时一句「有观测取值、没有码值表」；`time`、`measure` 列没有码值表是正常的，不报）；观测问到而没出现（`absent`）的码值不报——几个分区说明不了码值已停用，页面上写「没有出现 …」；`observed_values` 槽位没有确认可核对 |
| 4 | `grain` | 粒度列不是目标表的列，或写了 `grain_source: proven` 而材料包里没有证明的键。有行粒度确认时：确认的 `grain_columns` 与文档的集合不同、确认的 `unique` 与文档不同，或确认了二者之一而 `grain_source` 写成 `inferred`。有观测时：`grain_source: observed` 没有 `row.observed`、`unique` 与观测不同、粒度列不包含计数列（观测唯一时）或不等于计数列（不唯一时）；确认文件里没有本表的行观测却写了 `observed` 或 `row.observed`；`row.observed` 与确认不同；有确认的行观测而来源写 `inferred`（重放会写成 `observed`）。观测从不满足 `proven` | 声称的粒度列与证明的键不同；`declared` 与确认的观测不一致（「声明与观测不一致」：`unique` 是与否相反，或粒度列不是计数的列；在计数的列上写 `unique: unknown` 不算不一致）；来源是 `observed` 而 `text`、`note` 都没写「观测」；写了 `observed` 而没有确认可核对 |
| 5 | `rules` | 非分区过滤没有被任何 `rules[].sql` 引用；引用的 `sql` 规范化后在任务 SQL 里找不到；`rule_refs` 指向不存在的规则。原文本身或它的某个 AND 合取项（去掉注释）以某种形式与过滤相等，才算引用；原文是整句（SELECT、INSERT … SELECT 等）时，它里面每个 WHERE / HAVING / ON（含嵌套子查询的）的合取项也算；只是包含过滤文字的更长原文（CASE 分支、MERGE 条件）不算。带 `right_of` 且 `right_side_kind` 为 `rank_first` 或 `values` 的过滤不要求引用；只带 `right_of` 的仍要用规则引用，提示里写明不要写进 `summary.scope`。修法是照抄这一个条件，不必抄整段 WHERE | 材料包里没有 SQL，无法核对原文 |
| 6 | `neighbours` | 上游表不在材料包 4.4 或第 3 节（会话关系不算：第 3 节标了 `session_scoped` 的、4.4 里列在 `unresolved_session_relations` 的）；下游任务（或声称它写的表）不认识；`observed_inputs` 的表不是血缘输入表，或 `observed_inputs` 与确认不同（按输入表与列集合） | 下游任务认识，但不知道它写哪些表；`observed_inputs` 没有确认可核对 |
| 7 | `sources` | 带来源的条目 `sources` 为空，或问题超过八个 | — |
| 8 | `digest` | `packet_digest` 与材料包不一致（过期），或没有这张表的材料包 | — |
| 9 | `time` | `refresh.time` 写 `incremental`，而所有输入都是按单一分区读取的全量快照、且没有按业务日期过滤（全量快照靠表名判断，所以要配置了 `table_name_convention` 才可能触发；失败文字写明依据是表名约定）；`refresh.inner_snapshot` 的列不在表里，或就是分区列 | `refresh.time` 写 `snapshot`，而写入按业务日期筛选（只算形状为 `window` 的日期过滤）；`refresh.inner_snapshot` 写 `many` 而 `how_to_read` 没提这一列，写 `unknown` 而没有 open 的问题问到它，或元数据没标出这张表的分区列 |
| 10 | `fan_out` | `fan_out.status` 不是 `safe`、且 `fan_out.path` 为 `grain`（或没有）的关联，其右侧既没有在 `summary.row.note` 里、也没有在任何 kind 为 `risk` 的 `summary.watch` 里被点名（表名 `库.表` 或不带库名、材料包里只有这一右侧用的别名，或它的关联规则编号 pN；同一右侧不论关联几次只算一项） | 只靠别的右侧也在用的别名点到它（别名只在一个 SELECT 里唯一，各 UNION 分支、子查询常重复用 `b`、`c`）：这句话可能说的是另一处关联，每个右侧一条警告，改用表名或 pN 点名；行说明或某条 watch 的某句话把这样的左关联写成不影响行数（无影响、不影响行数、不会放大……）；每处一条警告。紧跟在否定之后的说法不算（不保证不放大、不一定不放大、未必不影响行数）；句子没点名这样的关联、只说「左关联」时，视为说的是全部未证明的左关联，除非它点名的是已证明唯一（`safe`）的关联，且「不放大」所在的分句里没有都、均、全部、所有、一律、任何、皆。附带条件并写出反面情形的说法也不算：这句话里说法之前有条件词（若、如果、假如、倘若、假设、只要、只有、一旦、除非、当 / 在…时，以及「X 成立时 / 满足时 / 唯一时 / 不重复时」，「不成立时 / 不唯一时」不算条件词），并且说法之后写了会放大（会 / 可能 + 放大、膨胀、重复，或关联出多行 / 多条）；或者下一句以「若 / 如果 / 一旦 … 不成立 / 不唯一 / 不满足」或「不成立时 / 不满足时 / 不唯一时 / 重复时」开头并写了会放大（「重复时」只在句首才算，先写主语再写「… 重复时」的下一句不算）；或者说法之前有条件词、下一句以否则、不然、反之开头并写了会放大。反面情形里点名了这句话到说法为止没提过的关联时仍然警告；只有后置保留语（「注释推出，SQL 未证明」）不算写了反面情形。不在粒度路径上（位于聚合之下）的关联两项都不查。给了确认时，右侧的观测只放宽「写成不影响行数」这一条警告，点名照旧必需：把这样的关联写成不放大的句子不警告，当且仅当该关联右侧是单一底表 T（`right_tables` 为 `[T]`：物理表，或只读一张表的子查询）、确认文件里有 `input:T` 的观测且它按该关联在 T 上的关联列之内的列计数无重复、句子写了「观测」并写出观测分区（取值之一、范围的一端，不分区时写「全表」）、「不放大」所在分句里没有都、所有等全称词、每个写「不放大」的分句都限在观测分区内（该分区、这些分区、分区取值或范围的一端、全表；「别的分区同样不放大」不算）、句子不声称证明（已证明、保证、一定、必然；不保证、不一定不算声称），且句子说的每条关联都有自己的这种观测——它点到的全部关联，去掉右侧与它用别的 pN 点名的关联相同的那些（pN 只在同一右侧的几次关联里选；句子用表名或别名点到的别的右表照样算）。句子用观测写法「观测（查询 …」说一条未证明的关联、确认文件里却没有它（单表右侧、按关联列）的观测时警告，每处一条。观测到重复的观测不放宽任何判定，没点名的失败信息补「观测到 N 个重复键（分区 …）」。没给确认时判定与以前相同 |
| 11 | `derived_codes` | 列的 CASE / IF 返回的字面量（`case_outputs`）不在它的 `code_values` 里（每缺一个值一条失败；NULL、`''` 和 TRUE / FALSE 不算码值；`else: computed` 的条目只作参考、不要求） | 含义像「成功」的码值（成功 / 正常 / 通过 / 有效，紧挨着的否定字或前面几个字里的「未能 / 无法 / 不曾 / 没能」等否定词组会取消它）来自归并多个来源值的分支或 ELSE（多个任务写同一列时按所有能列出来源值的分支合并，列不出的不清空别人的），而该列的 `watch` 和 `refs` 含 `column:<列>` 的 `summary.watch` 都没有说明 |
| 12 | `documented_meaning` | 标了 `unconfirmed`、或含义去掉括号旁注后以「待确认」开头的码值（`待确认（猜测：…）` 算，`已实名（是否含补录待确认）` 不算），其含义在该列注释或来源列注释里已写明（`0-申请 1-成功` 式的值-含义对；`0未推送，1已推送` 式紧贴的写法要至少两对、码宽一致、标签互不相同，标签不以天 / 元 / 年 / 月 / 日 / 个 / 次 / % 开头，`近30天活跃标志` 不算，或 SQL 里引用了其标签的 `正常、锁定、删除` 式列表），或字典已在该列或来源列上确认（`confirmed_values`，改法：照写字典的含义，`sources` 写 `confirmed`）；注释或字典写明的含义本身就是「待确认」的状态可以照写 | 主输入表注释或来源列注释里有成词的限定词（`增值税`、`税`、`手续费`、`测试`，加上 `--domain-profile` 的 `qualifier_terms`）而目标表注释里没有，`summary.what`（主输入表）或所有受影响列的 meaning / derivation 里也没写（每个词一条警告） |
| 13 | `header_facts` | — | SQL 头注释写明了生命周期（`header_facts.lifecycle`）或数据规模（`header_facts.volume`），而 `summary.refresh.how_to_read` 和 watch 都没有提到；头注释描述的是同任务另一张表（`header_facts.about`）时不检查 |
| 14 | `placeholder` | — | 自由文本里留着没替换的格式占位符：`%s`、`%d`、`%(name)s`、`{}`、`{{` / `}}`，或花括号里只有一个 ASCII 标识符的 `{name}`（`${name}` 不算）；每个占位符一条警告。查的字段：summary 的文字（`what`、`row.text` / `note` / `watch`、`refresh.cycle` / `how_to_read` / `watch`、`scope[]`、`upstream[].provides`、`good_for`、`not_for`、`watch[].text`、`questions[].text` / `answer`）、`steps[]`、`rules[].text` / `watch`、每列的 `meaning`、`null_meaning`、`watch`、`unit` 和 `branches[]`；不查 `rules[].sql` 和 `derivation`。字段里反引号或引号中的文字、紧跟在 `∈`、`in`、`属于` 之后的 `{A}`（集合写法）不算。没有占位符的文档只多一条 `pass`，所以每份干净文档的检查条数比有这项检查之前多 1 |
| 15 | `profile` | — | 只在用 `--table-profiles` 建、且有这张表可用实测的材料包旁运行（否则不列出，也不算「未报告」）：码值不在全量实测取值里、又没标 `observed`；标了 `observed` 的值实测却有；表有分区、文档没判全量快照，却标 `observed: none`；状态 / 描述列（或已写码值的列）漏写实测有的值（NULL 与空串除外）；粒度列实测有重复却写 `unique: yes`，覆盖全表的实测没有重复却写 `unique: no`；本身就是文字的值写成「含义未知」（每列一条）；没有列全的取值写成实测完整 / 全量取值；单位依据冲突的列写了 `unit`，或写的金额单位与建议的不同（该列 `sources` 有 `confirmed` 时不报） |

第 9 项存在的原因：把每日全量快照写成增量，读者就会把多个分区相加，每一行按天数重复计数。

第 14 项只负责发现占位符，占位符来自写作者填文档时用的脚本。它不在写作者可以保留的 WARN 里，写作者要把它改掉。

第 1–9 项核对文档的形式：每一列都覆盖、每个来源都有出处、每段引用都找得到。第 10–13 项核对含义，因为一页
文档可以通过前九项却依然误导读者：会重复行的关联没有提、派生出来的码值漏了、注释已经解释的值被当成问题、
增值税或测试这样的限定被丢掉、十天的生命周期没有传达。它们读取「材料包里有什么」一节所述的事实（`fan_out`、
`case_outputs`、`header_facts`）和注释；在这些事实出现之前生成的材料包里没有它们，相应检查就无事可查。
通用限定词清单是 `scope_lineage/semantics/checks_documented.py` 里的 `QUALIFIER_TERMS`（增值税、税、手续费、测试）；
业务自己的限定词由 `--domain-profile` 提供。中文限定词只在读作限定时算数：后一个字不是汉字，或是
前后额率费金款价收支发票数用客户账订单环标 之一（税后收入、收入税率、测试客户）；或者前一个字是 含扣除免去计减剔退 之一
（含税总金额）——所以 纳税人识别号、税务登记号、税号、测试结果 不算带「税」或「测试」限定。拉丁字母的限定词按整词匹配，不分大小写。同一条注释里被更长的词
包含的词（增值税里的税）只按更长的词报一次。

第 5 项的规范化会转小写、去掉标识符引号、表限定、空白以及开头的 `WHERE` / `AND` / `ON`，所以血缘里的
`` `latest`.`rn` = 1 ``、文档引用的 `WHERE rn = 1` 和脚本里的 `latest.rn=1` 视为相同。字符串字面量里的点不是表限定，
原样保留：`x = 'p.q'` 与 `x = 'q'` 不相同。引用本身写了表限定时按限定核对：`a.is_deleted = 0` 只引用 `a` 的那条过滤，
不引用 `b.is_deleted = 0`；限定可以是过滤自己的限定，也可以是这列所在表的表名。不写限定的引用仍按宽松文本比较。

血缘里的每个谓词都经 SQLGlot 渲染，`rules[].sql` 却照抄脚本原文，所以第 5 项在同一个空间里比较两者。一段
片段有两种形式：宽松文本，以及 SQLGlot 按血缘所用方言能解析时渲染出的文本——原样渲染一次，再去掉 SQLGlot
`qualify` 在子查询里自己补的别名渲染一次：投影按它的输出名命名、没有输出名时按位置命名（``1 AS `1` ``、
`k AS k`、`AVG(amt) AS _col_0`），表按自己的名字命名。改了名的别名（`1 AS flag`）保留。任务 SQL 有宽松文本、渲染文本，
以及每个 `WHERE`、`HAVING`、`ON` 谓词和其中每个合取项各一个单元——按原样渲染一次，再把子查询或 CTE 算出的
列替换成它背后的表达式渲染一次。引用的片段只要有一种形式出现在脚本里或等于某个单元，就算找到；过滤只要有
一种形式与某条引用、或与该引用相等的单元的某种形式相合，就算被引用。因此脚本里的 `nvl(x, 0) = 1`、
`substr(n, 1, 2) = 'AB'`、`x is not null` 分别引用了血缘的 `COALESCE(x, 0) = 1`、`SUBSTRING(n, 1, 2) = 'AB'`、
`NOT x IS NULL`；子查询 `a` 这样算出 `dt` 时，引用 `a.dt = '${bizdate}'` 也就引用了
`DATE_FORMAT(time_inst, 'yyyyMMdd') = '${bizdate}'`。SQLGlot 解析不了的片段或脚本，仍按宽松文本比较；
解析不了的引用先去掉首尾多出来的 `AND` / `OR` 再试一次，仍不行就在顶层 `AND` 处切开（括号里的、字符串里的、
`BETWEEN x AND y` 里的 `AND` 不切），引用整体包着括号时按括号里的合取项比较。

### 报告

一张表的通过率是检查项中未失败的比例；警告会列出，但不计入失败。文字摘要先打印每张表一行；有检查项运行了
但没有可查的条目时，下一行「无可查条目」按编号列出它们；再逐行列出失败项，`[N name]` 是检查项表的编号和名称，
格式可直接作为重写提示：

```text
demo_dwd.dwd_party_customer_info_df: 47/52 checks passed (90.4%), 5 fail, 1 warn
  无可查条目：10 fan_out、11 derived_codes、13 header_facts
  FAIL [1 coverage] columns: 缺少目标表的列 verified_customer_no（表内第 2 列）；补上这一列
  WARN [2 source_columns] columns[0].source_columns[1]: ...
  FAIL [9 time] summary.refresh.time: 写了 incremental，但上游 demo_ods.ods_core_customer_df 都按单一分区取全量快照，...
Validated 1 document(s): 0 clean, 1 with failures, 0 with warnings only, 0 with schema errors
```

`--json` 把同样的内容输出为 `table-semantics-validation/1` 文档：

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

- `checks` 只收这次产出了条目的检查项，按名称作键；某项不出现，就是没有可查的条目（例如没有未证明的关联、
  没有 CASE / IF 输出列），或材料包太旧、没有它读的那类事实。两种情形报告不区分。
- `not_reported` 按编号列出这些检查项（`number` 是检查项表的 #）。Schema 不通过、或没有这张表的材料包时，
  交叉检查没有运行，它为空。
- `failures[].number` 是该条所属检查项的编号，与文字摘要里的 `[N name]` 相同，按编号统计不必再对照名称。
- 失败的 `digest` 条目另有 `reason_code`：`no_packet`（该表没有材料包）或 `stale`（文档的 `packet_digest` 不是当前材料包的）。`semantic render --validation` 按这个字段区分 `no_packet` / `packet_stale`；没有这个字段的旧报告，按消息的 `no packet` 前缀判断。

### 退出码

| 退出码 | 条件 |
| --- | --- |
| 0 | 所有文档都通过 Schema，且没有交叉检查失败（允许有警告） |
| 1 | 至少一份文档有 Schema 错误或交叉检查失败（`packet_digest` 过期、没有材料包都算；报告照常打印），或目录里没有 JSON |
| 2 | 文档目录或 `--packets` 不存在，或确认文件读不了、不合 Schema |


**源表文档**：材料包是源表而文档没写 `kind: source`（或反过来）时，在 `kind` 处报 FAIL（`reason_code: stale`），按材料包重写。
源表文档仍跑同样编号的检查，其中几项换成源表的判法：不能有 `rules`、`summary.upstream`、`observed_inputs`、`source_columns`，
粒度不能是 `proven`；来源只能是 `comment` / `metadata` / `inferred` / `confirmed`，范围（`scope`）不能是 `inferred`
（读者的过滤是读者的口径）；码值只认注释和确认，读者的 SQL 不算依据。
## 独立审读与修订

`semantic validate` 保证的是形式：每列都写了、出处在血缘里、规则照抄了原文、时间语义与分区一致、行数放大被点名。它保证不了含义——一个派生列在什么情况下为空、页面写的是目标码还是原码、回填的 0 是「真的为 0」还是「没有值」、取数说明和适用说明是否互相矛盾，这些在真实验收里都出现过「校验全过、内容却错」的页面。

所以写作之后加两步，都在 Agent 技能里：

1. **独立审读**（`skills/scope-lineage-ontology/references/table-semantics-review-prompt.md`）：另起一次调用，只读材料包、文档和已确认事实，按十六项清单找事实错误，按严重程度列出「文档原话 / 材料原文 / 应改成」。审读员可以读兄弟表的材料包，核实文档对其他表的说法。第 16 项把材料包里的「行数放大」「粒度 / 键」当作工具的判定而不是事实：与 SQL 原文矛盾时以 SQL 为准，审读在文末单列一节逐处列出；标「在 pN 右侧内部」的关联通过 pN 的判定核对，文档说「工具未判定」的关联不放大，要有 SQL 原文支持。第 13、5 项点名最常被写成事实的几类：源记录是否原地更新、只知道任务名的下游怎么用本表、分区日是不是业务日期、对数值 / 日期列做 `= ''` 的清洗是否生效。材料包重建、文档整份重写之后的第一次审读，还会拿到保留为 `reviews/<db.table>.prior.md` 的旧审读和复制为 `reviews/<db.table>.prior.json` 的旧文档，逐条判旧发现在新材料包下是否适用、新文档是已避免还是又犯了（旧审读带修订回执、旧文档的摘要与回执一致时，「又犯了」再分「修订已改，重写回退」与「修订未改」）（审读提示词的「材料包重建后的重写：带上旧审读」一节）。写作者不读旧审读和旧文档，只拿到 `skills/scope-lineage-ontology/scripts/make_corrections.py` 从旧审读和修订记录里抽出的修正点清单：上一轮修订改对的高、中级要照做，其余条目先按新材料包核对再采纳。
2. **修订**（`skills/scope-lineage-ontology/references/table-semantics-fix-prompt.md`）：逐条核实后修改（审读判定被 SQL 推翻的工具判定，按 SQL 改写并注明材料包的判定和 SQL 原文；校验第 10 项因此报的 WARN 保留，不绕措辞），改完通读全页消除前后矛盾，推断与事实分开，再跑一次 `semantic validate`，最后一步用 `semantic fixed` 记录修订做完（见下文）。

两条经验：审读必须是独立的调用，写作者自查找不出自己的盲点；修订容易在一处改对、另一处留下旧说法，所以修订后通读全页那一步不能省。需要再审一轮时，按审读提示词的「修订后再审读」一节做：输入是材料包（可能已重建）、修订后的文档和上一轮审读，只查上一轮每条发现改没改、全页一致 / 推断与事实 / 已确认事实 / 兄弟表四项、以及重建材料包里新增或变了的事实；严重程度的标准不变，审读照样带 front matter（`reviewed_doc_digest` 取 `scope-lineage semantic digest` 打印的修订后文档摘要，`reviewed_packet_digest` 取这一轮读的材料包）。验收问题集不要交给写作、审读或修订的调用。

## `semantic status`：批量运行与断点续跑

一批几十张表时，写作、审读、修订都要分批交给模型（每张表的每一步各是一次独立的模型调用，一批是同时在跑的调用数），
中途还可能被打断。`semantic status` 读回一个运行目录，
说出每张表走到了哪一步、下一步该处理哪些表；它只读文件、在进程内调用校验，不调用模型，也不改任何文件。

### 运行目录

```text
<run>/packets/<db.table>/packet.json   semantic packet --out <run>/packets
<run>/docs/<db.table>.json             模型写作、修订的 table-semantics/1 文档
<run>/reviews/<db.table>.md            独立审读意见，开头是 front matter
<run>/reviews/<db.table>.prior.md      重写时保留的旧审读；status 不读它
<run>/reviews/<db.table>.prior.json    重写前的旧文档，只交给审读员；status 不读它
<run>/reviews/<db.table>.fixlog.txt     修订者的逐条处理，按审读摘要分段追加；status 不读它
<run>/reviews/<db.table>.prior.fixlog.txt   重写前的修订记录，只交给修正点清单脚本；status 不读它
<run>/pages/<db.table>.md              semantic render <run>/docs --out <run>/pages
<run>/confirmations/*.json             the owner's semantic-confirmations/1 files
```

每个目录都可以用 `--packets`、`--docs`、`--reviews`、`--pages` 换到别处（例如把页面放在 `catalog render`
输出目录下的 `<pages>/semantics`）。表的集合是材料包、文档、审读三处出现过的表的并集；给了 `--only` 时就是
这几张表，运行目录里什么都没有的表记为 `no_packet`。文档目录里工具链自己的其他文档（确认文件、校验报告、
status 报告、分批文件）跳过，与 `validate` 相同。每份文档按这一轮的确认校验，与 `semantic validate` 相同：
`--confirmations`，不给时 `<run>/confirmations` 存在就读。读到确认时，`--json` 报告的 `directories` 多一项
`confirmations`；没读到时报告不变。

### 阶段

每张表处在七个阶段之一，后一个阶段要求前一个已经达到：

| 阶段 | 条件 |
| --- | --- |
| `no_packet` | 没有 `packet.json` |
| `packet` | 有材料包，没有文档 |
| `drafted` | 有文档，但带 `invalid` 或 `packet_stale` 标记 |
| `valid` | 文档合 Schema、交叉检查没有失败（警告不算），且没有适用于它的审读 |
| `reviewed` | 审读有高 / 中问题、文档还要回应：审读的正是当前文档（`reviewed_doc_digest` 等于文档摘要），或文档改过却没有修订回执（`fix_unconfirmed`）；或审读没有 front matter |
| `fixed` | 审读的正是当前文档且没有高 / 中问题；或修订回执（`fixed_doc_digest`，由 `semantic fixed` 写入）就是当前文档 |
| `rendered` | 已 `fixed`，且页面不比文档旧（按修改时间） |

文档摘要是整份文档规范化 JSON（键排序、无空白、UTF-8）的 SHA-256 前十六位十六进制——与 `packet_digest`
同一个算法（`scope_lineage/semantics/digests.py`），所以重排缩进或键的顺序不改变它，改任何一个值都会改变它。
`scope-lineage semantic digest <doc.json>` 打印它，status 报告里每张表的 `doc_digest` 也是它。

### 标记

| 标记 | 条件 | 影响 |
| --- | --- | --- |
| `packet_stale` | 文档的 `packet_digest` 与当前材料包不同 | 阶段为 `drafted`，要按新材料包重写 |
| `invalid` | Schema 错误、文件读不了，或除第 8 项（`digest`）以外的交叉检查有失败 | 阶段为 `drafted`，按失败清单重写 |
| `review_packet_stale` | 审读写明了它读的材料包（`reviewed_packet_digest`），却不是文档所依据的材料包 | 阶段退回 `valid`，重新审读 |
| `review_stale` | 文档在审读之后改过，又没有修订回执把改动和这份审读对上：审读没有要求改高 / 中问题，或审读没有写材料包（`table-semantics-review@5` 之前写的审读） | 阶段退回 `valid`，重新审读 |
| `fix_unconfirmed` | 审读读的是当前材料包、有高 / 中问题；文档之后改过，但没有这一版的修订回执：修订被打断，或写回执之后又改过 | 阶段为 `reviewed`，`--next fix` 重新派发 |
| `review_unparsed` | 审读文件没有完整的 front matter | 阶段为 `reviewed`，任何一步都不再派发它；补上 front matter 或删掉审读文件重审 |
| `review_malformed` | 与 `review_unparsed` 同时出现：front matter 齐全，但 `reviewed_doc_digest` 或 `reviewed_packet_digest` 不是十六位小写十六进制（照抄了 `<doc_digest>`、`TODO` 这类占位符） | 同 `review_unparsed`；写入真实摘要或删掉审读文件重审 |
| `render_stale` | 已 `fixed`，页面比文档旧 | 阶段为 `fixed`，重新渲染 |
| `leads_unread` | 不是 `drafted` 的文档：`profile_leads_digest` 与 `profile.json` 的 `leads_digest` 不同（或没写），且其中有列还没回应——`units` 的列没写 `unit`；`dates` 只在 `refresh.time` 为 `snapshot`、又没有 `inner_snapshot` 时算 | 不改阶段，只是提示，也不进任何一批：条目的 `unread_leads` 和文本末行列出是哪些列，要不要重写由编排的人定。旧版本建的材料包没有 `leads`，重建后才会有 |
| `doc_misfiled` | 某个文档文件的文件名是另一张表，与它里面写的 `table` 不符（两张表都标），或者两个文件写的是这同一张表 | 不改阶段，只是警告。文件名那张表会看起来没写过文档（`packet`），两个文件时按路径排第一个的生效；把每份文档放回 `docs/<db.table>.json`，并让文件里的 `table` 就是它 |

### 审读怎么判

文档有效且有审读时，按下面的顺序判断，第一条成立的就是结果。`d` 是文档摘要，`dp` 是文档的 `packet_digest`
（到这一步它已经等于材料包自己的摘要，否则这张表早已是 `drafted packet_stale`）：

1. 审读读的就是 `d`（`reviewed_doc_digest`）：有高 / 中问题为 `reviewed`，否则 `fixed`；
2. 审读写明的材料包（`reviewed_packet_digest`）不是 `dp`：
   `valid review_packet_stale`；
3. 修订回执（`fixed_doc_digest`）就是 `d`：`fixed`，不论审读发现了什么——
   修订顺手改了低级问题的也算；
4. 审读没有写材料包：`valid review_stale`。没有这个键，修订和按另一版材料包的重写看起来一样，
   所以这样的审读永远不会被派去修订；
5. 有高 / 中问题：`reviewed fix_unconfirmed`；
6. 只有低级问题：`valid review_stale`。

修订后校验不通过的文档在这之前就是 `drafted`。修订回执只说明修订者声明做完了、且当时文档有效；
每条发现改得对不对，由下一次审读判断。

边界：复审（修订后再审读）只剩低级问题时，包括复审判「改了一半」的低级问题，第 1 条直接判 `fixed`，
`--next` 不会再派发这张表。这与「低级问题不修」的约定一致。要收口这些低级问题，由编排者另派一次修订，改完
照样运行 `semantic fixed`（复审文件带 `reviewed_packet_digest`，回执能写入），状态仍是 `fixed`。改了文档却不写
回执，第 6 条会把它退回 `valid review_stale`，再审一轮。

### `semantic fixed`：修订回执

```bash
scope-lineage semantic fixed <run> --only <db.table> ... [--packets <dir>] [--docs <dir>] [--reviews <dir>]
```

修订的最后一步。对每张表，它按 `status` 的同一套规则判断运行目录，只有下面几条都成立时，才把
`fixed_doc_digest: <文档摘要>` 写进审读的 front matter（已有就替换；文件其他内容一字不动）：这张表有材料包、
有既不 `invalid` 也不 `packet_stale` 的文档、有 front matter 完整的审读；审读写明了它读的材料包，且就是文档的
`packet_digest`；文档不是审读读的那一版。否则这张表什么都不写，原因打到标准错误。新的审读会覆盖审读文件，
回执随之消失。回执不由模型手写；除了这条命令，只有 `semantic confirm` 会把已有的认可移到确认后的文档上
（见 `semantic confirm`）。

| 退出码 | 条件 |
| --- | --- |
| 0 | 每张表的回执都写入了 |
| 1 | 至少一张表被拒绝（其余的照常写入） |
| 2 | 运行目录不存在、没有 `--only`，或确认文件读不了 |

### 审读的 front matter

审读意见是模型写的 markdown，开头必须是这样一段（`semantic digest` 给出摘要）：

```yaml
---
reviewed_doc_digest: 2a9b25086e81590f
reviewed_packet_digest: ec811d2e60ec6088
high: 1
medium: 2
low: 0
---
```

`reviewed_doc_digest` 和三个计数必须有；摘要是十六位小写十六进制，计数是非负整数。缺任何一项都当作没有 front matter
（`review_unparsed`）；摘要写成占位符时另加 `review_malformed`。`reviewed_packet_digest` 写了就必须同样是十六位摘要。`reviewed_packet_digest` 是审读员读的那份材料包的 `packet_digest`，从 `packet.md` 照抄；
`table-semantics-review@5` 起的审读提示词一定会写它，没有它的审读照样能解析，但按上面第 4 条判断。`fixed_doc_digest` 只由
`semantic fixed` 添加；不是十六位小写十六进制的值当作没有回执。解析不依赖 YAML 库，只认 `键: 值` 一行一个。

### 输出

```bash
scope-lineage semantic status <run> [--only <db.table> ...] [--json [<path>|-]] [--confirmations <path>]
scope-lineage semantic status <run> --next {draft,review,fix,render} [--batch-size 5] [--out <path>]
scope-lineage semantic fixed <run> --only <db.table> ... [--confirmations <path>]
scope-lineage semantic digest <doc.json> ...
```

默认打印一行各阶段的计数，再每张表一行（阶段与标记），最后每个标记一行列出带它的表（`leads_unread` 在表名后的括号里写出是哪些列，日期列带取值个数）：

```text
Status of 3 table(s): no_packet 0, packet 1, drafted 1, valid 1, reviewed 0, fixed 0, rendered 0
  demo_dwd.dwd_lending_borrower_df     packet
  demo_dwd.dwd_lending_loan_df         drafted packet_stale
  demo_dwd.dwd_party_customer_info_df  valid
  packet_stale: demo_dwd.dwd_lending_loan_df
```

`--json` 写出 `table-semantics-status/2` 报告（`-` 或不写路径表示标准输出）：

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

`review` 是解析出的 front matter（`reviewed_doc_digest`、`reviewed_packet_digest`、`fixed_doc_digest`、`high`、
`medium`、`low`；两个可选键没有时为 `null`），没有审读或解析不了时为 `null`；`unread_leads` 只在有 `leads_unread` 时出现
（`{"dates": [{"column", "distinct"}], "units": [列]}`）；`failures` 是除第 8 项以外失败的交叉检查条数。

### `--next`：分批与续跑

`--next <步骤>` 列出这一步还要处理的表，按表名排序、每 `--batch-size` 张一批，写出
`table-semantics-next/1`（不给 `--out` 时打印到标准输出）：

```json
{"doc_format": "table-semantics-next/1", "step": "review", "batches": [["demo_dwd.dwd_party_customer_info_df"]]}
```

| 步骤 | 选中的表 |
| --- | --- |
| `draft` | `packet` 与 `drafted`：还没有文档、文档过期或校验不通过 |
| `review` | `valid`：包括 `review_packet_stale` 与 `review_stale` 的表 |
| `fix` | `reviewed` 且有 front matter：审读有高 / 中问题、文档还没改，或改过却没有修订回执（`fix_unconfirmed`） |
| `render` | `fixed`：包括 `render_stale` 的表 |

已经走过这一步的表不会再出现，所以中断之后重跑 `status --next` 就从断点继续。`no_packet` 的表不进任何一批，
先为它生成材料包。`render` 是确定性的一条命令，分批只是为了让编排统一；也可以直接渲染整个文档目录。
一张表连续两轮 `draft` 之后还在 `drafted`，说明有校验失败留给了 owner（重写规则：同一处连续两轮失败就不再
硬凑），编排方应把它从本轮拿掉并告诉用户，而不是一直派发。

### 退出码

| 退出码 | 条件 |
| --- | --- |
| 0 | 已报告（有表过期或校验不通过也是 0） |
| 2 | 运行目录不存在，`--json -` 与不带 `--out` 的 `--next` 都要占用标准输出，或确认文件读不了 |

## `semantic confirm`

```bash
scope-lineage semantic confirm <documents> --confirmations <file or dir> [--out <dir> | --reviews <dir>] [--require-asked] [--only <db.table> ...]
```

`--confirmations` 是一个文件或放这类文件的目录，读法与 `semantic validate` 相同（按文件名顺序、条目按原顺序）。确认文件是 `semantic-confirmations/1` 文档（Schema：`scope_lineage/schemas/semantic-confirmations.schema.json`）。
每条写明一张表、一个目标、回答（`value`）、回答人（`by`）和日期（`date`，`YYYY-MM-DD`）：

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

| 目标 | `value` | 效果 |
| --- | --- | --- |
| `question:<id>` | 回答文字 | `status: answered`，写入 `answer`、`answered_by`、`answered_on` |
| `column:<c>.meaning` | 含义文字 | 替换 `meaning`；该列 `sources` 加 `confirmed` |
| `column:<c>.code_values` | `{value, meaning}` 列表，或单个这样的对象 | 列表整体替换码值，单个对象合并进去；每个被确认的码值加 `confirmed` 并置 `unconfirmed: false` |
| `summary.row` | 行字段组成的对象，或行描述文字 | 合并进 `summary.row`；其 `sources` 加 `confirmed`。对象设了 `grain_columns` 或 `unique` 而没设 `grain_source` 时，`inferred` 或 `observed` 的粒度改成 `declared`（`declared`、`proven` 不动）。对象设了 `observed` 或 `grain_source: observed` 时 unmatched |
| `summary.row.observed` | 一条观测，带 `grain_columns`（查询实际计数的列）、`unique`（`yes` / `no`）、`within`（`each_partition` / `all_observed`），可选 `keys`、`duplicate_keys` | 写入 `summary.row.observed`，`sources` 不加 `confirmed`。`inferred` 或 `observed` 的粒度改成 `observed` 并取观测的 `unique`，粒度列写成计数列——观测说唯一且文档的粒度列包含计数列时保留文档的；`declared`、`proven` 只挂上观测 |
| `column:<c>.observed_values` | 一条观测，带 `complete`，可选 `values`（至多 50 个 `{value, count}`）、`absent`、`distinct`、`nulls`、`observed_on` | 写入该列的 `observed_values`，码值不动。标识类列带 `values` 或 `absent`、`observed_on` 不是该列的 `source_columns` 之一时 unmatched |
| `input:<db.table>` | 一条观测，带 `columns`、`unique`、`within`，可选 `keys`、`duplicate_keys` | 按输入表（忽略 catalog 前缀）和列集合各占 `observed_inputs[]` 一项，后来的覆盖前面的；`confirmed[]` 的记录带列，同一张表两组列是两条记录 |

每条已套用的确认记入 `confirmed[]`（同一目标、同一人、同一天只记一次）。同样的确认套用两次，第二次不改变任何东西：
文档一个字节都不变，`confirmed[]` 不新增，摘要行里变化的表是 0 张。所以运行中每次写作或修订之后都可以重放确认；
重放到重写过的文档上，会把确认过的槽位放回去（码值含义并置 `unconfirmed: false`、行字段、列含义、问题的回答），
`semantic validate` 的第 3、4 项随后就会通过。表、问题或列不存在、值的形状不对、
或套用后文档会违反 Schema 的确认，**不套用、也不丢弃**：摘要行计入 `unmatched`，并逐条列出原因。不给 `--out`
时就地改写有变化的文档；给了 `--out` 时所有文档写到那里，原文件不动。确认文件本身格式不对时退出码 2，
`--reviews` 与 `--out` 同时给也是 2。`--only` 只取这些表的文档和它们的确认——写完一张表之后的重放：别的文档一个字节
都不动，也不报别的表的确认；点名的表没有文档时退出 1，什么都不写。

`question:<id>` 的确认还可以带 `asked`（回答人看到的问题原文；浏览页面导出的文件总是带）和 `replace`。带了
`asked`，回答只落到当时问的那个问题上——改写可能把同一个编号给了另一个问题：

| 磁盘上 | 结果 |
| --- | --- |
| 问题原文已不同于 `asked`（NFKC、合并空白后比较；大小写算不同） | unmatched：`question was rewritten` |
| 已回答，且 `value`、`by`、`date` 完全相同 | skipped：什么都不改、不记入 `confirmed[]`；摘要行末尾变成 `(unmatched=K, skipped=S)`，逐条列出 `skipped:` |
| 已回答，但有任何不同 | unmatched：`question already answered differently`；确认带 `replace: true` 时照常覆盖 |
| 未回答 | 套用 |

`asked` 写在其他目标上算 unmatched。不带 `asked` 的确认与以前一样套用（已回答的问题被覆盖），`replace` 不起作用；
没有 skipped 时摘要行与以前一字不差。给了 `--require-asked` 时，这种条目一律算 unmatched
（`no asked: a replay cannot tell which question this answers …`）：重写会给问题重新编号，每次写作之后的重放会把
回答落到别的问题上。运行中的重放都带这个参数；其他目标不受影响。

对问题的回答不是要修订者再看一遍的修改。就地确认时，工具读这一轮的审读（`--reviews`，不给时用 `<documents>`
旁边的 `reviews/`，存在才读）：有变化的表，如果它的审读已经认可确认前的文档（`semantic status` 原本会判为 `fixed`
或 `rendered`），而且改变它的条目都是 `question:` 目标，就把修订回执移到确认后的文档上——`fixed_doc_digest` 改成新摘要，并打印一行
`<db.table>  fixed_doc_digest <摘要>  <审读路径>`。这张表随后是 `fixed render_stale`：`--next render` 会列出它，
`--next fix` 不会。改了行、列含义或码值的条目可能让周围的正文说法不一，这种表的回执不移：打印一行
`<db.table>  fix record not carried: <目标> changed; …`，表是 `reviewed fix_unconfirmed`（审读没有高、中级问题时是
`valid review_stale`），交给一轮修订，修订在 `semantic fixed` 写回执之前重放确认。已经套用过的条目不改变什么，所以重放
整个目录时只按新的条目判断。审读没有认可的表，审读文件不动（修订还没做完）；给了 `--out` 时不动任何审读。

### 观测事实

三种观测目标（`summary.row.observed`、`column:<c>.observed_values`、`input:<db.table>`）记的是平台查询看到的结果，
不是人的话。观测**不是定义**：它只说明查询在执行那天读到的分区，文档不得把它写成 `proven`，也不写不带这个限定的「唯一」。
它记在读它的目标表名下，带的是这张目标表自己的读取条件，从不扩到别的目标表。每条观测共用一组依据（Schema 里的 `observation`）：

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

`query`、`on`、`rows`、`partition` 必填；`partition` 写 `values`，或 `from` / `to` 加 `count`，全表写 `{"column": null}`；
查询回退到最近可用分区时，`requested` 写原定的分区。边界同时落在 Schema 与重放上：`rows` 至少 1（空表没有重复，什么也证明不了）；
只有计数（`rows`、`keys`、`duplicate_keys`、`distinct`、`nulls`）与至多 50 个取值及其计数，单值至多 64 字、不含控制字符；
从不带明细行；标识类列（`identifier`、`foreign_identifier`）只给计数；`unique: yes` 却数到重复键、或取值有联系方式的形状
（邮箱、电话、证件号），都是 unmatched。数据里看到的值不是码值：含义不知道时，写作者照样可以写成 `unconfirmed: true` 并提问。

行粒度的优先级：`proven`（血缘）＞ `declared`（注释或负责人）＞ `observed` ＞ `inferred`。观测槽位与 `confirmed[]` 一样只由
`semantic confirm` 写。`table-semantics/1` 与 `semantic-confirmations/1` 是扩展、不升版本：没有观测的文档和确认文件照旧可读，
带观测的需要认识它们的工具版本。

任何确认条目都可以带 `evidence`，只按引用写它依据的平台查询：`{"probe": "<question-probes/1 里的条目 id>",
"partition": {"column": "dt", "values": ["20261122"]}, "on": "2026-11-25", "sha256": "<查询文件的 sha256>"}`。
结果的行从不进它，也不进文档和运行目录：浏览页把人确认过的内容留在它的回答文件里。`semantic confirm` 把 `evidence`
留在确认文件里、不凭它判定任何事；文档不因它多出任何键，不带它的条目照旧生效。浏览页（服务的 `--probes`）从贴回的结果
起草观测条目、或人用某条查询结果给回答作依据时写它。起草由 `scope_lineage.semantics.probe_results` 完成：只读查询执行
交回的结果 JSON（`sql_id, status, run_on, bizdate, sql_executed, columns, rows, note`），只解析两种固定形状，结果的列必须
恰好是查询自己的输出列，`sql_executed` 必须是条目的 SQL 只填了占位符；其余一律拒收并说明原因。

## `semantic facts`

```bash
scope-lineage semantic facts --confirmations <file or dir> --table <db.table> [--table <db.table> ...] [--documents <dir>]
```

按给出的顺序，把 owner 为每张表确认过的事实逐行打印出来：这就是写作、审读提示词里「已确认事实」要填的文字。
`--confirmations` 的读法与 `semantic confirm` 相同；每张表的状态就是 `semantic confirm` 会留下的状态（后面的条目
优先，码值列表替换确认过的集合，单个对象合并进去）。每张表先打一行表头，再每条事实一行——行字段（粒度列、粒度
来源、是否唯一、一行是什么、说明）、列含义、码值、带 `asked` 的已回答问题（附上问题原文；不带的说不清重写之后答的是哪个问题，不打印）——每行末尾写明谁
在哪天确认；`unique` 与 `grain_source` 写成中文并在括号里附字段值（`是（unique: yes）`、
`声明（grain_source: declared）`）；确认文字里的换行换成空格。没有确认的表打印 `无`；要的表都没有确认时，整份输出
只有 `无`，与提示词在有确认之前填的一样。示例确认文件的输出（它对 `q1` 的回答没带 `asked`，所以不打印）：

```text
表 demo_dwd.dwd_party_customer_info_df 已确认的事实：
- 按粒度列唯一：是（unique: yes）（demo-reviewer 于 2026-09-26 确认）
- 行的说明：同一个 dt 分区内按客户号唯一，业务方已确认。（demo-reviewer 于 2026-09-26 确认）
- 列 verify_status 的含义：实名认证状态（demo-reviewer 于 2026-09-26 确认）
- 列 gender_cd 的码值「F」：女（demo-reviewer 于 2026-09-26 确认）
- 列 gender_cd 的码值「M」：男（demo-reviewer 于 2026-09-26 确认）
- 列 gender_cd 的码值「U」：未知（demo-reviewer 于 2026-09-26 确认）
```

观测（见 `semantic confirm` 下的「观测事实」）排在后面，每条一行：先行的，再各列的，再各输入表的，每行末尾写明谁在哪天
记录。每行以「观测：」开头，写明在哪、哪条查询：「在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）」；
区间写「dt 20261116–20261122 共 7 个分区」，回退写「原定 …，回退到最近可用分区」，有查询条件写「条件 …」，有
`observed_on` 写「取自 …」。行与输入表写「按 (列) 计数无重复（N 个键）」或「计数有重复（N 个键里 M 个重复）」，
从不写「唯一」，行的那一条以「只说明这些分区，不是定义」收尾；列写出现的取值及行数、「已列全」或「未列全」、被问到而
没出现的「没有出现 …」、去重数与空值数（标识类列只有计数），并写「观测不给含义，不是码值表」。给了 `--documents <dir>`
（表语义文档目录）时，查询计数的列不是文档的粒度列，行的那一条还写「计数列 (…) 不是文档的行粒度列 (…)」。没有观测时
输出逐字节不变。

```text
- 观测：本表在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）按 (customer_id) 计数无重复（120 个键）；只说明这些分区，不是定义（demo-reviewer 于 2026-11-21 记录）
- 观测：列 gender_cd 在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行，取自 demo_ods.ods_core_customer_df.gender）出现 F（60 行）、M（50 行）、X（10 行），已列全；没有出现 U；去重 3 个、空值 0 个；观测不给含义，不是码值表（demo-reviewer 于 2026-11-21 记录）
- 观测：输入表 demo_ods.ods_core_customer_df 在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）按 (cust_no) 计数无重复（120 个键）；按这几列关联它时在该分区内不放大，别的分区没观测（demo-reviewer 于 2026-11-21 记录）
```

| 退出码 | 条件 |
| --- | --- |
| 0 | 已打印（含没有确认事实的表） |
| 2 | `--confirmations` 或 `--documents` 不存在，确认文件读不了或不合 Schema，或没有 `--table` |

## `semantic probes check`

```bash
scope-lineage semantic probes check <question-probes.json> --packets <packet dir> \
  [--docs <documents>] [--sensitive <file>] [--json]
```

很多待确认问题由数据就能定：某个键在一个分区内是否唯一、某列有哪些取值。`question-probes/1` 文件按表的每个待确认问题
列出子问题，数据能答的子问题各带一条 SELECT，由人到平台上执行。**工具从不执行查询，也不连接任何平台**：`probes check`
只读每条查询的语法树（sqlglot，Spark 方言），对照材料包、给了 `--docs` 时再对照文档检查。执行查询、把结果带回成观测
（见 `semantic confirm` 下的「观测事实」）是人的事。

### `question-probes/1` 文件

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

| 字段 | 含义 |
| --- | --- |
| `id` | 文件内唯一；观测的 `query` 指的就是它 |
| `table`、`question`、`asked` | 表、问题在文档里的 id、写这一项时问题的原文 |
| `part`、`ask` | 子问题的序号（从 1 起）与子问题本身 |
| `class` | `data`（查询能答）、`human`（人答）、`corpus`（任务 SQL 或文档里已经写了） |
| `shape` | `uniqueness` 与 `value_set` 有固定的输出列；其他词（如 `conditional_count`）只作回答的依据 |
| `sql` | 一条 SELECT，占位符写成 `${name}`，每个占位符在 `placeholders` 里给一个示例值 |
| `partitions` | 读到的每张分区表一项：`table`、`column`、想要的值（`want`）、该分区还没有时怎么办（`fallback`：`latest_available` 或 `none`） |
| `full_scan` | 不带分区条件读分区表的原因 |
| `engine` | 在哪个引擎上执行（平台可能把查询路由到别的引擎） |
| `filter` | 一行：查询在分区之外套用的任务自己的读取条件（如 `unique_id IS NOT NULL`、按行号去重）；带 `lands` 的项落成观测时带上它 |
| `lands` | 结果可能成为的观测目标：`summary.row.observed`、`column:<c>.observed_values` 或 `input:<db.table>`；不落槽位时不写或为 null |
| `how_to_read`、`note` | 结果怎么读（data 项）；谁来答、怎么答（human 与 corpus 项） |

### 检查

| 检查 | 失败条件 |
| --- | --- |
| C1 | 查询解析不了，或用了没有示例值的占位符 |
| C2 | 不是恰好一条只读 SELECT（或 SELECT 的集合运算）：任何位置出现 DML、DDL 或命令都失败 |
| C3 | 读了既不是本项的表、也不是材料包里它的输入表的表（忽略 catalog 前缀），或有列对不上这些表 |
| C4 | 分区表在读它的 SELECT 里（WHERE 或关联的 ON）没有分区列条件，且 `full_scan` 没写原因；带了条件的分区表没写进 `partitions`；`partitions` 里的表没被读到，或列不是分区列。写了 `full_scan` 而每张表都带了条件时警告 |
| C5 | 顶层输出列露出了敏感列（见下）的取值，穿过派生表与 CTE 追溯；输出里有 `SELECT *` |
| C6 | 返回不止一行（分组、`DISTINCT` 或明细行）而没有 `LIMIT`，或 `LIMIT` 超过 50——`value_set` 是 51，第 51 行说明没列全 |
| C7 | 给了 `--docs`：表没有文档、文档里没有这个问题，或问题原文已不是 `asked`（按 NFKC 与空白折叠比较，与 `semantic confirm` 相同）；问题已回答时警告 |
| C8 | 两项同一个 id；data 项缺 `sql`、`shape` 或 `how_to_read`；human 或 corpus 项缺 `note`，或带了 `sql` 或 `lands` |
| C9 | 带 `lands` 的项：输出列或它们的表达式不是该形状的固定写法（见下）；查询只留一个分区里的部分行——对非分区列的条件，或去重（对窗口列过滤）——而 `filter` 没写。本表行的唯一性计数的列少于文档粒度列时警告：`duplicate_keys` 为 0 证明粒度唯一，大于 0 说明不了粒度 |

data 项没写 `engine` 时警告。在 `COUNT` / `COUNT_IF`、比较式或窗口的 `PARTITION BY` / `ORDER BY` 里的列不露出取值，
所以对标识列计数能过 C5。

### 固定输出列（C9）

结果只能经固定输出列落进槽位，而且光看名字什么也证明不了：每个表达式按写法归类，所以 `COUNT(DISTINCT k) AS rows`
会失败。

- `uniqueness`（`summary.row.observed` 数本项的表，`input:<db.table>` 数材料包里那张输入表）：恰好
  `rows, keys, duplicate_keys`，返回一行，三列都数那张表，`keys` 与 `duplicate_keys` 按同一组键列。
  - `rows`：对表的行 `COUNT(*)`（或 `COUNT(1)`），或对按键分组、`n = COUNT(*)` 的子查询 `SUM(n)`；
  - `keys`：对表的行 `COUNT(DISTINCT k, ...)`，或对按键分组的子查询 `COUNT(*)`；
  - `duplicate_keys`（行数多于一的键数）：对按键分组的子查询写 `SUM(CASE WHEN n > 1 THEN 1 ELSE 0 END)`、
    `SUM(IF(n > 1, 1, 0))`、`COUNT(CASE WHEN n > 1 THEN 1 END)`、`COUNT_IF(n > 1)` 或
    `COUNT(*) FILTER (WHERE n > 1)`（`n >= 2` 同义）；或对按键分组且 `HAVING COUNT(*) > 1` 的子查询 `COUNT(*)`。
    `COUNT(*) - COUNT(DISTINCT k)` 数的是多出来的行，不是键，失败。
  - 单行派生表的列（`SELECT a.rows, b.duplicate_keys FROM (...) a CROSS JOIN (...) b`）与标量子查询，追到算出它的
    表达式再判。只做过滤或投影的派生表算作表的行。各部分是否读同样的分区不比较。
- `value_set`（`column:<c>.observed_values`）：恰好 `value, cnt`；`value` 是唯一的 `GROUP BY` 列——目标列 `c`，
  或它唯一的直接透传来源列：材料包的血缘里 `c` 只有一个生产者，`sources` 恰好是那个输入表列，没有 `case_outputs`、
  没有 `computed_by`，每一步都是直接投影（与第 3 项比较观测取值的规则相同）。条件列、计算来源的取值不是这一列的取值，失败。
  `cnt` 是 `COUNT(*)`；不许 `HAVING`；`LIMIT 51`。

目标要对得上形状和材料包：`value_set` 写了 `uniqueness` 的目标、表里没有的列、材料包里没有的输入表，都失败。

### 敏感列名单

工具不带任何敏感列名：名单由运行自己提供，每行一个，列名（任意表）或 `db.table.column`（忽略 catalog 前缀），`#` 起
注释。用 `--sensitive <file>` 指定；不给时，运行目录（`--packets` 旁边）里有 `sensitive-columns.txt` 就读它。读到的
名单在标准错误里报出。文档里的标识类列（`identifier`、`foreign_identifier`）及其来源列总是拦下；没有名单时只拦它们，
并有一条警告说明（连 `--docs` 也没给时什么都不拦）。

```text
# sensitive-columns.txt
contact_no
demo_ods.ods_core_customer_df.verified_no
```

### 报告

文本报告每条发现一行 `FAIL|WARN <id> (<table> <question> part <n>) <check>: <message>`，最后一行
`RESULT: PASS|FAIL (<n> failure(s), <n> warning(s))`。`--json` 输出 `question-probes-check/1`：`summary`（按类计的
项数、失败数、警告数、标了全表扫描的数、跑了哪些检查——C7 只在给了 `--docs` 时跑）、`warnings`（文件级的那条敏感列
名单警告）、`schema_errors`（`{at, message}`；不合 Schema 的文件不再往下查）、`items`（每项的 `id`、`table`、
`question`、`part`、`class` 与 `findings`，`{check, level, message}`）。

| 退出码 | 条件 |
| --- | --- |
| 0 | 没有检查失败（允许有警告） |
| 1 | 有检查失败，或文件不合 `question-probes/1` |
| 2 | 查询文件读不了，`--packets` 或 `--docs` 不存在，或敏感列名单读不了、有一行不是列名 |

## `semantic render`

```bash
scope-lineage semantic render <documents> --out <dir> \
  [--validation <report.json>] [--ontology <ontology.json>] [--packets <packet dir>]
```

把 `<documents>` 下每份合法的 `table-semantics/1` 文档渲染成一页 `<dir>/<db.table>.md`，再写一页
`<dir>/index.md`。工具链自己的其他文档（确认文件、材料包、报告）跳过；不合 Schema 的文档在 stderr 报出、
不渲染，退出码为 1。

| 选项 | 必填 | 含义 |
| --- | --- | --- |
| `<documents>` | 是 | `table-semantics/1` 文档目录 |
| `--out` | 是 | 输出目录 |
| `--validation` | 否 | `semantic validate --json` 写出的 `table-semantics-validation/1` 报告：页面标出未通过的条目，文末加「校验」一节，索引写通过率 |
| `--ontology` | 否 | `catalog build` 写出的 `ontology.json`：每张表的域与概念取自目录，概念链到 `../concepts/<slug>.md` |
| `--packets` | 否 | `semantic packet` 的 `--out`（不给时用 `<documents>` 旁边的 `packets/`，存在才读）；只用于下面的警告 |
| `--confirmations` | 否 | 警告所做的校验读的 owner 确认，读法与 `semantic validate` 相同（不给时用 `<documents>` 旁边的 `confirmations/`，存在才读） |

`packet_stale`（按另一版材料包写成）、`invalid`（`semantic validate` 有检查失败）或没有材料包的文档照常渲染，
但在 stderr 按标记各打一行点名：`warning: packet_stale (written against another packet: rewrite it whole): <db.table>, ...`。
标记沿用 `semantic status` 的规则，对照材料包判定；没有材料包时从 `--validation` 报告读，两样都没有时打印一行说明没有检查。
页面和退出码不变。

### 表语义页

页面顺序照一页样例排：

| 部分 | 内容 |
| --- | --- |
| 标题行 | 表名；下一行是域（有 `--ontology` 时是概念所属的域，否则是库名）、「本表是 <概念> 的 <表现类型>表」、本页已确认的条目数；有报告时再加通过率 |
| 一页纸 | 这张表是什么、一行是什么（粒度列、粒度来源、是否唯一）、更新与取数、收哪些数据（引用的规则）、数据从哪来（上游表及其作用）、谁在用、适合用来 / 不适合、要注意（每条带种类）、待确认问题（已回答的带回答、回答人与日期） |
| 字段 | 按五组列出：标识与关联、状态与码值（有码值的列都在这一组，多一列「码值」）、金额（含义后带单位）、时间，各一张「字段 / 含义 / 口径 / 来源」表；描述与技术列写成一行。口径依次写各分支（`线上：…；线下：…`）、总的说法、为空的情形 |
| 加工过程 | 产出任务（周期与用途），然后是加工步骤 |
| 规则（原文） | 每条规则的编号与种类、业务说法、SQL 原文 |
| 来源说明 | 来源词与各个标记的意思；写作所用的提示词与依据的材料包摘要 |
| 校验 | 只在给了 `--validation` 时出现：通过率，以及每个未通过项和警告的检查、位置与改法 |

页面上的标记：

| 标记 | 意思 |
| --- | --- |
| ✓ | 条目的 `sources` 含 `confirmed`（`semantic confirm` 写入），或问题已回答；标在它确认的内容旁（列的含义、码值、规则等） |
| ⚠ | 条目带 `watch`，后面跟着 `watch` 的文字；列或规则只被一页纸的「要注意」引用（`column:<列>`、`rule:<id>`）时写「⚠（见要注意）」 |
| ✗n | 报告里第 n 个未通过项落在这个条目上（按报告顺序编号）；指向整张表的未通过项（缺列、未引用的过滤、过期摘要）只列在「校验」一节 |
| `值（含义待确认）` | 标了 `unconfirmed: true`（或含义以「待确认」开头）的码值 |
| （中置信）（低置信） | 条目的 `confidence` 不是 `high` |

观测（见 `semantic confirm` 下的「观测事实」）一律写成观测，带分区、查询与执行日期，从不写成不带限定的「唯一」：
来源为 `observed` 的粒度写「来源为观测，在分区 dt=20261119 内（查询 probe_1，2026-11-20 执行，120 行）按 (customer_id)
计数无重复（120 个键），只说明这些分区，不是定义」，不写「全表唯一」（`declared` / `proven` 的粒度照旧，观测跟在后面）；
列的观测取值写在口径末尾（「观测：…；观测不给含义，不是码值表」，查询读的就是本列时标出码值表外的值与没出现的码值）；
每条输入表观测在「数据从哪来」下写一行「上游观测：」。别的读者同样写：`catalog digest` 带 `grain.observed`、列的
`observed_values` 与表的 `observed_inputs`，Markdown 的 Grain 行写 `observed in <分区> on <日期> (...): no duplicate by (...) --
not a definition`；取数包的 `row` 多带 `grain_source` 与 `observed`（文本在原来写「唯一：yes」的地方写观测），列带
`observed_values`，表语义部分带 `observed_inputs`；目录索引（`catalog render --docs`）在原来写「唯一」的格子里写
「无重复（观测：分区 …，… 执行）」；服务页面用同样的说法。没有观测时这些输出逐字节不变。

### 索引

`index.md` 先按域、再按概念列出每张表：表（链到它的页）、这张表是什么（`summary.what`）、校验通过率
（没有报告时写 —，报告里没有这张表时写「未校验」）、待确认问题数（仍为 `open` 的问题）；按概念的表多一列
表现类型。有 `--ontology` 时，域是表所表现概念的域、概念标题链到概念页；否则域用库名，概念取文档自己的
`concept`、只写编号不加链接。不属于任何概念的表列在最后的「未关联概念」下。不按任何公司的表名约定分组。

### 与概念页互链

概念归属以本体目录为准：目录把这张表登记为某个概念的表现时，用目录里的概念和表现类型；目录没有登记这张表
时才用文档自己的 `concept`。表语义页链到 `../concepts/<slug>.md`，也就是 `catalog render` 写的概念页，所以
`--out` 要放在 `catalog render` 输出目录下的一个子目录里，例如 `<pages>/semantics`。反方向由
`catalog render --semantics <pages>/semantics` 负责，见[本体目录](ontology-catalog.md)。两边都链时先
`catalog build`，再 `semantic render --ontology`，最后 `catalog render --semantics`：`semantic render` 要读构建好的
`ontology.json`，`catalog render` 要求 `--semantics` 目录已经存在（不存在时退出 2）。两个选项都可不给；
不给时两边的输出与没有这个功能时逐字节相同。

### 退出码

| 退出码 | 条件 |
| --- | --- |
| 0 | 所有文档都已渲染（`packet_stale`、`invalid` 的文档也渲染，在 stderr 点名） |
| 1 | 有文档不合 Schema（其余照常渲染），目录里没有可渲染的文档，或 `--validation` / `--ontology` 的 `doc_format` 不对 |
| 2 | 文档目录、`--validation` 或 `--ontology` 不存在或读不了，或确认文件读不了 |

## 与本体目录、与 `describe` 的关系

两层回答不同的问题。表语义针对一张表、一列、一段 SQL；[本体目录](ontology-catalog.md)针对跨很多张表的业务
概念。表语义是本体的原料：它的 `concept` 键写明本表表现的概念（`concept:<id>`）与表现类型（本体目录里表现的
`kind`，如 `core`），让表语义页与概念页可以互相链接（`semantic render --ontology` 与 `catalog render --semantics`）；本体发现的跨表问题（例如某列实际存的是另一个标识）以
`watch` 的形式回写到这张表的文档。

[任务语义描述](semantic-doc.md)（`describe`，旧的语义卡）不再作为给读者的交付物：它的构建器是材料包血缘事实的
来源，读者拿到的是依据材料包写成的表语义文档。
