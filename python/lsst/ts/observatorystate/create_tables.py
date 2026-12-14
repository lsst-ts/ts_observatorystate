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
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

__all__ = [
    "SITE_ID_LEN",
    "create_observatorystate_table",
]

import uuid

import sqlalchemy as sa
import sqlalchemy.types as saty
from sqlalchemy.dialects.postgresql import UUID

# Length of the site_id field.
SITE_ID_LEN = 16


def create_observatorystate_table(metadata: sa.MetaData) -> sa.Table:
    """Make a model of the observatorystate table.

    Parameters
    ----------
    metadata : `sa.MetaData`
        SQLAlchemy metadata object.

    Returns
    -------
    table : `sa.Table`
        SQLAlchemy table object for observatorystate.
    """
    table = sa.Table(
        "observatorystate",
        metadata,
        # See https://stackoverflow.com/a/49398042 for UUID:
        sa.Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column("site_id", saty.String(length=SITE_ID_LEN)),
        sa.Column("salIndex", saty.Integer(), nullable=False),
        sa.Column("status", saty.Integer(), nullable=False),
        sa.Column("statusLabels", saty.String(), nullable=False),
        sa.Column("note", saty.Text()),
        sa.Column("user_id", saty.String(), nullable=False),
        sa.Column("user_agent", saty.String(), nullable=False),
        sa.Column("timestamp", saty.DateTime(), nullable=True),
        sa.Column("date_added", saty.DateTime(), nullable=False),
        sa.Column(
            "is_valid",
            saty.Boolean(),
            sa.Computed("date_invalidated is null"),
            nullable=False,
        ),
        sa.Column("date_invalidated", saty.DateTime(), nullable=True),
        sa.Column("parent_id", UUID(as_uuid=True), nullable=True),
        # Constraints
        sa.ForeignKeyConstraint(["parent_id"], ["observatorystate.id"]),
    )

    for name in (
        "user_id",
        "date_added",
        "timestamp",
    ):
        sa.Index(f"idx_{name}", table.columns[name])

    return table
