import json
import re
from hashlib import sha256
from pathlib import Path

from rehearsal_delivery import index_by, match, require
from rehearsal_worker import SKILLS


VISIBLE = ("implement", "git-worktrees")
HIDDEN = ("swarm", "dispatch-and-verify-agent")
SELECTIONS = {
    "codex-all": SKILLS,
    "claude-none": (),
    "claude-swarm": ("swarm",),
    "claude-dispatch": ("dispatch-and-verify-agent",),
    "claude-all": SKILLS,
}
CLIENT_HOME = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR"}


def check_selection(*, request, names, skills):
    client = request["client"]
    environment = request["environment"]
    home = Path(environment["HOME"])
    require(condition=home.is_absolute() and ".." not in home.parts, rule=f"{client} requires an isolated home")
    root = home / f".{client}"
    match(field=f"{client} home", actual=environment[CLIENT_HOME[client]], expected=str(root))
    match(field=f"{client} cwd", actual=request["cwd"], expected=str(home.parent / "work"))
    selected = {
        name: {"path": str(root / "skills" / name / "SKILL.md"), "resolved": skills[name]["resolved"],
               "sha256": skills[name]["sha256"]} for name in names
    }
    match(field=f"{client} selected skills", actual=request["selected"], expected=selected)
    return root


def verify_process(*, probe, client, version):
    request = probe["input"]
    match(field=client, actual=request["client"], expected=client)
    require(condition=isinstance(version, str) and version.strip(), rule=f"{client} version missing")
    match(field=f"{client} version", actual=request["version"], expected=version)
    match(field=f"{client} version diagnostics", actual=request["versionStderr"], expected="")
    match(field=f"{client} diagnostics", actual=probe["stderr"], expected="")
    pid = probe["exit"]["pid"]
    require(condition=type(pid) is int and pid > 0, rule=f"{client} requires a process id")
    match(field=f"{client} exit", actual=probe["exit"], expected={"pid": pid, "exit": 0})


def codex_requests(cwd):
    return [
        {"method": "initialize", "id": 1, "params": {"clientInfo": {
            "name": "offline_discovery", "title": "Local skill discovery", "version": "1",
        }, "capabilities": {"experimentalApi": True}}},
        {"method": "initialized", "params": {}},
        {"method": "skills/list", "id": 2, "params": {"cwds": [cwd], "forceReload": True}},
        {"method": "hooks/list", "id": 3, "params": {"cwds": [cwd]}},
    ]


def client_args(*, command, executable):
    require(condition=isinstance(command, list), rule=f"{executable} requires an argument list")
    start = 1
    if command[0] == "/usr/bin/sandbox-exec":
        start = 8
        match(field="sandbox executable", actual=command[4], expected="BIN=" + command[7])
        require(condition="(deny default)" in command[6], rule=f"{executable} requires an isolated sandbox")
    binary = Path(command[start - 1])
    require(condition=binary.is_absolute() and executable in binary.parts, rule=f"{executable} executable path")
    return command[start:]


def verify_codex_args(command):
    args = client_args(command=command, executable="codex")
    match(field="codex command", actual=args[:8], expected=[
        "app-server", "--stdio", "--disable", "hooks", "--disable", "plugins", "--disable", "remote_plugin",
    ])
    for flag, value in zip(args[8::2], args[9::2], strict=True):
        match(field="codex option", actual=flag, expected="-c")
        require(condition=re.fullmatch(r'analytics.enabled=false|(?:cli_auth_credentials|mcp_oauth_credentials)_store="file"'
                             r'|mcp_servers\.[\w-]+\.enabled=false', value), rule="codex requires offline options")


def codex_replies(rows):
    replies = {}
    for row in rows:
        if "method" in row:
            match(field="codex notification", actual=row["method"], expected="remoteControl/status/changed")
            match(field="codex remote control", actual=row["params"]["status"], expected="disabled")
            require(condition="id" not in row and "error" not in row, rule="codex unexpected response")
            continue
        key = row["id"]
        require(condition=type(key) is int and key not in replies and "error" not in row, rule="codex requires unique responses")
        replies[key] = row["result"]
    match(field="codex reply ids", actual=sorted(replies), expected=[1, 2, 3])
    return replies


