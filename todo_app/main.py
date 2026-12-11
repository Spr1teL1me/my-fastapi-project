import os
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as PathParam, Response
from pydantic import BaseModel, StringConstraints

DB_PATH = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data")) / "todo.sqlite3"
ItemId = Annotated[int, PathParam(ge=1, le=2**63 - 1)]


class ItemInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    description: str | None = None
    completed: bool = False


class Item(ItemInput):
    id: int


@contextmanager
def database():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.row_factory = sqlite3.Row
        yield connection


@asynccontextmanager
async def lifespan(app: FastAPI):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL CHECK (completed IN (0, 1))
            )
        """)
    yield


app = FastAPI(title="ToDo API", lifespan=lifespan)


def require_item(row: sqlite3.Row | None) -> sqlite3.Row:
    if row is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return row


@app.post("/items", status_code=201)
def create_item(item: ItemInput) -> Item:
    with database() as connection:
        row = connection.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?) RETURNING *",
            (item.title, item.description, item.completed),
        ).fetchone()
    return Item(**dict(row))


@app.get("/items")
def list_items() -> list[Item]:
    with database() as connection:
        rows = connection.execute("SELECT * FROM items ORDER BY id").fetchall()
    return [Item(**dict(row)) for row in rows]


@app.get("/items/{item_id}")
def get_item(item_id: ItemId) -> Item:
    with database() as connection:
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return Item(**dict(require_item(row)))


@app.put("/items/{item_id}")
def update_item(item_id: ItemId, item: ItemInput) -> Item:
    with database() as connection:
        row = connection.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ? RETURNING *",
            (item.title, item.description, item.completed, item_id),
        ).fetchone()
    return Item(**dict(require_item(row)))


@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: ItemId) -> Response:
    with database() as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")
    return Response(status_code=204)
