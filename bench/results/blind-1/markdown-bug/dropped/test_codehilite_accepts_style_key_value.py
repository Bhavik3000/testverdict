import pytest

from markdown import Markdown
from markdown.extensions.attr_list import AttrListExtension
from markdown.extensions.codehilite import CodeHiliteExtension
from markdown.extensions.fenced_code import FencedBlockPreprocessor, FencedCodeExtension


@pytest.fixture
def render(monkeypatch):
    """Run the preprocessor and return (output lines, [(placeholder, html), ...])."""
    def _render(source, *extensions, **config):
        md = Markdown()
        for extension in extensions:
            extension.extendMarkdown(md)
        FencedCodeExtension(**config).extendMarkdown(md)

        stored = []
        real_store = md.htmlStash.store

        def recording_store(html):
            placeholder = real_store(html)
            stored.append((placeholder, html))
            return placeholder

        # The real stash still does the work; this only keeps the HTML readable.
        monkeypatch.setattr(md.htmlStash, 'store', recording_store)
        lines = md.preprocessors['fenced_code_block'].run(source.split('\n'))
        return lines, stored

    return _render


def test_codehilite_accepts_style_key_value(render):
    # Expected to fail until the module is fixed: a `style` key on the code block collides
    # with the `style` argument passed to `CodeHilite`, raising a TypeError.
    lines, stored = render(
        '``` { .python style="color: red" }\nvalue = 1\n```', CodeHiliteExtension()
    )

    assert len(stored) == 1
    assert 'value' in stored[0][1]
    assert [line for line in lines if line] == [stored[0][0]]
