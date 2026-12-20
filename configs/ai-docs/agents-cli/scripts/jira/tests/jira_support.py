"""A local fake Jira server and a runner for jira.py, shared by
the suites in this directory.

Nothing here reaches a live Jira: every request goes to an
http.server bound to 127.0.0.1 on a random port.
"""

import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from python_cli import run_with_fresh_package

JIRA_PY = Path(__file__).resolve().parent.parent / "jira.py"

FAKE_EMAIL = "reviewer@example.com"
FAKE_TOKEN = "fake-token-not-a-secret"

NOT_FOUND_BODY = json.dumps(
    {"errorMessages": ["Issue does not exist or you do not have permission to see it."], "errors": {}}
)


class FakeJira:
    """Serves canned (status, body) replies per (method, path)
    and records every request it receives."""

    def __init__(self):
        self.routes = {}
        self.requests = []
        self.locations = {}
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler_class())
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()

    def redirect(self, method, path, location):
        """Answer method + path with a 302 pointing at
        location."""
        self.locations[(method, path)] = location
        self.reply(method, path, 302, "")

    def reply(self, method, path, status=200, body=""):
        """Answer method + path (query string included) with
        status and body; a dict or list body is sent as JSON."""
        self.replies(method, path, [(status, body)])

    def replies(self, method, path, answers):
        """Answer successive requests to method + path with each
        (status, body) in turn, repeating the last one."""
        self.routes[(method, path)] = [
            (status, body if isinstance(body, str) else json.dumps(body)) for status, body in answers
        ]

    def _next_answer(self, method, path):
        answers = self.routes.get((method, path), [(404, NOT_FOUND_BODY)])
        return answers.pop(0) if len(answers) > 1 else answers[0]

    def bodies(self, method, path):
        """The parsed JSON bodies sent to method + path, in
        order."""
        return [json.loads(r["body"]) for r in self.requests if (r["method"], r["path"]) == (method, path)]

    def _handler_class(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def _answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                fake.requests.append({
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers.items()),
                    "body": self.rfile.read(length).decode("utf-8"),
                })
                status, text = fake._next_answer(self.command, self.path)
                payload = text.encode("utf-8")
                self.send_response(status)
                location = fake.locations.get((self.command, self.path))
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = do_PUT = do_DELETE = _answer

        return Handler


def jira_env(home, url):
    """An allowlisted child environment: PATH, a private HOME
    and fake Jira credentials, so no caller credential or proxy
    setting reaches the child."""
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "JIRA_URL": url,
        "JIRA_EMAIL": FAKE_EMAIL,
        "JIRA_API_TOKEN": FAKE_TOKEN,
    }


def closed_port_url():
    """A 127.0.0.1 URL whose port was just released, so a
    connection to it is refused."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def run_jira(env, *args, stdin=""):
    """Run jira.py through its shebang and return the completed
    process with text stdout and stderr."""
    return subprocess.run(
        [str(JIRA_PY), *args], input=stdin, capture_output=True, text=True, env=env, timeout=30,
    )


def run_jira_in_process(env, *args, stdin=""):
    return run_with_fresh_package("jira_cli", JIRA_PY, *args, stdin=stdin, env=env)
