# /fe-entity — Generate JPA Entity from a Copybook RE Doc

Generate one JPA entity class (and EmbeddedId class if composite key) from a
copybook RE doc.

## Usage

```
/fe-entity <COPYBOOK_NAME> [--project <config-path>]
```

## Instructions

### Step 1: Locate the RE doc

Find the RE doc for `<COPYBOOK_NAME>` in the SQLite database:
```bash
sqlite3 db/<project>.sqlite \
  "SELECT re_doc_path, derived_entity_name, composite_key, target_project
   FROM fe_artifacts WHERE name='<COPYBOOK_NAME>'"
```

If not found, check `source.re_docs_root/**/<COPYBOOK_NAME>.md` directly.

### Step 2: Read the RE doc

Read the full RE doc. Extract from YAML frontmatter:
- `java_type_mappings` — every field: pic, java type, column name, nullable
- `record_key` — the primary key field name
- `composite_key` — boolean: true = @EmbeddedId needed
- `record_length`
- `description` — use to derive entity name

### Step 3: Derive the entity name

Apply naming rules from CLAUDE.md Section 13:
1. Read the 01-level record name from the doc body (e.g., `01 ACCOUNT-RECORD.` → `Account`)
2. If not found, read `description` first noun (e.g., `"Account master record"` → `Account`)
3. If override exists in config `overrides.entity_names`, use that
4. Convention fallback: strip CV prefix + numeric suffix + Y from copybook name

Derive table name: `snake_case(entity_name)`.

### Step 4: Determine output directory

Look up `target_project` for this copybook in SQLite.
Output goes to: `<project.output>/<target_project>/src/main/java/<package>/domain/`

If shared entity: use the shared library output path.

### Step 5: Generate the entity

**If `composite_key: false`** → use template `jpa_entity.java.tmpl`

Fill placeholders:
- `{{PACKAGE}}` — `<package_base>.domain`
- `{{TABLE_NAME}}` — derived table name
- `{{ENTITY_NAME}}` — derived entity name
- `{{COPYBOOK_NAME}}` — copybook name
- `{{RECORD_LENGTH}}` — from frontmatter
- `{{RE_DOC_PATH}}` — path to RE doc
- `{{PK_COLUMN}}` — column name of record_key field
- `{{PK_TYPE}}` — Java type of record_key field
- `{{PK_FIELD}}` — camelCase field name
- `{{FIELDS_BLOCK}}` — one `@Column` declaration per non-key field

**If `composite_key: true`** → use template `jpa_entity_composite.java.tmpl`

Also generate `<EntityName>Id.java` using `embedded_id.java.tmpl`:
- `{{KEY_FIELDS_BLOCK}}` — one `@Column` declaration per key field
- `{{KEY_FIELD_LIST}}` — comma-separated key field names

For `{{FIELDS_BLOCK}}`, generate one line per non-key field:
```java
@Column(name = "{{column_name}}"{{nullable_clause}}{{length_clause}}{{precision_clause}})
private {{java_type}} {{camelCase_field_name}};
```

For `{{ACCESSOR_BLOCK}}` (composite only), generate convenience accessors:
```java
public {{type}} get{{Field}}() { return id.get{{Field}}(); }
```

### Step 6: Write the files

Write to the output directory. Quality gate hook runs automatically.

### Step 7: Update SQLite

```bash
sqlite3 db/<project>.sqlite \
  "UPDATE fe_artifacts SET status='complete', phase='entity',
   generated_files='[\"<path>\"]', completed_at=datetime('now')
   WHERE name='<COPYBOOK_NAME>'"
```

### Step 8: Report

```
✓ ENTITY: <ENTITY_NAME>
  Copybook:     <COPYBOOK_NAME>
  Table:        <table_name>
  PK type:      <SINGLE|COMPOSITE>
  Fields:       <N>
  Output:       <path>
  Quality:      <score>/100
```

## Quality Rules (from CLAUDE.md)

- `BigDecimal` for all PIC S9(m)V9(n) fields
- `CHAR(n)` annotation for fixed-length string fields
- `nullable = false` only for PK and explicitly NOT NULL fields
- No `float` or `double` types
- Implement `Serializable` on EmbeddedId class
