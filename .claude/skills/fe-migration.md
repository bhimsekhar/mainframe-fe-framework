# /fe-migration — Generate Flyway SQL Migration from a Copybook RE Doc

Generate a Flyway SQL migration file (CREATE TABLE) from a copybook RE doc.

## Usage

```
/fe-migration <COPYBOOK_NAME> [--project <config-path>]
```

## Instructions

### Step 1: Look up the artefact

Query SQLite for the copybook's RE doc path and derived table name.

### Step 2: Read the RE doc frontmatter

Extract:
- `java_type_mappings` — every field with `column` and `pic`
- `record_key` — primary key field(s)
- `composite_key` — boolean
- `description` — for the SQL comment header

### Step 3: Determine migration version number

Count existing Flyway files in the output project's `src/main/resources/db/migration/`:
- Next version = current count + 1
- Format: `V{NNN}__create_{table_name}.sql`

### Step 4: Map PIC types to PostgreSQL types

Use the mapping table from CLAUDE.md Section 7:

| PIC | PostgreSQL |
|-----|-----------|
| `9(n)` ≤ 9 digits | `INTEGER` |
| `9(n)` > 9 digits | `BIGINT` |
| `S9(m)V9(n)` | `NUMERIC(m+n, n)` |
| `X(1)` | `CHAR(1)` |
| `X(n)` n ≤ 50 | `VARCHAR(n)` |
| `X(n)` n > 50 | `VARCHAR(n)` |
| `X(26)` DB2 timestamp | `CHAR(26)` |
| `X(16)` fixed-length key | `CHAR(16)` |

### Step 5: Generate the SQL

Use template `flyway_migration.sql.tmpl`. Fill:
- `{{MIGRATION_VERSION}}` — e.g., `V001`
- `{{TABLE_NAME}}` — snake_case entity name
- `{{COPYBOOK_NAME}}` — copybook name
- `{{RECORD_LENGTH}}` — record length
- `{{RE_DOC_PATH}}` — RE doc path
- `{{PK_COLUMNS_BLOCK}}` — PK column definitions with NOT NULL
- `{{DATA_COLUMNS_BLOCK}}` — all other column definitions
- `{{PK_CONSTRAINT_NAME}}` — `pk_<table_name>`
- `{{PK_FIELD_LIST}}` — comma-separated PK column names

For composite keys: list all key columns in `{{PK_COLUMNS_BLOCK}}`, all with `NOT NULL`.

### Step 6: Write the file

Write to: `<project_output>/src/main/resources/db/migration/<version>__create_<table>.sql`

### Step 7: Update SQLite and report

```
✓ MIGRATION: V{NNN}__create_{table_name}.sql
  Copybook:  <COPYBOOK_NAME>
  Columns:   <N>
  PK type:   <SINGLE|COMPOSITE>
  Output:    <path>
```
