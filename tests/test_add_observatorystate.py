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

import http

import httpx
import psycopg
import pytest

from lsst.ts.observatorystate.testutils import (
    TEST_SITE_ID,
    StateDictT,
    assert_good_response,
    cast_special,
    create_test_client,
)


def assert_good_add_response(response: httpx.Response, add_args: dict) -> StateDictT:
    """Check the response from a successful add_observatorystate request.

    Parameters
    ----------
    response : `httpx.Response`
        Response to HTTP request.
    add_args : `dict`
        Arguments to add_observatorystate.

    Returns
    -------
    state: `StateDictT`
        The observatory state added.
    """
    state = assert_good_response(response)
    assert state["is_valid"]
    assert state["parent_id"] is None
    assert state["date_invalidated"] is None
    assert state["site_id"] == TEST_SITE_ID
    for key, value in add_args.items():
        assert cast_special(state[key]) == cast_special(value)
    return state


@pytest.mark.asyncio
async def test_add_observatorystate(postgresql: psycopg.Connection) -> None:
    async with create_test_client(postgresql, num_states=0) as (
        client,
        states,
    ):
        # Add an observatory state with only the required fields specified.
        add_args = dict(
            salIndex=1,
            status=3,
            statusLabels="OPERATIONAL|DAYTIME",
            user_id="test_add_observatorystate",
            user_agent="pytest",
        )
        for suffix in ("", "/"):
            response = await client.post("/observatorystate/states" + suffix, json=add_args)
            state = assert_good_add_response(response=response, add_args=add_args)
            assert state["note"] is None
            assert state["timestamp"] is None

        # Add an observatory state with all fields specified.
        add_args_with_note = dict(add_args, note="A note", timestamp="2026-12-11T12:34:56.789000")
        response = await client.post("/observatorystate/states", json=add_args_with_note)
        assert_good_add_response(response=response, add_args=add_args_with_note)


@pytest.mark.asyncio
async def test_add_observatorystate_missing_field(postgresql: psycopg.Connection) -> None:
    async with create_test_client(postgresql, num_states=0) as (
        client,
        states,
    ):
        full_add_args = dict(
            salIndex=1,
            status=3,
            statusLabels="OPERATIONAL|DAYTIME",
            user_id="test_add_observatorystate_missing_field",
            user_agent="pytest",
        )
        for del_key in full_add_args:
            add_args = full_add_args.copy()
            del add_args[del_key]
            response = await client.post("/observatorystate/states", json=add_args)
            assert response.status_code == http.HTTPStatus.UNPROCESSABLE_ENTITY
