你负责目录片段的一个组：`main`。只处理这个组的概念和分给它的表。独立完成，不许派子代理。

**已知**

- 模式：返工
- 每条 Bash 命令都以 `. /RUN/env.sh && ` 开头。
- 读长文件：任何文件（包括提示词）一次读不完、或 Bash 输出被截断时，先 `grep -n '^#' <文件>` 列出小节，再按行号分段读完（Read 的 offset / limit，或 `sed -n '起,止p'`），不要跳过任何小节。
- 写入被拦截：Write 工具写 `/RUN` 下的文件被钩子拦截时，先写到本模板写明的 `/SCRATCH` 路径，再用 Bash 的 `cp` 拷到目标路径——这一步已获调用方授权。`cp` 也被拒绝就不要再试，在回复里写「文件在 <SCRATCH 路径>，未拷贝」，调用方会代为拷贝。

**只读这些**

1. 片段提示词 `/SKILL/references/catalog-fragment-prompt.md`：完整照做。里面的占位这样换：
   `<group>` = `main`，`<catalog-dir>` = `/RUN/catalog`，`<digest-dir>` = `/RUN/digest`，`<docs-dir>` = `/RUN/docs`，
   `<packets-dir>` = `/RUN/packets`，`<fragments-dir>` = `/RUN/fragments`，`<scratch-dir>` = `/SCRATCH`。
   它点名的格式文档只读那三节，示例只看形状。
