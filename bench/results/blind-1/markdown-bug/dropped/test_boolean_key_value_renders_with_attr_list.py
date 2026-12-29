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


def test_boolean_key_value_renders_with_attr_list(render):
    # Expected to fail until the module is fixed: `linenums` is converted to a bool,
    # which cannot be serialized when written to the `<code>` element.
    _, stored = render('``` { .python linenums="true" }\nx\n```', AttrListExtension())

    assert len(stored) == 1
    assert ' linenums="' in stored[0][1]
    assert '>x\n</code></pre>' in stored[0][1]
