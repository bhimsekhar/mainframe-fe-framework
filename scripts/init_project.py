#!/usr/bin/env python3
"""
init_project.py — Mainframe FE Framework

Initialise a new forward engineering project:
  1. Read project.yaml config
  2. Scan RE docs matching glob patterns in re_docs_root
  3. Parse YAML frontmatter from each doc
  4. Create SQLite database and populate fe_artifacts table
  5. Print artifact inventory

Usage:
  python scripts/init_project.py --config config/carddemo.yaml
  python scripts/init_project.py --config config/carddemo.yaml --reset
"""

import argparse
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install pyyaml")
    sys.exit(1)

FE_ROOT   = Path(__file__).parent.parent
DB_DIR    = FE_ROOT / "db"
SCHEMA    = FE_ROOT / "db" / "schema.sql"

# RE doc types we care about
RELEVANT_TYPES = {"copybook_business", "cobol_batch", "jcl_job", "jcl_proc"}


def read_frontmatter(path: Path) -> dict:
    """Extract YAML frontmatter from a markdown doc. Returns {} on failure."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return {}
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        return yaml.safe_load(text[3:end]) or {}
    except Exception:
        return {}


def derive_entity_name(fm: dict, overrides: dict) -> str:
    """Derive Java entity name from copybook RE doc frontmatter."""
    name = fm.get("name", "")
    # Check override first
    if name in overrides.get("entity_names", {}):
        return overrides["entity_names"][name]
    # Use description to derive a meaningful name
    desc = fm.get("description", "")
    # Look for common patterns: "Account master record" → "Account"
    for word in desc.split():
        word = re.sub(r"[^a-zA-Z]", "", word)
        if len(word) > 3 and word[0].isupper():
            return word
    # Fallback: strip CV prefix and Y/digit suffix from copybook name
    # CVACT01Y → Act01 → not ideal; use as last resort
    stripped = re.sub(r"^CV", "", name)
    stripped = re.sub(r"\d+Y$", "", stripped)
    return stripped.title() if stripped else name


def derive_table_name(entity_name: str, artifact_name: str, overrides: dict) -> str:
    """Derive PostgreSQL table name: snake_case of entity name."""
    if artifact_name in overrides.get("table_names", {}):
        return overrides["table_names"][artifact_name]
    # PascalCase → snake_case
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", entity_name)
    return s.lower()


def derive_job_name(fm: dict, overrides: dict) -> str:
    """Derive Spring Batch job bean name from COBOL batch RE doc."""
    name = fm.get("name", "")
    if name in overrides.get("job_names", {}):
        return overrides["job_names"][name]
    # Use first two meaningful words from description in camelCase
    desc = fm.get("description", "")
    words = [w for w in re.sub(r"[^a-zA-Z\s]", "", desc).split()
             if len(w) > 2 and w.lower() not in {"the", "and", "for", "from", "with"}]
    if len(words) >= 2:
        return words[0].lower() + words[1].capitalize() + "Job"
    # Fallback: camelCase program name
    n = name.lower().replace("c", "", 1)   # strip leading C
    return n + "Job"


def scan_re_docs(config: dict, project_id: int, conn: sqlite3.Connection, overrides: dict):
    """Scan all RE docs under re_docs_root and insert into fe_artifacts."""
    re_root = Path(config["source"]["re_docs_root"])
    if not re_root.exists():
        print(f"  ERROR: re_docs_root not found: {re_root}")
        return 0

    counts = {}
    inserted = 0

    for md_file in sorted(re_root.rglob("*.md")):
        fm = read_frontmatter(md_file)
        artifact_type = fm.get("type", "")
        if artifact_type not in RELEVANT_TYPES:
            continue

        art_name = fm.get("name", md_file.stem).upper()

        # Derive names based on type
        entity_name = ""
        table_name  = ""
        job_name    = ""
        composite   = 0

        if artifact_type == "copybook_business":
            entity_name = derive_entity_name(fm, overrides)
            table_name  = derive_table_name(entity_name, art_name, overrides)
            composite   = 1 if fm.get("composite_key", False) else 0
        elif artifact_type == "cobol_batch":
            job_name = derive_job_name(fm, overrides)

        # Default package
        base_pkg = config.get("project", {}).get("package_base",
                   f"com.company.{config['project']['name']}")
        if artifact_type == "copybook_business":
            package = f"{base_pkg}.domain"
        elif artifact_type == "cobol_batch":
            package = f"{base_pkg}.batch"
        else:
            package = base_pkg

        try:
            conn.execute("""
                INSERT OR IGNORE INTO fe_artifacts
                  (project_id, name, artifact_type, re_doc_path,
                   derived_entity_name, derived_table_name, derived_job_name,
                   derived_package, composite_key, status)
                VALUES (?,?,?,?,?,?,?,?,?,'pending')
            """, (project_id, art_name, artifact_type, str(md_file),
                  entity_name, table_name, job_name, package, composite))
            inserted += 1
        except sqlite3.IntegrityError:
            pass   # already exists

        counts[artifact_type] = counts.get(artifact_type, 0) + 1

    conn.commit()
    return counts, inserted


def init_db(db_path: Path, reset: bool) -> sqlite3.Connection:
    """Create (or reset) the SQLite database."""
    if reset and db_path.exists():
        db_path.unlink()
        print(f"  Reset: removed {db_path}")
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    return conn


def main():
    ap = argparse.ArgumentParser(description="Initialise FE Framework project")
    ap.add_argument("--config", required=True, help="Path to project YAML config")
    ap.add_argument("--reset",  action="store_true", help="Drop and recreate the DB")
    args = ap.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        print(f"ERROR: Config not found: {config_path}")
        sys.exit(1)

    config   = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    proj_name = config["project"]["name"]
    overrides = config.get("overrides", {})

    db_path  = DB_DIR / f"{proj_name}.sqlite"
    conn     = init_db(db_path, args.reset)

    # Upsert project row
    conn.execute("""
        INSERT OR REPLACE INTO fe_projects (name, display_name, config_path)
        VALUES (?,?,?)
    """, (proj_name, config["project"].get("display_name", proj_name), str(config_path)))
    conn.commit()
    project_id = conn.execute(
        "SELECT id FROM fe_projects WHERE name=?", (proj_name,)).fetchone()[0]

    print(f"\nProject: {config['project'].get('display_name', proj_name)}")
    print(f"Config:  {config_path}")
    print(f"DB:      {db_path}")
    print(f"RE docs: {config['source']['re_docs_root']}")
    print()

    result = scan_re_docs(config, project_id, conn, overrides)
    if isinstance(result, int):
        print("No RE docs found. Check re_docs_root in config.")
        sys.exit(1)

    counts, total = result

    # Print inventory
    print(f"{'Artifact type':<28} {'Count':>6}  {'Derived names':<30}")
    print("─" * 70)
    rows = conn.execute("""
        SELECT artifact_type, name, derived_entity_name, derived_job_name
        FROM fe_artifacts WHERE project_id=? ORDER BY artifact_type, name
    """, (project_id,)).fetchall()

    last_type = ""
    for art_type, name, entity, job in rows:
        if art_type != last_type:
            print(f"\n  {art_type}")
            last_type = art_type
        derived = entity or job or "—"
        print(f"    {name:<24} → {derived}")

    print()
    print(f"─" * 70)
    print(f"Total artefacts discovered: {total}")
    print()
    print("Next step:")
    print(f"  python scripts/analyze_jobs.py --config {config_path}")
    print(f"  or inside Claude Code:  /fe-analyze-jobs {config_path}")

    conn.close()


if __name__ == "__main__":
    main()
