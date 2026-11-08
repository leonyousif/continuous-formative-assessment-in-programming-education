"""Fresh local Zita + Majordomo results; no Flask, iLearn or LLM is started."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
MAJORDOMO = Path(os.environ.get("TASK2_MAJORDOMO", r"C:\Users\leony\Desktop\majordomo"))
JAVA = Path(os.environ.get("TASK2_JAVA", r"C:\Program Files\Java\jdk-17\bin\java.exe"))
sys.path.insert(0, str(MAJORDOMO))
os.environ["PATH"] = str(JAVA.parent) + os.pathsep + os.environ["PATH"]

from engine.pipeline.display import filter_for_display
from engine.pipeline.metrics import compute_metrics, read_source_code
from engine.pipeline.metrics.calculator import compute_content_hash
from engine.pipeline.rules import RULES
from engine.pipeline.zita.ruleset_generator import generate_ruleset
from engine.pipeline.zita.runner import run_zita_detailed
from engine.pipeline.zita.derived import apply_derived_matches, apply_derived_rules


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    output = ROOT / "evidence" / "analysis"
    output.mkdir(parents=True, exist_ok=True)
    jar = ROOT / "vendor" / "Zita" / "target" / "Zita.jar"
    overlay = output / "majordomo-overlay.xml"
    ruleset = generate_ruleset(str(overlay))
    commit = subprocess.check_output(["git", "-C", str(ROOT / "vendor" / "Zita"), "rev-parse", "HEAD"], text=True).strip()
    sources = [
        MAJORDOMO / "engine" / "VERSION", MAJORDOMO / ".zita-version",
        MAJORDOMO / "engine/pipeline/rules/registry.py",
        MAJORDOMO / "engine/pipeline/zita/runner.py",
        MAJORDOMO / "engine/pipeline/zita/derived.py",
        MAJORDOMO / "engine/pipeline/zita/ruleset_generator.py",
        MAJORDOMO / "engine/pipeline/display/filter.py",
        MAJORDOMO / "engine/pipeline/metrics/calculator.py",
        Path(r"D:\moodle\public\version.php"),
        Path(r"D:\compTHESISagy\literature_review\thesis_a_conversion\ThesisA.docx"),
        Path(r"D:\compTHESISagy\literature_review\thesis_a_conversion\Literature_Review_Thesis_A_Moodle.md"),
    ]
    provenance = {
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "majordomo_version": (MAJORDOMO / "engine/VERSION").read_text().strip(),
        "zita_pin": (MAJORDOMO / ".zita-version").read_text().strip(),
        "zita_commit": commit, "jar_sha256": sha(jar),
        "python": sys.version, "java": subprocess.check_output([str(JAVA), "-version"], stderr=subprocess.STDOUT, text=True).strip(),
        "configuration_sha256": sha(overlay),
        "configuration": {"active_topics": "Majordomo defaults (all topics)", "level_threshold": 1.0, "disabled_rules": [], "property_overrides": {}},
        "source_sha256": {str(path): sha(path) for path in sources},
    }
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    summary = {}
    for name in ("a1", "a2", "b1", "invalid"):
        sketch = ROOT / "fixtures" / name
        command = [str(JAVA), "-jar", str(jar), "--project", str(sketch), "--rules", str(ruleset), "--renderer", "handover"]
        process = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        (output / f"{name}.stderr.txt").write_text(process.stderr, encoding="utf-8")
        raw = json.loads(process.stdout)
        if raw.get("buildErrors") and name != "invalid":
            raise RuntimeError(f"{name}: Zita reported build errors")
        if name == "invalid":
            assert raw.get("buildErrors"), "Malformed fixture must exercise a real parser failure"
        (output / f"{name}.zita.json").write_text(json.dumps(raw, indent=2, sort_keys=True), encoding="utf-8")
        rules, violations, matches = run_zita_detailed(sketch, jar, ruleset)
        assert rules == apply_derived_rules(raw["rules"]), "Local Majordomo runner disagreed with raw Zita outcomes"
        assert matches == apply_derived_matches(rules, raw.get("matches", {}))
        assert violations == raw.get("violations", {})
        assert set(rules.values()) <= {"pass", "fail", "N/A"}
        display = filter_for_display(rules)
        visible = [rule for group in display["topic_results"].values() for rule in group]
        visible += display["pdps_results"] + display["out_of_scope_results"]
        assert all("student" in RULES[item["rule_name"]].audiences for item in visible)
        assert all(item["result"] == rules[item["rule_name"]] for item in visible)
        result = {
            "fixture": name, "content_hash": compute_content_hash(sketch),
            "majordomo_version": provenance["majordomo_version"], "zita_version": provenance["zita_pin"],
            "zita_commit": commit, "configuration_sha256": sha(overlay),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "analysis_state": "error" if raw.get("buildErrors") else "available",
            "build_errors": raw.get("buildErrors", []),
            "rules": rules, "violations": violations, "matches": matches,
            "metrics": compute_metrics(read_source_code(sketch)), "student_display": display,
        }
        (output / f"{name}.majordomo.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
        summary[name] = {
            "outcomes": {value: list(rules.values()).count(value) for value in ("pass", "fail", "N/A")},
            "visible_rules": len(visible), "metrics": result["metrics"], "zita_exit": process.returncode,
        }
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
