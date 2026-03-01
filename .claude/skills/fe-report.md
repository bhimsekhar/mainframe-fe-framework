# /fe-report — Progress Report

Print a full progress report across all phases and all generated projects.

## Usage

```
/fe-report <config-path> [--type <all|failed|pending|complete>]
```

## Instructions

### Step 1: Run generate_report.py

```bash
python scripts/generate_report.py --config <config-path>
```

Optional: `--type failed` to show only failed artefacts.

### Step 2: Display output verbatim

The report shows:
- Overall progress bar (% complete)
- Per-phase breakdown: pending / complete / failed counts
- Per-project compilation and test status
- List of failed artefacts with error messages (if any)

### Step 3: Suggest next steps based on status

**If nothing complete yet:**
```
No artefacts generated yet.
Run: /fe-generate <config-path>
```

**If some failed:**
```
<N> artefacts failed.
Re-run failed: /fe-generate <config-path> --resume
Or fix individually:
  /fe-entity <COPYBOOK>     — for entity failures
  /fe-batch-job <PROGRAM>   — for batch job failures
  /fe-service <PROGRAM>     — for service failures
```

**If all complete but not validated:**
```
All artefacts generated. Run validation:
  /fe-validate <config-path>
```

**If all passing:**
```
Generation complete and validated.
Projects are ready to build and deploy.
```
