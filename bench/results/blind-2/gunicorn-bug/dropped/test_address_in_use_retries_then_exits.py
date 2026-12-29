"""Tests for gunicorn.sock."""

import os
import select
import socket
import ssl
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

import pytest

from gunicorn import sock as gsock


class RecordingLog:
    def __init__(self):
        self.messages = []

    def _record(self, msg, *args):
        self.messages.append(msg % args if args else msg)

    debug = info = error = _record


def make_conf(**overrides):
    values = {
        "address": [],
        "certfile": None,
        "keyfile": None,
        "reuse_port": False,
        "backlog": 16,
        "umask": 0,
        "uid": os.getuid() if hasattr(os, "getuid") else 0,
        "gid": os.getgid() if hasattr(os, "getgid") else 0,
        "is_ssl": False,
        "http_protocols": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.fixture
def log():
    return RecordingLog()


@pytest.fixture
def sleeps(monkeypatch):
    calls = []
    monkeypatch.setattr(gsock.time, "sleep", calls.append)
    return calls


@pytest.fixture
def unix_path():
    # A short directory keeps the path within the AF_UNIX length limit.
    with tempfile.TemporaryDirectory() as directory:
        yield os.path.join(directory, "g.sock")


def test_address_in_use_retries_then_exits(log, sleeps):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        conf = make_conf(address=[busy.getsockname()])
        with pytest.raises(SystemExit) as excinfo:
            gsock.create_sockets(conf, log)

    assert excinfo.value.code == 1
    assert any(m.startswith("Connection in use") for m in log.messages)
    # Five attempts means four retries; nothing follows the last failure.
    assert log.messages.count("Retrying in 1 second.") == 4
    assert sleeps == [1, 1, 1, 1]
