你负责本体目录起草的第 2 步：在目录里补齐**概念、标识符、已有标识符的新拼写、关系、跨组属性和跨组共用的码值集**，
并写出分组方案。后面每组会各派一个子代理写片段；片段不能新增概念、不能改已有标识符，所以这些都要你在这一步写好。
独立完成，不许派子代理。

**已知**

- 运行目录：`/RUN`；每条 Bash 命令都以 `. /RUN/env.sh && ` 开头。
- 本轮的表：`/RUN/tables.txt`（一行一张）。有 `/RUN/classify/tables.redraft.txt` 时（分批加表），本轮的表只是这份清单里的；
  `tables.txt` 里其余的表在目录里已经有表现、这次不重新起草，不写进分组方案。
- 小样还是扩表：扩表：按概念分组
- 模式：增量（新建：目录里没有本轮的表；增量：本轮的表是重写后接回已有目录的，旧目录里这些表的表现已经去掉）
- owner 已拍板的决定（编排者从 `/RUN/owner_decisions.md` 原样贴来；写「无」就是没有。用法见下面「写什么」第 8 条）：

```text
内容：owner_decisions.md
```

- 读长文件：任何文件一次读不完、或 Bash 输出被截断时，先 `grep -n '^#' <文件>` 列出小节，再按行号分段读完。
- 写入被拦截：Write 写 `/RUN` 下的文件被钩子拦截时，先写 `/SCRATCH/catalog-draft/` 下同名文件，再用 Bash `cp` 拷过去（已获调用方授权）；
  `cp` 也被拒绝就在回复里写明文件在哪，调用方会代拷。

**只读这些**

1. 起草材料 `/RUN/digest/digest.md`，连同 `digest.json`：这是起草概念的**全部输入**。两份不完全一样：列的 `derivation`（几个写入分支口径不同时是 `branches`，逐分支写；怎么算出来的）、
   `null_meaning`（为空是什么意思）、`watch`（要注意什么）**只在 `digest.json` 里**，`digest.md` 不列。不用通读 `digest.json`；下面几种情形
   去查那一列：判断两列是不是同一套编号；两个度量名称相近、要说出差别；给度量定 `additivity`、给指标写 `filter`；规则的 skip 理由说口径在
   `derivation` 里。只在你要用的某个
   digest 字段**缺失**时（例如某列没有 meaning、某张表没有 Rules、某列没有码值而你要写 `states`），才读那张表文档
   `/RUN/docs/<表>.json` 里对应的那个字段；读了就在用到它的条目 `notes` 里写明「digest 缺 <表>.<字段>，取自表语义」。
   digest 里有、只是你觉得写得不够细的，不算缺失，不读文档；不要通读整份表语义。
   digest 里的 `- Answered qN: …` 行是 owner 已回答的问题，用法见下面「写什么」第 9 条。
2. 当前目录（起点）`/RUN/catalog/`：全部文件都读，先弄清已有的概念、标识符、关系和码值集。
   有 `/RUN/digest/profile-digest.md` 时（运行给了平台表详情）也全部读：平台 SQL 怎么连这批表、哪些键对两侧列名不同、
   字典的属性族和口径定义原文。它只列事实与出处，用法见下面「写什么」第 3、4 条和「义务清单」f；没有这个文件就跳过这些句子。
3. 形状参考（只看形状，不抄内容）：`/SKILL/references/catalog-demo/` 里的 `identifiers.yaml`、`relations.yaml`、
   `code_sets.yaml`、`concepts/lending.yaml`。
4. 规则说不清时才查 `/SKILL/references/catalog-elements.md`（本体目录文档的「元素」一节）。

**增量模式**（模式是新建时，这一节的任何一句都不适用，下面的清单写「无」；已有条目一律照下面「写什么」开头的「已有条目」办）：
下面是旧目录里提到本轮表的条目（文件、id、提到的表）：

```text
内容：catalog_touched.txt
```

清单里 `status: confirmed` 或 `source: owner` 的条目是 owner 确认过的：一律不就地改，和 digest 对不上就照下面「已有条目」写一行
`suggest`。只对**上面清单里的其余**条目，只核对其中的**标识符和概念**：标识符的 `scope`（照下面第 3 条「最窄范围」重写）、`name`；概念的 `definition`、`kind`。
digest 的说法与它矛盾的，就地改这一条（只限清单里的条目），`status` 保持 `drafted`；每一处改动在 `/RUN/catalog_changes.md` 记一行（文件、id、改前、改后、
依据：digest 哪张表哪一段），没有改动就写一行「无改动」。清单里条目的属性只在 digest 明说矛盾时才改（同样记一行）。不删任何条目（别的表可能还在
用它）；不改清单以外的条目（它们照「已有条目」办）；没有矛盾就不动。片段会复用这些属性，所以属性要在这一步就改对，片段里不能用同一个 id 写别的内容。
之后照常做下面「写什么」的各条，补齐本轮表新带来的概念、标识符和拼写。

**不许读**：任何题集或判分文件；任何别的运行目录；`/RUN/reviews/`。不要上网。不改 `/RUN/docs/` 和 `/RUN/packets/`。

**逐条判断，不批量生成**：概念、标识符、关系、码值集、指标都由你对着 digest 逐条判断后写出。不要写程序批量生成目录条目
（例如同名列自动归到一个属性、按列名里的词填可加性或基数）。

**写什么**（直接改 `/RUN/catalog/` 里的文件；目录是 JSON 的就写 JSON，是 YAML 的就写 YAML，新建的文件与 `catalog.*` 同格式。
文件名只能是 `catalog`、`domains`、`identifiers`、`code_sets`、`concepts/<域>`、`relations`、`constraints`、`metrics`、`reports/<域>`、`terms`，别的文件会报 `unknown_file`；
`mapping/` 不归你写）

每个文件是一个对象，唯一的顶层键与文件名主干相同，值是条目列表（`catalog.json` 是清单，不改）：

```json
{"domains": [ … ]}            // domains.json
{"identifiers": [ … ]}        // identifiers.json
{"code_sets": [ … ]}          // code_sets.json
{"concepts": [ … ]}           // concepts/<域>.json，例如 concepts/lending.json
{"relations": [ … ]}          // relations.json
{"constraints": [ … ]}        // constraints.json（下面「义务清单」b）
{"metrics": [ … ]}            // metrics.json（下面「义务清单」c）
{"reports": [ … ]}            // reports/<域>.json（下面第 10 条）
```

