from __future__ import annotations

from wsgiref.util import setup_testing_defaults

import pytest

from werkzeug.middleware.proxy_fix import ProxyFix


def make_environ(**extra):
    environ = {
        "REMOTE_ADDR": "10.0.0.1",
        "HTTP_HOST": "internal:8000",
        "SERVER_NAME": "internal",
        "SERVER_PORT": "8000",
        "SCRIPT_NAME": "/app",
        "wsgi.url_scheme": "http",
    }
    environ.update(extra)
    setup_testing_defaults(environ)
    return environ


def run(environ, **kwargs):
    seen = {}

    def app(environ, start_response):
        seen.update(environ)
        return [b""]

    ProxyFix(app, **kwargs)(environ, lambda status, headers, exc_info=None: None)
    return seen


def test_defaults_trust_only_for_and_proto():
    result = run(
        make_environ(
            HTTP_X_FORWARDED_FOR="203.0.113.5",
            HTTP_X_FORWARDED_PROTO="https",
            HTTP_X_FORWARDED_HOST="example.com",
            HTTP_X_FORWARDED_PORT="443",
            HTTP_X_FORWARDED_PREFIX="/prefix",
        )
    )
    assert result["REMOTE_ADDR"] == "203.0.113.5"
    assert result["wsgi.url_scheme"] == "https"
    assert result["HTTP_HOST"] == "internal:8000"
    assert result["SCRIPT_NAME"] == "/app"


@pytest.mark.parametrize(
    ("trusted", "expected"),
    [
        (0, "10.0.0.1"),
        (1, "3.3.3.3"),
        (2, "2.2.2.2"),
        (3, "1.1.1.1"),
        (4, "10.0.0.1"),
    ],
)
def test_trusted_count_selects_value_from_the_right(trusted, expected):
    environ = make_environ(HTTP_X_FORWARDED_FOR="1.1.1.1, 2.2.2.2, 3.3.3.3")
    assert run(environ, x_for=trusted)["REMOTE_ADDR"] == expected


@pytest.mark.parametrize(
    ("option", "header", "key", "value"),
    [
        ("x_for", "HTTP_X_FORWARDED_FOR", "REMOTE_ADDR", "203.0.113.5"),
        ("x_proto", "HTTP_X_FORWARDED_PROTO", "wsgi.url_scheme", "https"),
        ("x_host", "HTTP_X_FORWARDED_HOST", "HTTP_HOST", "example.com"),
        ("x_prefix", "HTTP_X_FORWARDED_PREFIX", "SCRIPT_NAME", "/prefix"),
    ],
)
def test_each_header_sets_its_key_using_its_own_count(option, header, key, value):
    environ = make_environ(**{header: f"{value}, other"})
    assert run(environ, **{option: 2})[key] == value


def test_empty_header_is_ignored():
    result = run(make_environ(HTTP_X_FORWARDED_FOR=""))
    assert result["REMOTE_ADDR"] == "10.0.0.1"


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("example.com", "example.com:443"),
        ("example.com:8000", "example.com:443"),
        ("[::1]", "[::1]:443"),
        ("[::1]:8000", "[::1]:443"),
    ],
)
def test_port_replaces_or_adds_host_port(host, expected):
    environ = make_environ(HTTP_HOST=host, HTTP_X_FORWARDED_PORT="443")
    assert run(environ, x_port=1)["HTTP_HOST"] == expected


def test_port_applies_to_forwarded_host():
    environ = make_environ(
        HTTP_X_FORWARDED_HOST="example.com", HTTP_X_FORWARDED_PORT="8443"
    )
    result = run(environ, x_host=1, x_port=1)
    assert result["HTTP_HOST"] == "example.com:8443"


def test_server_name_and_port_are_not_modified():
    environ = make_environ(
        HTTP_X_FORWARDED_HOST="example.com", HTTP_X_FORWARDED_PORT="443"
    )
    result = run(environ, x_host=1, x_port=1)
    assert result["SERVER_NAME"] == "internal"
    assert result["SERVER_PORT"] == "8000"


# Records what the code does now. Nothing in the project says it is right.
def test_port_without_host_header_does_not_add_one():
    environ = make_environ(HTTP_X_FORWARDED_PORT="443")
    del environ["HTTP_HOST"]
    assert "HTTP_HOST" not in run(environ, x_port=1)


def test_original_values_are_stored():
    environ = make_environ(
        HTTP_X_FORWARDED_FOR="203.0.113.5",
        HTTP_X_FORWARDED_PROTO="https",
        HTTP_X_FORWARDED_HOST="example.com",
        HTTP_X_FORWARDED_PREFIX="/prefix",
    )
    result = run(environ, x_host=1, x_prefix=1)
    assert result["werkzeug.proxy_fix.orig"] == {
        "REMOTE_ADDR": "10.0.0.1",
        "wsgi.url_scheme": "http",
        "HTTP_HOST": "internal:8000",
        "SCRIPT_NAME": "/app",
    }


def test_returns_wrapped_app_response():
    body = [b"hello"]

    def app(environ, start_response):
        start_response("201 Created", [])
        return body

    statuses = []
    result = ProxyFix(app)(
        make_environ(), lambda status, headers, exc_info=None: statuses.append(status)
    )
    assert result is body
    assert statuses == ["201 Created"]
