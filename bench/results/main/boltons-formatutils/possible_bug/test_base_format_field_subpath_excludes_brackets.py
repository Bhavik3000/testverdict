import pytest

from boltons.formatutils import (BaseFormatField,
                                 DeferredValue,
                                 construct_format_field_str,
                                 get_format_args,
                                 infer_positional_format_args,
                                 split_format_str,
                                 tokenize_format_str)


def test_base_format_field_subpath_excludes_brackets():
    field = BaseFormatField('obj.items[0]')

    assert field.subpath == ['items', '0']
