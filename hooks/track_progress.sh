#!/usr/bin/env bash
# track_progress.sh — Mainframe FE Framework Progress Tracker
#
# Called by Claude Code PostToolUse hook after every Write tool call.
# Updates the SQLite database when a generated Java/SQL file is written.
#
# Input: $1 = CLAUDE_TOOL_RESPONSE_PATH (JSON file with write result)

set -euo pipefail

TOOL_RESPONSE="${1:-}"
if [ -z "$TOOL_RESPONSE" ]; then
    exit 0
fi

# Extract file path
FILE_PATH=""
if command -v python3 &>/dev/null; then
    FILE_PATH=$(python3 -c "
import json, sys
try:
    with open(sys.argv[1]) as f:
        data = json.load(f)
    if isinstance(data, dict):
        print(data.get('file_path', data.get('path', '')))
except Exception:
    pass
" "$TOOL_RESPONSE" 2>/dev/null || true)
fi

if [ -z "$FILE_PATH" ] || [ ! -f "$FILE_PATH" ]; then
    exit 0
fi

# Only track .java and .sql files
EXT="${FILE_PATH##*.}"
if [[ "$EXT" != "java" ]] && [[ "$EXT" != "sql" ]]; then
    exit 0
fi

# Find the SQLite DB (look for db/*.sqlite in FE_ROOT)
FE_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DB_FILE=$(ls "$FE_ROOT/db/"*.sqlite 2>/dev/null | head -1 || true)

if [ -z "$DB_FILE" ] || [ ! -f "$DB_FILE" ]; then
    exit 0   # No DB yet — init hasn't run
fi

# Log the file write to SQLite (append to generated_files JSON array)
python3 -c "
import sqlite3, json, sys

db_path   = sys.argv[1]
file_path = sys.argv[2]

conn = sqlite3.connect(db_path)
try:
    # Find which artifact this file belongs to based on class/file name
    filename = file_path.split('/')[-1].replace('.java','').replace('.sql','')

    # Try to match by derived entity name or job name
    row = conn.execute('''
        SELECT id, generated_files FROM fe_artifacts
        WHERE derived_entity_name=? OR derived_job_name=?
        ORDER BY id LIMIT 1
    ''', (filename, filename)).fetchone()

    if row:
        art_id, existing = row
        files_list = json.loads(existing) if existing else []
        if file_path not in files_list:
            files_list.append(file_path)
        conn.execute(
            'UPDATE fe_artifacts SET generated_files=? WHERE id=?',
            (json.dumps(files_list), art_id))
        conn.commit()
finally:
    conn.close()
" "$DB_FILE" "$FILE_PATH" 2>/dev/null || true

exit 0
