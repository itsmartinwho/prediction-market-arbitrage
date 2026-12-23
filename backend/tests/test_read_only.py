"""The app only reads public data."""
import pathlib
import re

import pytest

APP = pathlib.Path(__file__).resolve().parent.parent / "app"


def test_the_app_has_no_trading_signing_or_wallet_code():
    banned = re.compile(
        r"py_clob_client|eth_account|web3|private_key|create_order|post_order|sign_message|sign_typed|mnemonic|"
        r"kalshi-access-key|kalshi_private|/portfolio",
        re.IGNORECASE,
    )
    hits = [str(p.relative_to(APP)) for p in APP.rglob("*.py") if banned.search(p.read_text())]
    assert hits == []


def test_the_only_post_is_the_order_book_read():
    """The one POST is `read_batch` in clients/http.py, called once, for /books."""
    sending, callers = [], []
    for path in APP.rglob("*.py"):
        name = str(path.relative_to(APP))
        for line in path.read_text().splitlines():
            code = line.split("#", 1)[0].strip()
            if code.startswith("@"):  # this API's own routes, not outgoing requests
                continue
            if re.search(r"""["'](POST|PUT|PATCH|DELETE)["']|\.(post|put|patch|delete)\(""", code):
                sending.append((name, code))
            if "read_batch(" in code and not code.startswith("async def"):
                callers.append((name, code))
    assert sending == [("clients/http.py", 'return await self._send("POST", path, 1, json=payload)')]
    assert len(callers) == 1, callers
    assert callers[0][0] == "clients/polymarket.py" and '"/books"' in callers[0][1]


def test_the_network_guard_works():
    import socket

    from tests.conftest import NetworkUsed

    with pytest.raises(NetworkUsed):
        socket.create_connection(("example.com", 443))
    with pytest.raises(NetworkUsed):
        socket.socket().connect(("93.184.216.34", 80))
