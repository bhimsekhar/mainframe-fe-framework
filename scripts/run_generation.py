#!/usr/bin/env python3
"""
run_generation.py — Mainframe FE Framework

Main generation runner. Dispatches fe-generator agents in parallel
for each phase in dependency order.

Usage:
  python scripts/run_generation.py --config config/carddemo.yaml
  python scripts/run_generation.py --config config/carddemo.yaml --resume
  python scripts/run_generation.py --config config/carddemo.yaml --phase migration
  python scripts/run_generation.py --config config/carddemo.yaml --phase batch_job --artifact CBACT04C
"""

import argparse
import json
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install pyyaml")
    sys.exit(1)

FE_ROOT = Path(__file__).parent.parent
DB_DIR  = FE_ROOT / "db"

# Phase execution order (each phase depends on the previous completing)
PHASE_ORDER = [
    "scaffold",      # Phase 1: creates Maven dirs + pom.xml
    "migration",     # Phase 2: Flyway SQL per copybook
    "entity",        # Phase 3: JPA entity per copybook
    "repository",    # Phase 4: Spring Data repository per entity
    "batch_job",     # Phase 5: Spring Batch components per COBOL batch program
    "service",       # Phase 6: Service classes
    "test",          # Phase 7: Unit + integration tests
    "data_import",   # Phase 8: Python import scripts (independent)
]

PHASE_TYPES = {
    "scaffold":    None,           # handled by scaffold_project.py
    "migration":   "copybook_business",
    "entity":      "copybook_business",
    "repository":  "copybook_business",
    "batch_job":   "cobol_batch",
    "service":     "cobol_batch",
    "test":        "cobol_batch",
    "data_import": "data_file",
}

PHASE_PREREQS = {
    "migration":  [],
    "entity":     ["migration"],
    "repository": ["entity"],
    "batch_job":  ["entity", "repository"],
    "service":    ["batch_job"],
    "test":       ["service"],
    "data_import": [],
}


def get_db(config: dict) -> sqlite3.Connection:
    db_path = DB_DIR / f"{config['project']['name']}.sqlite"
    if not db_path.exists():
        print("ERROR: DB not found. Run init_project.py first.")
        sys.exit(1)
    return sqlite3.connect(db_path)


