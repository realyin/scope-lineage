[中文](../zh-CN/README.md) | English

# Scope Lineage Documentation Map

Scope Lineage turns Spark/Hive SQL into two kinds of machine-consumable facts:

- `lineage.json`: the structure, logic, and field provenance the SQL has already proven;
- `diagnostics.json`: the uncertainty, degradations, and fact gaps found while parsing.

**Want task semantics, table semantics and a business ontology from task JSON and table schema? Read [where to start](task-to-ontology.md) first.**
The five-minute path in item 2 below stops at `ontology`, which is only key-fold candidates, not a business ontology.

If this is your first contact with the project, read in this order:

1. [Project README](../../README.md): what problem the tool solves and what the artifacts are worth;
2. [End-to-end workflow: from task JSON to profiles and ontology](workflow.md): the whole pipeline in one place — in what order `glossary` / `tables` / `describe` / `ontology` run after `parse`, what each step needs from the one before it, where a person or an agent enters, and how confirmed answers are written back; read this when you are unsure which command comes next;
3. [Installation and usage guide](getting-started.md): install, run your first parse, and learn the common CLI and Python API;
4. [Scope Lineage: turning complex SQL back into verifiable field transformation chains](value-and-use-cases.md): a full worked case covering transformation lineage, verifiable lineage, and practical value;
5. [Input formats](input-formats.md): how SQL, task JSON, Schema, and target-table metadata are passed in;
6. [Statement level or task level? Choose by scenario](contract-selection.md): field lineage and transformation-step analysis read the embedded statement documents; audits, incident forensics, and final table state read the task-level fields — pick the right level before reading the details;
7. [`lineage.json` output contract](lineage-json.md): work through the top-level fields, scopes, logic blocks, field mapping chains, and end-to-end lineage;
8. [`diagnostics.json` output contract](diagnostics-json.md): warnings, fact gaps, and which results must not be treated as proven facts.
9. [Task Lineage 2.0](task-lineage-v2.md): DELETE/TRUNCATE/UPDATE, row-set effects, and multi-statement final table state.
10. [`mapping.md` field mapping document](mapping-doc.md): use `scope-lineage render` to turn the contract into a mapping document readable by both humans and machines.
11. [`semantic.json` / `semantic.md` task-semantic description](semantic-doc.md): use `scope-lineage describe` to derive a deterministic semantic skeleton from the contract — output shape and grain, the processing chain, the rule list, and field semantics, each line carrying its source tag and evidence id; business naming is not part of it.
12. [`tables.json` / `tables.md` corpus-level table cards](tables-doc.md): use `scope-lineage tables` to aggregate a whole corpus into one card per table — who writes it, what a row represents, who reads it and which columns; `describe --tables` lets a task profile cite its upstream cards.
13. [`glossary.json` / `glossary.md` term and value dictionary](glossary-doc.md): use `scope-lineage glossary` to aggregate a whole corpus into one dictionary keyed by column name — comments merged across tables, observed constant values, and the enums the SQL proved closed; meanings come only from human confirmation and literal comment hits, and `describe --glossary` wires it into `fields[].value_domain`.
14. [`ontology.json` / `ontology.md` key-fold candidates](ontology-doc.md): use `scope-lineage ontology` to fold a whole corpus, on top of the cards and the dictionary, into tiered key-fold candidates — a quick structural scan and cross-evidence while drafting, **not the business ontology** (that is table semantics → the catalog, items 15 and 16) — the concepts folded by shared key stems and the relations between them, the tables that represent them and the JOIN evidence beneath, identity keys, constraints, and cross-task contradictions; the index opens on the concept overview and links each concept to its own `concepts/<file>.md` (everything table-level is in `appendix.md`), every table card gains five sections (identity / relations / constraints / synonyms / open items), and human answers come back through `--overrides` as a fifth tier, `confirmed`; the business naming and the class hierarchy are left to a person or an agent.
15. [Ontology catalog (`catalog-yaml/1`) and `ontology-json/3`](ontology-catalog.md): the concept-first source of truth a person maintains — domains, identifiers, entities, events, roles, states, relations, constraints, terms, and the mapping of tables and columns onto them; `scope-lineage catalog validate` checks it and `scope-lineage catalog build` normalises it into `ontology-json/3`. This, drafted from table semantics, is the business ontology; the `ontology` command above is key-fold candidates and stays for one more release.
16. [Table semantics (`table-semantics/1`)](table-semantics.md): what one target table means, written for a business reader by a model and held to the facts by machine — `scope-lineage semantic packet` gathers each table's metadata, producing tasks with their SQL, input tables and lineage facts into a material packet, `scope-lineage semantic validate` checks a written document against its schema and the packet (thirteen cross checks, a per-item rewrite list), `scope-lineage semantic confirm` writes a person's answers back, and `scope-lineage semantic render` renders one page per table and an index, linked to the catalog's concept pages; `scope-lineage semantic status` reports where each table of a run stands and batches the tables the next step still needs.
17. [Acceptance question sets (`question-set/1`)](questions.md): test generated pages with questions — `scope-lineage questions validate` checks a question set or a grades file, `scope-lineage questions sheet` writes the answerer's sheet (questions only), `scope-lineage questions grading-sheet` puts each question's reference answer, evidence and the answer side by side for the grader, and `scope-lineage questions score` sums a round by type, table and gap, with earlier rounds as comparison columns; subsets by id or table keep a round cheap.
18. [AI agent skill](agent-skill.md): let Claude Code, Codex, and other AI coding agents use lineage parsing, field transformation chains, and mapping documents directly.
19. [Domain profile (`domain-profile/1`)](domain-profile.md): the package ships generic defaults only; a business's qualifiers, concept words and a warehouse's table-name suffix convention come from one file passed with `--domain-profile` (or named once in `SCOPE_LINEAGE_DOMAIN_PROFILE`) to `semantic packet`, `semantic validate` and `ontology`; without one at hand, `domain-profile evidence` / `check` count the corpus's evidence and check a model's draft, enabled once a person confirms it.
20. [Recorded catalog changes (`catalog-changes/1`)](catalog-changes.md): edit a run's merged catalog through a ledger — `scope-lineage catalog changes preview | apply | undo | log | replay` keep who changed what, when and why, take a change back, and put the changes back after the drafts are merged again.
21. [Evaluate an ontology catalog](ontology-evaluation.md): independent reviewers compare a finished catalog with the raw material — when to use it, how to read the report, and a prompt to hand to an agent (optional step S11b, on trial).

