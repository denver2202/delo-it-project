# 6. Проверка восстановления

Работайте с учебной базой после примера из README. Закройте все процессы, использующие файл. Исходная база остаётся на месте. Для проверки выберите новое имя копии, чтобы не перезаписывать существующие данные.

Из корня проекта запустите Python со следующим кодом.

```python
from contextlib import closing
from pathlib import Path
import sqlite3

source = Path("registry.sqlite3").resolve()
copy = Path("check.sqlite3")
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
    copy.touch(exist_ok=False)
    with closing(sqlite3.connect(copy)) as dst:
        src.backup(dst)
        print(dst.execute("PRAGMA integrity_check").fetchone()[0])
        print("Нарушения связей", dst.execute("PRAGMA foreign_key_check").fetchall())
        for table in ("documents", "events"):
            query = f"SELECT * FROM {table} ORDER BY rowid"
            if src.execute(query).fetchall() != dst.execute(query).fetchall():
                raise RuntimeError(f"Данные {table} различаются")
            print(table, "совпадает")
```

Контрольный результат — `ok`, пустой список нарушений и совпадение обеих таблиц. Откройте копию отдельно.

```sh
python3 -m src.cli --db check.sqlite3 --user chief history ВХ-001
```

В примере ожидаются три события. Сопоставьте даты, исполнителя и результат с исходным письмом. При расхождении отложите копию для диагностики и повторите проверку с другой версией. До окончания проверки не заменяйте рабочую базу. Для эксплуатации нужны регулярные копии на независимом носителе и периодическая проверка их чтения.
