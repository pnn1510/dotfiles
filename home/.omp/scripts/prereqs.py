#!/usr/bin/env python3
"""prereqs.py — OMP prerequisite manifest: parse, merge, classify, install.

The manifest format is pinned by yuki change add-omp-prereqs-bootstrap
design.md "Manifest contract". Two layers: user (~/.omp/prereqs.yml) and
project (<repo>/.omp/prereqs.yml). This file is the single implementation;
setup-omp.sh is the executable entrypoint.

Selftest: python3 prereqs.py --selftest   (no external deps, stdlib only)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

SECTIONS: dict[str, str] = {
    "version": "scalar",
    "omp_plugins": "list",
    "marketplaces": "map",
    "omp_marketplace_plugins": "list",
    "skills": "list",
    "mcp_servers": "nested_map",
    "env": "list",
    "setup_components": "list",
    "clis": "nested_map",
}


class ManifestError(Exception):
    """Raised on unreadable or malformed manifest content."""


def _strip_comment(line: str) -> str:
    """Remove a trailing comment, respecting double quotes."""
    out = []
    in_quote = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == '"':
            in_quote = not in_quote
        if ch == "#" and not in_quote:
            break
        out.append(ch)
        i += 1
    return "".join(out)


def _scalar(raw: str, filename: str, lineno: int) -> Any:
    s = raw.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"' and '"' not in s[1:-1]:
        return s[1:-1]
    if s.startswith("["):
        if not s.endswith("]"):
            raise ManifestError(f"{filename}:{lineno}: unterminated list '{s}'")
        inner = s[1:-1].strip()
        if not inner:
            return []
        items = []
        for part in inner.split(","):
            p = part.strip()
            if len(p) >= 2 and p[0] == '"' and p[-1] == '"':
                p = p[1:-1]
            items.append(p)
        return items
    if s.lstrip("-").isdigit():
        return int(s)
    return s


def parse_manifest(text: str, filename: str = "<string>") -> dict[str, Any]:
    """Parse the pinned manifest subset. Raises ManifestError with file:line."""
    manifest: dict[str, Any] = {}
    cur_section: str | None = None
    cur_subkey: str | None = None
    cur_grandchild: str | None = None
    last_subkey_indent = 0
    lines = text.splitlines()
    for lineno, raw in enumerate(lines, 1):
        if not _strip_comment(raw).strip() and not raw.strip():
            continue
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        stripped_comment = _strip_comment(raw)
        if not stripped_comment.strip():
            continue
        indent = len(stripped_comment) - len(stripped_comment.lstrip(" "))
        content = stripped_comment.strip()

        if indent == 0 and content.endswith(":") and len(content) > 1:
            section = content[:-1].strip()
            if section not in SECTIONS:
                raise ManifestError(f"{filename}:{lineno}: unknown section '{section}'")
            cur_section = section
            cur_subkey = None
            cur_grandchild = None
            if SECTIONS[section] == "list":
                manifest.setdefault(section, [])
            elif SECTIONS[section] in ("map", "nested_map"):
                manifest.setdefault(section, {})
            else:
                manifest[section] = None  # scalar: value on the same line
            continue

        if indent == 0 and ":" in content:
            key, _, val = content.partition(":")
            if key.strip() in SECTIONS and SECTIONS[key.strip()] == "scalar":
                manifest[key.strip()] = _scalar(val, filename, lineno)
                cur_section = key.strip()
                cur_subkey = None
                cur_grandchild = None
                continue
        if cur_section is None:
            raise ManifestError(f"{filename}:{lineno}: content before any section")

        kind = SECTIONS[cur_section]

        # scalar on its own line: version: 1
        if kind == "scalar" and ":" in content:
            key, _, val = content.partition(":")
            if key.strip() == cur_section:
                manifest[cur_section] = _scalar(val, filename, lineno)
                continue
            raise ManifestError(f"{filename}:{lineno}: expected '{cur_section}: <value>'")

        # list item
        if kind == "list" and content.startswith("- "):
            item = _scalar(content[2:], filename, lineno)
            cast: list[Any] = manifest[cur_section]
            cast.append(item)
            continue
        if kind == "list" and content == "-":
            cast = manifest[cur_section]
            cast.append("")
            continue

        # map entry or nested_map subkey on one line:  key: value
        if kind in ("map", "nested_map") and ":" in content:
            key, _, val = content.partition(":")
            key = key.strip()
            if not val.strip():
                # nested key: either a map value follows, or a nested_map subkey
                if kind == "map":
                    raise ManifestError(
                        f"{filename}:{lineno}: '{cur_section}' is a name->source map; '{key}:' needs a value on the same line"
                    )
                # a deeper-indent bare key opens a grandchild map on the current subkey;
                # a shallower-indent bare key at subkey depth starts a new subkey
                subkey_indent = last_subkey_indent or 2
                if cur_subkey is not None and indent > subkey_indent:
                    parent: dict[str, Any] = manifest[cur_section][cur_subkey]
                    if not isinstance(parent.get(key), dict):
                        parent[key] = {}
                    cur_grandchild = key
                    continue
                cur_subkey = key
                cur_grandchild = None
                last_subkey_indent = indent
                cast2: dict[str, Any] = manifest[cur_section]
                cast2.setdefault(key, {})
                continue
            if kind == "map":
                cast3: dict[str, str] = manifest[cur_section]
                cast3[key] = str(_scalar(val, filename, lineno))
                continue
            # nested_map one-liner: check: "cmd"
            if cur_subkey is None:
                raise ManifestError(
                    f"{filename}:{lineno}: '{key}: {val}' needs a parent key under '{cur_section}:'"
                )
            target = manifest[cur_section][cur_subkey]
            if cur_grandchild is not None and cur_grandchild in target and isinstance(target[cur_grandchild], dict):
                target[cur_grandchild][key] = _scalar(val, filename, lineno)
            else:
                sub: dict[str, Any] = target
                sub[key] = _scalar(val, filename, lineno)
            continue

        # nested_map leaf deeper (env: under an mcp server)
        if kind == "nested_map" and cur_subkey is not None and ":" not in content:
            raise ManifestError(f"{filename}:{lineno}: unexpected content '{content}'")

        raise ManifestError(f"{filename}:{lineno}: cannot parse '{raw.strip()}'")

    if "version" not in manifest:
        raise ManifestError(f"{filename}: missing 'version:'")
    if manifest["version"] != 1:
        raise ManifestError(f"{filename}:{1}: unsupported version {manifest['version']!r}")
    # fill absent optional sections
    for name, kind in SECTIONS.items():
        if name == "version":
            continue
        manifest.setdefault(name, [] if kind == "list" else {})
    return manifest


def merge_manifests(user: dict[str, Any], project: dict[str, Any] | None) -> dict[str, Any]:
    """Project layer is additive; same-name project entries override user ones."""
    if project is None:
        return user
    merged = dict(user)
    for section, kind in SECTIONS.items():
        if section == "version":
            continue
        u = user.get(section) or ([] if kind == "list" else {})
        p = project.get(section) or ([] if kind == "list" else {})
        if kind == "list":
            seen: list[Any] = []
            for v in list(u) + list(p):
                if v not in seen:
                    seen.append(v)
            merged[section] = seen
        else:
            m: dict[str, Any] = {}
            m.update(u)
            m.update(p)
            merged[section] = m
    return merged


def load_effective_manifest(cwd: Path, home: Path) -> dict[str, Any]:
    """User layer from <home>/.omp/prereqs.yml; nearest project layer from cwd upward."""
    user_path = home / ".omp" / "prereqs.yml"
    user = None
    if user_path.exists():
        user = parse_manifest(user_path.read_text(), str(user_path))
    project = None
    probe = cwd.resolve()
    while True:
        cand = probe / ".omp" / "prereqs.yml"
        if cand.is_file():
            project = parse_manifest(cand.read_text(), str(cand))
            break
        if probe.parent == probe:
            break
        probe = probe.parent
    if user is None and project is None:
        raise ManifestError(f"no manifest found: {user_path} missing and no project layer from {cwd}")
    if user is None:
        return project  # type: ignore[return-value]
    return merge_manifests(user, project)


# ---------------------------------------------------------------- selftest

DESIGN_USER_LAYER = """\
# ~/.omp/prereqs.yml (user layer)
version: 1
omp_plugins:             # omp plugin install <spec>
  - "@upstash/context7-pi@0.1.3"
  - "codegraph-omp@0.1.0"
