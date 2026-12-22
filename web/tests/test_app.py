"""Server tests with a scripted model and the real Python toolchain (tests really run).

These check the website's plumbing: sign-in, the WebSocket protocol, files, pause, save and resume, grading,
the monthly limit. Whether a real model behaves well is checked by tools/e2e/web_session.py instead.
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from mockinterviewer.formats import get as get_format
from mockinterviewer.llm.base import Completion

DRAFT = {
    "title": "Sum of list", "summary": "Add up a list of numbers.",
    "statement": ("# Sum of list\nA small helper for a budgeting app.\n\n## Task\n- Implement `total(xs)`, returning the sum "
                  "of the numbers in `xs`.\n\n## Interface\n```python\ndef total(xs: list[int]) -> int: ...\n```\n\n"
                  "## Examples\n### Example 1\n**Input:** [1, 2]\n**Output:** 3\n**Explanation:** 1 + 2.\n"
                  "### Example 2\n**Input:** []\n**Output:** 0\n**Explanation:** nothing to add.\n## Constraints\n- Up to 1,000 numbers.\n"),
    "starter_files": {"total.py": "def total(xs):\n    return -1\n",
                      "test_total.py": "import unittest\nfrom total import total\n\n\nclass T(unittest.TestCase):\n"
                                       "    def test_two(self):\n        self.assertEqual(total([1, 2]), 3)\n\n"
                                       "    def test_empty(self):\n        self.assertEqual(total([]), 0)\n"},
    "solution_files": {"total.py": "def total(xs):\n    return sum(xs)\n"},
    "hidden_tests": [{"what": what, "code": "import unittest\nfrom total import total\n\n\nclass H(unittest.TestCase):\n"
                                            f"    def test_it(self):\n        self.assertEqual(total({xs}), {want})\n"}
                     for what, xs, want in [("One number", "[7]", 7), ("Negative numbers", "[-2, -3]", -5),
                                            ("Numbers that cancel out", "[4, -4]", 0), ("A long list", "list(range(1000))", 499500)]],
}


def card_for(kind: str) -> dict:
    rubric = get_format(kind).rubric
    return {"overall": 3, "verdict": "Lean hire", "next_focus": "Test edge cases first.",
            "scores": {k: {"score": 3, "evidence": f"evidence for {k}"} for k in rubric},
            "strengths": ["Clear plan"], "gaps": [{"tag": "testing", "detail": "Late tests.", "fix": "Test first."}]}


class ScriptedModel:
    def __init__(self, role: str):
        self.role, self.label = role, f"scripted {role}"

    def complete(self, system, messages, tools=None):
        if self.role == "generator":
            return Completion(json.dumps(DRAFT))
        if self.role == "grader":
            return Completion(json.dumps(card_for("coding")))
        return Completion("Hello! Let's start with Clarify. What questions do you have?")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MI_SECRET", "test-secret-test-secret")
    monkeypatch.setenv("MI_ACCESS_CODE", "letmein")
    monkeypatch.setenv("MI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MI_MONTHLY_LIMIT", "2")
    monkeypatch.setenv("MI_SECURE_COOKIE", "0")
    monkeypatch.setenv("MI_PROVIDER", "bridge")
    monkeypatch.setenv("MI_BRIDGE_DIR", str(tmp_path / "bridge"))
    import mockweb.hub as hub
    monkeypatch.setattr(hub, "make_client", ScriptedModel)
    from mockweb.app import create_app
    with TestClient(create_app()) as c:
        yield c


class Socket:
    """Request/response over the page's WebSocket, collecting pushed events on the way."""

    def __init__(self, ws):
        self.ws, self.n, self.events = ws, 0, []

    def call(self, method, params=None):
        self.n += 1
        self.ws.send_json({"id": self.n, "method": method, "params": params or {}})
        while True:
            msg = self.ws.receive_json()
            if "event" in msg:
                self.events.append(msg["event"])
            elif msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]

    def wait_event(self, kind, timeout=10, where=lambda e: True):
        end = time.time() + timeout
        while time.time() < end:
            for e in self.events:
                if e.get("type") == kind and where(e):
                    self.events.remove(e)
                    return e
            self.events.append(self.ws.receive_json().get("event") or {})
        raise TimeoutError(kind)


