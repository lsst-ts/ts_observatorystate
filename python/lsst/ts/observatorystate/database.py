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

__all__ = ["ObservatoryStateDatabase"]

import asyncio

import sqlalchemy as sa
import sqlalchemy.engine
import structlog
from sqlalchemy.ext.asyncio import create_async_engine


class ObservatoryStateDatabase:
    """Connection to the observatorystate database and tables creation.

    Create observatorystate table if it doesn't exist.

    Parameters
    ----------
    observatorystate_table : `sa.Table`
        ObservatoryState table.
    url : `str`
        URL of observatorystate database server in the form:
        postgresql://[user[:password]@][netloc][:port][/dbname]
    """

    def __init__(self, observatorystate_table: sa.Table, url: str):
        self._closed = False
        self.url = url
        self.logger = structlog.get_logger("ObservatoryStateDatabase")
        sa_url = sqlalchemy.engine.make_url(url)
        sa_url = sa_url.set(drivername="postgresql+asyncpg")
        self.engine = create_async_engine(sa_url, future=True, pool_pre_ping=True)
        self.observatorystate_table = observatorystate_table
        self.start_task = asyncio.create_task(self.start())

    async def start(self) -> None:
        """Create the table in the database."""
        self.logger.info("Create table")
        async with self.engine.begin() as connection:
            await connection.run_sync(self.observatorystate_table.metadata.create_all)

    async def close(self) -> None:
        """Close the database engine and all connections."""
        if self._closed:
            return
        self._closed = True
        self.start_task.cancel()
        await self.engine.dispose()
