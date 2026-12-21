#!/bin/bash

# Detect operating system
detect_os() {
    if [[ "$OSTYPE" == "darwin"* ]]; then
        echo "macos"
    elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
        echo "linux"
    else
        echo "unknown"
        exit 1
    fi
}

OS=$(detect_os)
echo "Detected OS: $OS"

# Git configuration - symlink the versioned ~/.gitconfig from
# the repo.
# Holds user identity, editor, and the gh credential helper
# (portable `!gh ...`, no hardcoded path).
#
# NOTE: never run `git config --global` after this - it rewrites
# via lock+rename and replaces the symlink with a regular file,
# detaching it from the repo (same caveat as settings.json).
ln -sf ~/unix-utils/configs/git/.gitconfig ~/.gitconfig

# Install package manager if needed (macOS only)
if [[ "$OS" == "macos" ]] && ! command -v brew &> /dev/null; then
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi

# Update package manager
if [[ "$OS" == "macos" ]]; then
    brew update
elif [[ "$OS" == "linux" ]]; then
    sudo apt upgrade -y
    sudo apt update
fi

# Core utilities
if [[ "$OS" == "macos" ]]; then
    brew install fd jq git wget tree htop ripgrep meld tldr gimp imagemagick csvkit datamash
elif [[ "$OS" == "linux" ]]; then
    sudo apt-get install -y git meld tree htop ripgrep kazam tldr
    sudo apt-get install -y fd-find jq datamash shellcheck libnotify-bin
fi

# Sound cues for the Claude Code tmux notification hook
# (done/notification tones).
# macOS needs nothing -- afplay and /System/Library/Sounds are
# built in.
if [[ "$OS" == "linux" ]]; then
    # sound-theme-freedesktop ->
    # /usr/share/sounds/freedesktop/*.oga; pulseaudio-utils ->
    # paplay
    sudo apt-get install -y sound-theme-freedesktop pulseaudio-utils
fi

# macOS-specific: CPU/RAM/Disc/Network monitor
if [[ "$OS" == "macos" ]]; then
    brew install stats
fi

# CopyQ clipboard manager
if [[ "$OS" == "macos" ]]; then
    # System Preferences -> Security & Privacy -> General (tab)
    # -> You should see a warning that CopyQ was blocked,
    # override it here and you should be good
    brew install --cask copyq
    xattr -d com.apple.quarantine /Applications/CopyQ.app 2>/dev/null || true
    codesign --force --deep --sign - /Applications/CopyQ.app
elif [[ "$OS" == "linux" ]]; then
    sudo add-apt-repository ppa:hluk/copyq -y
    sudo apt update
    sudo apt install -y copyq
fi

# Unified copyq config for both platforms
rm -rf ~/.config/copyq
ln -s ~/unix-utils/configs/copyq ~/.config/copyq

# Screen recorder
if [[ "$OS" == "macos" ]]; then
    # No peek for macOS, using kap instead
    brew install --cask kap
elif [[ "$OS" == "linux" ]]; then
    # No Linux screen recorder chosen yet (macOS uses kap)
    :
fi

# Espanso text expander
if [[ "$OS" == "macos" ]]; then
    brew tap espanso/espanso
    brew install espanso
    ln -sf ~/unix-utils/configs/espanso/default.yml ~/Library/Application\ Support/espanso/config/default.yml
    ln -sf ~/unix-utils/configs/espanso/default.yml ~/Library/Application\ Support/espanso/match/base.yml
    mkdir -p ~/.config/espanso
    ln -sf ~/unix-utils/configs/espanso/default.yml ~/.config/espanso/config/default.yml
    ln -sf ~/unix-utils/configs/espanso/default.yml ~/.config/espanso/match/base.yml
elif [[ "$OS" == "linux" ]]; then
    sudo snap install espanso --classic
    mkdir -p ~/.config/espanso/config
    mkdir -p ~/.config/espanso/match
    ln -sf ~/unix-utils/configs/espanso/default.yml ~/.config/espanso/config/default.yml
    ln -sf ~/unix-utils/configs/espanso/default.yml ~/.config/espanso/match/base.yml
fi

espanso restart

