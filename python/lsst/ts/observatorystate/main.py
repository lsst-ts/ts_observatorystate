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

import fastapi
import fastapi.responses
import starlette.requests

from . import shared_state
from .routers import (
    add_observatorystate,
    delete_observatorystate,
    edit_observatorystate,
    find_observatorystates,
    get_configuration,
    get_observatorystate,
)

app = fastapi.FastAPI()

subapp = fastapi.FastAPI(
    title="Observatory State service",
    description="A REST web service to create and manage revisions to the "
    "Observatory State stream handled by the Scheduler CSC.",
)
app.mount("/observatorystate", subapp)

subapp.include_router(add_observatorystate.router)
subapp.include_router(delete_observatorystate.router)
subapp.include_router(edit_observatorystate.router)
subapp.include_router(find_observatorystates.router)
subapp.include_router(get_configuration.router)
subapp.include_router(get_observatorystate.router)


@subapp.get("/", response_class=fastapi.responses.HTMLResponse)
async def root(request: starlette.requests.Request) -> str:
    """Return the root page for the observatory state service.

    Parameters
    ----------
    request : `starlette.requests.Request`
        The request object for the HTTP request.

    Returns
    -------
    html : `str`
        The HTML for the root page.
    """
    return f"""<html>
    <head>
        <title>
            Observatory State service
        </title>
    </head>
    <body>
        <h1>Observatory State service</h1>
        <p>Create and manage revisions to the Observatory State.</p>
        <p><a href="{request.url}docs">Interactive OpenAPI documentation</a></p>
    </html>
    """


@app.on_event("startup")
async def startup_event() -> None:
    await shared_state.create_shared_state()


@app.on_event("shutdown")
async def shutdown_event() -> None:
    await shared_state.delete_shared_state()
