[中文](../zh-CN/agent-skill.md) | English

# The AI agent skill: giving agents the lineage capability directly

The repository ships an agent-neutral skill at [`skills/scope-lineage/`](../../skills/scope-lineage/).
It captures the three kinds of knowledge needed to "use this tool well" as files, and any AI coding
agent that can read markdown and run a shell can execute it:

1. **Metadata wiring** — what to feed `--schema` / `--schema-fallback` / `--target-ddl-metadata`,
   and which silent degradation follows from omitting one (`SELECT *` not expanded, a projection
   bound to the wrong column);
2. **How to read the artifacts** — which JSON path answers "how is this field computed", and how to
   reverse-look-up "who depends on this table";
3. **Honesty rules** — `trace_complete`, fact gaps, and `AMBIGUOUS` must travel with the answer;
   a guess must never be stated as a fact.

The companion script `scripts/query.py` (pure standard library) does targeted extraction. Lineage
artifacts can be large, and an agent should never read the whole file into context:

```bash
python3 skills/scope-lineage/scripts/query.py summary <artifact dir>            # task overview
python3 skills/scope-lineage/scripts/query.py chain  db.table.column <dir>      # field transformation chain
python3 skills/scope-lineage/scripts/query.py impact db.table[.col] <root dir>  # impact analysis
python3 skills/scope-lineage/scripts/query.py trace  db.table[.col] <root dir> \
    [--upstream N] [--downstream N]                # cross-task lineage walk, N hops each way
python3 skills/scope-lineage/scripts/query.py concept-impact <concept id | name> \
    --ontology <ontology dir>/ontology.json --lineage <root dir> \
    [--depth N] [--attribute NAME] [--json]        # concept-level impact analysis
```

These five subcommands are useful to humans too — you can run them without installing any agent.
`chain` bounds expression text by default; add `--expanded` when the complete expression is needed.
Corpus scans retain only the artifact currently being inspected rather than accumulating every
decoded document. `trace` writes a routing index (`.scope-lineage-index.json`) at the corpus root
on first run and refreshes it incrementally by file fingerprint; the index is a disposable cache —
the artifacts stay the single source of truth. `concept-impact` is the one subcommand that also
reads `ontology.json` (`ontology-json/2`): it resolves the concept by id, exact name or unique name
prefix, prints its representation tables (with roles) and concept relations (type, cardinality,
tier), then reuses the same corpus downstream machinery as `trace` to list the downstream tasks of
every representation table — deduplicated per task, each naming the table it read and the hop it was
found at. `--attribute` narrows the answer to that attribute's `sources[]` columns and to the concept
relations whose join columns include it. An ambiguous prefix lists the candidates and exits 2; a
missing or older ontology, an unknown concept and an unknown attribute are one sentence and exit 2
as well.

One workflow in the skill does not go through `query.py`: for "what does this task do / what does this field mean", run `scope-lineage describe --lineage <artifact dir>` first to produce the `semantic.json` / `semantic.md` semantic skeleton and answer by reading `semantic.md` whole; when a business profile is wanted, generate two files from `references/semantic-profile-prompt.md`. `business_profile.md` is the reader's: three pieces — a task semantic card (≤ 1 page, business language, no source tags in the body), a field dictionary (every output column, with a 7-row metric spec card per measure) and an open-questions list (≤ 5 items a business owner can answer in five minutes) — followed by a short appendix only: A 已确认项 / B 备查项与待填取值 / C 风险边界, the three together capped at 1/3 of the body's character count. `business_profile.check.md` is the writer's QA record: input file verification, source tags and evidence, inferred items, the self-consistency pass and the generation self-check — no item dropped, but no longer taking up the reader's page.

The skill also ships a write-back script, `scripts/confirmations.py` (standard library too).
Once the business owner has filled in the `- 答案：` line of each open question in a
`business_profile.md`,

```
python3 skills/scope-lineage/scripts/confirmations.py apply <profile file> --by <name>
```

