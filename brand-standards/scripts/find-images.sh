#!/bin/bash
# Search Pexels for stock candidates (imagery.source_priority rank 3: only after owned
# photography and GPT Image 2 have been considered).
# Usage: find-images.sh "query" [count] [orientation]
#
# Key: PEXELS_API_KEY from the environment, else the current project's ./.env.
# It never reads home-directory credential stores; if the key is missing it stops and
# says so. Prefer the `pexels` / `unsplash` skills, which load keys account-aware.
set -euo pipefail
QUERY="${1:?usage: find-images.sh \"query\" [count] [orientation]}"
COUNT="${2:-6}"
ORIENT="${3:-landscape}"

if [ -z "${PEXELS_API_KEY:-}" ] && [ -f ./.env ]; then
  PEXELS_API_KEY=$(grep -E '^PEXELS_API_KEY=' ./.env | head -1 | cut -d'=' -f2- | tr -d '"'"'"'')
fi
if [ -z "${PEXELS_API_KEY:-}" ]; then
  echo "PEXELS_API_KEY not set (checked environment and ./.env). Use the pexels skill or export the key." >&2
  exit 1
fi

Q=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$QUERY")
curl -fsS -H "Authorization: $PEXELS_API_KEY" \
  "https://api.pexels.com/v1/search?query=$Q&per_page=$COUNT&orientation=$ORIENT" \
| python3 -c '
import json,sys
d=json.load(sys.stdin)
for p in d.get("photos",[]):
    print(f"ID {p[\"id\"]}  by {p[\"photographer\"]}  {p[\"width\"]}x{p[\"height\"]}  avg {p.get(\"avg_color\",\"\")}")
    print(f"   alt:  {p.get(\"alt\",\"\")[:80]}")
    print(f"   card: {p[\"src\"][\"large\"]}")
    print(f"   hero: {p[\"src\"][\"original\"]}?auto=compress&cs=tinysrgb&w=1920")
'
