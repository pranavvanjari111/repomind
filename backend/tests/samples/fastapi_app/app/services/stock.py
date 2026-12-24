import requests
from sqlalchemy import create_engine, text

engine = create_engine("sqlite:///stock.db")


def find_item(item_id):
    with engine.connect() as db:
        return db.execute(text(f"SELECT * FROM items WHERE id = {item_id}")).first()


def fetch_price(item_id):
    # TODO: cache prices
    return requests.get(f"https://prices.example.com/{item_id}").json()