# Docker
if [[ "$OS" == "macos" ]]; then
    if [ -d "/Applications/Docker.app" ]; then
        echo "Docker already installed, skipping"
    else
        (
            cd ~/Downloads || exit
            wget -N https://desktop.docker.com/mac/main/amd64/Docker.dmg
            sudo hdiutil attach Docker.dmg
        )
        sudo /Volumes/Docker/Docker.app/Contents/MacOS/install --accept-license
        sudo hdiutil detach /Volumes/Docker
        echo "[WARN] docker and docker-compose installation will be finished after starting docker for the first time via Finder"
    fi
elif [[ "$OS" == "linux" ]]; then
    # No Docker install chosen for Linux yet
    :
fi

# AWS CLI
if command -v aws &> /dev/null; then
    echo "AWS CLI already installed, skipping"
elif [[ "$OS" == "macos" ]]; then
    (
        cd ~/Downloads || exit
        curl "https://awscli.amazonaws.com/AWSCLIV2.pkg" -o "AWSCLIV2.pkg"
        sudo installer -pkg AWSCLIV2.pkg -target /
    )
elif [[ "$OS" == "linux" ]]; then
    curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
    unzip awscliv2.zip
    sudo ./aws/install
    rm -fr awscliv2.zip aws
fi

# GitHub CLI (gh) - backs the credential helper in
# configs/git/.gitconfig (`!gh auth git-credential`).
if command -v gh &> /dev/null; then
    echo "gh already installed, skipping"
elif [[ "$OS" == "macos" ]]; then
    brew install gh
elif [[ "$OS" == "linux" ]]; then
    sudo mkdir -p -m 755 /etc/apt/keyrings
    wget -qO- https://cli.github.com/packages/githubcli-archive-keyring.gpg | sudo tee /etc/apt/keyrings/githubcli-archive-keyring.gpg > /dev/null
    sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
    sudo apt update
    sudo apt install -y gh
fi

# gh extensions - extra `gh` subcommands, needs gh installed.
# Re-run safe: install exits 0 if already present.
gh extension install github/gh-stack

# Terraform
if [[ "$OS" == "macos" ]]; then
    # No Terraform on macOS -- not needed on this machine
    :
elif [[ "$OS" == "linux" ]]; then
    if command -v terraform &> /dev/null; then
        echo "Terraform already installed, skipping"
    else
        curl -fsSL https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
        echo "deb [arch=amd64 signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list > /dev/null
        sudo apt-get update && sudo apt-get install -y terraform
    fi
fi

# macOS-specific: qView image viewer + set as default for
# PNG/JPEG
if [[ "$OS" == "macos" ]]; then
    brew install --cask qview
    brew install duti
    duti -s com.interversehq.qView public.png all
    duti -s com.interversehq.qView public.jpeg all
fi

# Linux-specific: xubuntu hotkeys
if [[ "$OS" == "linux" ]]; then
    mkdir -p ~/.config/xfce4/xfconf/xfce-perchannel-xml/
    ln -sf ~/unix-utils/configs/xubuntu/xfce4-keyboard-shortcuts.xml ~/.config/xfce4/xfconf/xfce-perchannel-xml/
fi

# Development tools (needed for neovim)
if [[ "$OS" == "macos" ]]; then
    brew install shellcheck luacheck lua-language-server
    brew install pipx
    brew install deno
    brew install uv

    # go: the quality metrics' Go dead-code check (deadcode)
    # and Go coverage tools need it
    brew install go

    brew install shfmt
