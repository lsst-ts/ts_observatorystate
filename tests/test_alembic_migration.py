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

import collections.abc
import contextlib
import os
import pathlib
import subprocess

import psycopg
import pytest
import sqlalchemy as sa
import sqlalchemy.engine
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.ext.asyncio.engine import AsyncConnection, AsyncEngine
from sqlalchemy.future.engine import Connection

from lsst.ts.observatorystate.create_tables import create_observatorystate_table
from lsst.ts.observatorystate.testutils import (
    db_config_from_dsn,
    dsn_from_connection_info,
    modify_environ,
)

# Root of the package, where alembic.ini lives.
ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]


@contextlib.asynccontextmanager
async def create_database(
    postgresql: psycopg.Connection,
) -> collections.abc.AsyncGenerator[AsyncEngine, None]:
    """Create an empty database and set env vars to point to it.

    Parameters
    ----------
    postgresql : `psycopg.Connection`
        Connection to the PostgreSQL server.

    Yields
    ------
    engine : `sqlalchemy.ext.asyncio.engine.AsyncEngine`
        Engine connected to the database.
    """
    with postgresql as conn:
        postgresql_url = f"postgresql://{conn.info.user}@{conn.info.host}:{conn.info.port}/{conn.info.dbname}"
        async_url = sqlalchemy.engine.make_url(postgresql_url)
        async_url = async_url.set(drivername="postgresql+asyncpg")

        dsn = dsn_from_connection_info(conn.info)
        db_config = db_config_from_dsn(dsn)
        with modify_environ(**db_config):
            engine = create_async_engine(async_url)
            try:
                yield engine
            finally:
                await engine.dispose()


def run_alembic(*args: str) -> None:
    """Run an alembic command in the package root directory.

    Parameters
    ----------
    *args : `str`
        Arguments to alembic, e.g. "upgrade", "head".
    """
    subprocess.run(["alembic", *args], env=os.environ.copy(), cwd=ROOT_DIR, check=True)


async def get_column_info(
    connection: AsyncConnection, table: str
) -> list[sa.engine.interfaces.ReflectedColumn]:
    """Get column info for a specified table.

    Parameters
    ----------
    connection : `sqlalchemy.ext.asyncio.engine.AsyncConnection`
        Async connection
    table : `str`
        Table name

    Returns
    -------
    info : `list[dict[str, typing.Any]]`
        A list of dicts, with one entry per column.
        Each dict includes the following keys:
        "name", "type", "nullable", "default", and "autoincrement"
    """

    def _impl(connection: Connection) -> list[sa.engine.interfaces.ReflectedColumn]:
        """Synchronous implementation.

        Inspect does not work with an async connection
        """
        inspector = inspect(connection)
        return inspector.get_columns(table)

    return await connection.run_sync(_impl)


async def get_table_names(connection: AsyncConnection) -> list[str]:
    """Get the names of tables in the observatorystate database.

    Parameters
    ----------
    connection : `sqlalchemy.ext.asyncio.engine.AsyncConnection`
        Async connection

    Returns
    -------
    table_names : `list[str]`
        A list of table names.
    """

    def _impl(connection: Connection) -> list[str]:
        """Synchronous implementation.

        Inspect does not work with an async connection
        """
        inspector = inspect(connection)
        return inspector.get_table_names()

    return await connection.run_sync(_impl)


@pytest.mark.asyncio
async def test_upgrade_downgrade(postgresql: psycopg.Connection) -> None:
    async with create_database(postgresql) as engine:
        async with engine.connect() as connection:
            table_names = await get_table_names(connection)
            assert table_names == []

        run_alembic("upgrade", "head")

        async with engine.connect() as connection:
            table_names = await get_table_names(connection)
            assert set(table_names) == {"alembic_version", "observatorystate"}

            # The migrated table must match the table model.
            expected_table = create_observatorystate_table(sa.MetaData())
            column_info = await get_column_info(connection, "observatorystate")
            columns = {item["name"]: item for item in column_info}
            assert set(columns) == set(expected_table.columns.keys())
            for column in expected_table.columns:
                assert columns[column.name]["nullable"] == column.nullable, (
                    f"column {column.name} nullable mismatch"
                )

        run_alembic("downgrade", "base")

        async with engine.connect() as connection:
            table_names = await get_table_names(connection)
            assert set(table_names) == {"alembic_version"}
