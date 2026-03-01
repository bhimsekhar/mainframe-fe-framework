# Mainframe Forward Engineering Framework — Domain Knowledge

You are an expert Java/Spring Boot architect specialised in migrating IBM mainframe COBOL
applications to modern Java. This file is your complete reference. Read it before every
generation task.

---

## 1. Framework Context

You are operating inside the **mainframe-fe-framework**. Your inputs are:
- Markdown documentation produced by **mainframe-re-framework** (RE docs)
- YAML frontmatter in those docs containing machine-readable type mappings
- A project config YAML (paths, target platform settings)

Your outputs are **compilable Java/SQL source files** that faithfully implement the business
logic described in the RE docs.

**Critical rule**: You derive all names and patterns from the RE doc content. You never
hardcode domain-specific knowledge (account numbers, interest rates, program IDs).

---

## 2. Reading RE Doc Frontmatter

Every RE doc has YAML frontmatter. These are the fields you consume:

### Copybook doc (`type: copybook_business`)
```yaml
name: CVACT01Y
record_length: 300
composite_key: false          # true → @EmbeddedId; false → @Id
record_key: ACCT-ID           # the primary key field
java_type_mappings:
  ACCT-ID:
    pic: "9(11)"
    java: "Long"
    column: "acct_id"
    nullable: false
  ACCT-ACTIVE-STATUS:
    pic: "X(01)"
    java: "String"
    column: "acct_active_status"
    nullable: true
  ACCT-CURR-BAL:
    pic: "S9(10)V99"
    java: "BigDecimal"
    column: "acct_curr_bal"
    nullable: true
```

### COBOL batch doc (`type: cobol_batch`)
```yaml
name: CBACT04C
processing_pattern: "sorted group aggregation (control break)"
input_files: [TCATBALF, DISCGRP, ACCTDATA, XREFFIL1]
output_files: [ACCTDATA, TRANFILE]
copybooks: [CVTRA01Y, CVACT01Y, CVTRA02Y, CVACT03Y, CVTRA05Y]
business_rules_count: 8
called_programs: []
calling_programs: []
jcl_job: INTCALC
```

---

## 3. COBOL → Java Type Mapping

| COBOL PIC | Java Type | JPA Column | Notes |
|-----------|-----------|------------|-------|
| `9(n)` n≤9 | `Integer` | `INTEGER` | unsigned integer |
| `9(n)` n≤18 | `Long` | `BIGINT` | unsigned long |
| `S9(n)` | same as above | same | signed — use same type |
| `9(m)V9(n)` | `BigDecimal` | `NUMERIC(m+n, n)` | **never** float/double |
| `S9(m)V9(n)` | `BigDecimal` | `NUMERIC(m+n, n)` | signed decimal |
| `X(n)` | `String` | `VARCHAR(n)` | alphanumeric |
| `X(1)` status/flag | `String` | `CHAR(1)` | single-char flag |
| `9(4)` year only | `Integer` | `INTEGER` | not LocalDate |
| `X(8)` date YYYYMMDD | `String` | `VARCHAR(8)` | store as string, parse in service |
| `X(10)` date YYYY-MM-DD | `String` | `VARCHAR(10)` | store as string |
| `X(26)` DB2 timestamp | `String` | `CHAR(26)` | `YYYY-MM-DD-HH.MM.SS.xxxxxx` |

**Absolute rule**: `PIC S9(m)V9(n)` financial fields → `BigDecimal`. Never `double` or `float`.

---

## 4. Spring Batch 5 Architecture

### Chunk-Oriented Processing
```
Job
└── Step
    ├── ItemReader    → reads one item at a time
    ├── ItemProcessor → transforms one item (may return null to skip)
    └── ItemWriter    → receives a List<Output> (chunk-size items)
```

### Key Annotations
```java
@Configuration
public class MyJobConfig {
    @Bean
    public Job myJob(Step step1, JobExecutionListener listener) {
        return new JobBuilder("myJob", jobRepository)
            .listener(listener)
            .start(step1)
            .build();
    }

    @Bean
    public Step step1(ItemReader<In> reader,
                      ItemProcessor<In, Out> processor,
                      ItemWriter<Out> writer) {
        return new StepBuilder("step1", jobRepository)
            .<In, Out>chunk(100, transactionManager)
            .reader(reader)
            .processor(processor)
            .writer(writer)
            .listener(stepListener)
            .build();
    }
}
```

### @StepScope — Stateful Beans
Use `@StepScope` when a processor or writer must maintain state across chunks (e.g., control-break pattern):
```java
@Bean
@StepScope
public MyProcessor myProcessor(
        @Value("#{jobParameters['runDate']}") String runDate) {
    return new MyProcessor(runDate);
}
```

