import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import AnyHttpUrl, BaseModel

DB_PATH = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data")) / "shorturl.sqlite3"


class ShortenInput(BaseModel):
    url: AnyHttpUrl


class ShortLink(BaseModel):
    short_id: str
    short_url: str


class LinkStats(BaseModel):
    short_id: str
    full_url: str


@contextmanager
def database():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        yield connection


@asynccontextmanager
async def lifespan(app: FastAPI):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS links (
                short_id TEXT PRIMARY KEY NOT NULL,
                full_url TEXT NOT NULL
            )
        """)
    yield


app = FastAPI(title="Short URL API", lifespan=lifespan)


def get_full_url(short_id: str) -> str:
    with database() as connection:
        row = connection.execute(
            "SELECT full_url FROM links WHERE short_id = ?", (short_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return row[0]


@app.post("/shorten", status_code=201)
def shorten(payload: ShortenInput, request: Request) -> ShortLink:
    full_url = str(payload.url)
    with database() as connection:
        while True:
            short_id = secrets.token_hex(8)
            cursor = connection.execute(
                "INSERT INTO links (short_id, full_url) VALUES (?, ?) ON CONFLICT(short_id) DO NOTHING",
                (short_id, full_url),
            )
            if cursor.rowcount == 1:
                break
    return ShortLink(
        short_id=short_id,
        short_url=str(request.url_for("redirect_link", short_id=short_id)),
    )


@app.get("/stats/{short_id}")
def stats(short_id: str) -> LinkStats:
    return LinkStats(short_id=short_id, full_url=get_full_url(short_id))


@app.get("/{short_id}", response_class=RedirectResponse, status_code=307)
def redirect_link(short_id: str) -> RedirectResponse:
    return RedirectResponse(get_full_url(short_id))
