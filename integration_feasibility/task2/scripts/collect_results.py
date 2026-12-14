"""Fresh local Zita + Majordomo results; no Flask, iLearn or LLM is started."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
from datetime import datetime, timezone

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/analysis"
MAJORDOMO_REV = "8ab12c4a1ac1d3c23e861f5ca9951e6cd3848115"
ZITA_REV = "0f479da2b43830195d4d4ae4a805f75e48e636c9"
FIXTURES = ("a1", "a2", "b1", "invalid")


def archived_sources(provenance):
    """Read both the original Windows keys and portable source identifiers."""
    sources = {}
    for key, digest in provenance["source_sha256"].items():
        name = key.replace("\\", "/")
        if name.startswith("majordomo/") or "/majordomo/" in name:
            sources[name.split("majordomo/")[-1]] = digest
    if "engine/pipeline/metrics/calculator.py" not in sources:
        raise ValueError("Missing archived calculator digest")
    return sources


def check_revision(root, expected):
    if not (root / ".git").exists():
        raise ValueError(f"Missing Git checkout at {root}")
    git = ["git", "-C", str(root)]
    rev = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if rev != expected or subprocess.run([*git, "diff", "--quiet", "HEAD"]).returncode:
        raise ValueError(f"Expected a clean checkout of {expected} at {root}")


def validate_sources(root, provenance):
    hashes = {}
    for name, expected in archived_sources(provenance).items():
        raw = (root / name).read_bytes()
        # The original source checkout and overlay were written on Windows.
        windows = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        if hashlib.sha256(windows).hexdigest() != expected:
            raise ValueError(f"Source differs from the archived version: {name}")
        hashes["majordomo/" + name] = hashlib.sha256(raw).hexdigest()
    return hashes


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if not os.getenv("TASK2_MAJORDOMO"):
        raise ValueError("Set TASK2_MAJORDOMO to a pinned Majordomo checkout")
    majordomo = Path(os.environ["TASK2_MAJORDOMO"]).resolve()
    zita = Path(os.getenv("ZITA_SOURCE") or ROOT / "vendor/Zita").resolve()
    java = shutil.which(os.getenv("TASK2_JAVA") or "java")
    if not java or not shutil.which("git"):
        raise ValueError("Install Git and Java 17 or configure TASK2_JAVA")
    version = subprocess.check_output([java, "-version"], stderr=subprocess.STDOUT, text=True)
    if 'version "17.' not in version:
        raise ValueError("Java 17 is required for the pinned experiment")
    check_revision(majordomo, MAJORDOMO_REV)
    check_revision(zita, ZITA_REV)
    jar = zita / "target/Zita.jar"
    if not jar.is_file():
        raise ValueError("Build Zita with mvn verify before running analysis")
    archived = json.loads((ARCHIVE / "provenance.json").read_text(encoding="utf-8"))
    sources = validate_sources(majordomo, archived)
    for name in FIXTURES:
        if not (ROOT / "fixtures" / name / "Task2Sketch.pde").is_file():
            raise ValueError(f"Missing fixture: {name}")

    sys.path.insert(0, str(majordomo))
    os.environ["PATH"] = str(Path(java).parent) + os.pathsep + os.environ["PATH"]
    from engine.pipeline.display import filter_for_display
    from engine.pipeline.metrics import compute_metrics, read_source_code
    from engine.pipeline.metrics.calculator import compute_content_hash
    from engine.pipeline.rules import RULES
    from engine.pipeline.zita.ruleset_generator import generate_ruleset
    from engine.pipeline.zita.runner import run_zita_detailed
    from engine.pipeline.zita.derived import apply_derived_matches, apply_derived_rules

    runs = ROOT.parents[1] / "runs"
    runs.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="analysis-", dir=runs))
    print(f"Writing results to {output}", flush=True)
    overlay = output / "majordomo-overlay.xml"
    ruleset = generate_ruleset(str(overlay))
    overlay.write_bytes(overlay.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    if sha(overlay) != archived["configuration_sha256"]:
        raise ValueError("Generated overlay differs from the pinned configuration")
    commit = ZITA_REV
    provenance = {
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "majordomo_version": (majordomo / "engine/VERSION").read_text().strip(),
        "zita_pin": (majordomo / ".zita-version").read_text().strip(),
        "zita_commit": commit, "jar_sha256": sha(jar),
        "python": sys.version, "java": version.strip(),
        "configuration_sha256": sha(overlay),
        "configuration": {"active_topics": "Majordomo defaults (all topics)", "level_threshold": 1.0, "disabled_rules": [], "property_overrides": {}},
        "source_sha256": sources, "majordomo_commit": MAJORDOMO_REV,
    }
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    summary = {}
    for name in FIXTURES:
        sketch = ROOT / "fixtures" / name
        command = [java, "-jar", str(jar), "--project", str(sketch), "--rules", str(ruleset), "--renderer", "handover"]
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
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, ImportError) as exc:
        sys.exit(f"Analysis failed: {exc}")
