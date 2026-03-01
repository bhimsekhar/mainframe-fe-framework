#!/usr/bin/env python3
"""
analyze_jobs.py — Mainframe FE Framework

Analyses correlations between discovered batch programs and presents
project structure options to the user.

Steps:
  1. Load all cobol_batch and jcl_job artefacts from SQLite
  2. Build correlation matrix (shared copybooks, shared datasets, JCL chains)
  3. Detect clusters using shared-entity threshold
  4. Present 5 structuring options with tradeoffs
  5. Prompt user for selection (1–5 or CUSTOM)
  6. Write generation_plan back to config YAML

Usage:
  python scripts/analyze_jobs.py --config config/carddemo.yaml
  python scripts/analyze_jobs.py --config config/carddemo.yaml --non-interactive --option 2
"""

import argparse
import json
import os
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install pyyaml")
    sys.exit(1)

FE_ROOT = Path(__file__).parent.parent
DB_DIR  = FE_ROOT / "db"


def load_db(config: dict) -> sqlite3.Connection:
    db_path = DB_DIR / f"{config['project']['name']}.sqlite"
    if not db_path.exists():
        print(f"ERROR: DB not found. Run init_project.py first: {db_path}")
        sys.exit(1)
    return sqlite3.connect(db_path)


def read_frontmatter(path: str) -> dict:
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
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


def build_correlation_matrix(programs: list[dict]) -> dict:
    """
    Build pairwise coupling scores between all batch programs.
    Returns: {(prog_a, prog_b): {"score": HIGH|MED|LOW, "reasons": [...]}}
    """
    matrix = {}

    for i, pa in enumerate(programs):
        for pb in programs[i+1:]:
            reasons = []
            score_val = 0

            # Shared copybooks
            cb_a = set(pa.get("copybooks", []))
            cb_b = set(pb.get("copybooks", []))
            shared_cb = cb_a & cb_b
            for cb in shared_cb:
                reasons.append(f"shared_copybook:{cb}")
                score_val += 2

            # Shared input/output datasets
            files_a = set(pa.get("input_files", []) + pa.get("output_files", []))
            files_b = set(pb.get("input_files", []) + pb.get("output_files", []))
            shared_files = files_a & files_b
            for f in shared_files:
                reasons.append(f"shared_dataset:{f}")
                score_val += 3

            # Data flow: output of A is input of B (or vice versa)
            out_a_in_b = set(pa.get("output_files", [])) & set(pb.get("input_files", []))
            out_b_in_a = set(pb.get("output_files", [])) & set(pa.get("input_files", []))
            for f in out_a_in_b:
                reasons.append(f"data_flow:{pa['name']}→{pb['name']}:{f}")
                score_val += 5
            for f in out_b_in_a:
                reasons.append(f"data_flow:{pb['name']}→{pa['name']}:{f}")
                score_val += 5

            # Same JCL job
            if pa.get("jcl_job") and pa.get("jcl_job") == pb.get("jcl_job"):
                reasons.append(f"same_jcl_job:{pa['jcl_job']}")
                score_val += 10

            # CALL relationship
            called_a = set(pa.get("called_programs", []))
            called_b = set(pb.get("called_programs", []))
            calling_a = set(pa.get("calling_programs", []))
            calling_b = set(pb.get("calling_programs", []))
            if pb["name"] in called_a or pa["name"] in called_b:
                reasons.append(f"call_relationship")
                score_val += 8

            # Coupling level
            if score_val >= 10:
                coupling = "HIGH"
            elif score_val >= 4:
                coupling = "MED"
            else:
                coupling = "LOW"

            key = (pa["name"], pb["name"])
            matrix[key] = {"score": coupling, "score_val": score_val, "reasons": reasons}

    return matrix