（上面的 `//` 只是说明，文件里不能写注释。）

**已有条目**（两种模式都适用；已有条目指起点目录 `/RUN/catalog/` 里本来就有的条目，不是本步新建的）：

- 可以加：给已有标识符的 `spellings` 加本轮的表里的新拼写；给已有约束的 `rules`、`evidence` 加本轮的规则编号和表；给已有概念加属性、
  加标识符；给还没有 `states` 的已有 entity 写 `states`。（都是下面各条已经允许的，这里集中说一遍。）
- 不可以：改写、续写、删除已有条目里已经有的任何值，包括 `notes`、`definition`、`expression`、`scope`、`name`；也不给已有条目补它原来
  没有的说明性字段（例如原来没有 `notes` 的，不给它加 `notes`）。
- 新建模式下发现 digest 和已有条目对不上，或者想给已有条目补一句话：不动这一条，在 `/RUN/catalog_changes.md` 写一行
  `<文件> <id> suggest: <想改成什么>；依据：<digest 哪张表哪一段>`，并在回复「建议」一行报条数。这一行里不要出现 skip 这个词
  （S10g 的漏做检查把 `… skip` 当成跳过理由）。
- 例外只有一个：增量模式下，上面清单里的条目照「增量模式」一节办。

1. **业务域**：每个概念要有 `domain`。没有合适的域就建一个：`{"id": "domain:<slug>", "name": "中文名", "description": "一句话"}`。
2. **概念**：读 digest 每张表一段的 What / Row / Grain，判断这张表的一行是哪个业务对象。
   - 目录里已有概念能承载的，不新建。一个业务含义一个概念；同一对象的不同表（宽表、历史表、映射表）是同一个概念的不同表现，不是几个概念。
   - **每个新建的概念都在 `notes` 里写理由**：哪张表的一行就是它，或哪张表的哪一列指向它、为什么已有概念承载不了。
   - 只存「码 + 含义」、按类型列区分多套码的字典表**不是概念**，不建；它在分组方案里列为「码值来源表」。
   - **报表的一行不是概念**，不为它建概念（不要建「某某报表行」「某某汇总行」），照第 10 条登记为报表。先按第 10 条判断每张汇总表，再定概念。
   - **没有自己的表的对象**：表里有它的编码列，本轮没有它的表。要不要建概念分两步定，不看本表是实体还是事件。
     先看编码说的是不是一个业务对象。下面几种不是，不建：说这一行是哪一种、为什么、结果如何的编码（类型、状态、原因、交易码、错误码），
     照码值处理；地区、币种这类通用编码；人的证件号、电话；只用来追溯或系统内部用的编号（来源行、批次、流程、请求、日志、文件）。
     是业务对象的（人、机构、账户、合同、项目、产品、科目这类），满足一条就建：
     1. 表里有说它的列：名称也算，描述、状态、负责人都算。那一列自己是别的对象的编码、或固定为空的，不算；
     2. 本轮两张以上的表有指向它的列，且没有材料说两边不是同一套编码；
     3. 它是人、账户、合同、订单这类，这一行说的就是它的事：借据的客户、一次还款所还的借据。同一张表里别的对象已经建了概念，不影响这一条。
     都不满足的不建，编码列照第 5 条建成普通属性。「本轮没有它的表」不是不建的理由。
     以前的批次已经建成普通属性、这次满足了的：建概念，原来的属性不动，在 `/RUN/catalog_changes.md` 写一行 `suggest`，说明哪几张表的
     哪一列该改绑。
   - `kind` 只有三种：`entity`（有稳定身份、能被反复引用）；`event`（在某个时点发生、有参与者、发生后不改）；
     `role`（实体在某个业务上下文里的身份，写 `player`、`context`、`condition`）。
   - 各类型必填 / 禁写的键（目录 schema 强制，写错 `catalog validate` 报 `schema`）：

     | kind | 必须写 | 不能写 |
     | --- | --- | --- |
     | `entity` | `identifiers`、`primary_identifier` | `occurred_at`、`participants`、`player`、`context`、`condition` |
     | `event` | `occurred_at`、`participants`（**至少一个**） | `primary_identifier`、`states`、`player`、`context`、`condition` |
     | `role` | `player`、`context`、`condition` | `identifiers`、`primary_identifier`、`states`、`occurred_at`、`participants` |

     所有概念都必须有 `id`、`kind`、`name`、`domain`；每个属性必须有 `id`、`name`、`definition`、`category`、`type`。
   - `event` 的 `occurred_at` **必须指向事件自己的时间属性**，所以同时在 `attributes` 里建这个属性（`category: time`）。
     `participants` 每项是 `{"role_name": <小写英文 slug，同一事件里不重复>, "concept": <entity 或 role>, "cardinality": "one" 或 "many"}`。
   - 事件的参与者按这个顺序定，第一条成立就停：
     1. 目录里已有、或本步新建的（包括按上面「没有自己的表的对象」建的）entity / role 能当参与者：引用它。**事件表里每一个指向这类概念的外部标识列，
        都把那个概念列为参与者**（一列一个 `role_name`）；确实不该列的，在事件的 `notes` 写明哪一列、为什么不列。
        指向**另一个事件**的外部标识列不列参与者（事件不能作参与者），在 `relations` 里建两个事件之间的关系（见第 4 项）。
     2. 都没有：表里有指向**事件发生在谁身上**的那个对象的标识列，却还没有它的概念，就为它建一个最小的 entity（`identifiers` 与
        `primary_identifier` 用那一列建的标识符，`notes` 写理由并加「待 owner 确认：是否另建概念」），引用它当参与者。
        别的编码列（操作人、机器人、任务之类）建不建，也照「没有自己的表的对象」判断。
     3. 连这样的对象也找不到：这张表的概念按 `entity` 建（不是 `event`），时间列建成普通 `time` 属性，`notes` 写
        「待 owner 确认：本是事件，缺可引用的参与者，暂按 entity 建」，并在回复「没把握」里列出。
     **不要**写空的 `participants: []`，也不要省略它——`event` 至少要有一个参与者，否则 `catalog validate` 报错。
   - 每个概念写 `name`（中文）、`definition`（一句话）、`status: drafted`、`source`（`comment` / `sql` / `mixed` / `llm`）、
     `evidence`（表名或 `库.表.列`）。
   - 本轮没有自己的表的概念（只因别的表有指向它的外部标识列、或 owner 决定要建而建的），本轮也没有属于它的名称、描述列时，
     它会没有任何属性：在 `/RUN/catalog_changes.md` 写一行 `<概念 id> empty skip: <理由>`（例如「本批没有它的表，只作参与者 /
     关系一端」），S10g 的漏做检查读它。有名称、描述列的，按第 5 条在它上面建属性，不写这一行。
   - 形状：

     ```json
     {"id": "concept:repayment", "kind": "event", "name": "还款", "definition": "客户按借据还钱。",
      "domain": "domain:lending", "identifiers": ["id:repayment_txn_no"],
      "occurred_at": "attr:repayment.repaid_at",
      "participants": [{"role_name": "payer", "concept": "concept:customer", "cardinality": "one"},
                       {"role_name": "loan", "concept": "concept:loan", "cardinality": "many"}],
      "attributes": [{"id": "attr:repayment.repaid_at", "name": "还款时间", "definition": "收到还款的时间。",
                      "category": "time", "type": "timestamp"}],
      "status": "drafted", "source": "mixed", "evidence": ["demo_dwd.dwd_lending_repayment_di"]}
     ```

