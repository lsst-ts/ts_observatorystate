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
import random
import uuid

import httpx
import psycopg
import pytest

from lsst.ts.observatorystate.testutils import (
    TEST_SITE_ID,
    ArgDictT,
    StateDictT,
    assert_good_response,
    create_test_client,
)

random.seed(10)


def assert_good_edit_response(
    response: httpx.Response,
    *,
    old_state: StateDictT,
    edit_args: ArgDictT,
) -> StateDictT:
    """Assert that edit_observatorystate succeeded and return the new state.

    Parameters
    ----------
    response : `httpx.Response`
        Response to HTTP request.
    old_state : `StateDictT`
        The observatory state before the edit.
    edit_args : `ArgDictT`
        Arguments to edit_observatorystate.

    Returns
    -------
    new_state: `StateDictT`
        The observatory state after the edit.
    """
    new_state = assert_good_response(response)
    assert str(new_state["parent_id"]) == str(old_state["id"])
    assert new_state["is_valid"]
    assert not old_state["is_valid"]
    assert new_state["date_invalidated"] is None
    assert old_state["date_invalidated"] is not None
    assert new_state["site_id"] == TEST_SITE_ID
    for key in old_state:
        if key in {
            "id",
            "site_id",
            "parent_id",
            "is_valid",
            "date_added",
            "date_invalidated",
        }:
            # These are handled above.
            continue
        elif key in edit_args:
            assert new_state[key] == edit_args[key]
        else:
            assert new_state[key] == old_state[key]
    return new_state


@pytest.mark.asyncio
async def test_edit_observatorystate(postgresql: psycopg.Connection) -> None:
    async with create_test_client(postgresql, num_states=1) as (
        client,
        states,
    ):
        old_id = states[0]["id"]
        get_old_response = await client.get(f"/observatorystate/states/{old_id}")
        assert_good_response(get_old_response)

        full_edit_args = dict(
            salIndex=2,
            status=7,
            statusLabels="New status labels",
            note="New note",
            timestamp="2026-12-11T12:34:56.789000",
            user_id="new user_id",
            user_agent="new user_agent",
        )
        # Repeatedly edit the old observatory state. Each time
        # add a new version with one field omitted,
        # to check that the one field is not changed from the original.
        # After each edit, find the old observatory state and check that
        # the date_invalidated has been suitably updated.
        for del_key in full_edit_args:
            edit_args = full_edit_args.copy()
            del edit_args[del_key]
            edit_response = await client.patch(f"/observatorystate/states/{old_id}", json=edit_args)
            assert_good_response(edit_response)
            get_old_response = await client.get(f"/observatorystate/states/{old_id}")
            old_state = assert_good_response(get_old_response)
            assert_good_edit_response(
                edit_response,
                old_state=old_state,
                edit_args=edit_args,
            )

        # Error: edit an observatory state that does not exist.
        edit_args = full_edit_args.copy()
        bad_id = uuid.uuid4()
        response = await client.patch(f"/observatorystate/states/{bad_id}", json=edit_args)
        assert response.status_code == http.HTTPStatus.NOT_FOUND