def detect_clusters(programs: list[dict], matrix: dict) -> dict:
    """
    Simple greedy clustering: programs with HIGH coupling → same cluster.
    Returns: {program_name: cluster_label}  e.g. {"CBTRN01C": "A", "CBTRN02C": "A"}
    """
    clusters = {}
    label_counter = [ord("A")]

    def get_label():
        l = chr(label_counter[0])
        label_counter[0] += 1
        return l

    for prog in programs:
        name = prog["name"]
        if name in clusters:
            continue

        # Find all HIGH-coupled partners
        partners = [name]
        for (a, b), info in matrix.items():
            if info["score"] == "HIGH":
                if a == name and b not in clusters:
                    partners.append(b)
                elif b == name and a not in clusters:
                    partners.append(a)

        label = get_label()
        for p in partners:
            clusters[p] = label

    return clusters


def find_shared_entities(programs: list[dict], clusters: dict) -> list[str]:
    """
    Find copybooks used by programs in 2+ different clusters.
    These are candidates for a shared library.
    """
    cb_to_clusters = defaultdict(set)
    for prog in programs:
        cluster = clusters.get(prog["name"], "?")
        for cb in prog.get("copybooks", []):
            cb_to_clusters[cb].add(cluster)

    return [cb for cb, cls in cb_to_clusters.items() if len(cls) >= 2]


def print_correlation_summary(programs, clusters, matrix, shared_entities):
    """Print the correlation analysis to the console."""
    print("\n" + "═" * 78)
    print("  FE Framework — Job Correlation Analysis")
    print("═" * 78)
    print(f"  Discovered: {len(programs)} batch program(s)")
    print()

    # Clusters
    cluster_map = defaultdict(list)
    for prog, label in clusters.items():
        cluster_map[label].append(prog)

    print("  Detected clusters:")
    for label in sorted(cluster_map.keys()):
        members = cluster_map[label]
        jcl_jobs = list({p["jcl_job"] for p in programs
                         if p["name"] in members and p.get("jcl_job")})
        jcl_str = f"  [JCL: {', '.join(jcl_jobs)}]" if jcl_jobs else ""
        print(f"    Cluster {label}: {' + '.join(members)}{jcl_str}")

    if shared_entities:
        print()
        print(f"  Shared entities (used across 2+ clusters): {', '.join(shared_entities)}")

    print()


def print_options(programs, clusters, shared_entities, config):
    """Print the 5 structuring options."""
    proj_name = config["project"]["name"]
    cluster_map = defaultdict(list)
    for prog, label in clusters.items():
        cluster_map[label].append(prog)
    n_clusters = len(cluster_map)

    print("═" * 78)
    print("  Select a project structure:")
    print("═" * 78)

    # Option 1: Monolith
    print(f"""
  Option 1: SINGLE PROJECT  (Monolith)
  {'─' * 50}
  All {len(programs)} batch jobs in one Spring Boot application.
  One pom.xml. All entities in one JPA context.
  Best for:  ≤4 programs, single deployment server, small team.
  Risk:      All jobs deployed together; one failure blocks everything.
  Output:    {config['output']['root']}/{proj_name}/
""")

    # Option 2: Domain-clustered (recommended)
    proj_lines = []
    for label in sorted(cluster_map.keys()):
        members = cluster_map[label]
        jcl_jobs = list({p["jcl_job"] for p in programs
                         if p["name"] in members and p.get("jcl_job")})
        jcl_str = f"  [{', '.join(jcl_jobs)}]" if jcl_jobs else ""
        proj_lines.append(f"    - {proj_name}-cluster-{label.lower()}/  "
                          f"({' + '.join(members)}){jcl_str}")
    shared_str = (f"\n    + {proj_name}-common/  (shared: {', '.join(shared_entities)})"
                  if shared_entities else "")
    print(f"""  Option 2: DOMAIN-CLUSTERED  ← Recommended
  {'─' * 50}
  {n_clusters} project(s) matching JCL job stream clusters:
{'chr(10).join(proj_lines)}{shared_str}
  Best for:  Most mainframe migrations. Matches existing scheduler order.
             Independent CI/CD per stream.
  Risk:      Shared library versioning if common entities exist.
""")

    # Option 3: One per job
    micro_lines = "\n".join(f"    - {p['name'].lower()}-service/" for p in programs)
    print(f"""  Option 3: ONE PROJECT PER BATCH JOB  (Microservices)
  {'─' * 50}
  {len(programs)} independent Spring Boot apps:
{micro_lines}
    + {proj_name}-common/  (shared entities)
  Best for:  Cloud-native (ECS/Lambda), large team, independent scaling.
  Risk:      Many pipelines; complex local dev; shared lib coupling amplified.
""")

    # Option 4: Multi-module Maven
    mod_lines = "\n".join(f"    ├── {proj_name}-cluster-{l.lower()}/" for l in sorted(cluster_map))
    print(f"""  Option 4: MULTI-MODULE MAVEN  (Single repo, multiple modules)
  {'─' * 50}
  Parent pom.xml with modules:
    {proj_name}/  (parent)
    ├── {proj_name}-common/
{mod_lines}
  Best for:  Monorepo discipline. One mvn install builds everything.
  Risk:      All modules must compile together; harder to isolate deploys.
""")

    # Option 5: Custom
    print(f"""  Option 5: CUSTOM
  {'─' * 50}
  Define your own grouping interactively.
  Framework prompts for project names and program assignments.
""")

    print("═" * 78)