elif [[ "$OS" == "linux" ]]; then
    # Already installed shellcheck in core utilities above

    # luacheck
    sudo apt-get install -y luarocks
    sudo luarocks install luacheck

    # lua-language-server (using precompiled binary)
    LUA_LS_VERSION="3.16.1"
    if command -v lua-language-server &> /dev/null && lua-language-server --version 2>/dev/null | grep -q "${LUA_LS_VERSION}"; then
        echo "lua-language-server ${LUA_LS_VERSION} already installed, skipping"
    else
        wget "https://github.com/LuaLS/lua-language-server/releases/download/${LUA_LS_VERSION}/lua-language-server-${LUA_LS_VERSION}-linux-x64.tar.gz" -O /tmp/lua-language-server.tar.gz
        sudo mkdir -p /opt/lua-language-server
        sudo tar -xzf /tmp/lua-language-server.tar.gz -C /opt/lua-language-server
        echo '#!/bin/bash' | sudo tee /usr/local/bin/lua-language-server > /dev/null
        echo 'exec "/opt/lua-language-server/bin/lua-language-server" "$@"' | sudo tee -a /usr/local/bin/lua-language-server > /dev/null
        sudo chmod +x /usr/local/bin/lua-language-server
        rm /tmp/lua-language-server.tar.gz
    fi

    # pipx
    sudo apt-get install -y pipx
    pipx ensurepath

    # uv (official installer; no apt package)
    curl -LsSf https://astral.sh/uv/install.sh | sh

    # go: the quality metrics' Go dead-code check (deadcode)
    # and Go coverage tools need it. Pinned tarball from
    # go.dev, since apt's golang lags.
    GO_VERSION="1.27.4"
    if command -v go &> /dev/null && [[ "$(go version)" == *"go${GO_VERSION} "* ]]; then
        echo "go ${GO_VERSION} already installed, skipping"
    else
        # SHA-256 pins, checked before sudo replaces Go.
        # Source: https://go.dev/dl/?mode=json&include=all
        case "$(uname -m)" in
            aarch64|arm64)
                GO_ARCH="arm64"
                GO_SHA256="3392582988a273a87ab5043ee1b2c9c17a2c3c00580bf9326c47a2e0aaaeac92" ;;
            *)
                GO_ARCH="amd64"
                GO_SHA256="7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840" ;;
        esac

        # A private dir, so no other user can swap the tarball
        # between the checksum and the root-owned extract.
        GO_TMP_DIR="$(mktemp -d)"
        GO_TARBALL="$GO_TMP_DIR/go.tar.gz"
        if wget "https://go.dev/dl/go${GO_VERSION}.linux-${GO_ARCH}.tar.gz" -O "$GO_TARBALL" \
            && echo "${GO_SHA256}  ${GO_TARBALL}" | sha256sum -c -; then
            sudo rm -rf /usr/local/go
            sudo tar -xzf "$GO_TARBALL" -C /usr/local
        else
            echo "go ${GO_VERSION}: download or checksum failed, /usr/local/go left unchanged" >&2
        fi
        rm -rf "$GO_TMP_DIR"
    fi
    export PATH="/usr/local/go/bin:$PATH"

    grep -q '/usr/local/go/bin' ~/.zshrc || echo "export PATH=\"/usr/local/go/bin:\$PATH\"" >> ~/.zshrc

    # The Git guard needs Zsh parsing, which older Ubuntu
    # shfmt packages lack.
    if ! printf 'true\n' | shfmt --to-json -ln=zsh >/dev/null 2>&1; then
        SHFMT_TEMP_DIR="$(mktemp -d)" || exit 1
        if ! GOBIN="$SHFMT_TEMP_DIR" go install mvdan.cc/sh/v3/cmd/shfmt@v3.14.1 \
            || ! sudo install -m 0755 "$SHFMT_TEMP_DIR/shfmt" /usr/local/bin/shfmt; then
            rm -r "$SHFMT_TEMP_DIR"
            exit 1
        fi
        rm -r "$SHFMT_TEMP_DIR"
    fi

    # deno
    curl -fsSL https://deno.land/install.sh | sh

    # shellcheck disable=SC2016 # single quotes intentional:
    # match literal string in ~/.zshrc
    grep -q 'DENO_INSTALL' ~/.zshrc || echo 'export DENO_INSTALL="$HOME/.deno"' >> ~/.zshrc

    # shellcheck disable=SC2016
    grep -q 'DENO_INSTALL/bin' ~/.zshrc || echo 'export PATH="$DENO_INSTALL/bin:$PATH"' >> ~/.zshrc
fi

if ! printf 'true\n' | shfmt --to-json -ln=zsh >/dev/null 2>&1; then
    echo 'Install shfmt with Zsh JSON support and make it available on PATH.' >&2
    exit 1
fi

# Node 22: dependency-cruiser 18.7.2 needs Node ^22, ^24, >=26.
# Skipped when Node on PATH is already 22 or newer.
if ! command -v node &> /dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 22 ]; then
    if [[ "$OS" == "macos" ]]; then
        brew install node@22
        brew link --overwrite --force node@22
    elif [[ "$OS" == "linux" ]]; then
        # NodeSource: apt's own nodejs is older than 22.
        curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
        sudo apt-get install -y nodejs
    fi
