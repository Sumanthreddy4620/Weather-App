import csv
import io
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from server.app import create_app
from server.db import save_request
from server.weather import RequestError, date_range


class DateTests(unittest.TestCase):
    def test_leap_day_and_limits(self):
        today = date(2024, 3, 1)
        self.assertEqual(
            date_range("2024-02-28", "2024-03-01", today),
            ["2024-02-28", "2024-02-29", "2024-03-01"],
        )
        for start, end in [
            ("2024-02-30", "2024-03-01"),
            ("2024-03-02", "2024-03-01"),
            ("2024-01-01", "2024-02-01"),
            ("2024-03-01", "2024-03-16"),
        ]:
            with self.subTest(start=start, end=end), self.assertRaises(RequestError):
                date_range(start, end, today)


class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.filename = Path(directory) / "weather.sqlite"
        self.client = self.enterContext(TestClient(create_app(self.filename, self.provider, dist=None)))
        self.today = datetime.now(timezone.utc).date()
        self.start = self.today.isoformat()
        self.end = (self.today + timedelta(days=1)).isoformat()
        self.payload = {
            "name": ' =SUM("hello"), Test', "latitude": 42.36, "longitude": -71.06,
            "start": self.start, "end": self.end,
        }
        self.fail_provider = False
        self.incomplete = False

    def provider(self, url):
        if self.fail_provider:
            raise OSError("Provider outage")
        query = parse_qs(urlsplit(url).query)
        if "name" in query:
            return {"results": [{
                "id": 1, "name": "Boston", "admin1": "Massachusetts", "country": "United States",
                "latitude": 42.36, "longitude": -71.06,
            }]}
        if "current" in query:
            dates = [(self.today + timedelta(days=index)).isoformat() for index in range(5)]
            return {
                "timezone": "America/New_York", "current": {"temperature_2m": 7},
                "daily": {"time": dates, "temperature_2m_min": [2] * 5, "temperature_2m_max": [8] * 5},
            }
        dates = date_range(query["start_date"][0], query["end_date"][0])
        return {"daily": {
            "time": dates,
            "temperature_2m_min": [3] * len(dates),
            "temperature_2m_max": [] if self.incomplete else [8] * len(dates),
        }}

    def test_location_search_forecast_and_provider_errors(self):
        result = self.client.get("/api/locations", params={"q": "Boston"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()[0]["name"], "Boston, Massachusetts, United States")
        result = self.client.get("/api/weather?lat=42.36&lon=-71.06")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.json()["days"]), 5)
        self.assertEqual(result.headers["cache-control"], "no-store")
        self.assertEqual(self.client.get("/api/weather?lat=91&lon=0").status_code, 400)
        self.assertEqual(self.client.get("/api/locations?q=x").status_code, 400)
        self.fail_provider = True
        self.assertEqual(self.client.get("/api/locations?q=Boston").status_code, 502)

    def test_snapshot_lifecycle_and_export(self):
        endpoint = "/api/requests"
        self.assertEqual(self.client.post(endpoint, content="bad").status_code, 415)
        self.assertEqual(self.client.post(endpoint, json={"name": "a" * 9000}).status_code, 413)
        self.assertEqual(self.client.post(endpoint, json={**self.payload, "latitude": True}).status_code, 400)
        self.assertEqual(self.client.post(endpoint, json={**self.payload, "end": "2024-01-01"}).status_code, 400)

        response = self.client.post(endpoint, json=self.payload)
        self.assertEqual(response.status_code, 201, response.text)
        saved = response.json()
        self.assertEqual(len(saved["days"]), 2)
        with TestClient(create_app(self.filename, self.provider, dist=None)) as reopened:
            self.assertEqual(reopened.get(f"{endpoint}/{saved['id']}").json(), saved)

        response = self.client.get(endpoint + "/export.csv")
        self.assertIn("weather-requests.csv", response.headers["content-disposition"])
        exported = list(csv.DictReader(io.StringIO(response.text)))
        self.assertEqual([row["date"] for row in exported], [self.start, self.end])
        self.assertEqual(exported[0]["location"], "'=SUM(\"hello\"), Test")

        path = f"{endpoint}/{saved['id']}"
        updated = {**self.payload, "name": "Cambridge", "end": self.start}
        for attr in ("fail_provider", "incomplete"):
            setattr(self, attr, True)
            self.assertEqual(self.client.put(path, json=updated).status_code, 502)
            self.assertEqual(self.client.get(path).json(), saved)
            setattr(self, attr, False)
        revised = self.client.put(path, json=updated)
        self.assertEqual(revised.status_code, 200)
        self.assertEqual(revised.json()["name"], "Cambridge")
        self.assertEqual(len(revised.json()["days"]), 1)
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(endpoint).json(), [])
        self.assertEqual(len(self.client.get(endpoint + "/export.csv").text.splitlines()), 1)

    def test_snapshot_request_schema_and_body_validation(self):
        api = self.client.get("/openapi.json").json()
        for method, path in [("post", "/api/requests"), ("put", "/api/requests/{request_id}")]:
            body_schema = api["paths"][path][method]["requestBody"]["content"]["application/json"]["schema"]
            self.assertEqual(body_schema["$ref"], "#/components/schemas/Snapshot")

        headers = {"Content-Type": "application/json; charset=utf-8"}
        malformed = self.client.post("/api/requests", content=b"{", headers=headers)
        self.assertEqual(malformed.status_code, 400)
        self.assertIn("error", malformed.json())

        over_limit = self.client.post("/api/requests", content=iter([b" " * 4096, b" " * 4097]), headers=headers)
        self.assertNotIn("content-length", over_limit.request.headers)
        self.assertEqual(over_limit.status_code, 413)
        self.assertEqual(over_limit.json(), {"error": "The request is too large."})

    def test_failed_database_edit_rolls_back_all_changes(self):
        saved = self.client.post("/api/requests", json=self.payload).json()
        point = {"latitude": 42.36, "longitude": -71.06}
        duplicate_days = [(self.start, 3, 8), (self.start, 3, 8)]
        with self.assertRaises(sqlite3.IntegrityError):
            save_request(self.filename, "Updated", point, [self.start], duplicate_days, saved["id"])
        self.assertEqual(self.client.get(f"/api/requests/{saved['id']}").json(), saved)


if __name__ == "__main__":
    unittest.main()
