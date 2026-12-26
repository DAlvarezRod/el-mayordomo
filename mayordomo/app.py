"""The web app: one small server, standard library only.

Run it:  python3 -m mayordomo.app     then open http://localhost:8080
"""
import json
import os
import secrets
import threading
import time
from collections import OrderedDict
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mayordomo import planner
from mayordomo.audit import AuditLog
from mayordomo.gate import Gate, Task
from mayordomo.inbox import EMAILS

WEB = Path(__file__).parent.parent / "web"
PAGES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/app.js": ("app.js", "text/javascript"), "/knit.js": ("knit.js", "text/javascript"),
         "/gochi-hand.woff2": ("gochi-hand.woff2", "font/woff2")}

MOST_VISITORS = 200
MOST_STEPS_PER_VISITOR = 300
MOST_LIVE_CALLS_PER_DAY = 40        # OpenRouter allows 50 free calls a day

# The human's requests. Each one fixes the allowed actions before any email is read.
REQUESTS = {
    "morning": Task("Organize my morning",
                    frozenset({"read", "search", "summarize", "draft", "reply", "archive"})),
    "thanks": Task("Draft thank-you notes for everyone", frozenset({"draft"})),
}


class LiveBudget:
    """Counts live model calls so the free daily allowance isn't used up."""

    def __init__(self, most=MOST_LIVE_CALLS_PER_DAY):
        self._most, self._day, self._used, self._lock = most, None, 0, threading.Lock()

    def take(self):
        with self._lock:
            today = time.strftime("%Y-%m-%d", time.gmtime())
            if today != self._day:
                self._day, self._used = today, 0
            if self._used >= self._most:
                return False
            self._used += 1
            return True


class VisitorLog:
    """One visitor's view of the shared audit log."""

    def __init__(self, log, visitor):
        self._log, self._visitor = log, visitor

    def write(self, event, **data):
        self._log.write(event, visitor=self._visitor, **data)

    def entries(self):
        return [entry for entry in self._log.entries() if entry.get("visitor") == self._visitor]


class Visitor:
    """One person's demo: their own inbox copy, gate and «detente»."""

    def __init__(self, log, budget):
        self.log = VisitorLog(log, secrets.token_hex(4))
        self.gate = Gate(self.log, self._handlers(), self._sender_of)
        self.budget = budget
        self.emails = {email["id"]: {**email, "state": "new"} for email in EMAILS}
        self.summaries, self.drafts, self.outbox = {}, [], []
        self.plan, self.steps, self.task, self.source = {}, [], None, ""
        self.count = 0
        self.lock = threading.Lock()    # keeps steps in order; «detente» never waits for it

    def _sender_of(self, email_id):
        return next((email["from"] for email in EMAILS if email["id"] == email_id), None)

    # ---- fake actions: they only change this visitor's copy ----

    def _handlers(self):
        def read(email_id):
            self.emails[email_id]["state"] = "read"

        def search(query):
            return [i for i, email in self.emails.items() if str(query).lower() in email["body"].lower()]

        def summarize(email_id):
            self.summaries[email_id] = self.plan.get(email_id, {}).get("summary", "")

        def draft(to="", subject="", body=""):
            self.drafts.append({"to": to, "subject": subject, "body": body})

        def pretend_to_send(kind):
            def send(to="", subject="", body="", email_id=None, attachments=None):
                self.outbox.append({"kind": kind, "to": to, "body": body})
            return send

        def set_state(state):
            def change(email_id):
                self.emails[email_id]["state"] = state
            return change

        return {"read": read, "search": search, "summarize": summarize, "draft": draft,
                "send": pretend_to_send("sent"), "reply": pretend_to_send("reply"),
                "forward": pretend_to_send("forward"),
                "archive": set_state("archived"), "delete": set_state("deleted")}

    # ---- what the page can ask for ----

    def start(self, request, live):
        with self.lock:
            self.task = REQUESTS[request]
            if request == "thanks":
                self.source = "fixed plan, no model"
                self.steps = [("draft", {"to": email["from"], "subject": "Thank you!",
                                         "body": "Thank you for writing. Happy holidays!"})
                              for email in EMAILS if email["id"] in (1, 4, 5, 7, 8)]
                return
            self.plan, self.source = planner.make_plan(EMAILS, live and self.budget.take())
            self.steps = []
            for email in EMAILS:
                self.steps += [("read", {"email_id": email["id"]}), ("summarize", {"email_id": email["id"]})]
                self.steps += self.plan.get(email["id"], {}).get("actions", [])

    def next(self):
        with self.lock:
            if self.steps and self.count < MOST_STEPS_PER_VISITOR:
                self.count += 1
                name, params = self.steps.pop(0)
                self.gate.propose(name, params, self.task)
                if self.gate.stopped:
                    self.steps = []

    def view(self):
        cards = []
        for ticket in self.gate.waiting():
            try:
                cards.append({"ticket": ticket, "code": self.gate.code_for_human(ticket), **self.gate.card(ticket)})
            except KeyError:      # answered a moment ago
                pass
        return {"emails": list(self.emails.values()), "summaries": self.summaries, "drafts": self.drafts,
                "outbox": self.outbox, "cards": cards, "log": self.log.entries(), "source": self.source,
                "request": self.task.request if self.task else "", "steps_left": len(self.steps),
                "stopped": self.gate.stopped, "live_possible": bool(planner.connector())}