def prompt_custom(programs: list[dict], shared_entities: list[str], config: dict) -> dict:
    """Interactively collect custom project grouping from user."""
    print("\nCustom grouping — enter project definitions.")
    print("Format:  <project-name>: <PROG1> <PROG2> ...")
    print("Type DONE when finished.\n")

    remaining = {p["name"] for p in programs}
    projects = []

    while remaining:
        try:
            line = input(f"  [{', '.join(sorted(remaining))} remaining] > ").strip()
        except EOFError:
            break
        if line.upper() == "DONE":
            break
        if ":" not in line:
            print("  Format: project-name: PROG1 PROG2")
            continue
        proj_name, progs_str = line.split(":", 1)
        proj_name = proj_name.strip()
        progs = [p.strip().upper() for p in progs_str.split() if p.strip()]
        valid = [p for p in progs if p in remaining]
        invalid = [p for p in progs if p not in remaining]
        if invalid:
            print(f"  Unknown programs: {', '.join(invalid)}")
        if valid:
            projects.append({"name": proj_name, "programs": valid})
            remaining -= set(valid)

    if remaining:
        auto_name = f"{config['project']['name']}-other"
        projects.append({"name": auto_name, "programs": list(remaining)})
        print(f"  Remaining programs assigned to: {auto_name}")

    return projects


