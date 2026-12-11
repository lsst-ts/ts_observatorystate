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

__all__ = ["delete_observatorystate"]

import http

import astropy.time
import fastapi
import sqlalchemy as sa

from ..shared_state import SharedState, get_shared_state

router = fastapi.APIRouter()


@router.delete("/states/{id}", status_code=http.HTTPStatus.NO_CONTENT)
async def delete_observatorystate(
    id: str,
    state: SharedState = fastapi.Depends(get_shared_state),
) -> fastapi.Response:
    """Delete an observatory state by marking it invalid.

    A no-op if the observatory state is already marked invalid.

    If the observatory state is valid: set ``is_valid`` false
    and ``date_invalidated`` to the current date.

    Notes
    -----
    This is a FastAPI endpoint.
    For more information on FastAPI use of APIRouter,
    see https://fastapi.tiangolo.com/tutorial/.

    The id parameter is a FastAPI.Path parameter.
    The state parameter is a FastAPI.Depends parameter
    with the database shared state.

    See also:
    - https://fastapi.tiangolo.com/tutorial/path-params/
    - https://fastapi.tiangolo.com/tutorial/dependencies/\
        #declare-the-dependency-in-the-dependant
    """
    current_tai = astropy.time.Time.now().tai.datetime

    observatorystate_table = state.observatorystate_db.observatorystate_table

    # Delete the observatory state by setting date_invalidated to the current
    # TAI time (if not already set). Note: coalesce returns the first
    # non-null value from a list of values.
    async with state.observatorystate_db.engine.begin() as connection:
        result = await connection.execute(
            observatorystate_table.update()
            .where(observatorystate_table.c.id == id)
            .values(date_invalidated=sa.func.coalesce(observatorystate_table.c.date_invalidated, current_tai))
        )

    if result.rowcount == 0:
        raise fastapi.HTTPException(
            status_code=http.HTTPStatus.NOT_FOUND,
            detail=f"No observatory state found with id={id}",
        )
    return fastapi.Response(status_code=http.HTTPStatus.NO_CONTENT)
