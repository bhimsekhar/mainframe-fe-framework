#!/usr/bin/env python3
"""
validate_code.py — Mainframe FE Framework

Runs mvn clean compile and mvn test for each generated project.
Reports pass/fail per project and per artefact.

Usage:
  python scripts/validate_code.py --config config/carddemo.yaml
  python scripts/validate_code.py --config config/carddemo.yaml --project interest-calc
  python scripts/validate_code.py --config config/carddemo.yaml --compile-only
"""

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed.")
    sys.exit(1)

FE_ROOT = Path(__file__).parent.parent
DB_DIR  = FE_ROOT / "db"


def get_db(config: dict) -> sqlite3.Connection:
    db_path = DB_DIR / f"{config['project']['name']}.sqlite"
    if not db_path.exists():
        print("ERROR: DB not found.")
        sys.exit(1)
    return sqlite3.connect(db_path)


def find_maven() -> str:
    """Find mvn executable."""
    import shutil
    mvn = shutil.which("mvn")
    if not mvn:
        # Windows common location
        candidates = [
            r"C:\Program Files\Apache\maven\bin\mvn.cmd",
            r"C:\tools\maven\bin\mvn.cmd",
        ]
        for c in candidates:
            if Path(c).exists():
                return c
        raise FileNotFoundError("mvn not found in PATH. Install Apache Maven 3.9+.")
    return mvn


def run_mvn(project_path: Path, goal: str, mvn: str) -> tuple[bool, str]:
    """Run a Maven goal and return (success, output)."""
    try:
        result = subprocess.run(
            [mvn, goal, "-B", "--no-transfer-progress"],
            cwd=str(project_path),
            capture_output=True,
            text=True,
            timeout=300
        )
        output = result.stdout + result.stderr
        success = result.returncode == 0
        return success, output
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT: Maven did not complete within 5 minutes"
    except Exception as e:
        return False, f"ERROR: {e}"


def extract_test_counts(mvn_output: str) -> tuple[int, int]:
    """Parse 'Tests run: X, Failures: Y' from Maven output."""
    total = passed = 0
    for line in mvn_output.splitlines():
        m = re.search(r"Tests run:\s*(\d+).*Failures:\s*(\d+).*Errors:\s*(\d+)", line)
        if m:
            run, fail, err = int(m.group(1)), int(m.group(2)), int(m.group(3))
            total  += run
            passed += run - fail - err
    return total, passed


def validate_project(proj_info: dict, config: dict, conn,
                     compile_only: bool, mvn: str) -> dict:
    """Run compile + test for one project. Returns result dict."""
    path = Path(proj_info["output"])
    name = proj_info["name"]

    if not path.exists():
        return {"name": name, "compile": "MISSING", "tests": "—",
                "detail": f"Project directory not found: {path}"}

    print(f"\n  {name}")
    print(f"  {'─' * 50}")

    # Compile
    print(f"    Running: mvn clean compile ...", end="", flush=True)
    compile_ok, compile_out = run_mvn(path, "clean compile", mvn)
    status = "✓" if compile_ok else "✗"
    print(f" {status}")

    if not compile_ok:
        # Extract first error
        errors = [l for l in compile_out.splitlines() if "ERROR" in l or "[ERROR]" in l]
        first_error = errors[0] if errors else compile_out[-500:]
        return {"name": name, "compile": "FAIL", "tests": "—",
                "detail": first_error, "test_count": 0, "test_passed": 0}

    if compile_only:
        return {"name": name, "compile": "PASS", "tests": "SKIPPED",
                "detail": "", "test_count": 0, "test_passed": 0}

    # Test
    print(f"    Running: mvn test ...", end="", flush=True)
    test_ok, test_out = run_mvn(path, "test", mvn)
    status = "✓" if test_ok else "✗"
    print(f" {status}")

    total, passed = extract_test_counts(test_out)

    if not test_ok:
        failures = [l for l in test_out.splitlines()
                    if "FAILED" in l or "ERROR" in l][:3]
        detail = "\n".join(failures)
    else:
        detail = ""

    return {
        "name":         name,
        "compile":      "PASS" if compile_ok else "FAIL",
        "tests":        "PASS" if test_ok else "FAIL",
        "detail":       detail,
        "test_count":   total,
        "test_passed":  passed,
    }


def print_report(results: list[dict]):
    """Print final validation report table."""
    print(f"\n{'═'*68}")
    print("  Validation Report")
    print(f"{'═'*68}")
    print(f"  {'Project':<35} {'Compile':>8}  {'Tests':>16}")
    print(f"  {'─'*35} {'─'*8}  {'─'*16}")

    overall_ok = True
    for r in results:
        comp_sym   = "✓" if r["compile"] == "PASS" else "✗"
        tests_str  = f"{r.get('test_passed',0)}/{r.get('test_count',0)}"
        if r["compile"] != "PASS":
            overall_ok = False
            tests_str = "—"
        elif r.get("tests") == "FAIL":
            overall_ok = False
        print(f"  {r['name']:<35} {comp_sym:>8}  {tests_str:>16}")
        if r.get("detail"):
            for line in r["detail"].splitlines()[:2]:
                print(f"    ↳ {line.strip()[:70]}")

    print(f"{'─'*68}")
    passing = sum(1 for r in results
                  if r["compile"] == "PASS" and r.get("tests") != "FAIL")
    print(f"  {passing}/{len(results)} projects passing")
    if not overall_ok:
        print(f"\n  To fix a failing artefact:")
        print(f"    /fe-batch-job <PROGRAM>  -- regenerate one program")
        print(f"    /fe-entity <COPYBOOK>    -- regenerate one entity")
    print()


def main():
    ap = argparse.ArgumentParser(description="Validate generated code: mvn compile + test")
    ap.add_argument("--config",       required=True)
    ap.add_argument("--project",      help="Validate only this project name")
    ap.add_argument("--compile-only", action="store_true")
    args = ap.parse_args()

    config_path = Path(args.config)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    plan   = config.get("generation_plan")

    if not plan:
        print("ERROR: No generation_plan in config.")
        sys.exit(1)

    try:
        mvn = find_maven()
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        sys.exit(1)

    conn = get_db(config)
    project_id = conn.execute(
        "SELECT id FROM fe_projects WHERE name=?",
        (config["project"]["name"],)).fetchone()[0]

    print(f"\nValidating: {config['project'].get('display_name', config['project']['name'])}")
    print(f"Maven:      {mvn}")

    # Collect all projects to validate
    projects_to_validate = []
    if plan.get("shared_library"):
        projects_to_validate.append(plan["shared_library"])
    projects_to_validate += plan.get("projects", [])

    if args.project:
        projects_to_validate = [p for p in projects_to_validate
                                 if p["name"] == args.project]

    results = []
    for proj in projects_to_validate:
        result = validate_project(proj, config, conn, args.compile_only, mvn)
        results.append(result)

        # Update DB
        conn.execute("""
            UPDATE fe_output_projects
            SET compile_status=?, test_status=?, test_count=?, test_passed=?
            WHERE name=?
        """, (result["compile"],
              result.get("tests", "SKIPPED"),
              result.get("test_count", 0),
              result.get("test_passed", 0),
              proj["name"]))
    conn.commit()
    conn.close()

    print_report(results)


if __name__ == "__main__":
    main()
