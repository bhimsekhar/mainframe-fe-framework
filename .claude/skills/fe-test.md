# /fe-test — Generate Unit and Integration Tests

Generate unit tests (one per BR-NNN business rule) and a Testcontainers
integration test for one batch program.

## Usage

```
/fe-test <PROGRAM_NAME> [--project <config-path>]
```

## Instructions

### Step 1: Read the RE doc

Find the RE doc for `<PROGRAM_NAME>`. Read the full document.

Extract all business rules:
```
BR-001: <technology-neutral business statement>
BR-002: ...
```

For each rule, note:
- The rule type (validation / calculation / routing / constraint)
- The COBOL reference (paragraph + line)
- The expected Java behaviour

### Step 2: Generate the Processor unit test

Use `unit_test.java.tmpl`. Fill:
- `{{CLASS_UNDER_TEST}}` = `<ProgramId>ItemProcessor`
- `{{MOCK_FIELDS}}` = one `@Mock` per dependency (repositories + services)
- `{{CONSTRUCTOR_ARGS}}` = all processor constructor args
- `{{TEST_METHODS_BLOCK}}` = one `@Test` per business rule

**Test method naming:** `brNNN_<shortDescription>()` e.g.:
- `br001_zeroRate_skipsItem()`
- `br002_negativeBalance_usesAbsoluteValue()`
- `br003_controlBreak_signalsWriter()`

**Test structure (given/when/then):**
```java
@Test
void br001_zeroRate_skipsItem() {
    // given — BR-001: if rate = 0, no interest charged
    given(rateService.getRate(any(), any(), anyInt()))
        .willReturn(BigDecimal.ZERO);
    // when
    Result result = subject.process(item());
    // then
    assertThat(result.getAmount()).isNull();
    assertThat(result.getOutputRecord()).isNull();
}
```

For calculation rules, verify the exact formula:
```java
@Test
void br003_interestFormula_halfUpRounding() {
    // given
    given(rateService.getRate(any(), any(), anyInt()))
        .willReturn(new BigDecimal("15.00"));
    // when
    Result result = subject.process(itemWithBalance("194.00"));
    // then — 194.00 * 15.00 / 1200 = 2.425 → rounds to 2.43 (HALF_UP)
    assertThat(result.getAmount()).isEqualByComparingTo("2.43");
}
```

### Step 3: Generate integration test

Use `integration_test.java.tmpl`. Fill:
- `{{JOB_BEAN_NAME}}` = Spring Batch job bean name
- `{{TEST_CONSTANTS}}` = test account IDs, group IDs, etc.
- `{{CLEAR_TABLES_BLOCK}}` = `repo.deleteAll()` in reverse dependency order
- `{{INSERT_TEST_DATA_BLOCK}}` = minimum viable test data (2 groups, edge cases)
- `{{SCENARIO_TEST_METHODS}}` = 3 tests minimum:
  1. `job_completesSuccessfully()` — asserts `BatchStatus.COMPLETED`
  2. `job_<mainBehavior>_correctly()` — asserts output values
  3. `job_<edgeCase>_handled()` — asserts zero-rate / missing data / etc.

Test data should exercise:
- At least 2 control-break groups
- At least one zero-rate/skip case
- The DEFAULT fallback (if applicable)
- Expected output record count

### Step 4: Generate Service unit tests (if services exist)

For each service: one test class with:
- Normal lookup success
- DEFAULT fallback (if applicable)
- `NotFoundException` when DEFAULT also missing
- Cache content verification

### Step 5: Write files

Unit tests:
- `<project_output>/src/test/java/<package>/<component>/<ClassName>Test.java`

Integration test:
- `<project_output>/src/test/java/<package>/<ProgramName>IntegrationTest.java`

### Step 6: Report

```
✓ TESTS: <PROGRAM_NAME>
  Unit tests:        <N> (@Test methods across <M> classes)
  Integration tests: <K> (@Test methods)
  Business rules covered: <X>/<total>
  Output: <path>
```

## Quality Rules

- At least one test per BR-NNN rule
- Integration test must use Testcontainers (never H2 unless explicitly configured)
- All financial assertions use `isEqualByComparingTo()` (not `isEqualTo()` — scale)
- No `Thread.sleep()` in tests
- No hardcoded DB credentials — use `@DynamicPropertySource`
