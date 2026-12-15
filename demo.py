"""Воспроизводимый пример с вымышленными данными. Файлы на диске не нужны."""

from contextlib import closing

from src.registry import Registry, RegistryError


def demo(reg):
    reg.register("clerk", "ВХ-001", "Учебный центр", "Запрос расписания", "2026-12-10")
    reg.register("clerk", "ВХ-002", "Библиотека", "Заявка на книги", "2026-12-10")
    reg.assign("chief", "ВХ-001", "exec1", "2026-12-10", "2026-12-12")
    reg.assign("chief", "ВХ-002", "exec2", "2026-12-10", "2026-12-13")

    def report(day):
        rows = reg.overdue("chief", day)
        numbers = ", ".join(row["number"] for row in rows)
        print(f"На {day} просрочено {len(rows)}" + (f" — {numbers}" if rows else ""))

    print("ВХ-001 — срок 12.12.2026    ВХ-002 — срок 13.12.2026")
    report("2026-12-12")
    report("2026-12-13")
    try:
        reg.complete("exec2", "ВХ-001", "Чужое поручение", "2026-12-13")
    except RegistryError as exc:
        print(f"Отказ для exec2. {exc}")
    else:
        raise AssertionError("Чужое поручение исполнено без полномочий")

    reg.complete("exec1", "ВХ-001", "Направлен ответ № 17", "2026-12-13")
    print("Журнал ВХ-001")
    for event in reg.history("chief", "ВХ-001"):
        print(*event, sep="  ")
    report("2026-12-13")


if __name__ == "__main__":
    with closing(Registry()) as registry:
        demo(registry)
