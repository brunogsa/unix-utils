#!/usr/bin/env python3
import re
import sys
from html.parser import HTMLParser
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

GITHUB_FILE = re.compile(r"/[^/]+/[^/]+/blob/[0-9a-fA-F]{40}/[^/].*")
LINE_RANGE = re.compile(r"L([1-9][0-9]*)-L([1-9][0-9]*)")
BARE_URL = re.compile(r"\b(?:https?|file)://[^\s<>\"']+", re.IGNORECASE)


def print_help():
    print("""Usage: check-document-links.py <document.md | ->

Read a spec or plan from a file or stdin (-). Print nonportable links to stdout.
Use document anchors, public HTTP(S) URLs or GitHub file links with a full
commit SHA and line range. This offline check cannot confirm remote access.
Exit 0 for no findings, 1 for rejected links, 2 for invalid input.""")


class LinkAuditMarkdown(MarkdownIt):
    def validateLink(self, url):
        return True


def srcset_urls(value):
    remaining = value
    while fields := remaining.lstrip(", \t\n\r\f").split(maxsplit=1):
        url = fields[0]
        yield url.rstrip(",")
        if len(fields) == 1:
            break
        remaining = fields[1] if url.endswith(",") else fields[1].partition(",")[2]


class HtmlLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"href", "src"}:
                self.targets.append(value or "")
            elif key == "srcset" and tag in {"img", "source"}:
                self.targets.extend(srcset_urls(value or ""))


def inline_targets(token):
    if token.type == "link_open":
        yield token.attrs["href"]
    elif token.type == "image":
        yield token.attrs["src"]
    elif token.type == "html_inline":
        links = HtmlLinks()
        links.feed(token.content)
        yield from links.targets
    elif token.type == "text":
        for match in BARE_URL.finditer(token.content):
            yield match.group().rstrip(".,;:!?)]}")


def document_links(text):
    markdown = LinkAuditMarkdown("commonmark").enable("table").disable("html_block")
    env = {}
    blocks = markdown.parse(text, env)
    for reference in env.get("references", {}).values():
        yield reference["map"][0] + 1, reference["href"]
    for block in blocks:
        if not block.children:
            continue
        line = block.map[0] + 1
        for token in block.children:
            for target in inline_targets(token):
                yield line, target
            if token.type in {"softbreak", "hardbreak"}:
                line += 1


def public_host(host):
    try:
        address = ip_address(host)
    except ValueError:
        return (
            "." in host
            and not host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa"))
            and not host.rsplit(".", 1)[-1].isdigit()
        )
    return address.is_global and not address.is_multicast


def pinned_file(path, fragment):
    lines = LINE_RANGE.fullmatch(fragment)
    return bool(GITHUB_FILE.fullmatch(path) and lines and int(lines[1]) <= int(lines[2]))


def github_source(host, path):
    if host in {"github.com", "www.github.com"}:
        return bool(re.match(r"/[^/]+/[^/]+/(blob|raw|tree|blame)/", path))
    if host == "api.github.com":
        return bool(re.match(r"/repos/[^/]+/[^/]+/(contents|git/blobs)/", path))
    return host in {"raw.githubusercontent.com", "raw.github.com"}


def link_issue(target):
    if target.startswith("#") and len(target) > 1:
        return None
    link = urlsplit(target)
    host = unquote(link.hostname or "").lower().rstrip(".")
    if link.scheme not in {"http", "https"} or not public_host(host) or link.port == 0:
        return "use a public URL or a document anchor"
    path = unquote(link.path)
    if github_source(host, path) and not (host == "github.com" and pinned_file(path, link.fragment)):
        return "use a GitHub blob link with a full commit SHA and #Lstart-Lend"
    return None


def main(args):
    if args in (["--help"], ["-h"]):
        print_help()
        return 0
    if len(args) != 1 or (args[0].startswith("-") and args[0] != "-"):
        print("Expected a file or -. See --help.", file=sys.stderr)
        return 2
    source = args[0]
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 2
    rejected = set()
    for line, target in document_links(text):
        if re.match(r"(?i)^https?://[^/?#]*@", target):
            target = "[URL with credentials]"
        try:
            issue = link_issue(target)
        except ValueError:
            issue = "invalid URL"
        if issue and target not in rejected:
            print(f"{source}:{line}: {issue}: {target.partition('?')[0]}")
            rejected.add(target)
    return int(bool(rejected))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
