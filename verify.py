"""Verify both HTTP APIs and SQLite persistence across Uvicorn restarts."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(base_url, path, method="GET", body=None, expected=200):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(base_url + path, data, {"Content-Type": "application/json"}, method=method)
    try:
        response = build_opener(NoRedirect).open(req, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        assert response.code == expected, (method, path, response.code, response.read())
        if response.headers.get_content_type() == "application/json":
            return json.load(response)
        return response.headers


@contextmanager
def server(service, data_dir):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
        cwd=Path(__file__).resolve().parent / service,
        env={**os.environ, "DATA_DIR": str(data_dir)},
    )
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError(f"{service} exited with code {process.returncode}")
            try:
                request(base_url, "/docs")
                break
            except URLError:
                time.sleep(0.1)
        else:
            raise RuntimeError(f"{service} did not start")
        yield base_url
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)


def verify_todo(data_dir):
    with server("todo_app", data_dir) as base:
        assert request(base, "/items") == []
        item = request(base, "/items", "POST", {"title": "Учебная задача"}, 201)
        assert item["description"] is None and item["completed"] is False
        path = f"/items/{item['id']}"
        assert request(base, "/items") == [item]
        assert request(base, path) == item
        update = {"title": "Готово", "description": "Проверено", "completed": True}
        assert request(base, path, "PUT", update) == {"id": item["id"], **update}
        request(base, "/items", "POST", {"title": "  "}, 422)
    with server("todo_app", data_dir) as base:
        assert request(base, "/items") == [{"id": item["id"], **update}]
        request(base, path, "DELETE", expected=204)
        request(base, path, expected=404)
        request(base, path, "PUT", update, 404)
        request(base, path, "DELETE", expected=404)


def verify_shorturl(data_dir):
    target = "https://example.com/path?a=1#fragment"
    with server("shorturl_app", data_dir) as base:
        link = request(base, "/shorten", "POST", {"url": target}, 201)
        assert link["short_url"] == f"{base}/{link['short_id']}"
        path = urlsplit(link["short_url"]).path
        stats = {"short_id": link["short_id"], "full_url": target}
        assert request(base, path, expected=307)["Location"] == target
        assert request(base, f"/stats{path}") == stats
        request(base, "/shorten", "POST", {"url": "javascript:alert(1)"}, 422)
        request(base, "/missing", expected=404)
        request(base, "/stats/missing", expected=404)
    with server("shorturl_app", data_dir) as base:
        assert request(base, path, expected=307)["Location"] == target
        assert request(base, f"/stats{path}") == stats


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify_todo(Path(directory) / "todo")
        verify_shorturl(Path(directory) / "shorturl")
    print("Both HTTP APIs and SQLite persistence verified.")
