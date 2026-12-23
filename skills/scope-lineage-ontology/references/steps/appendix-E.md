## 附录 E 分批加表（交付后再加一批表）

**目的**：第一批交付以后，owner 又给了一批：新表、改过的任务、或被误重复带进来的旧任务。新的一批是一次**新运行**：
合并任务 → 建运行 → 把上一次运行的文档搬过来 → 按「每份文档是在哪次运行里写的」分类 → 照分类做活 → `mark`。
省下的是分类说不用动的表；分类说要重写、要复核的，照做，`mark` 会核。

脚本都在 `$SKILL/scripts/batch/`，要用工具包，一律用 `slpy`（`runlib.sh` 定义）跑，`build_run.sh` 用 `bash` 跑。
停下、拒绝和运行目录的规矩见[附录 F](appendix-F.md)。

### E.1 第一批就要这样建

只有用 `build_run.sh` 建的运行（有 `inputs.json`）才能接下一批。**现行步骤建的运行**（S1–S3 各自跑，没有 `inputs.json`）
分类、`mark`、`adopt` 都停在同一句话上（`no_inputs`）：要加表时按下面重建第一批，把旧文档搬进去，**全部重写**。

打算以后加表的运行：S0–S3 照常做到 `tables.txt` 定下来、材料包建好，然后：

```bash
FIRST_BATCH=1 bash "$SKILL/scripts/batch/build_run.sh" "$RUN" "$RUN/tables.txt" "$TASKS"/*; echo "exit=$?"
```

- 它读 `env.sh` 导出的 `SCHEMA`、`DDL`、`PATCH`、`OVERRIDES`、`DOMAIN_PROFILE`，按同样的输入重建 `artifacts/`、`corpus/`、`packets/`，
  另写 `tasks/`（任务的拷贝）、`inputs/`（每份输入的拷贝）、`inputs.json`（用了什么、运行身份）。`env.sh`、账本、`tables.txt`、
  `candidates.tsv`、`profile/` 原样留着。
- 任务导出里没有调度模板（任务 JSON 没有 `meta.task_sql`）的平台，停 `runprep: instance_export`：问 owner 确认后加 `NO_TEMPLATES=1`。
- 之后 S4–S13 照常。两处不同：审读模板 T2/T3/T9 在这种运行里多写一行 `reviewed_run_id`（模板里有命令）；S8 做完、S9 之前：

```bash
slpy "$SKILL/scripts/batch/doc_runs.py" mark "$RUN" --all; echo "exit=$?"
```

`mark` 记下每份文档是在这次运行里写、审过的（`doc_runs.json`）。下一批靠这条记录省活；没 `mark` 的表下一批重写。

**这套之前建的、有 `inputs.json` 的第一批**（没有运行身份）：分类停 `no_identity`。owner 确认「文档是在这里写、这里审的」，就
`slpy "$SKILL/scripts/batch/doc_runs.py" adopt "$RUN" --written-here`（没记批次的再加 `--first-batch`）；不确认就重建、全部重写。
`adopt` 是 owner 的声明，工具不核文档从哪来；被打断了再跑一次。第二批以后的旧运行不 `adopt`：搬到下一次运行，那些表重写。

### E.2 加一批：顺序

`PREV` 是上一次运行（做完、`mark` 过的），`BATCH` 是 owner 这次给的任务目录。

**E2.1 新运行的目录**：照 S0 用 `init_run.py` 建一个新的运行目录（不复用 `PREV`），`--tasks` 写 `<新运行>/tasks`（下一步建出来），
其余输入沿用上一批的（owner 换了元数据就用新的）。`. env.sh` 之后：

```bash
PREV=/abs/path/to/runs/run-第一批; BATCH=/abs/path/to/新的任务目录
slpy "$SKILL/scripts/batch/merge.py" "$PREV" "$BATCH" "$SCRATCH/merged" --history-out "$SCRATCH/history.json" > "$SCRATCH/merge.json"; echo "exit=$?"
```

合并以 `PREV/tasks/` 为底，`BATCH` 里的每个任务都取 `BATCH` 的（改没改都取），`BATCH` 没有的沿用。不再写的任务用
`--retire <文件>`（一行一个任务 ID）。`exit=2` 是停下：报告的 `stop` 列了原因，见附录 F。**停 `suspect_export`** 时把报告里
那几个任务的差异给 owner 看：是导出的产物（换行、大小写、排版）就重导，不是就加 `--confirm-export` 再跑。

