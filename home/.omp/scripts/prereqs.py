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


# ------------------------------------------------------------- classification

import json
import subprocess


def _result(section: str, name: str, state: str, detail: str = "") -> dict[str, Any]:
    return {"id": f"{section}:{name}", "section": section, "name": name, "state": state, "detail": detail}


def _split_spec(spec: str) -> tuple[str, str | None]:
    """'@scope/pkg@1.2.3' -> ('@scope/pkg', '1.2.3'); bare name -> (name, None)."""
    if spec.startswith("@"):
        rest = spec[1:]
        if "@" in rest:
            name, _, ver = rest.partition("@")
            return "@" + name, ver or None
        return spec, None
    if "@" in spec:
        name, _, ver = spec.partition("@")
        return name, ver or None
    return spec, None


def classify_plugin(spec: str, installed_name: str | None, installed_version: str | None) -> dict[str, Any]:
    name, pinned = _split_spec(spec)
    if installed_name != name:
        return _result("omp_plugins", spec, "missing", "not installed")
    if pinned is not None and installed_version != pinned:
        return _result("omp_plugins", spec, "mismatched", f"installed {installed_version}, pinned {pinned}")
    return _result("omp_plugins", spec, "satisfied", f"installed {installed_version}")


def classify_marketplace(name: str, registered: set[str]) -> dict[str, Any]:
    state = "satisfied" if name in registered else "missing"
    return _result("marketplaces", name, state, "registered" if state == "satisfied" else "not registered")


def classify_marketplace_plugin(ref: str, installed: set[str]) -> dict[str, Any]:
    state = "satisfied" if ref in installed else "missing"
    return _result("omp_marketplace_plugins", ref, state, "installed" if state == "satisfied" else "not installed")


def classify_skill(name: str, skill_md_exists: bool) -> dict[str, Any]:
    state = "satisfied" if skill_md_exists else "missing"
    return _result("skills", name, state, "SKILL.md present" if skill_md_exists else "SKILL.md absent")


def _env_value(ref: str, environ: dict[str, str]) -> str | None:
    """'${NAME}' -> environ['NAME'] (None if unset). Plain strings pass through."""
    if ref.startswith("${") and ref.endswith("}"):
        return environ.get(ref[2:-1])
    return ref


def classify_mcp_server(
    name: str,
    wanted: dict[str, Any],
    stored_servers: dict[str, Any],
    environ: dict[str, str],
) -> dict[str, Any]:
    stored = stored_servers.get(name)
    if not isinstance(stored, dict):
        return _result("mcp_servers", name, "missing", "not in mcp.json")
    if stored.get("command") != wanted.get("command") or stored.get("args") != wanted.get("args"):
        return _result("mcp_servers", name, "missing", "command/args differ")
    wanted_env = wanted.get("env") or {}
    stored_env = stored.get("env") or {}
    for key, ref in wanted_env.items():
        live = _env_value(str(ref), environ)
        if live is None or str(stored_env.get(key)) != live:
            return _result("mcp_servers", name, "missing", f"env {key} value differs (or unset)")
    return _result("mcp_servers", name, "satisfied", "config matches")


def classify_env(name: str, environ: dict[str, str]) -> dict[str, Any]:
    val = environ.get(name)
    state = "satisfied" if val else "missing"
    return _result("env", name, state, "set" if val else "unset/empty")


def classify_component(name: str, available: bool | None) -> dict[str, Any]:
    if available is None:
        return _result("setup_components", name, "missing", "omp setup --check failed")
    return _result("setup_components", name, "satisfied" if available else "missing",
                   "available" if available else "not available")


def classify_cli(name: str, exit_code: int | None) -> dict[str, Any]:
    if exit_code == 0:
        return _result("clis", name, "satisfied", "check exit 0")
    return _result("clis", name, "missing", f"check exit {exit_code}")


def classify_omp_failure(item_id: str, error: str) -> dict[str, Any]:
    section, _, name = item_id.partition(":")
    return _result(section or "omp_plugins", name or item_id, "missing", error)