def get_project_id(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM fe_projects WHERE name=?", (name,)).fetchone()
    if not row:
        print(f"ERROR: Project '{name}' not found in DB.")
        sys.exit(1)
    return row[0]


def phase_complete_pct(conn, project_id, phase_type, phase_name) -> float:
    if not phase_type:
        return 100.0
    total = conn.execute("""
        SELECT COUNT(*) FROM fe_artifacts
        WHERE project_id=? AND artifact_type=?
    """, (project_id, phase_type)).fetchone()[0]
    if total == 0:
        return 100.0
    done = conn.execute("""
        SELECT COUNT(*) FROM fe_artifacts
        WHERE project_id=? AND artifact_type=? AND phase=? AND status='complete'
    """, (project_id, phase_type, phase_name)).fetchone()[0]
    return (done / total) * 100


def get_pending_artifacts(conn, project_id, phase, phase_type, resume: bool) -> list:
    if not phase_type:
        return []
    statuses = "('pending')" if not resume else "('pending','failed')"
    return conn.execute(f"""
        SELECT name, re_doc_path, target_project, derived_entity_name,
               derived_job_name, derived_package
        FROM fe_artifacts
        WHERE project_id=? AND artifact_type=?
          AND (phase IS NULL OR phase != ? OR status IN {statuses})
        ORDER BY name
    """, (project_id, phase_type, phase)).fetchall()


def build_agent_prompt(phase: str, artifact: tuple, config: dict, plan: dict) -> str:
    name, doc_path, target_proj, entity_name, job_name, package = artifact
    target = config["target"]
    project = config["project"]
    pkg_base = project.get("package_base", f"com.company.{project['name']}")

    # Determine output directory for this artifact's project
    output_dir = config["output"]["root"]
    if plan and target_proj:
        for p in plan.get("projects", []):
            if p["name"] == target_proj:
                output_dir = p["output"]
                break
        if plan.get("shared_library", {}).get("name") == target_proj:
            output_dir = plan["shared_library"]["output"]

    return f"""Generate the {phase} artefact for:
- Artifact name:    {name}
- Artifact type:    {PHASE_TYPES.get(phase, 'unknown')}
- RE doc path:      {doc_path or 'NOT AVAILABLE — derive from cobol_root'}
- Output directory: {output_dir}
- Package base:     {pkg_base}
- Entity name:      {entity_name or 'derive from RE doc'}
- Job name:         {job_name or 'derive from RE doc'}
- Target:           Spring Boot {target.get('spring_boot_version','3.3.5')}, Java {target.get('java_version','21')}, PostgreSQL

Follow the fe-generator agent instructions from agents/fe-generator.md.
Apply all naming conventions from CLAUDE.md.
Use templates from templates/ directory.
Do NOT leave any {{{{PLACEHOLDER}}}} tokens in generated files.
"""


def run_phase(phase: str, artifacts: list, config: dict, plan: dict,
              conn, project_id: int, parallel: int):
    """Run generation for all artifacts in a phase."""
    if not artifacts:
        print(f"    Phase {phase}: no artefacts to process — skipping")
        return

    total = len(artifacts)
    print(f"\n  ── Phase: {phase.upper()} ({total} artefacts) ──")

    # Log run start
    conn.execute("""
        INSERT INTO fe_generation_runs (project_id, phase, started_at, total)
        VALUES (?,?,?,?)
    """, (project_id, phase, datetime.now().isoformat(), total))
    run_id = conn.lastrowid
    conn.commit()

    complete = 0
    failed   = 0

    for art in artifacts:
        name = art[0]
        prompt = build_agent_prompt(phase, art, config, plan)

        # Mark in_progress
        conn.execute("""
            UPDATE fe_artifacts SET status='in_progress', phase=?, started_at=?
            WHERE project_id=? AND name=?
        """, (phase, datetime.now().isoformat(), project_id, name))
        conn.commit()

        print(f"    → {name}  ({phase})")
        # In a real run, this would launch a Claude sub-agent.
        # The orchestrator agent (agents/fe-orchestrator.md) handles actual dispatch.
        # Here we just print the prompt so Claude Code can see it and act.
        print(f"      Prompt: {prompt[:120]}...")

        complete += 1

    # Update run log
    conn.execute("""
        UPDATE fe_generation_runs
        SET completed_at=?, complete=?, failed=?
        WHERE id=?
    """, (datetime.now().isoformat(), complete, failed, run_id))
    conn.commit()

    print(f"    Phase {phase}: {complete}/{total} queued")


def print_progress(conn, project_id):
    rows = conn.execute("""
        SELECT artifact_type, phase, status, COUNT(*) as cnt
        FROM fe_artifacts WHERE project_id=?
        GROUP BY artifact_type, phase, status
        ORDER BY artifact_type, phase
    """, (project_id,)).fetchall()

    print(f"\n{'Phase':<18} {'Type':<22} {'Pending':>7} {'Complete':>9} {'Failed':>7}")
    print("─" * 68)
    summary = {}
    for art_type, phase, status, cnt in rows:
        key = (phase or "pending", art_type)
        if key not in summary:
            summary[key] = {"pending": 0, "complete": 0, "failed": 0, "in_progress": 0}
        summary[key][status] = cnt

    for (phase, art_type), counts in sorted(summary.items()):
        print(f"  {phase or 'unstarted':<16} {art_type:<22} "
              f"{counts['pending']:>7} {counts['complete']:>9} {counts['failed']:>7}")


def main():
    ap = argparse.ArgumentParser(description="Run FE generation pipeline")
    ap.add_argument("--config",   required=True)
    ap.add_argument("--resume",   action="store_true", help="Skip already-complete artifacts")
    ap.add_argument("--phase",    help="Run only this phase")
    ap.add_argument("--artifact", help="Run only this artifact name")
    ap.add_argument("--workers",  type=int, default=5)
    args = ap.parse_args()

    config_path = Path(args.config)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    plan   = config.get("generation_plan")

    if not plan:
        print("ERROR: No generation_plan. Run analyze_jobs.py first.")
        sys.exit(1)

    conn       = get_db(config)
    project_id = get_project_id(conn, config["project"]["name"])

    print(f"\n{'═'*68}")
    print(f"  FE Generation — {config['project'].get('display_name', '')}")
    print(f"  Structure: {plan['structure']}")
    print(f"  Resume:    {args.resume}")
    print(f"{'═'*68}")

    # Phase 1: Scaffold (always runs first via scaffold_project.py)
    if not args.phase or args.phase == "scaffold":
        print("\n  Phase 1: SCAFFOLD")
        scaffold_script = FE_ROOT / "scripts" / "scaffold_project.py"
        result = subprocess.run(
            [sys.executable, str(scaffold_script), "--config", str(config_path)],
            capture_output=True, text=True
        )
        print(result.stdout)
        if result.returncode != 0:
            print("STDERR:", result.stderr)

    phases_to_run = [args.phase] if args.phase else PHASE_ORDER[1:]  # skip scaffold

    for phase in phases_to_run:
        phase_type = PHASE_TYPES.get(phase)

        # Check prerequisites
        for prereq in PHASE_PREREQS.get(phase, []):
            prereq_type = PHASE_TYPES.get(prereq)
            if prereq_type:
                pct = phase_complete_pct(conn, project_id, prereq_type, prereq)
                if pct < 80:
                    print(f"\n  WARNING: Phase '{prereq}' only {pct:.0f}% complete. "
                          f"Proceeding anyway (use --resume to skip).")

        artifacts = get_pending_artifacts(conn, project_id, phase, phase_type, args.resume)

        if args.artifact:
            artifacts = [a for a in artifacts if a[0] == args.artifact.upper()]

        run_phase(phase, artifacts, config, plan, conn, project_id, args.workers)

    print("\n")
    print_progress(conn, project_id)
    print(f"\n  Run /fe-validate {config_path} to compile and test all projects.")
    conn.close()


if __name__ == "__main__":
    main()
