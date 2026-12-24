from fastapi import FastAPI

from app.routers import items

app = FastAPI(title="Inventory API")
app.include_router(items.router, prefix="/items")


@app.get("/health")
def health():
    return {"ok": True}
