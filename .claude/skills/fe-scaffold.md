# /fe-scaffold — Create Maven Project Skeleton(s)

Create the Maven directory structure, pom.xml files, and application.yml for all
projects defined in the `generation_plan`.

## Usage

```
/fe-scaffold <config-path>
```

## Instructions

### Step 1: Verify generation_plan exists

Read the config file. If `generation_plan` is missing, tell the user to run
`/fe-analyze-jobs <config-path>` first.

### Step 2: Run scaffold_project.py

```bash
python scripts/scaffold_project.py --config <config-path>
```

This creates:
- `pom.xml` from the appropriate template (single / multi-module / shared-lib)
- `src/main/resources/application.yml`
- `src/main/java/<package>/**` directories
- `src/test/java/<package>/**` directories
- `src/main/resources/db/migration/` directory
- `<MainApplication>.java` (for non-library projects)

### Step 3: Confirm output

Print the list of created directories and files from scaffold_project.py output.

### Step 4: Tell the user what to do next

```
Scaffold complete.

Next steps:
  Generate all code:   /fe-generate <config-path>
  Or step by step:
    /fe-migration <COPYBOOK>    generate Flyway SQL for one copybook
    /fe-entity <COPYBOOK>       generate JPA entity for one copybook
    /fe-batch-job <PROGRAM>     generate Spring Batch job for one program
```
