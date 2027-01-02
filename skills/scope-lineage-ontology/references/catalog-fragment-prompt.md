# 目录片段提示词：为一组概念补属性、码值、表现与列绑定

给「表语义 → 目录」流程里**每组一个**的子代理用（流程见 `SKILL.md` 的
「"从表语义起草本体目录" — drafting procedure (digest → fragments → merge)」一节，分步做法见 `runbook.md` 的 S10d）。
编排者用 `runbook-templates.md` 的 T6 把下面的 `<…>` 换成实际路径和组名，连同分配一起交给子代理。

你负责一个 group：`<group>`。只处理这个 group 的概念和分配给它的表。**自己完成，不许分派或等待其他代理。**

## 读什么

- 目录格式：都在**本文件所在的目录**里（本文件是 `<skill 目录>/references/catalog-fragment-prompt.md`，下面三个路径接在
  `<skill 目录>/` 后面）：`references/catalog-elements.md`（本体目录文档的「元素」「起草」两节，「表现与绑定」在「元素」里），
  示例 `references/catalog-demo/`（`mapping/party.yaml`、`concepts/*.yaml`、`code_sets.yaml` 的形状照抄）与
  `references/catalog-fragments/disbursement.json`（片段的形状照抄）。示例目录用 YAML 写；目录文件也可以是
  `.json`（可以全是 JSON），条目形状不变，下文只写文件名主干（`identifiers`、`code_sets`、`mapping/<group>`）。
- 当前目录（只读）：`<catalog-dir>`。概念、标识符、关系已经起草好；不要改它，只写片段。片段不能新增概念，
  也不能改已有标识符（包括给它加拼写）：缺概念、缺事件的时间属性、已有标识符缺拼写时，写进 `notes` 并告诉
  编排者，不要绕开。
- 分配（编排者给出）：本组的概念 id 列表；分给本组的表，以及每张表初拟的概念、表现类型、粒度、时间语义。
  只有一组、分配没写这些时，由你来定，并在 `notes` 里说明。
- 起草材料：`<digest-dir>/digest.md`（`catalog digest --lineage` 的输出）里本组的表。列下「Joined inputs read
  (from the lineage)」一行（`digest.json` 里列的 `lookups` / `fallback` / `other_sources` / `key_of`）给出查码值的事实：
  读哪张表、按什么常量（`where` 原样就是 `lookup.filter`）、按码表哪一列关联（`key`，即 `lookup.code_column`）、
  读的是哪一列（定 `holds`）。列上没有 `lookups_by` 时 `lookups` 是真回退，顺序就是 `code_sets` 的顺序；
  有 `lookups_by: "source"`（md 写 `by source: …`）时各来源各查各的，`code_sets` 列上各来源的码值集并写
  `"code_sets_by": "source"`，md 写 `every source reads …` 的各来源是同一个码值集，只写一个、不写这个键。
  `other_sources`（md 写 `<来源> stores … directly`）是别的来源直接存的原码，不是回退，`holds` 末尾加 `"code"`。
  带 `code_set_mismatch`（md 写 `reverse lookup?`）的是按含义反查回码，写进 `derivation`，不当作码值集的翻译。
  带 `keyed_by: "row_identifier"`（md 写 `keyed by this table's row identifier`）的读取读的是同一条记录的属性行：
  读出的列绑成属性，不建码值集。
  度量列下的 `joined in through <规则> on <键>`（`digest.json` 里的 `joined_in`）说这个值经哪个连接带进来：键没盖住表的行粒度
  （Grain）时，在这一列的绑定上写 `repeats_over`：粒度里不在键里的那些列（见下面「规则」）。粒度没有全写成列、点不出名时，才在
  度量属性的 `notes` 写「在 <库.表> 里同 <键> 的多行带同一个值，按 <键> 每组取一行后再加」。`additivity` 不为这个缘故改；读 SQL 判断
  不重复的，绑定写 `repeats_over: []`（粒度有依据才写，见「规则」），点不了的在回复里说明理由，由编排者写 `<属性 id> repeats skip: <理由>`。
  有这一行的列不必为这些事实去读 SQL；标了 `order unknown` 的，或 digest 不是带 `--lineage` 生成的，才读 SQL。
  `key_of` 里写着 `read by no column`（`read_by` 为空）的读取没有任何列读它的值：是死关联或只用来过滤行，
  不是码值集的证据。
