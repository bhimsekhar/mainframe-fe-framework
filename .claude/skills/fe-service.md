# /fe-service — Generate Service Classes from a COBOL Program RE Doc

Generate Spring service classes that implement lookup/helper logic originally
performed by COBOL working-storage tables or VSAM random reads.

## Usage

```
/fe-service <PROGRAM_NAME> [--project <config-path>]
```

## Instructions

### Step 1: Read the RE doc

Find the RE doc for `<PROGRAM_NAME>`. Read the full document.

Look for these indicators that a service is needed:
- **Random VSAM reads** in the Input Files table (access mode = RANDOM or DYNAMIC)
- **Working-storage lookup tables** (OCCURS arrays used for code lookups)
- **CALL statements** to utility subprograms (date calculation, code lookup)
- **Helper paragraphs** that are PERFORMED from multiple places

### Step 2: For each service identified

**Pattern A: Random VSAM file read → In-memory cache service**

Example: DISCGRP → `DisclosureGroupRateService`

Generate using `service.java.tmpl`:
- `{{SERVICE_CLASS_NAME}}` — derived from the file/function name
- `{{CACHE_ENTITY}}` — the entity for the VSAM file
- `{{VSAM_FILE}}` — DD name of the VSAM file
- `{{COPYBOOK_NAME}}` — copybook for that file
- `{{LOOKUP_METHOD_NAME}}` — e.g., `getRate`, `getCode`, `getLimit`
- `{{LOOKUP_PARAMS}}` — the key field parameters
- `{{KEY_BUILD_EXPRESSION}}` — how to build the cache key string
- `{{DEFAULT_KEY_EXPRESSION}}` — DEFAULT fallback key (mirrors FILE-STATUS '23' retry)
- `{{NOT_FOUND_EXCEPTION}}` — the exception to throw if DEFAULT also not found
- `{{VALUE_EXPRESSION}}` — what value to extract from each row

**Pattern B: Online mode flag → OnlineModeService**

If the program checks whether CICS is active (batch window check):
```java
@Service
public class OnlineModeService {
    public boolean isBatchWindowOpen() {
        return true;  // Configurable; in mainframe: check CICS file status
    }
}
```

**Pattern C: Date/timestamp utility → helper class**

If the program calls date utilities:
Generate a `Db2TimestampParser` or `DateUtils` class with `now()` returning
`YYYY-MM-DD-HH.MM.SS.xx0000` (26-char DB2 format).

### Step 3: Generate exceptions

For each service, generate the corresponding exception using `exception.java.tmpl`:
- `{{EXCEPTION_CLASS_NAME}}` — e.g., `RateNotFoundException`
- `{{RESOURCE_NAME}}` — what was not found
- `{{ERROR_MESSAGE_FORMAT}}` — informative message with key values

### Step 4: Write files

Write service + exception classes to:
- `<project_output>/src/main/java/<package>/service/<ServiceName>.java`
- `<project_output>/src/main/java/<package>/exception/<ExceptionName>.java`

### Step 5: Report

```
✓ SERVICE: <PROGRAM_NAME>
  Services generated:   <list>
  Exceptions generated: <list>
  Output: <path>
```