def _run(argv: list[str], timeout: int = 30) -> tuple[int, str]:
    """Run a command; returns (exit_code, combined_output). Never raises."""
    if not argv or not argv[0]:
        return 1, "empty command"
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except (subprocess.TimeoutExpired, OSError) as exc:
        return 1, f"command failed: {exc}"


def check_all(m: dict[str, Any], cwd: Path, home: Path) -> list[dict[str, Any]]:
    """Probe live state for every manifest item. Never raises; omp failures degrade to missing."""
    results: list[dict[str, Any]] = []
    env = dict(os.environ)

    # npm + marketplace plugins in one omp call
    plugin_state: dict[str, Any] = {}
    code, out = _run(["omp", "plugin", "list", "--json"])
    if code != 0:
        for spec in m["omp_plugins"]:
            results.append(classify_omp_failure(f"omp_plugins:{spec}", f"omp plugin list failed: {out or 'exit 1'}"))
        for ref in m["omp_marketplace_plugins"]:
            results.append(classify_omp_failure(f"omp_marketplace_plugins:{ref}", f"omp plugin list failed: {out or 'exit 1'}"))
    else:
        try:
            data = json.loads(out)
            npm = {p.get("name"): p.get("version") for p in data.get("npm", []) if isinstance(p, dict)}
            mkt_names: set[str] = set()
            for p in data.get("marketplace", []):
                if isinstance(p, dict):
                    # observed shape: {"id": "<name>@<marketplace>", ...};
                    # accept a legacy name+marketplace pair as fallback
                    pid = p.get("id")
                    if pid:
                        mkt_names.add(str(pid))
                    elif p.get("name") and p.get("marketplace"):
                        mkt_names.add(f"{p['name']}@{p['marketplace']}")
            plugin_state = {"npm": npm, "marketplace": mkt_names}
        except (json.JSONDecodeError, AttributeError) as exc:
            for spec in m["omp_plugins"]:
                results.append(classify_omp_failure(f"omp_plugins:{spec}", f"omp plugin list unparsable: {exc}"))
            for ref in m["omp_marketplace_plugins"]:
                results.append(classify_omp_failure(f"omp_marketplace_plugins:{ref}", f"omp plugin list unparsable: {exc}"))
    if "npm" in plugin_state:
        for spec in m["omp_plugins"]:
            name, _ = _split_spec(spec)
            results.append(classify_plugin(spec, name if name in plugin_state["npm"] else None,
                                           plugin_state["npm"].get(name)))
    if "marketplace" in plugin_state:
        for ref in m["omp_marketplace_plugins"]:
            results.append(classify_marketplace_plugin(ref, plugin_state["marketplace"]))

    # marketplaces registry
    mktp_path = home / ".omp" / "marketplaces.json"
    registered: set[str] = set()
    if mktp_path.exists():
        try:
            mk = json.loads(mktp_path.read_text())
            registered = {mkp.get("name") for mkp in mk.get("marketplaces", []) if isinstance(mkp, dict)}
        except (json.JSONDecodeError, OSError):
            registered = set()
    for name in m["marketplaces"]:
        results.append(classify_marketplace(name, registered))

    # skills
    for name in m["skills"]:
        results.append(classify_skill(name, (home / ".omp" / "agent" / "skills" / name / "SKILL.md").is_file()))

    # mcp servers
    mcp_path = home / ".omp" / "agent" / "mcp.json"
    stored: dict[str, Any] = {}
    if mcp_path.exists():
        try:
            stored = json.loads(mcp_path.read_text()).get("mcpServers", {})
        except (json.JSONDecodeError, OSError):
            stored = {}
    for name, wanted in m["mcp_servers"].items():
        results.append(classify_mcp_server(name, wanted, stored, env))

    # env
    for name in m["env"]:
        results.append(classify_env(name, env))

    # setup components
    for name in m["setup_components"]:
        code3, out3 = _run(["omp", "setup", name, "--check", "--json"])
        available = None
        if code3 == 0:
            try:
                available = bool(json.loads(out3).get("available"))
            except json.JSONDecodeError:
                available = None
        results.append(classify_component(name, available))

    # clis
    for name, entry in m["clis"].items():
        check_cmd = str(entry.get("check", "")).split()
        code4, _out4 = _run(check_cmd)
        results.append(classify_cli(name, code4))

    return results