**E2.2 表清单**：`cp "$PREV/tables.txt" "$RUN/tables.txt"`，再追加 owner 这次要的新表（owner 给了清单就用
`tables_from_list.py`，见 S3）。上一次运行有文档的表都要在清单里：不在的，建出来没有材料包，分类判 `retire`。
要补就先把这次运行挪开（同一层目录里改名），改清单，重建、再搬（`build_run.sh` 不覆盖已有文档的运行）。

**E2.3 建运行**：

```bash
HISTORY="$SCRATCH/history.json" bash "$SKILL/scripts/batch/build_run.sh" "$RUN" "$RUN/tables.txt" "$SCRATCH/merged"/*; echo "exit=$?"
```

**E2.4 搬文档**（只用这个脚本搬，不要手拷）：

```bash
slpy "$SKILL/scripts/batch/carry_over.py" "$PREV" "$RUN"; echo "exit=$?"
```

它先记下要搬的每份文档和它的正文摘要（`carried_from.json`），再拷。停了、报错了，修好原因再跑一次（只补拷没拷的）。
`PREV` 里有准备好还没做完的复核时它拒绝：先在 `PREV` 做完。

**E2.5 分类**：

```bash
slpy "$SKILL/scripts/batch/classify_docs.py" "$RUN" --lists "$RUN/classify" > "$SCRATCH/classify.json"; echo "exit=$?"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(json.dumps(d.get("work") or d, ensure_ascii=False, indent=1))' "$SCRATCH/classify.json"
```

`work` 给每张有文档的表一件活；`$RUN/classify/tables.new.txt` 是这一批新加、还没有文档的表。分类可以随时再跑（停了、被打断也
可以），基线不丢；不要手删 `$RUN/classify_docs.json`。`exit=2` 见附录 F。

**E2.6 照分类做活**（账本每张表记一行）：

| `work` | 做什么 |
| --- | --- |
| `move_record` | 文档原样可用：`slpy "$SKILL/scripts/batch/restamp.py" "$RUN" "$T" --verdict "$RUN/classify_docs.json" --review` 把记录挪到这次 |
| `restamp` | 同上一行：它把文档的 `packet_digest`、上下游登记换成这次的，审读里的摘要一起挪 |
| `rewrite` | 整份重写：S4 的「重写准备」+ T1（带修正点清单），再 S5–S8。`status` 显示 `fixed` 也要重写；只改 `packet_digest` 不算 |
| `recheck` | 复核：见下面 |
| `rewrite+recheck` | 两件都做 |
| `retire` | 这次运行没有它的材料包：没有任务写它了，或它不在 `tables.txt` 里。不要了就从 `tables.txt` 删掉（如在）、文档移到 `prev/docs/`，记进账本；还要的话见 E2.2 |
| （不在 `work` 里，在 `tables.new.txt`） | 新表：S4 新写，再 S5–S8 |

复核：每组一次准备，审读之后收尾。

```bash
python3 -c 'import json,sys; [print(r, g["dir"]) for r, g in json.load(open(sys.argv[1])).items() if g["dir"]]' "$RUN/classify/groups.json" |
  while read -r R G; do slpy "$SKILL/scripts/batch/recheck_prepare.py" "$RUN" "$R" "$RUN" "$G"; done
```

准备之后旧审读成了 `reviews/<表>.prior.md`，`status` 显示 `valid`：照 S6 派 T2 **首审**（新材料包上整份审）；`upstream/<表>.md`
列了上游改了什么，编排者读一遍，记进账本。审出高、中级的照 S7、S8 修。表到了 `fixed` 之后：

```bash
slpy "$SKILL/scripts/batch/recheck_finish.py" "$RUN"; echo "exit=$?"
```

**E2.7 `mark`**：

```bash
slpy "$SKILL/scripts/batch/doc_runs.py" mark "$RUN" --all > "$SCRATCH/mark.json"; echo "exit=$?"; cat "$SCRATCH/mark.json"
```

`exit=2` 时 `refused` 逐表说缺什么（附录 F）：照做，再 `mark`。**不要**为了过 `mark` 只重审、只改 `packet_digest`、手改复核状态。

**完成判据**：E2.5 的分类再跑一次，`work` 里每张表都是 `move_record` 或列在 `written_here`；且 `mark --all` 是 `exit=0`
（两步先后无所谓）。然后 S9 照常，S10 照 E2.8，S11–S13 照常。

**E2.8 本体目录（S10）**：从上一次运行的 `merged/` 接着建，不从空目录重来。owner 在上一版里确认过的条目（`status: confirmed`、
`source: owner`）原样留下；只有这次写过或改过文档的表重新起草。S9 做完之后：

```bash
slpy "$SKILL/scripts/batch/redraft_set.py" "$RUN" "$PREV" > "$SCRATCH/redraft.json"; echo "exit=$?"; cat "$SCRATCH/redraft.json"
```