routes every answer by its own 回写目标 line — `术语` / `值域` merge into
`glossary.overrides.json`, `字段注释` / `表注释` merge into `metadata-patch.json`
(`--dry-run` only prints). `值域` also takes a **family key**, `值域:*.<column>=<value>`:
when one code table has been copied into three or more tables, the owner answers it once
and the answer reaches every table that observed the value. Re-run `glossary --overrides` and
`describe --glossary --metadata-patch`, and those items come back as confirmed facts
instead of open questions, so the list gets shorter every round.

For "what is this batch of tasks about, and how do those things relate" — the business ontology — the route is table semantics then the catalog: write each table's `table-semantics/1` document (`scope-lineage semantic packet` / `validate` / `render`), draft the catalog from them (`scope-lineage catalog digest` → draft → fragments → `catalog merge` / `build` / `render`), and answer with `scope-lineage catalog query`; see [Table semantics](table-semantics.md) and [Ontology catalog](ontology-catalog.md). `scope-lineage ontology` is **key-fold candidates**, not that ontology: it folds tables by shared key-column stems, which makes it a quick structural scan and cross-evidence while drafting, never the answer to a business question. When the user wants that key-level structure: run `scope-lineage ontology --lineage <corpus> --out <dir>`, read 「本体总览」 in `<dir>/ontology.md`, follow the concept table's link to `<dir>/concepts/<file>.md` to find which tables represent it, then read the five ontology sections of `<dir>/tables/<table>.md` (the table-level ER and tables are in `<dir>/appendix.md`, where they are evidence rather than the model); a `hypothesis` or a `conflict` must be presented verbatim and marked `[待确认]`, and answered items are written back into `ontology.overrides.json` per `references/ontology-review-prompt.md` so the next run publishes them as `confirmed`.

The repository holds three skills: `skills/scope-lineage/` answers lineage questions;
`skills/scope-lineage-ontology/` does one thing only -- take a batch of task JSON and table schema
and produce table semantics and a business ontology catalog by the runbook. The second holds that
whole procedure -- the runbook, the step files, the templates, their prompts and scripts -- and
drives it as a loop with the progress script `next_step.py`, plus the rules that cannot be skipped
and the division of roles; see [where to start](task-to-ontology.md). It uses the first one in a
few places (S1 runs its `scripts/query.py`), never the other way round. `skills/scope-lineage-ask/` answers
data questions from a built catalog (问数: the SQL for a number, what a table / column / concept means, a SQL
checked against the catalog) by one fixed walk; the service's ask page follows the same walk. It reaches into
neither of the other two, so it can be installed on its own.

For documenting a batch of tables, drafting the ontology catalog and running an acceptance round, `skills/scope-lineage-ontology/` carries a step-by-step runbook meant to be followed literally: `references/runbook.md` is its index (the overview of the whole procedure and which file holds which step), and each step is one file under `references/steps/` (S0–S13, with its preconditions, copy-ready commands, self-checks, done criterion and the known errors). The fill-in sub-agent prompts are one file each under `references/templates/` (draft, review, re-review, fix, catalog drafting, fragment, answer, grade and second review, plus the checklist, the run ledger and the delivery report); `references/runbook-templates.md` is their index and says how to fill them. The run's `env.sh` is written by `scripts/init_run.py`, not by hand. The orchestrating agent reads the file of the step it is on; each sub-agent gets exactly one filled template. All of these are written in Chinese.

## Installation

**Claude Code**:

```
/plugin marketplace add realyin/scope-lineage
```

Then install the `scope-lineage` plugin. From then on, conversations mentioning lineage, field
provenance, transformation steps, impact analysis, or mapping documents trigger the skill
automatically. The plugin also brings `scope-lineage-ontology`, which triggers when you ask for
table semantics or a business ontology from task JSON and table schema, and `scope-lineage-ask`, which
triggers on data questions against a catalog.

