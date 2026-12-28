class TestwardenError(Exception):
    """A problem the user can act on. The CLI prints the message without a traceback."""

    __test__ = False  # not a pytest class, despite the name
