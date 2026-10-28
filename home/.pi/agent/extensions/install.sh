#!/usr/bin/env bash
# Install npm dependencies for every extension in this folder.
# An "extension" is any immediate subdirectory containing a package.json.

set -u

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
failed=()
installed=()

for pkg in "$root"/*/package.json; do
  [ -e "$pkg" ] || continue
  dir="$(dirname "$pkg")"
  name="$(basename "$dir")"
  echo ">> Installing ${name}"
  if (cd "$dir" && npm install); then
    installed+=("$name")
  else
    failed+=("$name")
  fi
done

echo
echo "Installed: ${installed[*]:-none}"
if [ ${#failed[@]} -gt 0 ]; then
  echo "Failed:    ${failed[*]}" >&2
  exit 1
fi
echo "All extensions installed."
