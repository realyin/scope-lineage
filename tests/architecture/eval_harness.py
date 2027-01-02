"""A made-up run directory for the evaluation scripts: one loan table, one channel table.

``ontology()`` fills every field a catalog file can write (the coverage test holds it to that),
so a field the statement list forgets shows up as a value missing from its output.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "scope-lineage-ontology" / "scripts"
LOAN, CHANNEL, REPORT = "demo_dwd.loan_df", "demo_ods.channel", "demo_ads.loan_report"
STATUS = {"status": "drafted", "source": "llm", "evidence": []}
OWNER = {"status": "confirmed", "source": "owner", "evidence": []}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def jsonl(path: Path, rows: list[dict]) -> Path:
    return write(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def script(name: str, *args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def ontology() -> dict:
    return {
        "doc_format": "ontology-json/3",
        "catalog": {"name": "demo", "description": "made up", "format": "1"},
        "domains": [{"id": "domain:lending", "name": "贷款域", "description": "loans", "notes": "n", **STATUS}],
        "identifiers": [
            {"id": "id:loan_no", "name": "借据号", "identifies": "concept:loan", "format": "L plus ten digits",
             "scope": {"per": ["concept:channel"], "by": [{"column": "src_sys", "table": "demo_dwd.src"}]},
             "arises_when": {"condition": "when the loan is paid out", "state": "concept:loan#open"},
             "spellings": [{"column": "loan_no", "table": LOAN, "codes_unconfirmed": True}],
             "maps_to": [{"identifier": "id:channel_code", "cardinality": "many_to_one", "via": ["demo_dwd.map_t"]}],
             "notes": "loan number note", **STATUS},
            {"id": "id:channel_code", "name": "渠道编码", "identifies": "concept:channel", "scope": "global", **OWNER},
            {"id": "id:other_no", "name": "其他号", "identifies": "concept:other", "scope": "global", **STATUS},
        ],
        "code_sets": [
            {"id": "code:loan_status", "name": "借据状态", "definition": "where a loan stands", "notes": "status note",
             "value_kind": "label", "members_of": "concept:channel",
             "values": [{"value": "1", "meaning": "open", "kind": "label", "key": "k1", "retired": True, "unconfirmed": False},
                        {"value": "9", "meaning": "maybe written off", "retired": False, "unconfirmed": True}], **STATUS},
            {"id": "code:reason", "name": "原因", "values": [], "lookup": {
                "table": "demo_dim.codes", "code_column": "code_val", "meaning_columns": [{"column": "code_desc", "lang": "zh"}],
                "key_column": "dict_key", "filter": {"code_type": "Reason"}, "valid_from": "vbegin", "valid_to": "vend"}, **STATUS},
            {"id": "code:unused", "name": "没用到", "values": [], **STATUS},
        ],
        "concepts": [
            {"id": "concept:loan", "kind": "entity", "name": "借据", "definition": "money lent once", "domain": "domain:lending",
             "synonyms": ["借条"], "identifiers": ["id:loan_no"], "primary_identifier": "id:loan_no", "notes": "loan note", "replaced_by": "concept:loan_v2",
             "states": {"attribute": "attr:loan.status", "values": [{"value": "open", "name": "未结清"}, {"value": "done", "name": "已结清"}],
                        "transitions": [{"event": "concept:repayment", "from": "open", "to": "done"}]},
             "attributes": [
                 {"id": "attr:loan.amount", "name": "放款金额", "definition": "the amount paid out", "category": "measure",
                  "type": "decimal(18,2)", "unit": "CNY", "additivity": "additive", "derivation": "sum of parts", "synonyms": ["lent sum"],
                  "contrasts": [{"with": "attr:loan.fee", "how": "the fee is not in it"}],
                  "notes": "amount note", "replaced_by": "attr:loan.amount_v2", **STATUS},
                 {"id": "attr:loan.fee", "name": "费用", "definition": "the fee", "category": "measure",
                  "additivity": "additive", "notes": "fee note。待 owner 确认：单位", "free_text": True, **STATUS},
                 {"id": "attr:loan.status", "name": "状态", "definition": "where it stands", "category": "state",
                  "code_set": "code:loan_status", **OWNER}], **STATUS},
            {"id": "concept:channel", "kind": "entity", "name": "渠道", "definition": "where a loan is sold", "domain": "domain:lending",
             "synonyms": [], "attributes": [{"id": "attr:channel.name", "name": "渠道名", "definition": "its name",
                                              "category": "descriptive", **STATUS}], **STATUS},
            {"id": "concept:repayment", "kind": "event", "name": "还款", "definition": "money paid back", "domain": "domain:lending",
             "synonyms": [], "occurred_at": "attr:repayment.at",
             "participants": [{"role_name": "payer", "concept": "concept:borrower", "cardinality": "one"}],
             "attributes": [{"id": "attr:repayment.at", "name": "还款时间", "definition": "when", "category": "time", **STATUS}], **STATUS},
            {"id": "concept:borrower", "kind": "role", "name": "借款人", "definition": "who owes", "domain": "domain:lending", "synonyms": [],
             "player": "concept:customer", "context": "domain:lending", "condition": "owes at least one loan", "attributes": [], **STATUS},
            {"id": "concept:other", "kind": "entity", "name": "其他", "definition": "elsewhere", "domain": "domain:lending",
             "synonyms": [], "attributes": [], **STATUS},
        ],
        "relations": [
            {"id": "rel:loan_channel", "kind": "association", "from": "concept:loan", "to": "concept:channel", "name": "售自",
             "inverse_name": "售出", "cardinality": {"from": "0..*", "to": "1"}, "definition": "sold in one channel", "notes": "rel note", **STATUS},
            {"id": "rel:derived", "kind": "participation", "from": "concept:borrower", "to": "concept:repayment", "name": "payer",
             "cardinality": {"from": "1", "to": "0..*"}, "derived_from": {"event": "concept:repayment", "role_name": "payer"}, **STATUS}],
        "constraints": [
            {"id": "cons:amount", "kind": "value_domain", "on": "attr:loan.amount", "expression": "amount is over zero",
             "strength": "hard", "rules": [f"{LOAN}#r1"], "predicate": {"column": "amt", "op": ">", "value": 0}, "notes": "cons note", **STATUS}],
        "metrics": [
            {"id": "metric:lent", "name": "放款总额", "definition": "all money lent", "on": "concept:loan", "measure": "attr:loan.amount",
             "aggregation": "sum", "filter": "open loans only", "constraints": ["cons:amount"], "time_window": "one day",
             "dimensions": ["concept:channel"], "additivity": "semi_additive", "unit": "USD", "notes": "metric note", "replaced_by": "metric:lent_v2",
             "variant_of": {"metric": "metric:lent_all", "difference": "leaves out closed loans"}, **STATUS}],
        "terms": [{"term": "欠条", "refers_to": "concept:loan", "preferred": False, "notes": "term note", **STATUS}],
        "representations": [
            {"table": LOAN, "concept": "concept:loan", "kind": "core",
             "grain": {"identifiers": ["id:loan_no"], "extra": ["batch_day"], "source": "proven"},
             "time": "snapshot", "inner_snapshot": {"column": "week_date", "copies": "many"}, "scope": ["loans paid out", "no test loans"],
             "refresh": "daily", "table_status": "deprecated", "replaced_by": "demo_dwd.loan_v2", "notes": "table note",
             "bindings": [
                 {"column": "loan_no", "to": "identifier", "ref": "id:loan_no", **STATUS},
                 {"column": "channel_code", "to": "foreign_identifier", "ref": "id:channel_code", "relation": "rel:loan_channel", **STATUS},
                 {"column": "channel_name", "to": "foreign_attribute", "ref": "attr:channel.name", "via": "channel_code", "lang": "zh", **STATUS},
                 {"column": "amt", "to": "attribute", "ref": "attr:loan.amount", "derivation": "paid minus returned", "repeats_over": ["term_no"],
                  "notes": "bind note", **STATUS},
                 {"column": "amt_usd", "to": "attribute", "ref": "attr:loan.amount", **STATUS},
                 {"column": "fee", "to": "attribute", "ref": "attr:loan.fee", **STATUS},
                 {"column": "status", "to": "attribute", "ref": "attr:loan.status", "code_map": {"1": "still open"},
                  "code_sets": ["code:reason"], "code_sets_by": "lookup", "holds": ["key"], **STATUS},
                 {"column": "dt", "to": "technical", "time_role": "partition", **STATUS}], **STATUS},
            {"table": CHANNEL, "concept": "concept:channel", "kind": "extension", "grain": {"identifiers": ["id:channel_code"], "source": "inferred"},
             "time": "snapshot", "scope": [], "table_status": "active",
             "bindings": [{"column": "channel_code", "to": "identifier", "ref": "id:channel_code", **STATUS},
                          {"column": "channel_name", "to": "attribute", "ref": "attr:channel.name", **STATUS}], **STATUS}],
        "reports": [
            {"table": REPORT, "name": "放款报表", "definition": "loans by region", "time": {"column": "week_dt", "kind": "incremental"},
             "refresh": "weekly", "table_status": "deprecated", "replaced_by": "demo_ads.report_v2", "notes": "report note", "rules": [f"{REPORT}#r1"],
             "views": [{"name": "by region", "fix": {"row_type": "region"},
                        "dimensions": [{"column": "region", "concept": "concept:region", "ref": "attr:region.name", "relation": "rel:in_region",
                                        "level": "province", "notes": "dim note"}],
                        "additive_rows": [{"name": "plain rows", "column": "region_type", "values": ["leaf"], "rest": True,
                                           "definition": "each region once", "constraints": ["cons:leaf"], "rules": [f"{REPORT}#r2"], "evidence": [], "notes": "add note"}],
                        "other_rows": [{"column": "region_kind", "values": ["total"], "covers": "every region", "overlaps": ["plain"],
                                        "definition": "the total line", "constraints": ["cons:total"], "rules": [f"{REPORT}#r3"], "evidence": [], "notes": "other note"}]}],
             "measures": [{"column": "lent_amt", "metric": "metric:lent", "unmapped": "no metric yet",
                           "slice": {"period": "last year", "members": [{"of": "concept:channel", "values": ["online"]}]},
                           "unit": "EUR", "derivation": "summed by region", "notes": "measure note", "rules": [f"{REPORT}#r4"], **STATUS}], **STATUS}],
    }


def card(name: str, writers=(), readers=()) -> dict:
    return {"table": f"cat.{name}", "produced_by": [{"task": t, "statement_id": "stmt:001"} for t in writers],
            "consumed_by": [{"task": t, "statement_id": "stmt:001"} for t in readers]}


def lineage(run: Path, task: str, sql: str) -> None:
    write(run / "artifacts" / task / "lineage.json", {
        "task_id": task, "statement_sequence": [{"statement_id": "stmt:001", "normalized_sql": sql}]})


TASK_SQL = "INSERT OVERWRITE TABLE demo_dwd.loan_df\nSELECT loan_no, paid - returned AS amt\nFROM demo_ods.loan_src\nWHERE is_test = 0"


def make_run(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    write(run / "onto/ontology.json", ontology())
    write(run / "tables.txt", f"{LOAN}\n{CHANNEL}\n{REPORT}\n")
    write(run / "corpus/tables.json", {"tables": [
        card(LOAN, writers=["t_loan"], readers=["t_report"]), card(CHANNEL, readers=["t_loan"]),
        card(REPORT, writers=["t_report"]), card("demo_ods.loan_src", readers=["t_loan"])]})
    write(run / "catalog_changes.md", f"- {LOAN}#r9 skip: load window only\n- concept:loan states skip: none\n- demo_dwd.elsewhere#r1 skip: other\n")
    lineage(run, "t_loan", TASK_SQL)
    lineage(run, "t_report", "INSERT INTO demo_ads.loan_report SELECT 1")
    write(tmp_path / "tasks/t_loan.json", {"sql": TASK_SQL})
    return run


def make_list(run: Path, *args) -> dict:
    done = script("eval_list.py", run, "--materials", run.parent / "tasks", *(args or ("--all",)))
    assert done.returncode == 0, done.stderr
    return json.loads((run / "evaluation/statements.json").read_text(encoding="utf-8"))