fi

# Node packages
npm install -g json-schema-generator
curl -fsSL https://claude.ai/install.sh | bash

# Codex CLI via npm, not the Homebrew cask:
# npm works on macOS and Linux alike
npm install -g @openai/codex

if command -v codex >/dev/null 2>&1; then
    if ! codex mcp get linear >/dev/null 2>&1; then
        codex mcp add linear --url https://mcp.linear.app/mcp ||
            echo "[MANUAL] Complete Linear authorization with: codex mcp login linear" >&2
    fi

    # The Slack plugin uses the managed app connection.
    codex plugin add slack@openai-curated-remote ||
        echo "[MANUAL] Install the Slack plugin with: codex plugin add slack@openai-curated-remote" >&2
fi

# Undo the OpenCode and Gemini CLI setup an earlier install.sh
# left behind.
python3 ~/unix-utils/configs/agents-cli/scripts/run-legacy-cli-cleanup.py

# Codex side: render the agent TOMLs first, since
# ~/.codex/agents links to the rendered folder; the link
# script asks for sudo only when an /etc/codex link is
# missing or wrong
python3 ~/unix-utils/configs/agents-cli/scripts/render-codex-agents.py
python3 ~/unix-utils/configs/agents-cli/scripts/run-codex-link-install.py \
  --home "$HOME" --repo ~/unix-utils
npm install -g trash-cli
npm install -g beautiful-mermaid
npm install -g @ast-grep/cli@0.38.2

# c8: JavaScript and TypeScript coverage as lcov
npm install -g c8

# jscpd: duplicated code and duplicated tests
npm install -g jscpd@5.4.3

# dependency-cruiser: JavaScript and TypeScript import cycles
# and layer imports
npm install -g dependency-cruiser@18.7.2

# typescript: dependency-cruiser needs one in its supported
# range, and 7.x is outside it
npm install -g typescript@6.0.3

# Go tools, only where go exists: gcov2lcov (Go coverage as
# lcov), go-arch-lint (Go layer imports against the layer
# map) and deadcode (cross-file dead code for the quality
# metrics).
#
# GOBIN installs to ~/.local/bin; ~/go/bin is on no PATH.
if command -v go &> /dev/null; then
    mkdir -p "$HOME/.local/bin"
    GOBIN="$HOME/.local/bin" go install github.com/jandelgado/gcov2lcov@latest
    GOBIN="$HOME/.local/bin" go install github.com/fe3dback/go-arch-lint@v1.19.1
    GOBIN="$HOME/.local/bin" go install golang.org/x/tools/cmd/deadcode@v0.52.0
fi

# mmdc - renders mermaid; used by compile-mermaid, the
# mermaid-diagrams skill, and md-to-html
npm install -g @mermaid-js/mermaid-cli

# ccusage - independent reader of the same ~/.claude
# transcripts.
#
# The usage-audit skill cross-checks every snapshot's TOKEN
# counts against it, which is how a repeat of the 2026-07-27
# double-counting bug gets caught instead of quietly inflating
# the series.
#
# Only its tokens are used: its bundled price table lags
# Anthropic's by whole models, so `ccusage --offline` once
# priced a ~$130 day at $0.92. npm, not brew - brew is
# macOS-only and this repo's cross-platform rule is a MUST.
npm install -g ccusage

# The Python comment checker calls the TypeScript JavaScript
# scanner API, which the TypeScript 7 native port omits.
#
# Installed beside the script instead of globally, so the `tsc`
# on PATH stays whichever version the user wants for their own
# work.
npm install --prefix ~/unix-utils/configs/agents-cli/tools/doc-format

# The quality metrics' pyright, eslint, knip and Stryker are
# pinned beside the harness, so the copies on PATH stay
# whichever versions the user wants for their own work.
npm install --prefix ~/unix-utils/configs/agents-cli/scripts/quality_metrics/node_tools

# AI setup: Claude Code configuration
npm install -g ccstatusline
npm install -g ccburn

# Python CLI tools (pipx)

