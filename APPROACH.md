# Mainframe Forward Engineering Framework — Design Approach

> **Status:** Pre-implementation design document
> **Date:** 2026-03-01
> **Author:** Derived from CardDemo CBACT04C → Spring Batch reference implementation
> **Repository:** `mainframe-fe-framework`

---

## Table of Contents

1. [Purpose and Motivation](#1-purpose-and-motivation)
2. [The RE ↔ FE Analogy](#2-the-re--fe-analogy)
3. [Core Design Principles](#3-core-design-principles)
4. [Framework Directory Structure](#4-framework-directory-structure)
5. [Configuration Design](#5-configuration-design)
6. [Auto-Discovery and Naming Conventions](#6-auto-discovery-and-naming-conventions)
7. [Generation Phases](#7-generation-phases)
8. [Multi-Job Correlation Analysis](#8-multi-job-correlation-analysis)
9. [Project Structuring Options](#9-project-structuring-options)
10. [Skills Reference](#10-skills-reference)
11. [Agents](#11-agents)
12. [Templates](#12-templates)
13. [Quality Gates](#13-quality-gates)
14. [State Database](#14-state-database)
15. [End-to-End Workflow](#15-end-to-end-workflow)
16. [Reference Implementation](#16-reference-implementation)

---

## 1. Purpose and Motivation

The **Mainframe Forward Engineering Framework** (`mainframe-fe-framework`) is the second half of the mainframe modernisation pipeline. Where the Reverse Engineering Framework (`mainframe-re-framework`) transforms legacy COBOL/JCL/copybook source into structured markdown documentation, the Forward Engineering Framework transforms that documentation into production-ready Java Spring Boot code.

### The Problem It Solves

After running the RE framework on a mainframe application, architects and developers face the hardest part of the migration: translating hundreds of pages of COBOL analysis into clean, testable, deployable Java. This work is:

- **Repetitive** — every copybook produces a JPA entity; every batch program produces a Spring Batch job; every VSAM file produces a Flyway migration script
- **Error-prone** — business rules buried in COBOL paragraphs must be faithfully reproduced in Java
- **Architecturally complex** — multiple programs share entities; JCL job streams must map to deployment units; Control-M dependencies must become Spring Batch job chains
- **Inconsistent without a framework** — each developer makes different naming, packaging, and testing decisions

The FE framework eliminates all of this by **deriving all Java artefacts automatically from the RE docs**, enforcing architectural consistency, and validating correctness via compilation and tests before any human reviews the output.

### What It Produces

For each COBOL batch program analysed by the RE framework, the FE framework generates:

| Input (RE doc) | Output (FE artefact) |
|---|---|
| Copybook doc (CVACT01Y) | JPA entity class (`Account.java`) |
| Copybook composite key | `@EmbeddedId` class (`AccountId.java`) |
| Copybook doc | Flyway migration SQL (`V001__create_account.sql`) |
| Copybook doc | Spring Data repository (`AccountRepository.java`) |
| COBOL batch program doc | Spring Batch `ItemReader`, `ItemProcessor`, `ItemWriter` |
| COBOL batch program doc | Job configuration class (`InterestCalcJobConfig.java`) |
| COBOL batch program doc | Step/Job listeners |
| Business rules (BR-NNN) | Unit tests asserting each rule |
| Full job doc | Integration test (Testcontainers PostgreSQL) |
| ASCII data files | Data import Python script (handles overpunch encoding) |
| Multi-program correlation | Maven project structure recommendation |

---

## 2. The RE ↔ FE Analogy

The FE framework is a deliberate mirror image of the RE framework. Every structural decision in the RE framework has a direct counterpart in the FE framework.

| Dimension | RE Framework | FE Framework |
|---|---|---|
| **Primary input** | COBOL/JCL/copybook source files | RE framework markdown docs (+ optionally raw COBOL) |
| **Primary output** | Structured markdown documentation | Compilable Java/SQL source code |
| **Quality gate** | Document completeness score (0–100) | `mvn compile` exits 0 + `mvn test` all green |
| **Phases** | copybook → COBOL → JCL → cross-ref | scaffold → schema → entity → batch → test → validate |
| **Phase dependency** | copybooks must complete before COBOL analysis | entities must exist before batch jobs reference them |
| **Naming derivation** | LLM reads COBOL to name business concepts | LLM reads RE doc to derive Java class/job names |
| **State tracking** | SQLite: `pending → in_progress → complete → failed` | SQLite: same schema, adds `compile_status`, `test_status` |
| **Parallelism** | Up to N sub-agents analyse artifacts simultaneously | Up to N sub-agents generate artifacts simultaneously |
| **Resumability** | Failed artifacts retried; completed artifacts skipped | Failed artifacts retried; completed artifacts skipped |
| **Config** | `project.yaml` — source paths, artifact globs, output dirs | `project.yaml` — RE docs path, output project path, target settings |
| **Slash commands** | `/re-init`, `/re-copybook`, `/re-cobol-batch`, ... | `/fe-init`, `/fe-entity`, `/fe-batch-job`, ... |
| **Agent types** | `mainframe-orchestrator`, `mainframe-analyst` | `fe-orchestrator`, `fe-generator` |
| **Templates** | Markdown section templates (`cobol_batch.md`) | Java/SQL code templates (`jpa_entity.java.tmpl`) |
| **Domain knowledge** | `CLAUDE.md` — COBOL, JCL, VSAM, CICS reference | `CLAUDE.md` — Spring Boot, JPA, Flyway, Batch reference |
| **Hook type** | `validate_doc.sh` — checks MD completeness | `validate_java.sh` — checks package, annotations, no placeholders |
| **Cross-cutting** | Dependency graph, data flow diagram, ERD | Correlation graph, project structure options, shared library detection |

### Pipeline Position

```
COBOL Source
    │
    ▼
┌─────────────────────────────────┐
│   mainframe-re-framework        │  RE docs (markdown)
│   /re-init → /re-analyze        │  stored in mainframe_modernization/docs
│   Quality gate: doc score ≥ 70  │  indexed in ChromaDB for Q&A
└─────────────────────────────────┘
    │
    ▼  RE docs feed directly into FE framework
┌─────────────────────────────────┐
│   mainframe-fe-framework        │  Java/SQL source
│   /fe-init → /fe-analyze-jobs   │  Maven projects
│   → /fe-generate → /fe-validate │  ready to build and deploy
└─────────────────────────────────┘
    │
    ▼
Spring Boot Application(s)
running on AWS / on-premise
```

---

## 3. Core Design Principles

### 3.1 Convention Over Configuration

The framework derives all Java class names, table names, package names, and job names automatically from the RE doc content. The config file contains **only**:
- Source and output paths
- Target platform settings (Spring Boot version, Java version, DB type)
- Optional overrides when the auto-derived name is incorrect

The user never pre-registers entity names, table names, or job names.

### 3.2 Domain-Agnostic

The framework contains zero knowledge of CardDemo, interest calculation, accounts, or any specific business domain. It operates purely on:
- RE doc structure (YAML frontmatter fields, section headings, template patterns)
- Naming conventions (PascalCase entities, snake_case tables, camelCase jobs)
- Processing patterns declared in RE docs (`sorted group aggregation`, `sequential read → post`, etc.)

The same framework works for a banking card application, an insurance claims system, a logistics routing system, or any other COBOL migration.

### 3.3 RE Docs as the Contract

The RE framework's YAML frontmatter is the machine-readable contract that the FE framework reads. Key fields consumed:

```yaml
# From a copybook RE doc:
type: copybook_business
name: CVACT01Y
record_length: 300
composite_key: false
record_key: ACCT-ID
java_type_mappings:
  ACCT-ID: { pic: "9(11)", java: "Long", column: "acct_id", nullable: false }
  ACCT-CURR-BAL: { pic: "S9(10)V99", java: "BigDecimal", column: "acct_curr_bal" }
  ...

# From a COBOL batch RE doc:
type: cobol_batch
name: CBACT04C
processing_pattern: "sorted group aggregation (control break)"
input_files: [TCATBALF, DISCGRP, ACCTDATA, XREFFIL1]
output_files: [ACCTDATA, TRANFILE]
copybooks: [CVTRA01Y, CVACT01Y, CVTRA02Y, CVACT03Y, CVTRA05Y]
business_rules_count: 8
called_programs: []
calling_programs: []
jcl_job: INTCALC
```

### 3.4 Compilability as the Quality Gate

The RE framework's quality gate is document completeness (score 0–100). The FE framework's quality gate is **compilation success**. A generated artefact is only marked `complete` when:
- The Java file has no `{{PLACEHOLDER}}` tokens remaining
- The file has the correct package declaration
- Required annotations are present (`@Entity`, `@Component`, `@StepScope`, etc.)
- `mvn compile` exits 0 (final gate across all files)
- `mvn test` is green (integration gate)

### 3.5 Resumable at Every Phase

Every generated artefact is tracked in SQLite. If generation is interrupted (API timeout, machine restart, error in one program), `mvn fe-generate --resume` skips already-completed artefacts and continues from the failure point. No artefact is regenerated unnecessarily.

### 3.6 Multi-Job Aware

The framework does not assume a single batch job. It discovers all batch programs from RE docs, analyses correlations between them (shared entities, shared datasets, JCL execution chains), and presents structured project layout options to the user before generating a single line of code. The user selects or defines the project structure; the framework generates accordingly.

---

## 4. Framework Directory Structure

```
mainframe-fe-framework/
│
├── CLAUDE.md                        # Java/Spring domain knowledge for Claude
├── README.md                        # Quick start guide
├── APPROACH.md                      # This document
├── requirements.txt                 # Python dependencies
│
├── .claude/
│   ├── settings.json                # Claude Code permissions + hook wiring
│   └── skills/                      # /fe-* slash command definitions
│       ├── fe-init.md               # Initialise project from config
│       ├── fe-analyze-jobs.md       # Correlation analysis + structuring options
│       ├── fe-scaffold.md           # Create Maven project skeleton(s)
│       ├── fe-entity.md             # JPA entity from one copybook doc
│       ├── fe-migration.md          # Flyway SQL from one copybook doc
│       ├── fe-batch-job.md          # Spring Batch components from one COBOL batch doc
│       ├── fe-service.md            # Service class from one COBOL program doc
│       ├── fe-test.md               # Unit + integration tests for one component
│       ├── fe-generate.md           # Full pipeline — all phases, all projects
│       ├── fe-validate.md           # Run mvn compile + mvn test, report results
│       └── fe-report.md             # Progress report across all projects
│
├── config/
│   ├── project.yaml.template        # Blank template for any new project
│   └── carddemo.yaml                # CardDemo reference config
│
├── templates/                       # Code templates with {{PLACEHOLDER}} tokens
│   ├── pom_single.xml.tmpl          # pom.xml for a single-project layout
│   ├── pom_parent.xml.tmpl          # Parent pom.xml for multi-module layout
│   ├── pom_module.xml.tmpl          # Module pom.xml (depends on parent)
│   ├── pom_shared_lib.xml.tmpl      # Shared library pom.xml (no main class)
│   ├── application_yml.tmpl         # application.yml (datasource, batch, flyway)
│   ├── main_application.java.tmpl   # @SpringBootApplication + CommandLineRunner
│   ├── jpa_entity.java.tmpl         # @Entity with single @Id
│   ├── jpa_entity_composite.java.tmpl # @Entity with @EmbeddedId
│   ├── embedded_id.java.tmpl        # @Embeddable composite key class
│   ├── repository.java.tmpl         # JpaRepository with custom query methods
│   ├── flyway_migration.sql.tmpl    # CREATE TABLE IF NOT EXISTS
│   ├── item_reader.java.tmpl        # JpaCursorItemReader or FlatFileItemReader
│   ├── item_processor.java.tmpl     # @StepScope ItemProcessor (control-break aware)
│   ├── item_writer.java.tmpl        # @StepScope ItemWriter with accumulator
│   ├── job_config.java.tmpl         # @Configuration Spring Batch Job + Step
│   ├── step_listener.java.tmpl      # StepExecutionListener (afterStep flush)
│   ├── job_listener.java.tmpl       # JobExecutionListener (batch window)
│   ├── service.java.tmpl            # @Service with @PostConstruct cache
│   ├── exception.java.tmpl          # Custom runtime exception
│   ├── model.java.tmpl              # @Data @Builder result/model class
│   ├── unit_test.java.tmpl          # JUnit 5 unit test
│   └── integration_test.java.tmpl   # @SpringBatchTest + Testcontainers
│
├── agents/
│   ├── fe-orchestrator.md           # Orchestrator: manages parallel generation queue
│   └── fe-generator.md              # Generator: produces code for one artefact
│
├── hooks/
│   ├── validate_java.sh             # PostToolUse: check Java quality before accepting
│   └── track_progress.sh            # PostToolUse: update SQLite on file write
│
├── scripts/
│   ├── init_project.py              # Scan RE docs → populate SQLite artifact inventory
│   ├── analyze_jobs.py              # Build correlation matrix, cluster programs
│   ├── scaffold_project.py          # Create Maven directory structure + pom files
│   ├── run_generation.py            # Main generation runner (parallel agents)
│   ├── validate_code.py             # Run mvn compile + mvn test per project
│   └── generate_report.py           # Progress report across all projects
│
└── db/
    └── schema.sql                   # SQLite schema: artifacts, projects, quality_results
```

---

## 5. Configuration Design

### 5.1 What Goes in Config

The config contains **only** paths, platform settings, and optional name overrides. It never contains entity lists, table names, job names, or field mappings — those are auto-derived.

```yaml
# config/project.yaml.template
# ─────────────────────────────────────────────────────────────────────────────
# Mainframe FE Framework — Project Configuration Template
# Copy to config/<project-name>.yaml and fill in all marked fields.
# Everything else is auto-derived from your RE documentation.
# ─────────────────────────────────────────────────────────────────────────────

project:
  name: "myproject"                        # Short identifier (no spaces, no caps)
  display_name: "My Application"           # Human-readable name
  description: "Brief description"

# ── Input: where to find the RE documentation ────────────────────────────────
source:
  # Primary: RE framework markdown docs (preferred)
  re_docs_root: "/path/to/re/docs"         # mainframe_modernization/docs or similar

  # Fallback: raw COBOL source (used only if RE docs absent for a given artifact)
  cobol_root: "/path/to/mainframe/repo"

# ── Output: where to write the generated Java project(s) ─────────────────────
output:
  root: "/path/to/output"                  # All generated projects go under here
  # Actual project dirs are written after /fe-analyze-jobs selects structure:
  #   <root>/carddemo-common/
  #   <root>/carddemo-interest-calc/
  #   etc.

# ── Target platform ───────────────────────────────────────────────────────────
target:
  backend:              "spring-boot"      # spring-boot | quarkus | micronaut
  java_version:         "21"
  spring_boot_version:  "3.3.5"
  db:                   "postgresql"       # postgresql | mysql | oracle
  db_host:              "localhost"
  db_port:              5432
  db_name:              "myproject"
  db_username:          "postgres"
  batch:                "spring-batch"     # spring-batch | aws-glue | azure-data-factory
  messaging:            "none"             # none | kafka | sqs | rabbitmq | ibm-mq
  cloud:                "aws"              # aws | azure | gcp | on-premise

# ── Generation options ────────────────────────────────────────────────────────
generation:
  parallel_agents:      5                  # Reduce if hitting API rate limits
  chunk_size:           100                # Spring Batch chunk size
  generate_tests:       true
  test_db:              "testcontainers"   # testcontainers | h2 | mock
  flyway:               true
  min_quality_score:    80                 # 0-100; file rejected below this

# ── Naming overrides (OPTIONAL — add only if auto-derived name is wrong) ──────
# The framework derives all names automatically. Add entries here only when
# the LLM produces an incorrect or undesirable name for a specific artifact.
overrides:
  entity_names:   {}   # e.g., CVACT01Y: BankAccount
  table_names:    {}   # e.g., CVACT01Y: bank_account
  job_names:      {}   # e.g., CBACT04C: monthlyInterestJob
  package_suffix: {}   # e.g., CBACT04C: batch.interest

# ── Written by /fe-analyze-jobs — do not edit manually ───────────────────────
# generation_plan:
#   (populated after user selects project structure option)
```

### 5.2 What the Framework Writes Back (After `/fe-analyze-jobs`)

After the user selects a project structure, `analyze_jobs.py` writes the `generation_plan` block back into the config:

```yaml
generation_plan:
  structure: "domain-clustered"        # monolith | domain-clustered | microservices
                                       # multi-module | custom
  resolved_at: "2026-03-01T10:30:00"

  shared_library:
    name: "myproject-common"
    output: "/path/to/output/myproject-common"
    entities: [CVACT01Y, CVACT03Y, CVTRA05Y]     # used by 2+ projects
    repositories: [AccountRepository, CardXrefRepository, TransactionRepository]

  projects:
    - name: "interest-calc"
      output: "/path/to/output/interest-calc"
      programs: [CBACT04C]
      private_entities: [CVTRA01Y, CVTRA02Y]
      shared_entities:  [CVACT01Y, CVACT03Y, CVTRA05Y]
      scheduler_chain:  "CLOSEFIL → INTCALC → COMBTRAN → OPENFIL"

    - name: "transaction-processing"
      output: "/path/to/output/transaction-processing"
      programs: [CBTRN01C, CBTRN02C]
      private_entities: []
      shared_entities:  [CVACT01Y, CVACT03Y, CVTRA05Y]
      scheduler_chain:  "POSTTRAN"
```

---

## 6. Auto-Discovery and Naming Conventions

### 6.1 Discovery Flow

```
/fe-init scans re_docs_root/**/*.md
  │
  ├─ For each .md file:
  │    Read YAML frontmatter
  │    Extract: type, name, copybooks, input_files, output_files, jcl_job
  │    Insert into SQLite artifacts table with status=pending
  │
  └─ Groups discovered:
       copybook_business  → candidate JPA entities
       cobol_batch        → candidate Spring Batch jobs
       jcl_job            → scheduler chain metadata
       cobol_online       → (noted, not generated — separate FE-Online framework)
```

### 6.2 Auto-Derived Naming Rules

The generator agent applies these rules in order. Rule 1 is tried first; if it produces no result, rule 2 is tried; the override in config is always applied last.

#### Entity Name (from copybook doc)

| Rule | Source | Example |
|---|---|---|
| 1 | RE doc: first 01-level record name, cleaned | `ACCOUNT-RECORD` → `Account` |
| 2 | RE doc: `description` first noun phrase | `"Account master record"` → `Account` |
| 3 | LLM inference from field names and doc body | field `ACCT-*` → `Account` |
| 4 | Convention: strip prefix (`CV`) + strip suffix (`Y`) from copybook name | `CVACT01Y` → `Act01` (fallback only) |
| Override | Config `overrides.entity_names.CVACT01Y` | `BankAccount` |

#### Table Name (from entity name)

`snake_case(entity_name)` — always. No LLM needed.
`Account` → `account`, `TransactionCategoryBalance` → `transaction_category_balance`

#### Column Names (from copybook fields)

Already present in RE doc `java_type_mappings` frontmatter. The framework reads them directly — no derivation needed.

#### PK Type Detection

| RE doc field | Generated pattern |
|---|---|
| `composite_key: false` | `@Id` on single field |
| `composite_key: true` | `@EmbeddedId` with separate `@Embeddable` class |
| `record_key: ACCT-ID` | The named field becomes the `@Id` |

#### Job Name (from COBOL batch doc)

| Rule | Source | Example |
|---|---|---|
| 1 | LLM reads `Business Purpose` section → derives camelCase job name | `"calculates monthly interest"` → `interestCalcJob` |
| 2 | LLM reads program name + description | `CBACT04C` + `"interest"` → `interestCalcJob` |
| 3 | Convention: `{programId}Job` camelCase | `CBACT04C` → `cbAct04CJob` (fallback only) |
| Override | Config `overrides.job_names.CBACT04C` | `monthlyInterestJob` |

#### Component Names (always convention-based)

| Component | Convention | Example |
|---|---|---|
| ItemReader | `{MainEntity}CursorItemReader` | `TransactionCategoryBalanceCursorItemReader` |
| ItemProcessor | `{ProgramId}ItemProcessor` | `CbAct04CItemProcessor` |
| ItemWriter | `{ProgramId}ItemWriter` | `CbAct04CItemWriter` |
| JobConfig | `{ProgramId}JobConfig` | `CbAct04CJobConfig` |
| Repository | `{Entity}Repository` | `AccountRepository` |

### 6.3 Processing Pattern → Code Pattern Mapping

The RE doc `processing_pattern` field drives the skeleton structure of the Processor:

| RE doc processing_pattern | Generated Processor pattern |
|---|---|
| `sorted group aggregation (control break)` | `@StepScope` stateful processor, `completedAcctId` signal, `StepExecutionListener.afterStep()` flush |
| `sequential read → validate → post` | Stateless processor, validation + write in single step |
| `master file update (match-merge)` | Two-reader setup, merge in processor |
| `report generation` | Read-only processor, formatting logic, `FlatFileItemWriter` |
| `ETL (extract transform load)` | Multi-step job: extract step → transform step → load step |
| `SORT with INPUT/OUTPUT PROCEDURE` | Pre-step sort using `System.out` + temp file, then process |

---

## 7. Generation Phases

Phases run in strict dependency order. Each phase can run in parallel across artifacts within that phase.

```
Phase 0: ANALYZE       ← /fe-analyze-jobs  (prerequisite for all)
           Correlation analysis + user selects project structure
           Writes generation_plan to config

Phase 1: SCAFFOLD      ← /fe-scaffold      (prerequisite for phases 2–8)
           Creates Maven directory structure, pom.xml files, application.yml
           For multi-project: creates all project dirs + shared library dir
           No LLM needed — pure config-driven

Phase 2: MIGRATIONS    ← /fe-migration     (prerequisite for phase 3)
           One Flyway SQL file per copybook doc
           Reads: java_type_mappings from RE frontmatter
           Derives: CREATE TABLE, column types, PK, NOT NULL constraints
           Output: V001__create_<table>.sql, V002__, ...

Phase 3: ENTITIES      ← /fe-entity        (prerequisite for phase 4+5)
           One JPA entity class per copybook doc
           Reads: java_type_mappings, composite_key, record_key from RE frontmatter
           Generates: @Entity, @Table, @Id or @EmbeddedId, @Column annotations
           If composite_key=true: also generates @Embeddable Id class
           Output: <Entity>.java, <Entity>Id.java (if composite)

Phase 4: REPOSITORIES  ← auto (no slash command needed)
           One Spring Data repository per entity
           Reads: file access patterns from COBOL batch RE docs
                  (AIX lookup → findBy; sequential scan → JpaCursorItemReader query)
           Derives: custom query method signatures
           Output: <Entity>Repository.java

Phase 5: BATCH JOBS    ← /fe-batch-job     (needs phases 3+4 complete)
           Per batch program: Reader + Processor + Writer + Config + Listeners
           Reads: processing_pattern, input_files, business_rules, data_transforms
           Generates: complete Spring Batch 5 chunk-oriented job
           Business rules BR-NNN → Java if/compute blocks with comments
           Output: 4-6 Java files per program

Phase 6: SERVICES      ← /fe-service       (needs phase 5)
           Reads: CALL patterns in COBOL doc (called_programs section)
                  Working-storage helper tables (lookup tables → @PostConstruct cache)
           Generates: @Service classes (rate lookup, mode flags, date utilities)
           Output: <ServiceName>Service.java per logical service

Phase 7: TESTS         ← /fe-test          (needs phases 5+6)
           Per component: one unit test file
           Per program: one integration test (Testcontainers PostgreSQL)
           Business rules BR-NNN each get at least one @Test assertion
           Output: <Component>Test.java, <Program>IntegrationTest.java

Phase 8: DATA IMPORT   ← auto (can run any time after phase 1)
           Reads: ASCII data file paths from config source.cobol_root
           Detects: zoned-decimal DISPLAY overpunch in field values
           Generates: Python import script per data file
           Output: scripts/import_<table>_data.py

Phase 9: VALIDATE      ← /fe-validate      (final phase — needs all above)
           Runs per project: mvn clean compile
           Runs per project: mvn test
           Reports: files generated, compilation status, test pass/fail
           Marks artifacts complete or failed in SQLite
```

### Phase Dependency Graph

```
ANALYZE (0)
    │
    ▼
SCAFFOLD (1)
    │
    ├──────────────────┐
    ▼                  ▼
MIGRATIONS (2)    DATA IMPORT (8)
    │
    ▼
ENTITIES (3)
    │
    ├──────────────────┐
    ▼                  ▼
REPOSITORIES (4)  (entities usable by any phase from here)
    │
    ▼
BATCH JOBS (5)
    │
    ▼
SERVICES (6)
    │
    ▼
TESTS (7)
    │
    ▼
VALIDATE (9)
```

---

## 8. Multi-Job Correlation Analysis

Before any code is generated, the framework discovers all batch programs and understands how they relate to each other. This drives the project structure decision.

### 8.1 What Is Analysed

`scripts/analyze_jobs.py` reads all RE docs and extracts:

| Dimension | Source in RE Doc | Used For |
|---|---|---|
| Shared copybooks | `copybooks:` list in each program doc | Entity overlap → shared library candidates |
| Shared datasets | `input_files:` + `output_files:` | Dataset coupling → same project if high overlap |
| JCL step sequence | `jcl_job:` + step order in JCL doc | Execution chain → deployment dependency |
| Control-M / CA7 deps | `predecessor_jobs:` in JCL doc | Runtime dependency → must deploy in order |
| CALL relationships | `called_programs:` / `calling_programs:` | Subprogram coupling → same project required |
| Data flow | Output file of A = input file of B | Pipeline chain → same project or explicit handoff |

### 8.2 Correlation Matrix

The analysis produces a matrix showing how strongly each pair of programs is related:

```
                CBTRN01C  CBTRN02C  CBACT04C  CBSTM03A  CBSTM03B  CBCUS01C
CBTRN01C           —        HIGH      LOW       MED       LOW       LOW
CBTRN02C          HIGH       —        LOW       MED       LOW       LOW
CBACT04C          LOW       LOW        —        MED       LOW       MED
CBSTM03A          MED       MED       MED        —        HIGH      LOW
CBSTM03B          LOW       LOW       LOW       HIGH       —        LOW
CBCUS01C          LOW       LOW       MED       LOW       LOW        —

Coupling score:
  HIGH = same JCL job stream OR direct CALL OR output feeds input
  MED  = ≥3 shared copybooks OR same scheduler chain segment
  LOW  = ≤2 shared copybooks, no direct dependency
```

### 8.3 Cluster Detection

Programs with HIGH coupling score are candidates for the same project.
Shared entities (copybooks used by 3+ programs) are candidates for a shared library.

```
Detected clusters:
  Cluster A: CBTRN01C + CBTRN02C  [coupling=HIGH, JCL: POSTTRAN]
  Cluster B: CBACT04C             [standalone, JCL: INTCALC]
  Cluster C: CBSTM03A + CBSTM03B  [coupling=HIGH, JCL: CREASTMT]
  Cluster D: CBCUS01C             [standalone, online-triggered]

Shared entity candidates (used by ≥2 clusters):
  CVACT01Y (Account)    → used by A, B, C, D
  CVACT03Y (CardXref)   → used by A, B
  CVTRA05Y (Transaction)→ used by A, C
```

### 8.4 Correlation Diagram (Generated Mermaid)

The framework generates this diagram and displays it to the user during `/fe-analyze-jobs`:

```mermaid
graph TD
    subgraph "Cluster A — Transaction Processing"
        CBTRN01C["CBTRN01C\nTransaction Validation"]
        CBTRN02C["CBTRN02C\nTransaction Posting"]
        CBTRN01C -->|validates into| CBTRN02C
    end

    subgraph "Cluster B — Interest Calculation"
        CBACT04C["CBACT04C\nInterest Calculator"]
    end

    subgraph "Cluster C — Statement Generation"
        CBSTM03A["CBSTM03A\nStatement Gen A"]
        CBSTM03B["CBSTM03B\nStatement Gen B"]
        CBSTM03A -->|feeds| CBSTM03B
    end

    subgraph "Cluster D — Customer Maintenance"
        CBCUS01C["CBCUS01C\nCustomer Maintenance"]
    end

    subgraph "Shared Entities"
        ACCT[(Account)]
        XREF[(CardXref)]
        TRAN[(Transaction)]
    end

    CBTRN02C -->|updates| ACCT
    CBACT04C -->|reads+updates| ACCT
    CBSTM03A -->|reads| ACCT
    CBCUS01C -->|reads/writes| ACCT
    CBTRN02C -->|writes| TRAN
    CBSTM03A -->|reads| TRAN
    CBTRN01C -->|reads| XREF
    CBACT04C -->|reads| XREF
```

---

## 9. Project Structuring Options

After correlation analysis, the framework presents five options to the user. Nothing is generated until the user confirms a choice.

### The Presentation

```
╔══════════════════════════════════════════════════════════════════════════════╗
║  FE Framework — Project Structure Analysis                                  ║
║  Discovered: N batch programs, M shared entities, K JCL job streams        ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Correlation clusters identified:                                           ║
║    (cluster list with coupling strength and JCL chain)                     ║
║  Shared entities: (list, used by N+ programs)                               ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Option 1: SINGLE PROJECT (Monolith)                                        ║
║  Option 2: DOMAIN-CLUSTERED  ← Recommended (matches JCL job streams)       ║
║  Option 3: ONE PROJECT PER BATCH JOB (Microservices)                        ║
║  Option 4: MULTI-MODULE MAVEN (Single repo, multiple modules)               ║
║  Option 5: CUSTOM (define your own grouping)                                ║
╚══════════════════════════════════════════════════════════════════════════════╝
Select [1-5] or CUSTOM:
```

### Option Details

#### Option 1: Single Project (Monolith)

All batch jobs in one Spring Boot application. One pom.xml. All entities in one JPA context. All jobs registered in one `application.yml`.

```
myproject/
  src/main/java/com/company/myproject/
    domain/        (all entities)
    repository/    (all repositories)
    batch/         (all jobs — one subpackage per program)
    service/
  src/main/resources/db/migration/
```

**Best for:** Small number of programs (≤4), single deployment server, small team.
**Risk:** All jobs must be deployed together; one failing job blocks the whole app.

#### Option 2: Domain-Clustered (Recommended)

Projects match JCL job streams. Shared entities extracted into a common library.

```
myproject-common/           ← shared entities + repositories (library, no main)
  src/main/java/.../
    domain/
    repository/

myproject-interest-calc/    ← CBACT04C (depends on myproject-common)
myproject-txn-processing/   ← CBTRN01C, CBTRN02C
myproject-statement-gen/    ← CBSTM03A, CBSTM03B
```

**Best for:** Most mainframe migrations. Matches the existing operational boundary (each JCL job stream = one deployable). Independent CI/CD per stream.
**Risk:** Shared library versioning; all projects must keep common lib version in sync.

#### Option 3: One Project Per Batch Job (Microservices)

Maximum isolation. Each program becomes its own Spring Boot application.

```
myproject-common/
cbact04c-service/
cbtrn01c-service/
cbtrn02c-service/
cbstm03a-service/
cbstm03b-service/
```

**Best for:** Cloud-native (ECS/Lambda/Fargate), large team, programs with wildly different scaling needs.
**Risk:** Many repos/pipelines to maintain; local development requires running multiple services; common lib coupling is amplified.

#### Option 4: Multi-Module Maven

Single Git repository with a parent pom. All modules build together. Shared entities in a common module.

```
myproject/                  ← parent pom.xml
  myproject-common/         ← module: shared entities
  myproject-interest-calc/  ← module: CBACT04C
  myproject-txn/            ← module: CBTRN01C, CBTRN02C
  myproject-statements/     ← module: CBSTM03A, CBSTM03B
```

**Best for:** Enterprise monorepo discipline. Easy cross-module refactoring. One `mvn install` builds everything.
**Risk:** All modules must compile together; harder to give different teams independent release cadences.

#### Option 5: Custom

User defines which programs go in which project interactively:

```
Custom grouping — enter project definitions.
Format:  <project-name>: [PROGRAM1, PROGRAM2, ...]
Type DONE when finished.

> account-services: [CBACT04C, CBCUS01C]
> transaction-processing: [CBTRN01C, CBTRN02C]
> reporting: [CBSTM03A, CBSTM03B]
> DONE

Shared entities auto-detected (used by 2+ projects): Account, CardXref, Transaction
Create shared library 'myproject-common'? [Y/n]: Y

Proposed layout:
  myproject-common/         ← Account, CardXref, Transaction, repositories
  account-services/         ← CBACT04C, CBCUS01C
  transaction-processing/   ← CBTRN01C, CBTRN02C
  reporting/                ← CBSTM03A, CBSTM03B

Proceed? [Y/n]:
```

---

## 10. Skills Reference

| Skill | Arguments | What It Does |
|---|---|---|
| `/fe-init` | `<project-config>` | Scans RE docs, populates SQLite artifact inventory, prints discovery table |
| `/fe-analyze-jobs` | `[--project <name>]` | Builds correlation matrix, detects clusters, presents 5 structuring options, writes generation_plan to config |
| `/fe-scaffold` | `[--project <name>]` | Creates Maven directory structure and pom.xml files per generation_plan |
| `/fe-migration` | `<COPYBOOK_NAME>` | Generates Flyway SQL migration for one copybook |
| `/fe-entity` | `<COPYBOOK_NAME>` | Generates JPA entity (+ EmbeddedId if composite key) for one copybook |
| `/fe-batch-job` | `<PROGRAM_NAME>` | Generates Reader + Processor + Writer + Config + Listeners for one COBOL batch program |
| `/fe-service` | `<PROGRAM_NAME>` | Generates service classes derived from CALL patterns and working-storage in one program doc |
| `/fe-test` | `<PROGRAM_NAME>` | Generates unit tests (one per BR-NNN rule) and integration test for one program |
| `/fe-generate` | `[--project <name>] [--resume] [--phase <phase>]` | Runs full generation pipeline across all phases and all projects per generation_plan |
| `/fe-validate` | `[--project <name>]` | Runs `mvn clean compile` + `mvn test` per project, reports pass/fail per artefact |
| `/fe-report` | `[--project <name>]` | Prints progress table: pending/in_progress/complete/failed per phase per project |

---

## 11. Agents

### `fe-orchestrator`

Coordinates batch generation across all projects and phases. Reads the `generation_plan` from config, determines phase execution order, dispatches parallel `fe-generator` sub-agents, collects results, and updates SQLite.

```
Inputs:  project name, phase (or "all"), workers count, resume flag
Process:
  1. Verify phase prerequisites (entities must exist before batch jobs)
  2. Get pending artifacts from SQLite filtered by phase
  3. Dispatch workers-count parallel fe-generator agents
  4. Wait for each batch; print progress via SQLite query
  5. Continue until all artifacts in phase are complete or failed
  6. Print phase summary; proceed to next phase
  7. Final: report across all projects
```

### `fe-generator`

Generates code for a single artifact. Receives only:
- The RE doc path for that artifact
- The output directory
- The project config
- A list of already-generated entities (to use as dependencies)

The agent reads the RE doc, derives all names and patterns, fills the appropriate template, runs the quality gate check, and writes the output file.

```
Inputs:  artifact name, artifact type, re_doc_path, output_dir, config
Process:
  1. Read RE doc YAML frontmatter → extract type mappings, patterns, rules
  2. Read RE doc body → extract business rules (BR-NNN), data transforms
  3. Select template based on artifact type + processing_pattern
  4. Fill all {{PLACEHOLDER}} tokens from RE doc data
  5. Apply naming conventions (or config overrides)
  6. Quality gate: no remaining {{}} tokens, correct package, required annotations
  7. Write output file
  8. Report: file path, lines of code, quality score
```

---

## 12. Templates

All templates use `{{DOUBLE_BRACES}}` for placeholders. The generator agent replaces every placeholder before writing. The quality gate hook rejects any file with remaining `{{` tokens.

| Template | Key Placeholders |
|---|---|
| `jpa_entity.java.tmpl` | `{{PACKAGE}}`, `{{ENTITY_NAME}}`, `{{TABLE_NAME}}`, `{{ID_FIELD}}`, `{{ID_TYPE}}`, `{{FIELDS_BLOCK}}` |
| `jpa_entity_composite.java.tmpl` | Same as above + `{{EMBEDDED_ID_CLASS}}` |
| `embedded_id.java.tmpl` | `{{PACKAGE}}`, `{{ENTITY_NAME}}Id`, `{{KEY_FIELDS_BLOCK}}` |
| `repository.java.tmpl` | `{{PACKAGE}}`, `{{ENTITY_NAME}}`, `{{ID_TYPE}}`, `{{CUSTOM_QUERIES_BLOCK}}` |
| `flyway_migration.sql.tmpl` | `{{TABLE_NAME}}`, `{{COLUMNS_BLOCK}}`, `{{PK_CONSTRAINT}}` |
| `item_reader.java.tmpl` | `{{PACKAGE}}`, `{{ENTITY_NAME}}`, `{{JPQL_QUERY}}`, `{{SORT_KEYS}}` |
| `item_processor.java.tmpl` | `{{PACKAGE}}`, `{{INPUT_TYPE}}`, `{{OUTPUT_TYPE}}`, `{{CONTROL_BREAK_FIELD}}`, `{{BUSINESS_LOGIC_BLOCK}}` |
| `item_writer.java.tmpl` | `{{PACKAGE}}`, `{{INPUT_TYPE}}`, `{{UPDATE_ENTITIES_BLOCK}}` |
| `job_config.java.tmpl` | `{{PACKAGE}}`, `{{JOB_NAME}}`, `{{STEP_NAME}}`, `{{CHUNK_SIZE}}`, `{{LISTENER_LIST}}` |
| `service.java.tmpl` | `{{PACKAGE}}`, `{{SERVICE_NAME}}`, `{{CACHE_ENTITY}}`, `{{LOOKUP_METHOD_BLOCK}}` |
| `unit_test.java.tmpl` | `{{PACKAGE}}`, `{{CLASS_UNDER_TEST}}`, `{{TEST_METHODS_BLOCK}}` (one per BR-NNN) |
| `integration_test.java.tmpl` | `{{PACKAGE}}`, `{{JOB_NAME}}`, `{{TEST_DATA_SETUP_BLOCK}}`, `{{ASSERTION_BLOCK}}` |

---

## 13. Quality Gates

### Hook: `validate_java.sh` (PostToolUse on Write)

Runs after every Java file is written. Warns but does not block (consistent with RE framework pattern).

Checks performed:

| Check | Deduction | What is verified |
|---|---|---|
| Correct package declaration | −20 | First non-blank line starts with `package com.` |
| No remaining placeholders | −25 | No `{{` tokens in file |
| Required annotations present | −15 | `@Entity` / `@Component` / `@Configuration` as appropriate for file type |
| Correct import for `BigDecimal` | −10 | `PIC S9(n)V` fields → must import `java.math.BigDecimal` |
| Class has at least one method | −10 | Not just a skeleton |
| File length reasonable | −10 | ≥ 20 lines for entities, ≥ 50 for processors |
| No raw SQL strings | −10 | No `"SELECT * FROM"` literals (must use JPQL or repository methods) |

### Final Gate: `/fe-validate`

Runs `mvn clean compile` and `mvn test` per project. Reports per-project status:

```
╔══════════════════════════════════════════╗
║  Validation Report — myproject          ║
╠═══════════════════════╦══════╦══════════╣
║  Project              ║ Comp ║  Tests   ║
╠═══════════════════════╬══════╬══════════╣
║  myproject-common     ║  ✓   ║  12/12   ║
║  interest-calc        ║  ✓   ║   8/8    ║
║  txn-processing       ║  ✓   ║  15/15   ║
║  statement-gen        ║  ✗   ║  —       ║
╠═══════════════════════╩══════╩══════════╣
║  3/4 projects passing                   ║
║  Run: /fe-batch-job CBSTM03A --fix      ║
╚══════════════════════════════════════════╝
```

---

## 14. State Database

The same SQLite pattern as the RE framework. `db/schema.sql` defines:

```sql
CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    config_path TEXT    NOT NULL,
    created_at  TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS artifacts (
    id              INTEGER PRIMARY KEY,
    project_id      INTEGER REFERENCES projects(id),
    name            TEXT    NOT NULL,          -- e.g., CVACT01Y, CBACT04C
    artifact_type   TEXT    NOT NULL,          -- copybook | cobol_batch | jcl_job
    re_doc_path     TEXT,                      -- source RE doc
    output_dir      TEXT,                      -- target output directory
    target_project  TEXT,                      -- which generated project this belongs to
    status          TEXT    DEFAULT 'pending', -- pending|in_progress|complete|failed
    generated_files TEXT,                      -- JSON list of written file paths
    compile_status  TEXT,                      -- null|pass|fail
    test_status     TEXT,                      -- null|pass|fail|skipped
    quality_score   INTEGER,                   -- 0-100 from validate_java.sh
    error_message   TEXT,
    started_at      TEXT,
    completed_at    TEXT
);

CREATE TABLE IF NOT EXISTS generation_runs (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER REFERENCES projects(id),
    phase       TEXT,
    started_at  TEXT,
    completed_at TEXT,
    total       INTEGER,
    complete    INTEGER,
    failed      INTEGER
);
```

---

## 15. End-to-End Workflow

```
Step 1: Install
  cd mainframe-fe-framework
  pip install -r requirements.txt

Step 2: Configure
  cp config/project.yaml.template config/myproject.yaml
  # Edit: set re_docs_root, output.root, target settings
  # Do NOT add entity or job lists — framework discovers them

Step 3: Initialise
  /fe-init myproject
  # Scans RE docs, prints artifact inventory table

Step 4: Analyse jobs and select structure
  /fe-analyze-jobs myproject
  # Shows correlation graph + 5 options
  # User selects option (e.g., "2" or "CUSTOM")
  # Framework writes generation_plan to config

Step 5: Generate everything
  /fe-generate myproject
  # Phases 1-8 run in dependency order
  # Parallel agents per phase
  # Resume with: /fe-generate myproject --resume

Step 6: Validate
  /fe-validate myproject
  # Runs mvn compile + mvn test per project
  # Reports pass/fail table

Step 7: Check progress anytime
  /fe-report myproject

Step 8: Fix failures
  /fe-batch-job CBSTM03A          # Regenerate one failed artifact
  /fe-validate myproject --project statement-gen  # Re-validate that project
```

---

## 16. Reference Implementation

The `aws-interest-calc-spring-batch` project (already built) is the canonical reference implementation that validates the framework's templates and derivation logic.

### What It Proves

| FE Framework capability | Reference implementation evidence |
|---|---|
| JPA entity from CVACT01Y | `domain/Account.java` — `@Entity`, Long PK, BigDecimal fields |
| Composite key from CVTRA01Y | `domain/TransactionCategoryBalanceId.java` — `@Embeddable` |
| Flyway SQL from copybook | `V001__create_account.sql` through `V007__create_indexes.sql` |
| Spring Batch 5 chunk job | `batch/config/InterestCalcJobConfig.java` |
| Control-break processor | `batch/processor/InterestCalcItemProcessor.java` — stateful `@StepScope` |
| afterStep flush pattern | `batch/listener/InterestCalcStepListener.java` |
| Rate lookup service | `service/DisclosureGroupRateService.java` — `@PostConstruct` HashMap cache |
| Zoned-decimal decoder | `conversion/EbcdicConverter.java` |
| Testcontainers integration test | `InterestCalcJobIntegrationTest.java` |
| Data import script | `scripts/import_carddemo_data.py` |
| Interest formula | `balance × rate / 1200`, `RoundingMode.HALF_UP`, `BigDecimal` |
| TRAN-ID format | `runDate(10) + counter(6 zero-padded)` |
| DEFAULT fallback | `DisclosureGroupRateService.getRate()` — retries with `"DEFAULT   "` key |

### Validated Against Real Data

The reference implementation was run against the live CardDemo PostgreSQL database:
- 50 accounts processed
- $153.43 total interest calculated
- Formula verified exact (e.g., $194.00 × 15.00% / 1200 = $2.43)
- All `acct_curr_cyc_credit` / `acct_curr_cyc_debit` fields zeroed post-run
- All 25 unit tests passing

This gives the FE framework a ground-truth reference to validate generated code correctness against — not just compilation, but business-correct output.

---

*End of approach document. Ready for implementation.*
