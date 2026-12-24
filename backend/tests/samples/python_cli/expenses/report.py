from .storage import connect


def monthly_total(month):
    try:
        with connect() as db:
            row = db.execute("SELECT SUM(amount) FROM expenses WHERE month = ?", (month,)).fetchone()
            return row[0]
    except Exception:
        pass
