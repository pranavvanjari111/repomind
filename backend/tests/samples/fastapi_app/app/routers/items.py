from fastapi import APIRouter

from app.services.stock import fetch_price, find_item

router = APIRouter()


@router.get("/{item_id}")
def get_item(item_id: int):
    return find_item(item_id)


@router.get("/{item_id}/price")
def get_price(item_id: int):
    return fetch_price(item_id)
