# Mainframe Forward Engineering Framework

A reusable, config-driven, agent-orchestrated framework for forward engineering any mainframe application — generating production-ready Java Spring Boot code directly from Reverse Engineering documentation.

## What it does

Given a set of RE framework markdown docs, this framework:

1. Discovers all artefacts (copybooks → JPA entities, COBOL batch → Spring Batch jobs)
2. Analyses correlations between programs (shared entities, JCL chains, data flows)
3. Presents project structure options to the user (monolith / domain-clustered / microservices / multi-module / custom)
4. Generates a complete, compilable Spring Boot project per user selection
5. Validates output with `mvn compile` + `mvn test`
6. Tracks progress in SQLite — fully resumable

## Prerequisites

- Python 3.11+
- Java 21 + Maven 3.9+
- RE framework docs in place (from `mainframe-re-framework`)
- Target database running (PostgreSQL by default)

## Quick Start

```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Configure your project
cp config/project.yaml.template config/myproject.yaml
# Edit myproject.yaml — set re_docs_root, output.root, target settings only
# Do NOT add entity or job lists — the framework discovers them automatically

# 3. Initialise (scan RE docs into SQLite)
python scripts/init_project.py --config config/myproject.yaml

# 4. Analyse jobs — discover correlations and select project structure
python scripts/analyze_jobs.py --config config/myproject.yaml

# 5. Generate all code (all phases, parallel agents)
python scripts/run_generation.py --config config/myproject.yaml

# 6. Resume if interrupted
python scripts/run_generation.py --config config/myproject.yaml --resume

# 7. Validate — mvn compile + mvn test across all projects
python scripts/validate_code.py --config config/myproject.yaml

# 8. Check progress at any time
python scripts/generate_report.py --config config/myproject.yaml
```

## Using Claude Code Skills

Inside Claude Code (from the framework root):

```
/fe-init    config/myproject.yaml         # initialise a project
/fe-analyze-jobs config/myproject.yaml    # correlation analysis + select structure
/fe-scaffold config/myproject.yaml        # create Maven project skeleton(s)
/fe-entity   CVACT01Y                     # generate JPA entity from one copybook doc
/fe-migration CVACT01Y                    # generate Flyway SQL from one copybook doc
/fe-batch-job CBACT04C                    # generate Spring Batch job from one COBOL doc
/fe-service  CBACT04C                     # generate service classes for one program
/fe-test     CBACT04C                     # generate unit + integration tests
/fe-generate config/myproject.yaml        # full pipeline — all phases, all projects
/fe-validate config/myproject.yaml        # mvn compile + mvn test, report results
/fe-report   config/myproject.yaml        # progress table across all projects
```

## Framework Folder Structure

```
mainframe-fe-framework/
├── CLAUDE.md                  ← Java/Spring domain knowledge for Claude
├── README.md                  ← This file
├── APPROACH.md                ← Full design document
├── requirements.txt
├── .claude/
│   ├── settings.json          ← Permissions + hook wiring
│   └── skills/                ← /fe-* slash commands
├── config/
│   ├── project.yaml.template  ← Template for any new project
│   └── <project>.yaml         ← Per-project configs
├── templates/                 ← Java/SQL code templates with {{PLACEHOLDERS}}
├── agents/                    ← Orchestrator + generator agent definitions
├── hooks/                     ← Quality gate + progress tracking scripts
├── scripts/                   ← Python entry point scripts
└── db/                        ← SQLite schema
```

## Design Principles

- **Domain-agnostic**: zero knowledge of CardDemo or any specific business domain
- **Convention over configuration**: entity names, table names, job names all auto-derived
- **RE docs as contract**: reads RE framework YAML frontmatter for type mappings and patterns
- **Compilability as quality gate**: `mvn compile` exit 0 is the acceptance criterion
- **Resumable**: SQLite tracks every artefact; interrupted runs pick up where they left off
- **Multi-job aware**: discovers all programs, analyses correlations, lets user choose structure
- **Parallel**: up to N sub-agents generate simultaneously

## Reference Implementation

`aws-interest-calc-spring-batch` is the canonical reference implementation — CBACT04C fully
migrated to Spring Batch 5. All templates are derived from and validated against this project.