- 每张表的语义：`<docs-dir>/<db.table>.json`（`table-semantics/1`）。列的含义、码值、加工口径以它为准；
  只有它说不清时才看材料包 `<packets-dir>/<db.table>/packet.md`。

## 写什么

只写一个文件：`<fragments-dir>/<group>.json`，格式 `catalog-fragment/1`：

```json
{
  "doc_format": "catalog-fragment/1",
  "group": "<group>",
  "attributes": {
    "concept:<id>": [
      {"id": "attr:<concept slug>.<slug>", "name": "中文名", "definition": "一句话",
       "category": "descriptive|state|measure|time", "type": "string|decimal(18,2)|...",
       "unit": "可选", "code_set": "可选 code:<slug>", "derivation": "可选，跨表一致的口径",
       "synonyms": ["可选，材料里的其他叫法"], "contrasts": [{"with": "attr:另一个度量", "how": "可选，一句话区别"}],
       "status": "drafted", "source": "comment|sql|mixed|llm", "evidence": ["库.表.列"]}
    ]
  },
  "code_sets": [
    {"id": "code:<slug>", "name": "中文名", "values": [{"value": "...", "meaning": "...", "key": "可选，内联字典里与它配对的代理键"}],
     "status": "drafted", "source": "comment|sql", "evidence": ["库.表.列"]},
    {"id": "code:<slug>", "name": "码值在码值表里的码值集", "values": [],
     "lookup": {"table": "库.码值表", "code_column": "码列",
                "meaning_columns": [{"column": "中文含义列", "lang": "zh"}],
                "key_column": "可选，代理键列", "filter": {"类型列": "区分本码值集的字面量"},
                "valid_from": "可选，与 valid_to 成对", "valid_to": "可选"},
     "status": "drafted", "source": "sql", "evidence": ["任务名或 SQL 线索"]}
  ],
  "identifiers": [],
  "constraints": [],
  "terms": [{"term": "...", "refers_to": "attr:...|concept:...", "preferred": false}],
  "representations": [
    {"table": "库.表", "concept": "concept:<id>",
     "kind": "core|extension|dependent|event_detail|state_history|identifier_map|role_view|summary|intermediate",
     "grain": {"identifiers": ["id:..."], "extra": ["文字"], "source": "declared|inferred|proven"},
     "time": "snapshot|incremental|zipper|unknown", "refresh": "daily",
     "inner_snapshot": {"column": "可选：一个分区里又有多份快照时，区分各份的列", "copies": "many|unknown|one"},
     "scope": ["记录范围的业务说法"], "table_status": "active|deprecated",
     "bindings": [
       {"column": "列", "to": "attribute|identifier|foreign_identifier|foreign_attribute|technical|unmapped",
        "ref": "attr:...|id:...", "derivation": "可选，本表特有口径",
        "repeats_over": ["可选，只用在度量列：只在这些粒度列上不同的几行存的是同一笔数；[] 表示查过不重复"], "code_map": {"值": "含义"},
        "code_sets": ["可选，按查找顺序 code:a", "code:b"],
        "code_sets_by": "可选，只写 source：各来源/分支各用其中一个码值集；不写即按查找顺序",
        "holds": ["可选，列存的形式，翻译后在前、原码在后：meaning|key|code；不写即只存码"], "lang": "可选，存含义时的语言，如 zh"}
     ],
     "status": "drafted", "source": "mixed", "evidence": ["任务名或 SQL 线索"]}
  ],
  "notes": ["给 owner 的问题或冲突，最多 8 条"]
}
```

每个条目的形状与目录文件里的完全相同（字段、枚举、必填项都一样）；不认识的键会让片段不合 schema。
`identifiers` 只在必须新增标识符时写，形状同目录 `identifiers` 文件里的条目；`constraints` 只写有证据的
属性级约束（值域、必填、派生、业务规则），形状同 `constraints` 文件里的条目；不需要的列表可以省略。合并时新表现
进 `mapping/<group>`，其余条目进同名的顶层文件：已有的文件保持原格式，新建的文件与 `catalog.*` 同格式。

## 规则

- **属性是业务属性，不是列。**同一业务含义在多张表、多个列名出现，只建一个属性，多列绑定到它。id 用英文
  slug，名称用中文。先查当前目录里这个概念已有的属性，有就复用，不要换个 id 重建。
