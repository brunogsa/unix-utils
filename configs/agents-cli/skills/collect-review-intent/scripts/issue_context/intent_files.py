"""Read and write the files of the intent directory: the
intent .md files, the manifest, the broken-ref finding, and
the two JSON files that carry state between the first and
second pass."""

import json
from pathlib import Path

from issue_context.fetchers import TRACKERS
from issue_context.intent_fetch import ISSUE_KEY, IntentFetchError

FAILED_SOURCES_FILE = "failed-sources.json"
FETCHED_TICKETS_FILE = "fetched-tickets.json"
BROKEN_REFS_FILE = "broken-refs.md"
BROKEN_REF_SEVERITY = "🟡 [Recommended]"


def write_intent_file(intent_dir, name, text):
    root = Path(intent_dir)
    path = root / name
    try:
        root.mkdir(parents=True, exist_ok=True)
        if path.resolve().parent != root.resolve():
            raise IntentFetchError(
                f"{name} would land outside {root}"
            )
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise IntentFetchError(f"cannot write {path}: {error}") from error


def pr_markdown(pr, heading):
    lines = [f"# {heading}: {pr.get('title') or ''}", "",
             pr.get("body") or ""]
    if pr.get("branch"):
        lines += ["", f"Branch: {pr['branch']}"]
    return "\n".join(lines) + "\n"


def _first_commentable_line(path):
    """Return the first line of commentable-lines.txt, or None
    when there is no file or it lists nothing."""
    if not path:
        return None
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    return next((line.strip() for line in lines if line.strip()), None)


def _broken_ref_finding(key, anchor):
    return (
        f"## {BROKEN_REF_SEVERITY} {key}\n\n"
        f"Anchor: {anchor or 'none (no commentable line)'}\n\n"
        f"**{BROKEN_REF_SEVERITY}**\n\n"
        f"Este comentário diz respeito ao PR como um todo. "
        f"Não encontrei ou não tenho acesso ao ticket {key} que o PR "
        f"referencia.\n\n"
        f"**Sugestão**\n\n"
        f"Confira se a chave está correta e se o tracker está "
        f"acessível.\n\n"
        f"**Trade-off de não fazer**\n\n"
        f"- [-] O contexto de negócio do ticket fica fora da "
        f"revisão.\n\n"
        f"- [+] Nenhuma mudança no PR.\n"
    )


def write_broken_refs(intent_dir, keys, commentable_lines):
    """Write one PT-BR finding per linked ref nobody knows."""
    if not keys:
        return
    anchor = _first_commentable_line(commentable_lines)
    text = "\n".join(_broken_ref_finding(key, anchor) for key in keys)
    write_intent_file(intent_dir, BROKEN_REFS_FILE, text)


def replace_failed_sources(intent_dir, failures):
    path = Path(intent_dir) / FAILED_SOURCES_FILE
    if failures:
        write_intent_file(
            intent_dir, FAILED_SOURCES_FILE,
            json.dumps(failures, indent=2) + "\n",
        )
    elif path.exists():
        path.unlink()


def read_fetched_tickets(intent_dir):
    path = Path(intent_dir) / FETCHED_TICKETS_FILE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(
            f"no first pass in {intent_dir}: cannot read {path}: {error}"
        ) from error


def read_failed_sources(intent_dir):
    path = Path(intent_dir) / FAILED_SOURCES_FILE
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def load_manifest(path):
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
        manifest["pr"]
        _check_manifest_keys(manifest)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"unreadable manifest {path}: {error}") from error
    return manifest


def _check_manifest_keys(manifest):
    """Raise ValueError naming the first ticket entry that is
    not a [tracker, plain issue key] pair."""
    lists = [manifest.get("tickets", [])]
    lists += [p.get("tickets", []) for p in manifest.get("parents", [])]
    for tracker, key in (entry for tickets in lists for entry in tickets):
        if tracker not in TRACKERS or not ISSUE_KEY.fullmatch(key.upper()):
            raise ValueError(f"not a plain issue key: {key!r}")
