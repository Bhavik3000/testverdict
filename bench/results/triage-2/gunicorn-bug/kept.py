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


@pytest.mark.parametrize("is_ssl, scheme", [(False, "http"), (True, "https")])
def test_tcp_listener_accepts_connections_and_describes_itself(log, is_ssl, scheme):
    conf = make_conf(address=[("127.0.0.1", 0)], is_ssl=is_ssl)
    listeners = gsock.create_sockets(conf, log)
    try:
        assert len(listeners) == 1
        host, port = listeners[0].getsockname()
        assert str(listeners[0]) == "%s://127.0.0.1:%d" % (scheme, port)
        assert listeners[0].getblocking() is False
        assert listeners[0].get_inheritable() is True
        with socket.create_connection((host, port), timeout=5):
            assert select.select([listeners[0].sock], [], [], 5)[0]
    finally:
        gsock.close_sockets(listeners)


def test_tcp_backlog_counts_pending_connections(log):
    listener = gsock.TCPSocket(("127.0.0.1", 0), make_conf(), log)
    try:
        with socket.create_connection(listener.getsockname(), timeout=5):
            assert select.select([listener.sock], [], [], 5)[0]
            expected = 1 if sys.platform == "linux" else -1
            assert listener.get_backlog() == expected
    finally:
        listener.close()


# Records what the code does now. Nothing in the project says it is right.
def test_close_releases_socket_and_can_be_repeated(log):
    listener = gsock.TCPSocket(("127.0.0.1", 0), make_conf(), log)
    raw = listener.sock
    listener.close()
    listener.close()
    assert listener.sock is None
    assert raw.fileno() == -1


@pytest.mark.parametrize("from_config", [True, False])
def test_inherited_fd_is_used_instead_of_binding_address(log, from_config):
    original = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    original.bind(("127.0.0.1", 0))
    name = original.getsockname()
    fd = original.detach()
    address = [("127.0.0.1", 0)]
    if from_config:
        conf = make_conf(address=address + [fd])
        listeners = gsock.create_sockets(conf, log)
    else:
        conf = make_conf(address=address)
        listeners = gsock.create_sockets(conf, log, fds=[fd])
    try:
        assert len(listeners) == 1
        assert isinstance(listeners[0], gsock.TCPSocket)
        assert listeners[0].getsockname() == name
    finally:
        for listener in listeners:
            listener.close()


@pytest.mark.parametrize("option", ["certfile", "keyfile"])
def test_missing_ssl_file_is_rejected_at_startup(log, tmp_path, option):
    conf = make_conf(**{option: str(tmp_path / "missing.pem")})
    with pytest.raises(ValueError, match=option):
        gsock.create_sockets(conf, log)


@pytest.mark.parametrize("address", [3.5, None])
def test_unsupported_address_type_raises_type_error(log, address):
    with pytest.raises(TypeError):
        gsock.create_sockets(make_conf(address=[address]), log)


# Records what the code does now. Nothing in the project says it is right.
def test_unix_socket_replaces_stale_socket_and_is_unlinked_on_close(log, unix_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stale:
        stale.bind(unix_path)

    listeners = gsock.create_sockets(make_conf(address=[unix_path]), log)
    try:
        assert str(listeners[0]) == "unix:%s" % unix_path
        assert listeners[0].get_backlog() == -1
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5)
            client.connect(unix_path)
    finally:
        gsock.close_sockets(listeners)
    assert not os.path.exists(unix_path)


def test_close_sockets_keeps_unix_path_when_unlink_false(log, unix_path):
    listener = gsock.UnixSocket(unix_path, make_conf(), log)
    gsock.close_sockets([listener], unlink=False)
    assert listener.sock is None
    assert os.path.exists(unix_path)


# Records what the code does now. Nothing in the project says it is right.
def test_unix_socket_refuses_to_overwrite_regular_file(log, tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("keep me")
    with pytest.raises(ValueError, match="is not a socket"):
        gsock.UnixSocket(str(path), make_conf(), log)
    assert path.read_text() == "keep me"


@pytest.mark.parametrize("protocols", [None, [], ["h1"]])
def test_alpn_is_empty_without_http2_configured(protocols):
    conf = make_conf(http_protocols=protocols)
    assert gsock._get_alpn_protocols(conf) == []


@pytest.mark.parametrize("available", [True, False])
def test_alpn_follows_availability_and_preference_order(monkeypatch, available):
    from gunicorn import http2
    from gunicorn.config import ALPN_PROTOCOL_MAP

    monkeypatch.setattr(http2, "is_http2_available", lambda: available)
    preferred = [p for p in ALPN_PROTOCOL_MAP if p != "h2"] + ["h2"]
    conf = make_conf(http_protocols=preferred + ["unknown"])

    expected = [ALPN_PROTOCOL_MAP[p] for p in preferred] if available else []
    assert gsock._get_alpn_protocols(conf) == expected


# Records what the code does now. Nothing in the project says it is right.
def test_ssl_context_returns_result_of_configured_hook():
    sentinel = object()
    seen = []

    def hook(conf, default_factory):
        seen.append((conf, callable(default_factory)))
        return sentinel

    conf = make_conf(ssl_context=hook)
    assert gsock.ssl_context(conf) is sentinel
    assert seen == [(conf, True)]


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("flag", [True, False])
def test_ssl_wrap_socket_applies_server_side_settings(flag):
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    conf = make_conf(
        ssl_context=lambda conf, factory: context,
        suppress_ragged_eofs=flag,
        do_handshake_on_connect=flag,
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
        with gsock.ssl_wrap_socket(raw, conf) as wrapped:
            assert wrapped.server_side is True
            assert wrapped.suppress_ragged_eofs is flag
            assert wrapped.do_handshake_on_connect is flag


def test_plain_socket_has_no_negotiated_protocol():
    with socket.socket() as plain:
        assert gsock.get_negotiated_protocol(plain) is None
        assert gsock.is_http2_negotiated(plain) is False


@pytest.mark.parametrize("protocol, is_h2", [
    ("h2", True),
    ("http/1.1", False),
    (None, False),
])
def test_negotiated_protocol_is_reported(protocol, is_h2):
    # Stands in for a socket that has completed a handshake with a peer.
    ssl_socket = mock.Mock(spec=ssl.SSLSocket)
    ssl_socket.selected_alpn_protocol.return_value = protocol
    assert gsock.get_negotiated_protocol(ssl_socket) == protocol
    assert gsock.is_http2_negotiated(ssl_socket) is is_h2
