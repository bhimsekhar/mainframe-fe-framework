# /fe-init — Initialise a New FE Project

Scan RE docs and populate the SQLite artifact inventory for a forward engineering project.

## Usage

```
/fe-init <config-path>
```

## Instructions

### Step 1: Locate and validate the config

Read the config file at the provided path (or `config/<project-name>.yaml`).

Validate required fields are present:
- `project.name`
- `source.re_docs_root`
- `output.root`
- `target.backend`

If any field is missing, tell the user exactly which fields to fill in and stop.

### Step 2: Run init_project.py

```bash
python scripts/init_project.py --config <config-path>
```

This scans all RE docs under `source.re_docs_root`, extracts YAML frontmatter, and populates the SQLite database with one row per relevant artefact (copybook_business, cobol_batch, jcl_job).

### Step 3: Display the inventory

Print the output from init_project.py verbatim. It shows:
- Artifact type
- Artifact name
- Auto-derived entity/job name

### Step 4: Tell the user what to do next

Print:
```
Project '<project-name>' initialised successfully.

Discovered artefacts are listed above with auto-derived Java names.
If any name is incorrect, add an override in config under 'overrides:' section.

Next steps:
  1. Analyse job correlations and choose project structure:
       /fe-analyze-jobs <config-path>
  2. Or jump straight to full generation (auto-selects Option 2):
       /fe-generate <config-path>
```

## Error Handling

- `source.re_docs_root` not found: "RE docs root not found. Check path in config."
- No RE docs found: "No relevant docs found. Ensure RE framework has been run first."
- SQLite init fails: show full error from init_project.py
