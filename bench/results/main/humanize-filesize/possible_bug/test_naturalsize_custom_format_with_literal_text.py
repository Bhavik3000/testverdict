"""Tests for humanize.filesize."""

from __future__ import annotations

import pytest

from humanize.filesize import naturalsize


def test_naturalsize_custom_format_with_literal_text():
    assert naturalsize(3000, format="[%.1f]") == "[3.0] kB"
