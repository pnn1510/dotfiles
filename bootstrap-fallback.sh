#!/usr/bin/env bash
# Fallback bootstrap: Homebrew + GNU Stow instead of Nix (Lix + nix-darwin).
#
# Use this only when ./bootstrap.sh cannot run because the Mac's MDM setup
# blocks the Lix installer (e.g. it is not allowed to create /nix or load the
# nix daemon LaunchDaemon). Everything else assumes a stock macOS + Homebrew
# machine. Idempotent: safe to re-run any time.
#
# The $HOME this produces mirrors home.nix as closely as Homebrew allows:
#   - the same config files land in the same places, so both bootstraps
#     converge on an identical dotfiles layout
#   - zsh/oh-my-zsh, starship, tmux plugins, and GUI apps are managed the
#     classic (non-Nix) way, since home-manager is not in play
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

msg() { printf '==> %s\n' "$*"; }
sub() { printf '    %s\n' "$*"; }
die() { printf 'bootstrap-fallback: %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# Step 0: Homebrew itself, plus stow for the link step.
# ---------------------------------------------------------------------------
msg "Step 0: Homebrew + stow"

if ! command -v brew >/dev/null 2>&1; then
  sub "installing Homebrew (non-interactive)"
  NONINTERACTIVE=1 /bin/bash -c \
    "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  # installer deliberately does not modify the shell config; do it ourselves
  if [[ ! -x /opt/homebrew/bin/brew ]]; then
    die "Homebrew installed itself outside /opt/homebrew; add it to PATH and re-run."
  fi
  eval "$(/opt/homebrew/bin/brew shellenv)"
else
  sub "brew already installed, skipping"
fi

brew install stow

# ---------------------------------------------------------------------------
# Step 1: packages from Homebrew.
# Mirrors the union of home.nix home.packages and configuration.nix
# homebrew.brews/casks. Nix-only linters (alejandra, statix) are dropped: they
# have no Homebrew equivalent and are not useful without Nix anyway.
# ---------------------------------------------------------------------------
msg "Step 1: Homebrew packages"
sub "this is the slow part: downloading and linking binaries"

FORMULAS=(
  # cli i use constantly (home.nix home.packages)
  ripgrep fd fzf jq lazygit neovim gh uv tmux peco hurl
  # shell / prompt
  starship zsh-completions
  # languages & toolchains
  go gopls golangci-lint rust-analyzer yaml-language-server openjdk@21 rust
  # containers (colima provides the docker VM)
  colima docker docker-compose lazydocker lima-additional-guestagents
  # extra tooling nixpkgs provided
  bun cmake graphviz npm yarn yq gradle mermaid-cli rtk openspec herdr
)
brew install "${FORMULAS[@]}"

msg "Step 1b: Homebrew casks (GUI apps and fonts)"
CASKS=(
  # ghostty config sets "font-family = Hack Nerd Font"
  font-hack-nerd-font
  font-meslo-lg-nerd-font
  font-fira-code-nerd-font
  font-droid-sans-mono-nerd-font
  ghostty neovide dbeaver-community obsidian betterdisplay
)
brew install --cask "${CASKS[@]}"

msg "Step 1c: tapped packages (failures don't abort the script)"
brew install --cask nikitabobko/tap/aerospace || sub "aerospace cask failed; install manually if you use it"
brew install --cask claude-code || sub "claude-code cask failed; see https://code.claude.com/docs/quickstart"
if brew tap databricks/tap >/dev/null; then
  brew install databricks/tap/databricks \
    || sub "databricks-cli failed; see https://docs.databricks.com/dev-tools/cli/install"
else
  sub "databricks tap failed; see https://docs.databricks.com/dev-tools/cli/install"
fi
if brew tap anomalyco/tap >/dev/null; then
  brew install anomalyco/tap/opencode \
    || sub "opencode failed; see its tap on GitHub"
else
  sub "anomalyco tap failed; see its tap on GitHub"
fi

# ---------------------------------------------------------------------------
# Step 2: symlink this repo to ~/.dotfiles.
# Same contract as bootstrap.sh Step 2: home.nix (and this script's manual
# links) resolve repo paths through ~/.dotfiles, so it must exist.
# ---------------------------------------------------------------------------
msg "Step 2: symlink this repo to ~/.dotfiles"
if [[ -L ~/.dotfiles && "$(readlink ~/.dotfiles)" == "$DIR" ]]; then
  sub "already points here, skipping"
elif [[ -e "$HOME/.dotfiles" && ! -L "$HOME/.dotfiles" ]]; then
  die "$HOME/.dotfiles exists and is not a symlink to $DIR. Fix manually and re-run."
else
  ln -sfn "$DIR" ~/.dotfiles
  sub "linked"
fi

# ---------------------------------------------------------------------------
# Step 3: link the repo's home/ tree into $HOME, mirroring home.nix.
#
# Whole-directory links for pure-config dirs; per-file links inside dirs where
# apps also write runtime state (opencode/herdr keep plugins, node_modules and
# logs in ~/.config/<app>; .omp and .pi are runtime-heavy). This mirrors
# home.nix's mkOutOfStoreSymlink entries one-for-one.
#
# GNU Stow target = $HOME, package root = the repo's home/ dir.
# --restow makes re-runs prune stale links from removed repo files.
# --no-folding is important: it forces per-entry symlinks instead of folding
# whole directories into one symlink, so app runtime state next to a config
# file never ends up inside the git tree.
# ---------------------------------------------------------------------------
msg "Step 3: stow home/ into $HOME"

# Stow would link everything under home/, including runtime-heavy dirs we only
# want partially linked. Split: stow gets a curated tree, and the per-file
# links (the home.nix "only the config file" cases) are done manually below.
# Stow only sees dirs/files home.nix links wholesale; everything else is
# excluded so runtime state can't leak into the repo.
if ! stow --dir="$DIR" --target="$HOME" --restow --no-folding \
  --ignore='^(\.omp|\.pi|\.claude|\.agents|AGENTS\.md|CLAUDE\.md|\.config/opencode|\.config/herdr)$' \
  home 2>/tmp/stow.err; then
  sub "stow reported a conflict; likely a pre-existing real file in \$HOME:"
  sed 's/^/      /' /tmp/stow.err
  sub "move the conflicting file aside (or merge it into the repo) and re-run."
  exit 1
fi
sub "stow done"

# Every home.file mkOutOfStoreSymlink entry that stow's curated tree above
# does not already cover (stow handles nvim/gh/git/tmux/uv/ghostty dirs and
# starship.toml, which are wholesale-linked in home.nix too).
# Format: <repo path under home/> <target path under $HOME> ("-" = same)
# A flat list, not an associative array: this script must run on stock
# /bin/bash 3.2 (macOS ships no newer one before Homebrew is installed).
FILE_LINKS="
  .config/tmux/.tmux.conf|.tmux.conf
  .config/aerospace/.aerospace.toml|.aerospace.toml
  .config/opencode/opencode.json|-
  .config/herdr/config.toml|-
  .claude/settings.json|-
  AGENTS.md|.codex/AGENTS.md
  .omp/agent/models.yml|-
  .omp/agent/config.yml|-
  .omp/agent/mcp.json|-
  .omp/agent/skills|-
  .omp/agent/RULES.md|-
  .omp/agent/extensions|-
  .omp/prereqs.yml|-
  .omp/scripts|-
  .omp/scripts/setup-omp.sh|.local/bin/setup-omp
  .pi/agent/themes|-
  .pi/agent/extensions|-
  .pi/agent/skills|-
  .pi/agent/models.json|-
  .pi/agent/settings.json|-
  .agents/skills|-
"

link_one() {
  # link_one <repo-path-under-home> <target-path-under-$HOME>
  local src="home/$1" dst="$HOME/$2"
  if [[ ! -e "$DIR/$src" && ! -L "$DIR/$src" ]]; then
    sub "SKIP (missing from repo): $1"
    missing_repo_files+=("$1")
    return 0
  fi
  mkdir -p "$(dirname "$dst")"
  if [[ -L "$dst" ]]; then
    if [[ "$(readlink "$dst")" == "$HOME/.dotfiles/$src" ]]; then
      return 0 # already correct
    fi
    rm "$dst" # wrong link: replace
  elif [[ -e "$dst" ]]; then
    sub "SKIP (exists, not a link): $2 — merge into the repo, remove, and re-run"
    existing_files+=("$2")
    return 0
  fi
  ln -s "$HOME/.dotfiles/$src" "$dst"
}

missing_repo_files=()
existing_files=()
trim() { local s=$1; s="${s#"${s%%[![:space:]]*}"}"; s="${s%"${s##*[![:space:]]}"}"; printf '%s' "$s"; }
while IFS='|' read -r src_rel dst_rel; do
  src_rel="$(trim "$src_rel")"
  [[ -z "$src_rel" ]] && continue # skip blank lines
  dst_rel="$(trim "$dst_rel")"
  [[ "$dst_rel" == "-" ]] && dst_rel="$src_rel"
  link_one "$src_rel" "$dst_rel"
done <<<"$FILE_LINKS"

# ---------------------------------------------------------------------------
# Step 4: zsh + oh-my-zsh + starship (replaces home-manager's programs.zsh).
# The repo has no .zshrc; oh-my-zsh is installed the classic way and the
# prompt is starship (init comes from ~/.config/starship.toml, stow-linked).
# ---------------------------------------------------------------------------
msg "Step 4: zsh + oh-my-zsh + starship"
ZSH_CUSTOM_DIR="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
if [[ ! -d "$HOME/.oh-my-zsh" ]]; then
  sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" \
    "" --keep-zshrc --unattended
fi
if [[ ! -d "$ZSH_CUSTOM_DIR/plugins/zsh-peco-history" ]]; then
  git clone -q https://github.com/jimeh/zsh-peco-history \
    "$ZSH_CUSTOM_DIR/plugins/zsh-peco-history"
fi

# Write a .zshrc if (and only if) none exists: it is NOT part of the repo tree,
# so stow never manages it. Mirrors home.nix programs.zsh settings.
if [[ ! -e "$HOME/.zshrc" ]]; then
  sub "writing ~/.zshrc (none found)"
  cat > "$HOME/.zshrc" <<'ZSHRC'
# Generated by bootstrap-fallback.sh. The Nix path manages zsh through
# home-manager instead; this file only exists on Homebrew-only machines.
export PATH="$HOME/.opencode/bin:$HOME/.local/bin:$PATH"
export EDITOR=nvim
eval "$(/opt/homebrew/bin/brew shellenv)"
if [[ -d /opt/homebrew/opt/openjdk@21 ]]; then
  export JAVA_HOME="/opt/homebrew/opt/openjdk@21"
  export PATH="$JAVA_HOME/bin:$PATH"
fi

# oh-my-zsh (same plugins + theme as home.nix programs.zsh)
export ZSH="$HOME/.oh-my-zsh"
plugins=(git sudo zsh-peco-history)
ZSH_THEME="ys"
[[ -f "$ZSH/oh-my-zsh.sh" ]] && source "$ZSH/oh-my-zsh.sh"

# prompt
command -v starship >/dev/null && eval "$(starship init zsh)"

# carried over from home.nix initContent
alias reset_cursor="tput cnorm"
precmd() { tput cnorm }
ZSHRC
fi

# ---------------------------------------------------------------------------
# Step 5: agent tooling prerequisites (omp).
# setup-omp is the repo's own prerequisite installer; --yes installs all.
# ---------------------------------------------------------------------------
msg "Step 5: agent prerequisites (omp)"
if [[ -x "$HOME/.local/bin/setup-omp" ]]; then
  "$HOME/.local/bin/setup-omp" --yes \
    || sub "setup-omp reported issues (exit $?) — re-run it after fixing"
else
  sub "setup-omp missing; run: $HOME/.dotfiles/home/.omp/scripts/setup-omp.sh --yes"
fi

# ---------------------------------------------------------------------------
# Step 6: macOS defaults (same values as configuration.nix).
# ---------------------------------------------------------------------------
msg "Step 6: apply macOS defaults (same as configuration.nix)"
defaults write NSGlobalDomain AppleInterfaceStyle -string "Dark"
defaults write NSGlobalDomain KeyRepeat -int 2
defaults write NSGlobalDomain InitialKeyRepeat -int 15
defaults write NSGlobalDomain _HIHideMenuBar -bool true
defaults write NSGlobalDomain AppleShowAllExtensions -bool true
defaults write com.apple.dock autohide -bool true
defaults write com.apple.finder FXPreferredViewStyle -string "Nlsv"
defaults write com.apple.finder CreateDesktop -bool false
defaults write com.apple.trackpad Clicking -bool true
sub "applied. Some need a Dock/Finder restart or a logout to take effect."

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
msg "Done."
if [[ ${#missing_repo_files[@]} -gt 0 ]]; then
  sub "repo files not found (skipped): ${missing_repo_files[*]}"
fi
if [[ ${#existing_files[@]} -gt 0 ]]; then
  sub "existing files skipped: ${existing_files[*]}"
fi
sub "Restart your terminal or run: exec zsh -l"
sub "To switch to the full Nix path later, run: ~/.dotfiles/bootstrap.sh"
