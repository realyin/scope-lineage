## 附录 F 分批加表：停下、拒绝与运行目录

附录 E 的脚本都这样退出：`exit=0` 做完；`exit=2` 停下或拒绝，什么都没改（或只写了能重跑的记录），
输出里的 `stop` / `stops` / `refused` 逐条说原因和动作；`build_run.sh` 的 `exit=1` 是有任务解析失败、结果照写（分类会停 `parse`）。
**照输出里的动作做**，做完重跑同一条命令。下面是各条的意思和不能做的事。

### F.1 合并（`merge.py`）

| 停 | 做什么 |
| --- | --- |
| `suspect_export` | 几个任务只差换行、大小写、排版：把报告里的差异给 owner 看。是导出的产物就重导；不是就加 `--confirm-export` |
| `instance_export` / `form_changed` | 任务从实例 SQL 读（没有 `meta.task_sql`），或这一批和上一批的形态不同：问 owner 重导模板；确认就是这样，按输出加 `--accept-instance` |
| 任务比上一批旧（版本号、`update_time`） | 问 owner；确认用旧的就 `--accept-older <ID>` |
| 已退役的任务又来了 / `--retire` 点到不存在的任务 | 问 owner，改 `--retire` 的清单 |
| 同名任务、同一批里同一任务两个版本、文件名冲突 | 导出有问题：让 owner 重导 |
| 上一次运行没有 `inputs/history.json`、不是运行目录 | `PREV` 指错了，或那次运行不是 `build_run.sh` 建的（附录 E.1） |
| 上一次运行是别的工具版本建的 | 用输出里写的版本，或按它说的先重建上一次运行 |

### F.2 建运行（`build_run.sh`、`runprep`）

| 停 | 做什么 |
| --- | --- |
| `no_history` | 第一批加 `FIRST_BATCH=1`；后一批给 `HISTORY=`（合并的 `--history-out`） |
| `merged_without_history` / `mixed_sources` / `first_batch_conflict` | 任务来源和声明对不上：第一批的任务不要混进合并结果；后一批只用合并输出的目录 |
| `instance_export`（第一批） | 平台导出没有调度模板：问 owner，确认后 `NO_TEMPLATES=1` |
| `declaration_differs` / `declaration_contradicted` | `NO_TEMPLATES` 和第一批的声明不一致：照第一批的来 |
| `history_*`、`rehash_*`、`duplicate_identity`、`task_format` | 历史和任务对不上，或任务文件坏了：不要手改历史；重新合并，或让 owner 重导 |
| 「holds … which the rebuild removes」 | 原地重建会删掉已写的文档：先 `mark`，把运行挪开（同一层目录里改名），再建、再 `carry_over.py` 搬回 |
| 「left by a build_run.sh stopped while replacing it」 | 上次替换被打断：照输出把旧运行挪回原名 |
| `the packet step exited N` | 材料包失败：看 `packet.log`；确认要替换才 `PACKET_FAIL_OK=1` |

### F.3 搬文档（`carry_over.py`）

- `refused: previous run has unfinished rechecks`：上一次运行准备了复核没收尾，先在那里做完（`recheck_finish.py`）。
- 「does not read as a document」：输出点名的文件坏了，在上一次运行里修好或移走，再跑。这时一份都没拷、没记。
- 中途停了：再跑一次，只补拷没拷的；已记下的文档仍按「搬来的」分类。**不要手拷补齐。**

### F.4 分类（`classify_docs.py`）

| 停 | 做什么 |
| --- | --- |
| `no_inputs` | 运行没有能读的 `inputs.json`（现行步骤建的）：按输出建新运行、`carry_over.py` 搬、全部重写（附录 E.1） |
| `no_identity` | `inputs.json` 没有运行身份：第一批照输出 `adopt --written-here`（owner 确认后）或重建；后一批放着，搬到下一次运行重写 |
| `run_inputs` | 两次运行的输入不同（工具版本、元数据、`NO_TEMPLATES`）：用输出点名的运行自己的名字、自己 `inputs/` 里的拷贝原地重建，只换点名的那项。重建会删文档时见 F.2 |
| `lineage_incomplete` | 看 `detail`：运行建好后被改过 → 重建；`parse.log` 没摘要行、`lineage.json` 个数对不上 → 那次运行没建完整，原地重建；对不上的是工作流任务或没有 SQL 的任务（`artifacts/tasks_without_sql.json`）→ 增量批次还不支持它们，重建没有用，停下交 owner |
| `parse` / `parse_partial` | 改过的任务解析失败：看 `parse.log`，修任务或问 owner |
| `packet` / `packet_missing` | 材料包没建全：看 `packet.log`，修好重建 |
| `unqualified_writer` / `conflict` / `unmodeled_write` / `unmodeled_reference` | 工具没能确定任务写哪张表、读哪张表：把输出给 owner，不要绕过 |

停了、被打断了都可以再分类；基线不丢。**不要手删 `classify_docs.json`**，不要手改 `classify/` 下的文件。

### F.5 `mark` 与 `adopt`（`doc_runs.py`）

`mark` 拒的表逐条说缺什么，常见的：

| 说的是 | 做什么 |
| --- | --- |
| 「still the one it classified」 | 分类要重写，正文没变：整份重写（只改 `packet_digest`、登记不算），重审，再 `mark` |
| 「calls it fixed … restamp.py --review moves its record」 | 分类说原样可用：跑 `restamp.py … --review`（附录 E2.6），不用 `mark` |
| 审读的 `reviewed_doc_digest` / `reviewed_run_id` 对不上 | 文档在审读之后改过，或审读不在这次运行：重审（S6–S8） |
| 复核没收尾 | `recheck_finish.py` |
| 还没分类 / 分类之后搬了文档 | 先分类，再照分类做活 |
| `no_inputs` / `no_identity` | 同 F.4 |

`adopt --written-here` 是 owner 的声明，工具不核文档从哪来：只在 owner 确认「这些文档在这里写、这里审」时用；
`not_adopted` 里的表下一批重写。被打断再跑一次即可（全部看完、至少收一张才写）。第二批以后的旧运行不 `adopt`。

**不能做的**：为了过 `mark` 只重审、只改 `packet_digest`、手改 `doc_runs.json` / `carried_from.json` / 复核状态。

### F.6 运行目录

- `doc_runs.py show <运行>` 列出的运行（文档记录指向的）不要删。每批之后要留：这一次，以及还有重写 / 复核没做完的表所在的那几次。
- **正在做的运行做完之前不要改名、不要挪。** 做完（分类、`mark` 都过）的运行可以在同一层目录里改名，给下一批当来源照常；
  但改名后不要再对它分类（全部判重写）。
- 什么都没改的一批建出的运行和上一次同身份：这时上一次运行也不要改名。
- 要挪开一个运行（原地重建前、`build_run.sh` 提示挪开时）：先把写完的文档 `mark` 掉，否则搬回来的全部重写。
- 文档只用 `carry_over.py` 搬。手拷来、在这里重审过的文档工具当「这里写的」收下，它欠的活就丢了。
