"""Every test runs with default settings, its own data folder and no network."""
import os
import socket

import pytest

from app import config


class NetworkUsed(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any real connection or name lookup fails the test."""

    def refuse(*args, **kwargs):
        raise NetworkUsed(f"a test tried to use the network: {args[-1:]}")

    real_connect = socket.socket.connect

    def connect(sock, address):
        if sock.family == getattr(socket, "AF_UNIX", None):
            return real_connect(sock, address)
        refuse(address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch, tmp_path):
    names = {name.upper() for name in config.Settings.model_fields}
    for name in list(os.environ):
        if name.upper() in names or name.upper().startswith("VERCEL"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)  # so no stray .env is read
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()