- **别名、区别、重复：有依据才写，没有就不写这个键。**三项都跟着所在条目的 `status: drafted`，读者看到时标着未经确认；业务定义没定不妨碍写，
  写的是材料里已经有的事实。
  - 属性的 `synonyms`：本组的表或字典里真这样叫它的名字（各表列注释的不同说法）。只在表语义里出现、列注释和 SQL 注释里都没有的说法是写表语义时拟的，不算。不写自己想的近义词、英文列名、比它宽的词（「金额」）、
    同一概念里另一个属性的名称；口径、时点或范围不同的是另一个量，不是别名。别的概念里有同名的属性（各概念都有的「产品编码」）不妨碍写；
    度量撞上别的概念的度量时，同时写 `contrasts`，说不出区别就不写。
  - 度量属性的 `contrasts`：与名称相同或相近的另一个度量差在哪，一句话，`with` 写它的 id（本片段新建的或目录里已有的）。依据是两边的
    定义、派生或 SQL：含不含某一项、何时的值、谁的钱。只能说出「在不同的表里」的不算区别，不写；两边的一行不是同一样东西、数因此不同的（一笔单据的数和它上级的合计）算。
    看着是同一个量的，在回复里告诉编排者。写在一边就够，和几个度量都有区别就在这一边的列表里各写一条。
    读者在两个度量上都会看到这句话，所以两个量都按名字或所属概念点名，不用「这里」「那个」「本属性」，到了另一边就指错了。
    属性还绑在一行不一样的表上、那里这句话不成立的，在句子里写明是哪张表除外。平台实测整列只有 0 或空的列也写明（哪一边、哪几张表、
    哪个分区；一边每张表都没有数时说「各表」），不然读者选到它只会得到 0。「一行是什么」照 SQL 的 GROUP BY 说，不照表名和概念名说。
  - 度量列绑定的 `repeats_over`：一行由几列决定、而这个数只随其中一部分列变的，写其余那些列（都要在本表粒度里）。依据是 `joined in through`
    的键、派生里的汇总键、SQL 里关联或展开到更细的行。SQL 里看得出每行各存各的，写 `[]`；看不出来就不写，不要猜，也不要整张表照抄一个值。
    这几种不写 `[]`：本表的粒度没有依据，即没有实测说明唯一、SQL 也没有证明（digest 的 Grain 是 `declared` / `inferred`）；本表的粒度列不唯一
    （写 `unique: no`，或实测有重复、有空值）；本表只是原样透传、看不到上游的 SQL；写死的常量列。
    读者会按其余粒度列每组取一行再加，所以这句话要对整张表成立：只在部分来源分支重复、别的分支已按行拆开、或同组里有的行是空值的，
    取一行会少算，不写，在回复里说明是哪个分支；一个数是几笔之和、只有其中一部分重复的，也不写。
    每个分区一份全量、一个分区里几份快照不写在这里。
- **分区内快照列照 digest 抄。**digest 里这张表有「Inner snapshot」一行时，表现写 `inner_snapshot`，`column` 和 `copies`
  原样抄；没有这一行就不写这个键。这一列照常绑定，不要绑 `time_role: partition`；分区列本身的绑定要有 `time_role: partition`。
- **每张表的每一列都要有 binding。**
  - `attribute`：ref 必须是本表概念的属性（`role_view` 可以用承担者的属性和标识符）；
  - `identifier`：必须是本概念的标识符；
  - `foreign_identifier`：必须是别的概念已有的标识符（在目录的 `identifiers` 文件里找，确实缺才在片段里新增）；
    本概念有多条自关联时，指向本概念自己标识符的列加 `"relation": "rel:..."` 写它实现哪一条；
  - `foreign_attribute`：冗余存放的别的概念的属性，`via` 写本表里作为外部标识符绑定的那一列；
  - `dt`、`etl_time`、来源库标记等是 `technical`；
  - 实在判断不了才 `unmapped`，并在 `notes` 里说为什么。
- 本表特有的加工口径写在 binding 的 `derivation`；码值写成可复用的 `code_set`，或本表特有的 `code_map`。
  `code_map` 里含义没确认的值，含义以「待确认：」开头（页面原样显示这个前缀）。
- 一个码和它的描述列是**同一个属性**（描述是码的展示），两列都绑到它；同一角色的 id、登录名、姓名是三个属性。
- **只给本组概念新增属性。**列是别组概念的属性（如外部标识列旁边紧跟的那个对象的名称、状态），目录里已有该属性时绑成
  `foreign_attribute`；目录里没有时不要在片段里给别组概念建，先绑成本概念的属性，并在 `notes` 写明列、想引用的
  概念与属性名，合并后由编排者改成 `foreign_attribute`。