3. **标识符**：新概念的标识符；已有标识符在新表里的新拼写（在 `spellings` 里加 `{"column": "<列>", "table": "<库.表>"}`；
   列名到处都一样的写 `{"column": "<列>"}` 即可）。
   - `scope` 写**表语义能证明的最窄范围**，不要比表语义页说得更强：
     - 表语义（digest 的 Grain / Watch）说它全局唯一，或这张表的 Answered 行回答了它全局唯一，才写 `"global"`；
     - 这张表的 Answered 行回答了唯一范围的，照回答写，下面几条「待 owner 确认」不再写（第 9 条）；
     - 只在另一个概念的每个实例内唯一：写 `{"per": ["concept:<id>"]}`；
     - 只证明了在某个判别列（来源系统、环境这类不是业务概念的列）的每个取值内唯一，跨这一列是否唯一没有证明：写
       `{"by": [{"column": "<列>"}]}`，并在 `notes` 写「待 owner 确认：跨 <列> 是否唯一」。**不要写 `global`**，否则目录页会写成「全局唯一」，与表语义页的「未证明」矛盾；
     - 什么范围都证明不了：写 `"global"`，`notes` 写「待 owner 确认：唯一性未证明（见表语义 <表>）」，并在回复「没把握」里列出。
     - digest 的 Grain 写 `observed in <分区> on <日期> (query <查询>, …): no duplicate by (…) -- not a definition` 的，是平台查询在那几个分区里的观测，不是定义，
       不算表语义说它全局唯一：按上面几条取表语义能证明的范围（什么都证明不了时照上一条），`notes` 写「待 owner 确认：唯一性未证明；观测（查询 <查询>，分区 <分区>，<日期> 执行）：按 (<列>) 无重复」。
       分组方案的「说明」里写明这张表的粒度来自观测：片段的表现 `grain.source` 写 `inferred`，不写 `declared`，`notes` 写同一句观测。
   - 两套编号没有证据证明是同一套（例如两个系统各自的人员编号），不写 `maps_to`，也不建它们之间的关系，在 `notes` 里写明。
     下「没有证据」的结论之前，先对照两列的来源：看 `digest.json` 里这两列的 `derivation`。两列都原样取自同一张上游表的同一列，就是同一套编号，
     只用一个标识符，两个列名都写进它的 `spellings`；列名、注释不同不算反证。反过来，两张表的列同名、来源列却不同，也不能只凭同名绑到一个标识符。
     漏了的，S10g 的漏做检查报 `same_source_bound_apart`。
   - profile-digest 的「标识对齐」列出平台连接里两侧列名不同的键对（任务数、两侧取值形态、两侧绑定）。你判断是同一标识的另一拼写时，
     在那个标识符的 `spellings` 里加上，`notes` 写「平台 SQL <n> 个任务按 <列> = <列> 连接」；形态对不上（长度、字符类不同）的不加。
   - 一个概念可以有几个标识符：同一张表里有两列都标识同一个对象（例如注册即有的编号和后来才有的编号），各建一个标识符，都列进
     这个概念的 `identifiers`，`primary_identifier` 选表语义 Grain 用的那一列，两者之间的对应写进 `maps_to`（有证据时）或 `notes`。
     digest 把一个编码列（`_cd`、`_id`）列在 Descriptive 下、而它旁边有同对象的名称列时，照编码列处理（标识符或外部标识符），
     不按描述列处理。
   - 形状：`{"id": "id:loan_no", "name": "借据号", "identifies": "concept:loan", "scope": "global", "spellings": [{"column": "loan_no"}], "status": "drafted", "source": "sql"}`
4. **关系**：新概念与已有概念之间的业务联系（参与关系由事件的 `participants` 自动派生，不手写）。
   - 每条关系都写 `definition`：一句话说两端在业务上是什么联系、凭哪张表哪一列连上（例如「一份借据属于一个客户：借据表的客户号指向客户」）。
   - `name` / `inverse_name` **只写动词短语**，不带另一端的概念：页面读成「<name> <另一端概念名>」。写 `"name": "持有"`、
     `"inverse_name": "持有人为"`，不写 `"name": "持有借据"`。
   - `cardinality` 两端各取 `"1"`、`"0..1"`、`"0..*"`、`"1..*"`，按 digest 的粒度与关联判断，拿不准写宽的一侧并在 `notes` 说明。
     每端写的是「对另一端的一个实例，这一端有多少个」：`from` 端回答「一个 to 有几个 from」，`to` 端回答「一个 from 有几个 to」。
     示例：账户表带客户号，一个账户属于一个客户，`customer holds app_account` 写 `{"from": "1", "to": "0..*"}`，不是反过来。
     写反时 `catalog validate` 警告 `relation_cardinality_reversed`：先按这句读法核定义，再决定改不改。
   - profile-digest 的「关系候选」：**直接关系候选**和**自关联候选**每一条都要有去向——建成关系（`definition` 写凭哪两列连上，
     `notes` 写「平台 SQL <n> 个任务按 <列> = <列> 连接」，`evidence` 加这两列），或在 `/RUN/catalog_changes.md` 写一行
     `<库.表> <库.表> candidate skip: <理由>`（两张表照候选里的写；理由例如「申请号只是记录来源，不是业务联系」）。
     基数仍按 digest 的粒度判断，平台连接只说明两表这样连，不说明一对几。
     **经由路径**（两边带的是第三个概念的标识）不建关系：它们同属那个概念，问数时经它连接；**绑定缺口**交给片段核对绑定，
     你只在分组方案「说明」里点名；**未入目录**的连接按上面的规则自己判断，
     建好目录后 S10g 会重新分类，没有去向的逐条退回来。缺表候选不建概念，只在回复「没把握」里列出任务数最多的几张。
   - 一个概念有几条自关联（隔不同层数的同类实例，例如上级、上上级）：每条单独一个关系；同一张表按分区日自关联时，
     在关系的 `notes` 写清按哪一天对齐。
   - 形状：`{"id": "rel:loan_renews_loan", "kind": "association", "from": "concept:loan", "to": "concept:loan", "name": "续借", "inverse_name": "被续借为", "cardinality": {"from": "0..1", "to": "0..1"}, "definition": "一笔借据可以续借出另一笔借据：借据表的原借据号指向被续借的借据。", "status": "drafted", "source": "sql", "evidence": ["demo_dwd.dwd_lending_loan_df.orig_loan_no"]}`
