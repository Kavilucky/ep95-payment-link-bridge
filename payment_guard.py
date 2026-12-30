#!/usr/bin/env python3
"""Локальный пример проверки брони. Работает с тестовой базой SQLite."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS booking (
  id TEXT PRIMARY KEY,
  active_link INTEGER NOT NULL DEFAULT 1 CHECK(active_link IN (1, 2)),
  paid INTEGER NOT NULL DEFAULT 0 CHECK(paid IN (0, 1)),
  available INTEGER NOT NULL DEFAULT 1 CHECK(available IN (0, 1)),
  alerted INTEGER NOT NULL DEFAULT 0 CHECK(alerted IN (0, 1))
);
CREATE TABLE IF NOT EXISTS actions (
  booking_id TEXT NOT NULL,
  link INTEGER NOT NULL,
  action TEXT NOT NULL,
  PRIMARY KEY (booking_id, link)
);
"""

def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.executescript(SCHEMA)
    return db


def expire(db, booking, link):
    """Обрабатываем подтверждённое истечение конкретной ссылки."""
    if link not in (1, 2):
        raise ValueError("Допустимы только ссылки 1 и 2")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT active_link, paid, available, alerted FROM booking WHERE id=?",
            (booking,),
        ).fetchone()
        if row is None:
            raise ValueError("Бронь отсутствует в базе")
        active, paid, available, alerted = row
        result = {"booking": booking, "link": link, "renewals": f"{active - 1} из 1"}
        if paid:
            return dict(result, action="paid")
        if not available:
            return dict(result, action="unavailable")
        if link != active or alerted:
            return dict(result, action="ignored")
        if active == 1:
            db.execute("UPDATE booking SET active_link=2 WHERE id=?", (booking,))
            action = "renew"
            result.update(renewals="1 из 1", new_link=2)
        else:
            db.execute("UPDATE booking SET alerted=1 WHERE id=?", (booking,))
            action = "notify_manager"
        db.execute("INSERT INTO actions VALUES (?,?,?)", (booking, link, action))
        return dict(result, action=action)


def main():
    parser = argparse.ArgumentParser(description="Проверка оплаты и одного продления")
    parser.add_argument("--db", type=Path, default=Path("demo.sqlite"))
    parser.add_argument("command", choices=["create", "paid", "unavailable", "expire"])
    parser.add_argument("booking")
    parser.add_argument("link", type=int, nargs="?", choices=[1, 2])
    args = parser.parse_args()
    if (args.command == "expire") != (args.link is not None):
        parser.error("Для expire укажите номер ссылки. Для остальных команд он не нужен.")
    with closing(connect(args.db)) as db:
        try:
            if args.command == "expire":
                result = expire(db, args.booking, args.link)
            else:
                with db:
                    if args.command == "create":
                        db.execute("INSERT INTO booking(id) VALUES (?)", (args.booking,))
                    else:
                        sql = ("UPDATE booking SET paid=1 WHERE id=?" if args.command == "paid"
                               else "UPDATE booking SET available=0 WHERE id=?")
                        if not db.execute(sql, (args.booking,)).rowcount:
                            raise ValueError("Бронь отсутствует в базе")
                result = {"booking": args.booking, "action": args.command}
        except (ValueError, sqlite3.Error) as exc:
            parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