def build_generation_plan(option: int, programs: list[dict], clusters: dict,
                           shared_entities: list[str], config: dict,
                           custom_projects: list = None) -> dict:
    """Build the generation_plan dict to write back to config."""
    proj_name   = config["project"]["name"]
    output_root = config["output"]["root"]
    cluster_map = defaultdict(list)
    for prog, label in clusters.items():
        cluster_map[label].append(prog)

    prog_map = {p["name"]: p for p in programs}

    structure_names = {
        1: "monolith", 2: "domain-clustered",
        3: "microservices", 4: "multi-module", 5: "custom"
    }

    plan = {
        "structure": structure_names[option],
        "projects":  [],
        "shared_library": None
    }

    if shared_entities and option != 1:
        plan["shared_library"] = {
            "name": f"{proj_name}-common",
            "output": f"{output_root}/{proj_name}-common",
            "entities": shared_entities,
        }

    if option == 1:
        plan["projects"].append({
            "name":              proj_name,
            "output":            f"{output_root}/{proj_name}",
            "programs":          [p["name"] for p in programs],
            "private_entities":  [cb for p in programs for cb in p.get("copybooks", [])],
            "shared_entities":   [],
            "scheduler_chain":   ""
        })

    elif option == 2:
        for label in sorted(cluster_map.keys()):
            members  = cluster_map[label]
            jcl_jobs = list({prog_map[m].get("jcl_job", "") for m in members
                             if prog_map.get(m, {}).get("jcl_job")})
            private_cbs = list({cb for m in members
                                 for cb in prog_map.get(m, {}).get("copybooks", [])
                                 if cb not in shared_entities})
            plan["projects"].append({
                "name":             f"{proj_name}-cluster-{label.lower()}",
                "output":           f"{output_root}/{proj_name}-cluster-{label.lower()}",
                "programs":         members,
                "private_entities": private_cbs,
                "shared_entities":  shared_entities,
                "scheduler_chain":  " → ".join(jcl_jobs)
            })

    elif option == 3:
        for prog in programs:
            private_cbs = [cb for cb in prog.get("copybooks", [])
                           if cb not in shared_entities]
            plan["projects"].append({
                "name":             f"{prog['name'].lower()}-service",
                "output":           f"{output_root}/{prog['name'].lower()}-service",
                "programs":         [prog["name"]],
                "private_entities": private_cbs,
                "shared_entities":  shared_entities,
                "scheduler_chain":  prog.get("jcl_job", "")
            })

    elif option == 4:
        plan["multi_module_parent"] = f"{output_root}/{proj_name}"
        for label in sorted(cluster_map.keys()):
            members = cluster_map[label]
            private_cbs = list({cb for m in members
                                 for cb in prog_map.get(m, {}).get("copybooks", [])
                                 if cb not in shared_entities})
            plan["projects"].append({
                "name":             f"{proj_name}-cluster-{label.lower()}",
                "output":           f"{output_root}/{proj_name}/{proj_name}-cluster-{label.lower()}",
                "programs":         members,
                "private_entities": private_cbs,
                "shared_entities":  shared_entities,
                "scheduler_chain":  ""
            })

    elif option == 5 and custom_projects:
        for cp in custom_projects:
            members = cp["programs"]
            private_cbs = list({cb for m in members
                                 for cb in prog_map.get(m, {}).get("copybooks", [])
                                 if cb not in shared_entities})
            plan["projects"].append({
                "name":             cp["name"],
                "output":           f"{output_root}/{cp['name']}",
                "programs":         members,
                "private_entities": private_cbs,
                "shared_entities":  shared_entities,
                "scheduler_chain":  ""
            })

    return plan


def write_plan_to_config(config_path: Path, plan: dict, config: dict):
    """Append generation_plan to the config YAML file."""
    import datetime
    plan_with_ts = {"generation_plan": {**plan,
                    "resolved_at": datetime.datetime.now().isoformat()}}
    # Remove any existing generation_plan block
    text = config_path.read_text(encoding="utf-8")
    text = re.sub(r"\ngeneration_plan:.*", "", text, flags=re.DOTALL)
    text = text.rstrip() + "\n\n"
    text += yaml.dump(plan_with_ts, default_flow_style=False, allow_unicode=True)
    config_path.write_text(text, encoding="utf-8")
    print(f"\n  generation_plan written to {config_path}")


