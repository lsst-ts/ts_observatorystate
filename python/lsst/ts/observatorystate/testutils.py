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
    "TEST_SITE_ID",
    "ArgDictT",
    "StateDictT",
    "assert_good_response",
    "assert_states_equal",
    "cast_special",
    "create_test_client",
    "create_test_database",
    "db_config_from_dsn",
    "dsn_from_connection_info",
    "modify_environ",
]

import collections.abc
import contextlib
import datetime
import http
import os
import random
import typing
import unittest.mock
import uuid

import astropy.time
import httpx
import psycopg
import sqlalchemy.engine
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import create_async_engine

from . import main, shared_state
from .create_tables import create_observatorystate_table
from .observatorystate import OBSERVATORYSTATE_FIELDS

MIN_DATE_RANDOM_STATE = "2021-01-01"
MAX_DATE_RANDOM_STATE = "2022-12-31"

# Range of random SAL indexes and status values.
MAX_RANDOM_SAL_INDEX = 3
MAX_RANDOM_STATUS = 255

TEST_SITE_ID = "test"

StateDictT = dict[str, typing.Any]
ArgDictT = dict[str, typing.Any]

random.seed(47)


@contextlib.asynccontextmanager
async def create_test_client(
    postgresql: psycopg.Connection,
    num_states: int = 0,
    num_edited: int = 0,
) -> collections.abc.AsyncGenerator[tuple[httpx.AsyncClient, list[StateDictT]], None]:
    """Create the test database, test server, and httpx client.

    Parameters
    ----------
    postgresql : `psycopg.Connection`
        A connection to a PostgreSQL database.
    num_states : `int`
        Number of observatory states to create in the test database.
        Default is 0.
    num_edited : `int`
        Number of these observatory states that should be edited versions.
        Default is 0.

    Yields
    ------
    tuple : `tuple[httpx.AsyncClient, list[StateDictT]]`
        A tuple of the httpx client and the observatory states
        in the test database.
    """
    with postgresql as conn:
        postgresql_url = f"postgresql://{conn.info.user}@{conn.info.host}:{conn.info.port}/{conn.info.dbname}"
        states = await create_test_database(
            postgres_url=postgresql_url,
            num_states=num_states,
            num_edited=num_edited,
        )

        dsn = dsn_from_connection_info(conn.info)
        db_config = db_config_from_dsn(dsn)
        with modify_environ(
            SITE_ID=TEST_SITE_ID,
            **db_config,
        ):
            # Note: httpx.AsyncClient does not trigger startup and shutdown
            # events. We could use asgi-lifespan's LifespanManager,
            # but it does not trigger the shutdown event if there is
            # an exception, so it does not seem worth the bother.
            assert not shared_state.has_shared_state()
            await main.startup_event()
            try:
                transport = httpx.ASGITransport(app=main.app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    assert shared_state.has_shared_state()
                    yield client, states
            finally:
                await main.shutdown_event()


@contextlib.contextmanager
def modify_environ(**kwargs: typing.Any) -> collections.abc.Iterator:
    """Context manager to temporarily patch os.environ.

    This calls `unittest.mock.patch` and is only intended for unit tests.

    Parameters
    ----------
    kwargs : `dict` [`str`, `str` or `None`]
        Environment variables to set or clear.
        Each key is the name of an environment variable (with correct case);
        it need not already exist. Each value must be one of:

        * A string value to set the env variable.
        * None to delete the env variable, if present.

    Raises
    ------
    RuntimeError
        If any value in kwargs is not of type `str` or `None`.

    Notes
    -----
    Example of use::

        ...
        def test_foo(self):
            set_value = "Value for $ENV_TO_SET"
            with modify_environ(
                HOME=None,  # Delete this env var
                ENV_TO_SET=set_value,  # Set this env var
            ):
                self.assertNotIn("HOME", os.environ)
                self.assert(os.environ["ENV_TO_SET"], set_value)
    """
    bad_value_strs = [
        f"{name}: {value!r}"
        for name, value in kwargs.items()
        if not isinstance(value, str) and value is not None
    ]
    if bad_value_strs:
        raise RuntimeError(
            "The following arguments are not of type str or None: " + ", ".join(bad_value_strs)
        )

    new_environ = os.environ.copy()
    for name, value in kwargs.items():
        if value is None:
            new_environ.pop(name, None)
        else:
            new_environ[name] = value
    with unittest.mock.patch("os.environ", new_environ):
        yield


def assert_good_response(response: httpx.Response) -> typing.Any:
    """Assert that a response is good and return the data.

    Parameters
    ----------
    response : `httpx.Response`
        The response to check.

    Returns
    -------
    data : `typing.Any`
        The data from the response.
    """
    assert response.status_code == http.HTTPStatus.OK, f"Bad response {response.status_code}: {response.text}"
    data = response.json()
    assert "errors" not in data, f"errors={data['errors']}"
    return data


def assert_states_equal(state1: StateDictT, state2: StateDictT) -> None:
    """Assert that two observatory states are identical.

    Handle the "id" field specially because it may be a uuid.UUID or a str.
    Handle date fields specially because they may be datetime.datetime
    or ISOT strings.

    Parameters
    ----------
    state1 : `StateDictT`
        The first observatory state.
    state2 : `StateDictT`
        The second observatory state.
    """
    assert state1.keys() == state2.keys()
    for field in state1:
        values = [cast_special(value) for value in (state1[field], state2[field])]
        assert values[0] == values[1], f"field {field} unequal: {values[0]!r} != {values[1]!r}"


def cast_special(value: typing.Any) -> typing.Any:
    """Cast special types to plain data types;
    return plain old data types unchanged.

    This allows comparison between values in the database
    and values returned by the web API.

    The special types are:

    * datetime.datetime: converted to an ISO string with "T" separator.
    * datetime.timedelta: converted to float seconds.
    * uuid.UUID: convert to a string.

    Parameters
    ----------
    value : `typing.Any`
        The value to cast.

    Returns
    -------
    value : `typing.Any`
        The cast value.
    """
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep="T")
    elif isinstance(value, datetime.timedelta):
        return value.total_seconds()
    elif isinstance(value, uuid.UUID):
        return str(value)
    return value