# lizard: touched-function metrics (not Bash). The version
# floor is the one this repo's cognitive-complexity run uses.
pipx install 'lizard>=1.26.0'

# import-linter: Python dependency direction. The line patterns
# of the dependency check read its output, so a release that
# rewords it is adopted by bumping this pin. The check lives in
# configs/agents-cli/scripts/quality_metrics/
pipx install import-linter==2.16

# shellmetrics: Bash function complexity. No releases
# exist, so the script is pinned to one commit.
mkdir -p ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/shellspec/shellmetrics/b3bfff2af6880443112cdbf2ea449440b30ab9b0/shellmetrics -o ~/.local/bin/shellmetrics
chmod +x ~/.local/bin/shellmetrics

# git-hunk: non-interactive, content-hashed hunk staging for
# agent-driven commit splitting (scriptable alternative to
# interactive `git add -p`; pipx is installed above).
if pipx list --short 2>/dev/null | grep -q '^git-hunk '; then
    echo "git-hunk already installed, skipping"
else
    pipx install git-hunk
fi

# pytest - the test runner for every .py script in
# configs/agents-cli, per pytest.ini's discovery config.
if pipx list --short 2>/dev/null | grep -q '^pytest '; then
    echo "pytest already installed, skipping"
else
    pipx install pytest
fi

# pytest's pipx venv has no system site-packages, so the
# quality-metrics tests cannot import the --user PyYAML below.
# Injected unconditionally on both OSes: pip is a no-op when
# it is already present.
pipx inject pytest pyyaml
pipx inject pytest 'markdown-it-py>=3,<5'

pipx inject pytest pytest-xdist

# pyrightconfig.json - point the type checker at the pipx
# pytest venv's site-packages.
#
# pipx isolates pytest in its own venv, on no interpreter
# path Pyright resolves against, so every test file that
# imports pytest reports "Import 'pytest' could not be
# resolved" - noise that buries real import errors.
#
# Generated here, not committed: the path embeds the pipx
# home and the CPython minor version, both machine- and
# OS-specific. Pyright does not expand ${env:HOME} inside
# pyrightconfig.json, so no committed literal fits both.
pytest_site_packages_matches=(
    "$(pipx environment --value PIPX_LOCAL_VENVS)"/pytest/lib/python*/site-packages
)
pytest_site_packages="${pytest_site_packages_matches[${#pytest_site_packages_matches[@]}-1]}"

if [[ -d "$pytest_site_packages" ]]; then
    cat > ~/unix-utils/pyrightconfig.json <<EOF
{
  "extraPaths": ["configs/agents-cli/scripts", "$pytest_site_packages"]
}
EOF
    echo "pyrightconfig.json -> $pytest_site_packages"

    # The scripts tree's committed pyrightconfig.json shadows
    # this root one for files under it and cannot name this
    # path either, so it points at this gitignored link.
    ln -sfn "$pytest_site_packages" ~/unix-utils/configs/agents-cli/scripts/.pytest-site-packages
else
    # Unresolvable rather than silently wrong: a stale config
    # would keep reporting the import error it exists to fix.
    echo "WARNING: no pipx pytest site-packages found; pyrightconfig.json not written" >&2
fi

# PyYAML - skill-standards's quick_validate.py (the SKILL.md
# frontmatter validator invoked via `python -m
# scripts.package_skill`) does `import yaml` and calls
# yaml.safe_load/yaml.YAMLError for real, not incidentally.
#
# Confirmed missing on a bare machine: running package_skill.py
# raises "ModuleNotFoundError: No module named 'yaml'" before
# any linter gets a say - this installs the actual runtime
# dependency, not just quiets Pyright.
#
# Installed with --user, not pipx: PyYAML is a library
# dependency of an ad hoc script, not a standalone CLI app, so
# pipx (which isolates a whole venv per app) is the wrong tool
# here.
#
# Homebrew's own externally-managed-environment error message
# recommends a venv or --user for exactly this case;
#
# --break-system-packages is the documented opt-in PEP 668 added
# for that same --user path, tried only as a fallback so plain
# --user still works unmodified on systems that predate PEP 668.
#
# No pyrightconfig.json entry needed for this one: --user
# installs into the interpreter's own user site-packages, which
# is already on that interpreter's sys.path (unlike pipx's
# isolated per-app venv).
#
# So Pyright resolves it via the default python environment with
# no extraPaths edit - verified with a whole-repo `pyright` run.
#
# Runs unconditionally on macOS and Linux, never skipped on an
# importable `yaml`: the quality-metrics loader needs it, and
# pip is a no-op when it is already satisfied.
if python3 -m pip install --user pyyaml &> /dev/null \
    || python3 -m pip install --user --break-system-packages pyyaml; then
    echo "PyYAML installed to user site-packages"
