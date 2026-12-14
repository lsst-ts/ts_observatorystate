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
import uuid

import psycopg
import pytest

from lsst.ts.observatorystate.testutils import (
    assert_good_response,
    assert_states_equal,
    create_test_client,
)


@pytest.mark.asyncio
async def test_delete_observatorystate(postgresql: psycopg.Connection) -> None:
    async with create_test_client(postgresql, num_states=5) as (
        client,
        states,
    ):
        state_to_delete = states[2]
        assert state_to_delete["date_invalidated"] is None
        id = state_to_delete["id"]

        # Delete the observatory state.
        response = await client.delete(f"/observatorystate/states/{id}")
        assert response.status_code == http.HTTPStatus.NO_CONTENT

        response = await client.get(f"/observatorystate/states/{id}")
        deleted_state1 = assert_good_response(response)
        assert not deleted_state1["is_valid"]
        assert deleted_state1["date_invalidated"] is not None

        # Delete the same observatory state again. This should have no effect.
        response = await client.delete(f"/observatorystate/states/{id}")
        assert response.status_code == http.HTTPStatus.NO_CONTENT

        response = await client.get(f"/observatorystate/states/{id}")
        deleted_state2 = assert_good_response(response)
        assert_states_equal(deleted_state1, deleted_state2)

        # Test that a non-existent observatory state returns NOT_FOUND.
        bad_id = uuid.uuid4()
        response = await client.delete(f"/observatorystate/states/{bad_id}")
        assert response.status_code == http.HTTPStatus.NOT_FOUND
