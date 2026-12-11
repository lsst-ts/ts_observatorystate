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

__all__ = ["add_observatorystate"]

import datetime
import http

import astropy.time
import fastapi
import sqlalchemy as sa

from ..observatorystate import ObservatoryState
from ..shared_state import SharedState, get_shared_state

router = fastapi.APIRouter()


# The pair of decorators avoids a redirect from uvicorn if the trailing "/"
# is not as expected. include_in_schema=False hides one from the API docs.
# https://github.com/tiangolo/fastapi/issues/2060
@router.post("/states", response_model=ObservatoryState)
@router.post("/states/", response_model=ObservatoryState, include_in_schema=False)
async def add_observatorystate(
    salIndex: int = fastapi.Body(..., description="SAL index of the Scheduler CSC"),
    status: int = fastapi.Body(..., description="Observatory state status (integer bitmask)"),
    statusLabels: str = fastapi.Body(..., description="Human-readable labels of the status"),
    note: None | str = fastapi.Body(default=None, description="Note explaining the revision"),
    timestamp: None | datetime.datetime = fastapi.Body(
        default=None,
        description="Optional custom timestamp for tracking purposes; "
        "an ISO string with no timezone information",
    ),
    user_id: str = fastapi.Body(..., description="User ID"),
    user_agent: str = fastapi.Body(
        default=...,
        description="User agent (name of application creating the observatory state)",
    ),
    state: SharedState = fastapi.Depends(get_shared_state),
) -> ObservatoryState:
    """Add an observatory state to the database and return it.

    Notes
    -----
    This is a FastAPI endpoint.
    For more information on FastAPI use of APIRouter,
    see https://fastapi.tiangolo.com/tutorial/.

    Most of the parameters are FastAPI.Body parameters.
    The state parameter is a FastAPI.Depends parameter
    with the database shared state.

    See also:
    - https://fastapi.tiangolo.com/tutorial/\
        body-multiple-params/#singular-values-in-body
    - https://fastapi.tiangolo.com/tutorial/dependencies/\
        #declare-the-dependency-in-the-dependant
    """
    curr_tai = astropy.time.Time.now()

    observatorystate_table = state.observatorystate_db.observatorystate_table
    async with state.observatorystate_db.engine.begin() as connection:
        # Add the observatory state.
        result_insert = await connection.execute(
            observatorystate_table.insert()
            .values(
                site_id=state.site_id,
                salIndex=salIndex,
                status=status,
                statusLabels=statusLabels,
                note=note,
                timestamp=timestamp,
                user_id=user_id,
                user_agent=user_agent,
                date_added=curr_tai.tai.datetime,
            )
            .returning(sa.literal_column("*"))
        )
        row_inserted = result_insert.fetchone()
        if row_inserted is None:
            raise fastapi.HTTPException(
                status_code=http.HTTPStatus.INTERNAL_SERVER_ERROR,
                detail="Couldn't create observatory state entry",
            )

        # Find the observatory state.
        result = await connection.execute(
            observatorystate_table.select().where(observatorystate_table.c.id == row_inserted.id)
        )
        row = result.fetchone()

        return ObservatoryState.from_orm(row)
