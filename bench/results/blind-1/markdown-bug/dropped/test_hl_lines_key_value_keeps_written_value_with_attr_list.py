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


def test_hl_lines_key_value_keeps_written_value_with_attr_list(render):
    # Expected to fail until the module is fixed: `handle_attrs` parses `hl_lines` into a list,
    # and that list is then written to the `<code>` element instead of the value on the code block.
    _, stored = render('``` { .python hl_lines="1 2" }\nx\ny\n```', AttrListExtension())

    assert stored[0][1] == (
        '<pre><code class="language-python" hl_lines="1 2">x\ny\n</code></pre>'
    )