5. **跨组属性**（也管同组）：表里有指向**另一个概念**的外部标识列，旁边有这个对象的名称、描述、状态或别的属性列（如 `xx_id` + `xx_name`、
   `xx_cd` + `xx_desc`、`xx_id` + `xx_status`）时（状态列说的是不是这个对象，按下面「义务清单」a 判断），不论那个概念和这张表同组还是别组，现在就在**那个概念**的 `attributes` 里建这个属性，片段才能把那一列绑成
   `foreign_attribute`。分工别写反：**编码列**（`xx_id`、`xx_cd`）绑 `foreign_identifier`；**名称、描述、状态这类列**才绑 `foreign_attribute`，
   它的 `via` 必须是同表里那个已绑 `foreign_identifier` 的编码列。表里只有编码列、没有这类列时，分组方案只写 `foreign_identifier`。那个概念在别组时，再在分组方案「跨组属性」表里登记「属性 id → 引用它的组」。只有一组的小样也照做。
   编码列**所指的对象没有概念**（目录里没有，照第 2 条「没有自己的表的对象」判断也不建）时：建成本表概念的普通属性，不要为它建标识符（标识符必须标识一个
   概念），它旁边说这个对象的名称、描述列也建在本表概念上。编码列的属性在 `notes` 写「待 owner 确认：<列> 指向的 <对象> 是否建概念」（第 2 条第一步就排除的，例如批次号、来源行编号，不用问），
   并在分组方案的「说明」里写「<库.表>.<列> → <属性 id>，所指的对象没有概念」，片段照着绑 `attribute`。
   这一列说明的是旁边另一个有概念的对象时（例如借据表里客户的归属机构编码），改建在那个概念上，照上一段经那个对象的标识列绑
   `foreign_attribute`，其余写法相同。
6. **跨组共用的码值集**：只看 digest 列下「Joined inputs read (from the lineage)」那一行。
   - 为每个**有列读取**的「码表 + 常量条件」组合建一个码值集：`lookups` 里出现的，或 `key_of` 里 `read_by` 不为空的。
     写 `read by no column`（`read_by` 为空）的是死关联或只用来过滤行，不建码值集，记进分组方案的说明。
   - 只建**两个及以上组**都会用到的；只有一组用到的留给那一组的片段写。目录里已有同样 `lookup` 的直接复用，不重建。
   - `lookup.table` 是码表 `库.表`；`lookup.filter` 就是 `where`，**键和值原样照抄，大小写不改**；`lookup.code_column` 是
     `key`（码表一侧的关联列）；`meaning_columns` 是 `reads` 读的含义列（加 `lang`，中文写 `zh`）；`reads` 读的是代理键列时
     写 `key_column`。`values` 写 `[]`。
   - 带 `keyed_by: "row_identifier"`（md 写 `keyed by this table's row identifier`）的读取读的是同一条记录的属性行，不是码值翻译：
     不建码值集。带 `code_set_mismatch`（md 写 `reverse lookup?`）的是按含义反查回码，不建码值集。
   - SQL 内联的字典（`VALUES`、`CASE` 映射）不在这一行里，留给片段写 `values`。
   - 形状：`{"id": "code:waiver_reason", "name": "豁免原因", "values": [], "lookup": {"table": "demo_dim.dim_code_dict", "code_column": "code_val", "meaning_columns": [{"column": "code_desc", "lang": "zh"}], "filter": {"code_type": "WaiverReason"}}, "status": "drafted", "source": "sql", "evidence": ["<任务名>"]}`
   - 两张表的编码列暂时并成一个标识符、材料没说是不是同一套编码的：在那条拼写上写 `"codes_unconfirmed": true`（带 `table`），
     `notes` 写「待 owner 确认：<列> 与 <列> 是否同一套编码」；`check-sql` 会在两列关联时提醒。材料说了是同一套的不写。
7. 不写表现和绑定（`mapping/`；报表登记不是表现，由你写），不写人名、邮箱。
8. 每个对象（概念、属性、标识符、关系、码值集、约束、指标）的 `notes` 是**一段文字（字符串），不是列表**：几件事写在同一段里，用分号隔开。
   写给 owner 的内容都以「待 owner 确认：」开头（Answered 行已回答的点不再写，见第 9 条）。只有上面「owner 已拍板的决定」里写明的决定，才能写 `status: confirmed`、
   `source: owner`，`notes` 写「依据 owner 决定：…」，并把这条决定推到底（例如「某列就是某编号」，那张表的事件就要把它指向的概念列为参与者）。
   其余一律 `drafted`；不要自己写「owner 确认：…」。
