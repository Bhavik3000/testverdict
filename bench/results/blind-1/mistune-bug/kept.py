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


@pytest.mark.parametrize(
    "level, marker",
    [(1, "="), (2, "-"), (3, "~"), (4, "^"), (5, '"'), (6, "'")],
)
def test_heading_uses_marker_for_level(level, marker):
    token = {"type": "heading", "attrs": {"level": level}, "children": [text("Title")]}

    assert render(token) == "Title\n" + marker * 5 + "\n"


def test_blank_lines_are_ignored():
    blank = {"type": "blank_line"}

    result = render(blank, paragraph(text("one")), blank, blank, paragraph(text("two")))

    assert result == "one\n\ntwo\n"


@pytest.mark.parametrize(
    "token, expected",
    [
        ({"type": "emphasis", "children": [{"type": "text", "raw": "hi"}]}, "*hi*"),
        ({"type": "strong", "children": [{"type": "text", "raw": "hi"}]}, "**hi**"),
        ({"type": "codespan", "raw": "a|b"}, "``a|b``"),
        (
            {
                "type": "link",
                "attrs": {"url": "https://example.com"},
                "children": [{"type": "text", "raw": "site"}],
            },
            "`site <https://example.com>`__",
        ),
    ],
)
def test_inline_markup(token, expected):
    assert render(paragraph(token)) == expected + "\n"


def test_pipe_in_text_is_escaped():
    assert render(paragraph(text("a |b| c"))) == "a \\|b\\| c\n"


def test_inline_html_is_dropped():
    html = {"type": "inline_html", "raw": "<span>"}

    assert render(paragraph(text("a"), html, text("b"))) == "ab\n"


# Records what the code does now. Nothing in the project says it is right.
def test_softbreak_becomes_space():
    assert render(paragraph(text("a"), {"type": "softbreak"}, text("b"))) == "a b\n"


def test_linebreak_in_paragraph_becomes_line_block():
    result = render(paragraph(text("a"), {"type": "linebreak"}, text("b")))

    assert result == "| a\n| b\n"


# Records what the code does now. Nothing in the project says it is right.
def test_inline_images_are_numbered_and_defined_at_end():
    result = render(paragraph(text("see "), image("a.png", "A"), text(" "), image("b.png", "B")))

    assert result == (
        "see |img-0| |img-1|\n\n"
        ".. |img-0| image:: a.png\n   :alt: A\n\n"
        ".. |img-1| image:: b.png\n   :alt: B\n"
    )


# Records what the code does now. Nothing in the project says it is right.
def test_image_references_do_not_carry_over_between_documents():
    renderer = RSTRenderer()
    state = BlockState()
    renderer([paragraph(text("x "), image("old.png", "old"))], state)

    result = renderer([paragraph(text("y "), image("new.png", "new"))], state)

    assert result == "y |img-0|\n\n.. |img-0| image:: new.png\n   :alt: new\n"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "title, expected",
    [
        (None, ".. figure:: a.png\n\n   caption\n"),
        ("T", ".. figure:: a.png\n   :alt: T\n\n   caption\n"),
    ],
)
def test_lone_image_becomes_figure(title, expected):
    assert render(paragraph(image("a.png", "caption", title))) == expected


def test_code_block_with_language():
    token = {"type": "block_code", "raw": "x = 1\ny = 2\n", "attrs": {"info": "python title"}}

    result = render(token, paragraph(text("after")))

    assert result == ".. code:: python\n\n   x = 1\n   y = 2\n\nafter\n"


def test_code_block_without_language_is_literal_block():
    token = {"type": "block_code", "raw": "x = 1\n"}

    assert render(token) == "::\n\n   x = 1\n"


def test_raw_html_block_is_indented_under_directive():
    token = {"type": "block_html", "raw": "<div>\nhi\n</div>\n"}

    assert render(token) == ".. raw:: html\n\n   <div>\n   hi\n   </div>\n"


# Records what the code does now. Nothing in the project says it is right.
def test_block_quote_after_paragraph_is_only_indented():
    assert render(paragraph(text("intro")), block_quote("quoted")) == "intro\n\n   quoted\n"


# Records what the code does now. Nothing in the project says it is right.
def test_block_quote_after_code_block_is_separated_by_empty_comment():
    code = {"type": "block_code", "raw": "x\n"}

    result = render(code, block_quote("quoted"))

    assert "\n..\n\n   quoted" in result


# Records what the code does now. Nothing in the project says it is right.
def test_thematic_break_and_block_error():
    result = render(
        paragraph(text("a")),
        {"type": "thematic_break"},
        {"type": "block_error", "raw": "oops"},
        paragraph(text("b")),
    )

    assert result == "a\n\n--------------\n\nb\n"


def test_bullet_list_renders_each_item():
    result = render(bullet_list(list_item("one"), list_item("two")))

    assert result.splitlines() == ["- one", "- two"]


@pytest.mark.parametrize("checked, marker", [(True, "[x]"), (False, "[ ]")])
def test_task_list_item_keeps_checkbox(checked, marker):
    item = list_item("job", item_type="task_list_item", checked=checked)

    result = render(bullet_list(item))

    assert marker + " job" in result
