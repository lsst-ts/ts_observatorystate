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

__all__ = [
    "ObservatoryState",
    "OBSERVATORYSTATE_FIELDS",
    "OBSERVATORYSTATE_ORDER_BY_VALUES",
]

import datetime
import uuid

from pydantic import BaseModel, Field


class ObservatoryState(BaseModel):
    """An observatory state model.

    This is a Pydantic model for observatory state revisions.
    Please visit https://docs.pydantic.dev/latest/ for more information
    on Pydantic models.
    """

    id: uuid.UUID = Field(title="Observatory state ID: a UUID that is the primary key.")
    site_id: str = Field(title="Site at which the observatory state was created.")

    salIndex: int = Field(title="SAL index of the Scheduler CSC the observatory state applies to.")
    status: int = Field(title="Observatory state status, as an integer bitmask.")
    statusLabels: str = Field(title="Human-readable labels of the observatory state status.")
    note: None | str = Field(title="Optional note explaining the observatory state revision.")

    user_id: str = Field(title="User ID.")
    user_agent: str = Field(title="User agent: the application that created the observatory state.")

    timestamp: None | datetime.datetime = Field(
        title="Optional user-supplied timestamp, for tracking purposes. "
        "Unlike date_added and date_invalidated, this is not managed by the service."
    )

    date_added: datetime.datetime = Field(title="TAI date at which the observatory state was added.")

    is_valid: bool = Field(description="Is this observatory state still valid (false if deleted or edited).")
    date_invalidated: None | datetime.datetime = Field(
        description="TAI date at which is_valid was last set false."
    )
    parent_id: None | uuid.UUID = Field(
        description="ID of the observatory state this is an edited version of."
    )

    class Config:
        orm_mode = True
        from_attributes = True


# Tuple of valid field names.
# Retrieves the field names from the ObservatoryState class.
OBSERVATORYSTATE_FIELDS = tuple(set(ObservatoryState.schema()["properties"].keys()))


def _make_order_by_values() -> tuple[str, ...]:
    """Make a tuple of valid order_by values for find_observatorystates.

    Returns
    -------
    order_by_values : `tuple[str, ...]`
        A  tuple of all field names,
        plus those same field names with a leading "-".
    """
    order_by_values = []
    for field in ObservatoryState.schema()["properties"]:
        order_by_values += [field, "-" + field]
    return tuple(order_by_values)


# Tuple of valid order_by fields.
# Each of these exists in the ObservatoryState class.
OBSERVATORYSTATE_ORDER_BY_VALUES = _make_order_by_values()