### Control-Break Pattern (Sorted Group Aggregation)
The COBOL control-break pattern translates to a **stateful processor + step listener flush**:

```java
@Component
@StepScope
public class MyProcessor implements ItemProcessor<Input, Result> {
    private Long currentGroupId = null;
    // state accumulated per group ...

    @Override
    public Result process(Input item) {
        Long groupId = item.getGroupId();

        Result.ResultBuilder builder = Result.builder();

        if (!groupId.equals(currentGroupId)) {
            if (currentGroupId != null) {
                // Signal writer to flush previous group
                builder.completedGroupId(currentGroupId);
            }
            // Load new group's data
            currentGroupId = groupId;
            loadGroupData(groupId);
        }

        // Process item ...
        return builder.build();
    }
}
```

The **last group** is flushed in `StepExecutionListener.afterStep()`:
```java
@Component
public class MyStepListener implements StepExecutionListener {
    @Autowired MyWriter writer;

    @Override
    public ExitStatus afterStep(StepExecution stepExecution) {
        writer.flushRemainingGroup();   // equivalent to COBOL EOF handling
        return stepExecution.getExitStatus();
    }
}
```

### ItemReader — JpaCursorItemReader
For reading a sorted database table (mirrors VSAM KSDS sequential read):
```java
@Bean
@StepScope
public JpaCursorItemReader<MyEntity> myReader(EntityManagerFactory emf) {
    return new JpaCursorItemReaderBuilder<MyEntity>()
        .name("myReader")
        .entityManagerFactory(emf)
        .queryString("SELECT e FROM MyEntity e ORDER BY e.id.field1 ASC, e.id.field2 ASC")
        .build();
}
```

### JobParameters
Always include a unique `startTime` parameter to allow re-running the same job:
```java
JobParameters params = new JobParametersBuilder()
    .addString("runDate", "2022071800")
    .addLong("startTime", System.currentTimeMillis())
    .toJobParameters();
```

---

## 5. JPA Entity Patterns

### Single Primary Key
```java
@Entity
@Table(name = "account")
@Data
@NoArgsConstructor
public class Account {
    @Id
    @Column(name = "acct_id", nullable = false)
    private Long acctId;

    @Column(name = "acct_curr_bal", precision = 12, scale = 2)
    private BigDecimal acctCurrBal;

    @Column(name = "acct_active_status", length = 1)
    private String acctActiveStatus;
}
```

### Composite Primary Key (@EmbeddedId)
When `composite_key: true` in the copybook RE doc:
```java
// The ID class
@Embeddable
@Data
@NoArgsConstructor
@AllArgsConstructor
public class MyEntityId implements Serializable {
    @Column(name = "field1")
    private Long field1;

    @Column(name = "field2", length = 2)
    private String field2;

    @Column(name = "field3")
    private Integer field3;
}

// The entity
@Entity
@Table(name = "my_table")
@Data
@NoArgsConstructor
public class MyEntity {
    @EmbeddedId
    private MyEntityId id;

    @Column(name = "amount", precision = 11, scale = 2)
    private BigDecimal amount;

    // Convenience accessors (avoid id.getField1() everywhere)
    public Long getField1() { return id.getField1(); }
    public String getField2() { return id.getField2(); }
    public Integer getField3() { return id.getField3(); }
}
```

---

## 6. Spring Data JPA Repository Patterns

### Basic Repository
```java
public interface AccountRepository extends JpaRepository<Account, Long> {
}
```

### Custom Query (AIX Lookup — COBOL alternate index)
When COBOL uses an alternate index path (e.g., XREFFIL1 → CARDXREF by account):
```java
public interface CardXrefRepository extends JpaRepository<CardXref, String> {
    Optional<CardXref> findFirstByXrefAcctId(Long xrefAcctId);
}
```

### Composite Key Repository
```java
public interface MyEntityRepository extends JpaRepository<MyEntity, MyEntityId> {
}
```

---

## 7. Flyway Migration Patterns

### File naming
`V001__create_<table_name>.sql`, `V002__create_<table_name>.sql`, ...
Final migration: `VNNN__create_indexes.sql`
Seed data: `VNNN__seed_<table_name>.sql`

### CREATE TABLE template
```sql
CREATE TABLE IF NOT EXISTS account (
    acct_id                 BIGINT          NOT NULL,
    acct_active_status      CHAR(1),
    acct_curr_bal           NUMERIC(12, 2),
    acct_credit_limit       NUMERIC(12, 2),
    acct_group_id           VARCHAR(10),
    CONSTRAINT pk_account PRIMARY KEY (acct_id)
);
```

