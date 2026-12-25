#!/bin/sh
# Rebuilds app/static/tailwind.css from the class names in the templates, app.js and Python files.
# Run it after adding or changing Tailwind classes, then commit the CSS (the server doesn't have Node).
# Needs Node.js. Pass a path to write somewhere else (the tests use this to check the CSS is up to date).
set -eu
cd "$(dirname "$0")/.."
npx --yes tailwindcss@3.4.17 --config tailwind.config.js --input tailwind.input.css \
  --output "${1:-app/static/tailwind.css}" --minify
