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

__all__ = ["get_observatorystate"]

import http

import fastapi

from ..observatorystate import ObservatoryState
from ..shared_state import SharedState, get_shared_state

router = fastapi.APIRouter()


@router.get("/states/{id}", response_model=ObservatoryState)
async def get_observatorystate(
    id: str,
    state: SharedState = fastapi.Depends(get_shared_state),
) -> ObservatoryState:
    """Get one observatory state.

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
    observatorystate_table = state.observatorystate_db.observatorystate_table

    async with state.observatorystate_db.engine.connect() as connection:
        # Find the observatory state.
        result = await connection.execute(
            observatorystate_table.select().where(observatorystate_table.c.id == id)
        )
        row = result.fetchone()

        if row is None:
            raise fastapi.HTTPException(
                status_code=http.HTTPStatus.NOT_FOUND,
                detail=f"No observatory state found with id={id}",
            )

        return ObservatoryState.from_orm(row)
