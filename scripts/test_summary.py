"""Export test names and results only. Never publish a raw JUnit report."""

import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

root = Path(__file__).resolve().parents[1]
run = ElementTree.parse(root / ".cache/results.xml")
cases = run.findall(".//testcase")
checks = [
    {
        "name": item.attrib["name"],
        "result": next(
            (
                state
                for state in ("failure", "error", "skipped")
                if item.find(state) is not None
            ),
            "passed",
        ),
    }
    for item in cases
]
sources = sorted((root / "backend").glob("*.py")) + [
    root / "backend/schema.sql",
    root / "tests/test_flow.py",
]
fingerprint = hashlib.sha256()
for source in sources:
    fingerprint.update(source.read_text(encoding="utf8").encode("utf8"))
output = {
    "mode": "Local PostgreSQL, fictional fixtures and mock HTTP",
    "source_sha256": fingerprint.hexdigest(),
    "passed": sum(t["result"] == "passed" for t in checks),
    "total": len(checks),
    "tests": checks,
}
if not checks:
    raise SystemExit("No test cases in the report")
(root / "docs/local-results.json").write_text(
    json.dumps(output, indent=2) + "\n", encoding="utf8"
)
print(output["passed"], "passed of", output["total"])
