#!/usr/bin/env bash
# validate_java.sh — Mainframe FE Framework Quality Gate Hook
#
# Called by Claude Code PostToolUse hook after every Write tool call.
# Checks if the written file is a generated Java or SQL file and
# validates it for quality. Prints warnings but does NOT block (exit 0 always).
#
# Input: $1 = CLAUDE_TOOL_RESPONSE_PATH (JSON file with write result)

set -euo pipefail

TOOL_RESPONSE="${1:-}"
if [ -z "$TOOL_RESPONSE" ]; then
    exit 0
fi

# Extract the file path from Write tool response JSON
FILE_PATH=""
if command -v python3 &>/dev/null; then
    FILE_PATH=$(python3 -c "
import json, sys
try:
    with open(sys.argv[1]) as f:
        data = json.load(f)
    # Handle both direct path and nested result
    if isinstance(data, dict):
        print(data.get('file_path', data.get('path', '')))
except Exception:
    pass
" "$TOOL_RESPONSE" 2>/dev/null || true)
fi

if [ -z "$FILE_PATH" ] || [ ! -f "$FILE_PATH" ]; then
    exit 0
fi

# Only validate .java and .sql files in generated project directories
if [[ "$FILE_PATH" != *"/src/main/java/"* ]] && \
   [[ "$FILE_PATH" != *"/src/test/java/"* ]] && \
   [[ "$FILE_PATH" != *"/db/migration/"* ]]; then
    exit 0
fi

EXT="${FILE_PATH##*.}"
if [[ "$EXT" != "java" ]] && [[ "$EXT" != "sql" ]]; then
    exit 0
fi

# ── Quality checks ──────────────────────────────────────────────────────────

WARNINGS=0
SCORE=100
FILENAME=$(basename "$FILE_PATH")

warn() {
    echo "  ⚠  FE-QUALITY: $1 — $FILENAME" >&2
    WARNINGS=$((WARNINGS + 1))
    SCORE=$((SCORE - $2))
}

CONTENT=$(cat "$FILE_PATH" 2>/dev/null)

if [[ "$EXT" == "java" ]]; then

    # Check: no remaining placeholders
    PLACEHOLDER_COUNT=$(echo "$CONTENT" | grep -c "{{[A-Z_]*}}" 2>/dev/null || true)
    if [ "$PLACEHOLDER_COUNT" -gt 0 ]; then
        warn "Contains $PLACEHOLDER_COUNT unfilled {{PLACEHOLDER}} tokens" 25
    fi

    # Check: has package declaration
    if ! echo "$CONTENT" | grep -q "^package "; then
        warn "Missing package declaration" 20
    fi

    # Check: required annotation for entity files
    if echo "$FILE_PATH" | grep -q "/domain/"; then
        if ! echo "$CONTENT" | grep -q "@Entity\|@Embeddable"; then
            warn "Domain class missing @Entity or @Embeddable annotation" 15
        fi
    fi

    # Check: required annotation for batch processor/writer/reader
    if echo "$FILE_PATH" | grep -q "/batch/"; then
        if ! echo "$CONTENT" | grep -q "@Component\|@Configuration\|@Bean"; then
            warn "Batch class missing @Component or @Configuration" 15
        fi
    fi

    # Check: no field injection (must use constructor injection)
    if echo "$CONTENT" | grep -q "@Autowired" && ! echo "$CONTENT" | grep -q "constructor"; then
        warn "Uses @Autowired field injection — use constructor injection instead" 10
    fi

    # Check: no double/float for financial fields (heuristic: BigDecimal import expected)
    if echo "$CONTENT" | grep -q "double\|float" && echo "$CONTENT" | grep -qi "bal\|amount\|rate\|interest"; then
        warn "Possible double/float used for financial field — use BigDecimal" 20
    fi

    # Check: reasonable file length
    LINE_COUNT=$(echo "$CONTENT" | wc -l)
    if [ "$LINE_COUNT" -lt 10 ]; then
        warn "File is very short ($LINE_COUNT lines) — likely incomplete" 15
    fi

    # Check: EmbeddedId implements Serializable
    if echo "$FILE_PATH" | grep -q "Id\.java$"; then
        if echo "$CONTENT" | grep -q "@Embeddable"; then
            if ! echo "$CONTENT" | grep -q "Serializable"; then
                warn "Embeddable key class should implement Serializable" 10
            fi
        fi
    fi

elif [[ "$EXT" == "sql" ]]; then

    # Check: no remaining placeholders
    PLACEHOLDER_COUNT=$(echo "$CONTENT" | grep -c "{{[A-Z_]*}}" 2>/dev/null || true)
    if [ "$PLACEHOLDER_COUNT" -gt 0 ]; then
        warn "SQL file contains $PLACEHOLDER_COUNT unfilled {{PLACEHOLDER}} tokens" 25
    fi

    # Check: has CREATE TABLE
    if ! echo "$CONTENT" | grep -qi "CREATE TABLE"; then
        warn "Migration SQL missing CREATE TABLE statement" 20
    fi

    # Check: has PRIMARY KEY constraint
    if ! echo "$CONTENT" | grep -qi "PRIMARY KEY"; then
        warn "Migration SQL missing PRIMARY KEY constraint" 15
    fi

fi

# ── Report ──────────────────────────────────────────────────────────────────

if [ "$SCORE" -lt 0 ]; then SCORE=0; fi

if [ "$WARNINGS" -gt 0 ]; then
    echo "  📋 FE quality: $WARNINGS warning(s), score ~$SCORE/100 — $FILENAME" >&2
else
    echo "  ✓  FE quality: PASSED ($SCORE/100) — $FILENAME" >&2
fi

# Always exit 0 — warn but never block
exit 0
