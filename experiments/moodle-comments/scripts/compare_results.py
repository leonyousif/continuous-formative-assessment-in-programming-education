"""Compare stable research outcomes, independent of host paths and timestamps."""
import json
from pathlib import Path

FIXTURES = ("a1", "a2", "b1", "invalid")
ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/analysis"


def visible(result):
    display = result["student_display"]
    rows = [row for group in display["topic_results"].values() for row in group]
    rows += display["pdps_results"] + display["out_of_scope_results"]
    return sorted((row["rule_name"], row["result"]) for row in rows)


def differences(actual, expected):
    fields = ("fixture", "content_hash", "majordomo_version", "zita_version", "zita_commit",
              "configuration_sha256", "analysis_state", "rules", "metrics")
    changed = [key for key in fields if actual[key] != expected[key]]
    if len(actual["rules"]) != 258 or len(actual["metrics"]) != 10:
        changed.append("coverage")
    if visible(actual) != visible(expected):
        changed.append("visible_rules")
    errors = lambda row: [message.splitlines() for message in row["build_errors"]]
    if errors(actual) != errors(expected) or bool(actual["build_errors"]) != (expected["fixture"] == "invalid"):
        changed.append("build_errors")
    return changed


def compare(output):
    report = {}
    for name in FIXTURES:
        filename = f"{name}.majordomo.json"
        actual = json.loads((output / filename).read_text(encoding="utf-8"))
        expected = json.loads((ARCHIVE / filename).read_text(encoding="utf-8"))
        changed = differences(actual, expected)
        report[name] = {"differences": changed, "rules": len(actual["rules"]),
                        "metrics": len(actual["metrics"]), "visible": len(visible(actual))}
        print(f"{name}: " + (f"changed {', '.join(changed)}" if changed else "matched"))
    passed = not any(row["differences"] for row in report.values())
    (output / "comparison.json").write_text(
        json.dumps({"passed": passed, "fixtures": report}, indent=2) + "\n", encoding="utf-8")
    if not passed:
        raise ValueError("Results differ from the research snapshot. See comparison.json.")
    print("Matched 4 fixtures, 1,032 rule outcomes and 40 metric values.")
