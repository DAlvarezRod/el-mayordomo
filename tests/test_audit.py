"""Tests for the append-only audit log."""
import os
import sqlite3
import tempfile
import threading
import unittest

from mayordomo.audit import AuditLog


class Audit(unittest.TestCase):
    def setUp(self):
        self.log = AuditLog()
        self.addCleanup(self.log.close)
        for number in range(1, 4):
            self.log.write("event", number=number)

    def test_keeps_order_and_content(self):
        self.assertEqual([entry["number"] for entry in self.log.entries()], [1, 2, 3])
        self.assertTrue(self.log.verify())

    def test_database_refuses_edits(self):
        for sql in ("UPDATE audit SET event = 'x' WHERE id = 1",
                    "DELETE FROM audit WHERE id = 3",
                    "INSERT OR REPLACE INTO audit VALUES (1, 'a', 'b', '{}', 'c', 'd')",
                    "INSERT INTO audit VALUES (9, 'a', 'b', '{}', 'c', 'd')"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.log._db.execute(sql)
        self.assertTrue(self.log.verify())
        self.assertEqual(len(self.log.entries()), 3)

    def test_edit_behind_the_triggers_is_detected(self):
        for sql in ("UPDATE audit SET data = '{\"number\": 99}' WHERE id = 2",
                    "DELETE FROM audit WHERE id = 2"):
            self.setUp()
            self.log._db.executescript("DROP TRIGGER audit_no_update; DROP TRIGGER audit_no_delete;")
            self.log._db.execute(sql)
            self.assertFalse(self.log.verify(), sql)

    def test_cutting_the_end_needs_the_outside_copy(self):
        head = self.log.head()
        self.log._db.executescript("DROP TRIGGER audit_no_delete; DELETE FROM audit WHERE id = 3;")
        self.assertTrue(self.log.verify())        # known limit: looks fine on its own
        self.assertFalse(self.log.verify(head))   # the outside copy reveals it

    def test_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "audit.db")
            first = AuditLog(path)
            first.write("before")
            first.close()
            second = AuditLog(path)
            second.write("after")
            self.assertEqual([entry["event"] for entry in second.entries()], ["before", "after"])
            self.assertTrue(second.verify())
            second.close()

    def test_many_writers_at_once(self):
        threads = [threading.Thread(target=self.log.write, args=("parallel",)) for _ in range(30)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(self.log.entries()), 33)
        self.assertTrue(self.log.verify())


if __name__ == "__main__":
    unittest.main()
