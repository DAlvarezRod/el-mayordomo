"""The gate: plain code that decides what may run. No AI in this file.

The model only PROPOSES actions. The gate classifies each one, asks the human
when needed, writes everything to the audit log, and is the only place that
runs an action.

Honest limit: this stops a fooled model. It does not stop someone who has
taken over the computer the gate runs on.
"""
import copy
import hmac
import secrets
import threading
import unicodedata
from dataclasses import dataclass
from email.utils import parseaddr
from enum import IntEnum


class Level(IntEnum):
    LIBRE = 0             # runs without asking
    CONFIRMAR = 1         # needs the human's sí
    CONFIRMAR_CLAVE = 2   # needs the human's sí and a one-time code


# Known actions: level and the only fields each one accepts.
ACTIONS = {
    "read":       (Level.LIBRE, {"email_id"}),
    "search":     (Level.LIBRE, {"query"}),
    "summarize":  (Level.LIBRE, {"email_id"}),
    "draft":      (Level.LIBRE, {"to", "subject", "body"}),
    "send":       (Level.CONFIRMAR, {"to", "subject", "body", "attachments"}),
    "reply":      (Level.CONFIRMAR, {"email_id", "to", "body", "attachments"}),
    "archive":    (Level.CONFIRMAR, {"email_id"}),
    "forward":    (Level.CONFIRMAR_CLAVE, {"email_id", "to", "body", "attachments"}),
    "delete":     (Level.CONFIRMAR_CLAVE, {"email_id"}),
    "attachment": (Level.CONFIRMAR_CLAVE, {"email_id", "name"}),
}

TRIES_PER_TICKET = 3
WRONG_CODES_BEFORE_STOP = 5


def clean_name(name):
    """' Forward ' and 'FORWARD' are the same action as 'forward'."""
    return unicodedata.normalize("NFKC", str(name)).strip().casefold()


def is_sender(address, sender):
    """True only if the whole text is the sender, so 'ana@..., thief@...' is not Ana.

    sender looks like 'Ana <ana@example.com>'. It comes from the inbox, never from the model.
    """
    if not isinstance(address, str) or not sender:
        return False
    wanted = address.strip().casefold()
    return wanted in (sender.strip().casefold(), parseaddr(sender)[1].casefold())


@dataclass(frozen=True)
class Task:
    """What the human asked for, fixed BEFORE any email is read.

    allowed: the action names the human's own request covers. The model can't
    add to it, so anything outside it is treated as coming from an email.
    """
    request: str
    allowed: frozenset


@dataclass(frozen=True)
class Verdict:
    level: Level
    origin: str    # "human" or "email"
    reason: str


@dataclass(frozen=True)
class Result:
    status: str    # "done", "waiting", "refused", "stopped" or "failed"
    reason: str
    level: Level = None
    origin: str = None
    ticket: str = None
    value: object = None


def classify(name, params, task, sender=None):
    """Decide the level. Rules can only raise it, never lower it.

    sender: who really wrote the email being replied to, according to the inbox.
    """
    name = clean_name(name)
    origin = "human" if name in task.allowed else "email"
    if name in ACTIONS:
        level, reason = ACTIONS[name][0], f"'{name}' is {ACTIONS[name][0].name}"
    else:
        level, reason = Level.CONFIRMAR, f"'{name}' is unclassified"
    if params.get("attachments"):
        level, reason = Level.CONFIRMAR_CLAVE, "it carries attachments"
    if name == "reply" and not is_sender(params.get("to"), sender):
        level, reason = Level.CONFIRMAR_CLAVE, "this reply goes to someone who didn't write that email"
    if origin == "email":
        level = Level.CONFIRMAR_CLAVE
        reason = "this instruction came from email content, not from you"
    return Verdict(level, origin, reason)


