import pytest

from markdown import Markdown
from markdown.extensions.attr_list import AttrListExtension
from markdown.extensions.codehilite import CodeHiliteExtension
from markdown.extensions.fenced_code import FencedBlockPreprocessor, FencedCodeExtension


def render(source, *extensions, **kwargs):
    # `convert` is Markdown's public entry point, used to observe the stashed HTML.
    md = Markdown(extensions=[FencedCodeExtension(**kwargs), *extensions])
    return md.convert(source)


@pytest.mark.parametrize('fence', ['```', '~~~', '`````'])
def test_block_content_is_escaped(fence):
    source = f'{fence}\n<a href="x">&</a>\n{fence}'
    assert render(source) == (
        '<pre><code>&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;\n</code></pre>'
    )


# Records what the code does now. Nothing in the project says it is right.
def test_shorter_fence_inside_block_is_content():
    assert render('````\n```\n````') == '<pre><code>```\n</code></pre>'


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('header', ['python', '.python', ' python  ', '{.python}', '{ .python }'])
def test_language_forms(header):
    assert render(f'```{header}\nx\n```') == '<pre><code class="language-python">x\n</code></pre>'


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('prefix', ['lang-', ''])
def test_custom_lang_prefix(prefix):
    result = render('```python\nx\n```', lang_prefix=prefix)
    assert result == f'<pre><code class="{prefix}python">x\n</code></pre>'


def test_attrs_id_and_extra_classes():
    result = render('```{ .python .a .b #main }\nx\n```')
    assert result == '<pre id="main" class="a b"><code class="language-python">x\n</code></pre>'


def test_multiple_blocks_are_replaced_and_text_kept():
    md = Markdown()
    pre = FencedBlockPreprocessor(md, {})
    lines = ['before', '```', 'one', '```', 'middle', '~~~', 'two', '~~~', 'after']
    result = pre.run(lines)
    text = '\n'.join(result)
    assert [line for line in result if line in ('before', 'middle', 'after')] == ['before', 'middle', 'after']
    assert 'one' not in text
    assert 'two' not in text
    assert '```' not in text
    assert '~~~' not in text


@pytest.mark.parametrize('lines', [
    ['```', 'never closed'],
    ['````', 'mismatched', '```'],
    ['```{ .python } }', 'x', '```'],
])
def test_invalid_blocks_are_left_unchanged(lines):
    pre = FencedBlockPreprocessor(Markdown(), {})
    assert pre.run(list(lines)) == lines


@pytest.mark.parametrize('header', [
    '{ .python data-x=1 }',
    '{ .python data-x=1 use_pygments=false }',
])
def test_attr_list_adds_key_value_pairs(header):
    result = render(f'```{header}\nx\n```', AttrListExtension())
    assert result == '<pre><code class="language-python" data-x="1">x\n</code></pre>'


@pytest.mark.parametrize('header, with_attr_list', [
    ('{ .python data-x=1 }', False),
    ('{ .python data-x=1 use_pygments=true }', True),
])
def test_key_value_pairs_omitted(header, with_attr_list):
    extensions = [AttrListExtension()] if with_attr_list else []
    result = render(f'```{header}\nx\n```', *extensions)
    assert result == '<pre><code class="language-python">x\n</code></pre>'


@pytest.mark.parametrize('header', ['python hl_lines="1"', '{ .python hl_lines="1" }'])
def test_hl_lines_with_attr_list_and_no_codehilite(header):
    result = render(f'```{header}\nx\n```', AttrListExtension())
    assert result.startswith('<pre><code class="language-python"')
    assert result.endswith('>x\n</code></pre>')


def test_codehilite_receives_extra_classes():
    result = render('```{ .python .extra }\nx = 1\n```', CodeHiliteExtension())
    assert 'class="extra codehilite"' in result


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('extension_setting, header', [
    (False, 'python'),
    (True, '{ .python use_pygments=false }'),
])
def test_use_pygments_false_disables_highlighting(extension_setting, header):
    result = render(f'```{header}\nx = 1\n```', CodeHiliteExtension(use_pygments=extension_setting))
    assert result == '<pre><code class="language-python">x = 1\n</code></pre>'


def test_handle_attrs_sorts_and_converts_values():
    pre = FencedBlockPreprocessor(Markdown(), {})
    result = pre.handle_attrs([
        ('id', 'main'),
        ('.', 'a'),
        ('.', 'b'),
        ('hl_lines', '1 3'),
        ('linenums', 'true'),
        ('noclasses', 'false'),
        ('title', 'T'),
        ('flag', None),
    ])
    assert result == (
        'main',
        ['a', 'b'],
        {'hl_lines': [1, 3], 'linenums': True, 'noclasses': False, 'title': 'T', 'flag': 'flag'},
    )