## From question to field

| The question you need answered | Read this first |
| --- | --- |
| Which table does the task write, and with what write mode? | `target_table`, `stmt_kind`, `target_partition_*` |
| Which physical tables does the task read? | `source_tables` |
| How are CTEs, subqueries, and UNIONs connected? | `scope_graph`, `scopes.<scope_id>.depends_on` |
| What does one query block do? | `scopes.<scope_id>.logic_blocks[]`, `scope_profile.steps[]` |
| What is the SQL expression behind an output field? | `scopes.ROOT.outputs[]` |
| Which physical fields does a target field ultimately come from? | `end_to_end_lineage[]` |
| Which query blocks and transformation steps did a field pass through? | `field_mapping_chains[].ordered_steps[]` |
| What are the JOIN keys and the extra filters? | `logic_blocks[].join_relation_detail` |
| What are the aggregation's group by and metric expressions? | `logic_blocks[].aggregation_detail` |
| How does a window function partition and order? | `logic_blocks[].window_specification` |
| Was `SELECT *` actually expanded? | `scopes.*.outputs[]`, `diagnostics.json.warnings[]` |
| Is a lineage edge complete and trustworthy? | `trace_complete` / `trace_status`, `missing_reasons`, `ambiguities` |
| Why can a field's source not be determined? | `diagnostics.json.lineage_fact_gaps[]` |
| How do DELETE/TRUNCATE affect the final table? | v2 `statement_sequence[]`, `table_state_graph`, `final_table_states` |

## The boundary between facts and higher-level knowledge

Core outputs traceable facts; it does not generate business conclusions directly. For example:

- Core can prove that `paid_amount_30d` uses `SUM(CASE WHEN ...)` and comes from `dwd.order_detail.pay_amount`;
- an upper-layer Agent can explain that fact as "paid amount over the last 30 days";
- Core will not guess from the field name alone that this is a revenue, risk, or customer-value metric.

That boundary lets an AI's answer fall back to SQL expressions, scopes, fields, and diagnostic evidence, instead of resting on a single natural-language guess nobody can re-check.