marketplaces:            # omp plugin marketplace add <source>
  superpowers-marketplace: obra/superpowers-marketplace
omp_marketplace_plugins: # omp plugin install name@marketplace
  - superpowers@superpowers-marketplace
skills:                  # dotfiles-carried directories, synced to
  - backend-patterns    # ~/.omp/agent/skills/ (origin metadata: ECC;
  - coding-standards    # no registry carries them, so the dotfiles
  - frontend-patterns   # repo itself is the install source)
mcp_servers:             # merged into ~/.omp/agent/mcp.json
  chrome-devtools:
    command: npx
    args: ["-y", "chrome-devtools-mcp@latest"]
  circle-ci:
    command: npx
    args: ["-y", "@circleci/mcp-server-circleci"]
    env:
      CIRCLECI_TOKEN: "${CIRCLECI_TOKEN}"   # name reference, never a value
env:                     # name-only presence check
  - CIRCLECI_TOKEN
setup_components:        # omp setup <component>
  - python
"""


def run_selftest() -> None:
    # (a) design's user layer parses to the exact expected manifest
    m = parse_manifest(DESIGN_USER_LAYER, "design-user.yml")
    assert m["version"] == 1, m
    assert m["omp_plugins"] == ["@upstash/context7-pi@0.1.3", "codegraph-omp@0.1.0"], m["omp_plugins"]
    assert m["marketplaces"] == {"superpowers-marketplace": "obra/superpowers-marketplace"}, m["marketplaces"]
    assert m["omp_marketplace_plugins"] == ["superpowers@superpowers-marketplace"], m["omp_marketplace_plugins"]
    assert m["skills"] == ["backend-patterns", "coding-standards", "frontend-patterns"], m["skills"]
    assert m["mcp_servers"]["chrome-devtools"] == {
        "command": "npx",
        "args": ["-y", "chrome-devtools-mcp@latest"],
    }, m["mcp_servers"]
    assert m["mcp_servers"]["circle-ci"] == {
        "command": "npx",
        "args": ["-y", "@circleci/mcp-server-circleci"],
        "env": {"CIRCLECI_TOKEN": "${CIRCLECI_TOKEN}"},
    }, m["mcp_servers"]
    assert m["env"] == ["CIRCLECI_TOKEN"], m["env"]
    assert m["setup_components"] == ["python"], m["setup_components"]
    assert m["clis"] == {}, m["clis"]

    # (b) malformed (truncated mid-indent) raises ManifestError naming file and line
    bad = "mcp_servers:\n  chrome-devtools:\n    command: npx\n    args: [\"-y\"\n"
    try:
        parse_manifest(bad, "bad.yml")
    except ManifestError as exc:
        msg = str(exc)
        assert "bad.yml" in msg and any(ch.isdigit() for ch in msg), msg
    else:
        raise AssertionError("malformed manifest did not raise")

    # unknown section rejected
    try:
        parse_manifest("version: 1\nbogus_section:\n  - x\n", "bad2.yml")
    except ManifestError as exc:
        assert "bogus_section" in str(exc), exc
    else:
        raise AssertionError("unknown section did not raise")

    # (c) additive merge: user plugins + project CLI both present
    u = {"version": 1, "omp_plugins": ["a"], "clis": {}}
    p = {"version": 1, "omp_plugins": ["b"], "clis": {"openspec": {"check": "openspec --version"}}}
    merged = merge_manifests(u, p)
    assert sorted(merged["omp_plugins"]) == ["a", "b"], merged
    assert merged["clis"] == {"openspec": {"check": "openspec --version"}}, merged

    # (d) same-name project entry overrides user entry
    u2 = {"version": 1, "clis": {"git": {"check": "user-check", "install_macos": "user-install"}}}
    p2 = {"version": 1, "clis": {"git": {"check": "proj-check", "install_macos": "brew install git"}}}
    merged2 = merge_manifests(u2, p2)
    assert merged2["clis"]["git"]["check"] == "proj-check", merged2

    # (e) project=None returns user manifest unchanged
    u3 = {"version": 1, "omp_plugins": ["only-user"], "clis": {}}
    assert merge_manifests(u3, None) is u3

    # (f) list sections dedupe by value on merge
    u4 = {"version": 1, "omp_plugins": ["pkg@1.0", "other"], "clis": {}}
    p4 = {"version": 1, "omp_plugins": ["pkg@1.0", "third"], "clis": {}}
    merged4 = merge_manifests(u4, p4)
    assert merged4["omp_plugins"] == ["pkg@1.0", "other", "third"], merged4


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        run_selftest()
        print("selftest ok")
        return 0
    print("error: no mode selected (use --check, --selftest, ...)")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
