"""Break's own errors come back whole from another process.

A worker of a process pool hands an error back pickled. Held here: a `ReapplyError`, a `ToolRefused` and a `ToolFailure`
pickled in one process and read in another have the type, the text and every field they had.
"""

from __future__ import annotations

import base64
import pickle
from pathlib import Path

from tests.reapply_support import apply_module, child, reapply


def test_an_error_read_back_from_another_process_has_its_text_and_every_field(tmp_path: Path) -> None:
    sent = child('''
import base64, json, pickle
from poisson_break.apply import ToolFailure, ToolRefused
from poisson_break.reapply import ReapplyError
errors = [ReapplyError("one line", reason="unknown change", suggestion="tool:look#1=timeout", tool="look"),
          ReapplyError("another line", reason="bad seed"),
          ToolRefused("look is off", tool="look", change="tool:look#1=error"),
          ToolRefused("look is not classed", tool="look"),
          ToolFailure("rate_limited", "too many requests"),
          ToolFailure("timeout", "no answer")]
print(json.dumps([base64.b64encode(pickle.dumps(e, protocol)).decode()
                  for protocol in range(2, pickle.HIGHEST_PROTOCOL + 1) for e in errors]))
''', cwd=tmp_path)
    refused, applied = reapply().ReapplyError, apply_module()
    whole = [
        (refused, "one line", {"reason": "unknown change", "suggestion": "tool:look#1=timeout", "tool": "look"}),
        (refused, "another line", {"reason": "bad seed", "suggestion": None, "tool": None}),
        (applied.ToolRefused, "look is off", {"tool": "look", "change": "tool:look#1=error"}),
        (applied.ToolRefused, "look is not classed", {"tool": "look", "change": None}),
        (applied.ToolFailure, "too many requests", {"kind": "rate_limited", "message": "too many requests"}),
        (applied.ToolTimeout, "no answer", {"kind": "timeout", "message": "no answer"}),
    ]
    got = [pickle.loads(base64.b64decode(one)) for one in sent]
    assert [(type(e), str(e), vars(e)) for e in got] == whole * (len(sent) // len(whole))
    assert len(sent) >= len(whole)