def dsn_from_connection_info(conn_info: psycopg.ConnectionInfo) -> dict[str, str]:
    """Get a database dsn from a psycopg.ConnectionInfo.

    Parameters
    ----------
    conn_info : `psycopg.ConnectionInfo`
        The connection info.

    Returns
    -------
    dsn : `dict[str, str]`
        The database dsn.
    """
    return {
        "user": conn_info.user,
        "host": conn_info.host,
        "port": conn_info.port,
        "database": conn_info.dbname,
    }


def db_config_from_dsn(dsn: dict[str, str]) -> dict[str, str]:
    """Get app database configuration arguments from a database dsn.

    Parameters
    ----------
    dsn : `dict[str, str]`
        The database dsn dict.

    Returns
    -------
    db_config : `dict[str, str]`
        The app database configuration arguments,
        as OBSERVATORYSTATE_DB_* environment variables.
    """
    assert dsn.keys() <= {"port", "host", "user", "database"}
    return {f"observatorystate_db_{key}".upper(): str(value) for key, value in dsn.items()}


def random_date(precision: int = 0) -> datetime.datetime:
    """Create a random date between MIN_DATE_RANDOM_STATE
    and MAX_DATE_RANDOM_STATE.

    Parameters
    ----------
    precision : `int`
        The number of decimal digits of seconds.
        If 0 then the output has no decimal point after the seconds field.

    Returns
    -------
    date : `datetime.datetime`
        The random date.
    """
    min_date_unix = astropy.time.Time(MIN_DATE_RANDOM_STATE).unix
    max_date_unix = astropy.time.Time(MAX_DATE_RANDOM_STATE).unix
    dsec = max_date_unix - min_date_unix
    unix_time = min_date_unix + random.random() * dsec
    return astropy.time.Time(unix_time, format="unix", precision=precision).datetime


def random_str(nchar: int) -> str:
    """Create a random string of nchar printable UTF-8 characters.

    The list of characters is limited, but attempts to
    cover a wide range of potentially problematic characters
    including ' " \t \n \\ and an assortment of non-ASCII characters.

    Parameters
    ----------
    nchar : `int`
        The number of characters in the string.

    Returns
    -------
    string : `str`
        The random string.
    """
    chars = list(
        "abcdefgABCDEFG012345 \t\n\r"
        "'\"“”`~!@#$%^&*()-_=+[]{}\\|,.<>/?"
        "¡™£¢∞§¶•ªº–≠“‘”’«»…ÚæÆ≤¯≥˘÷¿"
        "œŒ∑„®‰†ˇ¥ÁüîøØπ∏åÅßÍ∂ÎƒÏ©˝˙Ó∆Ô˚¬ÒΩ¸≈˛çÇ√◊∫ıñµÂ"
        "✅😀⭐️🌈🌎1️⃣🟢❖🍏🪐💫🥕🥑🌮🥗🚠🚞🚀⚓️🚁🚄🏝🧭🕰📡🗝📅🖋🔎❤️☮️"
    )
    return "".join(random.sample(chars, nchar))


