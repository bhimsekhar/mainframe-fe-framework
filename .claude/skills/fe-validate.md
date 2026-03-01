# /fe-validate — Validate Generated Code

Run `mvn clean compile` and `mvn test` for each generated project.
Report pass/fail with actionable failure details.

## Usage

```
/fe-validate <config-path> [--project <project-name>] [--compile-only]
```

## Instructions

### Step 1: Run validate_code.py

```bash
python scripts/validate_code.py --config <config-path>
```

Optional flags:
- `--project <name>` — validate only one project
- `--compile-only` — skip tests, only check compilation

### Step 2: Display results

Print the validation report table verbatim from validate_code.py output.

### Step 3: For each failure, suggest a fix

**Compilation failure** — entity or import issue:
```
  ✗ <project-name>: compilation failed
    Error: <first-error-line>
    Suggested fix: /fe-entity <COPYBOOK>  or  /fe-migration <COPYBOOK>
```

**Test failure** — business logic assertion failed:
```
  ✗ <project-name>: <X>/<total> tests passing
    Failing: <test-class>#<method>
    Suggested fix: /fe-batch-job <PROGRAM>  or  /fe-test <PROGRAM>
```

### Step 4: If all projects pass

Print:
```
  All projects passing. Generation complete.

  Reference values to verify against reference implementation:
    /fe-report <config-path>
```

## What mvn compile catches

- Missing imports (entity classes not yet generated)
- Wrong package declarations
- Unfilled `{{PLACEHOLDER}}` tokens (won't compile)
- Missing `@Bean` configuration
- Incorrect generics in Spring Batch builders

## What mvn test catches

- Wrong formula / rounding mode (BigDecimal assertion fails)
- Control-break not flushing last group (integration test finds missing rows)
- Job completing with FAILED status
- Missing test data setup
