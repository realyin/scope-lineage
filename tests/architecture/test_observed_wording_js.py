"""The service pages say a data check's figures in the words the catalog pages and the
context pack use: ``service/.../static/checks.js`` and ``scope_lineage.catalog.observed``
are both run on ``tests/core/fixtures/observed/wording.json`` (input summary ->
expected words). The Python side runs in tests/core; this side needs node. Under CI (the
``CI`` variable GitHub Actions sets; its ubuntu images carry node) a missing node fails the
test instead of skipping it, so the JS side cannot drift unseen."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ROOT / "service" / "scope_lineage_service" / "static" / "checks.js"
CASES = ROOT / "tests" / "core" / "fixtures" / "observed" / "wording.json"

SCRIPT = """
import * as w from "CHECKS";
const cases = JSON.parse(process.argv[1]);
const said = cases.map((c) => {
  const s = c.summary;
  switch (c.words) {
    case "rate": return w.rateText(s.part, s.whole);
    case "when": return w.checkWhenText(s);
    case "reference": return w.referenceCheckText(s);
    case "fanout": return w.fanoutCheckText(s, c.holder);
    case "grain": return w.grainCheckText(s);
    case "values": return w.valuesCheckText(s);
    default: throw new Error(c.words);
  }
});
process.stdout.write(JSON.stringify(said));
"""


def test_the_service_pages_say_each_case_as_the_python_side_does():
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("node is required under CI to check static/checks.js")
        pytest.skip("node is not installed")
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    done = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT.replace("CHECKS", CHECKS.as_uri()),
         json.dumps(cases, ensure_ascii=False)],
        capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    said = json.loads(done.stdout)
    assert [(c["words"], text) for c, text in zip(cases, said)] == \
        [(c["words"], c["text"]) for c in cases]
