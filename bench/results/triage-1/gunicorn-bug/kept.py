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


@pytest.mark.parametrize("is_ssl, scheme", [(False, "http"), (True, "https")])
def test_create_sockets_tcp_listener(is_ssl, scheme):
    conf = make_conf(address=[("127.0.0.1", 0)], is_ssl=is_ssl)
    listeners = sock.create_sockets(conf, LOG)
    try:
        assert len(listeners) == 1
        listener = listeners[0]
        assert isinstance(listener, sock.TCPSocket)
        port = listener.getsockname()[1]
        assert str(listener) == "%s://127.0.0.1:%d" % (scheme, port)
        assert listener.get_inheritable() is True
        assert listener.getblocking() is False
        with socket.create_connection(("127.0.0.1", port), timeout=5):
            pass
    finally:
        sock.close_sockets(listeners)


@pytest.mark.parametrize("address, expected", [
    (("127.0.0.1", 8000), sock.TCPSocket),
    (("::1", 8000), sock.TCP6Socket),
    ("/some/path.sock", sock.UnixSocket),
])
def test_sock_type_by_address(address, expected):
    assert sock._sock_type(address) is expected


def test_create_sockets_rejects_unsupported_address():
    with pytest.raises(TypeError):
        sock.create_sockets(make_conf(address=[3.5]), LOG)


@pytest.mark.parametrize("option", ["certfile", "keyfile"])
def test_create_sockets_missing_ssl_file(tmp_path, option):
    missing = str(tmp_path / "missing.pem")
    conf = make_conf(address=[("127.0.0.1", 0)], **{option: missing})

    with pytest.raises(ValueError, match=option):
        sock.create_sockets(conf, LOG)


@pytest.mark.parametrize("source", ["address", "fds"])
def test_create_sockets_from_bound_descriptor(source):
    original = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    original.bind(("127.0.0.1", 0))
    name = original.getsockname()
    fd = original.detach()

    if source == "address":
        listeners = sock.create_sockets(make_conf(address=[fd]), LOG)
    else:
        # The configured address must not be bound when fds are supplied.
        conf = make_conf(address=[("127.0.0.1", 0)])
        listeners = sock.create_sockets(conf, LOG, fds=[fd])
    try:
        assert len(listeners) == 1
        assert isinstance(listeners[0], sock.TCPSocket)
        assert listeners[0].getsockname() == name
    finally:
        sock.close_sockets(listeners)


# Records what the code does now. Nothing in the project says it is right.
def test_create_sockets_exits_when_address_in_use(monkeypatch, caplog):
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        address = busy.getsockname()

        with pytest.raises(SystemExit) as excinfo:
            sock.create_sockets(make_conf(address=[address]), LOG)

    assert excinfo.value.code == 1
    assert "Connection in use: %s" % str(address) in caplog.messages
    assert "Can't connect to %s" % str(address) in caplog.messages


# Records what the code does now. Nothing in the project says it is right.
def test_unix_socket_replaces_stale_socket_and_applies_umask(short_dir):
    path = os.path.join(short_dir, "g.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stale:
        stale.bind(path)
    previous = os.umask(0o022)
    try:
        listener = sock.UnixSocket(path, make_conf(umask=0o077), LOG)
        try:
            assert str(listener) == "unix:%s" % path
            assert stat.S_IMODE(os.stat(path).st_mode) & 0o077 == 0
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(path)
        finally:
            listener.close()
        # The process umask is put back after binding.
        assert os.umask(0o022) == 0o022
    finally:
        os.umask(previous)


# Records what the code does now. Nothing in the project says it is right.
def test_unix_socket_refuses_to_remove_regular_file(short_dir):
    path = os.path.join(short_dir, "data")
    with open(path, "w") as f:
        f.write("keep me")

    with pytest.raises(ValueError, match="is not a socket"):
        sock.UnixSocket(path, make_conf(), LOG)

    with open(path) as f:
        assert f.read() == "keep me"


@pytest.mark.parametrize("unlink", [True, False])
def test_close_sockets_unix_unlink(short_dir, unlink):
    path = os.path.join(short_dir, "g.sock")
    listener = sock.UnixSocket(path, make_conf(), LOG)

    sock.close_sockets([listener], unlink=unlink)

    assert listener.sock is None
    assert os.path.exists(path) is not unlink


# Records what the code does now. Nothing in the project says it is right.
def test_close_twice_is_harmless():
    listener = sock.TCPSocket(("127.0.0.1", 0), make_conf(), LOG)
    raw = listener.sock

    listener.close()
    listener.close()

    assert listener.sock is None
    assert raw.fileno() == -1


# Records what the code does now. Nothing in the project says it is right.
def test_close_logs_os_error(caplog):
    caplog.set_level(logging.INFO)
    listener = sock.TCPSocket(("127.0.0.1", 0), make_conf(), LOG)
    real = listener.sock
    failing = mock.Mock()
    failing.close.side_effect = OSError(errno.EBADF, "boom")
    listener.sock = failing
    try:
        listener.close()
    finally:
        real.close()

    assert listener.sock is None
    assert any("Error while closing socket" in m and "boom" in m
               for m in caplog.messages)


# Records what the code does now. Nothing in the project says it is right.
def test_get_backlog_of_idle_tcp_listener():
    listener = sock.TCPSocket(("127.0.0.1", 0), make_conf(), LOG)
    try:
        expected = 0 if sys.platform == "linux" else -1
        assert listener.get_backlog() == expected
    finally:
        listener.close()


@pytest.mark.parametrize("protocols", [
    None,
    [],
    [p for p in ALPN_PROTOCOL_MAP if p != "h2"],
])
def test_alpn_protocols_empty_without_h2(protocols):
    conf = SimpleNamespace(http_protocols=protocols)

    assert sock._get_alpn_protocols(conf) == []


def test_alpn_protocols_keep_preference_order():
    others = [p for p in ALPN_PROTOCOL_MAP if p != "h2"]
    for protocols in (["h2", "unknown"] + others, others + ["unknown", "h2"]):
        expected = []
        if is_http2_available():
            expected = [ALPN_PROTOCOL_MAP[p] for p in protocols
                        if p in ALPN_PROTOCOL_MAP]
        conf = SimpleNamespace(http_protocols=protocols)

        assert sock._get_alpn_protocols(conf) == expected


# Records what the code does now. Nothing in the project says it is right.
def test_ssl_wrap_socket_applies_conf_to_hooked_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    conf = SimpleNamespace(ssl_context=lambda conf, factory: context,
                           suppress_ragged_eofs=False,
                           do_handshake_on_connect=False)
    raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    with raw, sock.ssl_wrap_socket(raw, conf) as wrapped:
        assert wrapped.context is context
        assert wrapped.server_side is True
        assert wrapped.suppress_ragged_eofs is False
        assert wrapped.do_handshake_on_connect is False


@pytest.mark.parametrize("selected, is_h2", [
    ("h2", True),
    ("http/1.1", False),
    (None, False),
])
def test_negotiated_protocol_on_ssl_socket(selected, is_h2):
    ssl_sock = mock.MagicMock(spec=ssl.SSLSocket)
    ssl_sock.selected_alpn_protocol.return_value = selected

    assert sock.get_negotiated_protocol(ssl_sock) == selected
    assert sock.is_http2_negotiated(ssl_sock) is is_h2


def test_negotiated_protocol_on_plain_socket():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as plain:
        assert sock.get_negotiated_protocol(plain) is None
        assert sock.is_http2_negotiated(plain) is False