def _summary(results: list[dict[str, Any]]) -> dict[str, int]:
    s = {"satisfied": 0, "missing": 0, "mismatched": 0}
    for r in results:
        if r["state"] in s:
            s[r["state"]] += 1
    return s


def _print_table(results: list[dict[str, Any]]) -> None:
    width = max([len(r["id"]) for r in results] + [10])
    for r in results:
        print(f"{r['id']:<{width}}  {r['state']:<11}  {r['detail']}")
    s = _summary(results)
    print(f"\nsummary: {s['satisfied']} satisfied, {s['missing']} missing, {s['mismatched']} mismatched")


# ---------------------------------------------------------------- install

DOTFILES_DEFAULT = Path(__file__).resolve().parents[3]


def install_item(
    m: dict[str, Any],
    item_id: str,
    home: Path,
    dotfiles: Path,
    environ: dict[str, str] | None = None,
) -> bool:
    """Install one manifest item via its official method. True on success.

    env items are not installable: returns False (caller reports, no failure count).
    """
    env_map = dict(os.environ) if environ is None else environ
    section, _, name = item_id.partition(":")
    if not name:
        raise ManifestError(f"bad item id '{item_id}' (expected <section>:<name>)")

    if section == "omp_plugins":
        if name not in m.get("omp_plugins", []):
            raise ManifestError(f"unknown item id '{item_id}'")
        code, out = _run(["omp", "plugin", "install", name])
        if code != 0:
            print(f"    install failed: {out}", file=sys.stderr)
            return False
        return True

    if section == "marketplaces":
        if name not in m.get("marketplaces", {}):
            raise ManifestError(f"unknown item id '{item_id}'")
        source = m["marketplaces"][name]
        code, out = _run(["omp", "plugin", "marketplace", "add", str(source)])
        if code != 0 and "already exists" in (out or ""):
            # omp errors on re-adding a registered marketplace; the wanted
            # state (registered) already holds, so this is idempotent success
            return True
        if code != 0:
            print(f"    install failed: {out}", file=sys.stderr)
            return False
        return True

    if section == "omp_marketplace_plugins":
        if name not in m.get("omp_marketplace_plugins", []):
            raise ManifestError(f"unknown item id '{item_id}'")
        # ensure the marketplace source is registered first
        mkt_name = name.partition("@")[2]
        if mkt_name and mkt_name in m.get("marketplaces", {}):
            mktp = home / ".omp" / "marketplaces.json"
            registered = set()
            if mktp.exists():
                try:
                    registered = {x.get("name") for x in json.loads(mktp.read_text()).get("marketplaces", [])}
                except (json.JSONDecodeError, OSError):
                    registered = set()
            if mkt_name not in registered:
                if not install_item(m, f"marketplaces:{mkt_name}", home, dotfiles, env_map):
                    return False
        code, out = _run(["omp", "plugin", "install", name])
        if code != 0:
            print(f"    install failed: {out}", file=sys.stderr)
            return False
        return True

    if section == "skills":
        if name not in m.get("skills", []):
            raise ManifestError(f"unknown item id '{item_id}'")
        src = dotfiles / "home" / ".omp" / "agent" / "skills" / name
        dst = home / ".omp" / "agent" / "skills" / name
        if not src.is_dir():
            print(f"    install failed: skill source not found: {src}", file=sys.stderr)
            return False
        dst.mkdir(parents=True, exist_ok=True)
        code, out = _run(["rsync", "-a", str(src) + "/", str(dst) + "/"])
        if code != 0:
            print(f"    install failed: {out}", file=sys.stderr)
            return False
        return True

    if section == "mcp_servers":
        if name not in m.get("mcp_servers", {}):
            raise ManifestError(f"unknown item id '{item_id}'")
        wanted = dict(m["mcp_servers"][name])
        wanted_env = wanted.get("env") or {}
        if wanted_env:
            resolved = {}
            for key, ref in wanted_env.items():
                live = _env_value(str(ref), env_map)
                if live is None:
                    print(f"    install failed: env {ref} is not set; set it and re-run", file=sys.stderr)
                    return False
                resolved[key] = live
            wanted["env"] = resolved
        mcp_file = home / ".omp" / "agent" / "mcp.json"
        data: dict[str, Any] = {}
        if mcp_file.exists():
            try:
                data = json.loads(mcp_file.read_text())
            except (json.JSONDecodeError, OSError) as exc:
                print(f"    install failed: cannot read {mcp_file}: {exc}", file=sys.stderr)
                return False
        servers = data.get("mcpServers")
        if not isinstance(servers, dict):
            servers = {}
        servers[name] = wanted  # preserves unrelated keys
        data["mcpServers"] = servers
        mcp_file.parent.mkdir(parents=True, exist_ok=True)
        mcp_file.write_text(json.dumps(data, indent=2) + "\n")
        return True

    if section == "env":
        return False  # not installable; caller reports "manual: set <NAME>"

    if section == "setup_components":
        if name not in m.get("setup_components", []):
            raise ManifestError(f"unknown item id '{item_id}'")
        code, out = _run(["omp", "setup", name])
        if code != 0:
            print(f"    install failed: {out}", file=sys.stderr)
            return False
        return True

    if section == "clis":
        if name not in m.get("clis", {}):
            raise ManifestError(f"unknown item id '{item_id}'")
        install_cmd = str(m["clis"][name].get("install_macos", "")).strip()
        if not install_cmd:
            print(f"    install failed: no install_macos declared for clis:{name}", file=sys.stderr)
            return False
        proc = subprocess.run(install_cmd, shell=True, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            print(f"    install failed: {(proc.stdout + proc.stderr).strip()}", file=sys.stderr)
            return False
        return True

    raise ManifestError(f"unknown item id '{item_id}'")


def run_install_loop(argv: list[str]) -> int:
    """Bare/ --yes / --only install flow. Exit code = count of failed installs."""
    try:
        manifest = load_effective_manifest(Path.cwd(), Path.home())
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    results = check_all(manifest, Path.cwd(), Path.home())
    _print_table(results)

    only_ids: list[str] = []
    if "--only" in argv:
        i = argv.index("--only")
        while i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            only_ids.append(argv[i + 1])
            i += 1
    valid_ids = {r["id"] for r in results}
    for bad in only_ids:
        if bad not in valid_ids:
            print(f"error: unknown item id '{bad}'. valid ids:", file=sys.stderr)
            for vid in sorted(valid_ids):
                print(f"  {vid}", file=sys.stderr)
            return 1

    assume_yes = "--yes" in argv
    failures = 0
    acted = False
    for r in results:
        if r["state"] == "satisfied":
            continue
        if only_ids and r["id"] not in only_ids:
            continue
        acted = True
        if r["section"] == "env":
            print(f"\n{r['id']}: missing (manual: set {r['name']})")
            continue
        if not assume_yes:
            try:
                answer = input(f"\ninstall {r['id']}? [y/N] ").strip().lower()
            except EOFError:
                answer = "n"
            if answer not in ("y", "yes"):
                print(f"  skipped {r['id']}")
                continue
        print(f"  installing {r['id']} ...")
        dotfiles = DOTFILES_DEFAULT
        try:
            ok = install_item(manifest, r["id"], Path.home(), dotfiles)
        except ManifestError as exc:
            print(f"    error: {exc}", file=sys.stderr)
            ok = False
        if not ok and r["section"] != "env":
            failures += 1
        elif ok:
            print(f"  installed {r['id']}")
    if not acted:
        print("\nnothing to install")
    return failures


# ---------------------------------------------------------------- selftest

# Parser sample manifest: covers every section shape including an
# MCP env-name reference (the live v1 manifest declares only
# chrome-devtools; circle-ci here is fixture data for the env path).
DESIGN_USER_LAYER = """\
# ~/.omp/prereqs.yml (sample user layer)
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
    # (a) sample user layer parses to the exact expected manifest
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

    # ---- Task 2 classification fixtures (pure helpers, synthetic state) ----

    # (a) plugin installed at a different version than the pin -> mismatched
    r = classify_plugin("codegraph-omp@0.1.0", "codegraph-omp", "9.9.9")
    assert r["state"] == "mismatched", r
    assert "9.9.9" in r["detail"], r
    # exact pin match -> satisfied
    r2 = classify_plugin("codegraph-omp@0.1.0", "codegraph-omp", "0.1.0")
    assert r2["state"] == "satisfied", r2
    # unpinned spec -> satisfied on presence alone
    r3 = classify_plugin("codegraph-omp", "codegraph-omp", "anything")
    assert r3["state"] == "satisfied", r3

    # (b) absent plugin -> missing (absent = probe found no entry: name None;
    # a present entry always carries a version, so name+None is not a real state)
    r4 = classify_plugin("codegraph-omp@0.1.0", None, None)
    assert r4["state"] == "missing", r4

    # (c) MCP env value differs from environment value -> missing
    mcp_result = classify_mcp_server(
        "circle-ci",
        {"command": "npx", "args": ["-y", "@circleci/mcp-server-circleci"],
         "env": {"CIRCLECI_TOKEN": "${CIRCLECI_TOKEN}"}},
        {"circle-ci": {"command": "npx", "args": ["-y", "@circleci/mcp-server-circleci"],
                       "env": {"CIRCLECI_TOKEN": "stale-value"}}},
        {"CIRCLECI_TOKEN": "live-value"},
    )
    assert mcp_result["state"] == "missing", mcp_result
    assert "CIRCLECI_TOKEN" in mcp_result["detail"], mcp_result
    # equal values -> satisfied
    mcp_ok = classify_mcp_server(
        "circle-ci",
        {"command": "npx", "args": ["-y", "@circleci/mcp-server-circleci"],
         "env": {"CIRCLECI_TOKEN": "${CIRCLECI_TOKEN}"}},
        {"circle-ci": {"command": "npx", "args": ["-y", "@circleci/mcp-server-circleci"],
                       "env": {"CIRCLECI_TOKEN": "live-value"}}},
        {"CIRCLECI_TOKEN": "live-value"},
    )
    assert mcp_ok["state"] == "satisfied", mcp_ok
    # args differ -> missing
    mcp_args = classify_mcp_server(
        "chrome-devtools",
        {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"]},
        {"chrome-devtools": {"command": "npx", "args": ["-y", "chrome-devtools-mcp@0.9.0"]}},
        {},
    )
    assert mcp_args["state"] == "missing", mcp_args

    # (d) stub omp failure -> missing with error detail, not a crash
    err = classify_omp_failure("omp_plugins:some-pkg@1.0.0", "omp list failed: exit 1")
    assert err["state"] == "missing", err
    assert "exit 1" in err["detail"], err
    assert err["id"] == "omp_plugins:some-pkg@1.0.0", err

    # marketplace classification
    mk = classify_marketplace("superpowers-marketplace", {"superpowers-marketplace", "other"})
    assert mk["state"] == "satisfied", mk
    mk2 = classify_marketplace("superpowers-marketplace", set())
    assert mk2["state"] == "missing", mk2

    # marketplace plugin classification
    # (omp plugin list --json marketplace entries carry "id": "<name>@<marketplace>",
    #  no separate name/marketplace keys)
    mp3 = classify_marketplace_plugin("superpowers@superpowers-marketplace", {"superpowers@superpowers-marketplace"})
    assert mp3["state"] == "satisfied", mp3

    mp = classify_marketplace_plugin("superpowers@superpowers-marketplace", {"superpowers@superpowers-marketplace"})
    assert mp["state"] == "satisfied", mp
    mp2 = classify_marketplace_plugin("superpowers@superpowers-marketplace", set())
    assert mp2["state"] == "missing", mp2

    # env var classification
    ev = classify_env("CIRCLECI_TOKEN", {"CIRCLECI_TOKEN": "x"})
    assert ev["state"] == "satisfied", ev
    ev2 = classify_env("CIRCLECI_TOKEN", {})
    assert ev2["state"] == "missing", ev2
    ev3 = classify_env("CIRCLECI_TOKEN", {"CIRCLECI_TOKEN": ""})
    assert ev3["state"] == "missing", ev3


    # ---- Task 3 install fixtures (pure parts against scratch dirs) ----

    import tempfile

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        agent = tdp / ".omp" / "agent"
        agent.mkdir(parents=True)
        # mcp merge: adds declared server, preserves unrelated keys, resolves env refs
        mcp_file = agent / "mcp.json"
        mcp_file.write_text(json.dumps({
            "mcpServers": {
                "unrelated": {"command": "keep", "args": ["me"]}
            }
        }))
        m = {"version": 1, "mcp_servers": {"chrome-devtools": {"command": "npx", "args": ["-y", "x"]}}}
        ok = install_item(m, "mcp_servers:chrome-devtools", tdp, tdp, environ={"X": "1"})
        assert ok is True, "mcp install_item returned False"
        data = json.loads(mcp_file.read_text())
        assert data["mcpServers"]["unrelated"] == {"command": "keep", "args": ["me"]}, data
        assert data["mcpServers"]["chrome-devtools"] == {"command": "npx", "args": ["-y", "x"]}, data

        # mcp merge with env ref: resolves ${NAME} from environ into the stored file
        mcp_file.write_text(json.dumps({"mcpServers": {}}))
        m2 = {"version": 1, "mcp_servers": {"ci": {"command": "npx", "args": ["-y", "ci"], "env": {"TOK": "${MYTOK}"}}}}
        ok2 = install_item(m2, "mcp_servers:ci", tdp, tdp, environ={"MYTOK": "secret-value"})
        assert ok2 is True
        data2 = json.loads(mcp_file.read_text())
        assert data2["mcpServers"]["ci"]["env"]["TOK"] == "secret-value", data2

        # env section: not installable, returns False, no failure count
        m3 = {"version": 1, "env": ["SOMEVAR"]}
        ok3 = install_item(m3, "env:SOMEVAR", tdp, tdp, environ={})
        assert ok3 is False, "env install should report False (not installable)"

        # unknown item id: hard error
        try:
            install_item({"version": 1}, "bogus:x", tdp, tdp, environ={})
        except ManifestError:
            pass
        else:
            raise AssertionError("unknown item id did not raise")

    # cli install uses install_macos command
    with tempfile.TemporaryDirectory() as td2:
        tdp2 = Path(td2)
        m4 = {"version": 1, "clis": {"echoer": {"check": "true", "install_macos": "echo installed-ok"}}}
        ok4 = install_item(m4, "clis:echoer", tdp2, tdp2, environ={})
        assert ok4 is True, "cli install via install_macos failed"

    # ---- review-fix fixtures ----

    # empty check command: _run returns (1, reason), no exception
    code_e, out_e = _run([])
    assert code_e == 1 and "empty" in out_e, (code_e, out_e)
    code_e2, out_e2 = _run([""])
    assert code_e2 == 1 and "empty" in out_e2, (code_e2, out_e2)


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        run_selftest()
        print("selftest ok")
        return 0
    if "--check" in argv:
        try:
            manifest = load_effective_manifest(Path.cwd(), Path.home())
        except ManifestError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        results = check_all(manifest, Path.cwd(), Path.home())
        if "--json" in argv:
            print(json.dumps({"results": results, "summary": _summary(results)}, indent=2))
        else:
            _print_table(results)
        return 0
    # bare run / --yes / --only: check then (prompted) install
    return run_install_loop(argv)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        # downstream consumer (e.g. `| head`) closed the pipe early; exit 0
        sys.exit(0)
