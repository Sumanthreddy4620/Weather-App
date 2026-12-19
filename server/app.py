"""Field Weather API and built React application."""
import csv
import io
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException

from . import db, weather
from .weather import RequestError, coordinates, date_range

ROOT = Path(__file__).resolve().parents[1]
MISSING_RECORD = "That saved request no longer exists."
CSV_HEADER = "location,latitude,longitude,start_date,end_date,fetched_at,date,low_c,high_c"


class Snapshot(BaseModel):
    model_config = ConfigDict(strict=True)
    name: str
    latitude: float | str
    longitude: float | str
    start: str
    end: str


class SnapshotRoute(APIRoute):
    """Require JSON and cap bytes before FastAPI parses the body."""

    def get_route_handler(self):
        handle = super().get_route_handler()

        async def handle_snapshot(request: Request):
            media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
            if media_type != "application/json":
                raise HTTPException(415, "Send the request as JSON.")

            size = 0

            async def receive():
                nonlocal size
                message = await request.receive()
                if message["type"] == "http.request":
                    size += len(message.get("body", b""))
                    if size > 8192:
                        raise HTTPException(413, "The request is too large.")
                return message

            return await handle(Request(request.scope, receive))

        return handle_snapshot


def parse_id(value):
    if not re.fullmatch(r"[0-9]{1,16}", value) or not 1 <= int(value) <= 9_007_199_254_740_991:
        raise RequestError(400, "Invalid request ID.")
    return int(value)


def csv_cell(value):
    if isinstance(value, str) and re.match(r"^[\s\uFEFF]*[=+\-@＝＋－＠]|^[\t\r\n]", value):
        return "'" + value
    return value


def create_app(filename=None, fetch_weather=weather.fetch_json, dist=ROOT / "dist"):
    database = Path(filename or os.environ.get("WEATHER_DB") or ROOT / "data/weather.sqlite")

    @asynccontextmanager
    async def lifespan(_app):
        db.initialize_database(database)
        yield

    app = FastAPI(title="Field Weather", lifespan=lifespan)
    snapshot_routes = APIRouter(
        route_class=SnapshotRoute,
        responses={"4XX": {"description": "Invalid request or unavailable saved request."}},
    )

    @app.middleware("http")
    async def disable_api_cache(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestError)
    async def handle_request_error(_request, error):
        return JSONResponse({"error": str(error)}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request, _error):
        return JSONResponse({"error": "Send a valid JSON request with a name, coordinates, and dates."}, status_code=400)

    @app.exception_handler(HTTPException)
    async def handle_http_error(request, error):
        message = error.detail
        if error.status_code == 404 and request.url.path.startswith("/api/"):
            message = "This API endpoint does not exist."
        return JSONResponse({"error": message}, status_code=error.status_code, headers=error.headers)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request, _error):
        return JSONResponse({"error": "The request could not be completed. Try again shortly."}, status_code=500)

    @app.get("/api/locations")
    def locations(q: str = ""):
        query = q.strip()
        if not 2 <= len(query) <= 100:
            raise RequestError(400, "Enter a city or postal code from 2 to 100 characters.")
        return weather.search_locations(query, fetch_weather)

    @app.get("/api/weather")
    def current_weather(lat: str = "", lon: str = ""):
        return weather.get_forecast(coordinates(lat, lon), fetch_weather)

    @app.get("/api/requests")
    def list_requests():
        return db.list_requests(database)

    @app.get("/api/requests/export.csv", response_class=Response)
    def export_requests():
        output = io.StringIO(newline="")
        output.write(CSV_HEADER + "\r\n")
        writer = csv.writer(output, quoting=csv.QUOTE_NONNUMERIC)
        writer.writerows([csv_cell(value) for value in row] for row in db.export_rows(database))
        return Response(
            output.getvalue(), media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=weather-requests.csv"},
        )

    def existing(request_id):
        record = db.get_request(database, request_id)
        if record is None:
            raise RequestError(404, MISSING_RECORD)
        return record

    @app.get("/api/requests/{request_id}")
    def get_request(request_id: str):
        return existing(parse_id(request_id))

    def save(payload, request_id=None):
        if request_id is not None:
            existing(request_id)
        name = payload.name.strip()
        if not 1 <= len(name) <= 160 or re.search(r"[\x00-\x1f]", name):
            raise RequestError(400, "Choose a valid location name.")
        point = coordinates(payload.latitude, payload.longitude)
        dates = date_range(payload.start, payload.end)
        daily = weather.get_daily_temperatures(point, dates, fetch_weather)
        record = db.save_request(database, name, point, dates, daily, request_id)
        if record is None:
            raise RequestError(404, MISSING_RECORD)
        return record

    @snapshot_routes.post("/api/requests", status_code=201)
    def create_request(payload: Snapshot):
        return save(payload)

    @snapshot_routes.put("/api/requests/{request_id}")
    def update_request(request_id: str, payload: Snapshot):
        return save(payload, parse_id(request_id))

    @app.delete("/api/requests/{request_id}", status_code=204, response_class=Response)
    def delete_request(request_id: str):
        if not db.delete_request(database, parse_id(request_id)):
            raise RequestError(404, MISSING_RECORD)
        return Response(status_code=204)

    app.include_router(snapshot_routes)
    if dist is not None and dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "3000")), server_header=False)