def codex_sources(*, entries, skills, home):
    inventory = index_by(rows=entries, key="name", field="codex skills")
    users = {}
    for name, entry in inventory.items():
        match(field=f"codex enabled {name}", actual=entry["enabled"], expected=True)
        match(field=f"codex plugin {name}", actual=entry["pluginId"], expected=None)
        if entry["scope"] == "system":
            system = home / "skills" / ".system"
            require(condition=Path(entry["path"]).is_relative_to(system) and name not in skills, rule=f"codex system skill {name}")
            continue
        match(field=f"codex scope {name}", actual=entry["scope"], expected="user")
        users[name] = entry["path"]
    match(field="codex user skills", actual=users, expected={name: source["resolved"] for name, source in skills.items()})
    return {name: skills[name]["sha256"] for name in users}


def compare_codex(*, probe, skills, home):
    request = probe["input"]
    cwd = request["cwd"]
    verify_codex_args(request["command"])
    match(field="codex requests", actual=request["requests"], expected=codex_requests(cwd))
    replies = codex_replies(probe["stdout"])
    match(field="codex home", actual=replies[1]["codexHome"], expected=str(home))
    version = request["version"].removeprefix("codex-cli ")
    require(condition=replies[1]["userAgent"].startswith(f"offline_discovery/{version} "), rule="codex app version mismatch")
    match(field="codex hooks", actual=replies[3], expected={"data": [{"cwd": cwd, "hooks": [], "warnings": [], "errors": []}]})
    skills_list = replies[2]["data"][0]["skills"]
    match(field="codex discovery", actual=replies[2], expected={"data": [{"cwd": cwd, "skills": skills_list, "errors": []}]})
    return codex_sources(entries=skills_list, skills=skills, home=home)


def claude_reply(probe):
    request = probe["input"]
    match(field="claude requests", actual=request["requests"], expected=[{
        "type": "control_request", "request_id": "discovery",
        "request": {"subtype": "initialize", "hooks": {}, "sdkMcpServers": []},
    }])
    envelope, = probe["stdout"]
    match(field="claude control", actual=envelope["type"], expected="control_response")
    control = envelope["response"]
    match(field="claude response", actual=control["subtype"], expected="success")
    match(field="claude request id", actual=control["request_id"], expected="discovery")
    reply = control["response"]
    match(field="claude pid", actual=reply["pid"], expected=probe["exit"]["pid"])
    match(field="claude version", actual=reply["claude_code_version"] + " (Claude Code)", expected=request["version"])
    return reply["commands"]


def claude_commands(*, commands, names):
    inventory = index_by(rows=commands, key="name", field="claude commands")
    user = []
    for name, entry in inventory.items():
        if entry.get("builtin") is True:
            require(condition=name not in SKILLS and entry.get("source") in (None, "workflow"),
                    rule=f"claude conflicting builtin {name}")
        else:
            match(field=f"claude source {name}", actual=entry["source"], expected="user")
            user.append(name)
    match(field="claude visible commands", actual=sorted(user), expected=sorted(set(VISIBLE).intersection(names)))
    return user


