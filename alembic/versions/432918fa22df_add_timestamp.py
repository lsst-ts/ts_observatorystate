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

"""add timestamp

Revision ID: 432918fa22df
Revises: a622a758d7c0
Create Date: 2026-12-11 11:45:07.278661

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "432918fa22df"
down_revision = "a622a758d7c0"
branch_labels = None
depends_on = None


def upgrade(log, table_names):
    op.add_column("observatorystate", sa.Column("timestamp", sa.DateTime(), nullable=True))
    op.create_index("idx_timestamp", "observatorystate", ["timestamp"], unique=False)


def downgrade(log, table_names):
    op.drop_index("idx_timestamp", table_name="observatorystate")
    op.drop_column("observatorystate", "timestamp")
