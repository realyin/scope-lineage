English | [中文](../zh-CN/ontology-evaluation.md)

# Evaluate an ontology catalog: how to use it and hand it to an agent

A finished catalog that passes `catalog validate` has sound format and references. That does not say it is **right**.
In this step several independent reviewers compare the catalog with the raw material (task SQL, table metadata, platform measurements) and answer three questions:

- **Is what it says correct**: does the material support each statement?
- **What is missing**: what must a person who queries the table know that the catalog does not say?
- **Is it modelled sensibly**: are concepts, relations and metrics divided well?

The result is `evaluation/REPORT.md`. This is the optional step S11b of the runbook and is still **on trial**.

To use it right away, go to [the prompt for the agent](#the-prompt-for-the-agent), fill in the seven lines at the top and send it.

## When to use it

| Situation | Advice |
| --- | --- |
| The catalog is about to be handed to others | Run it once |
| The process or prompts changed a lot, or another model drafts | Run it once and compare the kinds of problems with those from before |
| Only a few definitions changed | No full rerun; name those tables with `--tables` |
| The catalog is unfinished, or the missed-work check (S10g) has open findings | Not yet; finish that first |
| You want a score, or a release gate | Not suitable: it gives no score and blocks nothing |

It also does not change the catalog, does not say why a mistake was made, and does not promise better answers after the fixes.

## What you need

1. **A skill that has this step.** It first ships in 0.34.0. It is part of the skill, which the pip package does not contain, so use a repository checkout at `v0.34.0` or later. To check:
   `skills/scope-lineage-ontology/scripts/eval_list.py` exists.
2. **A run directory with a finished catalog**: `onto/ontology.json`, `tables.txt`, `corpus/`, `docs/`, `catalog_changes.md`.
3. **The raw material**: the task JSON directory and the table metadata directory, plus platform measurements, query results and the owner's own confirmations when you have them.
   Table semantics documents, packets and the catalog are our own writing and cannot serve as evidence. The script refuses those inside the run directory,
   also when the run links to them elsewhere; it does not recognise a path that names another run's directory, so do not pass one.
4. **An agent that can open independent sessions.** Up to 9 sessions, each reading a lot of SQL on the strongest model, so it is not cheap. Start with 1–2 tables and a small sample (see below).

## The prompt for the agent

Fill in the seven lines at the top and send the whole block to the executing agent (it is the orchestrator). Leave the later angle brackets alone. The runbook and the scripts' output are in Chinese.

```text
Goal: evaluate a finished ontology catalog, produce <run directory>/evaluation/REPORT.md, then report to me.

Repository: <a checkout of scope-lineage>
Run directory: <the run directory with the finished catalog>
Task JSON directory: <path>
Table metadata directory: <path>
Other material: <paths of platform measurements, query results, the owner's confirmations; write "none" if there are none>
Scope: <--tables db.table --sample 10 (try 1-2 tables first) / no option (5 tables) / --all --sample 0 (everything)>
Temporary directory: <a new directory outside the run directory>

A name in angle brackets below means the value given above.
First read <repository>/skills/scope-lineage-ontology/references/steps/S11b.md in full and follow its commands and order.
The points below add to it. When the two contradict each other and you cannot do both, stop and ask me.

Prepare
1. If <run directory>/env.sh exists: source it, then export SKILL=<repository>/skills/scope-lineage-ontology.
   If not: export RUN=<run directory> SCRATCH=<temporary directory> TASKS=<task JSON directory> SCHEMA=<table metadata directory>
   PROFILES=<run directory>/inputs/profiles TOOL=<repository> SKILL=<repository>/skills/scope-lineage-ontology yourself,
   then source "$SKILL/scripts/runlib.sh". Repeat this for every command when your commands do not share an environment.
   Change nothing in the run directory except evaluation/.
2. If $SKILL/scripts/eval_list.py or $RUN/onto/ontology.json is missing, stop and tell me.
3. If $RUN/evaluation/ already holds review results, stop and ask me; do not delete or overwrite them.

Pause once
4. Write facts.md and the statement list (give eval_list.py the options in "Scope", and add the "Other material" paths to --materials),
   then send nobody yet. Tell me which tables were chosen; how many statements there are and how many belong to no single
   table (an empty table in statements.json); and any input problem: tables with a writing task that were left out,
   registered upstream tasks whose SQL is missing, a dictionary that bound 0 columns, material
   paths that are missing or empty (the script does not warn about an empty one, so look). Go on only when I say so.

Send the reviewers
5. You only orchestrate. Do not review, and do not write or rewrite a reviewer's result. Generate each prompt file with fill and
   give each to a brand-new session (point 6 has the one exception) on the strongest model you have, saying only "read this file in full and follow it". Do not paraphrase it, and do not
   mention known problems or anyone else's conclusions. You may add: read only the material this file lists, not earlier output
   lying beside the material directories.
6. Statement checking, missing facts and modelling get two reviewers each, a and b: 6 people who cannot see each other's work.
   A missing-facts reviewer starts MODE=后对 only after their MODE=先写 file passed the check.
   When all 6 are done, run eval_report.py disputes, then send the third person: MODE=定分歧 (skip it when nothing is disputed),
   MODE=合并查漏 and MODE=合并建模, each in a new session that is none of these 6. Run at most 5 at a time.
7. If you cannot start sub-agents, list the prompt files and I will run each in a new session. Never play two roles in one session.
8. When a reviewer hands back, run eval_report.py check yourself; do not trust the message alone. Return a failing file to the same
   reviewer as is, at most two rounds; if it still fails, leave it and the report records it as not judged.

Finish
9. Run eval_report.py report. Exit 1 means something is unfinished: complete it, or say so in your report. Exit 3 means the script
   failed: give me the output and go no further.
10. Do not change the catalog, documents, process or prompts, and do not commit anything.

Report to me, conclusion first
- How many of all tables were checked, and which were not.
- Problems that change query results; join places in the report that have one cause and explain it once: the table, what the catalog says, what is true, which file shows it, the fix.
- The missing facts and modelling remarks with the largest effect.
- Questions for the owner (needs_data in the modelling remarks, and questions already open in these tables' documents); what is
  unfinished or could not be judged.
- Take the counts from the tables in section 2 of REPORT.md. When a wrong sentence also appears on tables not checked, say only how often.
- No score, no estimate for tables not checked, and never "no mistakes" when you mean "nobody reported one".
```

Keep the pause in point 4: when the input is wrong, most of the money spent on reviewers is wasted.

## Run it yourself, step by step

The full commands are in [`steps/S11b.md`](../../skills/scope-lineage-ontology/references/steps/S11b.md); this only gives the order and what to look at.

| Step | What to do | What to look at |
| --- | --- | --- |
| 1 | `eval_facts.py` writes the input facts | Tables that should have been taken in, upstream tasks without SQL, a dictionary that bound nothing. Solve these first |
| 2 | `eval_list.py` chooses tables and numbers the catalog's statements | The chosen tables, the number of statements, material reported missing |
| 3 | Send 6 reviewers: two each for statements, missing facts (`先写`) and modelling | Check each file with `eval_report.py check` |
| 4 | The two missing-facts reviewers go on with `后对` | Same |
| 5 | `eval_report.py disputes` lists differences; a third person settles and merges | Same |
| 6 | `eval_report.py report` writes the report | Finished only at exit code 0 |

Three ways to choose tables, all options of `eval_list.py`:

- Nothing: 5 tables, the 3 most complex and 2 at random.
- `--tables db.table …`: only the ones named.
- `--all`: every table. Use it, with `--sample 0`, for a conclusion about the whole catalog.

Naming one table does not limit the list to that table: relations, constraints, metrics, terms and skip notes are listed for the whole catalog, up to 60 of each.
Add `--sample 10` for a trial, or most of the work goes to other tables; the report then says little about those kinds.

## How to read the report

| Section | Content | Use |
| --- | --- | --- |
| 1. Input facts | What was taken in; which meanings and units are unknown | Read first: the catalog cannot state what the input lacked |
| 2. How much was checked | Verdicts per kind and per table; tables not checked | How far the conclusions reach |
| 3. Problems | Those that change query results come first, with quoted evidence and a fix | Fix this group first |
| 4. Modelling remarks | Raised by both, by one, or needing data | Opinions, not errors; the owner decides |
| 5. Unfinished | Not sent, not judged, not settled | Say so when you deliver |

Easy to misread:

- **Count places, not statements.** One mistake repeats over many columns; the report merges them into one place.
- **Many wrong statements need not mean many mistakes.** One wrong side remark copied to every column makes all of them 「错」, even where the definition is right.
- **「没依据」 (no evidence) is not 「错」 (wrong).** The material does not show it: add evidence or mark it as to be confirmed.
- **「待确认」 (to be confirmed) is normal.** The catalog already admits it does not know; the owner has to answer.
- **Nothing reported is not the same as nothing wrong.** Reviewers miss things; the report says how many each reported and how many overlap.
- **The quote check only proves a quote was not made up**, not that the verdict is right. Look at the evidence before changing the catalog.

## Afterwards

1. Wrong in the catalog: change it in S10f with `catalog changes apply`, which is recorded and can be undone; see [Recorded catalog changes](catalog-changes.md).
2. Wrong in a table semantics document: revise it in S7, then redo S9 and S10b.
3. Questions for the owner: write the answers back in S12.
4. The same kind of mistake again and again: find the step that produces it before changing prompts or tools. The report gives no causes.
5. To evaluate again: rename the whole `evaluation/` to keep it, then start over. Old numbers do not match a new catalog.

## Common problems

| What you see | What to do |
| --- | --- |
| `eval_list.py` says 「不能当依据」 | A material path points at our own output in the run directory; use the raw material's directory |
| A material directory is empty and the script said nothing | It only checks that the path exists. Add the material, or expect those statements to come back as 「没依据」 or 「判不了」 |
| `eval_list.py` says 「已经有评审结果」 | Rename the whole `evaluation/` to keep it, then list again |
| `check` cannot find a quote | Return it to the reviewer to copy again from the source; do not fix it for them |
| The report says 「目录在列清单之后改过」 | It describes the catalog before the change; start over to evaluate the new one |
| `fill` says there is no such template | `SKILL` points at an old version; point it at the skill in the checkout |
