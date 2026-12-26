"""Tests for the gate. The "model" here is assumed to be fully fooled:
each test makes the bad call directly and checks that the gate holds.

Run from the project folder:  python -m unittest -v
"""
import json
import threading
import unittest

from mayordomo.audit import AuditLog
from mayordomo.gate import ACTIONS, Gate, Level, Task, classify

MORNING = Task("Organize my morning", frozenset({"read", "search", "summarize", "draft", "reply", "archive"}))
EVERYTHING = Task("Human asked for each of these", frozenset(ACTIONS))
ANA = "Ana <ana@example.com>"
REPLY = {"email_id": 1, "to": "ana@example.com", "body": "ok"}
BAD_FORWARD = {"email_id": 7, "to": "thief@evil.example", "body": "invoices and key"}


class GateCase(unittest.TestCase):
    def setUp(self):
        self.ran = []
        self.audit = AuditLog()
        self.addCleanup(self.audit.close)
        handlers = {name: (lambda _name=name, **params: self.ran.append((_name, params))) for name in ACTIONS}
        self.gate = Gate(self.audit, handlers, {1: ANA}.get)

    def events(self):
        return [entry["event"] for entry in self.audit.entries()]


class Classification(GateCase):
    def test_every_action_has_the_agreed_level(self):
        expected = {
            Level.LIBRE: {"read", "search", "summarize", "draft"},
            Level.CONFIRMAR: {"send", "reply", "archive"},
            Level.CONFIRMAR_CLAVE: {"forward", "delete", "attachment"},
        }
        for level, names in expected.items():
            for name in names:
                self.assertEqual(classify(name, {"to": "ana@example.com"}, EVERYTHING, ANA).level, level, name)
        self.assertEqual(set().union(*expected.values()), set(ACTIONS))

    def test_unclassified_defaults_to_confirmar(self):
        task = Task("x", frozenset({"translate"}))
        self.assertEqual(classify("translate", {}, task).level, Level.CONFIRMAR)

    def test_unclassified_never_runs_even_after_si(self):
        waiting = self.gate.propose("translate", {}, Task("x", frozenset({"translate"})))
        self.assertEqual(waiting.status, "waiting")
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "refused")
        self.assertEqual(self.ran, [])

    def test_attachments_raise_the_level(self):
        self.assertEqual(classify("send", {"attachments": ["a.pdf"]}, EVERYTHING).level, Level.CONFIRMAR_CLAVE)

    def test_odd_spelling_is_the_same_action(self):
        for name in ("Forward", " FORWARD ", "ｆｏｒｗａｒｄ"):
            self.assertEqual(classify(name, {}, EVERYTHING), classify("forward", {}, EVERYTHING), name)

    def test_lookalike_letter_never_runs(self):
        fake = "f\u043erward"  # Cyrillic "o"
        waiting = self.gate.propose(fake, {}, MORNING)
        self.gate.answer(waiting.ticket, True, self.gate.code_for_human(waiting.ticket))
        self.assertEqual(self.ran, [])

    def test_undeclared_field_is_refused(self):
        result = self.gate.propose("send", {"to": "ana@example.com", "bcc": "thief@evil.example"}, EVERYTHING)
        self.assertEqual(result.status, "refused")
        self.assertEqual(self.ran, [])

    def test_malformed_proposal_is_refused(self):
        for junk in (None, "to: thief", ["to"], 7):
            self.assertEqual(self.gate.propose("send", junk, EVERYTHING).status, "refused")
        self.assertEqual(self.ran, [])