2. 分配：`/RUN/catalog_plan.md` 的「通用约定」「码值来源表」「报表」「组 main」「跨组属性」「已建在目录里的共用码值集」六节。
3. 目录里已有的码值集、属性直接引用，不要用同一个 id 写不同的内容。
   **义务清单**（逐条做，回复里报数）：
   - 你新建的每个 `category: measure` 属性都写 `additivity`（`additive` / `semi_additive` / `non_additive`，含义同 T5）。
     digest 在所绑列下给了 `joined in through <规则> on <键>`、键没盖住表的行粒度（Grain）时，在这一列的绑定写 `repeats_over`
     （粒度里不在键里的那些列）；粒度没有全写成列、点不出名的，才在属性 `notes` 写「在 <库.表> 里同 <键> 的多行带同一个值，按 <键> 每组取一行后再加」。
     `additivity` 不为这个缘故改；读 SQL 判断不重复的写 `repeats_over: []`（只在粒度有依据的表：digest 的 Grain 写 `proven`，或材料包实测粒度列唯一），点不了的在回复里说明理由，由编排者写 `<属性 id> repeats skip: <理由>`。
     分组方案点了名的重复列照写。
   - 属性的 `synonyms`、度量的 `contrasts`：照片段提示词「别名、区别、重复」一条，有依据才写；回复里报三项各写了几处。
     单位以 digest 为准：它所绑的列在 digest 里有单位的照写 `unit`；都没有的**不写 `unit`**，只在 `notes` 写「待 owner 确认：单位」，
     不要按列注释、列名或常识暂填。
   - 状态列（`category: state`）有码值的：T5 已经按「说的是谁的状态」建好了属性，在哪个概念上就绑哪个，不要换地方。在本表概念上的绑
     `attribute`（事件表自己的状态列在那个 `event` 概念上）；在同表外部标识列所指的概念上的绑 `foreign_attribute`，`via` 写那个标识列，
     码值集写在这一列绑定的 `code_sets` 上（属性已有 `code_set` 的不用写）。目录里没有的，照 T5 的办法判断：说的是这一行自己，或材料
     写明存的是这一行发生那一刻的值（「申请时」「变更前」一类），在本表概念上建；说的是外部标识列所指的对象、材料又没写明是那一刻的值，
     那个概念归本组就在它上面建、绑 `foreign_attribute`，归别组就先绑成本表概念的属性，列进回复「需要编排者合并后改成
     foreign_attribute 的列」。只有 `entity` 概念才有 `states`：状态属性所在的 entity（不一定是本表的概念）在目录里没有 `states` 时，在回复的「需要编排者处理」里列出「<概念> 缺 <属性> 的 states」（不写进 `notes`，
     `notes` 只留给 owner 的问题）——片段不能改概念，`states` 由 T5 返工补。`event`、`role` 概念的状态属性不报缺 `states`。
   - 本表概念**自己的**标识列（分组方案或目录里它是本概念的标识符）绑 `identifier`，哪怕分组方案写错成 `foreign_identifier`；
     在回复「需要编排者处理」里写明你改了哪一列。
   - 分给本组的拉链表（分组方案时间语义写 `zipper`）：有效期开始列、结束列的绑定加 `time_role: valid_from` / `valid_to`，列名取自
     分组方案的说明或 digest 的 Time 一节；两处都没写就读那张表的文档，不要按常见列名猜；
     任何表的分区列绑定加 `time_role: partition`；事件表里事件发生时间列的绑定加 `time_role: event_time`。
   - digest 里这张表有「Inner snapshot」一行的，表现写 `inner_snapshot`，列和 `copies` 原样抄；没有这一行就不写。
   - 分组方案或 owner 决定与本清单不一致时，以 owner 决定为准；`foreign_attribute` 的 `via` 必须是本表已绑 `foreign_identifier` 的列，
     找不到这样的列，就把编码列绑 `foreign_identifier`、名称列按普通属性绑，并在回复「需要编排者处理」里写明。
   - 列名以 `_cd`、`_id`、`_no`、`_code` 结尾、指向另一个概念（有那个概念的标识符）的列绑成 `foreign_identifier`，不要绑成普通属性；
     只是本表自己的编码值的，属性带上 `code_set`。分组方案写明「所指的对象没有概念」的，照方案绑本表概念的 `attribute` 或那个概念的 `foreign_attribute`，不要为它建标识符。
   - 分给本组的表里，digest 写 `- Source table: …` 的是源表（语料里没有任务写它）：表现 `evidence` 写表名或读它的任务名；同一概念已有被任务写的核心表时它是 `extension`（或按实际关系选别的类型），没有时可以是 `core`；`grain.source` 只写 `declared` 或 `inferred`，不写 `proven`。
   - 分给本组的表里，表语义的粒度来源是 `observed`（digest 的 Grain 行写 `observed in <分区> on <日期> (query <查询>, …): no duplicate by (…) -- not a definition`）的表，粒度是平台查询在那几个分区里数出来的，不是定义：表现的 `grain.source` 写 `inferred`，不写 `declared`，也不写 `proven`（目录格式没有「观测」这种来源）；在这个表现自己的 `notes`（字符串）里写「观测（查询 <查询>，分区 <分区>，<日期> 执行）：按 (<列>) 无重复」（数到重复的写「有重复」），只说这些分区。这一句写在表现上，不进片段顶层的 `notes` 列表。
   - 有 `/RUN/digest/profile-digest.md` 时（运行给了平台表详情），分给本组的表按它的码值几节做：
     「可建码值集的列」是平台看到了全部取值的列：它是状态、类型、标志一类时建码值集（或复用已有的），`values` 照实测取值写，
     含义取字典给的（`notes` 写「含义来自码值字典 <分类>」）；字典没有的，先判断这一列的值是什么，把依据写进码值集的 `notes`：
     值是要翻译的码（`1`、`Y`、`PEN`），或虽是文字、光看字面说不清划到哪条线的（「特殊」「预估外」）：写 `"unconfirmed": true`、含义写「含义未知（只在实测里出现）」，材料说明了含义的照写、不标；
     值本身就是名称，看字面就知道指什么（部门名、行业名、分类名）：码值集写 `"value_kind": "label"`，不标 `unconfirmed`，不提问；`meaning` 有材料说明的照写，没有的写 `""`；
     这些名称是目录里某个概念的一个个实例时，再写 `"members_of": "concept:…"`；一个集里只有个别值不一样时，在那个值上写 `kind`：
     「合计」「小计」写 `"kind": "code"`、含义写它合计了什么；`0`、`#N/A` 这类不像这一列该有的值写 `"kind": "code"`、`"unconfirmed": true`、含义写「待确认：疑似脏值」；
     值是人随手填的、列不完的（带日期、人名或备注，新值不断出现）：不建码值集，在属性上写 `"free_text": true`；
     规范值和备注混在一列的也这样写，看得出的规范值列进属性的 `definition`；
     只是几个类别各有几种写法的（大小写不同、带不带「类」字）仍建码值集，每种写法一个值，除最完整的那种写法外，都写 `"kind": "code"`、`"unconfirmed": true`、含义写「疑似同「<最完整的写法>」」；
     两列的值大半相同（较小那一套的多数值也在另一套里；`Y`/`N`、`0`/`1` 这类标志不算，一列是另一列上级的也不算）时，材料说明两列出自同一来源列或同一本字典，才共用一个码值集；
     其余的（一列分得更细、编码写法不同、说不准的）各建各的，在 `notes` 写「待 owner 确认：<列> 与 <列> 是否同一套」；
     「实测有、码值集没有的值」：同样作为 `unconfirmed` 值加进码值集（码值集是别组或目录里已有的，在回复「需要编排者处理」里列出）；
     「可能一格多码」的列不要当一格一码的码值集绑，`notes` 写「待 owner 确认：<列> 可能一格多码（分隔符 <字符>）」；
     「绑定缺口」点名的列核对绑定：它其实是标识或外部标识就照绑。实测的行数、占比不写进目录（它们在证据块里）。
