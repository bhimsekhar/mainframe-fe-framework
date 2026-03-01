-- ─────────────────────────────────────────────────────────────────────────────
-- Mainframe FE Framework — SQLite State Database Schema
-- Tracks generation progress across all artefacts and projects.
-- Mirrors the RE framework schema pattern (same table conventions).
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fe_projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL UNIQUE,
    display_name    TEXT,
    config_path     TEXT    NOT NULL,
    structure       TEXT,                      -- monolith|domain-clustered|microservices|multi-module|custom
    resolved_at     TEXT,
    created_at      TEXT    DEFAULT (datetime('now')),
    updated_at      TEXT    DEFAULT (datetime('now'))
);

-- ── Discovered artefacts (one row per copybook doc or COBOL batch doc) ────────

CREATE TABLE IF NOT EXISTS fe_artifacts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES fe_projects(id),
    name            TEXT    NOT NULL,          -- e.g. CVACT01Y, CBACT04C
    artifact_type   TEXT    NOT NULL,          -- copybook | cobol_batch | jcl_job
    re_doc_path     TEXT,                      -- path to source RE markdown doc
    target_project  TEXT,                      -- which generated project (from generation_plan)

    -- Derived names (populated by init + analyze phases)
    derived_entity_name TEXT,                  -- e.g. Account
    derived_table_name  TEXT,                  -- e.g. account
    derived_job_name    TEXT,                  -- e.g. interestCalcJob (batch only)
    derived_package     TEXT,                  -- e.g. com.company.app.batch.interest
    composite_key       INTEGER DEFAULT 0,     -- 1 if @EmbeddedId needed

    -- Generation status
    status          TEXT    NOT NULL DEFAULT 'pending',  -- pending|in_progress|complete|failed|skipped
    phase           TEXT,                      -- scaffold|migration|entity|repository|batch_job|service|test|validate
    generated_files TEXT,                      -- JSON array of written file paths
    quality_score   INTEGER,                   -- 0-100 from validate_java.sh

    -- Compilation / test results
    compile_status  TEXT,                      -- null|pass|fail
    test_status     TEXT,                      -- null|pass|fail|skipped
    error_message   TEXT,

    -- Timing
    started_at      TEXT,
    completed_at    TEXT,

    UNIQUE (project_id, name)
);

-- ── Generated projects (output projects from generation_plan) ─────────────────

CREATE TABLE IF NOT EXISTS fe_output_projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES fe_projects(id),
    name            TEXT    NOT NULL,          -- e.g. interest-calc, txn-processing
    output_path     TEXT    NOT NULL,          -- absolute path to generated project
    is_shared_lib   INTEGER DEFAULT 0,         -- 1 if this is the shared library
    programs        TEXT,                      -- JSON array of program names in this project
    private_entities TEXT,                     -- JSON array of copybook names
    shared_entities TEXT,                      -- JSON array from shared library
    scheduler_chain TEXT,                      -- e.g. CLOSEFIL → INTCALC → OPENFIL
    compile_status  TEXT,                      -- null|pass|fail
    test_status     TEXT,                      -- null|pass|fail
    test_count      INTEGER DEFAULT 0,
    test_passed     INTEGER DEFAULT 0,
    created_at      TEXT    DEFAULT (datetime('now'))
);

-- ── Generation run log ────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fe_generation_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES fe_projects(id),
    phase           TEXT    NOT NULL,
    started_at      TEXT    DEFAULT (datetime('now')),
    completed_at    TEXT,
    total           INTEGER DEFAULT 0,
    complete        INTEGER DEFAULT 0,
    failed          INTEGER DEFAULT 0,
    skipped         INTEGER DEFAULT 0
);

-- ── Correlation analysis results ──────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fe_correlations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES fe_projects(id),
    program_a       TEXT    NOT NULL,
    program_b       TEXT    NOT NULL,
    coupling        TEXT    NOT NULL,          -- HIGH|MED|LOW
    reasons         TEXT,                      -- JSON array: ["shared_copybook:CVACT01Y", "jcl_chain:POSTTRAN"]
    cluster         TEXT,                      -- cluster label A, B, C, ...
    created_at      TEXT    DEFAULT (datetime('now'))
);

-- ── Indexes ───────────────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_fe_artifacts_project  ON fe_artifacts(project_id);
CREATE INDEX IF NOT EXISTS idx_fe_artifacts_status   ON fe_artifacts(status);
CREATE INDEX IF NOT EXISTS idx_fe_artifacts_type     ON fe_artifacts(artifact_type);
CREATE INDEX IF NOT EXISTS idx_fe_artifacts_phase    ON fe_artifacts(phase);
CREATE INDEX IF NOT EXISTS idx_fe_correlations_proj  ON fe_correlations(project_id);