def login(client, name="Ana"):
    r = client.post("/api/login", json={"name": name, "code": "letmein"})
    assert r.status_code == 200
    return r.json()["user"]


def test_sign_in_needs_the_invite_code(client):
    assert client.post("/api/login", json={"name": "Ana", "code": "nope"}).status_code == 401
    assert client.get("/api/me").json()["user"] is None
    assert login(client) == "ana"
    assert client.get("/api/me").json()["user"] == "ana"


def test_socket_refuses_strangers(client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws") as ws:
            ws.receive_json()


def test_whole_interview(client):
    login(client)
    with client.websocket_connect("/api/ws") as raw:
        s = Socket(raw)
        info = s.call("init")
        assert info["user"] == "ana" and info["saved"] is None and info["usage"]["left"] == 2
        assert any(l["name"] == "Python" and l["available"] for l in info["languages"])

        pv = s.call("generate", {"kind": "coding", "language": "Python", "topics": ["Arrays & strings"], "minutes": 30})
        assert pv["title"] == "Sum of list" and "folder" not in pv and "total(xs)" in pv["problem"]
        assert any(e["type"] == "gen" and e["status"] == "done" for e in s.events)

        iv = s.call("start", {"id": pv["id"], "style": "friendly"})
        assert [f["path"] for f in iv["files"]] == ["total.py", "test_total.py"]
        assert "Sum of list" in iv["problem"]
        assert s.wait_event("message")["text"].startswith("Hello")

        with pytest.raises(RuntimeError):
            s.call("file.save", {"path": "../../escape.py", "content": "x"})
        with pytest.raises(RuntimeError):
            s.call("file.save", {"path": "PROBLEM.md", "content": "x"})

        assert "fail" in s.call("runTests").lower()
        s.call("file.save", {"path": "total.py", "content": "def total(xs):\n    return sum(xs)\n"})
        summary = s.call("runTests")
        ev = s.wait_event("tests", where=lambda e: e["passed"] > 0)
        assert ev["ok"] and ev["passed"] == 2, summary

        s.call("notes", {"text": "sum() handles the empty list"})
        s.call("pause")
        assert s.wait_event("state", where=lambda e: e["state"]["paused"])
        s.call("resume")
        s.call("nextStage")

        saved = s.call("saveForLater")
        assert saved["title"] == "Sum of list" and "folder" not in saved
        assert s.call("init")["saved"]["title"] == "Sum of list"

        back = s.call("resumeSaved")
        assert back["state"]["paused"] and back["files"][0]["content"].startswith("def total(xs):\n    return sum")
        s.call("resume")

        card = s.call("end")
        assert card["overall"] == 3 and card["verdict"] == "Lean hire"
        assert card["hidden_tests"]["passed"] == 4 and card["hidden_tests"]["total"] == 4
        sc = s.wait_event("scorecard")
        assert "path" not in sc
        report = s.call("report")
        assert report["name"].endswith(".md") and "Lean hire" in report["markdown"]
        assert s.call("init")["saved"] is None


def test_monthly_limit(client):
    login(client)
    with client.websocket_connect("/api/ws") as raw:
        s = Socket(raw)
        s.call("generate", {"language": "Python"})
        s.call("generate", {"language": "Python"})
        with pytest.raises(RuntimeError, match="all 2 questions"):
            s.call("generate", {"language": "Python"})


def test_people_are_kept_apart(client):
    login(client, "Ana")
    with client.websocket_connect("/api/ws") as raw:
        s = Socket(raw)
        s.call("start", {"id": s.call("generate", {"language": "Python"})["id"]})
        s.call("saveForLater")
    login(client, "Ben")
    with client.websocket_connect("/api/ws") as raw:
        s = Socket(raw)
        assert s.call("init")["saved"] is None
