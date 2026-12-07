{user, ...}: {
  # The Lix installer already manages the Nix daemon, so nix-darwin shouldn't.
  nix.enable = false;
  nixpkgs.config.allowUnfree = true;
  nixpkgs.hostPlatform = "aarch64-darwin"; # use x86_64-darwin for Intel CPU

  users.users.${user} = {
    home = "/Users/${user}";
  };
  system = {
    primaryUser = user;
    stateVersion = 6;
    defaults = {
      NSGlobalDomain = {
        AppleInterfaceStyle = "Dark";
        KeyRepeat = 2; # fast key repeat
        InitialKeyRepeat = 15; # short delay before repeat
        _HIHideMenuBar = true; # auto-hide the menu bar
        AppleShowAllExtensions = true;
      };
      dock.autohide = true;
      finder.FXPreferredViewStyle = "Nlsv"; # list view by default
      finder.CreateDesktop = false; # clean desktop
      trackpad.Clicking = true; # tap to click
    };
  };
  nix-homebrew = {
    enable = true;
    inherit user;
  };
  homebrew = {
    enable = true;
    onActivation = {
      cleanup = "zap"; # remove anything not listed here
      autoUpdate = true;
      extraFlags = ["--force"];
    };
    brews = [
      "anomalyco/tap/opencode"
      "bun"
      "cmake"
      "colima"
      "fd"
      "graphviz"
      "jq"
      "lazygit"
      "lima-additional-guestagents"
      "npm"
      "qemu"
      "rtk"
      "rust"
      "unixodbc"
      "yarn"
      "yq"
      "herdr"
      "gradle"
      "openspec"
      "mermaid-cli"
    ];
    casks = [
      "nikitabobko/tap/aerospace"
      "ghostty"
      "betterdisplay"
    ];
  };
}
