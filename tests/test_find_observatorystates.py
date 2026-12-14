# This file is part of ts_observatorystate.
#
# Developed for the Vera C. Rubin Observatory Telescope and Site Systems.
# This product includes software developed by the LSST Project
# (https://www.lsst.org).
# See the COPYRIGHT file at the top-level directory of this distribution
# for details of code ownership.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

import collections.abc
import http
import itertools
import random
import typing

import httpx
import psycopg
import pytest

from lsst.ts.observatorystate.observatorystate import OBSERVATORYSTATE_FIELDS
from lsst.ts.observatorystate.testutils import (
    StateDictT,
    assert_good_response,
    assert_states_equal,
    cast_special,
    create_test_client,
)

random.seed(11)

# Map of list-valued find argument name: field name.
COLLECTION_ARGS = {
    "user_ids": "user_id",
    "user_agents": "user_agent",
    "salIndexes": "salIndex",
    "statuses": "status",
}


class DocStringDecorator:
    """Decorator to add a doc string to a function.

    Unlike the standard technique, this works with f strings
    """

    def __init__(self, doc: str):
        self.doc = doc

    def __call__(self, func: collections.abc.Callable) -> collections.abc.Callable:
        func.__doc__ = self.doc
        return func


def assert_good_find_response(
    response: httpx.Response,
    states: list[StateDictT],
    predicate: collections.abc.Callable,
) -> list[StateDictT]:
    """Assert that the correct observatory states were found.

    Parameters
    ----------
    response : `httpx.Response`
        Response from find_observatorystates command.
    states : `list[StateDictT]`
        All observatory states in the database (in any order).
    predicate : `collections.abc.Callable`
        Callable that takes one observatory state and returns True
        if it meets the find criteria, False if not.

    Returns
    -------
    found_states : `list[StateDictT]`
        Observatory states that meet the find criteria.
    """
    found_states = assert_good_response(response)
    for state in found_states:
        assert predicate(state), f"state {state} does not match {predicate.__doc__}"
    missing_states = get_missing_states(states, found_states)
    for state in missing_states:
        assert not predicate(state), f"state {state} matches {predicate.__doc__}"

    return found_states


def assert_states_ordered(states: list[StateDictT], order_by: list[str]) -> None:
    """Assert that a list of observatory states is ordered as specified.

    Parameters
    ----------
    states : `list[StateDictT]`
        Observatory states to test.
    order_by : `list[str]`
        Field names by which the data should be ordered.
        Each name can be prefixed by "-" to mean descending order.
    """
    full_order_by = list(order_by)
    if not ("id" in order_by or "-id" in order_by):
        full_order_by.append("id")
    state1: None | dict = None
    for state2 in states:
        if state1 is not None:
            assert_two_states_ordered(
                state1=state1,
                state2=state2,
                order_by=full_order_by,
            )
        state1 = state2


def assert_two_states_ordered(state1: StateDictT, state2: StateDictT, order_by: list[str]) -> None:
    """Assert that two observatory states are ordered as specified.

    Parameters
    ----------
    state1 : `StateDictT`
        An observatory state.
    state2 : `StateDictT`
        The next observatory state.
    order_by : `list[str]`
        Field names by which the data should be ordered.
        Each name can be prefixed by "-" to mean descending order.
    """
    for key in order_by:
        if key.startswith("-"):
            field = key[1:]
            desired_cmp_result = 1
        else:
            field = key
            desired_cmp_result = -1
        val1 = state1[field]
        val2 = state2[field]
        cmp_result = cmp_state_field(val1, val2)
        if cmp_result == desired_cmp_result:
            # These two observatory states are fine
            return
        elif cmp_result != 0:
            raise AssertionError(
                f"states mis-ordered in key {key}: state1[{field!r}]={val1!r}, state2[{field!r}]={val2!r}"
            )


def cmp_state_field(val1: typing.Any, val2: typing.Any) -> int:
    """Compare two observatory state field values.

    Parameters
    ----------
    val1 : `typing.Any`
        Value of field in first observatory state.
    val2 : `typing.Any`
        Value of field in second observatory state.

    Returns
    -------
    cmp_result : `int`
        Return -1 if val1 < val2, 0 if val1 == val2, 1 if val1 > val2.
        None sorts last, as in PostgreSQL.
    """
    if val1 == val2:
        return 0
    elif val1 is None:
        return 1
    elif val2 is None:
        return -1
    elif val1 > val2:
        return 1
    return -1