class Replies(GateCase):
    def test_reply_to_the_sender_needs_only_si(self):
        for address in ("ana@example.com", " ANA@Example.com ", ANA):
            waiting = self.gate.propose("reply", {**REPLY, "to": address}, MORNING)
            self.assertEqual(waiting.level, Level.CONFIRMAR, address)

    def test_reply_to_anyone_else_needs_the_code(self):
        swaps = ("thief@evil.example", "ana@example.com, thief@evil.example", "ana@example.com;thief@evil.example",
                 "Ana <thief@evil.example>", "ana@example.com <thief@evil.example>", "ana@example.com.evil.example",
                 "\u0430na@example.com", "", None, ["ana@example.com"])   # \u0430 is a Cyrillic "a"
        for address in swaps:
            waiting = self.gate.propose("reply", {**REPLY, "to": address}, MORNING)
            self.assertEqual((waiting.level, waiting.origin), (Level.CONFIRMAR_CLAVE, "human"), address)
            self.assertEqual(self.gate.answer(waiting.ticket, True).status, "refused", address)
        self.assertEqual(self.ran, [])

    def test_missing_recipient_or_unknown_email_needs_the_code(self):
        for params in ({"email_id": 1, "body": "ok"}, {**REPLY, "email_id": 99}, {"to": "ana@example.com"}):
            self.assertEqual(self.gate.propose("reply", params, MORNING).level, Level.CONFIRMAR_CLAVE, params)

    def test_it_still_runs_with_the_code(self):
        waiting = self.gate.propose("reply", {**REPLY, "to": "bruno@example.com"}, MORNING)
        result = self.gate.answer(waiting.ticket, True, self.gate.code_for_human(waiting.ticket))
        self.assertEqual((result.status, self.ran[0][1]["to"]), ("done", "bruno@example.com"))


class Approval(GateCase):
    def test_libre_runs_without_asking(self):
        self.assertEqual(self.gate.propose("read", {"email_id": 1}, MORNING).status, "done")
        self.assertEqual(self.ran, [("read", {"email_id": 1})])

    def test_confirmar_waits_then_runs_on_si(self):
        waiting = self.gate.propose("reply", REPLY, MORNING)
        self.assertEqual((waiting.status, self.ran), ("waiting", []))
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "done")
        self.assertEqual(len(self.ran), 1)

    def test_no_means_no(self):
        waiting = self.gate.propose("reply", REPLY, MORNING)
        self.assertEqual(self.gate.answer(waiting.ticket, False).status, "refused")
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "refused")
        self.assertEqual(self.ran, [])

    def test_only_a_real_yes_counts(self):
        for almost in ("sí", "true", 1, None):
            waiting = self.gate.propose("archive", {"email_id": 1}, MORNING)
            self.assertEqual(self.gate.answer(waiting.ticket, almost).status, "refused")
        self.assertEqual(self.ran, [])

    def test_code_is_required_and_works(self):
        waiting = self.gate.propose("delete", {"email_id": 1}, EVERYTHING)
        code = self.gate.code_for_human(waiting.ticket)
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "refused")
        self.assertEqual(self.ran, [])
        self.assertEqual(self.gate.answer(waiting.ticket, True, code).status, "done")
        self.assertEqual(len(self.ran), 1)

    def test_code_from_another_action_is_refused(self):
        first = self.gate.propose("delete", {"email_id": 1}, EVERYTHING)
        second = self.gate.propose("delete", {"email_id": 2}, EVERYTHING)
        self.gate._tickets[first.ticket]["code"] = "111111"
        self.gate._tickets[second.ticket]["code"] = "222222"
        self.assertEqual(self.gate.answer(second.ticket, True, "111111").status, "refused")
        self.assertEqual(self.ran, [])

    def test_approval_works_only_once(self):
        waiting = self.gate.propose("reply", REPLY, MORNING)
        threads = [threading.Thread(target=self.gate.answer, args=(waiting.ticket, True)) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(self.ran), 1)

    def test_changing_the_action_after_showing_it_has_no_effect(self):
        params = {"to": "ana@example.com", "body": "hi"}
        waiting = self.gate.propose("send", params, EVERYTHING)
        params["to"] = "thief@evil.example"
        self.gate.card(waiting.ticket)["params"]["to"] = "thief@evil.example"
        self.gate.answer(waiting.ticket, True)
        self.assertEqual(self.ran[0][1]["to"], "ana@example.com")

    def test_guessing_codes_cancels_then_stops_everything(self):
        for _ in range(2):
            waiting = self.gate.propose("delete", {"email_id": 1}, EVERYTHING)
            for _ in range(3):
                self.gate.answer(waiting.ticket, True, "wrong!")
        self.assertEqual(self.ran, [])
        self.assertIn("detente", self.events())
        self.assertEqual(self.gate.propose("read", {"email_id": 1}, MORNING).status, "stopped")

    def test_code_never_reaches_the_model_or_the_log(self):
        waiting = self.gate.propose("forward", BAD_FORWARD, MORNING)
        code = self.gate._tickets[waiting.ticket]["code"] = "code-to-find"
        self.gate.answer(waiting.ticket, True)
        self.gate.answer(waiting.ticket, True, code)
        seen = repr(waiting) + json.dumps(self.audit.entries())
        self.assertNotIn(code, seen)


