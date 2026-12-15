"""Реестр входящих документов. Ввод дат с точностью до календарного дня."""

from datetime import date
import sqlite3


# Учебные идентификаторы. В промышленной системе пользователя определяет служба входа.
ROLES = {"clerk": "делопроизводитель", "chief": "руководитель",
         "exec1": "исполнитель", "exec2": "исполнитель"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    number TEXT PRIMARY KEY NOT NULL,
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    registered_on TEXT NOT NULL,
    assignee TEXT,
    assigned_on TEXT,
    due_on TEXT,
    completed_on TEXT,
    result TEXT,
    CHECK (registered_on <= assigned_on AND assigned_on <= due_on),
    CHECK (completed_on IS NULL OR
           (assigned_on IS NOT NULL AND completed_on >= assigned_on AND result IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL REFERENCES documents(number),
    occurred_on TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_number ON events(number, id);
CREATE INDEX IF NOT EXISTS due_dates ON documents(due_on);
"""


class RegistryError(ValueError):
    """Понятный пользователю отказ в операции."""


def _text(value):
    value = value.strip()
    if not value:
        raise RegistryError("Обязательное поле оставлено пустым.")
    return value


def _day(value):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise RegistryError("Нужна существующая дата вида ГГГГ-ММ-ДД.")


def _require(actor, *allowed):
    if actor not in ROLES or (allowed and ROLES[actor] not in allowed):
        raise RegistryError("Недостаточно прав для операции.")


class Registry:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def _event(self, number, day, actor, action):
        self.db.execute(
            "INSERT INTO events(number, occurred_on, actor, action) VALUES (?, ?, ?, ?)",
            (number, day, actor, action))

    def show(self, actor, number):
        _require(actor)
        row = self.db.execute(
            """SELECT *,
                      CASE WHEN completed_on IS NOT NULL THEN 'Исполнен'
                           WHEN assignee IS NOT NULL THEN 'На исполнении'
                           ELSE 'Зарегистрирован' END AS status
               FROM documents WHERE number = ?""", (_text(number).upper(),)
        ).fetchone()
        if row is None or (ROLES[actor] == "исполнитель" and row["assignee"] != actor):
            raise RegistryError("Документ не найден или недоступен.")
        return row

    def register(self, actor, number, sender, subject, day):
        _require(actor, "делопроизводитель")
        number = _text(number).upper()
        with self.db:
            cur = self.db.execute(
                """INSERT INTO documents(number, sender, subject, registered_on)
                   VALUES (?, ?, ?, ?) ON CONFLICT(number) DO NOTHING""",
                (number, _text(sender), _text(subject), _day(day)))
            if cur.rowcount != 1:
                raise RegistryError("Номер уже зарегистрирован.")
            self._event(number, day, actor, "Регистрация")

    def assign(self, actor, number, assignee, day, due):
        _require(actor, "руководитель")
        if ROLES.get(assignee) != "исполнитель":
            raise RegistryError("Выберите исполнителя из справочника.")
        with self.db:
            # Блокируем запись до проверки состояния, исключая двойное назначение.
            self.db.execute("BEGIN IMMEDIATE")
            doc = self.show(actor, number)
            if doc["assignee"] is not None:
                raise RegistryError("Повторное назначение недопустимо.")
            if not doc["registered_on"] <= _day(day) <= _day(due):
                raise RegistryError("Проверьте даты регистрации, назначения и срока.")
            self.db.execute(
                "UPDATE documents SET assignee=?, assigned_on=?, due_on=? WHERE number=?",
                (assignee, day, due, doc["number"]))
            self._event(doc["number"], day, actor, f"Назначен {assignee}, срок {due}")

    def complete(self, actor, number, result, day):
        _require(actor, "исполнитель")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            doc = self.show(actor, number)  # Исполнителю доступно лишь своё поручение.
            if doc["completed_on"] is not None:
                raise RegistryError("Документ уже исполнен.")
            if _day(day) < doc["assigned_on"]:
                raise RegistryError("Дата исполнения раньше даты назначения.")
            result = _text(result)
            self.db.execute(
                "UPDATE documents SET result=?, completed_on=? WHERE number=?",
                (result, day, doc["number"]))
            self._event(doc["number"], day, actor, f"Исполнен. {result}")

    def overdue(self, actor, day):
        """Отчёт на конец дня. Закрытые позднее входят в исторический срез."""
        _require(actor)
        return self.db.execute(
            """SELECT number, subject, assignee, due_on
               FROM documents
               WHERE due_on < ? AND (completed_on IS NULL OR completed_on > ?)
                 AND (? OR assignee = ?)
               ORDER BY due_on, number""",
            (_day(day), day, ROLES[actor] != "исполнитель", actor)).fetchall()

    def history(self, actor, number):
        doc = self.show(actor, number)
        return self.db.execute(
            "SELECT occurred_on, actor, action FROM events WHERE number=? ORDER BY id",
            (doc["number"],)).fetchall()