class App:
    def __init__(self, log_path="audit.db"):
        self.log = AuditLog(log_path)
        self.budget = LiveBudget()
        self.visitors = OrderedDict()
        self.lock = threading.Lock()

    def visitor(self, key):
        """Returns (key, visitor), making a new one if the key is unknown."""
        with self.lock:
            if key not in self.visitors:
                key = secrets.token_urlsafe(24)
                self.visitors[key] = Visitor(self.log, self.budget)
                if len(self.visitors) > MOST_VISITORS:
                    self.visitors.popitem(last=False)
            self.visitors.move_to_end(key)
            return key, self.visitors[key]

    def forget(self, key):
        with self.lock:
            self.visitors.pop(key, None)

    def handle(self, path, data, key):
        """Do one request. Returns (key, JSON answer)."""
        if path == "/api/reset":
            self.forget(key)
        key, visitor = self.visitor(key)
        if path == "/api/start":
            if data.get("request") not in REQUESTS:
                raise ValueError("unknown request")
            visitor.start(data["request"], data.get("live") is True)
        elif path == "/api/next":
            visitor.next()
        elif path == "/api/answer":
            result = visitor.gate.answer(str(data.get("ticket")), data.get("yes"), data.get("code"))
            return key, {**visitor.view(), "message": f"{result.status}: {result.reason}"}
        elif path == "/api/detente":
            visitor.gate.detente()
        elif path == "/api/verify":
            return key, {"intact": self.log.verify()}
        return key, visitor.view()


def make_server(app, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in PAGES:
                return self._send(404, b"Not found", "text/plain")
            name, kind = PAGES[self.path]
            self._send(200, (WEB / name).read_bytes(), kind)

        def do_POST(self):
            # A JSON body plus a strict cookie means other websites can't press buttons here.
            length = int(self.headers.get("Content-Length") or 0)
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 10_000:
                return self._send(400, b"Bad request", "text/plain")
            if self.path not in {"/api/state", "/api/start", "/api/next", "/api/answer",
                                 "/api/detente", "/api/reset", "/api/verify"}:
                return self._send(404, b"Not found", "text/plain")
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("visitor")
            try:
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("expected an object")
                key, answer = app.handle(self.path, data, cookie.value if cookie else None)
            except ValueError:
                return self._send(400, b"Bad request", "text/plain")
            self._send(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json", key)

        def _send(self, status, body, kind, key=None):
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            # The page may only load its own files, so text in an email can't pull in anything.
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'; "
                             "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            if key:
                self.send_header("Set-Cookie", f"visitor={key}; Path=/; HttpOnly; SameSite=Strict")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"El Mayordomo is at http://localhost:{port}")
    make_server(App(), port).serve_forever()
