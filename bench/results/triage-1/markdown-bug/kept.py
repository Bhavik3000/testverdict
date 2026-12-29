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


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('opening, closing, lang_attr', [
    ('```', '```', ''),
    ('~~~', '~~~', ''),
    ('```python', '```', ' class="language-python"'),
    ('``` .python', '```  ', ' class="language-python"'),
    ('~~~~ c#', '~~~~', ' class="language-c#"'),
])
def test_fence_styles_and_language(render, opening, closing, lang_attr):
    lines, stored = render(f'{opening}\nx = 1\n{closing}')

    assert [html for _, html in stored] == [f'<pre><code{lang_attr}>x = 1\n</code></pre>']
    assert [line for line in lines if line] == [stored[0][0]]


def test_code_is_html_escaped(render):
    _, stored = render('```\n<a href="x">&amp;</a>\n```')

    assert stored[0][1] == (
        '<pre><code>&lt;a href=&quot;x&quot;&gt;&amp;amp;&lt;/a&gt;\n</code></pre>'
    )


def test_multiple_blocks_keep_surrounding_text(render):
    lines, stored = render('before\n```\none\n```\nbetween\n~~~\ntwo\n~~~\nafter')

    assert [html for _, html in stored] == [
        '<pre><code>one\n</code></pre>',
        '<pre><code>two\n</code></pre>',
    ]
    assert [line for line in lines if line] == [
        'before', stored[0][0], 'between', stored[1][0], 'after'
    ]


# Records what the code does now. Nothing in the project says it is right.
def test_longer_fence_can_contain_shorter_fence(render):
    _, stored = render('````\n```\ninner\n```\n````')

    assert [html for _, html in stored] == ['<pre><code>```\ninner\n```\n</code></pre>']


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('source', [
    '```\nnever closed',
    '```\nmismatched\n~~~',
    '````\nshort close\n```',
    '  ```\nindented\n  ```',
])
def test_non_matching_fences_are_left_alone(render, source):
    lines, stored = render(source)

    assert stored == []
    assert lines == source.split('\n')


def test_invalid_braces_are_skipped_and_later_block_processed(render):
    lines, stored = render('``` {.a} }\ncode\n```\n\n~~~\nok\n~~~')

    assert [html for _, html in stored] == ['<pre><code>ok\n</code></pre>']
    assert lines[:3] == ['``` {.a} }', 'code', '```']


# Records what the code does now. Nothing in the project says it is right.
def test_custom_lang_prefix(render):
    _, stored = render('```python\nx\n```', lang_prefix='lang-')

    assert stored[0][1] == '<pre><code class="lang-python">x\n</code></pre>'


# Records what the code does now. Nothing in the project says it is right.
def test_attrs_set_id_language_and_extra_classes(render):
    _, stored = render('``` { .python .foo .bar #example }\nx\n```')

    assert stored[0][1] == (
        '<pre id="example" class="foo bar"><code class="language-python">x\n</code></pre>'
    )


def test_key_values_omitted_without_attr_list(render):
    _, stored = render('``` { .python data-name="demo" }\nx\n```')

    assert stored[0][1] == '<pre><code class="language-python">x\n</code></pre>'


# Records what the code does now. Nothing in the project says it is right.
def test_key_values_added_and_escaped_with_attr_list(render):
    _, stored = render(
        '``` { .python data-name="a<b" use_pygments=false }\nx\n```',
        AttrListExtension(),
    )

    assert stored[0][1] == (
        '<pre><code class="language-python" data-name="a&lt;b">x\n</code></pre>'
    )


def test_handle_attrs_sorts_and_converts_values():
    processor = FencedBlockPreprocessor(Markdown(), {})

    result = processor.handle_attrs([
        ('id', 'main'),
        ('.', 'one'),
        ('.', 'two'),
        ('hl_lines', '1 3'),
        ('linenums', 'yes'),
        ('guess_lang', 'no'),
        ('title', 'T'),
        ('flag', None),
    ])

    assert result == (
        'main',
        ['one', 'two'],
        {'hl_lines': [1, 3], 'linenums': True, 'guess_lang': False, 'title': 'T', 'flag': 'flag'},
    )


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('extension_options, header', [
    ({'use_pygments': False}, '``` { .python }'),
    ({}, '``` { .python use_pygments=false }'),
])
def test_pygments_can_be_disabled_with_codehilite(render, extension_options, header):
    _, stored = render(f'{header}\nx\n```', CodeHiliteExtension(**extension_options))

    assert stored[0][1] == '<pre><code class="language-python">x\n</code></pre>'


def test_codehilite_puts_block_classes_before_css_class(render):
    _, stored = render('``` { .python .extra }\nx = 1\n```', CodeHiliteExtension())

    assert 'class="extra codehilite"' in stored[0][1]