9. **已回答的问题**：digest 每张表一段里的 `- Answered qN: <问题> -> <回答> (<谁>, <日期>)` 是 owner 对这张表这个问题的回答，
   比 SQL、注释和你自己的推断都优先。
   - 照回答写：回答说了唯一范围的，标识符 `scope` 照它写（例如「按环境才唯一」写 `{"by": [{"column": "<环境列>"}]}`，
     「全局唯一」写 `"global"`）；说了两套编号一一对应的，写 `maps_to`；说了码值、单位、口径、参与者、关系的，相应的条目照它写。
   - 写出处：用到回答的条目，`notes` 写「依据 digest Answered qN（<库.表>）：<回答要点>」。`status` 仍写 `drafted`
     （编排者在 S10f 按确认文件改），不要自己写「owner 确认：…」。
   - 不再重问：回答已经覆盖的点不写「待 owner 确认」，回复的「没把握」里也不列；回答只覆盖一部分的，只就没覆盖的那部分写。
     上面第 2、3 条里要写「待 owner 确认」的情形，只要 Answered 行回答了，就照回答写，不再加这句。
     照回答写的句子也不要加「待 owner 确认：」前缀（无论写在哪个文件、哪条 `notes`）：前缀只留给回答没覆盖的点。
   - 只用于本表：一条回答只管它所在那张表一段里的列和对象。别的表有同名列、同类编号，不照搬，仍按那张表自己的材料（和它自己的
     Answered 行）写。按回答写的标识符，拼写写到表（`{"table": "<库.表>", "column": "<列>"}`），不要用只写列名的通配拼写，
     否则回答会套到别的表的同名列上。
   - 与 SQL 有张力时照回答：回答与这张表的 SQL、Rules、Grain 的说法不一致（例如 Grain 只用一列，回答说要再加来源列才唯一），
     仍照回答写，并且**必须**在 `notes` 记下张力（不能只写出处）：「依据 digest Answered qN：<回答要点>；与 <库.表> 的 <Rules / Grain 要点> 不一致，以回答为准」。
     不要因为不一致就退回 SQL 的说法，也不要改成「待 owner 确认」。

10. **报表**：汇总表分两种，看它的**一行**是什么。
    - 一行就是某个概念的一个实例加上它的汇总数（例如「每个客户每天一行」，客户是概念，行里没有合计）：不是报表，照常是那个概念的
      `summary` 表现，由片段绑定。
    - 出现下面任何一条，就是**报表**，登记在 `reports/<域>` 文件里，不建概念、不进任何组、也不要表现：
      1. 同一列里混着成员和它们的合计、小计，或把某个成员重复算一遍的专算行（SQL 里常见的样子：几个 UNION 分支往同一列写不同的
         常量名，`GROUPING SETS` / `ROLLUP` 留下空值行）；
      2. 一张表里放着几种排法，靠一列区分（例如 `data_type` 取 `org` 时按机构、取 `product` 时按产品）；
      3. 一行只是几个维度的组合（例如机构 × 产品 × 月），没有哪个业务对象由这个组合标识。
    - 一张报表一条，键的含义见 `/SKILL/references/catalog-elements.md` 的「报表」一节：

      ```json
      {"table": "demo_ads.ads_lending_weekly", "name": "放款周报", "time": {"column": "week_dt", "kind": "snapshot"},
       "table_status": "active",
       "views": [{"dimensions": [{"column": "org_name", "concept": "concept:branch", "ref": "attr:branch.name", "level": 1}],
                  "additive_rows": [{"name": "各机构", "column": "org_name", "values": ["北区（独算）"], "rest": true,
                                     "definition": "普通机构不含北区，北区另走独算行", "rules": ["demo_ads.ads_lending_weekly#r2"]}],
                  "other_rows": [{"column": "org_name", "values": ["合计"], "covers": "各机构"},
                                 {"column": "org_name", "values": ["北区（双算）"], "overlaps": ["南区"],
                                  "definition": "放款归南区、又给北区算一遍的借据", "rules": ["demo_ads.ads_lending_weekly#r3"]}]}],
       "measures": [{"column": "q1_amt", "metric": "metric:disbursed_amount", "slice": {"period": "当年 Q1"}, "unit": "元"},
                    {"column": "q1_rate", "unmapped": "占比，分母行见 other_rows，目录没有对应指标"}],
       "status": "drafted", "source": "sql", "evidence": ["ads_lending_weekly"]}
      ```

    - `additive_rows` 写**可以相加**的行，不是「除合计以外的行」：逐个分支看它收哪些记录，两行收了同一条记录就不能放进同一组。
      成员随数据增减的写 `rest: true`，SQL 常量写出来的行名逐个写进 `values`，**照 SQL 原样抄**（括号的全角半角、空格都算）。
    - `covers` 只在合计行的**每一个**可加度量列都**恰好等于**那一组各行之和时写：逐列对它那个分支的过滤条件，实际数一致、预测数或目标数
      不一致的也不算。范围不同的合计（多排除一类、少排除一类、只算某一类），或某几列是另外填的数（例如目标表里单独有一行合计），
      不写 `covers`，写 `overlaps`，在 `definition` 写它收哪些、不收哪些、哪几列等于各行之和。
    - 小计只合计其中几行时，给那几行另写一组 `additive_rows`，小计 `covers` 这一组；同一行可以出现在几组里，每组的 `definition` 写明它是全部
      成员还是其中一部分。
    - `overlaps` 只能写行名。和 `rest: true` 的那些行也重复时，写得出名字的写进 `overlaps`，再在 `definition` 写「与各普通成员的行也重复」。
    - 有几种排法时，每种一份 `views`，`fix` 写区分列和它的取值。两套口径各占几列、同一行都有的，不是两种排法：分成不同的度量列写。
    - 每个度量列写进 `measures`：先找它加总的**业务对象**（派生里被 sum / count 的是哪张明细、哪一列），那个对象在目录里（或本步该建）
      就写 `metric`；业务对象不在目录里，或是比率、环比、排名一类派生数，写 `unmapped` 和原因，不要为了凑指标造概念。
      同一个指标在不同期间、不同成员上的列，共用一个指标，差别写 `slice`；换了公式、过滤或系数的才是另一个指标（见义务清单 c 的变体）。
    - 每个维度列写进 `dimensions`：它的取值是哪个概念的实例（`concept`），是那个概念的哪个属性或标识（`ref`），有层级的写第几级
      （`level`），归属口径不唯一时写经哪条关系（`relation`）。目录里没有这个概念，就只写 `column`。
      同一列在实际数和预测数里各走一条关系时，`relation` 写实际数那条，另一条写进 `notes`。取数前必须先选一个值、但取值随数据变的列
      （例如统计年份）也是维度，在 `notes` 写「取数时先固定一个值」。某类数在这一列上为空、但那不是合计行的，不写进 `other_rows`，在 `notes` 说明。
    - `table_status` 照材料写；材料没说、但有任务在写它的，写 `active`。
    - 每一列都要有落点：度量、维度、`fix`、`time` 之一。只有技术列（加载时间一类）不写。
    - 分组方案里把它列进「报表」一节。

