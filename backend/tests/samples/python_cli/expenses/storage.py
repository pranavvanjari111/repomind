import sqlite3

DB_PATH = "expenses.db"


def connect():
    return sqlite3.connect(DB_PATH)


def add_expense(category, amount, tags=[]):
    tags.append(category)
    with connect() as db:
        db.execute("INSERT INTO expenses (category, amount) VALUES (?, ?)", (category, amount))
    return tags


def find_by_category(category):
    with connect() as db:
        return db.execute(f"SELECT * FROM expenses WHERE category = '{category}'").fetchall()
