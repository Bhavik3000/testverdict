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


@pytest.mark.parametrize(
    "token, expected",
    [
        ({"type": "emphasis", "children": [text("a")]}, "*a*"),
        ({"type": "strong", "children": [text("a")]}, "**a**"),
        ({"type": "codespan", "raw": "a|b"}, "``a|b``"),
        (
            {"type": "link", "attrs": {"url": "https://example.com"}, "children": [text("site")]},
            "`site <https://example.com>`__",
        ),
        (text("a|b"), r"a\|b"),
    ],
)
def test_inline_markup(token, expected):
    assert render(paragraph(token)) == expected + "\n"


def test_inline_html_is_dropped():
    html = {"type": "inline_html", "raw": "<span>"}
    assert render(paragraph(text("a"), html, text("b"))) == "ab\n"


@pytest.mark.parametrize("level, marker", [(1, "="), (2, "-"), (3, "~"), (4, "^"), (5, '"'), (6, "'")])
def test_heading_underline(level, marker):
    assert render(heading(level, "Title")) == "Title\n" + marker * 5 + "\n"


def test_blank_lines_are_ignored():
    blank = {"type": "blank_line"}
    assert render(paragraph(text("a")), blank, blank, paragraph(text("b"))) == "a\n\nb\n"


def test_hard_line_break_makes_line_block():
    token = paragraph(text("one"), {"type": "linebreak"}, text("two"))
    assert render(token) == "| one\n| two\n"


# Records what the code does now. Nothing in the project says it is right.
def test_inline_images_become_numbered_substitutions():
    token = paragraph(text("see "), image("a.png", "first"), text(" and "), image("b.png", "second"))
    assert render(token) == (
        "see |img-0| and |img-1|\n\n"
        ".. |img-0| image:: a.png\n   :alt: first\n\n"
        ".. |img-1| image:: b.png\n   :alt: second\n"
    )


# Records what the code does now. Nothing in the project says it is right.
def test_image_numbering_restarts_for_each_document():
    renderer = RSTRenderer()
    state = BlockState()
    first = renderer([paragraph(text("x "), image("a.png", "a"))], state)
    second = renderer([paragraph(text("x "), image("b.png", "b"))], state)
    assert "|img-0|" in first
    assert second == "x |img-0|\n\n.. |img-0| image:: b.png\n   :alt: b\n"


# Records what the code does now. Nothing in the project says it is right.
def test_lone_image_becomes_figure():
    result = render(paragraph(image("a.png", "caption", "tip")))
    assert result == ".. figure:: a.png\n   :alt: tip\n\n   caption\n"


@pytest.mark.parametrize(
    "info, expected",
    [
        (None, "::\n\n   x = 1\n   y = 2\n"),
        ("python title", ".. code:: python\n\n   x = 1\n   y = 2\n"),
    ],
)
def test_block_code(info, expected):
    token = {"type": "block_code", "raw": "x = 1\ny = 2\n"}
    if info:
        token["attrs"] = {"info": info}
    result = render(token, paragraph(text("after")))
    assert result.startswith(expected)
    assert result.endswith("\n\nafter\n")


def test_block_html_is_wrapped_in_raw_directive():
    token = {"type": "block_html", "raw": "<div>\nhi\n</div>\n"}
    assert render(token) == ".. raw:: html\n\n   <div>\n   hi\n   </div>\n"


def test_block_quote_after_paragraph_is_only_indented():
    quote = {"type": "block_quote", "children": [paragraph(text("q"))]}
    assert render(paragraph(text("a")), quote) == "a\n\n   q\n"


# Records what the code does now. Nothing in the project says it is right.
def test_block_quote_after_code_is_separated_by_empty_comment():
    code = {"type": "block_code", "raw": "x\n"}
    quote = {"type": "block_quote", "children": [paragraph(text("q"))]}
    result = render(code, {"type": "blank_line"}, quote)
    assert "\n\n..\n\n   q" in result


# Records what the code does now. Nothing in the project says it is right.
def test_thematic_break_and_block_error():
    result = render({"type": "thematic_break"}, {"type": "block_error"}, paragraph(text("a")))
    assert result == "--------------\n\na\n"


def test_unordered_list_items():
    result = render(bullet_list("list_item", ("a", None), ("b", None)))
    assert [line for line in result.splitlines() if line] == ["- a", "- b"]


# Records what the code does now. Nothing in the project says it is right.
def test_task_list_items_show_checkbox():
    token = bullet_list("task_list_item", ("done", {"checked": True}), ("todo", {"checked": False}))
    result = render(token)
    assert "[x] done" in result
    assert "[ ] todo" in result
