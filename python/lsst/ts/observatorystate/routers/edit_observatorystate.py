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

__all__ = ["edit_observatorystate"]

import datetime
import http

import astropy.time
import fastapi
import sqlalchemy as sa

from ..observatorystate import ObservatoryState
from ..shared_state import SharedState, get_shared_state

router = fastapi.APIRouter()


@router.patch("/states/{id}", response_model=ObservatoryState)
async def edit_observatorystate(
    id: str,
    salIndex: None | int = fastapi.Body(default=None, description="SAL index of the Scheduler CSC"),
    status: None | int = fastapi.Body(default=None, description="Observatory state status (integer bitmask)"),
    statusLabels: None | str = fastapi.Body(default=None, description="Human-readable labels of the status"),
    note: None | str = fastapi.Body(default=None, description="Note explaining the revision"),
    timestamp: None | datetime.datetime = fastapi.Body(
        default=None,
        description="Custom timestamp for tracking purposes; an ISO string with no timezone information",
    ),
    user_id: None | str = fastapi.Body(default=None, description="User ID"),
    user_agent: None | str = fastapi.Body(
        default=None,
        description="User agent (which app created the observatory state)",
    ),
    state: SharedState = fastapi.Depends(get_shared_state),
) -> ObservatoryState:
    """Edit an existing observatory state stored in the database
    and return the edited observatory state.

    The process is:

    - Read the observatory state to edit; call this the parent.
    - Create a new observatory state using the parent data,
      overridden by the new user-supplied data.
      Set parent_id of the new observatory state to the id of the parent,
      in order to provide a link to the parent.
    - Set date_invalidated=now on the parent.

    Notes
    -----
    This is a FastAPI endpoint.
    For more information on FastAPI use of APIRouter,
    see https://fastapi.tiangolo.com/tutorial/.

    Most of the parameters are FastAPI.Body parameters.
    id is a FastAPI.Path parameter.
    The state parameter is a FastAPI.Depends parameter
    with the database shared state.

    See also:
    - https://fastapi.tiangolo.com/tutorial/\
        body-multiple-params/#singular-values-in-body
    - https://fastapi.tiangolo.com/tutorial/path-params/
    - https://fastapi.tiangolo.com/tutorial/dependencies/\
        #declare-the-dependency-in-the-dependant
    """
    observatorystate_table = state.observatorystate_db.observatorystate_table

    parent_id = id

    request_data = dict()
    for name in (
        "salIndex",
        "status",
        "statusLabels",
        "note",
        "timestamp",
        "user_id",
        "user_agent",
    ):
        value = locals()[name]
        if value is not None:
            request_data[name] = value

    async with state.observatorystate_db.engine.begin() as connection:
        # Find the parent observatory state.
        get_parent_result = await connection.execute(
            observatorystate_table.select().where(observatorystate_table.c.id == parent_id).with_for_update()
        )
        parent_row = get_parent_result.fetchone()
        if parent_row is None:
            raise fastapi.HTTPException(
                status_code=http.HTTPStatus.NOT_FOUND,
                detail=f"Observatory state with id={parent_id} not found",
            )

        # Add new observatory state.
        new_data = parent_row._asdict().copy()
        new_data.update(request_data)
        for field in ("id", "is_valid", "date_invalidated"):
            del new_data[field]
        current_tai = astropy.time.Time.now().tai.datetime
        new_data["site_id"] = state.site_id
        new_data["parent_id"] = parent_id
        add_row_result = await connection.execute(
            observatorystate_table.insert().values(**new_data).returning(sa.literal_column("*"))
        )
        row_inserted = add_row_result.fetchone()

        # Mark the parent observatory state as invalid.
        await connection.execute(
            observatorystate_table.update()
            .where(observatorystate_table.c.id == parent_id)
            .values(date_invalidated=current_tai)
        )

        # Find the new observatory state.
        result = await connection.execute(
            observatorystate_table.select().where(observatorystate_table.c.id == row_inserted.id)
        )
        row = result.fetchone()

    return ObservatoryState.from_orm(row)
