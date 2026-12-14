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
（两步先后无所谓）。然后 S9–S13 照常。

### E.3 几条不能省的

- 顺序：搬文档 → 分类 → 做活 → `mark`。搬文档之前分的类不算：分类说「还没有文档、先搬」，就先搬，再分类。
- 新表的文档写在**第一次分类之后**。写在之前的没有记录，分类判重写一次。
- 手拷的文档工具不追：第一批里、或分类之后拷进来再审过，就当这里写的。所以文档只用 `carry_over.py` 搬。
