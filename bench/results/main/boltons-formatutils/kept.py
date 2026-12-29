import pytest

from boltons.formatutils import (BaseFormatField,
                                 DeferredValue,
                                 construct_format_field_str,
                                 get_format_args,
                                 infer_positional_format_args,
                                 split_format_str,
                                 tokenize_format_str)


@pytest.mark.parametrize('args, expected', [
    (('name', '', None), '{name}'),
    (('name', '>10', None), '{name:>10}'),
    (('name', '', 'r'), '{name!r}'),
    (('name', '>10', 'r'), '{name!r:>10}'),
    (('', 'd', None), '{:d}'),
    ((None, '', None), ''),
])
def test_construct_format_field_str(args, expected):
    assert construct_format_field_str(*args) == expected


def test_split_format_str():
    result = split_format_str('{a} and {b!r:>4}!')

    assert result == [('', '{a}'), (' and ', '{b!r:>4}'), ('!', None)]


@pytest.mark.parametrize('fstr, expected', [
    ('{} {}', '{0} {1}'),
    ('a {:d} b {!r} c', 'a {0:d} b {1!r} c'),
    ('{.real} {[0]}', '{0.real} {1[0]}'),
    ('{:{}}', '{0:{1}}'),
    ('{{}} {} {{:d}}', '{{}} {0} {{:d}}'),
    ('{{{}}}', '{{{0}}}'),
    ('{name} {2}', '{name} {2}'),
    ('', ''),
])
def test_infer_positional_format_args(fstr, expected):
    assert infer_positional_format_args(fstr) == expected


# Records what the code does now. Nothing in the project says it is right.
def test_get_format_args_splits_positional_and_named():
    result = get_format_args('{noun} is {1:d} years old{punct}')

    assert result == ([(1, int)], [('noun', str), ('punct', str)])


@pytest.mark.parametrize('fstr, expected_type', [
    ('{x:d}', int),
    ('{x:08X}', int),
    ('{x:.2f}', float),
    ('{x:.1%}', float),
    ('{x:s}', str),
    ('{x}', str),
])
def test_get_format_args_nominal_types(fstr, expected_type):
    assert get_format_args(fstr) == ([], [('x', expected_type)])


def test_get_format_args_includes_nested_spec_args():
    result = get_format_args('{value:{width}} {0:{1}}')

    assert result == ([(0, str), (1, str)],
                      [('value', str), ('width', str)])


# Records what the code does now. Nothing in the project says it is right.
def test_get_format_args_lists_repeated_arg_once():
    assert get_format_args('{a} {0} {a} {0}') == ([(0, str)], [('a', str)])


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('fstr', ['{}', '{:d}', '{a.b}', '{a[0]}'])
def test_get_format_args_rejects_anonymous_and_compound(fstr):
    with pytest.raises(ValueError):
        get_format_args(fstr)


def test_tokenize_format_str_returns_literals_and_fields():
    tokens = tokenize_format_str('Hi {name}, you are {:d}.')

    assert [type(t) for t in tokens] == [str, BaseFormatField, str,
                                         BaseFormatField, str]
    assert [str(t) for t in tokens] == ['Hi ', '{name}', ', you are ',
                                        '{0:d}', '.']


def test_tokenize_format_str_without_resolving_positionals():
    tokens = tokenize_format_str('{} {:d}', resolve_pos=False)

    assert [str(t) for t in tokens] == ['{}', ' ', '{:d}']


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('fname, base_name, is_positional', [
    ('greeting', 'greeting', False),
    ('12', '12', True),
    ('', '', True),
    ('0.real', '0', True),
    ('item[key]', 'item', False),
])
def test_base_format_field_name_parts(fname, base_name, is_positional):
    field = BaseFormatField(fname)

    assert field.fname == fname
    assert field.base_name == base_name
    assert field.is_positional is is_positional


# Records what the code does now. Nothing in the project says it is right.
def test_base_format_field_spec_details():
    field = BaseFormatField('x', '{width}.{prec}f')

    assert field.subfields == ['width', 'prec']
    assert field.type_char == 'f'
    assert field.type_func is float


def test_base_format_field_setters_update_fstr():
    field = BaseFormatField('a')

    field.set_fname('b')
    field.set_fspec('>5')
    field.set_conv('r')

    assert field.fstr == '{b!r:>5}'
    assert str(field) == '{b!r:>5}'


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('args, expected', [
    (('a',), "BaseFormatField('a')"),
    (('a', 'd'), "BaseFormatField('a', 'd')"),
    (('a', '', 'r'), "BaseFormatField('a', '', 'r')"),
])
def test_base_format_field_repr(args, expected):
    assert repr(BaseFormatField(*args)) == expected


@pytest.mark.parametrize('kwargs, expected_values, expected_calls', [
    ({}, [1, 1, 1], 1),
    ({'cache_value': False}, [1, 2, 3], 3),
])
def test_deferred_value_caching(kwargs, expected_values, expected_calls):
    calls = []

    def func():
        calls.append(None)
        return len(calls)

    dv = DeferredValue(func, **kwargs)
    assert len(calls) == 0

    assert [dv.get_value() for _ in range(3)] == expected_values
    assert len(calls) == expected_calls


def test_deferred_value_caches_none():
    calls = []
    dv = DeferredValue(lambda: calls.append(None))

    assert dv.get_value() is None
    assert dv.get_value() is None
    assert len(calls) == 1


# Records what the code does now. Nothing in the project says it is right.
def test_deferred_value_conversions():
    dv = DeferredValue(lambda: '42')

    assert int(dv) == 42
    assert float(dv) == 42.0
    assert str(dv) == '42'
    assert repr(dv) == "'42'"


@pytest.mark.parametrize('value, template, expected', [
    (3.14159, '{0:.2f}', '3.14'),
    (7, '{0:03d}', '007'),
    ('hi', '{0:>4}', '  hi'),
    ('hi', '{0!r}', "'hi'"),
])
def test_deferred_value_formats_like_its_value(value, template, expected):
    assert template.format(DeferredValue(lambda: value)) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('value, template, expected', [
    ('42', '{0:d}', '42'),
    ('2.5', '{0:.2f}', '2.50'),
])
def test_deferred_value_format_converts_to_presentation_type(value, template,
                                                             expected):
    assert template.format(DeferredValue(lambda: value)) == expected
