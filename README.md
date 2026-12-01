# Waystone skills

The `waystone` skill helps your agent turn recent work into a Waystone Project, an outcome Job and a Task with a runnable check. It works in Claude Code and Codex. Docs: https://getwaystone.dev/docs/

## Install

Paste this prompt into your agent:

```text
Install the waystone skill for the agent I’m using with npx skills add waystone-dev/waystone-skills --skill waystone, then read the installed SKILL.md and use it to get me started. Review my recent work and show me your proposal before creating anything.
```

Or install it yourself:

```sh
npx skills add waystone-dev/waystone-skills --skill waystone
```

In Claude Code you can also install it as a plugin:

```text
/plugin marketplace add waystone-dev/waystone-skills
/plugin install waystone@waystone-skills
```

## What the installer does

This repository holds the skill's scripts and a release record, `skills/waystone/release.json`. It holds no Waystone source code. On first run the skill runs `python3 scripts/install.py`, which:

1. downloads the tarball named in `release.json` from `https://getwaystone.dev/releases/<tag>/<file>`;
2. refuses it unless its SHA-256 equals the one pinned in `release.json`;
3. refuses it unless the skill files inside it are byte-for-byte the ones installed beside the script;
4. checks both binaries against their pinned hashes, runs `waystone --version`, and only then puts `waystone` and `waystone_service` in the skill's `bin/`.

It never builds from source and never runs Cargo. `tests/test_install.py` runs it against a hostile local Rust setup (a shared Cargo target, `WAYSTONE_BUILD_ROOT`, a shared Cargo build directory, and a `paths` override in `~/.cargo/config.toml`) and checks the binaries it installs are the release's.

Releases run on Linux x86-64 with glibc 2.34 or newer. The current release is `linux/0.3.0-preview.2`. See [CHANGELOG.md](CHANGELOG.md).

## License

The skill and the installer in this repository are under the [MIT License](LICENSE). The Waystone binaries the installer downloads are not covered by it.