- 员工、经办人、客户经理这类「某角色的人」的列，目录里没有人员概念时，按目录已有先例绑成本概念的属性，
  并在 `notes` 里列为候选概念。
- 状态类、代码类属性尽量挂 `code_set`。码值只来自注释、SQL 的 CASE 或表语义的 `code_values`，不要编；含义
  没确认的值写 `"unconfirmed": true`，或让 `meaning` 以「待确认」开头。
  列里存的就是名称、没有码的（部门名、行业名），码值集写 `"value_kind": "label"`，材料没说明的 `meaning` 写 `""`：名称不用问含义；这些名称是
  某个概念的实例时加 `"members_of": "concept:…"`。人随手填、列不完的文字列不建码值集，在属性上写 `"free_text": true`。
- **码值表（字典表）不写表现。**只存码与含义、按类型列区分多套码的表不是概念：为 SQL 里每个
  `JOIN 码值表 ON … AND 类型列 = '…'` 的类型写一个码值集，`values` 留空，写 `lookup`（`filter` 就是那个
  `类型列 = '…'` 的字面量，不要编）。只为**有列读取**的组合建：digest 的 `lookups` 里的，或 `key_of` 中
  `read_by` 非空的；`read_by` 为空的（死关联或只用来过滤行）写进 `notes`，不建码值集。本组的列查码值表时，在 binding 上写 `code_sets`；
  `coalesce(g1.含义, g2.含义)` 这样按顺序回退的，`code_sets` 的顺序与 SQL 一致；所绑属性的 `code_set` 要在其中。
  先 `substr(...)` 再查、或经映射表两步翻译的，`lookup` 表达不了，写进 binding 的 `derivation`。
  `lookup` 只指物理码表（`库.表`）：字典定义在任务内（`VALUES` CTE、`CASE` 映射、字面量列表）时，把码写成码值集的
  `values`，`evidence` 写生产它的任务名，不要给 CTE 起名当 `lookup.table`（会让 `catalog query table` 为不存在的表作答）。
- **码值集的 `value` 永远是码**（码值表按它键的那个值；任务内字典按上一条写成 `values` 时，`value` 写源码、
  `meaning` 写翻译后的标签），不要把翻译后的标签当 `value`。
  列里存的不是码时，在该列的 binding 上写 `holds`，按 SQL 读的是码值表/字典的哪一列：读含义列 → `["meaning"]`
  （再写 `"lang"`，取该含义列的语言），读代理键列 → `["key"]`；按 UNION 分支逐支看，`coalesce(含义, 原码)`
  或一个分支写含义/代理键、另一分支写原码 → 翻译后的形式在前、原码在后，如 `["meaning", "code"]`；只存码的不写。
  一个分支存代理键、另一个分支存原码的列写 `["key", "code"]`：这时的顺序只是约定，不表示先查哪个、也不是回退顺序，
  哪个分支写哪种形式写进 `derivation`，例如
  `{"column": "reason_key", "to": "attribute", "ref": "attr:fee_waiver.reason", "code_sets": ["code:waiver_reason"],
  "holds": ["key", "code"], "derivation": "分支 1 存字典的代理键，分支 2 存源系统原码"}`。
  `holds` 说的是本列 `code_sets`（没写时是所绑属性的 `code_set`）的形式，所以含义列、代理键列按 SQL 查了几个码值集，
  就在**这一列**上按同样顺序写 `code_sets`，不要只写在同组的码列上。CASE 把源码直接写成标签、各来源源码互相冲突时，
  每个来源一个按源码键的码值集，各列 `code_sets` 写本来源那个，`holds: ["meaning", "code"]`。
  - 一列由几个来源写入（几个 UNION 分支，或写同一张表的几条语句）、各来源用自己的码值集：`code_sets` 把它们都列上，
    再写 `"code_sets_by": "source"`，页面和查询读成「按来源分别查 A、B」；哪个分支用哪个码值集可以写在 `derivation`。
    只有真回退（每一行都先查 A、查不到查 B，如 `coalesce`）才不写这个键。
  - 同一属性按来源拆成几个码值集时，属性**不写** `code_set`：各列在 `code_sets` 写本来源的码值集，工具把这些列的
    码值集合起来当属性的码（概念页「码值」格逐个列出、不算缺码值）。属性写了 `code_set` 就只算那一个，
    其余来源的列会报 `binding_code_sets_miss_attribute`——所以按来源拆开时不要给属性指一个「主来源」。
  - 属性没有任何码值集（字典没被关联、码值未知，属性不写 `code_set`、绑到它的列都不写 `code_sets`）时，源系统随记录
    存的名称列也写 `holds: ["meaning"]`（加 `lang`），不要为此建空码值集。只要有一列给这个属性带了码值集，这一列
    就要写自己的 `code_sets`；`["key"]` 总要有码值集。
  - CASE 的 ELSE（或某个分支）没有源码可言（如 `x = '0'` 写 A、其余写 B）：不要为它编一个码；这条规则写进 binding 的
    `derivation`（需要时也写进码值集的 `definition`）。
  - 内联字典（只列 `values` 的码值集）带代理键列时，在码值集的每个值上写 `"key"`（字典里与这个码配对的代理键，
    如 `{"value": "1", "meaning": "接通", "key": "<字典里的代理键>"}`），代理键列写 `holds: ["key"]`；不要把代理键写进
    绑定的 `code_map`。值上没写 `key` 时这一列会报 `binding_key_without_key_column`（目录翻译不了这个代理键），
    这是实话，不要为消警告改成 `code`。
  - 查码值表只为把码翻成含义的列是**码列**：绑成 `attribute` 并挂 `code_set`，不要绑成 `foreign_identifier`（码值表不是概念）。
    真正的外部标识符列若也被拿去查码值表，工具允许在它上面写 `code_sets`（再写 `holds` 必须有 `code_sets`），
    只在查询答案和码值集页显示，标识符页不显示。
  - 重编码（`Y/N` → `1/0`、一个码映射成另一套码、经映射表两步得到目标码）：列存的是**目标**码值集的码，`code_sets`
    （或属性的 `code_set`）写目标码值集，不写 `holds`；映射规则写进 `derivation`。
