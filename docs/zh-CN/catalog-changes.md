# 有记录的目录改动（`catalog-changes/1`）

`catalog changes` 通过一本改动账来修改运行目录里合并好的[本体目录](ontology-catalog.md)。每份改动写明谁要改、何时、为什么、依据什么，存下被替换的值，可以撤销，目录从草稿重新合并之后还能放回去。直接编辑文件没有这些，下一次合并就把改动丢了。

## 命令

```bash
scope-lineage catalog changes preview RUN change.json
scope-lineage catalog changes apply RUN change.json
scope-lineage catalog changes log RUN concept:loan
scope-lineage catalog changes undo RUN 1 --by demo-owner --reason "Withdrawn" --basis owner
scope-lineage catalog changes replay RUN --by demo-editor
```

| 命令 | 做什么 |
|---|---|
| `preview` | 说明一份改动会改什么、谁引用了它碰到的对象。不写任何东西。 |
| `apply` | 应用改动并记账。结果必须通过 `catalog validate`，否则什么都不写。 |
| `log` | 列出改动；也可以只列一个对象的（id、`库.表`、`库.表.列` 或术语）。 |
| `undo` | 追加一份反向改动，撤销某一份。撤销本身也能再撤销。 |
| `replay` | `merged/` 重新合并之后，把账上的改动放回去。 |

都可以加 `--json`；`undo` 和 `replay` 可以加 `--preview`。退出码：`0` 完成；`1` 被拒或有冲突，什么都没写；`2` 目录或账读不了、写不了，或正被另一个命令占用。

## 文件

```text
RUN/
  merged/                  目录；每次改动整个替换
    .changes-applied       已含到第几份改动
  changes/
    0001-change.json       一份改动一个文件；写下后不再改
    0002-undo.json
    0003-replay.json
```

新一轮从旧目录开始时，`changes/` 要和 `merged/` 一起拷。那个隐藏文件跟着目录走，所以已经含在里面的改动不会再应用一遍。重新合并出来的目录没有这个文件，这时 `apply` 和 `undo` 会拒绝，直到跑过 `replay`。

改动先在账旁边准备好，再用改名放到位。进程中途停了，下一个命令会把它做完或退掉：目录不会停在一份改动的半中间。

## 写一份改动

```json
{
  "doc_format": "catalog-changes/1",
  "by": "demo-owner",
  "reason": "The owner answered: a loan is applied for through one channel.",
  "basis": "owner",
  "ops": [
    {
      "op": "add",
      "target": {"kind": "relation", "id": "rel:loan_lent_through_channel"},
      "item": {
        "id": "rel:loan_lent_through_channel",
        "kind": "association",
        "from": "concept:loan",
        "to": "concept:channel",
        "name": "is lent through",
        "cardinality": {"from": "0..*", "to": "0..1"}
      }
    },
    {"op": "update", "target": {"kind": "concept", "id": "concept:loan"}, "field": "synonyms", "add": ["credit"]}
  ]
}
```

`basis` 是 `owner`（负责人说的：对象变成 `status: confirmed`、`source: owner`）或 `material`（`evidence` 写明是哪些文档或表；对象仍是草稿，负责人确认过的对象碰不了）。

| 操作 | 字段 |
|---|---|
| `add` | `item`：整个对象，写法和目录文件里一样 |
| `update` | `field`，再加 `value`、`"unset": true`、或增删列表元素的 `add` / `remove` 三者之一 |
| `remove` | 没有；还有东西引用它时被拒，除非同一份改动处理完引用 |

| `kind` | 用什么寻址 |
|---|---|
| `domain`、`identifier`、`code_set`、`concept`、`attribute`、`relation`、`constraint`、`metric` | `id` |
| `code_value` | `code_set`、`value` |
| `term` | `term`、`refers_to` |
| `table` | `table` |
| `report` | `table` |
| `binding` | `table`、`column` |

## 撤销

后来的改动动过同一个字段时，撤销被拒，并列出是哪几份；列表按元素撤回，之后加进来的其他元素留着。负责人说过的，只能凭负责人的话撤回。

## 重放

同一个字段改过几次，只算一次：最后停在的那个值。

| 新合并的目录里 | 重放怎么做 |
|---|---|
| 和改动说的一样 | 不动：草稿已经跟上了 |
| 是改动越过的某个旧值 | 把改动放回去 |
| 是别的值 | 列为冲突；每一条都定了才写 |
| 删掉的对象又出现 | 再删掉，并列出换了 id 的相似对象 |

冲突按名字逐条决定，选账上的（`--take-ledger`）或新草稿的（`--take-base`）；决定记进账，不会再问：

```bash
scope-lineage catalog changes replay RUN --by demo-owner --reason "The new wording is right" --take-base "concept:loan@name"
```

重复重放，第二次不改任何东西。
