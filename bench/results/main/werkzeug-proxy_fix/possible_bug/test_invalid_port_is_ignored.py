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


def test_invalid_port_is_ignored():
    environ = make_environ(HTTP_X_FORWARDED_PORT="not-a-port")
    assert run(environ, x_port=1)["HTTP_HOST"] == "internal:8000"