def get_missing_states(
    states: list[StateDictT],
    found_states: list[StateDictT],
) -> list[StateDictT]:
    """Get observatory states that were not found.

    Parameters
    ----------
    states : `list[StateDictT]`
        All observatory states in the database (in any order).
    found_states : `list[StateDictT]`
        Observatory states that were found.

    Returns
    -------
    missing_states : `list[StateDictT]`
        Observatory states that were not found.
    """
    found_ids = set(str(found_state["id"]) for found_state in found_states)
    return [state for state in states if str(state["id"]) not in found_ids]


@pytest.mark.asyncio
async def test_find_observatorystates(postgresql: psycopg.Connection) -> None:
    num_states = 12
    num_edited = 6  # Must be at least 4 in order to test ranges.
    async with create_test_client(postgresql, num_states=num_states, num_edited=num_edited) as (
        client,
        states,
    ):
        # Make a list of find arguments and associated predicates.
        # Each entry is a tuple of:
        # * dict of find arg name: value
        # * predicate: function that takes an observatory state dict
        #   and returns True if it matches the query
        find_args_predicates: list[tuple[dict[str, typing.Any], collections.abc.Callable]] = list()

        # Range arguments: min_<field>, max_<field>.
        for field in ("date_added", "timestamp"):
            values = sorted(state[field] for state in states if state[field] is not None)
            assert len(values) >= 4, f"not enough values for {field}"
            min_name = f"min_{field}"
            max_name = f"max_{field}"
            min_value = values[1]
            max_value = values[-1]
            assert max_value > min_value

            @DocStringDecorator(f"state[{field!r}] not None and >= {min_value}.")
            def test_min(
                state: StateDictT,
                field: str = field,
                min_value: typing.Any = min_value,
            ) -> bool:
                min_value = cast_special(min_value)
                value = cast_special(state[field])
                return value is not None and value >= min_value

            @DocStringDecorator(f"state[{field!r}] not None and < {max_value}.")
            def test_max(
                state: StateDictT,
                field: str = field,
                max_value: typing.Any = max_value,
            ) -> bool:
                max_value = cast_special(max_value)
                value = cast_special(state[field])
                return value is not None and value < max_value

            find_args_predicates += [
                ({min_name: min_value}, test_min),
                ({max_name: max_value}, test_max),
            ]

            # Test that an empty range (max <= min) returns no states.
            # There is no point combining this with other tests,
            # so test it now instead of adding it to find_args_predicates.
            empty_range_args = {min_name: min_value, max_name: min_value}
            response = await client.get(
                "/observatorystate/states",
                params=empty_range_args,
            )
            found_states = assert_good_response(response)
            assert len(found_states) == 0

        # Collection arguments, with a list of values.
        num_to_find = 2
        for arg_name, field in COLLECTION_ARGS.items():
            states_to_find = random.sample(states, num_to_find)
            values = [state[field] for state in states_to_find]

            @DocStringDecorator(f"state[{field!r}] in {values}")
            def test_collection(
                state: StateDictT,
                field: str = field,
                values: list[typing.Any] = values,
            ) -> bool:
                return state[field] in values

            find_args_predicates.append(({arg_name: values}, test_collection))

        # "Contains" arguments: these specify a substring to match.
        # Search for one character out of one observatory state,
        # in hopes more than one (though one is fine)
        # and fewer than all states (not a good test) will match.
        for field in ("statusLabels", "note"):
            value = states[2][field][1:2]
            if value == "\\":
                # A backslash escapes the next character,
                # so include that character, as well.
                value = states[2][field][1:3]

            @DocStringDecorator(f"{value!r} in state[{field!r}]")
            def test_contains(
                state: StateDictT,
                field: str = field,
                value: str = value,
            ) -> bool:
                return value in state[field]

            find_args_predicates.append(({field: value}, test_contains))

        # has_<field> arguments (for fields that may be null).
        for field in ("parent_id", "timestamp"):
            arg_name = f"has_{field}"

            @DocStringDecorator(f"state[{field!r}] is not None")
            def test_has(state: StateDictT, field: str = field) -> bool:
                return state[field] is not None

            @DocStringDecorator(f"state[{field!r}] is None")
            def test_has_not(state: StateDictT, field: str = field) -> bool:
                return state[field] is None

            find_args_predicates += [
                ({arg_name: True}, test_has),
                ({arg_name: False}, test_has_not),
            ]

        # Tri-state boolean fields.
        for field in ("is_valid",):

            @DocStringDecorator(f"state[{field!r}] is True")
            def test_true(state: StateDictT, field: str = field) -> bool:
                return state[field] is True

            @DocStringDecorator(f"state[{field!r}] is False")
            def test_false(state: StateDictT, field: str = field) -> bool:
                return state[field] is False

            @DocStringDecorator(f"state[{field!r}] is either")
            def test_either(state: StateDictT, field: str = field) -> bool:
                return True

            find_args_predicates += [
                ({field: "true"}, test_true),
                ({field: "false"}, test_false),
                ({field: "either"}, test_either),
            ]

        def add_is_valid_default(
            find_args: dict[str, typing.Any], predicate: collections.abc.Callable
        ) -> collections.abc.Callable:
            """Handle the fact that is_valid defaults to True."""
            if "is_valid" in find_args:
                return predicate

            @DocStringDecorator(f'{predicate.__doc__} and state["is_valid"] is True')
            def predicate_and_is_valid(state: StateDictT) -> bool:
                return predicate(state) and state["is_valid"] is True

            return predicate_and_is_valid

        # Test single requests: one entry from find_args_predicates.
        for find_args, predicate in find_args_predicates:
            response = await client.get("/observatorystate/states", params=find_args)
            assert_good_find_response(response, states, add_is_valid_default(find_args, predicate))

        # Test pairs of requests: two entries from find_args_predicates,
        # which are ``and``-ed together.
        for (
            (find_args1, predicate1),
            (find_args2, predicate2),
        ) in itertools.product(find_args_predicates, find_args_predicates):
            find_args = find_args1.copy()
            find_args.update(find_args2)
            if len(find_args) < len(find_args1) + len(find_args2):
                # Overlapping arguments makes the predicates invalid.
                continue

            @DocStringDecorator(f"{predicate1.__doc__} and {predicate2.__doc__}")
            def and_predicates(
                state: StateDictT,
                predicate1: collections.abc.Callable = predicate1,
                predicate2: collections.abc.Callable = predicate2,
            ) -> bool:
                return predicate1(state) and predicate2(state)

            response = await client.get("/observatorystate/states", params=find_args)
            assert_good_find_response(response, states, add_is_valid_default(find_args, and_predicates))

        # Test that find with no arguments finds all is_valid states.
        def is_valid_predicate(state: StateDictT) -> bool:
            """state["is_valid"] is True"""
            return state["is_valid"] is True

        response = await client.get("/observatorystate/states", params=dict())
        assert_good_find_response(response, states, is_valid_predicate)

        # Check order_by one field
        # Note: SQL databases sort strings differently than Python.
        # Rather than try to mimic Postgresql's sorting in Python,
        # issue the order_by command but do not test the resulting
        # order if ordering by a string field.
        fields = list(OBSERVATORYSTATE_FIELDS)
        str_fields = {
            "site_id",
            "statusLabels",
            "note",
            "user_id",
            "user_agent",
        }
        for field, prefix in itertools.product(fields, ("", "-")):
            order_by = [prefix + field]
            find_args: dict[str, typing.Any] = dict(order_by=order_by)
            response = await client.get("/observatorystate/states", params=find_args)
            found_states = assert_good_response(response)
            if field not in str_fields:
                assert_states_ordered(states=found_states, order_by=order_by)

            paged_states: list[StateDictT] = []
            limit = 2
            find_args["limit"] = limit
            while len(paged_states) < len(found_states):
                num_remaining = len(found_states) - len(paged_states)
                # Check limit and offset
                response = await client.get("/observatorystate/states", params=find_args)
                new_paged_states = assert_good_response(response)
                paged_states += new_paged_states
                assert len(new_paged_states) == min(limit, num_remaining)
                find_args["offset"] = find_args.get("offset", 0) + len(new_paged_states)

            # Run one more find that should return no states
            response = await client.get("/observatorystate/states", params=find_args)
            no_more_paged_states = assert_good_response(response)
            assert len(no_more_paged_states) == 0

            assert len(found_states) == len(paged_states)

            # Compare paged to unpaged states
            for state1, state2 in zip(found_states, paged_states):
                assert_states_equal(state1, state2)

        # Check order_by two fields
        for field1, field2 in itertools.product(fields, fields):
            order_by = [field1, field2]
            find_args = {"order_by": order_by}
            response = await client.get("/observatorystate/states", params=find_args)
            found_states = assert_good_response(response)
            if field1 not in str_fields and field2 not in str_fields:
                assert_states_ordered(states=found_states, order_by=order_by)

        # Check invalid order_by fields
        for bad_order_by in ("not_a_field", "+id"):
            find_args = {"order_by": [bad_order_by]}
            response = await client.get("/observatorystate/states", params=find_args)
            assert response.status_code == http.HTTPStatus.BAD_REQUEST

        # Check that limit must be > 1
        response = await client.get("/observatorystate/states", params={"limit": 0})
        assert response.status_code == http.HTTPStatus.UNPROCESSABLE_ENTITY

        # Check that offset must be >= 0
        response = await client.get("/observatorystate/states", params={"offset": -1})
        assert response.status_code == http.HTTPStatus.UNPROCESSABLE_ENTITY
