# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
Utilities that speed up compilation without changing its result.

During compilation, the device config of an operation is deep-copied for every
operation in the schedule. ``deepcopy`` copies a list element by element in Python,
which is slow for long lists of numbers, such as optimal acquisition weights.

:class:`NumericList` is a regular ``list`` that is copied in one go instead. Numbers
are immutable, so this gives exactly the same result as copying element by element.
"""

from __future__ import annotations

from numbers import Number
from typing import Any


class NumericList(list):
    """
    A list of numbers that is fast to deepcopy.

    It behaves exactly like a ``list``; only ``deepcopy`` is faster.

    .. warning::

        Only put numbers in a ``NumericList``. This is not checked. ``deepcopy`` makes
        a shallow copy, so an item that can change in place (for example a list) would
        be shared between the original and the copy. Use :func:`convert_numeric_lists`
        to create one: it only converts lists that hold nothing but numbers.
    """

    def __deepcopy__(self, memo: Any) -> NumericList:
        # ``deepcopy`` would copy every number separately. Numbers can not be changed
        # in place, so a new list holding the same numbers is an equivalent copy, and
        # creating it is a single fast operation. ``deepcopy`` registers the copy in
        # ``memo`` itself, so a list that occurs twice is still copied only once.
        return NumericList(self)


def is_numeric_list(value: object) -> bool:
    """
    Check if ``value`` is a non-empty plain list of numbers.

    Booleans are not considered numbers, and list subclasses are not considered plain
    lists, so their type is never changed.
    """
    # Exact type instead of isinstance, so list subclasses keep their type
    if type(value) is not list:  # pylint: disable=unidiomatic-typecheck
        return False
    if len(value) == 0:
        return False
    return all(_is_number(item) for item in value)


def _is_number(value: object) -> bool:
    return isinstance(value, Number) and not isinstance(value, bool)


def convert_numeric_lists(value: Any) -> Any:
    """
    Return a copy of ``value`` in which lists of numbers are :class:`NumericList`\\s.

    Plain dicts and lists are searched recursively. Everything else is returned
    unchanged, and ``value`` itself is never modified.

    Parameters
    ----------
    value
        The value to convert, e.g. the ``factory_kwargs`` of an operation config.

    Returns
    -------
    :
        A copy of ``value`` with the lists of numbers converted.

    """
    if is_numeric_list(value):
        return NumericList(value)

    # Exact types instead of isinstance, so dict and list subclasses keep their type
    if type(value) is dict:  # pylint: disable=unidiomatic-typecheck
        return {key: convert_numeric_lists(item) for key, item in value.items()}

    if type(value) is list:  # pylint: disable=unidiomatic-typecheck
        return [convert_numeric_lists(item) for item in value]

    return value
