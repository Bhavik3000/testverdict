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


def test_heading_underline_covers_wide_characters():
    # Fails because of a module bug: heading() sizes the underline by character count, not column width.
    title = "\u6a19\u984c\u6a19\u984c"
    width = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in title)
    lines = render(heading(1, title)).splitlines()
    assert lines[0] == title
    assert len(lines[1]) >= width
