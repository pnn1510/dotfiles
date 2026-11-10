#!/usr/bin/env bash
# setup-omp: idempotent OMP prerequisite installer.
# Usage: setup-omp [--check [--json]] [--yes] [--only <id> ...]
# Bare run: check, then prompt per missing/mismatched item. --yes installs all.
# Exit code: number of failed installs (check mode: 0).
set -euo pipefail

# OMP installs CLIs to ~/.local/bin; make checks see them even in minimal PATHs.
export PATH="$HOME/.local/bin:$PATH"
SELF=$(readlink -f "$0" 2>/dev/null || echo "$0")
exec python3 "$(dirname "$SELF")/prereqs.py" "$@"
