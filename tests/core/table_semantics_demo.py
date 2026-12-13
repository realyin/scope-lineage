"""Shared helpers for the table-semantics tests: the demo corpus, its packets, the example.

The demo corpus (``examples/catalog-demo-corpus``) is parsed and packed exactly as the
docs tell a reader to, and the hand-written example document
(``examples/table-semantics/``) is validated against the packet of the table it
describes. Every failing fixture is that example with exactly one thing changed, so a
test names the one check it is about and a clean run of the example proves the fixture
broke nothing else.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from .catalog_demo import CORPUS

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples" / "table-semantics"
DEMO_TABLE = "demo_dwd.dwd_party_customer_info_df"
# A table the demo corpus only reads; DEMO_TABLE's task reads it.
SOURCE_TABLE = "demo_ods.ods_core_customer_df"
EXAMPLE = EXAMPLES / f"{DEMO_TABLE}.json"
CONFIRMATIONS = EXAMPLES / "confirmations.json"
# The demo corpus names its tables by the `_df` / `_di` convention; the packets are built
# with it configured, the way the docs pack the demo (WP11: off unless a caller sets it).
DEMO_PROFILE = ROOT / "examples" / "domain-profile" / "domain-profile.json"


def run(*argv: str) -> int:
    from scope_lineage.cli import main

    return main([str(arg) for arg in argv])


def parse_corpus(corpus: Path, target: Path) -> Path:
    code = run(
        "parse", "--input-dir", corpus / "tasks",
        "--schema", corpus / "schema_info.json", "--out", target,
    )
    assert code == 0, "the corpus must parse"
    return target


def pack(
    corpus: Path, lineage: Path, out: Path, *extra: str, profile: Path | None = DEMO_PROFILE
) -> int:
    return run(
        "semantic", "packet", "--lineage", lineage, "--tasks", corpus / "tasks",
        "--schema", corpus / "schema_info.json", "--out", out, *extra,
        *(["--domain-profile", profile] if profile else []),
    )


def demo_packets(work: Path) -> Path:
    """Parse and pack the demo corpus into ``work``; the packet directory."""
    lineage = parse_corpus(CORPUS, work / "lineage")
    assert pack(CORPUS, lineage, work / "packets") == 0
    return work / "packets"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def packet_of(packets: Path, table: str = DEMO_TABLE) -> dict:
    return read_json(packets / table / "packet.json")


def example(packets: Path | None = None) -> dict:
    """A fresh copy of the example; its digest set to the packet's when one is given.

    The digest pins how the installed sqlglot renders every expression, so the example is
    held to its *content* here and to its digest only by the stale-digest test.
    """
    document = copy.deepcopy(read_json(EXAMPLE))
    if packets is not None:
        document["packet_digest"] = packet_of(packets)["packet_digest"]
    return document


def copy_corpus(target: Path) -> Path:
    shutil.copytree(CORPUS, target)
    return target


def source_document(packet: dict) -> dict:
    """A clean ``kind: "source"`` document for SOURCE_TABLE over its source packet."""
    document = example()
    for key in ("task", "tasks", "steps", "concept"):
        document.pop(key, None)
    document.update(kind="source", table=SOURCE_TABLE, packet_digest=packet["packet_digest"], rules=[])
    summary = document["summary"]
    summary.update(
        what="核心系统导出的客户注册记录。",
        row={"text": "一条客户注册记录。", "grain_columns": ["cust_no", "dt"],
             "grain_source": "inferred", "unique": "unknown", "sources": ["inferred"]},
        refresh={"cycle": "daily", "time": "snapshot", "sources": ["metadata"],
                 "how_to_read": "按 dt 分区读某一天。"},
        scope=[], upstream=[],
        downstream=[{"task": "dwd_party_customer_info_daily", "table": DEMO_TABLE}],
        watch=[], questions=[],
    )
    document["columns"] = [
        {"column": column["name"], "meaning": column["comment"] or column["name"],
         "category": "time" if column["name"] == "dt" else "descriptive",
         "derivation": "", "sources": ["metadata"], "confidence": "medium"}
        for column in packet["target"]["columns"]
    ]
    return document
