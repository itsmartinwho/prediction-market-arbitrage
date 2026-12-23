"""Files between runs: the folder, the published copy and the shipped seed."""
import gzip
import os

import httpx
import orjson
import pytest

from app.core.store import Store

from tests.fakes import run


def packed(value):
    return gzip.compress(orjson.dumps(value))


def put(folder, name, value):
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json.gz").write_bytes(packed(value))


def server(value=None, status=200):
    def handle(request):
        assert request.url.path == "/data/board.json.gz"
        return httpx.Response(status, content=packed(value) if value is not None else b"not gzip, not json")

    return httpx.MockTransport(handle)


def store(tmp_path, transport=None, **kwargs):
    url = "https://example.test/data/" if transport else None
    return Store(url=url, seed=tmp_path / "seed", transport=transport, **kwargs)


def test_save_then_load(tmp_path):
    s = store(tmp_path, folder=tmp_path / "out")
    s.save("board", {"at": 5, "x": 1})
    assert run(s.load("board")) == {"at": 5, "x": 1}
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["board.json.gz"]


def test_what_this_machine_writes_is_read_at_once(tmp_path):
    ours = store(tmp_path, folder=tmp_path / "data")
    assert run(ours.load("board")) is None
    Store(folder=tmp_path / "data").save("board", {"at": 5})  # the sweep is another process
    assert run(ours.load("board")) == {"at": 5}


def test_a_save_that_fails_leaves_the_old_file(tmp_path, monkeypatch):
    s = store(tmp_path, folder=tmp_path / "out")
    s.save("board", {"at": 1})

    def broken(*args):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        s.save("board", {"at": 2})
    assert orjson.loads(gzip.decompress((tmp_path / "out" / "board.json.gz").read_bytes())) == {"at": 1}


@pytest.mark.parametrize("remote_at, seed_at, winner", [(20, 10, "remote"), (10, 20, "seed")])
def test_the_newest_of_published_and_seed_wins(tmp_path, remote_at, seed_at, winner):
    put(tmp_path / "seed", "board", {"at": seed_at, "from": "seed"})
    s = store(tmp_path, server({"at": remote_at, "from": "remote"}))
    assert run(s.load("board"))["from"] == winner


@pytest.mark.parametrize("transport", [server(status=404), server(None)], ids=["missing", "broken"])
def test_a_broken_published_copy_falls_back_to_the_seed(tmp_path, transport):
    put(tmp_path / "seed", "board", {"at": 1, "from": "seed"})
    assert run(store(tmp_path, transport).load("board"))["from"] == "seed"


@pytest.mark.parametrize("content", [b"junk", packed({"at": 1})[:8], gzip.compress(b"{")], ids=["not gzip", "cut short", "bad json"])
def test_a_broken_file_falls_back_to_the_seed(tmp_path, content):
    put(tmp_path / "seed", "board", {"at": 1, "from": "seed"})
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "board.json.gz").write_bytes(content)
    assert run(store(tmp_path, folder=tmp_path / "out").load("board"))["from"] == "seed"


def test_nothing_anywhere_is_none(tmp_path):
    assert run(store(tmp_path).load("board")) is None