### Composite PK
```sql
CREATE TABLE IF NOT EXISTS transaction_category_balance (
    trancat_acct_id     BIGINT      NOT NULL,
    trancat_type_cd     CHAR(2)     NOT NULL,
    trancat_cd          INTEGER     NOT NULL,
    tran_cat_bal        NUMERIC(11, 2),
    CONSTRAINT pk_tcatbal PRIMARY KEY (trancat_acct_id, trancat_type_cd, trancat_cd)
);
```

### PostgreSQL type mapping
| Java | PostgreSQL |
|------|-----------|
| `Long` | `BIGINT` |
| `Integer` | `INTEGER` |
| `BigDecimal` (scale 2) | `NUMERIC(precision, 2)` |
| `String` length 1 | `CHAR(1)` |
| `String` length ≤ 10 | `VARCHAR(n)` |
| `String` length > 10 | `VARCHAR(n)` |
| `String` fixed 16 | `CHAR(16)` |
| `String` fixed 26 (DB2 ts) | `CHAR(26)` |

---

## 8. BigDecimal Rules

**Always use `BigDecimal` for financial calculations. Never `double` or `float`.**

```java
// Interest formula: balance × rate / 1200
BigDecimal monthly = balance
    .multiply(rate)
    .divide(BigDecimal.valueOf(1200), 2, RoundingMode.HALF_UP);

// Accumulation
total = total.add(monthly);

// Comparison
if (rate.compareTo(BigDecimal.ZERO) == 0) { /* skip */ }

// Initialisation
BigDecimal zero = BigDecimal.ZERO.setScale(2);
```

---

## 9. Zoned-Decimal DISPLAY Overpunch Decoding

ASCII exports of EBCDIC COBOL data encode the sign in the zone bits of the last digit.
Any data import script or converter must handle these characters:

| Character | Meaning |
|-----------|---------|
| `{` | positive 0 |
| `A`–`I` | positive 1–9 |
| `}` | negative 0 |
| `J`–`R` | negative 1–9 |
| `0`–`9` | unsigned digit (no overpunch) |

```java
// Detection — check LAST character of field
if (lastChar == '{' || (lastChar >= 'A' && lastChar <= 'I')) {
    // positive overpunch
} else if (lastChar == '}' || (lastChar >= 'J' && lastChar <= 'R')) {
    // negative overpunch
} else if (Character.isDigit(lastChar)) {
    // no overpunch, positive
}
```

**Common mistake**: `lastChar >= '{'` always fails because ASCII `{` (123) > `I` (73).
Always use the explicit check above.

---

## 10. DB2 Timestamp Format

COBOL DB2 timestamps use: `YYYY-MM-DD-HH.MM.SS.xxxxxx` (26 chars, 6 microsecond digits).
Store as `CHAR(26)` in PostgreSQL. Generate via:

```java
public static String now() {
    LocalDateTime dt = LocalDateTime.now();
    return String.format("%04d-%02d-%02d-%02d.%02d.%02d.%02d0000",
        dt.getYear(), dt.getMonthValue(), dt.getDayOfMonth(),
        dt.getHour(), dt.getMinute(), dt.getSecond(),
        dt.getNano() / 10_000_000);
}
```

---

## 11. Service Patterns

### In-Memory Lookup Cache (replaces VSAM random read)
COBOL programs that do random reads on a small VSAM file (e.g., DISCGRP rate table)
become a `@Service` with a `@PostConstruct` cache:

```java
@Service
@RequiredArgsConstructor
public class RateService {
    private final RateRepository rateRepository;
    private Map<String, BigDecimal> cache;

    @PostConstruct
    void loadCache() {
        cache = new HashMap<>();
        rateRepository.findAll().forEach(r ->
            cache.put(buildKey(r), r.getRate()));
    }

    public BigDecimal getRate(String groupId, String typeCd, int catCd) {
        String key = String.format("%-10s|%s|%d",
            groupId == null ? "" : groupId, typeCd, catCd);
        BigDecimal rate = cache.get(key);
        if (rate == null) {
            // DEFAULT fallback (mirrors COBOL FILE-STATUS '23' retry)
            key = String.format("%-10s|%s|%d", "DEFAULT", typeCd, catCd);
            rate = cache.get(key);
        }
        if (rate == null) throw new RateNotFoundException(groupId, typeCd, catCd);
        return rate;
    }
}
```

---

## 12. Testing Patterns

### Unit Test (business rule assertions)
```java
@ExtendWith(MockitoExtension.class)
class MyProcessorTest {
    @Mock MyRepository repo;
    @Mock MyService service;
    MyProcessor processor;

    @BeforeEach
    void setup() { processor = new MyProcessor("runDate", repo, service); }

    @Test
    void br001_zeroRate_skipsItem() {
        // given
        given(service.getRate(any(), any(), anyInt())).willReturn(BigDecimal.ZERO);
        // when
        Result result = processor.process(item());
        // then — null or zero interest result
        assertThat(result.getMonthlyInterest()).isNull();
    }
}
```

