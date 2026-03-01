# /fe-analyze-jobs — Correlation Analysis and Project Structure Selection

Analyse correlations between all discovered batch programs and present structured
project layout options. Waits for user selection before any code is generated.

## Usage

```
/fe-analyze-jobs <config-path> [--option <1-5>]
```

## Instructions

### Step 1: Verify initialisation

Check that `db/<project-name>.sqlite` exists. If not, run `/fe-init <config-path>` first.

### Step 2: Run analyze_jobs.py

```bash
python scripts/analyze_jobs.py --config <config-path>
```

This script:
1. Loads all `cobol_batch` artefacts from SQLite
2. Reads each RE doc's frontmatter: copybooks, input_files, output_files, jcl_job
3. Builds a pairwise coupling matrix (HIGH / MED / LOW)
4. Detects clusters: programs with HIGH coupling → same cluster
5. Finds shared entities: copybooks used by 2+ clusters → shared library candidates
6. Prints the correlation summary + Mermaid diagram
7. Presents 5 structuring options (Option 2 is always highlighted as Recommended)
8. Prompts the user for selection (interactive)
9. Writes `generation_plan` back to the config YAML

### Step 3: Confirm the selection

After the user makes a selection, display:
```
Selected: Option <N> — <structure-name>

Generated layout:
  <shared-library-name>/   ← shared entities (if any)
  <project-1-name>/        ← programs: X, Y
  <project-2-name>/        ← programs: Z
  ...

generation_plan written to <config-path>.
```

### Step 4: Tell the user what to do next

```
Next steps:
  Generate all code:  /fe-generate <config-path>
  Or scaffold first:  /fe-scaffold <config-path>
```

## Non-interactive mode

If the user provides `--option <1-5>`, pass it through:
```bash
python scripts/analyze_jobs.py --config <config-path> --non-interactive --option <N>
```