def main():
    ap = argparse.ArgumentParser(description="Analyse job correlations and select project structure")
    ap.add_argument("--config",          required=True)
    ap.add_argument("--non-interactive", action="store_true")
    ap.add_argument("--option",          type=int, choices=[1, 2, 3, 4, 5],
                    help="Pre-select option (used with --non-interactive)")
    args = ap.parse_args()

    config_path = Path(args.config)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    conn   = load_db(config)

    project_id = conn.execute(
        "SELECT id FROM fe_projects WHERE name=?",
        (config["project"]["name"],)).fetchone()
    if not project_id:
        print("ERROR: Project not initialised. Run init_project.py first.")
        sys.exit(1)
    project_id = project_id[0]

    # Load batch programs
    rows = conn.execute("""
        SELECT name, re_doc_path FROM fe_artifacts
        WHERE project_id=? AND artifact_type='cobol_batch'
        ORDER BY name
    """, (project_id,)).fetchall()

    if not rows:
        print("No cobol_batch artefacts found. Check init_project.py output.")
        sys.exit(1)

    programs = []
    for name, doc_path in rows:
        fm = read_frontmatter(doc_path) if doc_path else {}
        fm["name"] = name
        programs.append(fm)

    # Build correlation
    matrix         = build_correlation_matrix(programs)
    clusters        = detect_clusters(programs, matrix)
    shared_entities = find_shared_entities(programs, clusters)

    # Persist correlations
    conn.execute("DELETE FROM fe_correlations WHERE project_id=?", (project_id,))
    for (a, b), info in matrix.items():
        conn.execute("""
            INSERT INTO fe_correlations (project_id, program_a, program_b, coupling, reasons, cluster)
            VALUES (?,?,?,?,?,?)
        """, (project_id, a, b, info["score"],
              json.dumps(info["reasons"]), clusters.get(a, "?")))
    conn.commit()

    # Print analysis
    print_correlation_summary(programs, clusters, matrix, shared_entities)
    print_options(programs, clusters, shared_entities, config)

    # Get user selection
    if args.non_interactive:
        option = args.option or 2
        print(f"  Non-interactive mode — using Option {option}")
    else:
        while True:
            try:
                sel = input("  Select [1-5] or CUSTOM: ").strip().upper()
            except EOFError:
                sel = "2"
            if sel in {"1", "2", "3", "4", "5"}:
                option = int(sel)
                break
            elif sel == "CUSTOM":
                option = 5
                break
            print("  Please enter 1, 2, 3, 4, 5, or CUSTOM")

    custom_projects = None
    if option == 5:
        custom_projects = prompt_custom(programs, shared_entities, config)

    # Build and write plan
    plan = build_generation_plan(option, programs, clusters,
                                  shared_entities, config, custom_projects)

    print("\n  Proposed layout:")
    if plan.get("shared_library"):
        print(f"    {plan['shared_library']['name']}/  ← shared entities")
    for p in plan["projects"]:
        progs_str = ", ".join(p["programs"])
        print(f"    {p['name']}/  ({progs_str})")

    if not args.non_interactive:
        try:
            confirm = input("\n  Proceed? [Y/n]: ").strip().lower()
        except EOFError:
            confirm = "y"
        if confirm not in {"", "y", "yes"}:
            print("  Aborted.")
            sys.exit(0)

    write_plan_to_config(config_path, plan, config)

    # Update output project rows in DB
    if plan.get("shared_library"):
        lib = plan["shared_library"]
        conn.execute("""
            INSERT OR REPLACE INTO fe_output_projects
              (project_id, name, output_path, is_shared_lib, private_entities, shared_entities)
            VALUES (?,?,?,1,?,?)
        """, (project_id, lib["name"], lib["output"],
              json.dumps(lib.get("entities", [])), "[]"))

    for p in plan["projects"]:
        conn.execute("""
            INSERT OR REPLACE INTO fe_output_projects
              (project_id, name, output_path, is_shared_lib, programs,
               private_entities, shared_entities, scheduler_chain)
            VALUES (?,?,?,0,?,?,?,?)
        """, (project_id, p["name"], p["output"],
              json.dumps(p["programs"]),
              json.dumps(p.get("private_entities", [])),
              json.dumps(p.get("shared_entities", [])),
              p.get("scheduler_chain", "")))
    conn.commit()
    conn.close()

    print(f"\n  Done. Run next:")
    print(f"    python scripts/scaffold_project.py --config {config_path}")
    print(f"    or:  /fe-scaffold {config_path}")


if __name__ == "__main__":
    main()
