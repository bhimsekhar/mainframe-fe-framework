#!/usr/bin/env python3
"""
scaffold_project.py — Mainframe FE Framework

Creates the Maven project directory structure and pom.xml files
for all projects defined in the generation_plan.

Usage:
  python scripts/scaffold_project.py --config config/carddemo.yaml
"""

import argparse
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

FE_ROOT    = Path(__file__).parent.parent
DB_DIR     = FE_ROOT / "db"
TMPL_DIR   = FE_ROOT / "templates"


def render(template_name: str, values: dict) -> str:
    """Load a .tmpl file and replace all {{KEY}} tokens."""
    path = TMPL_DIR / template_name
    if not path.exists():
        raise FileNotFoundError(f"Template not found: {path}")
    text = path.read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace(f"{{{{{k}}}}}", str(v))
    return text


def make_package_dirs(base: Path, package: str):
    """Create src/main/java/<package/path> and src/test/java/<package/path>."""
    pkg_path = package.replace(".", "/")
    (base / "src" / "main" / "java" / pkg_path).mkdir(parents=True, exist_ok=True)
    (base / "src" / "test" / "java" / pkg_path).mkdir(parents=True, exist_ok=True)
    (base / "src" / "main" / "resources" / "db" / "migration").mkdir(parents=True, exist_ok=True)
    (base / "src" / "test" / "resources").mkdir(parents=True, exist_ok=True)


def scaffold_single_project(proj_config: dict, config: dict, is_shared: bool = False):
    """Create one Maven project directory."""
    output_path = Path(proj_config["output"])
    output_path.mkdir(parents=True, exist_ok=True)

    target   = config["target"]
    project  = config["project"]
    pkg_base = project.get("package_base", f"com.company.{project['name']}")
    proj_name = proj_config["name"]
    # Derive artifact ID from project name (kebab-case)
    artifact_id = proj_name.lower().replace("_", "-")
    # Derive package for this sub-project
    suffix = artifact_id.replace("-", ".").replace(project["name"] + ".", "").replace(".", "")
    sub_pkg = f"{pkg_base}.{suffix}" if suffix and suffix != project["name"] else pkg_base

    # Select pom template
    if is_shared:
        tmpl = "pom_shared_lib.xml.tmpl"
    else:
        tmpl = "pom_single.xml.tmpl"

    values = {
        "GROUP_ID":            pkg_base,
        "ARTIFACT_ID":         artifact_id,
        "PROJECT_DISPLAY_NAME": proj_config.get("name", proj_name),
        "SPRING_BOOT_VERSION": target.get("spring_boot_version", "3.3.5"),
        "JAVA_VERSION":        target.get("java_version", "21"),
        "PACKAGE_BASE":        sub_pkg,
        "DB_HOST":             target.get("db_host", "localhost"),
        "DB_PORT":             str(target.get("db_port", 5432)),
        "DB_NAME":             target.get("db_name", "mydb"),
        "DB_USERNAME":         target.get("db_username", "postgres"),
        "DB_PASSWORD":         target.get("db_password", "postgres"),
    }

    pom_content = render(tmpl, values)
    (output_path / "pom.xml").write_text(pom_content, encoding="utf-8")

    # application.yml
    app_yml = render("application_yml.tmpl", values)
    (output_path / "src" / "main" / "resources" / "application.yml").write_text(
        app_yml, encoding="utf-8")

    # Package directories
    make_package_dirs(output_path, sub_pkg)

    if not is_shared:
        # Main application class
        class_name = "".join(w.capitalize() for w in artifact_id.split("-")) + "Application"
        main_content = render("main_application.java.tmpl", {
            **values,
            "PACKAGE":    sub_pkg,
            "CLASS_NAME": class_name,
        })
        pkg_path = sub_pkg.replace(".", "/")
        app_file = output_path / "src" / "main" / "java" / pkg_path / f"{class_name}.java"
        app_file.write_text(main_content, encoding="utf-8")

    print(f"    ✓  Scaffolded: {output_path}")
    return str(output_path)


def scaffold_multi_module_parent(plan: dict, config: dict):
    """Create parent pom.xml for multi-module Maven layout."""
    parent_path = Path(plan["multi_module_parent"])
    parent_path.mkdir(parents=True, exist_ok=True)
    target   = config["target"]
    project  = config["project"]
    pkg_base = project.get("package_base", f"com.company.{project['name']}")

    modules = []
    if plan.get("shared_library"):
        modules.append(plan["shared_library"]["name"])
    modules += [p["name"] for p in plan["projects"]]

    modules_xml = "\n        ".join(f"<module>{m}</module>" for m in modules)
    values = {
        "GROUP_ID":             pkg_base,
        "ARTIFACT_ID":          project["name"],
        "PROJECT_DISPLAY_NAME": project.get("display_name", project["name"]),
        "SPRING_BOOT_VERSION":  target.get("spring_boot_version", "3.3.5"),
        "JAVA_VERSION":         target.get("java_version", "21"),
        "MODULES_BLOCK":        modules_xml,
    }
    pom_content = render("pom_parent.xml.tmpl", values)
    (parent_path / "pom.xml").write_text(pom_content, encoding="utf-8")
    print(f"    ✓  Parent pom: {parent_path / 'pom.xml'}")


def main():
    ap = argparse.ArgumentParser(description="Scaffold Maven project structure(s)")
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    config_path = Path(args.config)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    plan   = config.get("generation_plan")

    if not plan:
        print("ERROR: No generation_plan in config. Run analyze_jobs.py first.")
        sys.exit(1)

    proj_name = config["project"]["name"]
    db_path   = DB_DIR / f"{proj_name}.sqlite"
    conn      = sqlite3.connect(db_path) if db_path.exists() else None

    print(f"\nScaffolding projects for: {config['project'].get('display_name', proj_name)}")
    print(f"Structure: {plan.get('structure', 'unknown')}")
    print()

    # Multi-module parent pom
    if plan.get("multi_module_parent"):
        scaffold_multi_module_parent(plan, config)

    # Shared library
    if plan.get("shared_library"):
        scaffold_single_project(plan["shared_library"], config, is_shared=True)
        if conn:
            conn.execute("""
                UPDATE fe_output_projects SET compile_status='pending'
                WHERE name=?
            """, (plan["shared_library"]["name"],))

    # Application projects
    for proj in plan.get("projects", []):
        scaffold_single_project(proj, config, is_shared=False)
        if conn:
            conn.execute("""
                UPDATE fe_output_projects SET compile_status='pending'
                WHERE name=?
            """, (proj["name"],))

    if conn:
        conn.commit()
        conn.close()

    print()
    print("  Scaffold complete.")
    print(f"  Next: /fe-generate {config_path}  (or python scripts/run_generation.py)")


if __name__ == "__main__":
    main()
