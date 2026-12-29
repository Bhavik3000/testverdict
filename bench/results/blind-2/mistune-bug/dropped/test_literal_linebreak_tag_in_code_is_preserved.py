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


def test_literal_linebreak_tag_in_code_is_preserved():
    # Fails because of a module bug: paragraph() mistakes literal "<linebreak>" text for its internal placeholder.
    token = paragraph({"type": "codespan", "raw": "<linebreak>"})
    assert render(token) == "``<linebreak>``\n"