def claude_log(*, debug, home, count):
    loading = f"user={home}/skills, project=[]"
    loaded = (f"Loaded {count} unique skills ({count} unconditional, 0 conditional, managed: 0, user: {count}, "
              "project: 0, additional: 0, legacy commands: 0)")
    returned = f"getSkills returning: {count} skill dir commands, 0 plugin skills, "
    diagnostics = []
    missing_config = (f"[ERROR] Failed to save config with lock: Error: ENOENT: no such file or directory, "
                      f"lstat '{home}/.claude.json'")
    for line in debug.splitlines():
        if line.endswith(missing_config):
            continue
        require(condition=not re.search(r"\[(ERROR|WARN)\].*(skill|plugin|discovery)", line, re.I),
                rule="claude reported a skill discovery error")
        if re.search(r"Loading skills from:|Loaded \d+ unique skills|getSkills returning:", line):
            diagnostics.append(line.partition("[DEBUG] ")[2])
    require(condition=len(diagnostics) == 3, rule="claude requires one complete skill discovery log")
    require(condition=diagnostics[0].startswith("Loading skills from: managed=") and diagnostics[0].endswith(", " + loading),
            rule="claude effective sources must match the isolated home")
    match(field="claude skill count", actual=diagnostics[1], expected=loaded)
    require(condition=re.fullmatch(returned + r"\d+ bundled skills, \d+ builtin plugin skills", diagnostics[2]),
            rule="claude command count must match skill discovery")


def compare_claude(*, probe, home, names):
    request = probe["input"]
    args = client_args(command=request["command"], executable="claude")
    match(field="claude command", actual=args, expected=[
        "--print", "--verbose", "--input-format", "stream-json", "--output-format", "stream-json",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--setting-sources", "user", "--tools", "",
        "--no-session-persistence", "--debug-file", str(home.parent.parent / "debug.log"),
    ])
    commands = claude_reply(probe)
    claude_log(debug=probe["debug"], home=home, count=len(names))
    return claude_commands(commands=commands, names=names)


def managed_source(*, label, probe):
    if label == "codex-all":
        return None
    sources = re.findall(r"\[DEBUG\] Loading skills from: managed=(.+?), user=", probe["debug"])
    require(condition=len(sources) == 1, rule=f"discovery {label} requires one managed source")
    path = Path(sources[0])
    require(condition=path.is_absolute() and ".." not in path.parts, rule=f"discovery {label} requires an absolute managed source")
    return sources[0]


def compare_approvals(*, plan, probes):
    approvals = plan.get("discovery")
    require(condition=isinstance(approvals, dict), rule="discovery approvals are required")
    difference = approvals.keys() ^ SELECTIONS.keys()
    require(condition=not difference, rule=f"discovery approvals differ for {sorted(difference)}")
    match(field="discovery captures", actual=sorted(probes), expected=sorted(SELECTIONS))
    for label, probe in probes.items():
        receipt = approvals[label]
        require(condition=isinstance(receipt, dict), rule=f"discovery {label} requires an approval")
        raw = json.dumps(probe, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        fields = {
            "run": plan["run"], "stage": plan["stage"], "commit": plan["commit"],
            "command": probe["input"]["command"], "managed": managed_source(label=label, probe=probe),
            "sha256": sha256(raw.encode("utf-8")).hexdigest(),
        }
        for key, value in fields.items():
            require(condition=key in receipt, rule=f"discovery {label} missing {key}")
            match(field=f"discovery {label} {key}", actual=value, expected=receipt[key])
        match(field=f"discovery {label} fields", actual=sorted(receipt), expected=sorted(fields))


def compare_discovery(*, probes, versions, skills):
    match(field="discovery inventory", actual=sorted(probes), expected=sorted(SELECTIONS))
    homes, pids, counts = set(), set(), {}
    codex = {}
    visible = []
    for label, names in SELECTIONS.items():
        client = label.split("-")[0]
        probe = probes[label]
        verify_process(probe=probe, client=client, version=versions[client])
        root = check_selection(request=probe["input"], names=names, skills=skills)
        homes.add(root.parent)
        pids.add(probe["exit"]["pid"])
        if client == "codex":
            codex = compare_codex(probe=probe, skills=skills, home=root)
        else:
            commands = compare_claude(probe=probe, home=root, names=names)
            counts[label] = len(names)
            visible.extend(commands)
    require(condition=len(homes) == len(pids) == len(probes), rule="discovery needs unique homes and processes")
    return {"codex": codex, "claude": {"visible": visible, "hidden": list(HIDDEN), "counts": counts}}