**Codex (native skill installation, recommended)**: Codex has its own Agent Skills mechanism, and
its skill directory format is identical to this repository's — it works as-is. Git is the
distribution channel (`pip install` deliberately does **not** carry the skill files; they are
excluded from the PyPI distribution):

```bash
git clone https://github.com/realyin/scope-lineage ~/tools/scope-lineage
ln -s ~/tools/scope-lineage/skills/scope-lineage ~/.codex/skills/scope-lineage
ln -s ~/tools/scope-lineage/skills/scope-lineage-ontology ~/.codex/skills/scope-lineage-ontology
ln -s ~/tools/scope-lineage/skills/scope-lineage-ask ~/.codex/skills/scope-lineage-ask
```

- **Link both skills**: `scope-lineage` works on its own; `scope-lineage-ontology` carries its
  own runbook and scripts but runs `scope-lineage`'s `scripts/query.py` in S1, and `init_run.py`
  looks for it beside itself (or takes `--lineage-skill <dir>`). Keep both from the same clone.
  `scope-lineage-ask` needs neither: link it alone when the agent only answers data questions.
- **User level** `~/.codex/skills/`: shared by all projects, recommended; **project level**
  `.codex/skills/`: effective only in the current project. Once it is in the skills directory,
  Codex triggers it automatically from the SKILL.md description, the same experience as Claude
  Code.
- Updating: `git -C ~/tools/scope-lineage pull`, and the symlink follows automatically; if your
  agent version does not follow symlinks, copy the directory instead and re-copy on update.
- Upgrading the Core CLI still goes through `pip install --upgrade scope-lineage`. The two channels
  are independent, and the skill's self-check prompts for an upgrade when the version is too old.

**Agents with no skill mechanism (fallback)**: clone as above, then add one line to their rules
file (project-level `AGENTS.md` or the global equivalent):

> For questions about SQL lineage, field transformation, impact analysis, or mapping documents,
> first read `~/tools/scope-lineage/skills/scope-lineage/SKILL.md` and follow it.
> To produce table semantics or a business ontology from task JSON and table schema, first read
> `~/tools/scope-lineage/skills/scope-lineage-ontology/SKILL.md` and follow it.
> To answer a data question from an ontology catalog, first read
> `~/tools/scope-lineage/skills/scope-lineage-ask/SKILL.md` and follow it.

Relative paths inside the skill (`scripts/query.py`, `references/...`) resolve against SKILL.md's
own directory, so **the project being analyzed does not need to contain these files** — you can ask
in any warehouse project. The skill's content depends on no agent-proprietary mechanism; every
agent reads the same guidance.

## Team-private metadata configuration

The schema / DDL metadata paths of a real corpus are private team information and **do not go into
the skill itself**. The convention is to put them in the local file
`~/.scope-lineage/defaults.json`:

```json
{
  "schema": "/path/to/rich-json-metadata-dir",
  "schema_fallback": ["/path/to/fallback-schema.csv"],
  "target_ddl_metadata": "/path/to/target-ddl-dir",
  "catalog_prefixes": "warehouse_catalog,spark_catalog"
}
```

`catalog_prefixes` is optional — leave it out unless you are sure the leading segment is a catalog.

The skill looks this file up before every parse and translates the keys into the matching flags;
when the file does not exist and a real task is being parsed, the skill asks where the metadata is
rather than parsing bare (a bare parse degrades silently — see
`skills/scope-lineage/references/metadata-inputs.md`).

## Version requirement

The minimum version depends on the workflow: parsing, derivation chains, impact analysis and mapping
documents need ≥ 0.2.0; table semantics, the ontology catalog and acceptance, run through the skill's
runbook, need ≥ 0.9.0 (the per-workflow table is in `SKILL.md`, "Setup check"). The skill's self-check uses `scope-lineage --version` (available
from 0.2.1; on 0.2.0 it falls back to
`python3 -c "import importlib.metadata as m; print(m.version('scope-lineage'))"`). Older versions
silently produce the removed per-statement format — `query.py` says so explicitly when it meets such
an artifact, but the parse itself has already been wasted.
