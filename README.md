# Field Weather

Field Weather is my full-stack submission for the PM Accelerator technical assessment. The frontend uses React and Vite. The backend uses FastAPI, Open-Meteo, and SQLite.

**Sumanth Reddy Kasireddy**

## What it does

- Find a city or postal code, enter coordinates, or use your current location. View current weather and a five-day forecast in Celsius or Fahrenheit.
- Save daily highs and lows for a date range. View, edit, delete, or export saved requests as CSV.
- Show a clear error when a location or date range is invalid or when the weather service is unavailable.

## Run locally

Use Python 3.11+, Node.js 22.13+, and an internet connection. Run these commands from the project folder.

```sh
python -m venv .venv
npm ci
npm run build
```

On Windows PowerShell, run

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m server.app
```

On macOS or Linux, run

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m server.app
```

Open [the weather app](http://localhost:3000) or [the interactive API docs](http://localhost:3000/docs). The server creates `data/weather.sqlite` when it starts. Open-Meteo requires no API key for this app.

## How saved requests work

The backend validates the date range and fetches daily temperatures before saving. It writes the request and its daily readings in one SQLite transaction. Stored temperatures and CSV exports use Celsius. The °C/°F switch changes the display.

To run the tests, use the virtual environment's Python executable from above.

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s test
```
