#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "${DIR}/.." && pwd)"
URLS_FILE="${ROOT_DIR}/provenance/source-urls.txt"
CONVERTER="${DIR}/convert_to_md.py"

if [[ ! -f "$URLS_FILE" ]]; then
  echo "Error: ${URLS_FILE} not found"
  exit 1
fi

if [[ ! -f "$CONVERTER" ]]; then
  echo "Error: ${CONVERTER} not found"
  exit 1
fi

# Derive a unique .md filename from a URL.
derive_filename() {
  local url="$1"
  # Strip trailing slash and fragment
  url="${url%%#*}"
  url="${url%/}"

  local base
  base="$(basename "$url")"

  # ── .md.txt URLs (already markdown, served as plain text) ──────────────────
  local raw="${base%.txt}"
  if [[ "$raw" == *.md ]]; then
    [[ "$raw" == "style.md" ]] && echo "index.md" && return
    echo "$raw"
    return
  fi

  # ── HTML / XML / bare-path URLs → strip ext, lowercase, add .md ────────────
  raw="${raw%.html}"
  raw="${raw%.xml}"
  raw="$(echo "$raw" | tr '[:upper:]' '[:lower:]')"

  # Disambiguate generic names using parent path context or domain
  case "$url" in
    *developer.android.com/kotlin/*)   raw="kotlin-${raw}" ;;
    *doc.rust-lang.org/*)              raw="rust-${raw}" ;;
    *styleguide/docguide/*) raw="docguide-${raw}" ;;
  esac

  echo "${raw}.md"
}

current_section=""

while IFS= read -r line || [[ -n "$line" ]]; do
  # Strip trailing whitespace / carriage returns
  line="$(echo "$line" | sed 's/[[:space:]]*$//')"
  [[ -z "$line" ]] && continue

  if [[ "$line" == http* ]]; then
    if [[ -z "$current_section" ]]; then
      echo "Warning: URL before any section heading — skipping: $line"
      continue
    fi

    section_dir="${ROOT_DIR}/${current_section}"
    mkdir -p "$section_dir"

    filename="$(derive_filename "$line")"
    out="${section_dir}/${filename}"

    if [[ -f "$out" ]]; then
      echo "Skipping ${current_section}/${filename} (already exists)"
    else
      echo "Downloading ${current_section}/${filename} ..."
      if python3 "$CONVERTER" "$line" > "$out"; then
        echo "  OK: ${current_section}/${filename}"
      else
        echo "  FAILED: $line"
        rm -f "$out"
      fi
    fi
  else
    # Section heading line → slugify into directory name
    current_section="$(echo "$line" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9]/-/g' | sed 's/-\+/-/g' | sed 's/^-//;s/-$//')"
    echo ""
    echo "==> Section: $line  →  ${current_section}/"
  fi

done < "$URLS_FILE"

echo ""
echo "Done."
