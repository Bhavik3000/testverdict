import unicodedata

import pytest

from mistune.core import BlockState
from mistune.renderers.rst import RSTRenderer


def render(*tokens):
    return RSTRenderer()(list(tokens), BlockState())


def text(raw):
    return {"type": "text", "raw": raw}


def paragraph(*children):
    return {"type": "paragraph", "children": list(children)}


def heading(level, raw):
    return {"type": "heading", "attrs": {"level": level}, "children": [text(raw)]}


def image(url, alt, title=None):
    attrs = {"url": url}
    if title is not None:
        attrs["title"] = title
    return {"type": "image", "attrs": attrs, "children": [text(alt)]}


def bullet_list(item_type, *items):
    children = []
    for raw, attrs in items:
        item = {"type": item_type, "children": [{"type": "block_text", "children": [text(raw)]}]}
        if attrs is not None:
            item["attrs"] = attrs
        children.append(item)
    return {
        "type": "list",
        "children": children,
        "tight": True,
        "bullet": "-",
        "attrs": {"depth": 0, "ordered": False},
    }


def test_hard_line_break_in_block_text_leaves_no_placeholder():
    # Fails because of a module bug: block_text() never replaces the internal "<linebreak>" placeholder.
    token = {"type": "block_text", "children": [text("one"), {"type": "linebreak"}, text("two")]}
    result = render(token)
    assert "one" in result
    assert "two" in result
    assert "<linebreak>" not in result
