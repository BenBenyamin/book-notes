#!/bin/bash
# One-time setup: a small Python env for extracting books and building the page.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
uv venv -q --allow-existing --python 3.12 .venv
uv pip install -q --python .venv/bin/python -r requirements.txt
command -v narrate >/dev/null || echo "note: narrator not installed; notes work, audio is skipped"
echo "done"
