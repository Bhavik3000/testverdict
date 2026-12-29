import pytest

from mistune.core import BlockState
from mistune.renderers.rst import RSTRenderer


def text(raw):
    return {"type": "text", "raw": raw}


def paragraph(*children):
    return {"type": "paragraph", "children": list(children)}


def image(url, alt, title=None):
    attrs = {"url": url}
    if title is not None:
        attrs["title"] = title
    return {"type": "image", "attrs": attrs, "children": [text(alt)]}


def block_quote(raw):
    return {"type": "block_quote", "children": [paragraph(text(raw))]}


def bullet_list(*items):
    return {
        "type": "list",
        "children": list(items),
        "tight": True,
        "bullet": "-",
        "attrs": {"depth": 0, "ordered": False},
    }


def list_item(raw, item_type="list_item", **attrs):
    token = {"type": item_type, "children": [{"type": "block_text", "children": [text(raw)]}]}
    if attrs:
        token["attrs"] = attrs
    return token


def render(*tokens):
    return RSTRenderer()(list(tokens), BlockState())


def test_block_quote_after_figure_is_not_absorbed_into_it():
    result = render(paragraph(image("a.png", "caption")), block_quote("quoted"))

    assert "\n..\n\n   quoted" in result
