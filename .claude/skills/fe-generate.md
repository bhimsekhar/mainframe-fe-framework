# /fe-generate — Full Generation Pipeline

Run all generation phases in dependency order across all projects defined
in the generation_plan. The primary entry point for the FE framework.

## Usage

```
/fe-generate <config-path> [--resume] [--phase <phase>] [--artifact <name>]
```

## Instructions

### Step 1: Validate prerequisites

1. Check `db/<project>.sqlite` exists (run `/fe-init` first if not)
2. Check `generation_plan` exists in config (run `/fe-analyze-jobs` first if not)
3. If `--resume` is not set and generated files already exist, warn the user

### Step 2: Launch the fe-orchestrator agent

The orchestrator manages all phases. Provide it with:
```
Generate all artefacts for project: <project-name>
Config: <config-path>
Resume: <true|false>
Phase filter: <phase or 'all'>
Artifact filter: <name or 'all'>
Workers: <parallel_agents from config>

Follow the fe-orchestrator agent instructions.
```

### Step 3: Phase execution order (enforced by orchestrator)

```
Phase 1: scaffold     → runs scaffold_project.py (no agents)
Phase 2: migration    → /fe-migration per copybook    (parallel)
Phase 3: entity       → /fe-entity per copybook       (parallel)
Phase 4: repository   → auto-generated per entity      (parallel)
Phase 5: batch_job    → /fe-batch-job per cobol_batch  (parallel)
Phase 6: service      → /fe-service per cobol_batch    (parallel)
Phase 7: test         → /fe-test per cobol_batch       (parallel)
Phase 8: data_import  → data import scripts             (parallel, independent)
```

### Step 4: After all phases complete

Run `/fe-validate <config-path>` automatically to confirm compilation.

### Step 5: Print final summary

```
═══════════════════════════════════════════════════
  Generation Complete — <project display name>
═══════════════════════════════════════════════════
  Structure:    <structure-name>
  Projects:     <N>
  Artefacts:    <total>
    Complete:   <done>
    Failed:     <fail>

  Compilation: <PASS|FAIL>
  Tests:       <passing>/<total>

  Run /fe-report <config-path> for full details.
═══════════════════════════════════════════════════
```

## Phase flags

- `--phase migration` — run only the migration phase
- `--phase entity` — run only entity generation
- `--phase batch_job` — run only batch job generation
- `--resume` — skip artefacts already marked status=complete in SQLite
- `--artifact CBACT04C` — run only for this specific artefact

## Error handling

- If an agent fails on one artefact: mark it failed in SQLite, continue with others
- Never stop the entire pipeline for one failure
- At the end: list all failed artefacts and the suggested fix command