def random_state() -> StateDictT:
    """Make one random observatory state, as a dict of field: value.

    All observatory states will have ``id=None``, ``site_id=TEST_SITE_ID``,
    ``is_valid=True``, ``date_invalidated=None``, and ``parent_id=None``.

    String fields are random unicode characters.

    To use:

    * Call multiple times to make a list of observatory states.
    * Sort that list by ``date_added``.
    * Set the ``id`` field of each.
    * Optionally modify some observatory states to be edited versions
      of earlier ones, as follows:

      * Set edited_state["parent_id"] = parent_state["id"]
      * Set parent_state["is_valid"] = False
      * Set parent_state["date_invalidated"] = edited_state["date_added"]

    Returns
    -------
    state : `StateDictT`
        The random observatory state.
    """
    state = dict(
        id=None,
        site_id=TEST_SITE_ID,
        salIndex=random.randint(1, MAX_RANDOM_SAL_INDEX),
        status=random.randint(0, MAX_RANDOM_STATUS),
        statusLabels=random_str(nchar=20),
        note=random_str(nchar=20),
        user_id=random_str(nchar=14),
        user_agent=random_str(nchar=12),
        timestamp=random_date() if random.random() > 0.2 else None,
        date_added=random_date(),
        is_valid=True,
        date_invalidated=None,
        parent_id=None,
    )

    # Check that we have set all fields (not necessarily in order).
    assert set(state) == set(OBSERVATORYSTATE_FIELDS)

    return state


def random_states(num_states: int, num_edited: int) -> list[StateDictT]:
    """Make a list of random observatory states, each a dict of field: value.

    Parameters
    ----------
    num_states : `int`
        Number of observatory states.
    num_edited : `int`
        Number of these observatory states that should be edited versions
        of earlier ones.

    Returns
    -------
    states : `list[StateDictT]`
        The random observatory states.

    Notes
    -----
    The list will be in order of increasing ``date_added``.
    """
    state_list = [random_state() for i in range(num_states)]
    state_list.sort(key=lambda state: state["date_added"])
    for state in state_list:
        state["id"] = uuid.uuid4()

    # Create edited observatory states.
    parent_id_set: set[uuid.UUID] = set()
    edited_states: list[StateDictT] = list(
        # [1:] because there is no older state to be the parent.
        random.sample(state_list[1:], num_edited)
    )
    edited_states.sort(key=lambda state: state["date_added"])
    for i, state in enumerate(edited_states):
        while True:
            parent_state = random.choice(state_list[0 : i + 1])
            if parent_state["id"] not in parent_id_set:
                parent_id_set.add(parent_state["id"])
                break
        state["parent_id"] = parent_state["id"]
        parent_state["is_valid"] = False
        parent_state["date_invalidated"] = state["date_added"]
    return state_list


async def create_test_database(
    postgres_url: str,
    num_states: int,
    num_edited: int = 0,
) -> list[StateDictT]:
    """Create a test database, initialize it with random observatory states,
    and return the observatory states.

    Parameters
    ----------
    postgres_url : `str`
        URL to PostgreSQL database.
    num_states : `int`
        Number of observatory states.
    num_edited : `int`
        Number of these observatory states that should be edited versions
        of earlier ones. Must be 0 or < ``num_states``.

    Returns
    -------
    states : `list[StateDictT]`
        The randomly created observatory states. Each is a dict of
        field: value and all fields are set.
    """
    if num_edited > 0 and num_edited >= num_states:
        raise ValueError(f"num_edited={num_edited} must be zero or less than num_states={num_states}")
    sa_url = sqlalchemy.engine.make_url(postgres_url)
    sa_url = sa_url.set(drivername="postgresql+asyncpg")
    engine = create_async_engine(sa_url, future=True)

    sa_metadata = MetaData()
    table = create_observatorystate_table(sa_metadata)
    async with engine.begin() as connection:
        await connection.run_sync(sa_metadata.create_all)

    states = random_states(num_states=num_states, num_edited=num_edited)
    async with engine.begin() as connection:
        for state in states:
            # Do not insert the "is_valid" field because it is computed.
            pruned_state = state.copy()
            del pruned_state["is_valid"]

            result = await connection.execute(
                table.insert().values(**pruned_state).returning(table.c.id, table.c.is_valid)
            )
            data = result.fetchone()
            if data is None:
                raise RuntimeError(f"Failed to insert observatory state into the database: {pruned_state!r}")
            assert state["id"] == data.id
            assert state["is_valid"] == data.is_valid

    await engine.dispose()
    return states
