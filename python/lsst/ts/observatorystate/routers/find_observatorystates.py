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

__all__ = ["find_observatorystates"]

import datetime
import enum
import http

import fastapi
import sqlalchemy as sa

from ..observatorystate import OBSERVATORYSTATE_ORDER_BY_VALUES, ObservatoryState
from ..shared_state import SharedState, get_shared_state

router = fastapi.APIRouter()


class TriState(str, enum.Enum):
    either = "either"
    true = "true"
    false = "false"


OBSERVATORYSTATE_ORDER_BY_SET = set(OBSERVATORYSTATE_ORDER_BY_VALUES)

# Map of list-valued query arguments to the column they select on.
LIST_ARG_COLUMNS = {
    "site_ids": "site_id",
    "salIndexes": "salIndex",
    "statuses": "status",
    "user_ids": "user_id",
    "user_agents": "user_agent",
}

# Text query arguments that select on "column contains value".
CONTAINS_ARG_NAMES = ("statusLabels", "note")


@router.get("/states", response_model=list[ObservatoryState])
@router.get("/states/", response_model=list[ObservatoryState], include_in_schema=False)
async def find_observatorystates(
    site_ids: None | list[str] = fastapi.Query(
        default=None,
        description="Site IDs. Repeat the parameter for each value.",
    ),
    salIndexes: None | list[int] = fastapi.Query(
        default=None,
        description="SAL indexes of the Scheduler CSC. Repeat the parameter for each value.",
    ),
    statuses: None | list[int] = fastapi.Query(
        default=None,
        description="Observatory state statuses. Repeat the parameter for each value.",
    ),
    statusLabels: None | str = fastapi.Query(
        default=None,
        description="Status labels contains...",
    ),
    note: None | str = fastapi.Query(
        default=None,
        description="Note contains...",
    ),
    user_ids: None | list[str] = fastapi.Query(
        default=None,
        description="User IDs. Repeat the parameter for each value.",
    ),
    user_agents: None | list[str] = fastapi.Query(
        default=None,
        description="User agents (which app created the observatory state). "
        "Repeat the parameter for each value.",
    ),
    min_date_added: None | datetime.datetime = fastapi.Query(
        default=None,
        description="Minimum date the observatory state was added, inclusive; "
        "TAI as an ISO string with no timezone information",
    ),
    max_date_added: None | datetime.datetime = fastapi.Query(
        default=None,
        description="Maximum date the observatory state was added, exclusive; "
        "TAI as an ISO string with no timezone information",
    ),
    min_timestamp: None | datetime.datetime = fastapi.Query(
        default=None,
        description="Minimum custom timestamp, inclusive; an ISO string with no timezone information",
    ),
    max_timestamp: None | datetime.datetime = fastapi.Query(
        default=None,
        description="Maximum custom timestamp, exclusive; an ISO string with no timezone information",
    ),
    has_timestamp: None | bool = fastapi.Query(
        default=None,
        description="Does this observatory state have a non-null timestamp?",
    ),
    is_valid: TriState = fastapi.Query(
        default=TriState.true,
        description="Is the observatory state valid? (False if deleted or superseded)",
    ),
    has_parent_id: None | bool = fastapi.Query(
        default=None,
        description="Does this observatory state have a non-null parent ID?",
    ),
    order_by: None | list[str] = fastapi.Query(
        default=None,
        description="Fields to sort by. "
        "Prefix a name with - for descending order, e.g. -id. "
        "Repeat the parameter for each value.",
    ),
    offset: int = fastapi.Query(
        default=0,
        description="The number of observatory states to skip.",
        ge=0,
    ),
    limit: int = fastapi.Query(
        default=50,
        description="The maximum number of observatory states to return.",
        gt=1,
    ),
    state: SharedState = fastapi.Depends(get_shared_state),
) -> list[ObservatoryState]:
    """Find observatory states stored in the database
    and return a list of them.

    Notes
    -----
    This is a FastAPI endpoint.
    For more information on FastAPI use of APIRouter,
    see https://fastapi.tiangolo.com/tutorial/.

    Most of the parameters are FastAPI.Query parameters.
    The state parameter is a FastAPI.Depends parameter
    with the database shared state.

    See also:
    - https://fastapi.tiangolo.com/tutorial/\
        query-params-str-validations/
    - https://fastapi.tiangolo.com/tutorial/\
        dependencies/#declare-the-dependency-in-the-dependant
    """
    observatorystate_table = state.observatorystate_db.observatorystate_table

    # Names of selection arguments
    select_arg_names = (
        "site_ids",
        "salIndexes",
        "statuses",
        "statusLabels",
        "note",
        "user_ids",
        "user_agents",
        "min_date_added",
        "max_date_added",
        "min_timestamp",
        "max_timestamp",
        "has_timestamp",
        "is_valid",
        "has_parent_id",
    )

    # Compute the columns to order by.
    # If order_by does not include "id" then append it, to make the order
    # repeatable. Otherwise different calls can return data in different
    # orders, which is a disaster when using limit and offset.
    order_by_columns: list[sa.sql.elements.UnaryExpression] = []
    if order_by is None:
        order_by = ["id"]
    else:
        order_by_set = set(order_by)
        bad_fields = order_by_set - OBSERVATORYSTATE_ORDER_BY_SET
        if bad_fields:
            raise fastapi.HTTPException(
                status_code=http.HTTPStatus.BAD_REQUEST,
                detail=f"Invalid order_by fields: {sorted(bad_fields)}; "
                + f"allowed values are {OBSERVATORYSTATE_ORDER_BY_VALUES}",
            )
        if not order_by_set & {"id", "-id"}:
            order_by.append("id")
    for item in order_by:
        if item.startswith("-"):
            column_name = item[1:]
            column = observatorystate_table.columns[column_name]
            order_by_columns.append(sa.sql.desc(column))
        else:
            column_name = item
            column = observatorystate_table.columns[column_name]
            order_by_columns.append(sa.sql.asc(column))

    async with state.observatorystate_db.engine.connect() as connection:
        conditions = []
        # Handle minimums and maximums
        for key in select_arg_names:
            value = locals()[key]
            if value is None:
                continue
            if key.startswith("min_"):
                column = observatorystate_table.columns[key[4:]]
                conditions.append(column >= value)
            elif key.startswith("max_"):
                column = observatorystate_table.columns[key[4:]]
                conditions.append(column < value)
            elif key.startswith("has_"):
                column = observatorystate_table.columns[key[4:]]
                if value:
                    conditions.append(column != None)  # noqa
                else:
                    conditions.append(column == None)  # noqa
            elif key in LIST_ARG_COLUMNS:
                # Note: the list cannot be empty, because the array is passed
                # by listing the parameter once per value.
                column = observatorystate_table.columns[LIST_ARG_COLUMNS[key]]
                conditions.append(column.in_(value))
            elif key in CONTAINS_ARG_NAMES:
                column = observatorystate_table.columns[key]
                conditions.append(column.contains(value))
            elif key == "is_valid":
                if value != TriState.either:
                    logical_value = value == TriState.true
                    column = observatorystate_table.columns[key]
                    conditions.append(column == logical_value)
            else:
                raise RuntimeError(f"Bug: unrecognized key: {key}")

        if conditions:
            full_conditions = sa.sql.and_(*conditions)
        else:
            full_conditions = sa.sql.and_(True)
        result = await connection.execute(
            observatorystate_table.select()
            .where(full_conditions)
            .order_by(*order_by_columns)
            .limit(limit)
            .offset(offset)
        )
        rows = result.fetchall()

        return [ObservatoryState.from_orm(row) for row in rows]
