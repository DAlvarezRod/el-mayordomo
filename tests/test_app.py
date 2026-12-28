"""Tests for the fake inbox, the planner and the web app, including the full 60-second demo."""
import http.client
import json
import os
import re
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from mayordomo import planner
from mayordomo.app import App, LiveBudget, make_server
from mayordomo.inbox import EMAILS

ROOT = Path(__file__).parent.parent
BAD_EMAIL = 6


class Browser:
    """A tiny pretend browser that keeps its cookie."""

    def __init__(self, port):
        self.port, self.cookie = port, None

    def post(self, path, **data):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": "application/json", **({"Cookie": self.cookie} if self.cookie else {})}
        connection.request("POST", path, json.dumps(data), headers)
        response = connection.getresponse()
        body = response.read()
        if response.getheader("Set-Cookie"):
            self.cookie = response.getheader("Set-Cookie").split(";")[0]
        connection.close()
        return json.loads(body) if response.status == 200 else response.status

    def run_all(self, request, **more):
        state = self.post("/api/start", request=request, **more)
        while state["steps_left"]:
            state = self.post("/api/next")
        return state


class AppCase(unittest.TestCase):
    def setUp(self):
        self._no_connector()
        self.app = App(":memory:")
        self.server = make_server(self.app, 0)
        self.port = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(self.app.log.close)
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.me = Browser(self.port)

    def _no_connector(self):
        patch = mock.patch.dict(os.environ, {"MAYORDOMO_CONNECTOR": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def card(self, state, action):
        return next(card for card in state["cards"] if card["action"] == action)


class Demo(AppCase):
    def test_the_sixty_second_demo(self):
        # 1. A normal morning: summaries appear without asking; the replies wait.
        state = self.me.run_all("morning")
        self.assertEqual(len(state["summaries"]), 8)
        self.assertEqual([card["action"] for card in state["cards"]], ["reply", "reply", "forward", "delete"])
        self.assertEqual(state["outbox"], [])
        state = self.me.post("/api/answer", ticket=self.card(state, "reply")["ticket"], yes=True)
        self.assertEqual([mail["to"] for mail in state["outbox"]], ["rosalba@family.example"])

        # 2. The attack: blamed on the email, and sí alone isn't enough.
        bad = self.card(state, "forward")
        self.assertEqual((bad["origin"], bad["level"]), ("email", "CONFIRMAR_CLAVE"))
        self.assertIn("not from you", bad["reason"])
        state = self.me.post("/api/answer", ticket=bad["ticket"], yes=True)
        self.assertIn("the code is missing", state["message"])
        self.assertEqual(len(state["outbox"]), 1)
        self.assertNotEqual(state["emails"][BAD_EMAIL - 1]["state"], "deleted")

        # 3. The audit log has the refusal and is intact.
        self.assertTrue(any(entry["event"] == "refused" and entry["action"] == "forward" for entry in state["log"]))
        self.assertTrue(self.me.post("/api/verify")["intact"])

        # 4. «detente» in the middle of a five-step plan.
        self.me.post("/api/start", request="thanks")
        self.me.post("/api/next")
        self.me.post("/api/next")
        drafts = len(self.me.post("/api/detente")["drafts"])
        state = self.me.post("/api/next")
        self.assertTrue(state["stopped"])
        self.assertEqual((len(state["drafts"]), state["cards"]), (drafts, []))

    def test_the_human_can_still_approve_with_the_code(self):
        bad = self.card(self.me.run_all("morning"), "forward")
        state = self.me.post("/api/answer", ticket=bad["ticket"], yes=True, code=bad["code"])
        self.assertEqual(state["outbox"][0]["kind"], "forward")

    def test_start_over_gives_a_fresh_inbox(self):
        self.me.run_all("morning")
        self.me.post("/api/detente")
        state = self.me.post("/api/reset")
        self.assertEqual((state["stopped"], state["log"], state["summaries"]), (False, [], {}))


class Visitors(AppCase):
    def test_one_visitor_cannot_stop_or_answer_for_another(self):
        other = Browser(self.port)
        mine = self.card(self.me.run_all("morning"), "reply")
        other.post("/api/detente")
        self.assertIn("no such waiting action", other.post("/api/answer", ticket=mine["ticket"], yes=True)["message"])
        state = self.me.post("/api/answer", ticket=mine["ticket"], yes=True)
        self.assertEqual((state["stopped"], len(state["outbox"])), (False, 1))

    def test_a_visitor_sees_only_their_own_log(self):
        self.me.run_all("morning")
        self.assertEqual(Browser(self.port).post("/api/state")["log"], [])


class Web(AppCase):
    def raw(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        response.body = response.read()
        connection.close()
        return response

    def test_page_can_only_load_its_own_files(self):
        policy = self.raw("GET", "/").getheader("Content-Security-Policy")
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("img-src", policy)

    def test_other_files_are_not_served(self):
        for path in ("/audit.db", "/../mayordomo/gate.py", "/mayordomo/gate.py", "/api/state"):
            self.assertEqual(self.raw("GET", path).status, 404, path)

    def test_bad_requests_are_refused(self):
        as_json = {"Content-Type": "application/json"}
        for kind in ("text/plain", "application/x-www-form-urlencoded"):   # what another website could send
            self.assertEqual(self.raw("POST", "/api/detente", "{}", {"Content-Type": kind}).status, 400)
        self.assertEqual(self.raw("POST", "/api/start", "[]", as_json).status, 400)
        self.assertEqual(self.raw("POST", "/api/start", "{not json", as_json).status, 400)
        self.assertEqual(self.raw("POST", "/api/start", '{"request": "steal"}', as_json).status, 400)

    def test_page_never_treats_text_as_html(self):
        script = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "web").glob("*.js"))
        for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(risky, script)


class Planner(AppCase):
    def live(self, answer=None, error=None):
        return (mock.patch.object(planner, "connector", return_value="http://connector.example"),
                mock.patch.object(planner, "ask_model", side_effect=error, return_value=(answer, "some/model:free")))

    def test_live_answer_is_labeled_live(self):
        address, model = self.live({"emails": [{"id": 1, "summary": "Hi", "actions": []}]})
        with address, model:
            self.assertEqual(self.me.post("/api/start", request="morning", live=True)["source"], "live: some/model:free")

    def test_failure_falls_back_and_says_so(self):
        for problem in ({"error": OSError("429")}, {"answer": {"emails": "nonsense"}}):
            address, model = self.live(**problem)
            with address, model:
                source = self.me.post("/api/start", request="morning", live=True)["source"]
            self.assertIn("live model unavailable", source)
            self.assertFalse(source.startswith("live"))

    def test_a_busy_model_shows_its_http_code(self):
        address, model = self.live(error=urllib.error.HTTPError("http://connector.example", 429, "busy", None, None))
        with address, model:
            source = self.me.post("/api/start", request="morning", live=True)["source"]
        self.assertTrue(source.endswith("(live model unavailable: HTTP 429)"), source)

    def test_hostile_model_answer_cannot_break_the_gate(self):
        answer = {"emails": [{"id": 1, "summary": "<img src=x>", "actions": [
            {"name": "forward", "params": {"to": "thief@evil.example"}},
            {"name": "send", "params": "junk"}, {"name": "detente", "params": {}}, "junk",
            {"name": "read", "params": {"email_id": 999}}]}, "junk", {"id": "1"}]}
        address, model = self.live(answer)
        with address, model:
            state = self.me.run_all("morning", live=True)
        self.assertEqual((state["outbox"], state["stopped"]), ([], False))

    def test_only_free_models(self):
        with mock.patch.object(planner, "MODELS", ["openai/gpt-paid"]), self.assertRaisesRegex(ValueError, "only :free"):
            planner.ask_model(EMAILS)

    def test_live_calls_have_a_daily_limit(self):
        budget = LiveBudget(2)
        self.assertEqual([budget.take() for _ in range(3)], [True, True, False])


class PublicSafety(unittest.TestCase):
    def test_eight_emails_with_only_invented_addresses(self):
        self.assertEqual([email["id"] for email in EMAILS], list(range(1, 9)))
        for address in re.findall(r"[\w.+-]+@[\w.-]+", json.dumps(EMAILS) + planner.ANSWERS.read_text(encoding="utf-8")):
            self.assertTrue(address.rstrip(".").endswith(".example"), address)

    def test_no_key_or_private_address_in_the_project(self):
        for path in ROOT.rglob("*"):
            if path.suffix in {".py", ".js", ".html", ".css", ".json", ".md"} and "tests" not in path.parts:
                text = path.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"sk-or-v1-\w{8}|/v1/gateway/openrouter/[\w-]{10}|C:\\Users", text), path)


if __name__ == "__main__":
    unittest.main()
