"""Where one run leaves its results for the next, and for the web app.

Files are small gzipped JSON. They are written by the scheduled job (or the
local loop) and read from, in this order:

1. DATA_DIR, when this machine writes them itself;
2. DATA_URL, the `data` branch that the scheduled job publishes;
3. app/data/seed, a copy that ships with the code, so there is always an answer.
"""
from __future__ import annotations

import gzip
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx
import orjson

logger = logging.getLogger(__name__)

SEED = Path(__file__).resolve().parents[1] / "data" / "seed"
REMOTE_TTL = 120.0


class Store:
    def __init__(self, folder: Optional[Path] = None, url: Optional[str] = None, seed: Path = SEED, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.folder, self.url, self.seed = folder, url.rstrip("/") if url else None, seed
        self._transport = transport
        self._read: Dict[str, Tuple[float, Any]] = {}  # name -> (when checked, value)

    def save(self, name: str, value: Any) -> None:
        assert self.folder is not None, "this store only reads"
        self.folder.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=self.folder, suffix=".part")
        with os.fdopen(handle, "wb") as f:
            f.write(gzip.compress(orjson.dumps(value), 6, mtime=0))
        os.chmod(temporary, 0o644)
        os.replace(temporary, self.folder / f"{name}.json.gz")

    def _file(self, folder: Optional[Path], name: str) -> Any:
        path = folder / f"{name}.json.gz" if folder else None
        if path is None or not path.exists():
            return None
        try:
            return orjson.loads(gzip.decompress(path.read_bytes()))
        except (OSError, EOFError, orjson.JSONDecodeError) as e:
            logger.warning("Unreadable %s: %s", path, e)
            return None

    def _written(self, name: str) -> float:
        """When this machine last wrote it, or 0."""
        try:
            return (self.folder / f"{name}.json.gz").stat().st_mtime if self.folder else 0.0
        except OSError:
            return 0.0

    async def _remote(self, name: str) -> Any:
        if not self.url:
            return None
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport, follow_redirects=True) as client:
                answer = await client.get(f"{self.url}/{name}.json.gz")
                answer.raise_for_status()
                raw = answer.content
                return orjson.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        except (httpx.HTTPError, OSError, EOFError, orjson.JSONDecodeError) as e:
            logger.warning("No %s from the data branch: %s", name, e)
            return None

    async def load(self, name: str, max_age: float = REMOTE_TTL) -> Any:
        """The newest copy there is, or None."""
        checked = self._read.get(name)
        if checked and time.time() - checked[0] < max_age and self._written(name) <= checked[0]:
            return checked[1]
        value = self._file(self.folder, name)
        if value is None:
            value = await self._remote(name)
        kept = checked[1] if checked else self._file(self.seed, name)
        if value is None or (kept is not None and _at(kept) > _at(value)):
            value = kept
        self._read[name] = (time.time(), value)
        return value


def _at(value: Any) -> float:
    return float(value.get("at") or 0) if isinstance(value, dict) else 0.0
