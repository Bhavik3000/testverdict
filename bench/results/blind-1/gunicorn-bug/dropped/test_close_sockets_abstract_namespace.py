#
# This file is part of gunicorn released under the MIT license.
# See the NOTICE for more information.

"""Tests for gunicorn.sock.

These need a POSIX system: they use Unix sockets and file descriptors.
"""

import errno
import logging
import os
import socket
import ssl
import stat
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest import mock

import pytest

from gunicorn import sock
from gunicorn.config import ALPN_PROTOCOL_MAP
from gunicorn.http2 import is_http2_available

LOG = logging.getLogger("test_gunicorn_sock")


def make_conf(**overrides):
    values = {
        "address": [],
        "reuse_port": False,
        "backlog": 8,
        "is_ssl": False,
        "umask": 0,
        "uid": os.geteuid() if hasattr(os, "geteuid") else 0,
        "gid": os.getegid() if hasattr(os, "getegid") else 0,
        "certfile": None,
        "keyfile": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.fixture
def short_dir():
    # Unix socket paths have a small length limit, which tmp_path can exceed.
    with tempfile.TemporaryDirectory() as path:
        yield path


@pytest.mark.parametrize("name", ["\0gunicorn-test", b"\0gunicorn-test"])
def test_close_sockets_abstract_namespace(name):
    # Abstract sockets have no file, so closing them must not try to unlink.
    closed = []
    listener = SimpleNamespace(getsockname=lambda: name,
                               close=lambda: closed.append(True))

    sock.close_sockets([listener])

    assert closed == [True]
