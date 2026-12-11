#!/bin/sh
# Regenerates the Markdown reference pages in schemas/reference/ from the schemas.
# Usage: schemas/generate-reference.sh [--optional]
#   --optional  warn and exit successfully when the generator is not installed (used by the pre-commit hook)

# Stop at the first failing command or unset variable.
set -eu

# Work from the schemas folder, wherever the script is called from.
cd "$(dirname "$0")"

# Use the generator on PATH, else the one in the repository's Python venv.
if command -v generate-schema-doc >/dev/null 2>&1; then
  generator=generate-schema-doc
elif [ -x ../.ai/orchestrator-venv/bin/generate-schema-doc ]; then
  generator=../.ai/orchestrator-venv/bin/generate-schema-doc
else
  # Without the generator, explain how to install it.
  echo "generate-schema-doc not found: python3 -m venv .ai/orchestrator-venv && .ai/orchestrator-venv/bin/pip install -r schemas/requirements.txt" >&2
  # With --optional, leave the pages as they are and let the caller continue.
  if [ "${1:-}" = "--optional" ]; then
    echo "Schema reference pages not regenerated." >&2
    exit 0
  fi
  exit 1
fi

# Start from an empty folder, so pages of removed schemas disappear.
rm -rf reference

# Render each schema, top level and desktop/, into the same relative path under reference/.
for schema in *.schema.json desktop/*.schema.json; do
  # Create the page's folder; the generator does not.
  mkdir -p "reference/$(dirname "$schema")"
  # Nested collapsible layout, no index, and no generation time, so unchanged schemas give unchanged pages.
  "$generator" \
    --config template_name=md_nested \
    --config show_toc=false \
    --config footer_show_time=false \
    "$schema" "reference/$(dirname "$schema")/" >/dev/null
done

# Write link targets as id attributes, which Markdown previews follow, instead of name.
# The .bak suffix keeps the in-place edit portable between GNU and BSD sed.
find reference -name '*.md' -exec sed -i.bak 's/<a name="/<a id="/g' {} +
# Remove sed's backup copies.
find reference -name '*.md.bak' -exec rm {} +