else
    echo "WARNING: PyYAML install failed; quick_validate.py will fail to import yaml" >&2
fi

if python3 -m pip install --user 'markdown-it-py>=3,<5' &> /dev/null \
    || python3 -m pip install --user --break-system-packages 'markdown-it-py>=3,<5'; then
    echo "markdown-it-py installed to user site-packages"
else
    echo "WARNING: markdown-it-py install failed; check-resource-links.py will fail to import markdown_it" >&2
fi

mkdir -p ~/.claude

# commands/ has no matching `ln -sf` below by design: it was
# migrated into skills/ (see git log), so this only cleans up
# leftover dirs from machines set up before that migration.
rm -fr ~/.claude/commands ~/.claude/skills ~/.claude/scripts ~/.claude/agents

ln -sf ~/unix-utils/configs/agents-cli/AGENTS.md ~/.claude/CLAUDE.md
ln -sf ~/unix-utils/configs/agents-cli/skills ~/.claude/

# This directory-level symlink covers statusline-tier.py
# (the ccstatusline Custom Command widget script) too.
#
# No separate ln -sf line is needed for it specifically.
ln -sf ~/unix-utils/configs/agents-cli/scripts ~/.claude/
ln -sf ~/unix-utils/configs/agents-cli/agents ~/.claude/
ln -sf ~/unix-utils/configs/agents-cli/settings.json ~/.claude/

# Pyright walks up from a file's path as opened, not from
# its symlink target, and ~/.claude has no .git, so files
# opened through the symlinks above never find the repo's
# generated config without this link.
if [[ -f ~/unix-utils/pyrightconfig.json ]]; then
    ln -sf ~/unix-utils/pyrightconfig.json ~/.claude/pyrightconfig.json
fi

# ccstatusline's own config, rendered via statusLine.command.
#
# No env-var override exists for its settings path
# (see ccstatusline's getConfigPath()), so it must live
# at this exact default location.
mkdir -p ~/.config/ccstatusline
ln -sf ~/unix-utils/configs/agents-cli/ccstatusline/settings.json ~/.config/ccstatusline/settings.json

# Claude MCP configuration (optional, requires API keys)
if [ -n "$ANTHROPIC_API_KEY" ]; then
    cat <<EOF > ~/.claude/config.json
{
  "api_key": "$ANTHROPIC_API_KEY",
  "api_host": "https://api.anthropic.com",
  "api_version": "2023-06-01"
}
EOF
fi

claude plugin marketplace add boostvolt/claude-code-lsps
claude plugin install code-simplifier@claude-plugins-official
claude plugin install typescript-lsp@claude-plugins-official
claude plugin install lua-lsp@claude-plugins-official
claude plugin install gopls-lsp@claude-plugins-official
claude plugin install bash-language-server@claude-code-lsps
claude plugin install terraform-ls@claude-code-lsps
claude plugin install security-guidance@claude-plugins-official
claude plugin install skill-creator@claude-plugins-official
claude plugin install pyright-lsp@claude-plugins-official
claude plugin install clangd-lsp@claude-plugins-official
claude plugin install frontend-design@claude-plugins-official
claude plugin install linear@claude-plugins-official

# Private repo, so this needs the machine's SSH key already
# authorized on GitHub.
claude plugin marketplace add git@github.com:OlaIsaac/arco-ai-plugins.git
claude plugin install core@arco-ai-plugins
claude plugin install audit@arco-ai-plugins
claude plugin install sdd@arco-ai-plugins
claude plugin install sdk@arco-ai-plugins
echo "[MANUAL] Run :Lazy sync in neovim to install claudecode.nvim"

rm -fr ~/.claude/hooks
ln -sf ~/unix-utils/configs/agents-cli/hooks ~/.claude/

echo "Installation complete for $OS!"