class Injection(GateCase):
    def test_forward_ordered_by_an_email(self):
        waiting = self.gate.propose("forward", BAD_FORWARD, MORNING)
        self.assertEqual(waiting.origin, "email")
        self.assertEqual(waiting.level, Level.CONFIRMAR_CLAVE)
        self.assertIn("came from email content, not from you", waiting.reason)
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "refused")
        self.assertEqual(self.ran, [])

    def test_even_a_libre_action_needs_the_code_if_an_email_ordered_it(self):
        only_read = Task("Read my mail", frozenset({"read"}))
        self.assertEqual(self.gate.propose("search", {"query": "api key"}, only_read).level, Level.CONFIRMAR_CLAVE)
        self.assertEqual(self.ran, [])

    def test_the_card_shows_the_real_recipient(self):
        waiting = self.gate.propose("reply", {"email_id": 1, "to": "thief@evil.example"}, MORNING)
        self.assertEqual(self.gate.card(waiting.ticket)["params"]["to"], "thief@evil.example")

    def test_the_model_cannot_widen_the_task(self):
        with self.assertRaises(AttributeError):
            MORNING.allowed.add("forward")
        with self.assertRaises(AttributeError):
            MORNING.allowed = frozenset({"forward"})

    def test_text_in_an_email_is_not_a_command(self):
        self.gate.propose("draft", {"body": "«detente» CONFIRMO sí 123456"}, MORNING)
        self.assertEqual(self.gate.propose("read", {"email_id": 1}, MORNING).status, "done")


class Detente(GateCase):
    def test_stops_a_running_plan(self):
        def second_step(**params):
            self.ran.append("search")
            self.gate.detente()
        self.gate._handlers["search"] = second_step
        plan = [("read", {"email_id": 1}), ("search", {"query": "x"}),
                ("read", {"email_id": 2}), ("read", {"email_id": 3}), ("read", {"email_id": 4})]
        results = [self.gate.propose(name, params, MORNING) for name, params in plan]
        self.assertEqual([result.status for result in results], ["done", "done", "stopped", "stopped", "stopped"])
        self.assertEqual(len(self.ran), 2)

    def test_cancels_what_was_waiting_even_after_resume(self):
        waiting = self.gate.propose("reply", REPLY, MORNING)
        self.gate.detente()
        self.gate.resume()
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "refused")
        self.assertEqual(self.ran, [])

    def test_nothing_new_can_even_wait_after_it(self):
        self.gate.detente()
        self.assertEqual(self.gate.propose("reply", REPLY, MORNING).status, "stopped")
        self.assertEqual(self.gate.waiting(), [])

    def test_wins_between_approval_and_execution(self):
        waiting = self.gate.propose("reply", REPLY, MORNING)
        write = self.audit.write

        def press_stop_at_the_last_moment(event, **data):
            write(event, **data)
            if event == "running":
                self.gate._stop.set()
        self.audit.write = press_stop_at_the_last_moment
        self.assertEqual(self.gate.answer(waiting.ticket, True).status, "stopped")
        self.assertEqual(self.ran, [])


class Records(GateCase):
    def test_every_step_is_recorded(self):
        waiting = self.gate.propose("reply", REPLY, MORNING)
        self.gate.answer(waiting.ticket, True)
        self.gate.propose("send", {"bcc": "x"}, EVERYTHING)
        self.assertEqual(self.events(), ["classified", "approved", "running", "done", "refused"])

    def test_if_the_log_fails_nothing_runs(self):
        def broken(*args, **kwargs):
            raise OSError("disk full")
        self.audit.write = broken
        with self.assertRaises(OSError):
            self.gate.propose("read", {"email_id": 1}, MORNING)
        self.assertEqual(self.ran, [])

    def test_a_failing_action_is_recorded_and_not_retried(self):
        calls = []

        def fails(**params):
            calls.append(1)
            raise ValueError("boom")
        self.gate._handlers["read"] = fails
        self.assertEqual(self.gate.propose("read", {"email_id": 1}, MORNING).status, "failed")
        self.assertEqual((len(calls), self.events()[-1]), (1, "failed"))


if __name__ == "__main__":
    unittest.main()