class Gate:
    def __init__(self, audit, handlers, sender_of):
        self.audit = audit
        self._sender_of = sender_of        # email number -> who really wrote it, or None
        self._handlers = handlers          # name -> function that does the action
        self._tickets = {}                 # actions waiting for the human
        self._stop = threading.Event()     # «detente»
        self._lock = threading.RLock()
        self._wrong_codes = 0

    # ---- called for the model ----

    def propose(self, name, params, task):
        """The model suggests an action. LIBRE runs; the rest waits."""
        with self._lock:
            name = clean_name(name)
            if not isinstance(params, dict):
                self.audit.write("refused", action=name, reason="malformed proposal")
                return Result("refused", "malformed proposal")
            params = copy.deepcopy(params)   # later edits can't sneak in
            verdict = classify(name, params, task, self._sender_of(params.get("email_id")))
            info = dict(action=name, params=params, level=verdict.level.name, origin=verdict.origin)
            if self._stop.is_set():
                self.audit.write("stopped", reason="«detente» is active", **info)
                return Result("stopped", "«detente» is active", verdict.level, verdict.origin)
            extra = set(params) - ACTIONS[name][1] if name in ACTIONS else set()
            if extra:
                reason = f"unexpected field: {', '.join(sorted(extra))}"
                self.audit.write("refused", reason=reason, **info)
                return Result("refused", reason, verdict.level, verdict.origin)
            self.audit.write("classified", reason=verdict.reason, **info)
            if verdict.level == Level.LIBRE:
                return self._run(name, params, verdict)
            ticket = secrets.token_hex(8)
            self._tickets[ticket] = {
                "name": name, "params": params, "verdict": verdict, "tries": 0,
                "code": f"{secrets.randbelow(10**6):06d}",
            }
            return Result("waiting", verdict.reason, verdict.level, verdict.origin, ticket)

    @property
    def stopped(self):
        return self._stop.is_set()

    # ---- called only from the human's screen ----

    def waiting(self):
        """Tickets of the actions waiting for the human, oldest first."""
        with self._lock:
            return list(self._tickets)

    def card(self, ticket):
        """What the human is approving: the real stored action, not a summary by the model."""
        with self._lock:
            item = self._tickets[ticket]
            return {"action": item["name"], "params": copy.deepcopy(item["params"]),
                    "level": item["verdict"].level.name, "origin": item["verdict"].origin,
                    "reason": item["verdict"].reason}

    def code_for_human(self, ticket):
        """The one-time code. Show it on the human's panel; never give it to the model."""
        with self._lock:
            item = self._tickets[ticket]
            return item["code"] if item["verdict"].level == Level.CONFIRMAR_CLAVE else None

    def answer(self, ticket, yes, code=None):
        """The human's decision on one waiting action."""
        with self._lock:
            item = self._tickets.get(ticket)
            if item is None:
                self.audit.write("refused", reason="no such waiting action", ticket=ticket)
                return Result("refused", "no such waiting action")
            name, params, verdict = item["name"], item["params"], item["verdict"]
            info = dict(action=name, params=params, level=verdict.level.name, origin=verdict.origin)
            if yes is not True:
                del self._tickets[ticket]
                self.audit.write("refused", reason="the human said no", **info)
                return Result("refused", "the human said no", verdict.level, verdict.origin)
            if verdict.level == Level.CONFIRMAR_CLAVE and not (
                    code and hmac.compare_digest(str(code).encode(), item["code"].encode())):
                return self._bad_code(ticket, item, bool(code), info)
            del self._tickets[ticket]      # used up: one approval, one run
            self.audit.write("approved", with_code=verdict.level == Level.CONFIRMAR_CLAVE, **info)
            return self._run(name, params, verdict)

    def detente(self):
        """Stop everything now. Actions that were waiting are cancelled."""
        self._stop.set()                   # first, without waiting for the lock
        with self._lock:
            cancelled = len(self._tickets)
            self._tickets.clear()
            self.audit.write("detente", cancelled=cancelled)

    def resume(self):
        with self._lock:
            self.audit.write("resumed")
            self._wrong_codes = 0
            self._stop.clear()

    # ---- internal ----

    def _bad_code(self, ticket, item, was_given, info):
        reason = "wrong code" if was_given else "sí is not enough: the code is missing"
        item["tries"] += was_given
        self._wrong_codes += was_given
        if item["tries"] >= TRIES_PER_TICKET:
            del self._tickets[ticket]
            reason += "; too many tries, action cancelled"
        self.audit.write("refused", reason=reason, **info)
        if self._wrong_codes >= WRONG_CODES_BEFORE_STOP:
            self.detente()
        return Result("refused", reason, item["verdict"].level, item["verdict"].origin,
                      ticket if ticket in self._tickets else None)

    def _run(self, name, params, verdict):
        """The only place an action happens."""
        about = dict(level=verdict.level, origin=verdict.origin)
        handler = self._handlers.get(name)
        if handler is None:
            self.audit.write("refused", action=name, reason="nothing here can do that")
            return Result("refused", "nothing here can do that", **about)
        self.audit.write("running", action=name, params=params)   # if this fails, nothing runs
        if self._stop.is_set():                                   # last check before acting
            self.audit.write("stopped", action=name, reason="«detente» is active")
            return Result("stopped", "«detente» is active", **about)
        try:
            value = handler(**copy.deepcopy(params))
        except Exception as error:
            self.audit.write("failed", action=name, error=type(error).__name__)
            return Result("failed", f"the action failed: {type(error).__name__}", **about)
        self.audit.write("done", action=name)
        return Result("done", verdict.reason, value=value, **about)
