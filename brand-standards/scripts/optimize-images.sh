#!/bin/bash
# Fetch (or read) + optimise imagery to WebP inside imagery.technical limits.
#
# Manifest rows (whitespace-separated; '#' comments ok):
#     <outname> <url-or-local-path> <max_long_edge_px> [budget_kb]
#   hero  https://images.pexels.com/photos/123/x.jpeg  1920  220
#   card  ./shoot/IMG_0042.jpg                           1000  120
#
# Usage:  optimize-images.sh manifest.txt     OR   cat manifest.txt | optimize-images.sh
# Env:    OUTDIR (default assets/img)  WEBP_Q (start quality, default 82)  MIN_Q (default 60)
#
# Rules enforced:
#   - never upscales: sources smaller than max_long_edge keep their size (and are flagged)
#   - weight budget: quality steps down by 6 until the file fits budget_kb or MIN_Q is hit;
#     a file still over budget is reported as FAIL
#   - one bad row (download/convert error) is reported and the batch continues;
#     exit status is 1 if any row failed
set -u
OUTDIR="${OUTDIR:-assets/img}"
Q0="${WEBP_Q:-82}"
MINQ="${MIN_Q:-60}"
mkdir -p "$OUTDIR"

command -v cwebp >/dev/null || { echo "ERROR: cwebp not found (brew install webp)" >&2; exit 2; }
dims() {  # prints "w h" using sips (macOS) or ImageMagick identify
  if command -v sips >/dev/null; then
    sips -g pixelWidth -g pixelHeight "$1" 2>/dev/null | awk '/pixelWidth/{w=$2}/pixelHeight/{h=$2}END{print w, h}'
  elif command -v identify >/dev/null; then
    identify -format '%w %h' "$1[0]" 2>/dev/null
  fi
}

src="${1:-/dev/stdin}"
fails=0; total=0
report=""
while read -r name loc edge budget _rest; do
  [ -z "${name:-}" ] && continue
  case "$name" in \#*) continue ;; esac
  total=$((total+1))
  edge="${edge:-1600}"; budget="${budget:-0}"
  tmpd="$(mktemp -d)"; tmp="$tmpd/src"
  if [ -f "$loc" ]; then
    cp "$loc" "$tmp"
  elif ! [[ "$loc" =~ ^https?:// ]]; then
    echo "FAIL $name: local file not found ($loc)" >&2; fails=$((fails+1)); rm -rf "$tmpd"; continue
  elif ! curl -fsSL --max-time 60 "$loc" -o "$tmp"; then
    echo "FAIL $name: download failed ($loc)" >&2; fails=$((fails+1)); rm -rf "$tmpd"; continue
  fi
  read -r w h < <(dims "$tmp")
  if [ -z "${w:-}" ] || [ -z "${h:-}" ]; then
    echo "FAIL $name: not a readable image" >&2; fails=$((fails+1)); rm -rf "$tmpd"; continue
  fi
  long=$(( w > h ? w : h ))
  resize=()
  note=""
  if [ "$long" -gt "$edge" ]; then
    if [ "$h" -gt "$w" ]; then resize=(-resize 0 "$edge"); else resize=(-resize "$edge" 0); fi
  else
    note=" (source ${w}x${h} below ${edge}px: kept, not upscaled)"
  fi
  out="$OUTDIR/$name.webp"; q="$Q0"; ok=0
  while :; do
    if ! cwebp -quiet -metadata none -q "$q" "${resize[@]}" "$tmp" -o "$out" 2>"$tmpd/err"; then
      echo "FAIL $name: cwebp error $(head -c 200 "$tmpd/err")" >&2; ok=2; break
    fi
    kb=$(( ($(wc -c < "$out") + 1023) / 1024 ))
    if [ "$budget" -eq 0 ] || [ "$kb" -le "$budget" ]; then ok=1; break; fi
    [ "$q" -le "$MINQ" ] && break
    q=$(( q - 6 )); [ "$q" -lt "$MINQ" ] && q="$MINQ"
  done
  if [ "$ok" -eq 2 ]; then fails=$((fails+1)); rm -rf "$tmpd"; continue; fi
  if [ "$ok" -eq 1 ]; then
    btxt=""; [ "$budget" -gt 0 ] && btxt=" (budget ${budget}KB)"
    report+="OK   $name.webp ${kb}KB q$q$btxt$note"$'\n'
  else
    report+="FAIL $name.webp ${kb}KB at q$MINQ still over ${budget}KB budget; crop tighter or pick another image"$'\n'
    fails=$((fails+1))
  fi
  rm -rf "$tmpd"
done < "$src"

printf "\n%s" "$report"
echo "$((total-fails))/$total ok -> $OUTDIR"
[ "$fails" -eq 0 ]
