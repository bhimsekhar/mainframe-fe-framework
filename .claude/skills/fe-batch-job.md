# /fe-batch-job — Generate Spring Batch Components from a COBOL Batch RE Doc

Generate the full set of Spring Batch components for one COBOL batch program:
ItemReader, ItemProcessor, ItemWriter, JobConfig, StepListener, JobListener.

## Usage

```
/fe-batch-job <PROGRAM_NAME> [--project <config-path>]
```

## Instructions

### Step 1: Locate and read the RE doc

Find the RE doc for `<PROGRAM_NAME>`. Read the complete document.

Extract from YAML frontmatter:
- `processing_pattern` — determines the Processor skeleton pattern
- `input_files` — primary input → ItemReader entity
- `output_files` — primary output → ItemWriter target
- `copybooks` — cross-reference to already-generated entities
- `business_rules_count` + business rules body (BR-NNN sections)
- `called_programs` — may need service dependencies
- `jcl_job` — for comments and JobListener message

Extract from document body:
- Business rules (BR-001, BR-002, ...) — each becomes a commented block in Processor
- Data transformations — each becomes a COMPUTE or helper call
- Working-storage tables — may become @Service cache
- Control-break field name (from processing pattern description)

### Step 2: Identify the main entity and dependencies

Primary reader entity = copybook mapped to the primary input file (from `input_files[0]`).
Look up which generated entity corresponds to each copybook via SQLite.

Verify all required entities have been generated (phase=entity, status=complete).
If any are missing: warn and list them, but continue.

### Step 3: Determine processing skeleton

Map `processing_pattern` to code pattern (from CLAUDE.md Section 4):

| RE doc processing_pattern | Generated Processor pattern |
|---|---|
| `sorted group aggregation (control break)` | Stateful `@StepScope`, `completedGroupId` signal, `afterStep()` flush |
| `sequential read → validate → post` | Stateless processor |
| `report generation` | Read-only, `FlatFileItemWriter` |
| `master file update (match-merge)` | Two-reader setup |

### Step 4: Generate all 6 components

**4a. ItemReader** (`item_reader.java.tmpl`)
- `{{ENTITY_NAME}}` = primary input entity
- `{{JPQL_ORDER_BY}}` = sort keys from processing pattern
- `{{READER_BEAN_NAME}}` = `{entity}CursorItemReader`

**4b. Result Model** (`model.java.tmpl`)
- `{{GROUP_KEY_TYPE}}` = type of control-break key
- `{{OUTPUT_ENTITY}}` = the entity written to output file
- `{{CONTROL_BREAK_FIELD}}` = the control-break field name

**4c. ItemProcessor** (`item_processor.java.tmpl`)
- Implement each BR-NNN rule as a commented block
- Control-break pattern from Step 3
- `{{BUSINESS_LOGIC_BLOCK}}` = the actual calculation/routing logic
- Interest-type programs: `balance.multiply(rate).divide(1200, 2, RoundingMode.HALF_UP)`

**4d. ItemWriter** (`item_writer.java.tmpl`)
- `{{UPDATE_LOGIC_BLOCK}}` = derived from the "output files / update" section of RE doc
- Accumulator key = control-break entity PK type

**4e. StepListener** (`step_listener.java.tmpl`)
- Calls `writer.flushRemainingGroups()` in `afterStep()`

**4f. JobConfig** (`job_config.java.tmpl`)
- `{{JOB_BEAN_NAME}}` = derived job name (from config override or LLM derivation)
- `{{CHUNK_SIZE}}` = from config `generation.chunk_size` (default 100)
- `{{JCL_JOB}}` = from RE doc frontmatter

### Step 5: Determine output package structure

```
<project_output>/src/main/java/<package>/batch/
  config/   → JobConfig
  reader/   → ItemReader
  processor/→ ItemProcessor
  writer/   → ItemWriter
  listener/ → StepListener, JobListener
<project_output>/src/main/java/<package>/model/
           → Result model
```

### Step 6: Write all files

Write the 6 Java files (or 7 if JobListener is new). Quality gate hook runs for each.

### Step 7: Update SQLite and report

```
✓ BATCH JOB: <PROGRAM_NAME>
  Job name:    <job_bean_name>
  Pattern:     <processing_pattern>
  Reader:      <EntityName>CursorItemReader
  Processor:   <ProgramId>ItemProcessor  (BR-001 through BR-NNN)
  Writer:      <ProgramId>ItemWriter
  Config:      <ProgramId>JobConfig
  Files:       6
  Output:      <project_output>/src/main/java/.../batch/
  Quality:     <avg_score>/100
```

## Critical Rules (from CLAUDE.md Section 16)

1. All financial calculations use `BigDecimal`, `RoundingMode.HALF_UP`
2. Constructor injection only (`@RequiredArgsConstructor`) — never `@Autowired` fields
3. Stateful beans must be `@StepScope`
4. Last-record flush must be in `afterStep()` — not in `write()`
5. Account updates: re-fetch from DB before updating (avoid detached entity)
6. Wrap account update in `@Transactional(propagation = REQUIRES_NEW)`
