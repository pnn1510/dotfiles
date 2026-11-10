{
  config,
  pkgs,
  user,
  ...
}: let
  dotfiles = "${config.home.homeDirectory}/.dotfiles";
in {
  home = {
    username = user;
    homeDirectory = "/Users/${user}";
    stateVersion = "24.11";
    packages = with pkgs; [
      # cli i use constantly
      ripgrep # fast search
      fd # fast find
      fzf # fuzzy finder
      jq # json on the command line
      lazygit
      neovim
      neovide
      gh # github cli
      uv # python package manager
      tmux # terminal multiplexer
      meslo-lgs-nf
      nerd-fonts.fira-code
      nerd-fonts.droid-sans-mono
      databricks-cli
      dbeaver-bin
      colima
      docker
      docker-compose
      lazydocker
      go
      gopls
      golangci-lint
      rust-analyzer
      alejandra
      # distinct priorities avoid buildEnv collisions between the three jdks
      claude-code
      peco
      openjdk21 # java
      hurl
      statix
      yaml-language-server
    ];
  };
  fonts.fontconfig.enable = true;

  home.sessionVariables.EDITOR = "nvim";

  programs = {
    zsh = {
      enable = true;
      # keep hm's zsh files out of $HOME so they never collide with a
      # pre-existing ~/.zshrc; hm also writes a ~/.zshenv that sets ZDOTDIR
      # to point zsh here
      dotDir = "${config.home.homeDirectory}/.config/zsh";
      enableCompletion = true;
      autosuggestion.enable = true; # ghost text from history
      syntaxHighlighting.enable = true; # commands turn green when valid
      sessionVariables = {
        EDITOR = "nvim";
        JAVA_HOME = "${pkgs.openjdk21}";
        PATH = "${pkgs.openjdk21}/bin:$PATH";
      };
      oh-my-zsh = {
        enable = true;
        plugins = ["git" "sudo"];
        theme = "ys";
      };
      history.ignoreAllDups = true;
      history.ignorePatterns = ["rm *" "git clone *" "ls *"];
      initContent = ''
        bindkey '^f' autosuggest-accept
        # note: the zsh-peco-history plugin binds ^R itself; the widget is
        # peco_select_history (underscore), and bindkey is a no-op below
        # if the widget does not exist yet

        # carried over from the old ~/.zshrc
        export PATH="$HOME/.opencode/bin:$HOME/.local/bin:$PATH"
        alias reset_cursor="tput cnorm"
        precmd() { tput cnorm }
      '';
      shellAliases = {
        ".." = "cd ..";
        add = "git add .";
        push = "git push";
        pull = "git pull";
        m = "git switch main";
        cc = "claude --dangerously-skip-permissions";
        co = "codex --full-auto";
      };
      # Automatically handles downloading, naming, and sourcing the custom OMZ plugin
      plugins = [
        {
          name = "zsh-peco-history";
          src = pkgs.fetchFromGitHub {
            owner = "jimeh";
            repo = "zsh-peco-history";
            rev = "master"; # Or a specific commit hash for strict reproducibility
            sha256 = "sha256-lEgisjuLrnetIUG0fXl9vH3/ZHgpyQviy7rJazCkMTs=";
            # Tip: Leave the hash blank or wrong at first; Nix will error out and give you the correct one.
          };
          file = "zsh-peco-history.zsh";
        }
      ];
    };
    starship = {
      enable = true;
      enableZshIntegration = true;
      configPath = "${dotfiles}/home/.config/starship.toml";
    };

    obsidian = {
      enable = true;

      vaults.notes.target = "Documents/Obsidian";

      defaultSettings.app = {
        alwaysUpdateLinks = true;
        spellcheck = true;
      };
    };

    omp = {
      enable = true;
      settings = {
        startup.quiet = true;
        symbolPreset = "nerd";
        composer.shape = "pi";
        theme.dark = "dark-catppuccin";
        setupVersion = 2;
      };
    };
  };
  # Edit-in-place: the real file stays in my repo, ~/.config just points at it.
  home.file.".config/nvim".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/nvim";
  home.file.".config/gh".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/gh";
  home.file.".config/git".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/git";
  home.file.".config/tmux".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/tmux";
  home.file.".tmux.conf".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/tmux/.tmux.conf";
  home.file.".config/uv".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/uv";
  home.file.".config/ghostty".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/ghostty";
  # opencode and herdr keep runtime state (plugins, node_modules, logs,
  # session.json) in their ~/.config dirs, so only the config file is linked
  home.file.".config/opencode/opencode.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/opencode/opencode.json";
  home.file.".config/herdr/config.toml".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr/config.toml";
  home.file.".claude/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.claude/settings.json";
  # ~/.claude/CLAUDE.md is left alone: oh-my-claudecode regenerates that file
  # itself, so hm managing it caused a collision on every rebuild
  home.file.".codex/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";

  home.file.".aerospace.toml".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/aerospace/.aerospace.toml";
  # Keep Pi's credential and runtime state local by linking only authored files and directories.
  home.file.".pi/agent/themes".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/agent/themes";
  home.file.".pi/agent/extensions".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/agent/extensions";
  home.file.".pi/agent/skills".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/agent/skills";
  home.file.".pi/agent/models.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/agent/models.json";
  home.file.".pi/agent/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/agent/settings.json";

  # Oh-my-pi configuration
  home.file.".omp/agent/models.yml".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/agent/models.yml";
  home.file.".omp/agent/config.yml".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/agent/config.yml";
  home.file.".omp/agent/mcp.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/agent/mcp.json";
  home.file.".omp/agent/skills".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/agent/skills";
  home.file.".omp/agent/RULES.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/agent/RULES.md";
  home.file.".omp/agent/extensions".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/agent/extensions";
  home.file.".omp/prereqs.yml".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/prereqs.yml";
  home.file.".omp/scripts".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/scripts";
  home.file.".local/bin/setup-omp".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.omp/scripts/setup-omp.sh";

  # Universal agents skills
  home.file.".agents/skills".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.agents/skills";
}
