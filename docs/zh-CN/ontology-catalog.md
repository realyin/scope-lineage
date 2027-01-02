[English](../en/ontology-catalog.md) | 中文

# 本体目录（`catalog-yaml/1`）与 `ontology-json/3`

本体目录是一个由人维护的文件夹，里面是 YAML（或 JSON）文件。它**先**说清业务世界里有什么，
**再**说由哪些表承载：业务域，实体、事件与角色，它们的标识符、属性与状态，它们之间的关系与约束，
人们对它们的叫法——然后在单独的映射层里写明哪张表表现哪个概念、每一列绑定到什么。

**目录是本体新的、概念先行的唯一事实来源。**生成器（血缘、表卡、LLM）可以对它提出变更，但不拥有它。
`scope-lineage catalog validate` 校验目录，`scope-lineage catalog build` 把它规范化成一份给机器读的
`ontology-json/3` 文档（可同时带上血缘语料与表卡显示的证据），`scope-lineage catalog render` 把这份
文档写成每个概念一页，`scope-lineage catalog query` 从中回答一个问题；`catalog digest` 与
`catalog merge` 帮助从表语义起草目录（见[起草](#起草catalog-digest-与-catalog-merge)）。

> **过渡期。**从表语义起草的这份目录才是业务本体。现有的 [`scope-lineage ontology`](ontology-doc.md)
> 命令从血缘语料自下而上按共用键词根折出 `ontology-json/2` **键折叠候选**，只是结构扫描与起草证据，
> 不是业务本体；它**再保留一个版本**，行为不变。目录不读它，它也不读目录。血缘与表卡证据
> 用 `catalog build --lineage/--tables` 挂到目录上；值词典暂不读取。

一份完整的虚构目录——一家虚构的消费信贷公司——放在
[`examples/catalog-demo/`](../../examples/catalog-demo/)；下面每个例子都取自它。

## 布局

```text
catalog/
  catalog.yaml          # 清单：doc_format、name、description（必需）
  domains.yaml          # domains: [...]
  identifiers.yaml      # identifiers: [...]
  code_sets.yaml        # code_sets: [...]
  concepts/*.yaml       # concepts: [...]   实体、事件、角色；通常每个域一个文件
  relations.yaml        # relations: [...]
  constraints.yaml      # constraints: [...]
  metrics.yaml          # metrics: [...]
  terms.yaml            # terms: [...]
  mapping/*.yaml        # representations: [...]   通常每个域一个文件
  reports/*.yaml        # reports: [...]   行里混着明细、合计和专算行的汇总表
  observations.json     # observations: [...]   只由 `catalog probes record` 写入
```

- 任一文件都可以是 `.yaml`、`.yml` 或 `.json`，可以混用。读 YAML 需要可选依赖 PyYAML：
  `pip install 'scope-lineage[catalog]'`。全部用 JSON 写的目录不需要额外依赖。
- 只有 `catalog.yaml`（或 `catalog.yml` / `catalog.json`）是必需的。缺失的文件视为空列表。
  同类文件按路径顺序拼接；对象写在哪个文件里不影响构建结果。
- 布局里没有的文件（拼错的 `domain.yaml`、`concepts/` 里的一份笔记）会报 `unknown_file`
  警告，而不是悄悄跳过。

```yaml
doc_format: catalog-yaml/1
name: demo-lending
description: A fictional consumer-lending shop.
```

## 通用字段

每个对象除了自己的字段，还带这些字段。

| 字段 | 取值 | 默认 | 含义 |
| --- | --- | --- | --- |
| `id` | `<前缀>:<slug>`；小写字母、数字、`_` 和 `.` | —（必填；术语与表现没有 id） | 全局唯一；前缀必须与对象类型一致 |
| `status` | `drafted` / `confirmed` / `deprecated` | `drafted` | 只有 `confirmed` 经过 owner 确认 |
| `source` | `owner` / `comment` / `task` / `sql` / `llm` / `mixed` | 无 | 这条陈述从哪里来 |
| `evidence` | 字符串列表：表、`表.列`、血缘 id、任务名 | `[]` | 评审可以顺着查的指针 |
| `notes` | 文字 | — | 自由备注 |

属性若不自己写 `status` 与 `source`，就继承所属概念的；绑定继承所属表现的。

废弃的概念、属性、指标可以写 `replaced_by`：该改用的同类对象的 id。没废弃的对象不能写，也不能绕成一圈（`replaced_by`）。
检索不再把废弃的对象当候选；按 id 仍能查到，并指向替代它的那个（一路指到最后一个）。

## 元素

### 业务域

一组相关概念的业务范围。`id: domain:<slug>`、`name`、`description`。

```yaml
domains:
  - id: domain:lending
    name: 贷款
    description: Loans from disbursement to settlement.
    status: confirmed
    source: owner
```

### 标识符

在**某个范围内**唯一识别一个实体或事件的业务编号。

| 字段 | 必填 | 含义 |
| --- | --- | --- |
| `id` | 是 | `id:<slug>` |
| `name` | 是 | 业务名称 |
| `identifies` | 是 | 它识别的实体或事件 |
| `scope` | 是 | `global`，或 `{per?: [<概念 id>, ...], by?: [{column, table?}]}`（至少写一个）：`per` 是只在这些概念的每个组合内唯一；`by` 是只在这些物理列（来源系统、环境这类不是业务概念的判别列，形状同 `spellings`）的每个取值内唯一 |
| `arises_when` | 否 | 标识符在什么条件下产生：文字，或 `{condition, state: <概念 id>#<状态值>}` |
| `spellings` | 否 | 物理拼写：`[{column, table?, codes_unconfirmed?}]`；不写 `table` 表示"这个列名，出现在哪里都算"；`codes_unconfirmed: true` 表示暂时算作这个标识，但是否和别的列用同一套编码还没人确认 |
| `maps_to` | 否 | 与其他标识符的对应：`[{identifier, cardinality, via?: [表]}]`，基数为 `one_to_one` / `one_to_many` / `many_to_one` / `many_to_many` |
| `format` | 否 | 取值长什么样 |

```yaml
identifiers:
  - id: id:verified_customer_no
    name: 认证客户号
    identifies: concept:customer
    scope: global
    arises_when:
      condition: assigned when the customer passes identity verification
      state: concept:customer#verified
    spellings:
      - column: verified_customer_no
  - id: id:app_account_id
    name: 应用账户号
    identifies: concept:app_account
    scope:
      per: [concept:channel]
```

### 码值集

有限取值及其业务含义，可被多个属性共用。`id: code:<slug>`、`name`、
`values: [{value, meaning, key?, retired?, unconfirmed?}]`、`definition?`。取值是文字或整数；`0` 与 `"0"`
是同一个码。`key`（文字或整数）是内联字典给这个码配的代理键：列存代理键（`holds: [key]`）时，目录靠它翻译，
不再报 `binding_key_without_key_column`；页面与查询写成「值=含义（代理键 k）」。数据里见到、含义还没人确认的值写 `unconfirmed: true`，或让 `meaning` 留空、以「待确认」
开头（其后是目录的猜测）；页面与查询把它写成「值（含义待确认：猜测）」，`governance.md` 列出含这类值的码值集。

```yaml
code_sets:
  - id: code:loan_status
    name: 借据状态
    values:
      - {value: "1", meaning: normal}
      - {value: "2", meaning: overdue}
      - {value: "3", meaning: settled, retired: false}
      - {value: "9", meaning: 待确认，疑似核销}
      - {value: "0", meaning: "", unconfirmed: true}
```

`value_kind?` 说这些值是什么：`code`（不写时就是它）代表某个含义，含义要有人说清；`label` 本身就是名称，
`meaning` 可以留空，留空也不算待确认。集里个别值不一样时，在那个值上写 `kind`。`label` 的名称是某个概念的一个个实例时，
用 `members_of` 写那个概念。人随手填写的文字列（同一件事几种写法）不建码值集，在属性上写 `free_text: true`。

```yaml
code_sets:
  - id: code:branch_name
    name: 网点名称
    value_kind: label
    members_of: concept:branch
    values:
      - {value: 城东网点, meaning: ""}
      - {value: 城西网点, meaning: 原名河西网点}
```

值存在一张码值表（字典表）里、目录不逐个列出时，写 `lookup` 指明去哪里查——一个码值集一个来源。
这时 `values` 可以是 `[]`，不报 `empty_code_set`：

| 字段 | 必填 | 含义 |
| --- | --- | --- |
| `table` | 是 | `库.表`；不分大小写，`build` 一律写成小写 |
| `code_column` | 是 | 码所在的列：被翻译的列里存的就是它 |
| `meaning_columns` | 是 | `[{column, lang?}]`：含义所在的列，可按语言列多个 |
| `key_column` | 否 | 码值表的代理键列：事实表存的可能是它而不是码 |
| `filter` | 否 | `{列: 字面量}`：一张码值表装着多个码值集时，挑出本码值集那些行的常量等值条件 |
| `valid_from` / `valid_to` | 否，须成对 | 每行有效期的起止列 |

```yaml
code_sets:
  - id: code:waiver_reason
    name: 豁免原因
    values: []
    lookup:
      table: demo_dim.dim_code_dict
      code_column: code_val
      meaning_columns: [{column: code_desc, lang: zh}, {column: code_desc_en, lang: en}]
      key_column: dict_key
      filter: {code_type: WaiverReason}
      valid_from: valid_begin
      valid_to: valid_end
```

`lookup` 只表达「按码等值去查一张表」。码侧表达式（先 `substr(...)` 再查）、经映射表的两步翻译（先把码换成
另一张表的码，再查码值表）不在范围内：写进绑定的 `derivation` 文字。

`lookup` 只指**物理码表**（`库.表`）。字典若定义在 SQL 里（`VALUES` CTE、`CASE` 映射、字面量列表），它不是一张表：
把码写成码值集的 `values`，`evidence` 写生产它的任务名；不要给 CTE 起个名字当 `lookup.table`。
指向不存在的表会让 `catalog query table` 为一张不存在的表给出答案。

### 概念：实体、事件、角色

`id: concept:<slug>`、`kind`、`name`、`definition`、`domain`、`synonyms?`、`attributes`，
再加上各类型自己的字段：

| 类型 | 是什么 | 类型专属字段 |
| --- | --- | --- |
| `entity` | 独立存在、有稳定身份、能被反复引用的事物 | `identifiers`（列表）、`primary_identifier`（其中之一）、`states?` |
| `event` | 在某时点发生、有参与者、发生后不改（只能被冲正类事件抵消）的事 | `identifiers?`、`occurred_at`（它自己的一个属性）、`participants: [{role_name, concept, cardinality: one/many}]` |
| `role` | 实体在某业务上下文里的身份，不改变实体本身 | `player`（一个实体）、`context`（一个业务域）、`condition`（文字） |

缺 `definition` 允许但会警告。`role_name` 是 slug（`[a-z0-9_]+`），因为它会成为 id 的一部分
（见构建一节）。

```yaml
concepts:
  - id: concept:repayment
    kind: event
    name: 还款
    definition: A customer pays money back against one or more loans.
    domain: domain:lending
    identifiers: [id:repayment_txn_no]
    occurred_at: attr:repayment.repaid_at
    participants:
      - {role_name: payer, concept: concept:customer, cardinality: one}
      - {role_name: loan, concept: concept:loan, cardinality: many}
    attributes:
      - id: attr:repayment.repaid_at
        name: 还款时间
        definition: When the payment was received.
        category: time
        type: timestamp
  - id: concept:borrower
    kind: role
    name: 借款人
    domain: domain:lending
    player: concept:customer
    context: domain:lending
    condition: holds at least one loan whose status is not settled
```

### 属性

概念的一项业务特征，写在概念内部。`id: attr:<概念 slug>.<slug>`（概念 slug 必须是所属概念的）、
`name`、`definition`、`category`（`descriptive` / `state` / `measure` / `time`）、`type`、`unit?`、
`code_set?`、`free_text?`（`true`：人随手填写，不能和 `code_set` 同写）、`derivation?`（文字口径）、`additivity?`（`additive` 任何维度都可相加 /
`semi_additive` 部分维度可加、跨时间不可加，如余额 / `non_additive` 不可加，如比率）、`synonyms?`、`contrasts?`。

后两个字段帮读者在业务定义还没定时选对属性，只写材料支持的，没有依据就不写：

- `synonyms`：这个属性的其他叫法，文字列表，形状与概念的 `synonyms` 相同。只写材料里确实这样叫它的名字（某张表的列注释、字典、
  业务方的原话）；不能与自己的 `name` 相同或互相重复（忽略大小写、全半角）。口径、时点或范围不同的是另一个量，不是别名。
- `contrasts`：与容易混淆的度量有什么区别，`[{with: attr:…, how: 一句话}]`。只用在度量之间；`with` 是另一个已有的度量属性，每个只写一条。
  写在一边就够，取数包在两边都显示；两边都写了，`validate` 提醒 `contrast_told_twice`，把两句并排印出来。`how` 写数的是什么不同（含不含某项、何时的值、谁的钱），不写「在不同的表里」。

它们没有单独的状态：属性自己的 `status` 是 `drafted` 时就是未经确认，读者看到的文本会这样标。

```yaml
      - id: attr:loan.principal
        name: 本金
        definition: 借出的钱。
        category: measure
        type: decimal(18,2)
        additivity: additive
        synonyms: [借款金额]
        contrasts:
          - {with: attr:loan.overdue_penalty, how: 只算借出的钱，不含逾期后另收的罚息}
```

属性的码值集是它自己的 `code_set`；没有时，是绑定它的各列（`attribute` / `foreign_attribute`）的 `code_sets`，
按出现顺序去重。所有「这个属性的码」的读者都用这一条规则：A4「码值」格、`catalog query attribute`、缺码值缺口、
`code_sets.md` 在码值集下列出的属性。属性写了 `code_set` 就只是那一个，不把列上别的码值集并进来。

### 状态

实体在生命周期中的阶段，由事件推动迁移。写在实体的 `states` 下：承载状态的 `attribute`
（实体自己的属性之一）、`values`，以及 `transitions`——每条是一个 `event` 把实体从 `from`
迁到 `to`。

状态属性建在它说的那个对象上，不一定是那张表的概念。借据表里客户编号旁边的「客户状态」是客户的属性，这一列绑
`foreign_attribute`，从客户出发才查得到它。这一行自己的状态留在本表概念上，例如一次还款成功还是失败，属于还款事件。材料写明存的是
这一行发生那一刻的值、之后不再变的（「申请时客户等级」），是这一行的事实，也留在本表概念上，名称里写出时点。

每个状态值的 `name` 写它的含义；码本身就是看得懂的名称时照抄码；含义还没人知道的写「<码>（含义待确认）」，不要猜。

```yaml
    states:
      attribute: attr:loan.loan_status
      values:
        - {value: normal, name: 正常}
        - {value: overdue, name: 逾期}
        - {value: settled, name: 结清}
      transitions:
        - {event: concept:repayment, from: overdue, to: normal}
        - {event: concept:fee_waiver, from: overdue, to: settled}
```

### 关系

两个概念之间的业务联系。`id: rel:<slug>`、`kind`、`from`、`to`、`name`（动词）、`inverse_name?`、
`cardinality: {from, to}`，每端取 `"1"`、`"0..1"`、`"0..*"`、`"1..*"` 之一（YAML 里请给 `"1"`
加引号；不加引号的 `1` 也接受）、`definition?`。

| 种类 | 含义 | 例子 |
| --- | --- | --- |
| `association` | 两个独立概念由一个动词联系 | 借款人 欠 借据 |
| `composition` | 一方从属于另一方，离开它不存在 | 客户 拥有 应用账户 |
| `participation` | 实体或角色参与事件 | 由事件的参与者自动派生——不必手写 |
| `generalization` | 一方是另一方的一种 | 分期借据 是一种 借据 |
| `derivation` | 一方由另一方派生（指标，二期） | — |

每端的基数表示"对另一端的一个实例，这一端有多少个"：
`customer holds app_account {from: "1", to: "0..*"}` 即一个账户属于一个客户，一个客户可有任意多个账户。
读法：先问「对一个 to，有几个 from」写进 `from`，再问「对一个 from，有几个 to」写进 `to`。账户表带着客户号（外部标识），每个账户只有一个客户，所以客户端是 `"1"`、账户端是 `"0..*"`；写反时 `catalog validate` 警告 `relation_cardinality_reversed`。

`name` 与 `inverse_name` 只写动词短语，不带另一端的概念：页面把关系读成「<name> <另一端概念名>」（概念页概览的
「拥有的 / 关联的」），附录里读成「<起点> <name> <终点>」；从终点一侧读时用 `inverse_name` 和起点的名称。
自关联（`from` 与 `to` 是同一个概念）从本概念读既是起点也是终点：有 `inverse_name` 时两个方向都给出，概览读成
「<name> / <inverse_name> <概念名>」，附录与 `catalog query related` 读成「<概念名> <name> <概念名> / <概念名> <inverse_name> <概念名>」；
没有 `inverse_name` 的自关联只读 `name` 一个方向。
借款人→借据写 `name: 持有`、`inverse_name: 持有人为`，读出「持有 借据」「持有人为 借款人」；写成
`name: 持有借据` 就会读出「持有借据 借据」。

### 约束

必须成立的条件。`id: cons:<slug>`、`kind`（`unique` / `cardinality` / `mandatory` /
`value_domain` / `referential` / `temporal` / `state_transition` / `derivation` /
`business_rule`）、`on`（概念、属性、关系或标识符）、`expression`（文字）、`strength`（`hard` / `soft`）。
可选：`rules`——这条约束承接的表语义规则，每条写 `<库.表>#<规则 id>`（如 `demo_dwd.t#r2`；digest 列出每张表的规则）；
`predicate`——把条件写成单列判断 `{column, op, value}`，`op` 取 `=` `!=` `<` `<=` `>` `>=` `in` `not_in`
`is_null` `not_null` `like`（`in` / `not_in` 的 `value` 是列表，`is_null` / `not_null` 不写 `value`）。
`column` 是 `rules` 里每一张表自己的列，照抄成那张表的 WHERE 就能用。条件用的是来源表的列、本表没有带出来，几张表里列名不同，
或只管一部分行时，不写 `predicate`，在 `expression` 里写清是哪张表的哪一列、管哪些行。

```yaml
constraints:
  - id: cons:loan_no_unique
    kind: unique
    on: id:loan_no
    expression: no two loans share a loan_no, whatever the channel
    strength: hard
  - id: cons:principal_positive
    kind: value_domain
    on: attr:loan.principal
    expression: principal > 0
    strength: hard
    rules: [demo_dwd.dwd_lending_loan_df#r1]
    predicate: {column: principal_amt, op: ">", value: 0}
```

### 指标

业务从某个概念上读出的一个数。`id: metric:<slug>`、`name`、`on`（被计数或汇总的概念）、`aggregation`
（`sum` / `count` / `count_distinct` / `avg` / `min` / `max` / `ratio` / `other`）。可选：`definition`、
`measure`（被汇总的属性）、`filter`（哪些实例计入，文字）、`constraints`（限定口径的 `cons:` id）、
`time_window`（文字）、`dimensions`（可下钻的维度：`on` 的属性，或与 `on` 相连的概念——事件的参与者、
关系的另一端）、`additivity`（同属性）、`unit`、`variant_of` 与通用字段。
`on` 必须是概念，`measure` 必须是属性，每个维度必须是属性或与 `on` 相连的概念，每个约束必须存在（`metric_on`、`metric_measure`、
`metric_dimension`、`metric_constraint`）。用作 `measure` 或维度的属性必须属于 `on` 或与 `on` 相连的概念；相连的角色连同它的
扮演者一起算，因为角色的表把扮演者的属性当作自己的来绑定。

同一个数有几种口径时，每种一条指标：公式、过滤或系数与基础指标不同的，写 `variant_of: {metric, difference}`，`difference` 用一句话写差别。
`metric` 必须是另一条指标，顺着找不能绕成一圈（`metric_variant`）。`context` 在变体下写出和基础指标的差别，在基础指标下列出它的变体。

```yaml
metrics:
  - id: metric:principal_outstanding
    name: 在贷本金
    on: concept:loan
    measure: attr:loan.principal
    aggregation: sum
    filter: loans not settled
    dimensions: [attr:loan.loan_status, concept:borrower]
    additivity: semi_additive
    unit: CNY
  - id: metric:principal_overdue
    name: 逾期本金
    on: concept:loan
    measure: attr:loan.principal
    aggregation: sum
    variant_of: {metric: metric:principal_outstanding, difference: only loans past due}
    additivity: semi_additive
    unit: CNY
```

### 术语

人们用的一个说法及其指向。`term`、`refers_to`（任一 id）、`preferred`。术语没有 id。

```yaml
terms:
  - {term: 借据, refers_to: concept:loan, preferred: true}
  - {term: 对客借据, refers_to: concept:loan, preferred: false}
```

### 表现与绑定

映射层，写在 `mapping/` 下的文件里（`.yaml` 或 `.json`）：哪张表以什么身份承载哪个概念，每一列是什么。表现以 `table`
（`库.表`）为键，每张表只能有一个表现。

| 字段 | 必填 | 含义 |
| --- | --- | --- |
| `table` | 是 | `库.表`；不分大小写，`build` 一律写成小写 |
| `concept` | 是 | 它表现的概念 |
| `kind` | 是 | `core` / `extension`（与核心 1:1）/ `dependent` / `event_detail` / `state_history` / `identifier_map` / `role_view` / `summary` / `intermediate` |
| `grain` | 是 | `{identifiers: [id], extra: [文字], source: declared/inferred/proven}` |
| `time` | 是 | `snapshot` / `incremental` / `zipper` / `unknown` |
| `inner_snapshot` | 否 | 一个分区里又有多份快照时：`{column, copies: many/unknown/one}`（见下） |
| `scope` | 否 | 表里收哪些记录，文字；`render` 按关键词把每行归入过滤类别（见 `scopes.md`） |
| `refresh` | 否 | 更新频率 |
| `table_status` | 是 | `active` / `deprecated` |
| `replaced_by` | 否 | 废弃表的替代表 |
| `bindings` | 是 | `[{column, to, ref?, via?, relation?, derivation?, time_role?, repeats_over?, code_map?, code_sets?, code_sets_by?, holds?, lang?}]` |

源表（只被读、语料里没有任务写它；表语义 `kind: source`，digest 写 `Source table`）也可以有表现：同一概念已有被任务写的核心表时
它是 `extension` 或别的类型，没有时可以是 `core`；`grain.source` 只能是 `declared` / `inferred`；`evidence` 写表名或读它的任务。

可选的 `inner_snapshot`（`{column, copies}`）用在一个物理分区里又叠了多份快照的表：例如一个 `dt` 分区里，每个 `week_date`
各有一份全部记录，只限定 `dt` 求和会把各份加在一起。`column` 是区分各份的列，`copies` 写有几份：

- `many`：确定有多份，加总前要限定这一列的一个值或按它分组。依据是实测到同一条记录在不同取值下重复（写明按哪几列认定同一条），
  或读这张表的多数任务都把这一列限定成一个值；
- `unknown`：可能有多份，材料定不了，同时在 `notes` 写成待确认。一个分区里有多个日期值，本身不够写 `many`：普通的事件日期也这样；
- `one`：这一列看着像，但表里只留一份。

`column` 必须是本表现绑定过的列，不能是分区列本身，并且要有另一列绑 `time_role: partition`，否则 `validate` 报 `inner_snapshot`。
没有这种情况的表不写这个字段。表语义文档写了 `refresh.inner_snapshot` 时，`catalog digest` 在 Time 下多出「Inner snapshot」一行，照抄即可；
漏抄或抄错由 `catalog_check.py --digest` 报 `inner_snapshot_not_carried`。

绑定可选的 `time_role` 说明这一列承载哪种时间：`valid_from` / `valid_to`（拉链行的有效期起止）、
`partition`（分区）、`event_time`（事件发生时间）、`record_time`（行写入时间）、`business_date`（所属业务日）。

绑定可选的 `repeats_over` 说明这张表把同一笔数存了几遍：列出本表的列名，只在这些列上不同的几行，存的是同一笔数，直接相加会重复。
例如一行是一笔借据的一期、每期都带着整笔本金的表，本金那一列写 `repeats_over: [term_no]`：先按粒度里其余的列每组取一行，再加。

- 不写：没人看过，不知道；
- 写空列表 `[]`：看过了，不同的行存的不是同一笔数。没确认过的空列表，要这张表的粒度可靠才算数：实测唯一，或没有实测而 SQL 证明了粒度
  （`grain.source: proven`）；否则取数包写明一行由哪几列确定没有证明，`check-sql` 当作没写；
  所以粒度不可靠的表上干脆不写这个键：依据是 `material` 的改动单写了会被 `catalog changes apply` 拒绝，片段里写了的由
  `catalog_check.py` 报 `empty_repeats_on_shared_grain`；
- 只写在绑到度量属性的列上（`attribute` / `foreign_attribute`），列必须是本表绑定过的、并且在粒度里；粒度没有全写成列时只能核对前一半，
  `validate` 提醒 `repeats_over_grain_unknown`。

它和另外几个字段各说各的：`additivity` 说这个量本身跨哪些维度能加，不管存在哪张表；`repeats_over` 说这张表怎么存它，所以同一个
`additive` 的本金，在借据表上不重复，在分期表上重复，`additivity` 都不改。每个分区各有一份全量用 `time` 和 `time_role` 说，
一个分区里又叠几份用 `inner_snapshot` 说，都不写进 `repeats_over`。

绑定的 `to` 说明这一列是什么：

| `to` | `ref` | 含义 |
| --- | --- | --- |
| `attribute` | 必填 | 所表现概念的一个属性（角色视图也可以绑定其承担者的） |
| `identifier` | 必填 | 所表现概念的一个标识符（角色视图也可以绑定其承担者的） |
| `foreign_identifier` | 必填 | 另一个概念的标识符——即物理上的关系；也可以是本概念自己的标识符（同一概念的另一个实例），前提是目录里有一条两端都是本概念的关系；可选 `relation: rel:<id>` 写这一列实现哪条关系 |
| `foreign_attribute` | 必填 | 另一个概念 X 的属性，在本行冗余存放（宽表）；`via` 必填，写本表中绑定为 `foreign_identifier`、指向 X 的标识符的那一列。也可以是所表现概念自己的属性，但只限同一概念另一条记录的：`via` 那一列须绑定为 `foreign_identifier`、指向标识该属性所属概念的标识符（即上一行的自关联列）；角色视图里经承担者标识符的列只能这样带出承担者的属性，不能带出角色的 |
| `technical` | 不写 | 分区、加载时间、代理键 |
| `unmapped` | 不写 | 尚未决定（会警告） |

```yaml
representations:
  - table: demo_dwd.dwd_lending_loan_df
    concept: concept:loan
    kind: core
    grain:
      identifiers: [id:loan_no]
      source: proven
    time: snapshot
    table_status: active
    bindings:
      - {column: loan_no, to: identifier, ref: id:loan_no}
      - {column: customer_id, to: foreign_identifier, ref: id:customer_id}
      - {column: orig_loan_no, to: foreign_identifier, ref: id:loan_no}
      - column: loan_status
        to: attribute
        ref: attr:loan.loan_status
        code_map: {"1": normal, "2": overdue, "3": settled}
      - column: customer_gender_cd
        to: foreign_attribute
        ref: attr:customer.gender
        via: customer_id
      - {column: dt, to: technical}
```

`code_map` 写本表特有的码值含义；含义还没确认的值，含义以「待确认：」开头，页面原样显示这个前缀。

`code_sets` 写这一列的值与哪些码值集相关、按查找顺序：先查第一个，查不到再查下一个——SQL 里
`coalesce(g1.code_desc, g2.code_desc)` 这样的回退。按顺序回退是**列**的事实，不是任何一个码值集的事实，
所以写在绑定上，不写进码值集。它与 `code_map` 并存：`code_map` 是写死在目录里、本表特有的码值含义。
所绑属性有 `code_set` 时，它应出现在 `code_sets` 里，否则警告（`binding_code_sets_miss_attribute`）：

```yaml
      - column: reason_cd
        to: attribute
        ref: attr:fee_waiver.reason
        code_sets: [code:waiver_reason, code:waiver_channel]
```

`code_sets_by` 写这个列表怎么读。`lookup` 与不写相同，即上面的查找顺序。`source` 表示写入这一列的每个来源或分支
（一个 UNION 分支，或写这张表的几条语句之一）各用其中一个码值集、用自己的：顺序没有含义，一个值不会再去第二个码值集里查。
页面与查询这时写「按来源分别查 A、B」，不写「先查 A，查不到查 B」；哪个分支用哪个，需要时写在 `derivation`。
`code_sets_by` 必须配 `code_sets`，`source` 至少要两个码值集（只有一个时两种读法相同），否则报 `binding_code_sets_by`。
`build` 不输出 `lookup`。它不改别的：`binding_code_sets_miss_attribute` 与 `holds` 对两种读法一视同仁。

```yaml
      - column: reason_label           # branch 1: CASE over source A's codes; branch 2: over source B's
        to: attribute
        ref: attr:fee_waiver.reason
        code_sets: [code:waiver_reason, code:waiver_channel]
        code_sets_by: source
        holds: [meaning, code]
```

`holds` 写这一列的值是那些码值集（绑定的 `code_sets`；没写时是所绑属性的 `code_set`）的哪种形式：
`code`（码）、`meaning`（含义）或 `key`（码值表的 `key_column`，代理键），按约定翻译后的形式在前、
原码在后。不写等于 `[code]`，上面所有列都是这样读的；写 `[code]` 构建出的文档与不写相同。多于一项时，本列的一个值是其中之一：
可能因为查找落空，也可能因为表的不同来源写法不同（码值集本身是按顺序查还是按来源各查各的，由 `code_sets_by` 说）；
哪个来源写哪种形式不进结构，要说就写 `derivation`。
`lang` 写存下的含义是哪种语言（只能与 `meaning` 同用；码值集有 `lookup` 时应是其某个 `meaning_columns[].lang`）。
`code_sets` 的顺序与 `holds` 的顺序互不相干：`code_sets: [A, B], holds: [key, code]` 即「A 的代理键，A 查不到用 B 的，都查不到存原码」。
列由几个来源写入、各来源写不同形式时（如一个分支存代理键、另一个分支存原码）同样写 `[key, code]`；这时 `holds` 的顺序
只是约定，不表示先后，也不是回退顺序，哪个分支写哪种形式写进 `derivation`：

```yaml
      - column: reason_key             # branch 1: the dictionary's dict_key; branch 2: the raw code
        to: attribute
        ref: attr:fee_waiver.reason
        code_sets: [code:waiver_reason]
        holds: [key, code]
```

```yaml
      - column: reason_desc            # coalesce(d.code_desc, t.reason_cd)
        to: attribute
        ref: attr:fee_waiver.reason
        holds: [meaning, code]
        lang: zh
```

码值集的 `value` 永远是码——码值表（或 SQL 里的内联字典）按它键的那个值；内联字典按上文写成 `values` 时，
`value` 写源码、`meaning` 写翻译后的标签——即使列里存的是翻译后的含义或代理键：
那是列的事，在每个这样的列上写 `holds`；一列按序查多个码值集时，`code_sets` 写在**这一列**上，与 SQL 的查找顺序一致
（含义列、代理键列与码列各写各的）。边界情况：

- 一列由几个来源写入（几个 UNION 分支，或写这张表的几条语句）、各来源用自己的码值集：`code_sets` 全列上，
  再写 `code_sets_by: source`；页面与查询读成「按来源分别查 A、B」。只有真回退（每一行都先查 A、查不到查 B）才不写这个键。
- 同一属性按来源拆成几个码值集时，属性不写 `code_set`；各列在 `code_sets` 写本来源的码值集，属性的码就是它们的全部
  （见「属性」一节的规则）。这时 `holds` 含 `meaning` 或 `key` 的列必须写自己的 `code_sets`，否则报 `binding_holds_code_set`。
- 属性没有任何码值集（自身不写 `code_set`，绑到它的列也都不写 `code_sets`；字典没被关联、码值未知）时，随记录存名称的列
  也写 `holds: [meaning]`（加 `lang`），与码列区分开。只要有一列给这个属性带了码值集，这一列就必须写自己的 `code_sets`；
  `key` 总要有码值集。
- CASE 的某个分支（如 ELSE）没有源码：不编码，规则写进 `derivation`（需要时也写进码值集的 `definition`）。
- 只列 `values` 的码值集没有代理键列：给每个值写上 `key`（内联字典里与这个码配对的代理键），`holds: [key]` 的列
  就能翻译；没写 `key` 时这一列报 `binding_key_without_key_column`（目录翻不了这个键），`[key]` 仍是对的写法。
- 查码值表只为翻译的列是码列，绑成 `attribute`；`foreign_identifier` 上也允许写 `code_sets`（`holds` 此时必须配 `code_sets`），
  只在查询与 `code_sets.md` 里显示，`identifiers.md` 不显示。
- 重编码（`Y/N` → `1/0`、码映射成另一套码、经映射表两步得到目标码）：列存目标码值集的码，不写 `holds`，映射写进 `derivation`。

示例里的借据表有两种以前表达不了的列。`customer_gender_cd` 是客户的性别，冗余在借据行上、紧挨着客户号：
它绑定为 `foreign_attribute`，`via: customer_id` 说明它说的是哪个客户。`orig_loan_no` 是续借借据所续的原借据号，
即同一概念的另一个实例：它绑定为 `foreign_identifier` 并指向借据自己的标识符，这只在目录登记了从借据到借据的关系时才允许：

```yaml
relations:
  - id: rel:loan_renews_loan
    kind: association
    from: concept:loan
    to: concept:loan
    name: renews
    inverse_name: is renewed by
    cardinality: {from: "0..1", to: "0..1"}
```

一个概念可以有多条自关联（直接的一层、隔一层的两层……），各有自己的列。这时每个自关联列都要写
`relation` 指明它实现哪一条，否则页面、查询与 JOIN 证据会把它归给该概念的每一条自关联（并警告
`self_reference_relation_unnamed`）。只有一条自关联时可以不写，行为不变：

```yaml
      - {column: orig_loan_no, to: foreign_identifier, ref: id:loan_no, relation: rel:loan_renews_loan}
```

`relation` 也可以写在指向别的概念的 `foreign_identifier` 上（两个概念之间有多条关系时说清是哪一条），
包括事件参与者派生的 `rel:<事件 slug>.<role_name>`；它只接受这样的关系：一端是本表的概念（角色视图含承担者），
另一端是 `ref` 所标识的概念（或以它为承担者的角色）；自关联列只接受本概念到自己的关系。

### 报表

有些汇总表的一列里同时放着某一级的成员、它们的合计，还有把某个成员重复算一遍的专算行。这样的行不是同一种东西的实例，
表现说不清，直接求和会重复计算。`reports/` 下的文件按表登记：哪些行可以相加，其余的行重复了什么，先要固定哪些列，
每个度量列是哪个指标。登记的是「可以相加的行」而不是「合计行」：只去掉合计，专算行仍会和它重复的成员加在一起。

| 字段 | 必填 | 含义 |
| --- | --- | --- |
| `table` | 是 | `库.表`；每张表只能登记一次；可以同时有表现，也可以没有 |
| `name`、`definition` | 否 | 报表的名称与说明 |
| `time` | 是 | `{column, kind}`；`kind`：`snapshot`（每期一份完整报表，不能跨期相加）/ `incremental`（只含本期的数）/ `unknown`（可不写 `column`） |
| `refresh`、`table_status`、`replaced_by` | `table_status` 必填 | 同表现 |
| `views` | 是 | 表的各种排法，每种一份；只有一种时写一份、不写 `fix` |
| `views[].fix` | 否 | 读这一份之前必须固定（或分组）的列和值；各份固定的列相同、值不同 |
| `views[].dimensions` | 否 | `[{column, concept?, ref?, relation?, level?, notes?}]`：这一列是哪个概念、它的哪个属性或标识、经哪条关系归属、第几级 |
| `views[].additive_rows` | 否 | `[{name, column, values?, rest?, definition?, constraints?, rules?}]`：同一组里的行可以相加；`rest: true` 表示这一份里没有点名的行也在组里（成员随数据增减时用） |
| `views[].other_rows` | 否 | `[{column, values, covers?, overlaps?, definition?, constraints?, rules?}]`：`covers` 写它是哪一组的合计，`overlaps` 写它和哪些行重复；`values` 里的 `null` 是该列为空的行（ROLLUP 合计） |
| `measures` | 是 | `[{column, metric 或 unmapped, slice?, unit?, derivation?, rules?}]`：这一列装的指标，或没有对应指标的原因 |
| `rules` | 否 | 整张报表承接的表语义规则，每条 `<库.表>#<规则编号>`；只管某几行或某一列的，写在那几行或那一列上 |

只管某几行的过滤条件写在那几行的 `definition` / `constraints` 上，不写进指标；它承接的规则写在同一处的 `rules`。`slice` 只表示指标的一部分（更短的期间 `period`，更少的
成员 `members: [{of, values}]`）；公式、过滤或系数不同的是另一个指标（见上文 `variant_of`）。

```yaml
reports:
  - table: demo_ads.ads_lending_weekly
    time: {column: week_dt, kind: snapshot}
    table_status: active
    views:
      - fix: {data_type: org}
        dimensions:
          - {column: org_name, level: 1}
        additive_rows:
          - {name: organisations, column: org_name, rest: true}
        other_rows:
          - {column: org_name, values: [Total], covers: organisations}
          - {column: org_name, values: [North (shared)], overlaps: [North, South]}
    measures:
      - {column: q1_principal, metric: metric:principal_outstanding, slice: {period: Q1 of this year}, unit: CNY}
      - {column: q1_rate, unmapped: a ratio the catalog defines no metric for}
```

读者：`check-sql` 检查加在一起的行（见下文），`context` 在指标下列出已经算好它的报表列，在表下写出可以相加的行的条件。只登记为报表、
没有表现的表也能用：`search` 按列名、行名和它装的指标找到它（类型仍是 `table`），`query table` / `query column` 与 `context` 给出
它的行和度量列（`concept` 为 `null`，`kind` 为 `report`，不给连接写法），`render` 多写一页 `reports.md`。数据核对（`catalog probes`）
用 `report_rows` 核对点了名的行，用 `report_total` 核对 `covers` 写的合计。

## 校验

```bash
scope-lineage catalog validate examples/catalog-demo
scope-lineage catalog validate examples/catalog-demo --json
```

校验分两段。**结构**：每个文件按它的 JSON Schema 校验（随包提供，
`scope_lineage/schemas/catalog-*.schema.json`，每类文件一个；未知键是错误，拼错的键不会被放过）。
**引用与警告**只在结构干净之后才跑：一个坏文件会让它里面的对象从索引里消失，
否则每个指向它们的引用都会被报成"不存在"。

退出码：`0` 有效（允许警告），`1` 有错误，`2` 目录读不了（目录不存在、缺清单、有 YAML 但没装 PyYAML）。

### 错误

| 规则 | 哪里不对 |
| --- | --- |
| `parse_error` | 文件不是合法的 YAML / JSON |
| `schema` | 文件不符合它的 schema；报告里给出路径，例如 `concepts[0].kind` |
| `duplicate_id` | 同一个 id 声明了两次（包括手写关系的 id 与派生参与关系的 id 相同） |
| `id_prefix` | 前缀与对象类型不一致，或属性 id 不在所属概念的 slug 下 |
| `identifier_identifies` | `identifies` 不是实体或事件 |
| `identifier_scope` | `scope.per` 里有一项不是概念 |
| `identifier_state` | `arises_when.state` 指向的概念没有状态，或没有这个状态值 |
| `identifier_maps_to` | `maps_to` 的目标不是标识符 |
| `concept_domain` | `domain` 不是业务域 |
| `concept_identifier` | `identifiers` 里有一项不是标识符 |
| `primary_identifier` | `primary_identifier` 不在该概念的 `identifiers` 里 |
| `role_player` | 角色的 `player` 不是实体 |
| `role_context` | 角色的 `context` 不是业务域 |
| `event_participant` | 参与者不是实体或角色 |
| `duplicate_role_name` | 同一事件的两个参与者用了同一个 `role_name` |
| `event_occurred_at` | `occurred_at` 不是该事件自己的属性 |
| `state_attribute` | `states.attribute` 不是该实体自己的属性 |
| `state_event` | 迁移的 `event` 不是事件 |
| `state_value` | 迁移的 `from` / `to` 不在状态值里 |
| `attribute_code_set` | 属性的 `code_set` 不是码值集 |
| `duplicate_code_value` | 码值集里同一个值出现两次 |
| `code_set_members_of` | `members_of` 指向的不是概念，或码值集没写 `value_kind: label` |
| `attribute_free_text` | 属性写了 `free_text: true` 又写了 `code_set` |
| `relation_endpoint` | 关系的 `from` / `to` 不是概念 |
| `constraint_on` | `on` 不是概念、属性、关系或标识符 |
| `metric_on` / `metric_measure` / `metric_dimension` / `metric_constraint` | 指标的 `on` 不是概念，`measure` 不是属性，某个维度既不是属性、也不是与 `on` 相连的概念，`constraints` 里某项不是约束；用作 `measure` 或维度的属性既不属于 `on`，也不属于与它相连的概念（相连的角色连同扮演者） |
| `replaced_by` | 没废弃的对象写了 `replaced_by`；它指的对象不存在、不是同类，或绕成一圈 |
| `metric_variant` | `variant_of` 指向的不是另一条指标，或绕成了一圈 |
| `duplicate_report` / `report_reference` / `report_measure` / `report_views` / `report_rows` | 一张表登记了两次；引用的指标、概念、关系、属性或约束不存在，或 `ref` 不属于那个概念；一个度量列写了两次；各份 `views` 固定的列不同，或固定了同样的值；同一个取值既可相加又在 `other_rows`，`covers` 不是任何一组，`overlaps` 不是这一份的行 |
| `term_refers_to` | `refers_to` 不存在 |
| `representation_concept` | 表现的 `concept` 不是概念 |
| `representation_grain` | 粒度里有一项不是标识符 |
| `attribute_synonyms` | 属性的 `synonyms` 里有它自己的名称，或同一个叫法写了两次 |
| `attribute_contrasts` | `contrasts` 写在了不是度量的属性上，`with` 不是已有的度量属性、就是它自己，或同一个写了两次 |
| `binding_repeats_over` | `repeats_over` 写在了没绑到度量属性的列上，点名的列不是本表绑定的，或不在本表粒度里 |
| `inner_snapshot` | `inner_snapshot` 的列没有绑定、就是分区列，或这个表现没有绑定分区列 |
| `duplicate_table` | 同一张表有两个表现（表名不分大小写） |
| `duplicate_column` | 同一个表现里一列绑定了两次 |
| `binding_attribute` | 该属性不属于所表现的概念（角色视图：也不属于其承担者） |
| `binding_identifier` | 该标识符不属于所表现的概念（角色视图：也不属于其承担者） |
| `binding_foreign_identifier` | `ref` 根本不是标识符（或不存在） |
| `self_reference_without_relation` | 该标识符属于所表现概念自己，但目录里没有两端都是该概念的关系 |
| `binding_relation` | 绑定的 `relation` 不是关系（或不存在）；两端不是「本表的概念」与「`ref` 所标识的概念」；或该列是自关联列而关系不是本概念到自己的 |
| `binding_foreign_attribute` | `ref` 不是属性；或属于所表现概念自己（角色视图：或其承担者），而 `via` 那一列不是指向该属性所属概念另一条记录的 `foreign_identifier`——本行自己的属性应绑定为 `attribute` |
| `binding_foreign_attribute_via` | `via` 不是本表的列，该列不是 `foreign_identifier`，或它指向的标识符不属于该属性的概念 |
| `binding_code_set` | 绑定的 `code_sets` 里有一项不是码值集 |
| `binding_code_sets_by` | 绑定写了 `code_sets_by` 却没写 `code_sets`，或 `code_sets_by: source` 而码值集少于两个 |
| `binding_holds_code_set` | 绑定的 `holds` 含 `meaning` 或 `key`，而绑定没写 `code_sets`、所绑属性也没有 `code_set`——不属于任何码值集的含义或代理键。例外：只含 `meaning`、且所绑属性按「属性」一节的规则没有任何码值集时不报 |
| `binding_lang` | 绑定写了 `lang`，其 `holds` 却不含 `meaning` |

"标识符属于某概念"指：概念在 `identifiers` 里列了它，或标识符的 `identifies` 指向该概念。
因此子类型可以列出父类型的标识符（示例里分期借据列了 `id:loan_no`）。

### 警告

| 规则 | 含义 |
| --- | --- |
| `drafted_ratio` | 还有多少对象是 `drafted`——未经确认的内容不应当作定论 |
| `concept_without_definition` | 概念没有定义 |
| `relation_without_name` | 关系没有动词 |
| `empty_code_set` | 码值集没有任何取值，也没有 `lookup` |
| `binding_code_sets_miss_attribute` | 绑定写了 `code_sets`，所绑属性的 `code_set` 却不在其中 |
| `binding_key_without_key_column` | 绑定的 `holds` 含 `key`，其码值集却没有一个带 `key_column` 的 `lookup`，也没有带 `key` 的 `values`——目录翻不了这个代理键 |
| `binding_lang_unknown` | 绑定的 `lang` 不是其码值集 `lookup` 里任何含义列的语言（只列取值的码值集不查） |
| `unmapped_binding` | 某列绑定为 `to: unmapped` |
| `report_column_unbound` | 报表写到的一列，这张表的表现没有绑定：多半写错了，写错的行所在列会让行检查失效 |
| `grain_identifier_unbound` | 表现表的 grain 写了一个本表没有任何列绑定的标识（`identifier` 或 `foreign_identifier`）；不检查它是谁的标识，汇总表的粒度本来就可能是别的概念的标识 |
| `self_reference_relation_unnamed` | 自关联列没写 `relation`，而该概念有两条或更多自关联——说不清它实现哪一条，会被归给每一条 |
| `relation_cardinality_reversed` | 关系（association / composition，非自关联）的基数与承载它的外部标识正好相反：A 的表绑了 B 的标识、B 的表没绑 A 的，说明每个 A 只对应一个 B，基数却写 A 端「1 / 0..1」、B 端「0..* / 1..*」。绑定写了 `relation` 时只看指名这条关系的绑定。外部标识只在「一」那侧（宽表里的「最近一条某某」）时也会报，读定义判 |
| `fk_without_relation` | 某列持有另一个概念的标识（`foreign_identifier`，没写 `relation`），两个概念都有表，却没有任何关系（含事件的参与）连着它们——它能承载的关系一条都没有（角色的表可绑承担者的标识，标识也指名以其概念为承担者的角色）。一对概念一条，列出这些列。指向本概念另一实例的列、事件表的列（`catalog_check` 管：指向实体 / 角色的是 `missing_participant`，指向另一个事件的是 `event_reference_without_relation`）不报。该不该建关系由起草者判断。某列有 current 的 `reference` 观测时，消息末尾附「; observed: 表.列: m of k key(s) found in …, u of n row(s) read not found (分区, run 执行日)」——只是数字，不是结论；没有观测时文字不变 |
| `duplicate_attribute_name` | 同一概念有两个以上属性名称相同（NFKC、去首尾空白后完全相同）。一组一条，列出 id、绑定的表、定义是否相同。只报，不建议合并或改名 |
| `unknown_file` | 布局里没有的文件；已忽略 |
| `observed_no_match` | `reference` 观测里该列有键、同一天读的参照表也有键，却一个都对不上：这一列可能不是所绑的那个标识 |
| `observed_cardinality_contradicted` | `fanout` 观测里有键被本表概念的多个实例（按其标识计数）共用，而该列承载的某条关系在这一端写的是每个键一个 |
| `observed_grain_duplicates` | `grain` 观测里粒度键在一个分区内出现多行（消息另数出只在整读分区之间重复的键） |
| `observed_grain_repeats_across_partitions` | `grain` 观测里有粒度键只在某个整读分区列（`reads_all`）的不同分区之间重复、分区内从不重复。粒度不含分区列，所以这本身不是矛盾：要么粒度少了这一列，要么标识只在该列每个取值内唯一（`scope.by`） |
| `observed_code_unlisted` | `code_values` 观测里出现该列码值集都没列出的取值——只判列里存的就是码（`holds` 缺省或 `[code]`、无 `code_map`）、且码值集都列出取值（无 `lookup`）的列；NULL 不算取值 |
| `observed_spellings_disjoint` | `overlap` 观测里一列（绑成本表自己的标识）有键、同一天读的、把该标识写成另一个列名的参照表也有键，却一个都对不上：两列绑的是同一个标识，却没有一个共同取值。单凭这一条不算矛盾：要么其中一个绑定错了，要么两张表各存这一标识不相交的实例（比如来自两个源系统） |
| `observed_code_not_in_lookup` | `lookup` 观测里该列有取值不是字典表里的码（套上 `filter`、读到当天为止的全部分区）：按它查不到任何一行。只判列里存的就是码（`holds` 缺省或 `[code]`、无 `code_map`）、码值集都有 `lookup`、且该列与码列类型族相同的列。这样读到的字典只有在每个分区都是全量、或从没删过分区时才含全部的码：按天落变动、老分区又被清掉的字典缺旧码，目录与数据一致时也会报 |
| `observed_attribute_values_disagree` | `agreement` 观测里绑到同一个 `descriptive` 或 `time` 属性的两列，在两边都读到的实例上一个相等的都没有、且有不相等的。类别只是「不随天变」的粗略代理：`measure`、`state` 属性比较、记录，但不判——两张表相隔几小时加载，每个实例的余额或状态都可能对不上；每天都变的 `time` 属性（如最后更新时间）也可能这样，仍会判 |
| `observed_report_rows_missing` | `report_rows` 观测里没有报表点了名的行：写错了、不再产出，或这一期没有这一行。取值没列全时不判 |
| `observed_report_rows_unnamed` | `report_rows` 观测里有报表没点名的行，而这一列没有哪组写了 `rest: true` |
| `observed_report_rows_repeated` | `report_rows` 观测里某个取值在视角其他列取值相同时不止一行：可能少写了一个维度或要固定的列 |
| `observed_report_total_differs` | `report_total` 观测里合计行与它 `covers` 的那组各行之和不相等，且差得比舍入能造成的多 |
| `observation_stale` | 观测对应的核对已与目录不符（决定其 SQL 的输入变了）；保留但不读。同一核对（类、表、列）记了 current 观测后不再报；`catalog probes drop-stale` 删掉这类条目 |

语义完整性——目录说得比它自己的结构要求的少：

| 规则 | 含义 |
| --- | --- |
| `state_attribute_without_states` | 概念有 `state` 类属性且有码值集（按「属性」一节的规则），却没有 `states` |
| `measure_without_unit` | `measure` 类属性没有 `unit`，`notes` 也没写「待 owner 确认：单位」（材料没给单位时起草者写的那句话；写了的不报） |
| `contrast_told_twice` | 两个度量各写了一条与对方的 `contrasts`：读者在两边都会看到，写一句就够，分开写的两句可能互相矛盾；提醒里把两句并排印出来 |
| `repeats_over_grain_unknown` | `repeats_over` 点名的列，没法核对在不在粒度里：这张表的粒度没有全写成列 |
| `zipper_without_validity` | `zipper` 表现没有 `time_role: valid_from` 的绑定，或没有 `valid_to` 的绑定 |
| `participation_without_event` | 手写的 `participation` 关系两端都不是事件 |
| `generalization_cycle` | `generalization` 关系绕成环（每个环报一次，从环里 id 最小的概念报） |
| `relation_without_definition` | 手写的关系没有 `definition` |

### 报告

文本形式每条发现一行：`error` / `warning`、规则、文件、对象与说明。`--json` 输出同样的内容，
格式为 `catalog-report/1`：

```json
{
  "doc_format": "catalog-report/1",
  "catalog": "demo-lending",
  "ok": true,
  "references_checked": true,
  "errors": [],
  "warnings": [
    {
      "rule": "unmapped_binding",
      "file": "mapping/party.yaml",
      "at": "demo_dwd.dwd_party_customer_ext_df.ext_json",
      "message": "column not yet bound to anything in the concept layer"
    }
  ],
  "counts": {
    "domains": 3,
    "concepts": 10,
    "concepts_by_kind": {"entity": 5, "event": 4, "role": 1},
    "representations": 9,
    "status": {"drafted": 20, "confirmed": 30, "deprecated": 0}
  }
}
```

（这里的 `counts` 有删节；它还统计标识符、码值集、属性、关系、约束、指标、术语与绑定。）

`counts.density` 衡量目录承载了多少语义。覆盖率都写成 `{count, total, ratio}`（`ratio` 保留两位小数，
`total` 为 0 时为 `null`）：`attribute_unit`（有 `unit` 的度量 / 全部度量）、`attribute_derivation`
（有 `derivation` 的属性 / 全部属性）、`code_set_values`（列出取值的码值集）、`relation_definition`
（有 `definition` 的手写关系）。计数：`states`（带 `states` 的概念数）、`roles`、`metrics`、`constraints`、
`constraints_with_rules`。文本输出把它们印在一行 `density:` 上。

## 构建：`ontology-json/3`

```bash
scope-lineage catalog build examples/catalog-demo --out out/
```

`build` 先校验，有任何错误就**什么也不写**。否则写出 `out/ontology.json`，其 schema 随包提供，
为 `scope_lineage/schemas/ontology-v3.schema.json`。写出前，`build` 会拿这份 schema 把生成的文档（连同
`--lineage/--tables` 挂上的证据）再核对一遍；不符合时逐条报出路径、什么也不写、退出码 `1`——这说明
构建器与 schema 不一致，是 scope-lineage 的缺陷，不是目录写错了：

```json
{
  "doc_format": "ontology-json/3",
  "catalog": {"name": "demo-lending", "description": "...", "format": "catalog-yaml/1"},
  "counts": {"domains": 3, "concepts": 10, "relations": 12, "derived_relations": 7},
  "domains": [],
  "identifiers": [],
  "code_sets": [],
  "concepts": [],
  "relations": [
    {
      "id": "rel:repayment.loan",
      "kind": "participation",
      "from": "concept:repayment",
      "to": "concept:loan",
      "name": "loan",
      "cardinality": {"from": "0..*", "to": "1..*"},
      "derived_from": {"event": "concept:repayment", "role_name": "loan"},
      "status": "confirmed",
      "source": "sql",
      "evidence": []
    }
  ],
  "constraints": [],
  "terms": [],
  "representations": []
}
```

（列表有删节。）"规范化"指：

- 每个对象都有 `status`、`source`（未知为 `null`）与 `evidence`；属性与绑定继承所属概念 / 表现的；
- 每类对象的键按固定顺序输出；码值与状态值一律为文字（码值的 `key` 也是），每个码值都带布尔 `unconfirmed`（标了
  `unconfirmed: true`，或含义为空、以「待确认」开头）；写成 `1` 的基数端输出为 `"1"`；
  文字形式的 `arises_when` 变成 `{condition}`；
- 表名一律小写（表现的 `table` 与 `replaced_by`、标识符拼写的 `table`、`maps_to` 的 `via`、码值集
  `lookup` 的 `table`）：Hive 表名
  不分大小写，血缘契约里的表名都是小写，这样证据合并与查询才对得上；
- 顶层列表排序——按 `id`，术语按词再按指向，表现按表名——所以把对象挪到别的文件不改变输出。
  对象内部的列表（属性、状态值、绑定）保持作者的顺序；
- 绑定原样带出 `via` 与 `relation`；指向本概念自己标识符的 `foreign_identifier` 带 `self_reference: true`；
  `relation` 是可选的附加字段，没写它的目录输出不变；
- 码值集的 `lookup` 按上表的键序带出（`filter` 按列名排序，字面量一律为文字），绑定的 `code_sets` 按作者的顺序带出。
  这两个字段是可选的附加字段，`doc_format` 仍是 `ontology-json/3`；没写它们的目录，输出与以前逐字节相同；
- 顶层 `metrics` 列表（按 id 排序；`constraints`、`dimensions` 总是列表）与 `counts.metrics` 放在约束旁边；
  约束的 `rules`、`predicate`，属性的 `additivity`，绑定的 `time_role` 原样带出。都是新增，`doc_format` 仍是 `ontology-json/3`；
- 顶层 `reports` 列表（按表名排序；行的取值一律为文字，`null` 保留；每份 `views` 的三个列表总是写出）与 `counts.reports` 只在目录登记了报表时才有；
- 绑定的 `code_sets_by`、`holds`、`lang` 原样带出，跟在 `code_sets` 之后；`code_sets_by: lookup` 与 `holds: [code]` 不输出（与不写同义），
  所以没写它们的目录输出与以前逐字节相同；
- 属性的 `synonyms`、`contrasts` 有内容才输出；绑定的 `repeats_over` 写了就输出，空列表也输出（「看过了，不重复」与没写不是一回事）。
  没写它们的目录输出与以前逐字节相同；
- 每个事件参与者变成一条 `participation` 关系 `rel:<事件 slug>.<role_name>`，从事件指向参与者，
  基数为 `{from: "0..*", to: "1"}`（`one`）或 `"1..*"`（`many`），带 `derived_from` 以及事件的
  status 与 source。这样的 id 不能再手写一次。

## 证据：`--lineage` 与 `--tables`

目录写的是人的判断；血缘语料和它的表卡写的是数仓实际在做什么。`build` 可以同时读两者，把它们
显示的事实放在目录旁边：

```bash
scope-lineage parse --input-dir examples/catalog-demo-corpus/tasks \
  --schema examples/catalog-demo-corpus/schema_info.json --out out/lineage
scope-lineage tables --lineage out/lineage --out out/tables
scope-lineage catalog build examples/catalog-demo --out out/ \
  --lineage out/lineage --tables out/tables/tables.json
```

[`examples/catalog-demo-corpus/`](../../examples/catalog-demo-corpus/) 里是八个虚构的调度任务，
读写示例目录里的表。证据写进 `ontology.json` 顶层的一个 `evidence` 块，按目录自己的名字作键。
**目录对象一个都不改**；两个参数都不给时根本没有 `evidence` 键，文档与原来逐字节相同。

| 位置 | 键 | 来自 | 含义 |
| --- | --- | --- | --- |
| `representations["库.表"]` | `producing_tasks` | `--lineage` | 写这张表的语句所属的任务 |
| `representations["库.表"]` | `refresh` | `--lineage` | 这些任务的调度周期；周期缺失或是字面量 `unknown`（不分大小写）时取 cron；cron 也没有才是 `unknown` |
| `representations["库.表"]` | `upstream_tables` / `downstream_tables` | `--lineage` | 表级血缘一跳：写它的任务读了什么，读它的任务写了什么。同任务用 CACHE TABLE 或临时视图建的会话关系不是表：读它的语句按它当时那一版定义读的表算，建它的语句不算写任何表，所以这里不出现会话名 |
| `representations["库.表"]` | `grain_proof` | `--lineage` | 所有生产语句里证据最强的粒度：`confidence`（`proven` / `candidate` / `none`）、`keys`（目标表的列名，被 WHERE 钉死的键不算）、`basis`、`task` |
| `representations["库.表"]` | `conflicts` | `--lineage` | `grain_not_proven`（目录声明 `proven`，血缘证明不了）、`grain_not_exposed`（目录声明 `proven`，血缘证明的键没有写到目标列上）、`grain_mismatch`（两边都已证明，列不同）或 `table_identity_ambiguous`（血缘里不是同一张表的几个名字都落到这张目录表上，`names` 列出它们；此时不挂其他血缘证据） |
| `representations["库.表"]` | `table_comment` | `--tables` | 表卡上的表注释 |
| `representations["库.表"]` | `declared_columns` / `used_columns` | `--tables` | 元数据声明了几列、语料用到了几列 |
| `bindings["库.表.列"]` | `sources` / `expression` | `--lineage` | 上游物理列与最终表达式（最多 200 个字符），仅当绑定没有手写 `derivation` 时补充 |
| `bindings["库.表.列"]` | `declared_only` | `--tables` | 元数据里有这一列，语料里没有任何任务碰过它 |
| `code_sets["code:..."]` | `table` / `missing_columns` | `--tables` | 码值集 `lookup` 所指的表有表卡、表卡却没声明其中某些列时：哪些列（只在有这样的列时出现；`build` 同时在 stderr 打一行 `lookup_column_missing` 警告） |
| `relations["rel:..."]` | `joins` | `--lineage` | 连接两个概念表现表、且两侧连接列绑定到同一个它们的标识符的 JOIN：`count` 与至多三个 `samples`；`by_column`（`count` 大于 0 时）：其中涉及两侧每个目录列的各有几次，`库.表.列` → 次数；样例在名额内每列至少留一条 |
| `relations["rel:..."]` | `source_joins` | `--lineage` | 生产任务内的 JOIN：写某一端表现表的语句里、为填这张表的外键列而做的 JOIN，`count` 与至多三个 `samples`（多一个 `column`：被填的外键列），以及 `by_column`：每个外键列被填了几次，`库.表.列` → 次数，样例在名额内每列至少留一条；与 `joins` 分开计，只在有这样的 JOIN 时出现 |

```json
{
  "inputs": {
    "lineage": {"tasks": 8, "statements": 8, "representations_matched": 7, "relations_checked": 7},
    "tables": {"cards": 15, "representations_matched": 7}
  },
  "representations": {
    "demo_dwd.dwd_lending_loan_df": {
      "producing_tasks": ["dwd_lending_loan_daily"],
      "refresh": ["day"],
      "upstream_tables": ["demo_ods.ods_loan_contract_df", "demo_ods.ods_loan_penalty_di"],
      "downstream_tables": ["demo_ads.ads_collection_overdue_loan_df", "demo_dwd.dwd_lending_borrower_df"],
      "grain_proof": {"confidence": "candidate", "keys": ["loan_no"], "basis": "driving_table_rows", "task": "dwd_lending_loan_daily"},
      "conflicts": [{"rule": "grain_not_proven", "declared_source": "proven", "confidence": "candidate"}],
      "table_comment": "Loan snapshot",
      "declared_columns": 8,
      "used_columns": 8
    }
  },
  "bindings": {
    "demo_dwd.dwd_lending_loan_df.principal_amt": {"sources": ["demo_ods.ods_loan_contract_df.principal"], "expression": "`l`.`principal`"},
    "demo_dwd.dwd_lending_loan_status_his.loan_status": {"declared_only": true}
  },
  "relations": {
    "rel:borrower_owes_loan": {
      "joins": {"count": 1, "samples": [{"task": "ads_collection_overdue_borrower_daily", "statement_id": "stmt:001", "on": "demo_dwd.dwd_lending_borrower_df.customer_id = demo_dwd.dwd_lending_loan_df.customer_id"}], "by_column": {"demo_dwd.dwd_lending_borrower_df.customer_id": 1, "demo_dwd.dwd_lending_loan_df.customer_id": 1}}
    },
    "rel:repayment.loan": {
      "joins": {"count": 1, "samples": [{"task": "ads_collection_overdue_borrower_daily", "statement_id": "stmt:001", "on": "demo_dwd.dwd_lending_loan_df.loan_no = demo_dwd.dwd_lending_repayment_di.loan_no"}], "by_column": {"demo_dwd.dwd_lending_loan_df.loan_no": 1, "demo_dwd.dwd_lending_repayment_di.loan_no": 1}},
      "source_joins": {"count": 1, "samples": [{"task": "dwd_lending_repayment_daily", "statement_id": "stmt:001", "column": "demo_dwd.dwd_lending_repayment_di.loan_no", "on": "demo_ods.ods_repay_txn_di.loan_no = demo_dwd.dwd_lending_loan_df.loan_no"}], "by_column": {"demo_dwd.dwd_lending_repayment_di.loan_no": 1}}
    }
  }
}
```

（有删节。）证据怎样对上目录：

- **表**按最后两段匹配：示例里的借据任务写的是 `spark_catalog.demo_dwd.dwd_lending_loan_df`，
  它落到表现 `demo_dwd.dwd_lending_loan_df` 上。语料没提到的表没有条目。
  限制：目录把表写成 `库.表`，无法区分两个 catalog 下的同名表。落到同一张目录表上的名字不是同一张表时
  （`SCOPE_LINEAGE_CATALOG_PREFIXES` 没配置的 `cat1.ods.t` 和 `cat2.ods.t`；`ods.t` 和一个 `cat1.ods.t`
  算同一张），这张表只有一条 `table_identity_ambiguous` 冲突，列出这些名字，不挂任何血缘证据
  （没有 `grain_proof`、绑定列的来源，涉及它的 JOIN 不计入关系）。实际是同一张表，就把这些 catalog 配进
  `SCOPE_LINEAGE_CATALOG_PREFIXES`。
- **粒度**：比较前两边都去掉分区列，所以目录粒度里写了 `stat_date`、而语句只写一个 `stat_date`
  分区时不算矛盾。声明粒度里某个标识符在本表没有绑定列时，不做比较。
- **关系**只在两端概念都有表现表时统计；统计过但没有 JOIN 支持的是 `count: 0`，无法统计的没有 `joins`（没有 `source_joins` 时也就没有条目）。
  一次 JOIN 计数的条件是：两侧分别是两个概念的表现表，且同一对连接列的**两侧**都绑定（为
  `identifier` 或 `foreign_identifier`）到同一个标识符，而这个标识符标识关系的某一端：关系两端的概念自己，
  或角色的表现表所绑定的承担者标识符。客户号对上手机号，或两个客户号把一通电话连到一个联系人，都不是
  「电话—联系人」关系的样例。participation 关系同样统计。
  两端是同一概念的关系只数至少一侧连接列带 `self_reference` 且实现这条关系（`relation` 指向它，或没写 `relation`）的 JOIN
  （表自连接也算）：同一实例出现在两张表里不说明关系。
- **生产任务内的 JOIN**（`source_joins`）是另一种证据，**不计入** `joins`：`joins` 回答「下游是否这样连两端的表」，
  `source_joins` 回答「生产任务是否这样取外键」。一次计数的条件是：语句写入某一端的表现表；这张表有一列绑定为
  `foreign_identifier`、指向另一端的标识符 K；JOIN 一侧的连接列是这一列的**血缘来源列**，另一侧的连接列持有 K
  （绑定到 K，或是 K 的已登记拼写）。示例里还款任务用来源表的 `loan_no` 连借据表的 `loan_no`，
  填的正是还款表指向借据的外键，所以 `rel:repayment.loan` 得到 1 次。只需被写的那一端有表现表，
  所以一端没有表现表的关系也可能有这一项（此时条目里没有 `joins`，也不计入 `relations_checked`）。
  `identifier` 绑定不作锚（表自己的键不指向另一端）；一张来源表带着几个概念的标识拼写，并不说明它表现哪个概念，
  不据此判断。两端是同一概念时只认带 `self_reference` 的列；绑定写了 `relation` 时只算给它指向的那条关系。
- `build` 的摘要行把两种分开写：`N of M relation(s) backed by a JOIN between catalog tables`（`joins`）
  与 `K relation(s) by a JOIN inside a producing task`（`source_joins`）。
- 语料用 `tables` 与 `ontology` 同一套读取器读；JOIN 的一侧是 CTE 时，顺着它追到提供行的物理表。
  连接列是 ON 子句比较的那个值所在的物理列：改名的列（`caller_phone AS dialed_no`）按物理列名报告，
  只由一列算出的键（`TRIM`、`CAST`、`COALESCE(x, '')`）报告为那一列。由多列算出的键
  （`IF(a.id = '' AND b.phone IS NOT NULL, b.id, a.id)`）不是其中任何一列——只在条件里读到的列绝不会被报告为键——
  它以 ON 子句写的列名、落在该 ON 引用所指作用域的表上。

### 平台的连接与键实测：`--table-profiles`

`build --table-profiles DIR` 读 `table-profile/1` 文件（平台导出，每表一份），在目录旁再记两类事；不带这个选项什么都不变。
再给 `--glossary FILE`（`glossary --dictionary` 写出的 `glossary.json`），就把码值字典对这些实测值的说法一并记上（`value_meanings`）。

| 位置 | 键 | 说什么 |
| --- | --- | --- |
| `representations["db.table"]` | `key_uniqueness` | 粒度键的实测：`grain.identifiers` 所绑的列加 `grain.extra`，只认列集合完全相同的那组实测：`status`（`unique`、`duplicates`、`keys_null`、`untested`）、`duplicate_groups`、`as_of`、`partitions`，以及 `covers`：无分区表为 `whole_table`，有分区且目录声明为 `snapshot` 的也算（此时带 `premise: snapshot`），其余为 `partition_only` |
| `representations["db.table"]` | `platform`、`platform_downstream` | 平台给表定的级别（`sensitive_level`、`data_level`），以及平台下游 SQL 写入的表与任务数；`catalog context` 在该表的取数包里写出敏感级别 |
| `relations["rel:..."]` | `platform_joins` | 平台上按两端之一的同一标识连接的 join，每个任务、每个键对只计一次：`tasks`、`by_pair[]`（`from_column`、`to_column`、`tasks`、`join_types`）、`unresolved_tasks`。平台数过两侧关联键的键对另有 `cardinality_check`：`from_unique`、`to_unique`、每端的 `covers`（该端无分区、整表读过才是 `whole_table`，否则 `partition_only`）、`partitions`、`as_of`；去掉分区列后仍是多列的检查不记（联合唯一说明不了单列）。自关联只计实现它的 `self_reference` 列上的连接 |
| `relations["rel:..."]` | `basis` | 每一面取最强的依据：`link`（`owner` > `platform_sql` > `corpus_sql` > `platform_outside` > `carried` > `inferred`）、`cardinality`（`owner` > `measured`：平台连接以某端的粒度键连上、且该键覆盖全表实测唯一，或 `cardinality_check` 整表读过某端且该端唯一；只读一个分区的检查不抬高依据 > `carried` > `inferred`）、`meaning`（`owner` 或 `inferred`：SQL 证明不了动词） |
| `relations["rel:..."]` | `outside_joins` | 平台上从一端的外键列连到**目录外**的表：`tasks`、`by_pair[]`（`column`、`outside_column`、`identifier`、`tasks`、`join_types`）。对端那张表目录里没有，只能按列名认：它的列正好是、且只是这个标识的拼写才算；同时还按别的标识被连、只有一张目录表连它、或实测一个键有多行的表不算。与 `platform_joins` 分开记，依据也低一档（`platform_outside`） |
| `table_joins` | -- | 每两张不同的目录表，平台任务按哪些列对连接、各有几个任务（`tables`、`tasks`、`by_pair[]`：`left`、`right`、`tasks`），不管有没有关系或标识作依据；分区列与技术列已去掉。取数包和 `check-sql` 用它给有依据的列对排先后，不用它证明依据 |
| `representations["db.table"]` | `platform_readers` | 平台上有多少个下游任务读这张表（0 也写；没有画像就没有这个键）。`catalog search` 按它把一条命中的几张表从多到少排并写出数字，废弃表和中间表排在后面；`catalog context` 写在表的目录一节。只是挑同类表的线索，不证明口径对 |
| `unmapped_tables` | -- | 有画像、目录里却既没有表示也没有报表的表：`table`、`comment`、`readers`。`catalog search`、`catalog context`、`check-sql` 点到它时说「平台上有这张表，但它没进目录」，不据它写 SQL |
| `relation_pairs_unassigned` | -- | 两个概念之间有多条关系、又没有绑定的 `relation` 能分开时的平台连接；不归给任何一条 |
| `bindings["db.table.column"]` | `nulls` | 平台实测的 NULL 行与空串行，任何绑定列都记；带读到的总行数 `rows`、`covers`、`as_of`。两者之和等于 `rows` 时，`catalog context` 写「实测全空」 |
| `bindings["db.table.column"]` | `unit_guess` | 目录没有单位的度量列：导出方推测的单位。只是候选，`catalog context` 照这么写，不进 `unit` |
| `bindings["db.table.column"]` | `measured` | 有码值的列（码值集或 `code_map`）：每个实测值的 `rows`、`share` 与是否在码值集里（`listed`）；`unlisted_values`；`complete`（看到了全部取值）以及与 `key_uniqueness` 相同的 `covers` / `premise`；`not_seen`——码值集有、没有一行取到的值，只在全部取值且覆盖全表时 `scope: none`，否则 `none_in_partition`；取值按一个非字母数字的字符拆开、片段是码时记 `multi_code`（其余片段在 `unknown_pieces`） |
| `bindings["db.table.column"]` | `seen_values` | 没有码值的属性列：各值的 `rows`，以及同样含义的 `covers` / `as_of`；`free_text` 的属性也记，供检索，仍不宜用等号比较。平台列全了的 `complete: true`；没列全的，列出的值占非空行八成以上才记，`complete: false`，并写 `coverage`（占非空行的比例）、`distinct`、`distinct_exact`。没列全的键、摘要、密文清单和平台遮盖过的列不记 |
| `bindings["db.table.column"]` | `value_meanings` | 读到的值、目录又没说明含义的：每个值一条最强的说法和它的出处 `basis`——`dictionary`（码值字典，要给 `--glossary`；列里存的是说明文字时 `codes` 写对应的码，一格存多个码时 `piece_of` 写分隔符）> `dimension`（平台登记的维表）> `dimension_inferred`（导出方推断的维表）> `dimension_same_name`（导出方为别处同名列读的维表，`from` 是那一列，`fit` 是这一列的取值有几个在里面）> `exporter_inference`（导出方推断的含义）。同名列的维表只在这一列没有自己的维表、至少 90% 的取值在里面、且其中至少 2 个不是单字符时才用；对不上的列不补。后三种没有人确认，不能单凭它定条件 |

`build --table-profiles` 还在 `ontology.json` 旁写 `profile-digest.json` 与 `profile-digest.md`：把平台连接按建好的目录重新分类（格式见 `catalog digest`），
剩下的 `direct`、`self`、`gap` 就是还没有交代的连接。

概念页的每条关系多一句「依据：连接 …；基数 …；含义 …」。`catalog validate --table-profiles DIR` 只在带这个选项时多四条：
`grain_not_unique_measured`（error：粒度键覆盖全表实测不唯一）、`relation_cardinality_measured`（error：平台连接以某端的
粒度键连上、该键覆盖全表实测唯一，该端却写 `0..*` / `1..*`；同一关系上它取代 `relation_cardinality_reversed`）、
`relation_cardinality_measured_weak`（warning：键实测有重复、该端却写 `1` / `0..1`——拉链、多版本、按来源多份都会这样；`cardinality_check` 与目录写的基数对不上时也报，
消息里带分区）、
`grain_not_measured`（一条 warning，列出粒度键没有同列集实测的表），以及 `code_value_form_mismatch`（error：有码值的列覆盖全表看到了
全部取值，没有一个是码值集的码，也没有一个与码的字符种类相同——列里存的是另一种写法，例如含义文字；字符种类相同、只是没登记的值不报）。
`catalog context` 把 `measured`、`seen_values` 与 `nulls` 作为事实带进该列的取数包（`seen_values` 列前 30 个，其余个数写在 `more`），
`value_meanings` 按出处分行写，并点明哪些未登记的值写的是某个码的含义。

## 数据核对：`catalog probes`

目录里的结论，在有人跑查询之前都没有用数据核过。`catalog probes generate` 写出这些查询——只读 SELECT，
按 `semantic probes check` 检查问题查询的同一套规则（C1–C6：一条只读 SELECT、只读自己的表、分区表都过滤、
输出不含标识列和敏感列、有上限）——`catalog probes record` 把平台结果收进目录的 `observations.json`。
工具从不执行查询，也从不连数据库。

```text
scope-lineage catalog probes generate onto/ontology.json --packets packets/ \
    --date-partition dt [--date-partition pt_dt] [--kind grain] [--table db.t] \
    [--relation rel:x] [--table-prefix cat] [--sensitive sensitive-columns.txt] --out probes.json
scope-lineage catalog probes record catalog/ --probes probes.json --by NAME result.json [...]
scope-lineage catalog probes drop-stale catalog/
```

| 类 | 读什么 | 输出列 |
| --- | --- | --- |
| `code_values` | 绑了码值集的列（不是标识列）的取值 | `value, cnt`（至多 51 行） |
| `reference` | `foreign_identifier` 列，对照把该标识绑成自己标识的快照表（取第一个非空层：粒度含它的核心表、粒度含它的表、核心表、任意表），同一天读 | `rows, non_null, keys, matched_keys, matched_rows, ref_keys` |
| `fanout` | 承载的关系写了「每个键一个持有者」的 `foreign_identifier` 列：被本表概念多个实例（按其标识列计数）持有的键 | `keys, shared_keys` |
| `grain` | 表现的粒度列（`scope.per` 另一概念的标识加上该概念的列；`scope.by` 列一并加上） | `rows, null_key_rows, keys, duplicate_keys, partition_duplicate_keys` |
| `overlap` | 绑成本表自己标识、列名却与该标识参照表（按 `reference` 的规则选）不同的列：对照把它写成别的列名的那些参照表，同一天读 | 同 `reference` |
| `lookup` | 码值集都有 `lookup` 的列（列里存的就是码）：其不同取值对照字典表的码，套上各自的 `filter`，读到当天为止的全部分区（每个日期分区列 `<=`：任一现存分区有过的码都算）。该列与码列类型族不同时跳过（不转换：缺一个取值就报） | 同 `reference`（键换成取值） |
| `agreement` | 绑到一个属性、另一张表也绑了的列，按实例的标识连接：`to: attribute` 且本表每个实例一行（快照、不留历史、粒度只有一个本概念标识），对照第一张同样键的这类表（核心表优先，再按表名）；`to: foreign_attribute` 对照第一张按其 `via` 列所存标识为键的这类表。对照表里出现多行的键不比较 | `rows, both_null, one_null, equal, differ` |
| `report_rows` | 在用报表的每个视角（固定 `fix`）、每个行所在列：这一期有哪些取值；`repeated` 是视角其他列取值相同时该值不止一行的组合数 | `value, cnt, repeated`（至多 51 行） |
| `report_total` | 每个写了 `covers` 的行：它的各个可加度量是否等于那组各行之和，按视角其他列的每个组合比；一条查询读完所有可加度量 | `compared, total_only, members_only, total_repeated`，第 n 个度量另有 `m<n>_both_null, m<n>_one_null, m<n>_equal, m<n>_rounding, m<n>_differ`（整数列没有 `m<n>_rounding`） |

分区表都只读一天：每个 `--date-partition` 列按自己的占位符过滤（`dt = '${dt}'`；`COLUMN=NAME` 指定名字），
其余分区列整读，写在 `reads_all` 里。没有日期分区的表跳过，分区情况不明的表也跳过：分区只认元数据——
材料包目标表的分区列，或其 schema 说没有分区（只从血缘或字段读出列、又没有分区列的目标表算不明）；
输入项的 `partition_columns`，或 `partitioned: false`。目录的 `time_role: partition` 绑定从不用来定分区
（它不必列全分区列）。键只按整数或文本（`string`、`varchar(n)`）比较（两边不同时整数一侧转成文本）；
其他类型——含会补空格的 `char(n)`——或类型未知，跳过。只在另一概念内唯一的标识（`scope.per`）不单独比较：
`reference`、`overlap` 两边都加上指明父实例的列——绑到父概念另一个标识的那一列（不止一列时取在粒度里的），
且两边是父概念的同一个标识——，`fanout`、`grain` 加本表的；没有这样的列、或父标识本身也只在别的概念内唯一，
跳过；表里有两列以上绑到这个标识时（角色），这些列也跳过（本行的父实例至多是其中一列的父实例）。键和父列都非空
才算键，`non_null` 数的就是这些行。`scope.by` 各项都写给别的表的标识，跳过。`agreement` 里两边都是数（整数与小数按值比：`1.5` 等于
`1.50`）、都是文本（按原文）、都是日期、时间戳或布尔才比较；`float`、`double` 和其他组合跳过；两边绑定
存法不同（`holds`、`code_map`、`code_sets`、`lang`）不比较。NULL 不算取值：两边都 NULL 计入 `both_null`，
一边 NULL 计入 `one_null`，都不进 `equal`、`differ`。保留实例历史的表（`time: zipper`、`kind: state_history`）不生成 `fanout`：
一个键先后属于两个实例在那里不是矛盾。NULL 永远不算键。没生成的对象都列在 `skipped` 里并写原因；另有三样不生成查询、也列进去：
`unique` 约束（`identifier_read_by_grain`：写在某张有 `grain` 核对的表单独作粒度的标识上，`grain` 已经读了；
`identifier_not_a_grain_alone`：写在没有核对单独读它的标识上——只在含别的列的粒度里，或不在任何粒度里；
`no_key_columns`：写在别处的，没有查询能分组的列）、
不同概念上同名的属性（目录说它们是不同属性，取值同不同都不矛盾）、标识没有快照表的 `reference`（增量表
或拉链表读一天不是全部实例，目录也没说从没删过分区）。`--kind unique` 只列第一种。

报表的两类核对只读一期、一个分区：报表的 `time.column` 必须是日期分区列，其他分区列必须由 `fix` 固定，否则跳过。合计行恰好一条、
且那组至少有一行的组合才比，其余只计数。NULL 不计入和；两边都为空、一边为空分别计数，都不算不相等。整数与小数按值比，`float`、`double`
跳过；小数列的差不超过每个数舍入半个末位能造成的量时记入 `rounding`，不告警。指标写了 `additivity` 按它判断能不能加（读的是一期，
`semi_additive` 也能加），没写时只有 `sum`、`count` 能加；没有对应指标或不可加的度量列入 `skipped`。行名里有引号、反斜杠或 `${` 时
跳过 `report_total`。

读到当天为止的分区，在核对和观测的 `partitions` 里写成 `"op": "<="`。这样读会扫字典到当天为止的全部分区；
平台限制单次查询分区数时，可把码值集的 `lookup.table` 指向字典的不分区视图。

`agreement` 核对排在后面（报表的两类再往后），同一对表的挨在一起，可以一批跑；先跑 `overlap`、`lookup` 和带 `per` 的 `reference`、`fanout`。
`generate` 把 `measure`、`state` 属性的 `agreement` 单独计数（只记录、从不告警）；
`--attribute-category descriptive --attribute-category time` 只留校验会判的那些（其他类不受影响）。

核对的 `id` 由类和 `about` 哈希而来——`about` 只放决定其 SQL 的目录输入（表、列、参照表、范围列），
不放基数、码值清单这类目录的说法。`record` 只在 `sql_executed` 就是核对的 SQL 只填了占位符、各日期占位符是
同一天、列与核对一致、没有联系方式形状的单元格、计数自洽（`ref_keys` 为 0 即参照读空，拒收）时才收；
同一核对、同一分区、同一执行日只收一次，同一组合交来不同结果则拒收。`catalog build` 把记录带成
`observations`，每条 `current` 或 `stale`；`catalog validate` 读每个核对最新一条 current 观测，按分区
取值所表示的日期、再按执行日取最新（`observed_*` 与 `observation_stale` 警告）。没有 `observations.json`
或文件为空时，两者输出都不变。码值按原文比较：空串、大小写不同、带空格都算另一个取值。

记录写进 `catalog build` 读的那个目录。该目录由 `catalog merge --out` 生成时，写进基目录：merge 会把它的
`observations.json` 拷过去，而只写在会被重新生成的目录里的记录会丢。这个文件归工具管：手工删条目是安全的
（validate 读剩下的），手工加或改条目就绕过了 `record` 的检查；不符合 schema 的文件是目录错误，会挡住
`build`。备注或 `--by` 有联系方式形状时 `record` 拒收。有观测时 `ontology.json` 带着从数据读来的行数和
取值——它和目录一样是私有的。

### 观测在哪里给读者看

读者（页面、`catalog context`、`catalog query`、浏览服务）对每个探针只看**最新一条 current** 观测，
与 `catalog validate` 判的是同一条（同一个函数 `latest_current` 选出）；每处都写出读的分区与执行日
（「dt=20240131，2024-02-01 执行」，整读的分区列另写「整读 src」）。**stale 观测一律不显示**：它的 SQL
已不是目录现在会生成的那条，数字回答的是另一个问题；只在 `governance.md` 末尾「数据核对」一节数出当前几条、
涉及几个核对、其中几个页面还不显示、过期几条。

只写事实、出处，和只由数字本身就成立的后果，**不写该怎么写 SQL**。所有数字只说读到的那部分（「读到的 N 行」）：
找不到、重复、被共用是事实；没有找不到、没有重复只说明那一次读取，文字里写明。

| 位置 | 显示什么 |
| --- | --- |
| 概念页表现表的「粒度」 | 末尾加「；数据核对：按（键列）有 p/k 个键在读到的一个分区里不止一行」，或「出现在整读的 X 的不止一个取值下，读到的一个分区里不重复」，或「都只有一行（只说明读到的分区）」；拉链表、状态历史表与其他表写法相同 |
| 概念页关系之后「承载列的数据核对」 | 每条关系、每个有核对的承载列一行：键在参照表里找得到几个（比例向下取一位小数：没全找到不会写成 100%，找到一个以上不会写成 0.0%，写「不到 0.1%」）、读到的行里几行找不到（其中键为空几行）；参照表不止一张时写「（合起来）」；一个都找不到时写「这一列可能不是这个标识」（与 validate 的 observed_no_match 同一判断）；全部找得到时写「（只说明读到的分区）」；一个键被几个持有方持有；键连同父列（`per`）或范围列（`by`）一起比时写「连同父列 p 一起比」，INNER JOIN 一句也带上 |
| `code_sets.md`「数据中的取值」 | 每个存该码值集的码、有核对的列：取值与行数、空值行数；清单里没有的取值标「清单没有」，判据就是 `catalog validate` 的 observed_code_unlisted 用的那个函数；不判的列（存含义、经 `code_map`、查表、多个绑定）注明不逐个对照；只读了前 50 个取值时写明 |
| `identifiers.md`「数据核对」 | 该标识每个外部标识列的参照命中 |
| `catalog context` | 表的 `grain.observed`、每个关联列的 `observed.reference` / `observed.fanout`（JSON 只给数字，每类一个列表）；文字版在粒度行、关联列下各加一行「数据核对：…（核对读的是 …）」，只写严格成立的后果：在读到的分区里，找不到的那些行与参照表做 INNER JOIN 连不上（参照表不止一张时：与其中任何一张都连不上，只连一张时连不上的至少这么多）；可关联的表里没核对的那几张写明没核对；被多个持有方共用的键从对端连过来各对上不止一行；分区里就重复的键，按粒度当作一行一个键会重复。两表关联的「每个关联键一行」后面，若那一侧的粒度核对读到重复，附「（数据核对：有 p/k 个键不止一行，见上）」 |
| `reports.md` 与 `catalog context` 的报表视角 | 每个视角下一行「实测：…（分区 …，日期 …）」：点名的行是否都读到、没点名的行、不止一行的取值；合计行与那组之和相等与否。JSON 在 `report.views[].observed` |
| `catalog query`（JSON） | 表的 `observed.grain`；列的 `observed.reference` / `fanout` / `code_values`（判的列带 `unlisted`）。文字版不变 |
| 浏览服务 | 关系详情的外键列（持有方写概念名）、表页「关联」、概览的「粒度」、列表的「含义」列用同样的文字（`static/checks.js`，与 Python 一侧用同一份用例文件测）显示上面这些 |

没有观测、观测为空、只有 stale 观测、或只有读者还不认识的核对类时，以上输出（除 `governance.md` 的计数一节外）
与以前逐字节相同（测试拿 0.30.0 的输出摘要比）；有观测时只增加（JSON 多 `observed` 键、文字多行或行末多一段）。
例外一处：问数 Agent 的工具结果超过 20 万字符会被截断，多表的大取数包加上核对行后可能越线，截断处随之移动。
读者能显示什么按类登记（`catalog.observed.KINDS`：结果的键、文字交代了的 `about` 键与分区过滤写法）。
没登记的类（`overlap`、`lookup`、`agreement` 列为暂不显示）、带别的 `about` 键或分区过滤的、数字互相矛盾的记录，
只在治理页计数，不显示，不报错。读到当天为止的分区照记录写（`dt<=20240131`）。

## 页面：`catalog render`

```bash
scope-lineage catalog render out/ontology.json --out out/pages \
  [--semantics out/pages/semantics] [--docs <documents>]
```

`render` 只读构建出的文档，从不回读目录文件夹，所以页面展示的就是构建结果（含证据）。标题用中文，
与其他渲染文档一致；名称用目录自己的。

`--semantics` 指向 `semantic render` 写出的表语义页目录（`<db.table>.md`）。给了它，概念页里列出的每张表
（一页纸概览的「数据在哪 / 记录在」与附录 A2 数据清单）都链到这张表的表语义页，链接相对 `concepts/` 计算；
目录里没有页面的表照旧不加链接。不给时页面逐字节不变。表语义页反过来用 `semantic render --ontology`
链回概念页，见[表语义](table-semantics.md)；码值集 `lookup` 所指的码值表，其表语义页开头写「本表是码值集…的码值来源」，
链到 `code_sets.md`。

两个方向都要链时顺序固定：`--semantics` 的目录必须已经存在（不存在时退出 2），而 `semantic render --ontology`
要读构建好的 `ontology.json`，所以先构建、再渲染表语义页、最后渲染概念页：

```bash
scope-lineage catalog build <catalog-dir> --out out/catalog
scope-lineage semantic render <documents> --out out/pages/semantics \
  --ontology out/catalog/ontology.json
scope-lineage catalog render out/catalog/ontology.json --out out/pages \
  --semantics out/pages/semantics
```

`--docs` 指向表语义文档目录（`<db.table>.json`，即 `catalog context --semantics` 收的那种目录；不是 `--semantics`
收的页面目录）。给了它，`index.md` 还会按这些文档计数；不给时下面这些数都不显示。两个选项互不相干：`--semantics`
只管链接，`--docs` 只管计数。

`index.md` 开头是「用之前先看」：一句固定说明，本页只说明目录在结构上有什么、缺什么，答得对不对要靠验收；
一句固定说明，问数用的是构建出的目录文件加表语义文档目录；然后是治理缺口汇总。给了 `--docs` 时汇总多两行，
其后再跟一节「按表看」：

| 行 | 怎么算 |
| --- | --- |
| 唯一键有血缘证据的表 | 血缘证明了粒度的表（`grain_proof.confidence` 为 `proven`）占全部表；以及其中表语义文档说不唯一（`summary.row.unique` 为 `no`）的张数。只在构建时带了 `--lineage` 才显示 |
| 单位有材料依据的度量属性 | 所绑的列里至少一列在所在表的表语义文档里有 `unit` 的度量属性，占能判断的度量属性；所绑的列没有一列被文档描述的属性没法判断，单独计数 |

「按表看」每张目录表一行，按表名排列，不按别的排（不打分，不按问题多少排）。给了 `--semantics` 时表名链到
它的表语义页。

| 列 | 取值 |
| --- | --- |
| 表 | 表名 |
| 概念 | 它表现的概念，带链接 |
| 唯一键的证据 | 已证明（血缘证明了粒度）或 无；只在有 `--lineage` 证据时显示 |
| 表语义的说法 | 文档的 `summary.row.unique`：唯一 / 不唯一 / 未知；只在有 `--lineage` 证据时显示 |
| 度量列 | 绑定到度量属性的列（按目录算） |
| 其中单位无材料依据 | 其中所属属性没有材料依据的列，给个数和占比 |
| 未绑定列 | 本表绑定到 `unmapped` 的列，与缺口汇总同一来源 |
| 注意事项 | 文档 `summary.watch` 的条数，及其中 `kind` 为 `conflict` 的条数 |

单位按属性判断，与 `catalog context --semantics` 标注单位（`material_unit`）用的是同一条规则、同一个函数：
取数包里被标成「材料未给」的列，正好就是「其中单位无材料依据」里数到的列。表语义文档只覆盖部分表时，
没有文档的表在依赖文档的格子显示 `—`，该节下面写明覆盖了几张表，汇总里「说不唯一」的张数只数覆盖到的表并写明。

| 文件 | 内容 |
| --- | --- |
| `index.md` | 先是用之前先看（治理缺口汇总；给了 `--docs` 时多两行和一张按表的表），然后按域列出概念（名称、种类、定义、表现表数、状态）、标识符、码值集（及码值所在的表）、记录范围汇总 |
| `concepts/<slug>.md` | 每个概念一页（`concept:fee_waiver` → `fee_waiver.md`）：先是一页纸概览，再是附录七节 |
| `identifiers.md` | 每个标识符的完整说明，及绑定到它的列 |
| `code_sets.md` | 每个码值集：取值，或去哪张表、按什么条件查（`lookup`）；用它的属性（按「属性」一节的规则）；按 `code_sets` 查它的列（行名「查它的列」）、各列怎么查（按顺序，或按来源各查各的：`code_sets_by`）、各列存什么（`holds`） |
| `governance.md` | 所有概念的全部缺口，每类缺口一个列表；含义待确认的码值；另按表列出冗余属性列（信息项，不算缺口；同一概念另一条记录的属性同样标出） |
| `scopes.md` | 每张表的记录范围按过滤类别归组；没写记录范围的表；引用了表的业务规则与值域约束 |

概念页开头一行写种类、所属域和本页草拟占比，接着是 **一页纸概览**：用中文白话、只写名称
（不出现 `id:…`、`attr:…` 这类编号，不出现英文枚举词，不放多于两列的表），回答打开页面的人最先问的几件事。
内容为空的行不写；已确认的条目后标 ✓：

| 行 | 内容 |
| --- | --- |
| 是什么 | 概念的定义 |
| 怎么认出来 | 每个标识符一条：名称、何时产生（没写 `arises_when` 时是「一开始就有」，写了就是条件及其状态）、唯一范围（「全局唯一」或「每个客户×App 一个」）、是否主标识 |
| 状态 | 状态值按顺序用 → 连起来，推动迁移的事件写在箭头上（`未认证 —实名认证→ 已认证`）；不相邻值之间的迁移附在括号里 |
| 数据在哪 | 实体的核心表与扩展表（角色是角色视图表），各带表注释或备注首行（≤30 字）；已废弃的表写「已废弃，改用 …」；实体没有核心表和扩展表时改列它的汇总表与标识映射表，每张标明「汇总表」或「标识映射表」；这两种也没有时再列它的状态历史表，标明「状态历史表」；再写另有几张表带本概念的标识、分布在几个域（见附录 A3）。事件这一行叫「记录在」，列事件明细表；事件没有事件明细表时改列它的核心表与扩展表 |
| 拥有的 | 本概念是整体的组成关系：「动词 对端名称」 |
| 关联的 | 其余关联、组成、泛化关系，从本概念一侧读：本概念是关系的 `to` 端时用 `inverse_name`，没有反向名时写整句；有 `inverse_name` 的自关联两个方向都写（「<name> / <inverse_name> <概念名>」） |
| 参与的事件 | 本概念参与的事件，按事件所属域分组 |
| 扮演的角色 | 以本概念为承担者的角色，带成立条件（≤30 字） |
| 参与者 / 发生时间 | 仅事件：每个参与者「角色名 → 概念名」；发生时间属性的名称 |
| 承担者 / 成立条件 | 仅角色 |
| 要注意 | 至多 5 条：作用于本概念、其属性或标识符，强度为硬或种类为业务规则的约束，已确认的在前，写表达式（≤60 字，超出用 … 截断） |

概览之后是 **附录**，A1–A7 七节回答打开它的人要问的七件事（A1 的表
有一行「编号」写出概念 id）：

| 节 | 内容 |
| --- | --- |
| A1 定义与身份 | 定义、种类、状态、同义词；标识符（产生条件、唯一范围、物理拼写、对照）；状态机（值、迁移事件）；事件的参与者，角色的承担者、语境与成立条件 |
| A2 数据清单 | 按表现类型分组的表（核心、扩展、从属、事件明细、状态历史、标识映射、角色视图、汇总、中间）：说明（表卡的表注释、表现的 `notes`）、粒度（标识符、来源，以及血缘证明了什么）、时间语义及取数方式（快照「按单个 dt 分区取数」，拉链按有效期窗口）、更新频率、记录范围、生产任务、废弃及替代；每张表的血缘一跳 |
| A3 带本概念标识的表 | 所有概念的表里，把本概念的某个标识符绑定为 `identifier` 或 `foreign_identifier` 的每一列：表、表的概念、列、标识符、方式（自关联单独标出）。没有自己表现表的概念也能看到它从哪些表关联进来；角色没有自己的标识符，指向承担者 |
| A4 属性 | 按类别（描述、状态、度量、时间）：定义、类型与单位、码值（值=含义；码值在码值表里的写出查找方式；有几个码值集时逐个前缀集名，「A：1=…；B：0=…」）、承载它的每个表列（含码值映射；列按 `code_sets` 查码值集时写「先查 A，查不到查 B」，`code_sets_by: source` 的列写「按来源分别查 A、B」；写了 `holds` 的列再写它存什么，如「存含义（zh）或码」，跟在码值集之后写成「（码值：查 A；存代理键）」；别的表冗余存放的标为「冗余（经 via 列）」，同一概念另一条记录的标为「冗余（同一<概念>的另一条记录，经 via 列）」）、加工口径 |
| A5 关系 | 从本概念一侧读的关联、组成、泛化，带基数与 JOIN 次数（自关联的对端写「本概念」及承载它的列——写了 `relation` 的列只列在它指向的那条下，没写的列在每条自关联下——有 `inverse_name` 时读法两个方向都写）；有生产任务内的 JOIN（`source_joins`）时，另写「生产任务内连接 N 次（如 …，填 <外键列>）」，与 JOIN 次数分开；JOIN 次数为 0 或无法统计时，补上目录自己的依据：同表携带两端的表（表现某一端或绑定它的标识符；角色用承担者的标识符；自关联只看实现它的自关联列）与关系的 `evidence`；关联与组成（非自关联）最后写它在表里的依据：「承载列：<表.列>…（n 个）」（判据与 `fk_without_relation` 相同；写了 `relation` 的列只算它指向的那条），没有时写「两端之间没有外部标识列，关系只有定义里的说法」，一端没有表时写「本概念没有表」或「对端概念没有表」（前面已写「一端无表现表」时不重复）；参与的事件（本概念的角色、事件的表现表数）；本概念承担的角色，或在角色页上反向链到承担者 |
| A6 约束 | 作用于概念本身、其属性、标识符与关系的约束，按种类列出，带强度与状态；表达式后面写它承接的规则（承接规则）和它来自目录里的哪些表（来源表，与 `catalog query table` 同一判据） |
| A7 治理缺口 | 草拟占比、未绑定列、没有落表的属性、缺码值的状态/码值类属性、有没有表现表；有证据时还有证据与目录矛盾、没人用的绑定列、没有 JOIN 支持的关系 |

凡是来自语料的内容都标「血缘」；没有证据时这些格子写「—」，不猜。

`scopes.md` 把每条 `scope` 按关键词归入过滤类别；一行说到几类时每类都列，一类都不像的归「其他」。
中文关键词任意位置命中，英文关键词按整词命中（下划线分词，所以 `is_deleted` 算 `deleted`）：

| 类别 | kind | 关键词（节选） |
| --- | --- | --- |
| 有效记录/记录状态 | `validity` | 有效、生效、状态、`valid`、`active`、`status` |
| 删除/注销 | `deletion` | 删除、注销、作废、`deleted`、`cancelled`、`void` |
| 去重/最新 | `dedup` | 去重、最新、`distinct`、`latest`、`row_number`、`rn` |
| 分区/快照日期 | `partition` | 分区、快照、`dt`、`ds`、`partition`、`snapshot` |
| 其他 | `other` | 以上都不像 |

同一页还列出没写 `scope` 的表，以及种类为 `business_rule` / `value_domain`、来自某张表现表的约束：`rules` 点到它（`<库.表>#rN`），或 `evidence`、表达式引用了它。表达式按完整表名引用，后面可以紧跟 `.列名`：讲 `db.t_order_refund` 的规则不算引用 `db.t_order`。

## 查询：`catalog query`

```bash
scope-lineage catalog query out/ontology.json concept 用户
scope-lineage catalog query out/ontology.json table spark_catalog.demo_dwd.dwd_lending_loan_df --json
```

| kind | term | 回答 |
| --- | --- | --- |
| `concept` | id、名称、同义词或术语 | 身份、标识符、属性、状态、表现表、该读的页面，以及概念页的一页纸概览（`overview`，字段与页面相同） |
| `table` | `库.表`（忽略 catalog 前缀；只有一张目录表叫这个名字时，不带库名也行） | 它承载的概念、时间语义与取数方式（`usage`）、表现的 `refresh`（「刷新」一行，没有就不出）、表注释与 `notes`、记录范围、来自它的业务规则与值域约束（`constraints`：`rules` 点到这张表，或 `evidence`、表达式引用了它），以及每个绑定列指向什么，带证据（绑定到属性的列带属性的 `type`，打印「；类型 …」）；冗余列写 `→ 冗余属性 <属性> of <概念>（经 <via>）`，自关联列写出关系；码值表（码值集 `lookup` 所指的表）回答它装着哪些码值集及各自的查找方式（`code_sets`），表同时有表现时表现答案多一个 `code_sets`，退出码 `0` |
| `column` | `库.表.列` | 它承载的属性或标识符及其概念（属性还带 `type`，打印「；类型 …」；冗余属性带 `via`，是同一概念另一条记录的属性时另带 `other_instance: true`；写了 `code_sets` 的列按顺序带出码值集及查找方式，`code_sets_by` 为 `source` 时带出这个键（文字读成「按来源分别查 A、B」）；写了 `holds` 的列说出它存什么，如「存含义（zh）或码」，并带 `holds`、`lang`）——或它是码值表的哪种列（码、含义、代理键、筛选、有效期，`role`）、服务哪些码值集——或它是哪个标识符的物理拼写；自关联列带 `self_relations`（它实现的自关联：写了 `relation` 的只有那一条，没写的是全部） |
| `identifier` | id、名称或物理拼写 | 识别什么、唯一范围与拼写、绑定到它的列 |
| `attribute` | id、名称或术语 | 所属概念、有 `notes` 时的备注（打印「备注：…」）、码值（码值集有 `lookup` 时 `code_set` 带上查找方式与表；属性自己没写 `code_set` 时答 `code_sets`，即各列写的码值集，每项同 `code_set` 的形状并带 `name`）、口径、每个表列 |
| `related` | 概念的 id、名称、同义词或术语 | 一跳邻居：从本概念一侧读的关系（有 `inverse_name` 的自关联两个方向都读）、事件、参与者、角色、承担者、表、带本概念标识的表（`carriers`）；每条关系与事件带 `carried_together`（同表携带两端的表）与 `evidence`，没有 JOIN 时文本里写出；有生产任务内的 JOIN 时另带 `source_joins`（次数），文本写「生产任务内连接 N 次」，与 `joins` 分开 |
| `carriers` | 概念的 id、名称、同义词或术语 | 所有概念的表里绑定了本概念标识符的列：表、表的概念、列、标识符、方式 |
| `scope` | 过滤类别（`validity`/有效记录、`deletion`/删除、`dedup`/去重、`partition`/分区、`other`/其他，类别名或其一半都行）或关键词 | 记录范围或所引约束说到它的表，各带这些行（与其类别）、约束与取数方式 |
| `readers` | 任意一张表的 `库.表`，在不在目录里都行（只有一张已知的表叫这个名字时，不带库名也行） | 哪些目录表读它：血缘证据里 `upstream_tables` 列了它的目录表（`readers`），各带概念和度量绑在它列上的指标；再往下逐跳读这些表的目录表（`further`，各带 `via`：它读的是哪一张）；它本身是目录表时，另列目录外读它的表（`outside_catalog`）。目录没有血缘证据时 `lineage: false`，答不了 |
| `value` | 一个取值，照数据里的写法（不是取值时按码值的含义再找一遍） | 存着它的列：列出它的码值集和所编码的列、某列的 `code_map`、报表点名的行（`report`，`adds_up` 说能不能与明细行相加）、目录没登记但读到过的列（`matched_by: seen`）；实测值的含义就是它（`meaning`）、它是某个说明文字的码（`code`），都带 `means` 写出处；它只是某些取值里的一段（`part`，`stored` 列出那些取值）。每列的 `read` 写在哪些分区读过、读到没有。没有匹配时 `nearest` 列出相近的取值 |

名称精确匹配（忽略大小写与首尾空格），依次试 id、名称、同义词、术语；不猜。`table`、`column` 与按拼写查
`identifier` 时，表名和列名同样不分大小写。文本回答只有几行，
`concept` 先给出与概念页概览相同的「是什么 / 怎么认出来 / 数据在哪」（事件是「记录在」）：

```text
客户 concept:customer · 实体 · 客户与账户 · 已确认（owner）
  是什么：A person the shop has registered, whether or not they ever borrow.
  怎么认出来：客户号：一开始就有，全局唯一（主标识） ✓；认证客户号：assigned when the customer passes identity verification（进入「已认证」状态时），全局唯一
  数据在哪：demo_dwd.dwd_party_customer_info_df（Customer master, one row per …） ✓；demo_dwd.dwd_party_customer_ext_df；另有 4 张表带本概念的标识，分布在 2 个域
  标识符：客户号 id:customer_id（主）、认证客户号 id:verified_customer_no
  属性：性别、注册时间、认证状态
  状态：未认证、已认证
  表：demo_dwd.dwd_party_customer_ext_df（扩展）、demo_dwd.dwd_party_customer_info_df（核心）
  页面：concepts/customer.md
```

没有自己表现表的概念，用 `carriers` 找到从哪里关联它：

```text
带 渠道 concept:channel 标识的表（渠道编码 id:channel_code）
  - demo_dwd.dwd_party_account_map_df（应用账户）：channel_code → 外部标识符 渠道编码
  - demo_dws.dws_lending_loan_summary_1d（借据）：channel_code → 外部标识符 渠道编码
```

`readers` 回答「上游表出了问题、改了口径，目录里哪些表和指标受影响」，源表不在目录里也能查：

```text
读 demo_ods.ods_core_customer_df 的目录表（它本身不在目录里）
  直接读：1 张
  - demo_dwd.dwd_party_customer_info_df（客户）
  再往下（读上面这些表的目录表）：2 张
  - demo_dwd.dwd_lending_borrower_df（借款人），经 demo_dwd.dwd_party_customer_info_df
  - demo_dws.dws_lending_loan_summary_1d（借据），经 demo_dwd.dwd_party_customer_info_df
```

血缘证据里没有目录表读它、它也不是目录表时没有匹配，文本写明「用 query 没找到，不等于没人读」。`table` 和 `readers` 的表名不带库名、
又有几张表叫这个名字时，没有匹配，结果多一个 `candidates` 列出这几张，文本请你带上库名再查。

`--json` 输出 `{"query": {"kind", "term"}, "matches": [...]}`，给 Agent 用。退出码：`0` 有匹配，
`1` 没有匹配，`2` 文件读不了（不是 `ontology-json/3` 文档时也是 `1`）。

## 检索：`catalog search`

`catalog query` 只认目录里的正式名字。手里只有一个业务词或一整句问题时，先用 `search` 把它换成正式名字：

```bash
scope-lineage catalog search out/ontology.json 每个渠道上个月的还款金额是多少
scope-lineage catalog search out/ontology.json loan_no --kind identifier --limit 5 --json
```

它把概念、指标、属性、标识符、码值集和表各当作一个条目，按与这段文字的相近程度排序，返回前 `--limit`
个（默认 10）。每个条目给出类型、id、名称、一行摘要（`summary`）、在哪里（`where`）和命中的字段（`matched_in`）。
文字里整个写出了条目登记的另一个叫法（指向它的术语、同义词，不是它自己的名称）时，条目多一项 `named_as` 列出这些叫法，
文字输出多一行「目录把「…」登记为它的叫法」：按这个叫法找到的列，不要再按列自己的名称去判断含义对不对。
叫法来自属性的同义词（`synonyms`）而这个属性还没确认时，另有 `named_as_status`，文字后面标「（草拟，未确认）」。
`--table`（`库.表`，可重复）只看落在这些表上的条目：绑定在它的列上的属性、标识符、码值集，度量在那里的指标，它承载的概念
和表本身。用来在度量所在的表上找问题的其他部分；限定后什么也没有，只说明这些表上没有登记相近的对象，不说明表上没有这一列。
`--concept`（概念 id，可重复）只看属于这些概念的条目：概念本身、它的属性和标识符、算在它上面的指标、编码它的属性的码值集、
表现它的表。别的概念的属性即使绑定在它的表上也不算。和 `--table` 一起用时，只留两边都留下的条目。

| 条目 | 参与匹配的文字 | `where` |
| --- | --- | --- |
| `concept` | 名称、同义词、指向它的术语、id、定义 | 它的表现表 |
| `metric` | 名称、术语、id、定义与过滤 | 它算在哪个概念上 |
| `attribute` | 名称、同义词、术语、id、定义、绑定它的列名、这些列已知取值的含义和写成文字的值本身 | 所属概念与绑定的表列 |
| `identifier` | 名称、术语、id、物理拼写、备注 | 它识别的概念 |
| `code_set` | 名称、术语、id、各码值的含义、写成文字的值本身 | 存这些值的列 |
| `table` | 表名、表注释、承载概念的名称；给了 `--semantics` 时加上表语义的「是什么」与适用场景 | 承载的概念 |

「写成文字的值」指含汉字或连着两个字母的值，`1`、`Y` 这类不参与。四位及以上的纯数字值，要看数字旁边写了什么、
目录里哪一列存着它：

- 带单位、货币或比较词的（「5000元」「大于5000」「金额5000」）、写成范围或小数的，不算取值；
- 紧挨着的词是某一列的叫法（「2001渠道」「产品编码2001」「5001、5002这两个合作方」），那一列又存着这个值，就只算它的取值，像年份或金额也一样；
- 都不是：像日期（「2024」「20240131」）或整数金额（六位以内、末两位是 0）的不匹配，结果另有一项 `numbers_unclear`，写明像什么（`reads_as`：
  `date` / `amount`）、哪些列存着它（`stored_in`），由提问者说是哪一种；没有列存着它时不写。其余的当作码。整句只有这个数、加了引号或写明是码（「编码2008」）的，也当作码。

检索文字里写出了某个值，或写出了「码_说明」里的说明、
一格多码里的一个码（至少三个字），条目多一项 `values_named`，列的是要拿去比较的整个取值。写出的是某个值的含义时多一项 `values_meant`，
每条带出处。都没有、而这一列读过取值时多一项 `values_read`：先列行数最多的 8 个，`near` 是字面最接近的至多 3 个——它们是候选，不是答案。

登记为报表的表，另有报表名称、说明、列名、点了名的行和它装的指标名参与匹配。

匹配只看字面，不需要额外依赖：中文按相邻两个字切分，所以业务词能在更长的名称里命中；字母和数字按词切分，
不分大小写。名称里命中比定义里命中分高，少见的词比常见的词分高，被整个说出来的名称比只沾到一部分的分高。
只用来搭问句的字词先从文字里去掉：两个字都是疑问字或虚字的切片（每个、多少、是否、哪些），含「的」「吗」这类
助词的切片，以及几个提问动词（统计、写出、说明）；只要有一个别的字就保留（还款、个人）。只去文字里的，不动目录。

一句问题点了两样东西，两样都应该列出来。概念的属性、标识符和表是它的成员，一个概念可能带来很多成员，每个都比
另一样东西的概念命中更多字。所以一个概念的成员占满两个位置以后，它的下一个成员要等文字点到的每个概念（在该
概念自己的名称、同义词、术语或 id 里命中）都列出来，等着的成员再按分数接上。只问一样东西的文字、或者
`--kind` 里没有 `concept` 时，没有要等的概念，照分数排；搜物理列名照样先出它的属性或标识符。JSON 结构不变。

废弃的对象（`status` 为 `deprecated`，或表的 `table_status` 为 `deprecated`；废弃概念的属性随概念）不进候选。文字与它们相近时，
结果多一项 `deprecated`，列出最相近的几个（最多 3 个）和各自的 `replaced_by`，文字输出多一行「已废弃，不要用：…；改用 …」。

问的是一个度量时，结果另有一项 `like_measures`，把意思相近的度量并排列出来（文字输出在条目后面）：名字最像的那一列
排在最前，不等于它就是要问的那一列。问的是哪个词，从度量名称的结尾看：结尾说的是哪一种数（还款**金额**、信用**额度**），
前面的字说的是哪一个。下面这些算相近，每条在 `why` 里写明理由：

- 名称就是问的词，或者同义词、术语里登记了它；
- 结尾相同，而且结尾前面那个词写在它的名称、定义或所属概念的名称里；
- 它的定义里写着问的词，或者同名度量的定义里写着它的名称；
- 目录用 `contrasts` 登记了它和同名度量的区别；
- 它在文字点到的概念最常用的表上，而且有指标用它（没有下游任务数时不找）。

只说了结尾（「金额」）的，还要和文字的其他部分有一个词相同；结尾本身就是一个概念的名称（「额度」）时不用。没有写出度量、
只问某个概念「多少钱」「合计」的，列它最常用的表上能相加的度量。问有多少个、多少笔的不列；只有一个、没有可比的也不列。

同名的在前，再按名称比问的词多出几个字、所在的表有多少下游任务排。最多列 8 个，`total` 是总数，`more` 是没列的个数；同名的
很多时给其他的留位置。每个度量写 `id`、`name`、`definition`、`concept`、最常用的一列（`column`；别的列只数个数，`more_columns`）、
那张表的一行是什么（`row`：表语义里的原文，没有就写粒度列）、`time`、下游任务数 `readers`；有材料时还写 `contrasts`（和另一个度量的
区别）和 `repeats_over`（只在这些列上不同的几行存的是同一笔数，直接相加会重复），没确认的各自标出。它只帮着比较，不说哪个对：用得多
不等于口径对。

平台上有画像、没进目录的表，只在相关时列进 `unmapped`（文字「没进目录：…」）：文字写出了表名，写出了表注释的一半以上，或者和注释
有一个目录里没有任何对象这样叫的词。只共用一个目录自己也在用的词不算。

分数只用来排序，两次检索之间不可比。`search` 只给候选，不替读者选，也不改目录：选定以后用 id 去
`query` 或 `context`。

```text
1. [概念] 借款人 concept:borrower — A customer while they hold at least one loan that is not settled.
   在：demo_dwd.dwd_lending_borrower_df
```

`--kind` 可重复，只留这些类型；`--json` 输出 `{"query": {"text", "kinds", "limit"}, "hits": [...]}`。
退出码：`0` 有候选（或只有废弃的相近对象），`1` 没有相近的，`2` 文件或 `--semantics` 目录读不了。

## 取数包：`catalog context`

写一条查询要同时知道两类事：目录里这张表承载什么、键和时间列是什么、能连到哪里；表语义里这张表怎么读、
不适用于什么、要注意什么、还有哪些问题没人回答。`context` 一次把这些给出来，表语义只取查询用得上的部分：

```bash
scope-lineage catalog context out/ontology.json --semantics docs/ \
  --concept 客户 --table demo_dwd.dwd_party_customer_info_df \
  --column demo_dwd.dwd_party_customer_info_df.gender_cd
```

| 选项 | 给出什么 |
| --- | --- |
| `--concept`（id、去掉前缀的 id、名称、同义词或术语；或指标的 id、去掉 `metric:` 的 id、名称或术语） | 定义、标识符、表现表、它和它的属性、标识符、关系上的约束、指标的完整定义（度量与绑定列、聚合、过滤、时间窗、维度、可加性、单位、所引约束的原文，有 `notes` 时带上）；没有概念对上的词再按指标找，给出指标所在的概念，这个指标排在第一条，`via_metric`（`{id, name}`）写明由哪个指标找来 |
| `--table`（`库.表`） | 目录侧：承载的概念、粒度列与来源、时间形态与刷新（文本的「刷新」一行后面加上表语义写的周期，「表语义写的周期」）、带角色的时间列、记录范围、每个外部标识符列能连到哪张表的哪一列（`joins`，带语料里见过的 JOIN 及其位置：只留涉及这一列的样例 JOIN——产出任务内部的按它填的列判断，目录表之间的按 JOIN 两边判断——，同一份证据不管几条关系都带着只出一条，`relations` 列出这些关系；`count` 取 build 写的 `by_column` 里这一列的次数，没留下样例的列只写次数；`by_column` 出现之前 build 的文档，样例齐全时数这一列的样例，样例被截断时写明有几次没留样例（`unsampled`）、是否涉及本列没有记录——本列一个样例都没有时，一行写出关系的次数（`relation_count`）——重新 build 可知）、约束、概念上的指标名、证据与目录的矛盾；表语义侧（`semantics`）：是什么、一行是什么、怎么取数、范围及其引用的规则（带 SQL）、适用与不适用、注意事项、待确认问题（已回答的带回答）、读这张表的下游任务与表、每列一行的字段一览；另有本表的上游（`upstream`，见下文「上游与同源」） |
| `--column`（`库.表.列`） | 目录侧的绑定（指向什么、定义、绑定到属性的列带属性的 `type`——标识符、技术列、未映射列没有类型，不打印——、单位、码值、取值方式、时间角色、血缘表达式，所绑属性有 `notes` 时带上，打印「备注：…」）；表语义侧这一列的含义、加工、分支、码值、空值含义、注意；以及点名这一列的表级注意与待确认问题（已回答的带回答） |
| `--columns`（`列[,列...]`） | 和 `--column` 一样，但只写列名、逗号分隔，列属于 `--table` 点名的表；要求至少一个 `--table`。只有一个 `--table` 时每个列名都算它的。有几个时，光写列名的归到每张有这一列的请求表（目录在这张表上绑定了它，或这张表的表语义文档写了它；不分大小写），`表.列` 钉在同名的那张请求表上，`库.表.列` 照写；已请求过的不再重复 |
| `--brief` | 简版 `--table` 包：目录事实、是什么、一行是什么、怎么取数、范围、适用、不适用、注意、待确认问题、被引用规则的文字都留着；字段只列名字、按类别分组（条目只留 `column` 和 `category`），被引用的规则不带 SQL，下游只写它写入的表（不写表时写任务名），文字里列前 10 张并写总数；一列能连三张以上对方同名列的表时，合成一行列出；关联列下两边的表都不在目录里的样例 JOIN 收成一句计数（`seen_outside_catalog`，「另有 n 条产出任务内部的连接证据两边的表都不在目录里」），涉及目录表的 JOIN 一律列出；同一个包里已有其表的字段，不再重复表级注意，改为指向表块 |
| `--focus` | 配合 `--column`/`--columns`：每张表的注意、待确认问题和被引用的规则只留点名所请求字段的那些，约束这张表怎么读的条目和未回答的问题照留；`semantics.focus`（`columns`、`left_out` 计数）写明略去了多少 |

`--table`、`--column`、`--columns`、`--concept` 都可重复，可混用。字段所属的表也用 `--table` 点了名时，字段全文就在同一个包里，
一次调用拿到表和查询要碰的字段：

```bash
scope-lineage catalog context out/ontology.json --semantics docs/ \
  --table demo_dwd.dwd_party_customer_info_df --columns gender_cd,register_time --brief --focus
```

`--focus` 按引用判断，不读正文：注意项靠 `refs` 里的 `column:<列名>` 点名字段，待确认问题靠 `about` 里的（不分大小写）。
一项都没点名字段的，说的是整张表，一律保留；一个字段都没被请求的表原样给出。约束这张表怎么读的条目不管点名哪个字段都留着：
`coverage` 类注意（表里收了哪些行，如源表的删除、状态过滤做没做）、点名粒度列（去重键）的条目、引用 `filter` / `dedup` 规则的条目；
未回答的待确认问题也一律留着（已回答的照旧按 `about` 留或略）。规则自身不带字段引用，所以只要还有范围行或留下的
条目引用它就留着，只在引用它的条目都被略去时才一起略去。略去了东西时，文本写一行
`聚焦 …：另有 N 条注意 / 规则 / 待确认问题未列出（去掉 --focus 看全部）——注意 n 条、规则 n 条、待确认问题 n 条，都只点名其他字段`；
一条都没略时写 `聚焦 …：注意、规则、待确认问题都已列出，没有略去`。包里写着「另有 N 条未列出」时，不能据此说目录「没有」。
`--focus` 不改概念和 `--column` 的回答；`--brief` 不改概念，在 `--column` 里只收短别名、区别和借来的取值（见下）。表语义文档里的出处（`sources`、`confidence`）和加工步骤不进包：它们说明
表是怎么做出来的，不是怎么查；下游和上游留着，因为「改了它会影响谁」「这两张表是不是同一份数」是对着表问的。

**上游与同源。** 每张表多一项 `upstream`（文本在「目录」之后一节 `## 上游`）：本表从哪些表加工而来，一张表一条。来源有两处：
血缘证据的 `upstream_tables`（本表生产语句读的表）和表语义写的上游行；每条的 `evidence` 写明出自哪一处（`lineage`、`table_semantics`），
表语义写了时带 `role`（主表、补充字段、过滤、去重、合并分支、查找、其他）和 `provides`（`--brief` 不带 `provides`），`in_catalog`
说它在不在目录里。别的目录表的血缘证据也读这张上游表时，带 `also_read_by`，文本写一行 `- 同源：<表>、<表> 也读 <上游表>`。
两张请求的表读同一张表时，它们的关联一节多一项 `same_source`，文本写 `- 同源：两表都读 …（血缘证据）`。两处都没有记录时文本写
「血缘证据和表语义都没有记录本表的上游表。」；目录没有血缘证据时表上多一个 `lineage: false`，文本说上游不知道。只用目录和表语义已有的事实，
不推断。要反过来问「谁读这张表」，用 `catalog query <O> readers <库.表>`。没有表语义文档的表，`semantics` 是 `{"present": false}`，文本写「本表没有
表语义文档」——读者要能分清「没有要注意的」和「没人写下来」。只在表语义里有、目录没绑定的列照样能用
`--column` 查到，`catalog` 一项为空。

**已回答的问题带着回答。** 表语义里 `status` 为 `answered` 的问题（比如用 `semantic confirm` 写回过的），在表和字段两处都多带
`answer`、`answered_by`、`answered_on`（文档里有哪项带哪项）；文本在问题的下一行写 `  - 回答：…（回答人，日期）`。没回答的问题
和原来一样。回答留在「待确认问题」里，不另起一节；已回答的问题在 `--focus` 下按 `about` 留或略，略去的条数照旧计。

**定义没定时也用得上的三项。** 目录写了才有，所在条目没确认过的都标「（目录草拟，未经确认）」，JSON 里列在 `unconfirmed`：

- 字段的 `synonyms`（别名）和 `contrasts`（与哪个度量有什么区别）。区别写在哪一边，两边的字段都显示；写在对方上的带 `said_by`，
  文本写「（写在对方上）」，读的时候注意那句话是从对方的角度说的；
- 字段的 `repeats_over`，以及表上的 `repeats`（按重复的列分组，每组列出度量列；`--brief` 也保留），以及指标的 `measure.repeats`
  （它的度量在哪些表上会重复）。文本写「只在 … 上不同的几行存的是同一笔数，直接相加会重复」；空列表写「已核对：不同的行存的不是同一笔数」，
  没确认过而粒度又不可靠时改写「这张表的一行由哪几列确定没有证明 … 相加前自己核对」，并带 `row_unproven`
  （实测过重复的还带 `duplicate_groups`，几组重复写在文本里）；属性是 `non_additive`（天数、费率）的，说「取其中一行，这个值本来就不能
  相加」，不说再加（字段上 `repeats_additivity`，表和指标上 `additivity`）；
  目录没写的什么都不说，不能当成「不重复」。

`--brief` 时别名最多 5 个、区别最多 3 条，其余写个数（`synonyms_more`、`contrasts_more`）。

**本列没有读到取值时，看同一属性在别处的取值。** 一列没有任何实测或观测的取值、而同一个属性在别的表上绑的列有，字段多一项
`values_elsewhere`：`[{column, complete, when, values, more?, readers?, shares_none?}]`，文本写明来自哪张表哪一列、本列没有读到、是否适用于本表没有证明。
它只是写条件前先去查本列的线索，不是本表的取值：不写进 `measured` / `seen_values`，`check-sql` 与 `query value` 都不认它。
只在存法相同的列之间借（`holds`、`lang`、码值集相同，两边的 `code_map` 不冲突）；度量、时间和自由文字不借。列全了的排在前，
其次是读了全表的，再其次是读的人多的表；最多两列、每列 12 个值，`--brief` 一列 8 个，其余写个数。列出的两列没有一个相同的值时，
后一项带 `shares_none`，文本写明各表收的取值不同。

**度量的单位对照材料。** 带 `--semantics` 时，`measure` 类属性的单位——列的绑定上的，以及以它为度量的指标上的（`--concept`
给概念或指标）——要和表语义对照。按属性判断：它所绑的列里只要有一列在其表语义文档里有 `unit`，单位就算有依据，照原样打印。
否则绑定或指标多一个 `material_unit`：有单位时是 `{"given": false}`，打印 `单位：<单位>（材料未给，目录所填未经确认）`（目录填的，
没人确认过）；没有单位时也是 `{"given": false}`，打印 `单位：材料未给`；目录没有单位、材料却给了的，是
`{"given": true, "units": [...]}`，打印 `单位：<单位>（目录未填）`。所绑的列没有一列有表语义文档说明的属性不作判断。
`doc_format` 仍是 `catalog-context/1`。标了材料未给单位时，属性或指标 `notes` 里的「待 owner 确认：单位」一句说的是同一件事，打印的备注里
去掉这一句，其余句子照留。不带 `--semantics` 时不对照，没确认过的单位读起来和确认过的一样：取指标时也带上 `--semantics`。

```text
# 表 demo_dwd.dwd_party_customer_info_df

## 目录
- 承载概念：客户（concept:customer），表的种类 core
- 粒度：customer_id（proven）
```

**表下面的约束从哪来。** 一张表下面列的是它所属概念上的约束，每条约束来自它 `rules` 点到的表，或它的 `evidence`、表达式引用的表
（`tables`；`catalog query table`、`scopes.md`、概念页用的是同一个判据，只算目录里的表）。在这张表下面，每条约束按第一个成立的
关系标出 `relation`：`this_table`（本表是来源之一）；`upstream`（某个来源在血缘证据里是本表的上游，经目录里的表逐跳往上找：本表的行
若就是从这张表来的，条件已经带进来；本表若只是关联它补字段，条件不适用——证据分不出是哪一种，所以文本两种都写，并注明来源表）；
`downstream`（是下游表加工时才做的，本表没有做）；`unrelated`（没有血缘关系，是否对本表成立不知道）。来源里既有上游表又有读本表的表的，
列在上游，并用 `also_downstream` 注明读本表的那些。来自上游的 `unique` 约束单列一句：本表的粒度可能不同，唯一性不一定还成立。目录没有血缘证据时，
只有 `this_table` 和 `other_table` 两种。文本每种关系一段，每条注明来源表。来自其他表、针对本表没有绑定列的属性的约束不列，只计数（本表规则带出的约束一律列出，这一段与 `catalog query table` 列的一致）
（`constraints_unbound`，`{关系: 条数}`）。`unrelated` 里只来自一张表、写在概念上的 `derivation`（那张表自己某一列怎么算）
也不列，只计数（`constraints_unrelated_derivations`，整数），文本在那一段末尾写「另有 n 条是那些表自己的列的算法，未列出；按概念查看可列出全部」；
本表或来源表的血缘证据里有不带库名的表名（血缘可能在这里断了）时不省略。过滤、门槛、唯一等其他种类照旧列出。一张表都没点到的约束照旧列出，不带这些键。`--concept` 的每条约束也带 `tables`。

**两张以上的表：怎么关联。** 给两个以上 `--table` 时，包里每对请求的表多一项（`links`，文本在各表之后多一节
`# 关联 a ↔ b`），agent 不用自己去推关联列、哪一侧会放大行数、各要哪些过滤：

```bash
scope-lineage catalog context out/ontology.json \
  --table demo_dwd.dwd_lending_loan_df --table demo_dwd.dwd_lending_loan_status_his
```

- **有依据的关联列对**（`pairs`）：目录支持的两表之间的列对——两列是同一个标识（`basis: identifier`），或语料里
  见过正好这一对的 JOIN（`basis: seen_join`，带上关系）。这就是 `check-sql` 判 `join_not_recorded` 的同一个判断，
  出自同一个共用模块（`render/catalog_joins.py`），给的建议和做的检查不会对不上。
- **平台怎么连**（`platform`，只在构建带过 `--table-profiles` 时有）：每对有依据的列写 `platform_tasks`（几个任务这样连），
  `platform` 写连接这两张表的任务总数 `tasks` 和平台用过、目录没有依据的列对 `unbacked`。任务数只说明大家怎么连，
  不证明含义，也不证明一对几；没有依据的列对不进骨架。
- **每个键几行**（`sides`）：每张表，骨架的关联列是否覆盖它记录的粒度——`one`（每个键一行）、`one_once_filtered`
  （没覆盖的粒度列是快照表的分区列或拉链有效期列，由下面的过滤钉住）、`several`（点名没覆盖的粒度列：对另一张表的列
  SUM / COUNT 会重复计数），目录没记录粒度时是 `unknown`，不猜。
- **要过滤的列**（`filters`）：`snapshot` 表的分区列（每个分区一份全量，只取一个）和拉链表的有效期列，分组与 `check-sql`
  的 `missing_partition_filter` 相同；`inner_snapshot` 写 `copies: many` 的列另成一组。写 `unknown` 的不当过滤，骨架里用一行注释提醒。
- **不当过滤的分区**（`partitions`）：分区不是一份全量的表，每张一条 `{table, columns, reading, period_columns}`。
  `incremental` 表的 `reading` 是 `write_batch`——分区是首次写入这行的批次，不是事件发生的日期，读一段时间要跨分区读；
  表现的 `time` 是 `zipper`、`unknown` 或没写时是 `unstated`。`period_columns` 是绑定为 `time_role: event_time` 的列
  （没有就取 `business_date`）。文本用一行说明，骨架不给这些表写分区条件。
- **SQL 骨架**（`skeleton`）：`SELECT * FROM a JOIN b ON … WHERE …`，占位值是字符串（`'<dt>'`、`'<as_of_date>'`、
  `'<period_start>'` / `'<period_end>'`），所以能解析；每条提醒一行注释。`write_batch` 的表有一行注释说明分区是写入批次；
  正好有一个时段列时，在它上面写 `列 >= '<period_start>' AND 列 < '<period_end>'`（有几个时只在注释里点名、不写条件；
  一个也没有时注释指向表的「取数」）。用普通的 `JOIN`，并注明关联方式由写的人决定。有依据的列对常常是不同的路径（主键和
  指向它的自引用、两个不同的当事方），所以不全部 AND 上：`ON` 取过半数平台任务用的那一对（有 4 个任务以上在用就照用；
  只有 2～3 个时，只有目录能看出它不比按粒度选的那一对更粗才用：不少碰粒度列，标识相同，或它标识的对象只属于一个对方，例如一笔借据只属于一份合同；看不出就不换，任务数照写），没有这样的一对时取同时碰到两侧粒度列最多的一对，再加上用的是未用过的
  列、并补上仍敞开的粒度列的列对（`in_skeleton`）；其余有依据的列对各写一行注释，按问题选用。
- **没有有依据的列对**：明说，不给骨架，`bridges` 列出与两张表都有有依据列对的目录表（只找一跳，只给表名；不找更长的路径）。

```text
# 关联 demo_dwd.dwd_lending_loan_df ↔ demo_dwd.dwd_lending_loan_status_his

- 目录支持的关联列对（与 check-sql 的判断相同）：
  - demo_dwd.dwd_lending_loan_df.loan_no = demo_dwd.dwd_lending_loan_status_his.loan_no：同一标识 借据号（id:loan_no）（骨架的 ON 用这一对）
  - demo_dwd.dwd_lending_loan_df.orig_loan_no = demo_dwd.dwd_lending_loan_status_his.loan_no：同一标识 借据号（id:loan_no）
- demo_dwd.dwd_lending_loan_df 一侧：粒度 loan_no；骨架的关联列覆盖了粒度，每个关联键一行
- demo_dwd.dwd_lending_loan_status_his 一侧：粒度 loan_no、start_date；骨架的关联列没覆盖 start_date，按下面的过滤钉住（分区取一个值、拉链取一个时点）后每个关联键一行
- 要过滤：demo_dwd.dwd_lending_loan_status_his 按拉链有效期列 start_date、end_date
```

```sql
-- 关联方式（JOIN、LEFT JOIN 等）由写 SQL 的人决定：目录不说明该用哪一种
-- b（demo_dwd.dwd_lending_loan_status_his）要按粒度里的 start_date（拉链有效期列）钉住（分区取一个值、拉链取一个时点）才每个关联键一行，否则对上多行
-- 另一对有目录依据的关联列：a.orig_loan_no = b.loan_no（同一标识 id:loan_no）；可能是另一条关联路径，意思不同，按问题替换或补进 ON，不要不加判断地 AND 上
-- 拉链有效期的开闭（> 还是 >=、未失效的结束日期怎么写）以表的约定为准
SELECT *
FROM demo_dwd.dwd_lending_loan_df a
JOIN demo_dwd.dwd_lending_loan_status_his b
  ON  a.loan_no = b.loan_no  -- 同一标识 id:loan_no
WHERE b.start_date <= '<as_of_date>'
  AND b.end_date > '<as_of_date>'
```

只给一个 `--table` 时没有 `links`。有分区列的表带 `partition`（`{columns, reading, period_columns}`，快照表的
`reading` 是 `full_copy`），「目录」一块在时间列旁边写明怎么读它：「每个分区一份全量，只取一个分区」、「写入批次，
不是事件日期，按事件时间列 … 过滤时段」，或目录没记录是哪一种（照「取数」读）。

`--json` 输出 `catalog-context/1`：`{"doc_format", "query", "concepts", "tables", "columns", "missing"}`，两张以上的表时多一个 `links`，
没找到的名字列在 `missing` 里；给了 `--brief`、`--focus` 时 `query` 里多出 `"brief": true`、`"focus": true`，
`--columns` 在 `query.columns` 里写成 `库.表.列`，排在 `--column` 之后。
请求的表都没有的 `--columns` 列名在 `missing` 里只列一次，带上找过的表
（`{"kind": "column", "term", "tables"}`）；指标的 `on` 不是目录里的概念时写成
`{"kind": "concept", "term", "metric": {id, name}}`。退出码：`0` 至少找到一个，`1` 一个都没找到，`2` 一个选项都没给、
`--columns` 没给 `--table`、`--focus` 没给字段、文件或 `--semantics` 目录读不了。

## SQL 检查：`catalog check-sql`

`search` 和 `context` 告诉 agent 该查什么，但它写出来的查询一直没人检查。`check-sql` 用血缘解析器解析
SELECT 语句，以及 `INSERT ... SELECT` 和 `CREATE TABLE ... AS SELECT` 里的查询（写入的表不算读取）（同一方言、同样的文本修复、同样的限定；CTE、子查询、UNION 分支和表别名都解析到物理表），
再和构建好的本体比对：

```bash
scope-lineage catalog check-sql out/ontology.json query.sql
echo "SELECT l.loan_no FROM demo_dwd.dwd_lending_loan_df l" | scope-lineage catalog check-sql out/ontology.json - --json
```

每条规则只在目录和查询合起来能定下来时才报；定不下来时不说，或只给 `info`：

| 规则 | 级别 | 什么时候报 | 什么时候不报 |
| --- | --- | --- | --- |
| `table_not_in_catalog` | info | 一张物理表在目录里没有表示 | 表有表示（CTE 名不会被当成表） |
| `unknown_column` | error | 一列没有绑定，而这张表的列是全的：表卡计数 `evidence.representations[t].declared_columns`（`build --tables`）存在且等于绑定列数 | 列有绑定；不能确定这张表的列是全的（此时报 `column_unchecked`） |
| `column_unchecked` | info | 一列没有绑定，而目录只绑定了这张表的部分列，或这张表没有表卡 | -- |
| `join_not_recorded` | warning | 按两次读取之间的一个 JOIN 整体判断（JOIN ON，或 WHERE 里跨两个别名）：它的等值条件里没有一对绑定同一个标识（`identifier` / `foreign_identifier`），也没有一对在语料证据记录的 JOIN 里；一条发现列出所有被问到的列对和目录在这两张表之间记录的关联 | 至少一对有记录（其余的如日期、环境只是收窄关联）；某一对有一侧对不上唯一的物理列，或目录没有绑定它 |
| `join_differs_from_platform` | info | 一个 JOIN 有目录依据，用的却不是过半数平台任务连接这两张表时用的那一对（就是取数包骨架选的那一对，只有 2～3 个任务时同样要不更粗）；消息写出两边的任务数 | 没有带过 `--table-profiles`；没有过半数的列对，或只有 2～3 个任务而目录看不出它不更粗；这个 JOIN 含有那一对，或含有任务数一样多的另一对 |
| `missing_partition_filter` | warning | 读一张带 `time_role: partition` 列的 `snapshot` 表（每个分区一份全量），或拉链表的 `valid_from` / `valid_to` 列，而整条语句里没有任何能追到这次读取的 WHERE 或 JOIN ON 谓词用到这一组的任一列 | 这一组的任一列出现在能追到这次读取的谓词里（经过 CTE 也算）；表没有这类时间角色；`incremental` 表的分区（写入批次：读一段时间要跨分区）、拉链表的分区、`time` 为 `unknown` 的表的分区 |
| `fan_out_unaggregated` | warning | 对直接读的表 A 的列做 SUM 或 COUNT（非 DISTINCT、非窗口），而同一个 SELECT 里直接读、与 A 关联的表 B 有记录的粒度，关联列加上 B 被谓词钉住的列覆盖不了它；只看 B，A 自己的粒度无关 | B 的粒度被关联列和钉住的列（拉链的有效期钉住开始日）或 GROUP BY 覆盖；B 先在子查询里聚合过；SEMI / ANTI JOIN；`COUNT(*)`；B 没有记录粒度 |
| `measure_repeated` | warning | SUM 的列，绑定上的 `repeats_over` 列出了某些列（只在这些列上不同的几行存的是同一笔数），而其中有列既没限定成一个值、也没按它分组，加总前也没把行收成每笔一行；子查询只是没带出这一列、没有去重，行数不变，照样报 | 限定成一个值；按它分组；先在子查询里 GROUP BY 掉它，或不带这一列 SELECT DISTINCT（UNION 去重同样算）；MAX / MIN、COUNT、SUM(DISTINCT)、窗口聚合不判 |
| `measure_repeat_unchecked` | info | 四种情况。粒度里除了自己的对象还有另一个同类对象（绑定带 `self_reference`，如转成的那笔借据），`repeats_over` 没写，而查询完全没提到它，或只按两个对象合起来每组取一行：这笔数可能属于另一个对象，被指向它的几行重复存着；列出那一列（`catalog.linked`），请作答者先看列说明写的是哪一侧的数，再给两段 SQL：直接相加，和每个对象只算一次（`catalog.keys`，顺带数组内 MIN 和 MAX 不相等的组）。有 `repeats_over` 但定不了：这一列上有读不出取值的条件或分组，或路上有窗口函数。没有 `repeats_over`（不知道会不会重复）：粒度里除了标识还有既不是时间也不是度量的属性列，而查询完全没提到它；消息说明表的一行是什么，先请作答者分清这些列里哪些本来就把数分开（如第几期：全是这样的，直接相加就对），拿不准的再给出每组只算一次的写法（`catalog.keys` 加上把数分开的列），和直接相加各给一段 SQL。给了 `--semantics`、这样的列不止一个、平台也没有测出行键重复，而这张表的文档里有一条 `open` 的问题在问行怎么分开（`about` 同时点名对象标识和这些列中的一列）时，列出问题编号（`catalog.questions`），不再允许凭列名认定，两段都要给，并直接写出可用的分组。平台实测目录记的行键有重复（`key_uniqueness` 为 `duplicates`），而行原样进了 SUM：消息给出组数（`catalog.duplicate_groups`）和两种可能——粒度漏了一列、直接相加是对的，或同一笔存了几行——以及分辨两者的核对写法；用 `ROW_NUMBER` 按这个键（或更粗）每键只取一行的也提醒（`catalog.kept_one_row`），因为粒度漏列时会少算；改按键以外的列每组取一行的同样提醒（`catalog.kept_by`），那等于认定它才是行键，键和别的列一起编号的不提醒；键有空值的不算 | 同一列已报上一条；没有 `repeats_over` 时：`repeats_over` 为空数组（已知不重复）、已确认的 `additivity`（`additive` / `semi_additive`）或对它求和的已确认指标、粒度全是标识、那一列绑定为 `technical`、查询里有任何用到它的条件或分组、表登记为报表 |
| `report_view_not_fixed` | warning | 对登记为报表的表的列做 SUM、COUNT 或 AVG，而它有几种排法（`fix`），查询没有固定成其中一种 | 该列被固定成一个值，或按它分组 |
| `report_rows_overlap` | warning | 同样的聚合把不在同一个 `additive_rows` 组里的行加在一起；列出这些行和可用的条件 | 选中的行都在同一组里，或只有一行；按行所在的列分组；DISTINCT、窗口、MAX / MIN |
| `report_rows_unchecked` | info | 本来会报上面两条之一，但该列上还有读不出取值的条件或分组（函数、子查询、与别的表关联） | -- |
| `code_value_unknown` | warning | 绑定或属性列出了码值的列，用 `=` 或 `IN` 与不在其中的字面量比较；列出可用的值，并说读过的分区里有没有它 | 值在列表里（`1` 与 `'1'` 相等）；码值集的值在查找表里；列存的是含义或代理键（`holds`） |
| `free_text_compared` | warning | 属性写了 `free_text` 的列用 `=` 或 `IN` 比较：别的写法会漏掉 | 用 `LIKE` 等别的条件；属性没写 `free_text` |
| `unreplaced_parameter` | warning | WHERE、JOIN ON、HAVING 或 CASE 的条件里还留着没替换的参数，写在函数里的也算。带引号的认：`${…}`、`$[…]`、`{{ … }}`、`#{…}`、`@@{…}`、`%(…)s`，或整个值就是 `$name`、`{name}`；没加引号的认 `${…}`、`{{ … }}`、`@@{…}`、`$name`、`:name`、`?`。一条语句报一条，列出每一处。自己要跑的 SQL 换成具体值；审查贴来的调度 SQL 时这是正常写法 | 参数不在条件里（取出来的值、表名、排序）。没加引号又带算式的参数（`dt = ${yyyyMMdd-1}`）和 `#{…}`、`$[…]`、`%(…)s` 会让整条 SQL 解析不了，报的是解析错误。同一个值不再按码值判断 |
| `placeholder_value_compared` | warning / info | 列用 `=` 或 `IN`（含 `NOT IN`）与占位值 `'待确认'` 比较：照写一行也取不到，或一行也没排除。这一列有含义已知的取值（码值、`code_map`，或字典、平台登记的维表解释过的实测值）时是 warning，并列出它们；没有时是 info | 占位注释后面跟的是真实取值 |
| `value_not_seen` | info | 目录没有列出取值的列，与读过的范围里没有的值比较；写明读的是哪些分区 | 没有一次读取看到了全部取值；列有码值（报 `code_value_unknown`） |
| `identifier_codes_unconfirmed` | warning | 按同一个标识关联的两列里，有一列的拼写写着 `codes_unconfirmed` | 两边是同一张表的同一列；拼写没有这个标记 |
| `partition_value_format` | warning | 分区列（`time_role: partition`）与日期字面量比较，字面量的格式（`yyyyMMdd` 或 `yyyy-MM-dd`）和表语义里这一列的格式不同：先看表语义里和这一列比较过的字面量（都是同一种格式时取它），没有字面量时看这一列自己那一条写的日期模式（只出现一种时取它） | 没给 `--semantics`；读不出格式或读出几种；字面量不像日期 |
| `inner_snapshot_added_up` | warning | SUM、COUNT 或 AVG 加的是 `inner_snapshot` 写 `copies: many` 的表的行，而区分各份的列没有限定成一个值，也没有按它分组 | 限定成一个字面量，或等于一个不读本查询其他列的表达式、子查询；按它分组；只列明细；MAX / MIN；窗口聚合不判 |
| `inner_snapshot_unchecked` | info | 同上，但定不了：这一列上有范围等读不出取值的条件；加的是算出来的列，或多个来源里说不清出处的裸列；COUNT DISTINCT；GROUPING SETS、ROLLUP、CUBE 的小计行没按它分组；窗口函数用到这一列（可能是在给每条记录取最新一份）；或目录写 `copies: unknown` | 同上；子查询只取这一列和分区列（只是查有哪几份）；同一张表已经报了上一条 |
| `pending_definition` | info | 查询里有一个 `待确认` 占位（见下文）；写在 `<列> <比较符>` 或 `<列> IN (` 之后时带上这一列落到的物理表和列 | 注释不以 `待确认` 加冒号开头；标记写在字符串里 |

完整的列清单在哪里：构建出的文档只以绑定的形式记录表的列，而目录可以只绑定一张表的部分列。说明一张表
共有几列的只有 `build --tables` 附上的表卡计数，没有它，`unknown_column` 从不断言某列不存在。
没有 `repeats_over` 时提示收得很窄：粒度有多列的表大多数求和是对的，逐条提示会让人不再看它。代价是按两个标识重复的数
（订单金额写在每个商品行上）和绑定为 `technical` 的列上的重复不会提示；要报出来，在绑定上写 `repeats_over`。
`missing_partition_filter` 只读 `time_role` 和表现的 `time`：绑定为 `technical`、没有时间角色的 `dt` 列，不论叫什么都不会被
当作分区列。目录把时间形态记成 `unknown` 的表，分区不报任何提示（`info` 也不报）：代理会把读到的每一行都当成要做的事，
一行说不清要不要分区条件的提示只会推它加上一个；这种情况由 `context` 说明照表的「取数」读。

```text
# 第 1 条语句
- 错误 [unknown_column] 表 demo_dwd.dwd_lending_loan_df 没有列 loan_amount：目录按表卡记录了它的全部 8 列。
- 警告 [code_value_unknown] demo_dwd.dwd_lending_loan_df.loan_status 与 '5' 比较，但目录列出的取值里没有它。可用的值：1=normal、2=overdue、3=settled、9=待确认，疑似核销。
```

`--json` 输出 `catalog-sql-check/1`：`{"doc_format", "statements", "tables", "placeholders", "findings"}`；每条发现带
`rule`、`severity`、`statement`（它在脚本里的位置，从 1 起）、所针对的 `table` / `column` / `alias`、中文
`message`，以及 `catalog` 里目录记录的实际情况（它的列、记录的关联、时间列、多的一侧的粒度、可用的值）。
完全不含查询的语句跳过。退出码：`0` 没有 error 或 warning（允许 info），`1` 至少一条 error 或 warning，
`2` 本体或 SQL 文件读不了、SQL 严格解析不通过（消息给出出错的行、列和附近的原文）、或其中没有查询。

### 待确认的占位

目录没有定义的业务词（什么算「接通」、哪些码值算「未触达」、一个类别怎么定），agent 按最有依据的理解写出能跑的条件，并在
查询里留一个占位，说明缺什么定义。占位是一条以 `待确认` 加冒号（`:` 或 `：`）开头的注释，写在谓词或值旁边，后面跟真实取值：

```sql
SELECT COUNT(*) AS cnt
FROM demo_dwd.dwd_party_customer_info_df c
WHERE c.dt = '2024-01-31'
  AND c.gender_cd IN (/* 待确认：性别码除 F、M、U 外还有哪些值 */ 'F', 'M')
  AND c.verify_status = /* 待确认：「有效客户」指已实名的客户吗；这里按已实名（1）算 */ '1'
```

`check-sql` 在结果的 `placeholders` 里列出每个占位（`statement`、`text`、`written`、`table`、`column`），并各给一条
`pending_definition`（info），不影响退出码。占位紧跟在 `<列> <比较符>`（`=`、`<>`、`!=`、`<`、`>`、`<=`、`>=`）或
`<列> IN (` 之后时，`written` 是写下的列名，`table` / `column` 是它经别名、CTE、子查询落到的那一个物理列；写在谓词前、值后、
`1 = 1` 旁或表达式之后的占位不归到任何列；同一个名字落到不同的表（或多源作用域里的裸列名）也不归。注释从词法记号流里读，
不从语法树读：sqlglot 把注释挂在附近的节点上（`/* … */ 1 = 1` 挂在整个 `AND` 上，`, /* … */ 'v' AS c` 挂在前一个投影上），
树说不出它挨着什么；记号之间的空隙只有空白和注释，字符串里的同样文字不会被读成占位。以 `--` 开头的行注释同样算。

## 待确认的定义：`catalog pending`

占位只活在一次对话里，同一个缺口下次还会遇到。`catalog pending` 把它们记进一个只追加的 JSON Lines 文件，交给目录负责人：

```bash
scope-lineage catalog pending add pending.jsonl --from-sql query.sql --question "一月底有多少女性和男性客户"
scope-lineage catalog pending add pending.jsonl --missing "注销的客户算不算" --question "上月新增客户数" \
  --table demo_dwd.dwd_party_customer_info_df
scope-lineage catalog pending list pending.jsonl --ontology out/ontology.json --semantics semantics/ [--json]
```

`add` 每个缺失的定义追加一行 `catalog-pending/1`：`--missing`（可带 `--term` 业务词本身、`--table`、`--column`、`--proposed`
提议的定义）记一行；`--from-sql` 给 SQL 文件里的每个占位记一行（归到列的占位记那一列和它的表，没归到列的记这条语句读的
所有表）。两种都要 `--question`（问题原文）；日期取 `--date`，不给时取当天（只在命令行这一处取）。已有的行从不改写。
`--gap-type term`（只和 `--missing` 一起用）把这一行标成「说法」：提问者的叫法对应目录里的哪个对象，`--proposed` 写
`叫法 = 对象 id`。它写进行里的 `gap_type`，`list` 的那一项也带 `gap_type`（没标的项不带这个键，输出和以前一样），文字输出多一行
「类型：说法」。确认后由负责人把它加进目录的 `terms`，工具不写目录。
退出码：`0` 已追加；`1` SQL 里没有占位，或有占位没写缺什么（什么都不写）；`2` 选项不对、输入读不了或 SQL 解析不通过。

```json
{"doc_format": "catalog-pending/1", "date": "2026-11-20", "missing": "性别码除 F、M、U 外还有哪些值", "question": "一月底有多少女性和男性客户", "tables": ["demo_dwd.dwd_party_customer_info_df"], "columns": ["demo_dwd.dwd_party_customer_info_df.gender_cd"], "source": {"sql": "query.sql", "statement": 1, "written": "c.gender_cd"}}
```

`list` 把缺的是同一个东西的行合成一项（文字经 NFKC、忽略大小写、合并空白后相等，不做模糊合并），按命中次数排序，列出
问到它的问题、涉及的表和列、提议的定义、记录日期和行号。给了 `--semantics` 时，标出表语义文档里 `about` 指向同一列的已记录
问题（及其 `status`）；给了 `--ontology` 时，标出目录里自己的名称、同义词、术语或 id 现在正好是这一项文字或业务词的对象——
负责人据此看哪些已经有了答案。它只记录和报告，从不改目录，也不判定定义。`--json` 输出 `catalog-pending-list/1`。退出码：
`0` 每行都读得了；`1` 有行不是 `catalog-pending/1` 条目（其余照样列出）；`2` 输入读不了。

```text
# 待确认的定义：4 条记录，3 项

## 1. 注销的客户算不算（2 次）
- 问到它的问题：一月底有多少女性和男性客户；上月新增客户数
- 涉及：demo_dwd.dwd_party_customer_info_df
- 记录日期：2026-11-20 至 2026-11-21（第 2、3 行）
- 表语义：这一项没有指明列，无法对照已记录的问题
- 目录还没有同名对象

## 2. 性别码除 F、M、U 外还有哪些值（1 次）
- 问到它的问题：一月底有多少女性和男性客户
- 涉及：demo_dwd.dwd_party_customer_info_df.gender_cd
- 记录日期：2026-11-20（第 1 行）
- 表语义已记录的问题：demo_dwd.dwd_party_customer_info_df q1（open）性别码值除了 F、M、U 以外，还会不会出现其他值？
- 目录还没有同名对象

## 3. 豁免（1 次）
- 问到它的问题：上月豁免了多少罚息
- 提议的定义：罚息减免记录
- 记录日期：2026-11-21（第 4 行）
- 表语义：这一项没有指明列，无法对照已记录的问题
- 目录现在有同名对象（核对是否已回答）：[概念] 豁免 concept:fee_waiver
```

负责人用 `reply` 回复一项，回复也是同一个文件里追加的一行，已有的行照样不改：

```bash
scope-lineage catalog pending reply pending.jsonl --missing "注销的客户算不算" \
  --reply "不算：注销的客户不进新增" --status answered [--by owner] [--date 2026-11-23]
scope-lineage catalog pending list pending.jsonl [--status active|open|answered|resolved|rejected|all]
```

```json
{"doc_format": "catalog-pending/1", "kind": "reply", "date": "2026-11-23", "missing": "注销的客户算不算", "reply": "不算：注销的客户不进新增", "status": "answered", "by": "owner"}
```

`--missing` 按 `list` 分组的同一规则对上一项（NFKC、忽略大小写、合并空白）；没有哪条记录是它时什么都不写，退出码 `1`。
`--status` 三选一：`answered`（给了定义，目录还没收进去）、`resolved`（目录已经有了）、`rejected`（不会给定义）；后两个关闭
这一项。`--reply`、`--missing`、`--by` 要写在一行里：空白、带换行或控制字符、超过长度（`--reply`、`--missing` 2000 字，`--by`
100 字）都拒绝，退出码 `2`，日期不对、文件读不了或写不了也是 `2`。回复不算命中：不加次数、不加问题、不动记录日期。

`list` 给每一项带上它最新的一条回复（按行号）和状态（没有回复是 `open`）；默认 `--status active` 不列已关闭的项，抬头下面说
另有几项已关闭。文本里每项多一行「状态：已答复（日期，回复人，第 N 行）：回复」，`--json` 的每项多 `status` 与 `reply`
（`{reply, status, by, date, line}` 或 `null`），报告多 `replies`（回复的行数）、`status`（这次的筛选）、`closed`（被筛掉的已
关闭项）。文件里没有回复时（且 `--status` 不是某个回复状态），文本和 JSON 与以前逐字节相同。格式不对的回复行和格式不对的
记录一样列为读不了的行（退出码 `1`），指向没有记录的项的回复也是。旧版本把回复行当成读不了的行。服务的问题看板把有回复的
待确认项算作「已回答」（回复自己的状态在 `reply` 里）；服务不提供写回复的接口，回复用命令行写。

## 以服务提供：HTTP 与 MCP

`search`、`context`、`query`、`check-sql` 与 `pending list/add` 也可以不经命令行、由一个常驻服务回答。服务放在本仓库的
[`service/`](../../service/README.md) 目录，单独打包（`scope-lineage-service`），核心包不因此多任何依赖。HTTP 服务只用标准库，默认只绑定
`127.0.0.1`；MCP 服务走 stdio，基于官方 Python SDK。两者调用的正是命令行所调用的函数（`scope_lineage.cli_catalog_answers`），所以同样的输入
得到的就是 `--json` 打印的那份 JSON；退出码的含义（找到 / 没找到 / 输入不可用）也一样保留。服务从不执行 SQL，唯一会写的是启动时给定的待确认文件；
文件在磁盘上变了，下一次请求就读新的，不必重启。

```bash
pip install -e . -e service
scope-lineage-service http out/ontology.json --semantics semantics/ --pending pending.jsonl
scope-lineage-service mcp out/ontology.json --semantics semantics/
```

HTTP 服务还在 `/` 提供一个只读的浏览页面（浏览器打开 `http://127.0.0.1:8765/`）：业务域、概念、指标和表；把一个概念的邻域画成关系图，每条关系附带
关联条件；一张表的目录信息与它的表语义文档并排；以及待确认问题看板（表语义文档里的问题和待确认文件里的条目）。列表一页一页地取，再大的目录也
不会整份发给浏览器。页面用的是 `scope_lineage.cli_catalog_answers` 里专为浏览准备的回答（`browse_index`、`browse_list`、`neighbourhood`、
`table_semantics`、`table_units`、`questions`），它们没有对应的命令：同样的事实在命令行里仍由 `query`、`context` 和 `render` 给出。
首页给出 `index.md` 的「用之前先看」摘要；带 `--semantics` 启动时，表清单每行带上「按表看」的几列：两者都出自写 `index.md` 的同一组
函数，数字与同一批表语义下 `catalog render --docs` 给出的相同；表清单默认按表名排列，读者可以选按其中一列排序。

看板上已回答的表语义问题同样带 `answer`、`answered_by`、`answered_on`。浏览页面若自己存着还没写回文档的回答和备注，可以把它们作为
`page_states` 交给 `context` 与 `questions`（命令行没有对应选项）：一个以 `(表, 问题 id)` 为键的映射，值是 `{"written": false}`
（页面叠加上去、尚未写回的回答），或页面备注 `{"kind", "reason", "by", "date"}`（可带 `choice`：`yes` / `no`；转问带 `to`）。
`kind` 为 `partial`（部分回答）、`deferred`（暂缓）、`redirect`（转问）的问题仍是 `open`，多一个 `page`；`invalid`（问题有误）、
`not_applicable`（不适用）的问题状态变为 `set_aside`（已搁置），也带 `page`。取数包的文本里，页面来的回答写成
`回答（页面填写，尚未写回）：…`，前三种备注跟在问题后面的括号里，已搁置的问题列在待确认问题之后，一行一条 `已搁置：…（理由）`。
看板只在给了 `page_states`（哪怕是空的）时接受状态筛选 `set_aside`；`all` 也包含它们，计数和概念分面照常跟着状态筛选走。
文档本身不加任何键；不给 `page_states` 或给空映射时，所有输出与不支持它时相同（已回答问题的回答除外）。备注挂在文档里已回答的问题上时
不起作用：以文档的回答为准。

页面也可以用结构化的值回答问题。`overlay_answers` 除 `question:<id>` 外只套页面能产生的三种形状：`summary.row` 且值恰为 `unique`
与 `grain_columns` 两键的对象、`column:<c>.meaning` 且值为文字、`column:<c>.code_values` 且值为单个 `{value, meaning}` 对象（不收列表：
列表会替换整列码值）；其他形状（观测、行的文字、带别的键的行对象）一律拒收，理由是 `ONLY_PAGE_TARGETS`。传 `indexed=True` 时每条拒收
多一个 `index`（条目在输入里的位置），调用方据此把拒收对回自己的记录（结构化目标不带问题 id）。叠加不分组：条目一条一条套，与
`semantic confirm` 相同。`page_states` 此时还接受 `(表, 槽位)` 键（`row`、`column:<c>.meaning`、`column:<c>.code_values:<值>`），
值只能是 `{"written": false}`；取数包给行标 `written: false`，给列标 `unwritten: ["meaning", "code_values:<值>", …]`（表下与点名的列下
都标），文本在行后加 `（页面填写，尚未写回）`，在字段一览的列后加 `（页面填写，尚未写回：含义、码值 'X'）`，点名的列在含义与码值行后加同样的
标注。不给槽位键时一切不变。

页面把一条记录的两个条目（结构化槽位与关掉问题的 `question:` 条目）当作一体：任一条被拒，两条都不叠加。`semantic confirm` 不是这样：
带 `--require-asked` 重放导出的文件时，问题若已改写，`question:` 条目对不上，而按列名定位的结构化条目照样生效。重放后要看 unmatched 清单。
服务的浏览页就这样回答（一句话之外的行粒度 / 列含义 / 码值）；回答文件、守卫与导出见 [service/README.md](../../service/README.md)。

以 `--ask` 启动时，页面还多一个问数面板：服务器上的模型按技能的 `catalog-answers.md` 步骤回答数据问题，只能用上面这些回答作工具；页面显示每一步、
SQL、每个条件的依据和每个待确认占位。缺口只在提问者同意时才记：模型没有写待确认文件的工具，占位旁的「记入待确认」由提问者点了才追加一行
（定义可填可不填；文件里已有同一缺口时不重复记，页面提示「已有人记过」）。它从不执行 SQL；它会产生费用，并把目录文字发给模型提供方，所以默认关闭。
`--ask-models FILE` 可以列出多个模型（Anthropic，或任何讲 OpenAI Chat Completions API 的端点，比如私有部署的模型），提问的人每题自选；
密钥从文件里点名的环境变量读取，文件本身不放密钥。详见 [service/README.md](../../service/README.md)。

## 起草：`catalog digest` 与 `catalog merge`

已经给一批表写好[表语义](table-semantics.md)（`table-semantics/1`）时，目录可以从它们起草，而不用每次写临时脚本：

1. `catalog digest` 把表语义浓缩成起草材料，并对照现有目录标出还没覆盖的表和列；
2. 人或模型据此起草概念与关系（`concepts/`、`relations`、`identifiers` 文件）；片段不能新增概念、不能改已有
   标识符，所以各组要用的新概念（事件连同它的时间属性）、新标识符和已有标识符的新拼写都在这一步写好；
   一组的表会引用的别组概念的属性（如外部标识列旁边的名称列、状态列）也在这一步建好。片段只给本组概念新增属性：
   目录里缺的别组属性写进片段的 `notes`，先绑成本概念的属性，合并后再改成 `foreign_attribute`；
3. 把表分组，每组写一个片段（`catalog-fragment/1`）：属性、码值集、约束、术语、每张表的表现与列绑定；
4. `catalog merge` 把片段合并进目录的一份拷贝，报告冲突，自动校验，并给出覆盖报告；
5. `catalog build` / `catalog render` 后交 owner 审读。

Agent 技能里的完整流程与片段提示词见 `skills/scope-lineage-ontology/references/catalog-fragment-prompt.md`。

### `catalog-fragment/1`

一个片段是一组表的起草结果。每个条目的形状与它要落进的目录文件**完全相同**（schema 里的条目定义就是目录
schema 的拷贝，有测试保证两者一致），所以合并只搬运条目，不做转换。下表「合并到」一列只写文件名的主干：已有的文件
保持它原来的格式（`.yaml` / `.yml` / `.json`），新建的文件与清单 `catalog.*` 同一种格式（见下文 `catalog merge` 第 4 步）。

| 键 | 内容 | 合并到 |
| --- | --- | --- |
| `doc_format` | `catalog-fragment/1`（必需） | — |
| `group` | 组名，小写字母、数字、`_`、`-`（必需） | 新表现写进 `mapping/<group>.*` |
| `attributes` | `{"concept:<id>": [属性, ...]}`，形状同概念里的 `attributes` | 该概念所在的 `concepts/` 文件 |
| `code_sets` | 码值集，形状同 `code_sets` 文件里的条目（码值在码值表里时写 `lookup`；定义在任务内的 `VALUES` / `CASE` 字典写 `values`，`evidence` 写任务名，不写 `lookup`） | `code_sets.*` |
| `identifiers` | 标识符，形状同 `identifiers` 文件里的条目；只在确实缺时新增 | `identifiers.*` |
| `constraints` | 约束，形状同 `constraints` 文件里的条目；只写有证据的 | `constraints.*` |
| `metrics` | 指标，形状同 `metrics` 文件里的条目 | `metrics.*` |
| `terms` | 术语，形状同 `terms` 文件里的条目 | `terms.*` |
| `representations` | 表现与绑定，形状同 `mapping/` 文件里的条目 | `mapping/<group>.*` |
| `reports` | 报表，形状同 `reports/` 文件里的条目 | `reports/<group>.*` |
| `notes` | 给 owner 的问题或冲突，文字列表 | 只在合并报告里打印 |

示例 [`examples/catalog-fragments/disbursement.json`](../../examples/catalog-fragments/disbursement.json)
给演示目录补上放款表（下面是节选）：

```json
{
  "doc_format": "catalog-fragment/1",
  "group": "disbursement",
  "attributes": {
    "concept:disbursement": [
      {"id": "attr:disbursement.pay_method", "name": "放款方式", "definition": "How the money reached the borrower.", "category": "descriptive", "type": "string", "code_set": "code:pay_method"}
    ]
  },
  "code_sets": [
    {"id": "code:pay_method", "name": "放款方式", "values": [{"value": "BANK", "meaning": "bank transfer"}, {"value": "WALLET", "meaning": "in-app wallet"}]}
  ],
  "representations": [
    {
      "table": "demo_dwd.dwd_lending_disbursement_di",
      "concept": "concept:disbursement",
      "kind": "event_detail",
      "grain": {"identifiers": ["id:disbursement_txn_no"], "source": "inferred"},
      "time": "incremental",
      "table_status": "active",
      "bindings": [
        {"column": "disburse_txn_no", "to": "identifier", "ref": "id:disbursement_txn_no"},
        {"column": "pay_method", "to": "attribute", "ref": "attr:disbursement.pay_method"},
        {"column": "remark", "to": "unmapped"},
        {"column": "dt", "to": "technical"}
      ]
    }
  ],
  "notes": ["remark holds free text; is any of it a business attribute?"]
}
```

Schema 在 `scope_lineage/schemas/catalog-fragment.schema.json`。

### `catalog digest`

```bash
scope-lineage catalog digest out/semantics [--catalog examples/catalog-demo] \
  [--lineage out/lineage [--schema examples/metadata]] [--tables out/tables/tables.json] \
  [--only demo_dwd.dwd_party_customer_info_df ...] [--packets out/packets] \
  [--confirmations out/confirmations] [--leads] --out out/digest
```

读目录下每份合法的 `table-semantics/1` 文档（确认文件等工具自己的文档跳过；不合 schema 的文档跳过并在
stderr 说明），按表名排序写出 `digest.md` 与 `digest.json`（`catalog-digest/1`）。每张表一段：

- 一句话说明、文档写的概念与表现类型；
- 行含义、粒度列（及来源、是否唯一）、时间语义（`snapshot` / `incremental` / `zipper`）与取数方式、记录范围；
- 标识列、外部标识列、状态列、时间列、度量列、描述列（各带含义，有码值时带码值；`digest.json` 里文档有时还带
  `derivation`（几个写入分支口径不同时是 `branches`：`[{branch, text}]`）、`null_meaning`、`watch`，给 `--tables`（`scope-lineage tables` 写的 `tables.json`）时带物理类型 `type`），技术列只列名；
- 表的 `rules`（`[{id, kind, text}]`，`digest.md` 里是 `- Rule r1 (filter): ...`）；承接某条规则的约束在 `rules` 里写 `<库.表>#<id>`；
- 由哪些表加工而来（带角色）、被哪些表读取；要注意的点（`watch`）与未回答的问题；
- 已回答的问题连同答案（`answered_questions`：`[{id, text, answer}]`，有记录时带 `answered_by`、`answered_on`；
  `digest.md` 里是 `- Answered q1: <问题> -> <答案> (<谁>, <日期>)`）。没有已回答问题的表没有这个键，也没有这一行。
  只认写进文档的回答（`semantic confirm`）：浏览页记录文件里还没写回的回答不读。

给 `--catalog` 时，开头多一段「目录覆盖」：没有表现的表，以及已有表现的表里没有绑定的列（表名忽略大小写与
catalog 前缀）；某个码值集 `lookup` 所指的表算「码值来源」（`code_set_sources`：表 → 码值集 id），不算没有表现的表；
每张表的段落末尾也标出它在目录里的情况。

两张以上的表在列的文字里点名同一张维表（`dim.dim_x[key]`、`dim.dim_x.key`）时，多一段「Dimension tables the columns name」，
`digest.json` 里是 `dimension_references`（`[{table, key, spellings, columns, tables}]`）：这些列存的是同一类对象的键，是概念的线索。
读的是文档的 `meaning`，以及材料包和 `--table-profiles` 里的列注释与长说明。日期维表、带条件的通用码表（`[type=…]`）、多列组合的维表
不列；键相同、名字只差几个字母的算一张，`spellings` 列出各种写法。没有就没有这个键。输出是确定的：同样的输入，逐字节相同。

`packet_stale`（按另一版材料包写成）、`invalid`（`semantic validate` 有检查失败）或没有材料包的文档照常进摘要，
但与 `semantic render` 一样在 stderr 按标记各打一行点名：对照 `--packets`（不给时用文档目录旁边的 `packets/`，
存在才读）判定；没有材料包时打印一行说明没有检查。`invalid` 按 owner 的确认判定，与 `semantic validate` 的第 3、4 项
相同：`--confirmations` 是一个 `semantic-confirmations/1` 文件或放这类文件的目录（不给时用文档目录旁边的
`confirmations/`，存在才读；读到时 stderr 打印一行）。产出和退出码不变。

给 `--leads`（要同时给 `--catalog`）时，另写 `answer-leads.md` 与 `answer-leads.json`（`catalog-leads/1`），是起草 `synonyms`、`contrasts`、
`repeats_over` 时读的材料；`digest.md`、`digest.json` 不变。目录里要已经有这些属性和绑定，所以一般在合并之后对着合并结果跑：

- `names`：同一个属性，各列的说法与它的名称不同的，逐个列出说法和出处（给了 `--tables` 取列注释，否则取表语义含义的开头）；
  只多出空格、标点、「的」或括号里的说明的不列；说法已经是别的属性的名称或别名的，写出是哪个（`names_also`，同一概念的排在前面）；
- `alike`：名称相同、又没有 `contrasts` 说明区别的几个度量，各自的概念、定义、口径、单位、所在的列和那些表的一行是什么（`rows`）；
  给了 `--table-profiles` 时还写出哪些列在实测的分区里整列只有 0 或空（`without_number`）；
- `repeats`：粒度由几列组成的表（技术列和分区列不算），它的度量列有哪些与重复有关的事实：经哪个 JOIN 按哪些键带进来（给了 `--lineage`）、
  取自哪张粒度更粗的表、表语义里提到重复或展开的原文；没有找到事实的度量只列名字（`nothing_said_of`），
  表语义没写来源列的（多半是常量，`no_source_column`）和不可加的（`not_added_up`）分开列。表语义说粒度是否唯一写在 `grain_unique`，
  平台实测写在 `measured`（给了 `--table-profiles` 才有），一行由哪几列决定有没有依据写在 `rows_proven`（没有依据的写出为什么，这张表不写
  空列表）；同一度量还在哪张粒度更粗的表上写在 `coarser_tables`。粒度只有一列、实测却有重复的表也列出来：它的粒度少了列。
  表语义的粒度里有目录没写的列时另给 `catalog_grain`：`repeats_over` 只能写目录粒度里的列。

每条都写出处，不下结论：注释可能写错，同名的可能本来就是一个，粒度更粗的来源也可能已经按行拆开。已经填了的不再列。

给 `--lineage`（一个 `lineage.json`，或在其下递归查找的目录，与 `catalog build --lineage` 相同）时，每个列出的列
还会按写这张表的语句说明：它的值经过哪些被关联的输入读出、这些行按什么常量条件挑出——也就是写码值集
`lookup.filter`、绑定 `code_sets` 的顺序与绑定 `holds` 所需的事实，起草时不必为此回头读 SQL：

- `lookups`：值经过的被关联输入，按表达式读它们的顺序排列（`COALESCE(d1.x, d2.x, a.c)` 回退的参数顺序）。每项是
  `{table, where, reads, key, rule}`：`table` 中 `where` 每一列都等于其字符串字面量的行、读这些行的 `reads` 列、
  被关联输入一侧的物理关联列 `key`（一对键一项，按键对顺序；JOIN 比较的是表达式、说不出列时不写，不猜），
  以及血缘里这个 JOIN 的逻辑块 id；
- `fallback`：同一个值回退到的、不经查找的物理列（`COALESCE` 末尾的原码），只与 `lookups` 一起出现，且只列与某个
  查找同来源的；
- `lookups_by: "source"`：这一列由几个来源写入（几个 UNION 分支，或写这张表的几条语句），各来源分别读：每项
  `lookups` 带 `source`（一条语句写全部来源时是 UNION 分支的作用域 id，否则是 `<任务>/<语句>`，分支再拆时加
  `/<分支>`），只有同一来源内部的查找才有回退顺序。只有 UNION 上方没有把几个输入合成一个值的表达式时才按分支拆：
  主输入是 UNION CTE 的 `COALESCE` 仍是一次回退；被关联输入里的 UNION 就是那一个输入，不算来源。键名与目录的
  `code_sets_by: source` 对应；
- `other_sources`：与 `lookups_by` 一起出现，`{来源: [库.表.列]}`，是没有查找的来源直接存的物理列——不是回退。
  只把目标表自己的列原样带下来的来源，带的是别的来源写的值，不列出；
- `key_of`：本身没有 `lookups` 的列，是哪些读取的关联键，`{table, where, key, rule, read_by}`，`read_by` 是同表里经这个
  JOIN 读值的列；`read_by` 为空（`read by no column`）的是死关联或只用来过滤行，不是码值集的证据，起草时
  不为它建码值集——码值集只为有列读取的 `where` 组合建。顺序取这些列回退的顺序，不取 JOIN 书写顺序；两列回退顺序相反时保留 JOIN 顺序，并用
  `key_of_order: "unknown"` 标明。
- `joined_in`：只在度量列上，这个值从哪些 JOIN 的右侧带进来，一项一个 JOIN：`{rule, keys, fan_out}`，`rule` 是血缘里
  这个 JOIN 的逻辑块 id（与 `lookups[].rule` 同一套编号），`keys` 是它的左侧连接键沿直传对到的**本表**列名，`fan_out` 是
  按这条语句自己判定的放大状态（`safe` / `risk` / `unknown`，不读表卡片，可能比材料包保守）。只记第一层聚合之上的
  JOIN（聚合之下的被聚合折叠）；连接键有一个对不到本表的列就不写这一项；几条语句写同一列时各写各的，并带
  `source`（`<任务>/<语句>`）。不比较、不按 `fan_out` 过滤：键没盖住这张表的行粒度时，同键的多行带同一个值，比较由
  `catalog_check.py` 做。md 写 `joined in through <rule> on <键> (fan-out: <状态>)`。起草时，键没盖住粒度、确实重复的，
  在这一列的绑定上写 `repeats_over`（粒度里不在键里的那些列）；粒度没有全写成列、说不出是哪些列时，才在度量属性的 `notes` 写
  「在 <库.表> 里同 <键> 的多行带同一个值，按 <键> 每组取一行后再加」。`additivity` 不为此改——这个值在它自己的粒度上仍然可加，
  错在按本表的行相加。读 SQL 判断不重复、这张表的粒度又有依据（实测唯一，或 SQL 证明）的，绑定写 `repeats_over: []`，或在 `catalog_changes.md` 写 `<属性 id> repeats skip: <理由>`。
  `catalog_check.py --digest` 的 `measure_repeats_within_grain` 报这几样都没写的 `additive` 度量属性；

什么算：只有经 JOIN 进入（或途经被关联的子查询 / CTE）的值才有条件；条件是与字符串字面量的单个等值比较，
写在 JOIN 的 `ON` 里、被关联子查询 / CTE 的 `WHERE` 里，或同一查询 `WHERE` 里限定被关联别名本身的位置。
数值（`rn = 1`）、`${…}` 参数、`IN` 列表与分区列上的比较都不算：分区的判定与材料包相同，给了 `--schema` 按其
分区列，否则按血缘的分区标记与 `dt`/`ds`/`pt`/`p_date` 名字规则。没有这种条件的 JOIN 只是补字段，不列出；
值来自内联 `VALUES` 列表或其他非表来源的也不列出。措辞是中性的——「读 <表> 中 <列> = '<字面量>' 的行」——
因为同样的形状挑出角色、语言或行版本的次数不比挑字典类型少。同时给 `--catalog` 时，表与 `where` 恰好等于某个
码值集 `lookup.table` 与 `lookup.filter` 的读取加上 `code_set: <id>`，`reads` 是该码值集的含义列或代理键列时
加上 `reads_as: "meaning"` / `"key"`。读取给出了 `key`、而 `key` 不含该码值集的 `lookup.code_column` 时——按存下的含义
反查回码——它不是这个码值集的翻译：不写 `code_set`，改写 `code_set_mismatch: {code_set, code_column}`（md 写
`code set <id> looks up by <列> (reverse lookup?)`）。没有 `key` 的读取照旧按表与 filter 打标签。

粒度列或 `identifier` 类别的列上的 `key_of` 项加上 `keyed_by: "row_identifier"`，读它的各列里同一次读取（规则与表
相同）的 `lookups` 项也加上：这个关联挑的是描述同一条记录的行——这个实体的属性行、这次通话的参与方——不是码值
翻译。读出的列是属性，不是码值集的证据。键是外部标识列的读取不带这个标记，仍可能是别的实体的属性行。

`key`、`lookups_by`、`source`、`other_sources`、`code_set_mismatch`、`keyed_by` 与 `joined_in` 不改 `catalog-digest/1`；
两处含义收窄：`fallback` 只是同来源内的真回退，已知关联列时 `code_set` 要求关联列匹配。

```json
{
  "column": "c_desc",
  "meaning": "type description",
  "lookups": [
    {"table": "demo_dim.dim_code_dict", "where": {"code_type": "TypeA"}, "reads": "code_desc", "key": ["code_val"], "rule": "logic:ROOT:join:002", "code_set": "code:type_a", "reads_as": "meaning"},
    {"table": "demo_dim.dim_code_dict", "where": {"code_type": "TypeB"}, "reads": "code_desc", "key": ["code_val"], "rule": "logic:ROOT:join:001"}
  ],
  "fallback": ["demo_ods.ods_order_df.c"]
}
```

一个 UNION 分支查字典代理键、另一个分支存原码的列：

```json
{
  "column": "st_id",
  "meaning": "status key",
  "lookups_by": "source",
  "lookups": [
    {"table": "demo_dim.dim_code_dict", "where": {"code_type": "TypeOut"}, "reads": "dict_key", "key": ["code_val"], "rule": "logic:union:main:b01:join:001", "source": "union:main:b01"}
  ],
  "other_sources": {"union:main:b02": ["demo_ods.ods_order_b_df.st"]}
}
```

`digest.md` 在「Joined inputs read (from the lineage)」下给每个这样的列一行。血缘里没有任何语句写的表照常输出、
不加任何键，命令打印这样的表有几张。不给 `--lineage` 时输出与原来逐字节相同；它也不改血缘、材料包、表语义与
目录构建。

退出码：`0` 写出；`1` 没有合法文档、有文档被跳过（其余照常写出），`--only` 点名的表没有文档，`--lineage` 目录下没有
`lineage.json`，或 `--tables` 声明的是别的格式；`2` 目录、`--catalog`、`--lineage`、`--tables` 或 `--schema` 读不了，或给了 `--schema` 却没给 `--lineage`。

**带平台导出（`--table-profiles DIR`）。** `digest` 还在旁边写 `profile-digest.json` 与 `profile-digest.md`
（`--glossary` 加上字典含义与属性族，`--dictionary` 加上 owner 的口径定义原文；两者只在带 `--table-profiles` 时读）。
它们只列事实与出处：本批表之间的平台连接，每个任务、每个键对只计一次，分区列与技术列已去掉，按 `--catalog` 已有的说法分成
`direct`（两侧绑到两端之一的同一标识、两端还没有关系）、`self`（同一概念经一列自引用相连、还没有自关联读它）、`via`
（第三个概念的标识：是连接路径，不是关系）、`gap`（没有一对键绑到同一标识）、`unmapped`（有一端还没有表现）；平台数过两侧键的
键对带 `key_check`（每侧 `unique`、`covers`、`partition`；`partition_only` 只是那个分区的观察）；本批与目录之外
被连接的表（`missing_tables`；能按标识支持目录里某条关系的带 `identifier`、`relations`）；两侧列名不同的键对及取值形态（`identifier_alignment`）；看到了全部取值、还没有码值集覆盖的列
（`codeable_columns`）；实测有、所绑码值集没有的值（`unlisted_values`）；可能一格多码的列（`multi_code_cells`）；属性族、
口径定义原文与来源覆盖。页面列缺表候选与标识对齐的前 40 条，JSON 里是全部。不带这个选项什么都不变。

### `catalog merge`

```bash
scope-lineage catalog merge examples/catalog-demo \
  examples/catalog-fragments/disbursement.json --out out/merged
scope-lineage catalog merge <catalog-dir> <group>.json ... --in-place
scope-lineage catalog merge <catalog-dir> <group>.json ... --in-place --atomic
```

1. 先读所有片段并按 schema 检查；有一处不合就什么都不写。基础目录的文件读不了或不合 schema 时也不合并。
2. 把基础目录拷到 `--out`（新目录或空目录；隐藏文件不拷）。`--out` 等于基础目录会被拒绝，除非用
   `--in-place`；`--out` 在基础目录里面也会被拒绝。
3. 按命令行顺序合并片段。每个条目按键在整个目录和先合并的片段里找：属性、码值集、标识符、约束按 `id`，术语按
   `term` + `refers_to`，表现按 `table`。内容相同算「未变」；**同键内容不同是冲突**，列进报告，后来的那个不应用。
   属性挂到它的概念所在的文件；概念不存在是错误，其属性不应用；同一个属性 id 已挂在别的概念上也是冲突。
4. 只重写有变化的文件（YAML 用 YAML 1.2 布尔规则读、按安全方式写回；JSON 写回 JSON），没动的文件逐字节不变。
   目录里还没有、需要新建的文件（如 `constraints`、`mapping/<组>`）与 `catalog.*` 同一种格式：全 JSON 的目录新建 `.json`，
   合并全程不需要 PyYAML。
   被重写的 YAML 文件里的注释会丢失。
5. 在进程内对结果跑 `catalog validate`，打印错误与警告；最后打印覆盖报告：片段里的每张表有没有表现、
   列按绑定去向（`identifier`、`foreign_identifier`、`attribute`、`foreign_attribute`、`technical`、`unmapped`）
   各多少。
6. `--atomic`（配 `--out` 或 `--in-place`）在目标旁边的隐藏暂存副本里做第 2–5 步，只有没有冲突、没有未知概念、
   校验没有错误时才把结果放到位：`--in-place` 逐个替换有变化的文件，`--out` 整个接收暂存目录。否则什么都不写
   （`--out` 不会被建出来，基础目录不变），报告照常打印，stderr 写 `--atomic: nothing written`。不加 `--atomic` 时
   任何情况下都写出结果。

```text
Merged 1 fragment(s) into out/merged: added attribute=1, code_set=1, constraint=1, term=2, representation=1; 1 unchanged; 0 conflict(s), 0 unknown concept(s)
  files written: code_sets.yaml, concepts/lending.yaml, constraints.yaml, mapping/disbursement.yaml, terms.yaml
note    (disbursement) remark holds free text; is any of it a business attribute?
Catalog demo-lending (catalog-yaml/1): 0 error(s), 3 warning(s)
...
Coverage: 1 table(s) in the fragments, 1 with a representation, 1 unmapped column(s)
  demo_dwd.dwd_lending_disbursement_di  concept:disbursement  event_detail  8 column(s): identifier=1 foreign_identifier=2 attribute=3 technical=1 unmapped=1
```

| 退出码 | 含义 |
| --- | --- |
| `0` | 合并完成，结果校验没有错误（可以有警告） |
| `1` | 片段不合 schema、基础目录不合 schema（都不写任何东西）；或有冲突、未知概念、合并后校验有错误（已写出，便于就地查看；加 `--atomic` 时什么都不写） |
| `2` | 片段或基础目录读不了；`--out` 是基础目录（没有 `--in-place`）、在基础目录里面，或不是空目录 |

## 安全地写 YAML

- 目录按 YAML 1.2 的布尔规则读取：只有 `true` / `false` 是布尔，所以 `on:`（约束的键）以及
  `no`、`off` 这样的码值都保持为文字。
- 基数端（`"1"`）以及需要保留前导零的码值（`"01"`）请加引号。
- 不加引号的日期（`2026-01-31`）读成文字 `"2026-01-31"`。
