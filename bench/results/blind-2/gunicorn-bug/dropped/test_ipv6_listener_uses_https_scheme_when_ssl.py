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


def test_ipv6_listener_uses_https_scheme_when_ssl(log):
    conf = make_conf(address=[("::1", 0)], is_ssl=True)
    listener = gsock.TCP6Socket(("::1", 0), conf, log)
    try:
        port = listener.getsockname()[1]
        assert str(listener) == "https://[::1]:%d" % port
    finally:
        listener.close()
