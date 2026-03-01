#!/usr/bin/env python3
"""
generate_report.py — Mainframe FE Framework

Prints a progress report across all phases and projects.

Usage:
  python scripts/generate_report.py --config config/carddemo.yaml
  python scripts/generate_report.py --config config/carddemo.yaml --type failed
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed.")
    sys.exit(1)

FE_ROOT = Path(__file__).parent.parent
DB_DIR  = FE_ROOT / "db"

PHASE_ORDER = ["migration", "entity", "repository", "batch_job", "service", "test", "data_import"]


def get_db(config: dict) -> sqlite3.Connection:
    db_path = DB_DIR / f"{config['project']['name']}.sqlite"
    if not db_path.exists():
        print(f"ERROR: DB not found: {db_path}. Run init_project.py first.")
        sys.exit(1)
    return sqlite3.connect(db_path)


def main():
    ap = argparse.ArgumentParser(description="FE Framework progress report")
    ap.add_argument("--config", required=True)
    ap.add_argument("--type",   choices=["all", "failed", "pending", "complete"],
                    default="all")
    ap.add_argument("--phase",  help="Show only this phase")
    args = ap.parse_args()

    config_path = Path(args.config)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    conn   = get_db(config)
    proj_name = config["project"]["name"]

    project_id_row = conn.execute(
        "SELECT id FROM fe_projects WHERE name=?", (proj_name,)).fetchone()
    if not project_id_row:
        print("ERROR: Project not found in DB. Run init_project.py first.")
        sys.exit(1)
    project_id = project_id_row[0]

    print(f"\n{'═'*72}")
    print(f"  FE Framework — Progress Report")
    print(f"  Project: {config['project'].get('display_name', proj_name)}")
    print(f"{'═'*72}")

    # Overall stats
    total_arts = conn.execute(
        "SELECT COUNT(*) FROM fe_artifacts WHERE project_id=?",
        (project_id,)).fetchone()[0]
    complete   = conn.execute(
        "SELECT COUNT(*) FROM fe_artifacts WHERE project_id=? AND status='complete'",
        (project_id,)).fetchone()[0]
    failed     = conn.execute(
        "SELECT COUNT(*) FROM fe_artifacts WHERE project_id=? AND status='failed'",
        (project_id,)).fetchone()[0]
    pending    = total_arts - complete - failed

    pct = int((complete / total_arts * 100)) if total_arts else 0
    bar_len = 40
    filled  = int(bar_len * pct / 100)
    bar     = "█" * filled + "░" * (bar_len - filled)
    print(f"\n  Overall:  [{bar}] {pct}%")
    print(f"  Total: {total_arts}  Complete: {complete}  Pending: {pending}  Failed: {failed}")

    # Per-phase breakdown
    print(f"\n  {'Phase':<18} {'Type':<22} {'Pend':>5} {'Done':>5} {'Fail':>5}")
    print(f"  {'─'*60}")

    phase_filter = f"AND phase='{args.phase}'" if args.phase else ""
    rows = conn.execute(f"""
        SELECT artifact_type, phase, status, COUNT(*) as cnt
        FROM fe_artifacts
        WHERE project_id=? {phase_filter}
        GROUP BY artifact_type, phase, status
        ORDER BY artifact_type, phase
    """, (project_id,)).fetchall()

    # Aggregate
    summary = {}
    for art_type, phase, status, cnt in rows:
        key = (phase or "unstarted", art_type)
        if key not in summary:
            summary[key] = {"pending": 0, "complete": 0, "failed": 0, "in_progress": 0}
        summary[key][status] = cnt

    for (phase, art_type), counts in sorted(summary.items()):
        print(f"  {phase:<18} {art_type:<22} "
              f"{counts['pending']:>5} {counts['complete']:>5} {counts['failed']:>5}")

    # Per-project compilation status
    plan = config.get("generation_plan")
    if plan:
        print(f"\n  {'─'*60}")
        print(f"  Generated Projects:")
        print(f"  {'Name':<35} {'Compile':>8}  {'Tests':>16}")
        print(f"  {'─'*60}")
        proj_rows = conn.execute("""
            SELECT name, compile_status, test_status, test_count, test_passed
            FROM fe_output_projects WHERE project_id=?
            ORDER BY is_shared_lib DESC, name
        """, (project_id,)).fetchall()
        for pname, comp, tests, tc, tp in proj_rows:
            comp_sym  = {"PASS": "✓", "FAIL": "✗", None: "—", "pending": "…"}.get(comp, "?")
            tests_str = f"{tp}/{tc}" if tc else "—"
            print(f"  {pname:<35} {comp_sym:>8}  {tests_str:>16}")

    # Failed artefacts
    if args.type in ("all", "failed") and failed > 0:
        print(f"\n  Failed artefacts:")
        fail_rows = conn.execute("""
            SELECT name, artifact_type, phase, error_message
            FROM fe_artifacts WHERE project_id=? AND status='failed'
            ORDER BY artifact_type, name
        """, (project_id,)).fetchall()
        for name, art_type, phase, err in fail_rows:
            print(f"    ✗ {name:<24} ({art_type}, phase={phase})")
            if err:
                print(f"      {err[:100]}")
        print(f"\n  Re-run failed: python scripts/run_generation.py --config {config_path} --resume")

    print()
    conn.close()


if __name__ == "__main__":
    main()
