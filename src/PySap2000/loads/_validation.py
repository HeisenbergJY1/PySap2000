"""Scalar validators for native load-assignment columns."""


def integer(value):
    return type(value) is int


def boolean(value):
    return type(value) is bool


def boolean_flag(value):
    return type(value) is bool or type(value) is int and value in (0, 1)


def text_value(value):
    # Joint pattern names can be explicitly empty.
    return isinstance(value, str)
