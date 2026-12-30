# SecondJam Live

Monitor traffic on a road using your own five-minute readings. Upload a CSV, enter a single observation or connect a sensor program through the local API. The dashboard shows the latest road conditions, the last hour of readings and estimated vehicle counts 15, 30 and 60 minutes ahead.

**Traffic status** comes from measured speed or traffic volume. **Forecasts** start with a recent average and can use a machine learning model trained on your road’s history.

[Quick start](#quick-start) · [CSV format](#csv-format) · [Traffic status](#traffic-status) · [Forecasting](#forecasting) · [Sensor API](#sensor-api) · [Troubleshooting](#troubleshooting)

## Quick start

Use **64-bit Python 3.12**. Extract the full ZIP or clone the repository, then open the folder containing `api.py` and `requirements-live.txt`. The first installation needs internet access.

### Windows

Double-click `01_Setup_Windows.bat` once. When setup finishes, run `02_Start_Dashboard.bat`. Use the second file whenever you want to restart the dashboard.

Alternatively, open **VS Code → Terminal → New Terminal** and run these PowerShell commands one at a time.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-live.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

If Windows cannot find `python`, try `py -3.12 -m venv .venv` for the first command. These commands use the virtual environment directly, so no activation or execution policy change is needed.

### Linux and macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-live.txt
.venv/bin/python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Keep the terminal running and open **[the traffic monitor](http://127.0.0.1:8000/)**. Press **Ctrl+C** to stop the server. On later runs, only the final command is needed.

## Try the sample

1. Enter `Example` as the road name and choose **Upload CSV**.
2. Select [examples/example_historical.csv](examples/example_historical.csv).
3. Set **Free-flow km/h** to `50` and click **Upload & check status**.
4. Look for **Historical**, **Last recorded · Congested**, **42 vehicles** and **18 km/h**.

The sample is synthetic and deliberately dated. The last measured speed is 36% of the reference speed (18 ÷ 50), which falls below the congestion threshold. Use a different name for real observations so they stay separate from this example.

## CSV format

Start with [examples/traffic.csv](examples/traffic.csv) or download the template from the dashboard. Save as UTF-8 CSV with one road and direction per file. Keep the same road name and capitalization across uploads.

```csv
timestamp,count,speed_kmh
2026-01-15 08:45,49,26
2026-01-15 08:50,46,22
2026-01-15 08:55,42,18
```

| Column | Required | Value |
| --- | --- | --- |
| `timestamp` | Yes | End of a completed five-minute interval. Use `YYYY-MM-DD HH:MM` in Indian Standard Time (IST, UTC+05:30). Explicit ISO 8601 offsets are converted to IST. |
| `count` | Yes | Vehicles passing the sensor during that interval, from 0 to 10,000,000. Use a whole number, never a cumulative counter. |
| `speed_kmh` | No | Average measured speed from 0 to 300 km/h. Leave blank if unknown. Zero indicates a measured stop. |

At 10:13 IST, the latest complete interval is 10:05–10:10. Timestamp that reading **10:10** using the actual date. Keep the original timestamps on historical data.

- A single row is enough. A two-column file with just `timestamp,count` also works.
- Each upload is limited to **10 MiB** and **320,000 data rows**. Extra columns, future times, duplicate timestamps in the same batch or invalid measurements cause the entire upload to fail.
- The latest timestamp determines status, regardless of upload order. Missing intervals appear as gaps in the chart.
- Re-uploading an existing road and timestamp replaces the entire reading, including speed. Blank reference settings preserve the road’s existing settings. Supply updated references with a reading to change them.

For one observation, select **Enter reading → Use latest completed interval**. Check the time, enter the count and optional speed, then choose **Save & check status**.

## Traffic status

The dashboard marks the latest observation as **Recent reading** for up to 10 minutes. Older readings appear as **Historical** with the last recorded condition. Refreshing the page does not make an old observation current.

| Available measurements | Calculation | Dashboard label |
| --- | --- | --- |
| Speed and free-flow speed | Measured speed below 50% of free-flow speed | Congested |
| Speed and free-flow speed | At least 50% but below 80% | Slowing |
| Speed and free-flow speed | At least 80% | Free flowing |
| Count and capacity | Count below 80% of capacity | Below 80% capacity |
| Count and capacity | At least 80% but below 100% | High volume |
| Count and capacity | At least 100% | At capacity |
| Count without a usable reference | No comparison available | Count only |

The speed comparison takes priority. Use the road’s normal uncongested speed as the reference. If either speed is unavailable, the dashboard compares the count with the road’s capacity in **vehicles per five minutes**, when provided.

Low counts can also occur on a blocked road. Volume alone cannot confirm congestion. The thresholds in `assessment()` in [live.py](live.py) are illustrative and have not been validated in the field.

## Automatic CSV updates

Browser uploads are snapshots. To follow a file that a sensor or script updates, leave the server running and open a second PowerShell terminal in the project folder. Save at least one measurement before starting the watcher.

```powershell
.\.venv\Scripts\python.exe watch_csv.py ".\examples\traffic.csv" "MP Nagar North" --free 50
```

Replace the file path, road name and reference speed. Omit `--free` if the speed is unknown. Use `--capacity` followed by the road’s five-minute vehicle capacity if available. On Linux or macOS, use `.venv/bin/python` and a path such as `examples/traffic.csv`.

The watcher checks for changes every five seconds and resends the entire file after a change. The dashboard also refreshes every five seconds. Allow about ten seconds after saving. Measurements still cover five-minute intervals.

Use a small rolling file and one writer per sensor. If possible, write to a temporary file and rename it when complete. Removing rows from the CSV does not delete stored history. Press **Ctrl+C** in the second terminal to stop the watcher.

## Forecasting

The dashboard displays the estimated number of vehicles in a **single five-minute interval** at each lead time. For a last reading at 10:10, the +15 minute estimate covers 10:20–10:25. It is not a total for the next 15 minutes.

| Method | When it runs |
| --- | --- |
| Recent average | The default. Repeats the mean of the last one to three available counts in the latest hour. |
| Local boosted trees | Used for the matching road when a compatible model is active and the latest 14 days have at least 80% coverage. |

### Train a model for your road

Upload at least **42 days** of five-minute observations with **80% or better coverage**. The training script accepts at most three years of history and checks for enough valid observation pairs in each split.

Run in a second PowerShell terminal, replacing the road name with the exact name used for uploads.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe train_road.py "MP Nagar North"
```

On Linux or macOS, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`.

Training uses a chronological **70% training / 15% validation / 15% test** split. Open `local/report/index.html` to compare mean absolute error (MAE) and root mean squared error (RMSE) across models and forecast horizons.

Only one trained road model is active at a time. Training another road replaces the active model and report while retaining all readings. Retraining is manual. Check the method displayed on the dashboard after refreshing.

### Separate forecast lab

The [forecast lab](http://127.0.0.1:8000/lab) uses historical Los Angeles freeway data and a simulated diversion network. It does not display the live database. The lab’s model is never applied to your uploaded roads. See [FORECAST_LAB.md](FORECAST_LAB.md) for data attribution and experiments.

## Sensor API

Start the local server and open the [interactive API documentation](http://127.0.0.1:8000/docs).

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/live/reading` | Save one JSON observation. |
| POST | `/api/live/upload?road=North` | Upload raw CSV bytes with `Content-Type: text/csv`. Optional query parameters are `free_flow_kmh` and `capacity`. |
| GET | `/api/live/roads` | List stored roads and their reference settings. |
| GET | `/api/live/status?road=North` | Read the latest condition, recent observations and forecast. |
| GET | `/api/live/export?road=North` | Download stored observations as CSV. |

This Python example uses the standard library to save one historical test reading and retrieve its status. Use actual measurement times and values for a real sensor.

```python
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

base = "http://127.0.0.1:8000/api/live"
record = {
    "road": "Test sensor",
    "timestamp": "2026-01-15 08:55",
    "count": 42,
    "speed_kmh": 18,
    "free_flow_kmh": 50,
}

request = Request(
    f"{base}/reading",
    data=json.dumps(record).encode("utf-8"),
    headers={"Content-Type": "application/json"},
)
with urlopen(request, timeout=10) as response:
    print(json.load(response))

query = urlencode({"road": record["road"]})
with urlopen(f"{base}/status?{query}", timeout=10) as response:
    status = json.load(response)

print(status["latest"]["timestamp"], status["condition"], status["method"])
```

## Storage and access

SecondJam Live runs on a single computer and has **no user authentication**. Keep it bound to `127.0.0.1` and do not expose the port to the public internet. It does not fetch city traffic feeds, GPS data, camera footage or Google Maps data.

The default database is `local/traffic.sqlite3`. Stop the server before backing up the entire `local/` folder. Use **Export CSV** to save one road’s measurements. Keep private sensor files outside the repository.

## Project structure

| Path | Purpose |
| --- | --- |
| [api.py](api.py) | FastAPI application, dashboard and forecast lab |
| [live.py](live.py) | Input validation, SQLite storage, status rules and forecast selection |
| [monitor/](monitor/) | HTML, CSS and JavaScript dashboard |
| [watch_csv.py](watch_csv.py) | Local CSV watcher |
| [train_road.py](train_road.py) | Training from stored road readings |
| [train.py](train.py) and [inference.py](inference.py) | Model training, evaluation and prediction |
| [examples/](examples/) and [tests/](tests/) | CSV templates, sample readings and automated tests |

## Tests

Install the full dependencies and run the test suite from the project root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Python or Uvicorn is missing | Check Python 3.12 is installed. Run the dependency installation with the same virtual environment used to start the server. |
| Cannot find `api.py` or `requirements-live.txt` | Open the extracted project root in VS Code and start a new terminal. |
| Port 8000 is busy | Stop the previous server with Ctrl+C. The CSV watcher expects port 8000. |
| No upload option | Open [the monitor](http://127.0.0.1:8000/). The offline HTML and forecast lab use separate data. |
| Reading appears historical | Check the selected road, timestamp, IST conversion and computer clock. |
| Excel CSV rejected | Export as CSV UTF-8, format timestamps as `yyyy-mm-dd hh:mm` and remove extra columns. |
| Dashboard still shows the recent average | Check the active model’s road name and coverage over the latest 14 days. |