- `redraft` 是要重新起草的表和原因：`new`（新表）、`changed`（文档正文和搬过来时不同：重写或修过）、`no_representation`
  （上一版目录里没有它的表现，也没把它登记为报表）。`keep` 里的表沿用上一版目录里的表现和报表登记，不动。`retired` 是 `$PREV/tables.txt` 里有、这次 `tables.txt` 里没有的表，
  它们的表现和报表登记一起去掉。`outside` 是目录里有表现或登记为报表、两批都没列的表（别的域的、更早别人建的），原样留着。
- 写出 `classify/` 下四个文件：`tables.redraft.txt`（S10b、S10c 用）、`tables.strip.txt`（S10a 用）、`tables.keep.txt`
  （`keep` 加 `outside`，下面的核对用）、`skips.carried.txt`（上一批 `catalog_changes.md` 里的 skip 行，去掉点名重新起草或退役的表的）。
- `exit=2` 时看 `stop`：`not_a_later_batch`（这个运行没搬过文档，不是分批加表，S10a 照常）、`previous_run`（`$PREV` 没有
  `tables.txt`，`$PREV` 要写搬文档时的那个运行）、`no_document`（清单里有表还没文档，回 S9）、
  `start_catalog`（`$PREV/merged` 不是全 JSON 目录，交 owner）、`ledger`（`$PREV` 的改动账现在带不过来，`hint` 说原因：
  多半是那边重新合并后没重放，先在 `$PREV` 做完 S10f）。
- `$PREV` 有改动账 `changes/` 时一起拷到 `$RUN/changes/`，输出里的 `changes` 是份数。

然后：

- S10a：`tables.strip.txt` 是空的（只加了新表）就走 A，旧目录写 `$PREV/merged`，S10c 用新建模式；不是空的就走 C，旧目录写
  `$PREV/merged`，`LIST="$RUN/classify/tables.strip.txt"`，S10c 用增量模式。
- S10a 之后、S10c 之前（第一行只是说明出处，不要写 skip 这个词）：

```bash
{ echo "以下各行沿用上一批的了结理由（redraft_set.py 带过来）："; cat "$RUN/classify/skips.carried.txt"; } >> "$RUN/catalog_changes.md"
```

  S10g 的漏做检查看整个目录，上一批已经了结的（不起草的概念的 `states skip` 等）不带过来会再报一遍。`outside` 表的了结理由
  不在 `$PREV/catalog_changes.md` 里的（别人写在自己的记录里），S10g 报出来时照 S10g 写一行理由。附录 E 是单人分批加表用的，
  多人协作时不用，换人接手和重验照协作规范。
- S10b、S10c 用 `load_tables "$RUN/classify/tables.redraft.txt"`；S10d、S10e 照常。
- S10e 照它自己那一步先合并、再重放改动账（有 `changes/` 时）；重放 `exit=0` 之后、S10f 之前：

```bash
LG=(); [ -d "$RUN/changes" ] && LG=(--ledger "$RUN/changes")
slpy "$SKILL/scripts/batch/confirmed_kept.py" "$PREV/merged" "$RUN/merged" --keep "$RUN/classify/tables.keep.txt" "${LG[@]}"; echo "exit=$?"
```

  `exit=1` 时，`findings` 里每一条是起草改了或丢了的东西：owner 确认过的条目（`changed` 列出改了哪些字段，常见的是在
  notes 末尾追加了话）或沿用表的表现。确认过的条目里列表只是变长、原来的元素都在（给约束的 `rules` 加了新表的规则编号、
  给标识符加了拼写），不算问题，列在 `appended` 里，抄进账本「给 owner 的待确认」。S10f 里照 `$PREV/merged` 的原样用 `catalog changes apply` 放回，再跑这一条到
  `exit=0`。带 `--ledger` 时，这一批记过的改动造成的差别列在 `by_change`，不算问题。新表要说的话写在新表自己的条目里，或记进账本「给 owner 的待确认」，不写进已确认的条目。
- S10f、S10g 照常。

`redraft` 为空、`retired` 也为空时，这一批没有哪张表的含义变了：目录不用重建，沿用上一次运行的 `merged/` 和页面，记进账本并告诉 owner。

### E.3 几条不能省的

- 顺序：搬文档 → 分类 → 做活 → `mark`。搬文档之前分的类不算：分类说「还没有文档、先搬」，就先搬，再分类。
- 新表的文档写在**第一次分类之后**。写在之前的没有记录，分类判重写一次。
- 手拷的文档工具不追：第一批里、或分类之后拷进来再审过，就当这里写的。所以文档只用 `carry_over.py` 搬。
