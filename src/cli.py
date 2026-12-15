"""Запуск из корня проекта через python3 -m src.cli --help."""

import argparse
from contextlib import closing
import sqlite3

from .registry import ROLES, Registry, RegistryError


def parser():
    root = argparse.ArgumentParser(description="Делопроизводство. Даты в формате ГГГГ-ММ-ДД.")
    root.add_argument("--db", default="registry.sqlite3", help="файл базы SQLite")
    root.add_argument("--user", required=True, choices=ROLES, help="учебная учётная запись")
    commands = root.add_subparsers(dest="command", required=True, title="Действия")

    def command(name, title, *fields):
        sub = commands.add_parser(name, help=title, description=title)
        for key, label in fields:
            sub.add_argument(key, metavar=label)

    number = ("number", "НОМЕР")
    day = ("day", "ДАТА")
    command("register", "Зарегистрировать письмо", number, ("sender", "ОТПРАВИТЕЛЬ"),
            ("subject", "ТЕМА"), day)
    command("assign", "Назначить поручение", number, ("assignee", "ИСПОЛНИТЕЛЬ"),
            day, ("due", "СРОК"))
    command("complete", "Отметить исполнение", number, ("result", "РЕЗУЛЬТАТ"), day)
    command("show", "Открыть карточку", number)
    command("history", "Показать журнал событий", number)
    command("overdue", "Найти просроченные поручения", day)
    return root


def execute(registry, args):
    actor = args.user
    if args.command == "history":
        for row in registry.history(actor, args.number):
            print(*row, sep="  ")
        return
    if args.command == "overdue":
        rows = registry.overdue(actor, args.day)
        print(f"Просрочено на {args.day} — {len(rows)}")
        for row in rows:
            print(*row, sep="  ")
        return
    if args.command == "register":
        registry.register(actor, args.number, args.sender, args.subject, args.day)
    elif args.command == "assign":
        registry.assign(actor, args.number, args.assignee, args.day, args.due)
    elif args.command == "complete":
        registry.complete(actor, args.number, args.result, args.day)
    doc = registry.show(actor, args.number)
    print(f"{doc['number']}  {doc['status']}  {doc['subject']}")
    if args.command == "show":
        print(f"Получено {doc['registered_on']} от «{doc['sender']}»")
        if doc["assignee"]:
            print(f"Назначен {doc['assignee']} с {doc['assigned_on']}, срок {doc['due_on']}")
        if doc["completed_on"]:
            print(f"Исполнено {doc['completed_on']}. {doc['result']}")


def main():
    cli = parser()
    args = cli.parse_args()
    try:
        with closing(Registry(args.db)) as registry:
            execute(registry, args)
    except (RegistryError, sqlite3.Error) as exc:
        cli.exit(1, f"Ошибка. {exc}\n")


if __name__ == "__main__":
    main()
