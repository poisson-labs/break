"""A stand-in of the seam another runner records and replays a conversation through, written from its wire alone and
sharing no code with it (F-seam). It runs inside a child Python, under the loopback guard (`tests/_loopback`).

**The gateway.** `Gateway(mode)` serves on 127.0.0.1 and keeps one tape: a list of exchanges, each
`{"kind": "model" | "tool", "request": ..., "response": ...}`. Three routes: `/open` opens a conversation under a
config hash and a seed; `/model` is a model call; `/tool` is a tool host's call. In `record` mode a model call is
answered by a stand-in provider (a digest of what was asked) and a tool call by a stand-in tool host, and each is
appended to the tape. In `replay` mode each call must equal the next exchange on the tape, which is answered from it;
one that does not is a miss, answered with an error. Every request it saw is kept in `requests`.

**The rollout.** `build_rollout(root)` is built as that runner's is: building it imports nothing of the system's.
`rollout(cfg, seed)` prepares the process once (F-src's preparation, with the model client's base address and the
tool host taken from `POISSON_LABS_GATEWAY` and a placeholder key), refuses a `cfg` that is not exactly
`{"scenario": ...}`, opens the conversation with `config_hash(cfg)` and the seed, runs the agent (two lookups), and
turns an `Exception` of the agent's into an Episode with the outcome `app_error`. It carries its preparation as
`rollout.prepare`. `READ` holds what the rollout read of the two variables, each time it read them.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

VARIABLES = ("POISSON_LABS_GATEWAY", "POISSON_LABS_MODE")
READ: list[dict[str, str | None]] = []


class Gateway:
    def __init__(self, mode: str, tape: list[dict[str, Any]] | None = None) -> None:
        self.mode = mode
        self.tape: list[dict[str, Any]] = list(tape or [])
        self.position = 0
        self.missed = 0
        self.opened: list[dict[str, Any]] = []
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return None

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                status, answer = gateway.answer(self.path, body, self.headers.get("Authorization"))
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def load(self, tape: list[dict[str, Any]]) -> None:
        with self._lock:
            self.mode, self.tape, self.position, self.missed = "replay", list(tape), 0, 0
            self.opened, self.requests = [], []

    @property
    def left(self) -> int:
        return len(self.tape) - self.position if self.mode == "replay" else 0

    def answer(self, path: str, body: dict[str, Any], authorization: str | None) -> tuple[int, Any]:
        with self._lock:
            self.requests.append({"path": path, "body": body, "authorization": authorization})
            if path == "/open":
                self.opened.append(body)
                return 200, {"ok": True}
            kind = path.strip("/")
            if self.mode == "record":
                if kind == "model":
                    response = {"text": "model: " + hashlib.sha256(json.dumps(body).encode()).hexdigest()[:10]}
                else:
                    response = {"result": f"Order {body['args'].get('query')} shipped on Tuesday."}
                self.tape.append({"kind": kind, "request": body, "response": response})
                return 200, response
            if self.position < len(self.tape):
                held = self.tape[self.position]
                if held["kind"] == kind and held["request"] == body:
                    self.position += 1
                    return 200, held["response"]
            self.missed += 1
            return 599, {"error": "miss"}


def build_rollout(root: str) -> Callable[[Any, int], Any]:
    """The stand-in rollout over the system at `root`, built and not prepared."""
    src = os.path.join(root, "src")
    done: list[bool] = []

    def prepare() -> None:
        if done:
            return
        gateway = os.environ.get("POISSON_LABS_GATEWAY")
        mode = os.environ.get("POISSON_LABS_MODE")
        READ.append({"gateway": gateway, "mode": mode})
        if src not in sys.path:
            sys.path.insert(0, src)
        os.environ["MY_APP_KEY"] = "placeholder-key"
        os.environ["MY_APP_BASE"] = str(gateway)
        os.environ["MY_APP_TOOLS"] = str(gateway)
        import my_app.agent  # noqa: F401

        done.append(True)

    def rollout(cfg: Any, seed: int) -> Any:
        import urllib.request

        from poisson_prove import Episode
        from poisson_prove.store import config_hash

        rollout.prepare()  # type: ignore[attr-defined]
        if set(cfg) != {"scenario"}:
            raise ValueError(f"the setup has no key {sorted(set(cfg) - {'scenario'})}")
        gateway = os.environ["POISSON_LABS_GATEWAY"]
        READ.append({"gateway": gateway, "mode": os.environ.get("POISSON_LABS_MODE")})
        request = urllib.request.Request(gateway + "/open", headers={"Content-Type": "application/json"},
                                         data=json.dumps({"config_hash": config_hash(cfg), "seed": seed}).encode())
        urllib.request.urlopen(request, timeout=10).read()
        from my_app import agent

        try:
            answer = agent.run(cfg["scenario"], twice=True)
        except Exception as wrong:
            return Episode(outcome="app_error", t=0.0, horizon=1.0, meta={"error": type(wrong).__name__})
        return Episode(outcome="resolved", t=0.0, horizon=1.0, meta={"answer": answer})

    rollout.prepare = prepare  # type: ignore[attr-defined]
    return rollout