**义务清单**（从 digest 逐条派生，每一条都要有落点，不能因为「拿不准」跳过；拿不准就照写并在 `notes` 写「待 owner 确认：…」。
做完在回复里逐项报数）

a. **状态**：digest 里 `category` 是 `state`、列下列出了码值的每一列，都建一个状态属性（`category: state`，有共用码值集就写
   `code_set`；片段会复用它）。建在哪个概念上，看这一列**说的是谁的状态**，不看这张表是不是事件表。按顺序看，第一条成立就停：
   1. 说的是**这一行自己**（这条记录、这一次事件的状态、结果或标志）：建在本表的概念上。事件表自己的状态列建在那个 `event` 概念上，
      说的是这一次事件的状态，不要挪到事件发生在其身上的 entity 上。
   2. 材料**写明**存的是另一个对象在这一行发生或登记**那一刻**的值，之后不随那个对象变（列名、注释或表语义写了「申请时」「变更前」
      「变更后」一类的话，或规则写明按这一行的时间取值）：这是这一行的事实，建在本表的概念上，`name` 和 `definition` 写出是什么时候、
      谁的状态（例如「还款时借据状态」）。没写明的不算：只因为表是事件表、增量表或按天的快照，或只是想到对象现在可能已经变了，接着看 3。
   3. 说的是同表某个**外部标识列**所指的对象（列名、注释或表语义点了它的名，例如借据表里客户编号旁边的「客户状态」；也可以是同一概念的
      另一个实例）：建在**那个对象的概念**上，照上面第 5 条办，片段经那个标识列绑成 `foreign_attribute`。那个概念已有说同一件事的属性就
      复用，含义或码值不是一套的才另建。那个对象本轮没有自己的表、没证明它在各行的值一致、有的行外部标识为空，都**不是**留在本表的理由：
      新建的属性在 `notes` 写「取自 <库.表> 冗余存放的列」和没证明的那一点。点了那个对象的名、又拿不准说的是不是它的，也建在它上面，
      `notes` 写「待 owner 确认：<列> 说的是 <对象> 还是这一行」。
   4. 说的是别的对象，但表里没有指向它的标识列，或目录里没有它的概念（不为一个状态列新建概念）：建在本表的概念上，`notes` 写明说的是哪个对象。
   按 3 建的，在分组方案的「说明」里逐列写「<库.表>.<列> → <属性 id>，经 <标识列>」，片段照着绑。
   `states` 是**一个对象，不是列表**，每个 entity 至多一个（已有的不动）：从它的状态属性里（只由别的表冗余带来的也算）挑描述
   这个对象生命周期的那一个（「状态」「阶段」一类），写
   `"states": {"attribute": "<属性 id>", "values": [{"value": "<码>", "name": "<含义>"}, …], "transitions": []}`，取值照 digest
   原样抄，不补 digest 没有的码。`name` 写材料给的含义；码本身就是看得懂的名称（「已结清」）时照抄码，
   哪怕 digest 标着含义未知；看不出意思的码（「0」）、明显不属于这一列的值写「<码>（含义待确认）」，不要猜。结果、标志、类型一类的状态列只建属性和码值集，不写 `states`；一个 entity 的状态列都不是生命周期
   状态时，在 `/RUN/catalog_changes.md` 写一行 `<概念 id> states skip: <理由>`（S10g 的漏做检查读它）。在回复里列出你挑了哪一列、
   哪些列没写及理由。
   digest 写明了某个事件把状态从一个值改成另一个值时，才写 `transitions`（`{"event": "<事件概念 id>", "from": …, "to": …}`）。
   `event`、`role` 概念不能写 `states`：它们的状态列只建属性和码值集，不写 `states`，也不用写 skip 行。
b. **规则 → 约束**：digest 每张表 Rules 里 `kind` 是 `filter`、`dedup`、`derive` 的每一条（记作 `<库.表>#rN`），三选一：
   - 在 `constraints` 文件写一条约束：`id` 用 `cons:<slug>`；`kind` 按含义选（去重 → `unique`，过滤 → `business_rule` 或
     `value_domain`，派生 → `derivation`）；`on` 写它约束的概念、属性或标识符；`expression` 用一句业务话写清规则；
     `strength` 写 `soft`（材料证明强制时才写 `hard`）；`rules: ["<库.表>#rN"]` 指回规则（同一条业务规则在几张表里出现，
     一条约束列出全部编号）；规则能写成单列比较时加 `predicate: {"column": "<列>", "op": "<= / = / in …>", "value": …}`。
     `column` 必须是 `rules` 里每一张表自己的列，列里存的就是规则判断的那个值：读的人会把它照抄成这张表的 WHERE。
     下面几种不写 `predicate`，条件写进 `expression`：列只在来源表里、本表没有带出来（加一句「来源表 <库.表> 的 <列> <条件>」）；
     几张表里列名不同；只管一部分行的（写明是哪部分行）。
     形状：`{"id": "cons:loan_latest_version", "kind": "unique", "on": "concept:loan", "expression": "同一借据号只保留最新一版。",
     "strength": "soft", "rules": ["demo_dwd.dwd_lending_loan_df#r2"], "status": "drafted", "source": "sql",
     "evidence": ["demo_dwd.dwd_lending_loan_df"]}`
   - 报表（第 10 条）的规则如果只管它的某几行，写进那几行的 `definition` 并在那里写 `rules: ["<库.表>#rN"]`；只管某个度量列的（乘系数、
     换算），写进那个 `measures` 条目的 `derivation` 和 `rules`；所有装同一个指标的列都有的过滤（例如实际数一律排除某类记录）是那个指标的口径，
     照上一条建约束，列进指标的 `constraints`；管整张报表的（例如全为 0 的行不出），写进报表的 `definition` 和 `rules`。
     只管几行、某一列或整张报表的都不建约束，也不列进指标的 `constraints`。换一张表算同一个业务对象仍然成立的规则，才照上一条建约束。
   - 或在 `/RUN/catalog_changes.md` 写一行 `<库.表>#rN skip: <理由>`（例如「只限定读哪个分区，不是业务约束」「技术性去重，
     不改变业务含义」）。照实写这条规则的理由，不要给一类规则套同一句；只决定关联右侧读哪些行的，就这么写。
   漏一条，S10g 的漏做检查就报 `unabsorbed_rule`。
