"""Проверки предметных правил и сохранности данных в SQLite."""

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from src.registry import Registry, RegistryError


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = Registry()
        self.addCleanup(self.reg.close)
        self.n = "ВХ-001"
        self.reg.register("clerk", self.n, "Учебный центр", "Запрос расписания", "2026-12-10")

    def assign(self):
        self.reg.assign("chief", self.n, "exec1", "2026-12-10", "2026-12-12")

    def test_document_flow(self):
        self.assertEqual(self.reg.show("clerk", self.n)["status"], "Зарегистрирован")
        self.assign()
        self.assertEqual(self.reg.show("exec1", self.n)["status"], "На исполнении")
        self.reg.complete("exec1", self.n, "Ответ № 17", "2026-12-13")
        doc = self.reg.show("chief", self.n)
        self.assertEqual((doc["status"], doc["result"]), ("Исполнен", "Ответ № 17"))
        actors = [row["actor"] for row in self.reg.history("clerk", self.n)]
        self.assertEqual(actors, ["clerk", "chief", "exec1"])

    def test_unique_number(self):
        with self.assertRaises(RegistryError):
            self.reg.register("clerk", " вх-001 ", "Отдел", "Другое письмо", "2026-12-15")
        self.assertEqual(self.reg.show("chief", self.n)["subject"], "Запрос расписания")
        self.assertEqual(len(self.reg.history("clerk", self.n)), 1)

    def test_field_validation(self):
        for number, sender, subject, day in [
            (" ", "А", "Б", "2026-12-10"), ("2", "", "Б", "2026-12-10"),
            ("2", "А", "   ", "2026-12-10"), ("2", "А", "Б", "2026-02-29"),
            ("2", "А", "Б", "20261210"),
        ]:
            with self.subTest(number=number, day=day), self.assertRaises(RegistryError):
                self.reg.register("clerk", number, sender, subject, day)

    def test_role_permissions(self):
        with self.assertRaises(RegistryError):
            self.reg.register("chief", "2", "А", "Б", "2026-12-10")
        with self.assertRaises(RegistryError):
            self.reg.assign("clerk", self.n, "exec1", "2026-12-10", "2026-12-12")
        with self.assertRaises(RegistryError):
            self.reg.assign("chief", self.n, "clerk", "2026-12-10", "2026-12-12")
        with self.assertRaises(RegistryError):
            self.reg.overdue("guest", "2026-12-13")
        self.assign()
        with self.assertRaises(RegistryError):
            self.reg.complete("chief", self.n, "Готово", "2026-12-12")

    def test_executor_scope(self):
        self.assign()
        with self.assertRaises(RegistryError):
            self.reg.history("exec2", self.n)
        with self.assertRaises(RegistryError):
            self.reg.complete("exec2", self.n, "Готово", "2026-12-13")
        self.assertEqual(self.reg.overdue("exec2", "2026-12-13"), [])
        self.assertEqual(len(self.reg.overdue("exec1", "2026-12-13")), 1)
        self.assertEqual(len(self.reg.history("chief", self.n)), 2)

    def test_chronology(self):
        with self.assertRaises(RegistryError):
            self.reg.assign("chief", self.n, "exec1", "2026-12-09", "2026-12-12")
        with self.assertRaises(RegistryError):
            self.reg.assign("chief", self.n, "exec1", "2026-12-11", "2026-12-10")
        self.assign()
        with self.assertRaises(RegistryError):
            self.reg.complete("exec1", self.n, "Готово", "2026-12-09")

    def test_invalid_transitions(self):
        with self.assertRaises(RegistryError):
            self.reg.complete("exec1", self.n, "Готово", "2026-12-10")
        self.assign()
        with self.assertRaises(RegistryError):
            self.assign()
        with self.assertRaises(RegistryError):
            self.reg.complete("exec1", self.n, "  ", "2026-12-12")
        self.reg.complete("exec1", self.n, "Ответ № 17", "2026-12-12")
        with self.assertRaises(RegistryError):
            self.reg.complete("exec1", self.n, "Ответ № 18", "2026-12-13")
        self.assertEqual(self.reg.show("chief", self.n)["result"], "Ответ № 17")

    def test_due_day_and_history(self):
        self.assign()
        self.reg.register("clerk", "ВХ-002", "Библиотека", "Заявка на книги", "2026-12-10")
        self.reg.assign("chief", "ВХ-002", "exec2", "2026-12-10", "2026-12-13")
        self.assertFalse(self.reg.overdue("chief", "2026-12-12"))
        rows = self.reg.overdue("chief", "2026-12-13")
        self.assertEqual([r["number"] for r in rows], [self.n])
        self.reg.complete("exec1", self.n, "Ответ № 17", "2026-12-14")
        self.assertEqual(self.reg.overdue("chief", "2026-12-13"), rows)
        self.assertEqual([r["number"] for r in self.reg.overdue("chief", "2026-12-14")],
                         ["ВХ-002"])

    def test_atomic_event(self):
        # Имитируем отказ записи в журнал после изменения карточки.
        self.reg.db.execute("""CREATE TRIGGER reject_event BEFORE INSERT ON events
                               BEGIN SELECT RAISE(ABORT, 'Сбой журнала'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.assign()
        self.assertIsNone(self.reg.show("chief", self.n)["assignee"])
        self.assertEqual(len(self.reg.history("chief", self.n)), 1)

    def test_reopen_database(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.sqlite3"
            with closing(Registry(path)) as first:
                first.register("clerk", self.n, "Отдел", "Запрос", "2026-12-10")
            with closing(Registry(path)) as second:
                self.assertEqual(second.show("chief", self.n)["subject"], "Запрос")
                self.assertEqual(len(second.history("chief", self.n)), 1)
