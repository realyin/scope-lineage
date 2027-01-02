---
name: scope-lineage-ask
description: >-
  Answer business data questions from a scope-lineage ontology catalog: write the SQL for a
  number (问数、取数、统计某个数、这个数怎么取), say what a table / column / concept / code value
  means (问表、问字段、码值是什么意思), check or explain a SQL against the catalog, and keep a
  multi-turn 问数 conversation going — following one fixed walk (search → context → SQL →
  check-sql → pending) whose every statement cites the catalog. Use this skill whenever an
  `ontology.json` (or a `catalog-yaml/1` catalog) exists and someone asks a data question
  against it — even if they do not name the tool. Building or extending the catalog (加表、建本体)
  is the scope-lineage-ontology skill; lineage of single columns (字段来源、影响分析、mapping)
  is the scope-lineage skill.
---

# 用本体目录问数

这个 Skill 只做一件事：拿一份有人维护的本体目录回答数据问题。它只读目录和表语义，**从不改本体、表语义**；
要加表、改目录，交给 `scope-lineage-ontology` skill。

本文件里的相对路径（`references/...`）相对于**本文件所在目录**。

## 要读的东西

| 文件 | 什么时候读 |
| --- | --- |
| [`references/catalog-answers.md`](references/catalog-answers.md) | 每次问数都照它做：先分题，写 SQL 的题走 1–7 步，不跳步；多轮问数照它末尾「多轮问数」一节（每题一个子代理，主对话只留简报） |
| [`references/catalog-questions.md`](references/catalog-questions.md) | 只问"X 是什么"、不写 SQL 时；回答时带上的七条对所有题都适用 |

问数页面（`scope-lineage-service http --ask`）上的模型读的也是这两份文件（服务端包里带着逐字相同的副本），
所以这里和页面守同一套规则。

## 开始前确认三个路径

缺哪一个都先问人，不要猜：

- `<O>`：`ontology.json`（目录 `catalog build` 的产物）。
- `<S>`：表语义 JSON 所在目录；没有就去掉命令里的 `--semantics <S>`。
- `<P>`：待确认记录文件；用户没指定就用 `ontology.json` 旁边的 `pending.jsonl`。

## 三种用法：先看有没有 `ask` 工具

- **`ask` 工具（首选）**：MCP 里有 `ask` 时（`scope-lineage-service mcp <O> ... --ask`），问数交给它，由问数页面同一个服务来答：
  走法、对话记忆、服务重跑的 check-sql 和参考案例都在服务里。这时：
  - **不要**自己走 1–7 步，也不用读 `references/`；
  - `question` 传提问者的**原话**，一字不改，贴的 SQL 原样带上；不改写、不补上下文（对话记忆在服务那边，检查建在这段文字上）；
  - 提问者看不到工具输出：把答案**原样**照抄进回复，每段 SQL 连同注释逐字照抄，不删段、不改写，不写「见上面」；「待确认」不删；
  - 你有不同看法，照抄之后另起一段说，不替服务改 SQL（提问者的说法和答案不一致时也一样）；
  - 同一话题追问带上次返回的 `conversation`，新问题不带；
  - 返回 `status=running` 时用 `ask_result(conversation, run)` 接着等，不要重问；
  - 提问者同意后才 `add_pending(conversation, run)` 记待确认。
- **CLI**：照 `references/catalog-answers.md` 里的 `scope-lineage catalog search / context / query / check-sql / pending` 命令跑。
- **MCP 目录工具**：装了服务、没开 `--ask` 时，`scope-lineage-service mcp <O> --semantics <S> --pending <P>` 提供同名工具
  （`search_catalog`、`catalog_context`、`query_catalog`、`check_sql`、`list_pending`、`add_pending`），
  和页面问数用的是同一组；走法里的命令换成同名工具，参数一样。配置写法见 `service/README.md` 的 MCP 一节。

## 版本

```bash
scope-lineage --version
```

| 用到的 | 需要 |
| --- | --- |
| `catalog search` / `context` / `check-sql` / `pending`（走法本身） | >= 0.14.0 |
| `catalog query value`、`check-sql` 的 `free_text_compared` / `identifier_codes_unconfirmed` / `value_not_seen` | >= 0.34.0（没有 `value` 时用 `catalog search <值>`） |
| `catalog query readers`、`context` 的「上游」「同源」、`check-sql --semantics` | >= 0.19.0（0.18.0 不认 `check-sql --semantics`：去掉这个参数） |
| `catalog query` 认不带前缀的 id 和列名、`context` 显示列的同源用法 | >= 0.20.0 |
| `catalog search --table`、`--concept`（限定检索）、检索结果的「登记为它的叫法」、`pending add --gap-type` | >= 0.27.0（更早的版本：限定检索改为只搜全目录，不带 `--gap-type`） |
| 检索按取值的含义和旁边的词找到存值、`numbers_unclear`、`context` 显示没有码值集的列实测到的取值 | >= 0.35.0（更早的版本没有这些输出：码值的含义查码值集，查不到就按缺口处理） |
| 关联一节的「平台 N 个任务这样连」、`check-sql` 的 `join_differs_from_platform` | >= 0.36.0（更早的版本没有这些输出） |

没装：`pipx install 'scope-lineage[catalog]'`。

## 不能省的规则

1. **只读。** 问题从不改本体或表语义；缺口用 `pending add` 记下来，**只在提问者同意后**记。
2. **每句话有出处。** 关于目录的每一句都写出在本轮工具输出的哪里读到；写不出就不说，或说「材料没说」。
3. **SQL 先过 `check-sql` 再给人。** `check-sql` 没报不等于对，它只对照目录。
4. **答案格式照走法第 7 步。** 不写 SQL 的题第一句就是直接答案。

要追到语料的列级影响（字段来源、谁读了这一列）时，交给 `scope-lineage` skill 的影响分析流程。