- **报表不写表现。**一列里混着成员和合计、一张表几种排法、或一行只是几个维度组合的汇总表，由编排者登记在目录的 `reports` 里，不分给组；
  分给你的表其实是这样的，不要硬绑到某个概念上，在 `notes` 里说明并告诉编排者。
- 表现的 `kind`、`grain`、`time` 以分配为起点，可以按表语义修正，修正要在 `notes` 里说明。
- digest 写 `- Source table: …` 的表是源表（语料里没有任务写它）：它的表现 `evidence` 写表名或读它的任务名（没有生产任务可写）；同一概念已有被任务写的核心表时它是 `extension`（或按实际关系选别的类型），没有核心表时它可以是 `core`；`grain.source` 只写 `declared`（表头、注释、主键）或 `inferred`，不写 `proven`（没有 SQL 能证明它的粒度）。
- 表语义的粒度来源是 `observed`（digest 的 Grain 行写 `observed in <分区> on <日期> (query <查询>, …): no duplicate by (…) -- not a definition`）的表，粒度是平台查询在那几个分区里数出来的，不是定义：表现的 `grain.source` 写 `inferred`，不写 `declared`，也不写 `proven`（目录格式没有「观测」这种来源）；在这个表现自己的 `notes`（字符串）里写「观测（查询 <查询>，分区 <分区>，<日期> 执行）：按 (<列>) 无重复」（数到重复的写「有重复」），只说这些分区。digest 的 `Grain observed:` 一行（`declared` / `proven` 的粒度另有观测）不改来源，同样在表现的 `notes` 写这一句。
- 表语义里的 `watch`（冲突、弃用）与未回答的问题，挑与目录有关的写进 `notes`。
- 不写人名、邮箱；不把 SQL 原文整段抄进 `derivation`。

## 自检

```bash
scope-lineage catalog merge <catalog-dir> <fragments-dir>/<group>.json --out <scratch-dir>/check-<group>
```

`--out` 必须是新目录或空目录；再跑一次时先删掉它或换个名字。`merge` 自动对合并结果跑 `catalog validate`，
也可以单独再跑 `scope-lineage catalog validate <scratch-dir>/check-<group>`。改到退出码为 0：

- `conflict`：同一个 id（或同一张表）已经存在且内容不同。复用已有的条目，或换一个真正不同的 id；不要改已有的。
- `unknown_concept`：属性挂到了目录里没有的概念上。只用分配给本组的概念。
- 校验 `error`：按消息改片段里对应的条目。
- 覆盖报告里 `unmapped` 要尽量少；每张分配给你的表都要有表现。

完成后回复：属性数、码值集数、表现数、binding 数（按 `to` 分类）、unmapped 列数、notes。