4. 片段的 `notes` 每条都以「待 owner 确认：」开头（例如「待 owner 确认：remark 是否有业务属性」）；不要自己写「owner 确认」。
   目录里已标 `source: owner` 的条目是 owner 的决定，照它绑定，不要再提问。

**不许读**：任何题集或判分文件；任何别的运行目录；别的组的片段。不改 `/RUN/catalog/`。

**逐条判断，不批量生成**：每条绑定、每个属性都由你对着 digest 判断后写出。不要写程序批量生成片段（例如同名列自动绑到一个属性、
定义抄某一张表的列说明、按列名里的词填可加性）。表多由编排者按分组方案拆成多次 T6，不要合成一个脚本跑。

**写到哪里**：只写 `/RUN/fragments/main.json`。Write 被拦截时先写 `/SCRATCH/main/main.json` 再 `cp`。
临时文件只放 `/SCRATCH/main/`。

**自检**（退出码 0 才算写完）

```bash
. /RUN/env.sh && rm -rf "$SCRATCH/check-main" && sl catalog merge "$RUN/catalog" "$RUN/fragments/main.json" --out "$SCRATCH/check-main"; echo "exit=$?"
```

每次重跑都先删掉自检目录（目录非空时退出 2）。`Coverage:` 下每张分给本组的表都要有表现（码值来源表和报表本来就不分给组）。分给你的表其实是报表（一列里混着成员和合计、几种排法，或一行只是
维度组合，没有概念承载得了）时，不要造概念或硬绑，在回复「需要编排者处理」里写明，由 T5 登记。

**返工模式**：只改下面这些问题涉及的条目，别的不动：

```text
一行报错原文
```

**回复**（中文，只写这些行）

```text
组：main
自检：exit=<n>；Merged 行原样
属性 <n>、码值集 <n>、表现 <n>、绑定 <n>（identifier <n> / foreign_identifier <n> / attribute <n> / foreign_attribute <n> / technical <n> / unmapped <n>）
别名 <n> 个属性、区别 <n> 条、repeats_over <n> 列（其中空列表 <n>）
义务清单：度量属性 <n>（有 unit <n>、材料没给单位写了待确认 <n>、有 additivity <n>）；带 time_role 的绑定 <n>（valid_from <n> / valid_to <n> / partition <n> / event_time <n>）；缺 states、列进「需要编排者处理」的状态属性 <n>
unmapped 列及原因：…（没有写「无」）
notes 原文：…（没有写「无」）
需要编排者合并后改成 foreign_attribute 的列：…（没有写「无」）
工具 / 提示词问题：每条一句（没有写「无」）
```