c. **度量**：你建的每个 `category: measure` 属性，单位以 digest 为准（digest 的列后面方括号里写的就是表语义给的单位）：
   它所绑的列在 digest 里有单位的，照写 `unit`；所绑的列在 digest 里都没有单位的，**不写 `unit`**，只在 `notes` 写
   「待 owner 确认：单位」——不要按列注释、列名或常识暂填，猜的单位读出来和确认过的一样。每个度量属性都写 `additivity`
   （`additive` 可跨任意维度相加；`semi_additive` 不能跨时间相加，例如余额、快照计数；`non_additive` 不能相加，例如比率、单价）。digest 里表现类型像汇总表（Row 是「每 X 每天一行的汇总」、
   Rules 有聚合）或列的派生是 sum / count / avg 时，为每个这样的度量在 `metrics` 文件写一条指标：
   `{"id": "metric:<slug>", "name": "中文名", "on": "concept:<id>", "aggregation": "sum / count / count_distinct / avg / min / max / ratio / other",
   "measure": "attr:<id>", "definition": "一句话口径", "filter": "<口径里的过滤，没有就省略>", "constraints": ["cons:<id>", …],
   "time_window": "<按日 / 累计等>", "dimensions": ["attr:<id>" 或 "concept:<id>", …], "additivity": "…", "unit": "…",
   "status": "drafted", "source": "sql", "evidence": ["<库.表>.<列>"]}`。逐键这样定：
   - `on` 是表的一行所对应的概念（报表的列例外：是它所加总的那个业务对象，不是报表的一行）；`aggregation` 是**跨行**怎么汇总（加总、计数……）。列的派生里的 sum / count 是这张表在写入时
     已经做过的行内汇总（例如把一行之下的多条明细加成一个数），它说明这一列是度量，不决定 `aggregation`；可加的度量跨行一般是 `sum`。
     `additivity` 也按跨行判断。digest 在这一列下给了 `joined in through <规则> on <键>` 一行、且这些键没盖住表的行粒度
     （digest 的 Grain 有列不在键里）时，同键的每一行带的是同一个值：由写绑定的片段（T6）在那一列写 `repeats_over`，你在分组方案
     该表的说明里点名列和重复的粒度列；粒度没有全写成列、点不出名的，才在度量属性的 `notes` 写「在 <库.表> 里同 <键> 的多行带同一个值，
     按 <键> 每组取一行后再加」。以它为度量的指标，`dimensions` 里不放在那张表里比
     这些键细的维度；`additivity` 仍按上面的定义写，不为这个缘故改。这一行是线索：读 SQL 判断值其实不重复（例如被关联的一侧是
     明细侧、fan-out 是 `risk`）时，同样写进分组方案（粒度有依据的表绑定写 `repeats_over: []`，没有的不写），或在 `catalog_changes.md` 写
     `<属性 id> repeats skip: <理由>` 了结 S10g 的 `measure_repeats_within_grain`。其余情况（没有这一行，或键盖住了粒度）照旧读派生：派生是按哪些键汇总出来的（「按 <键>
     汇总 / 聚合 …」）、表的一行由哪些键决定（digest 的 Row 与 Grain）；汇总键比一行的键少时同样按上面写分组方案和
     `dimensions`。有这一行不等于不用读派生。
   - `measure`：`sum`、`avg`、`min`、`max` 必须写，指向 `on` 概念上的度量属性。这个属性**由你在这一步建好**（带 `additivity`，单位照上面写），
     片段再把列绑上去；不要留空等片段补。你建的属性，材料里有其他叫法的写 `synonyms`，与名称相同或相近的另一个度量说得出差别的写
     `contrasts`（`[{"with": "attr:…", "how": "一句话"}]`）；没有依据就不写，不要写自己想的近义词。只数实例个数的 `count` / `count_distinct` 不写 `measure`。
   - `dimensions`：业务会按什么拆开看这个数。`on` 自己的属性写 `attr:` id（例如发生时间、状态）；按另一个对象拆（例如按事件的
     参与者、按关系另一端的概念）写那个概念的 `concept:` id——它必须是 `on` 事件的参与者，或与 `on` 之间有一条关系，否则
     `catalog validate` 报 `metric_dimension`。不要为了能拆而把外部标识列建成 `on` 的属性。
   - `constraints`：本步写的约束里，限定「哪些实例计入」的（这张表的过滤、去重规则承接成的约束）列在这里；`filter` 用一句话
     重复口径。只限定这次运行读哪个分区、哪个批次日的规则说的是装载窗口，不是口径，不列（时间范围写进 `time_window`）。
     表由几条语句从不同来源写入、各自的过滤不同时，`filter` 按来源分开写（「来源 A：…；来源 B：…」）。没有就写 `[]`。
   - **变体**：同一个 `on`、同一个 `measure`、同一种 `aggregation` 写了几条指标的，先看是不是同一个口径。是，合成一条；不是（多一个过滤、
     换一个系数、去重方式不同），选范围最宽的那条当基础，其余每条写 `variant_of: {"metric": "metric:<基础>", "difference": "<一句话写差别>"}`。
     只是期间更短、成员更少的不是变体，不另建指标。漏写 S10g 报 `metrics_differ_unsaid`。
   - `unit`、`additivity` 与 `measure` 指向的属性一致：那个属性没有 `unit`（材料没给），指标也不写 `unit`；`count` 的单位写「个 / 次」一类。
d. **关系**：每条关系都有 `definition`（见上面第 4 条）。
e. **拉链表**：时间语义是 `zipper` 的表，在分组方案的「说明」里写出它的有效期开始列和结束列，片段会把它们绑成
   `time_role: valid_from` / `valid_to`。