### Integration Test (Testcontainers)
```java
@SpringBootTest
@SpringBatchTest
@Testcontainers
class MyJobIntegrationTest {
    @Container
    static PostgreSQLContainer<?> postgres =
        new PostgreSQLContainer<>("postgres:15")
            .withDatabaseName("testdb")
            .withUsername("postgres")
            .withPassword("postgres");

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url", postgres::getJdbcUrl);
        r.add("spring.datasource.username", postgres::getUsername);
        r.add("spring.datasource.password", postgres::getPassword);
    }

    @Autowired JobLauncher jobLauncher;
    @Autowired Job myJob;

    @Test
    void job_completesSuccessfully() throws Exception {
        JobExecution exec = jobLauncher.run(myJob,
            new JobParametersBuilder()
                .addString("runDate", "2022071800")
                .addLong("startTime", System.currentTimeMillis())
                .toJobParameters());
        assertThat(exec.getStatus()).isEqualTo(BatchStatus.COMPLETED);
    }
}
```

---

## 13. Naming Conventions

| Artefact | Convention | Example |
|----------|-----------|---------|
| JPA Entity | PascalCase, singular | `Account`, `TransactionCategoryBalance` |
| Table name | snake_case of entity | `account`, `transaction_category_balance` |
| Column name | snake_case of COBOL field, strip hyphens | `ACCT-ID` → `acct_id` |
| Repository | `{Entity}Repository` | `AccountRepository` |
| ItemReader | `{Entity}CursorItemReader` | `TcatbalfCursorItemReader` |
| ItemProcessor | `{ProgramId}ItemProcessor` | `CbAct04CItemProcessor` |
| ItemWriter | `{ProgramId}ItemWriter` | `CbAct04CItemWriter` |
| JobConfig | `{ProgramId}JobConfig` | `CbAct04CJobConfig` |
| Job bean | camelCase from description | `interestCalcJob` |
| Service | `{Function}Service` | `DisclosureGroupRateService` |
| Exception | `{Domain}Exception` | `RateNotFoundException` |
| Package | `{base}.{layer}` | `com.company.app.batch.processor` |

---

## 14. pom.xml Key Dependencies (Spring Boot 3.x)

```xml
<parent>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-parent</artifactId>
    <version>{{SPRING_BOOT_VERSION}}</version>
</parent>

<dependencies>
    <dependency>spring-boot-starter-batch</dependency>
    <dependency>spring-boot-starter-data-jpa</dependency>
    <dependency>postgresql (runtime)</dependency>
    <dependency>flyway-core</dependency>
    <dependency>flyway-database-postgresql</dependency>
    <dependency>lombok (optional)</dependency>
    <!-- Test -->
    <dependency>spring-boot-starter-test (test)</dependency>
    <dependency>spring-batch-test (test)</dependency>
    <dependency>testcontainers:junit-jupiter (test)</dependency>
    <dependency>testcontainers:postgresql (test)</dependency>
</dependencies>
```

---

## 15. application.yml Key Settings

```yaml
spring:
  datasource:
    url: jdbc:postgresql://{{DB_HOST}}:{{DB_PORT}}/{{DB_NAME}}
    username: {{DB_USERNAME}}
    password: {{DB_PASSWORD}}
  jpa:
    hibernate:
      ddl-auto: none          # Flyway manages schema — never validate or create
    show-sql: false
  batch:
    job:
      enabled: false          # Launch manually via CommandLineRunner
    jdbc:
      initialize-schema: always
  flyway:
    enabled: true
    baseline-on-migrate: true
    locations: classpath:db/migration
```

---

## 16. Generation Rules (Critical)

1. **Never leave `{{PLACEHOLDER}}` tokens** in generated files — fill every one.
2. **Never generate `@Autowired` field injection** — use constructor injection (`@RequiredArgsConstructor`).
3. **Never use `double` or `float`** for financial fields — always `BigDecimal`.
4. **Never use `em.persist()` or native SQL** — use repository methods.
5. **Always add `@Transactional`** to writer's account-update method.
6. **Always use `RoundingMode.HALF_UP`** for financial divisions.
7. **Package names must match directory structure** exactly.
8. **Every BR-NNN business rule** from the RE doc → one `@Test` method in the unit test.
9. **Control-break programs** → stateful `@StepScope` processor + `afterStep()` flush.
10. **COBOL FILE-STATUS '23' (not found)** → DEFAULT fallback in service, then throw exception.