f. **关系候选**（只在有 profile-digest 时）：直接关系候选、自关联候选每一条建成关系或写 `candidate skip` 行（见第 4 条）；
   属性族（码值字典同一分类绑到多张表的列）一族建**一个**属性，分组方案的「说明」里写明各表哪一列绑它；口径定义原文在写状态、
   指标时引用，`notes` 写「依据码值字典 <分类> 的口径定义」。S10g 的漏做检查按建好的目录重新分类，对没有去向的候选报
   `relation_candidate_unanswered`，对连接键没绑成同一标识的报 `join_key_unbound`。
g. **维表引用**：`digest.md` 有「Dimension tables the columns name」一节时，每一条都要有去向。它列的是两张以上的表在列注释里点名的同一张维表：
   这些列存的是同一类对象的编码。是业务对象的（产品、渠道、机构这类），照第 2 条「没有自己的表的对象」建概念和标识符，把列出的列写进
   `spellings`，在分组方案「说明」里点名让片段绑 `foreign_identifier`。绑之前先比各列的取值（`digest.json` 的 `observed_values`、列说明）：
   同名的列可能存着两套写法（`0017` 和 `17`，位数不同，或一边带前缀），直接相等关联不上——每套写法各建一个标识符，都写进这个概念的
   `identified_by`，`notes` 写明怎么互换；没有取值可比的，在 `notes` 写「取值没有核对」。不是的（通用的地区、币种编码），在 `/RUN/catalog_changes.md`
   写一行 `<维表> concept skip: <理由>`。同一行里 `also spelled` 的几个名字是注释的不同拼写。「本轮没有这张维表」不是不建的理由。
   没有去向的，S10g 报 `dimension_without_concept`。

**自检**（改到 0 error 为止）

```bash
. /RUN/env.sh && sl catalog validate "$RUN/catalog"; echo "exit=$?"
```

通过 = `exit=0` 且 `0 error(s)`。`drafted_ratio` 警告是正常的。`catalog validate` 的 warning 里有 `state_attribute_without_states`、
`measure_without_unit`、`relation_without_definition` 的，回到上面义务清单 a / c / d 补上（`measure_without_unit` 只报既没有
`unit`、`notes` 也没写「待 owner 确认：单位」的度量）。

**分组方案**：写 `/RUN/catalog_plan.md`，照下面的格式。每张表只进一组（码值来源表、报表不进组，列在各自的一节）；表格的每一行都写成 `| <库.表> | … |`（表名两边各一个空格），
编排者用它核对覆盖。小样只写一组；全部表都是报表时也留一节空的「## 组 main」，写明没有表；扩表时按概念分组，每组的表不超过十张左右。

```markdown
# 片段分组方案

起点目录：<catalog validate 计数行原样>

## 通用约定（各组都适用）

- 片段不新增概念、不改已有标识符；确实缺的写进 notes。
- <本轮特有的约定：哪些编号体系不能互相关联（写出两边各自的来源列）、哪个概念的属性只由哪一组新增、事件参与者怎么选 relation 等>

## 码值来源表（不进任何组，只写码值集的 lookup）

| 表 | 说明 |
| --- | --- |
| <库.表> | <它装哪几类码> |

## 报表（不进任何组，已登记在 reports/ 里）

| 表 | 为什么是报表 |
| --- | --- |
| <库.表> | <混着合计行 / 几种排法 / 只是维度组合> |

## 组 <组名>

本组概念：`concept:<id>`、…

| 表 | 概念 | 表现类型 | 粒度标识符 | 时间语义 |
| --- | --- | --- | --- | --- |
| <库.表> | concept:<id> | core | id:<a> + id:<b>（extra: <不是标识符的粒度列>） | snapshot |

说明：<本组特殊的列、码值、自关联、按来源分支的写法>

## 跨组属性

| 属性 id | 所属概念 | 引用它的组 | 列 |
| --- | --- | --- | --- |

## 已建在目录里的共用码值集

| 码值集 id | lookup.table | filter | 用到它的组 |
| --- | --- | --- | --- |
```

digest 写 `- Source table: …` 的表是源表（语料里没有任务写它）：同一概念已有被任务写的核心表时分成 `extension`（或按实际关系选别的类型），
没有时可以是 `core`；它的粒度不会是 `proven`。
表现类型只能是 `core` / `extension` / `dependent` / `event_detail` / `state_history` / `identifier_map` / `role_view` /
`summary` / `intermediate`；时间语义只能是 `snapshot` / `incremental` / `zipper` / `unknown`，按 digest 的 Time 一行定。
组名用小写英文、数字、`_`、`-`。

**返工**：无

（返工时以上面贴的这次报错为准；改完重跑 `catalog validate`，以**最新一次**输出为准——文件改过之后，同一个问题的报错文字
可能变，例如「'participants' is a required property」改完一半后会变成「[] should be non-empty」。）

**回复**（中文，只写这些行）

```text
新增：域 <n>、概念 <n>（entity <n> / event <n> / role <n>）、标识符 <n>、新拼写 <n>、关系 <n>、跨组属性 <n>、共用码值集 <n>
catalog validate：exit=<n>；<计数行原样>
分组：组名 → 表数（逐组一行）
码值来源表：…（没有写「无」）
报表：<n> 张；逐张一行：<库.表> → 视角 <n>、度量列 <n>（有指标 <n>、unmapped <n>）（没有写「无」）
没把握、需要 owner 判断的：…（没有写「无」）
增量模式改动：<n> 处（标识符 <n> / 概念 <n> / 属性 <n>）；新建模式写「不适用」
建议：catalog_changes.md 里 suggest 行 <n> 条（需要编排者处理；没有写 0）
Answered：digest 里 <n> 条，用到 <n> 条（逐条：<库.表> qN → <条目 id>；没用到的写理由；没有写「无」）
义务清单：a 状态属性 <n>（按 3 建在别的对象上 <n>：逐个写 <列> → <属性 id>）、写了 states <n>；b 规则（filter / dedup / derive）共 <n> 条 = 约束承接 <n> + 报表承接 <n> + skip <n>；c 度量 <n>（有 unit <n>、材料没给单位写了待确认 <n>、有 additivity <n>）、指标 <n>（有 measure <n>、有 dimensions <n>、有 constraints <n>、写了 variant_of <n>）；d 关系 <n>（有 definition <n>）；e 拉链表 <n>；f 关系候选 <n> = 建关系 <n> + candidate skip <n>、属性族 <n>（没有 profile-digest 写「不适用」）
工具 / 文档问题：每条一句（没有写「无」）
```
