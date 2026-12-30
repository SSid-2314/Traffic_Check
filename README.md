# SecondJam Live • VS Code on Windows

Start here for CSV uploads and current road status. The old offline HTML file cannot receive new readings. Your files stay on your computer. An internet connection is needed to install Python packages the first time.

## 1. Open the right folder

1. Extract the ZIP with **Extract All**. Avoid opening files inside the compressed archive.
2. Open VS Code. Choose **File → Open Folder**. Select the extracted folder containing api.py and requirements-live.txt.
3. Select **Terminal → New Terminal**. Use PowerShell.
4. Enter `python --version`. Python 3.12 (64-bit) is recommended. If the command fails, install Python 3.12 with the option to add Python to PATH. Close and reopen VS Code. If you have the Windows launcher instead, use `py -3.12` for the first command in the next step.

## 2. Set up and start

Run each line separately in the terminal. These commands use the virtual environment directly, so you do not need to activate it or change the PowerShell execution policy.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-live.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Leave the terminal running and open [the traffic monitor](http://127.0.0.1:8000). Stop the server with **Ctrl+C**. From the second run onward you need only the final line. The alternative double-click method is 01_Setup_Windows.bat once and then 02_Start_Dashboard.bat.

Optional VS Code setup with the Python extension — press **Ctrl+Shift+P**, choose **Python: Select Interpreter** and select .venv/Scripts/python.exe.

## 3. First upload

1. Enter **Example** as the road name and select **Upload CSV**.
2. Choose examples/example_historical.csv. This is a small synthetic file for checking the interface only.
3. Enter **50** for free-flow km/h and press **Upload & check status**.
4. Expect **Historical**, **Last recorded · Congested**, **42 vehicles** and **18 km/h**. Its date is deliberately old. Do not use Example as your actual road name.
5. For a real measurement choose a new road name, for example MP Nagar North. Use the same name, capitalization and direction for every subsequent batch from this sensor.

## 4. Prepare your real data

Use a copy of examples/traffic.csv or download the template from the monitor. Save as comma-separated UTF-8 CSV. An Excel workbook must first be exported as CSV. Use a single road and direction per file, with one row per five-minute interval.

| Column | Meaning |
| --- | --- |
| timestamp | Interval end in Indian Standard Time, using YYYY-MM-DD HH:MM on a five-minute boundary. Explicit ISO 8601 offsets are converted to IST. |
| count | Required nonnegative integer. Number passing the sensor during the preceding five minutes. Do not enter a cumulative counter. |
| speed_kmh | Optional average measured speed during those five minutes. Leave blank if unknown. Zero means a measured stop. |

For example, if it is 10:13 IST, the most recent complete observation is the 10:05–10:10 count, stamped 10:10 with today's date. Do not overwrite historical dates to make old data appear current.

A single row is enough. Both timestamp,count and timestamp,count,speed_kmh are accepted. Missing intervals stay missing. Future times, duplicate timestamps within one batch, negative counts and invalid speeds reject the full upload. Each upload may contain up to 10 MiB and 320,000 rows. The latest timestamp determines the status even when records arrive out of order.

For **one reading**, select **Enter reading**, press **Use latest completed interval**, enter the actual count and optional speed, then **Save & check status**. Confirm the displayed time matches your measurement.

## 5. Read the status

- **Recent reading** means the latest measurement is no more than 10 minutes old. **Historical** is the last known state only.
- Enter the **free-flow speed** of this specific road in normal uncongested conditions. This is a reference, not the measured speed in the row. Below 50% of reference is Congested, 50% to below 80% is Slowing and at least 80% is Free flowing.
- Without both speed values, enter the road's service capacity in vehicles per five minutes for a volume comparison. At 80% the label becomes High volume and at 100% it becomes At capacity. A count alone shows Count only. Low flow can also happen in a blocked road.
- These thresholds are adjustable in the assessment function in live.py. They are illustrative rules, not a field-validated congestion classifier.
- The last-hour chart ends at the latest stored interval. Dashes are missing readings. Export CSV downloads that road's stored measurements.
- Road settings persist. Re-uploading an existing road and timestamp replaces the entire observation, including speed. Blank reference settings preserve prior reference settings. To correct a setting, send another observation for that road with a new reference value.

## 6. Automatic updates from a local CSV

A browser upload is a snapshot. If your sensor or another script continuously writes a CSV, keep the server open and start **a second VS Code terminal** in the project folder. For example, if your updated readings go into examples/traffic.csv, use the following command after saving at least one reading.

```powershell
.\.venv\Scripts\python.exe watch_csv.py ".\examples\traffic.csv" "MP Nagar North" --free 50
```

Replace the path, name and illustrative free-flow speed. Omit --free if unknown. Optionally pass --capacity followed by the measured capacity per five minutes. The watcher reads a changed file every five seconds and posts all its rows. The browser polls the local server every five seconds. Allow around 10 seconds after a save. The data itself is still five-minute aggregates. A watcher never creates sensor data. Use a small rolling file written atomically if possible. Keep only one writer for each sensor. Removing a line from the watched file does not erase stored history. Press Ctrl+C in the second terminal to stop watching.

## 7. Optional local machine learning

The status is always calculated from observations. Until a road-specific model is ready, the three demand estimates repeat the average of up to three available counts in the latest hour. This is a baseline. It is not a learned prediction of congestion.

After uploading at least 42 days of five-minute readings with 80% or better coverage and sufficient complete validation and test pairs, run in a second terminal.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe train_road.py "MP Nagar North"
```

Replace the road name exactly. The training command fits boosted trees from stored observations and evaluates them chronologically. See local/report/index.html for the evaluation. The local model takes effect on the next refresh for that road when at least 80% of the latest 14 days are present. Only one trained road model is active at a time. Training another road replaces the active model and report, while retaining readings. Retraining is manual. The monitor never runs the bundled Los Angeles model on new roads.

**Forecast lab** is the separate original demonstration. It uses a historical US sensor and a simulated diversion network. See FORECAST_LAB.md for the data attribution and original experiments. It does not display the live database.

## 8. API for your sensor program

With the local server running, visit [the API documentation](http://127.0.0.1:8000/docs). Use POST /api/live/reading for one JSON record or POST /api/live/upload?road=North for a raw CSV body with Content-Type text/csv. GET /api/live/status?road=North reports the most recent interval. GET /api/live/roads lists sensors. The following example sends a historical test observation using the standard Python library.

```python
import json
from urllib.request import Request, urlopen
record = dict(road="Test sensor", timestamp="2026-01-15 08:55",
              count=42, speed_kmh=18, free_flow_kmh=50)
request = Request("http://127.0.0.1:8000/api/live/reading",
                  data=json.dumps(record).encode(),
                  headers={"Content-Type": "application/json"})
with urlopen(request, timeout=10) as response:
    print(response.read().decode())
```

For a real integration replace the test values with sensor measurements. The server is intended for a single local computer. It has no user authentication. Do not expose it to the public internet. Back up local/ with the server stopped. The database is local/traffic.sqlite3. The project does not access city feeds, GPS, cameras or Google Maps.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| No module named uvicorn | Run the pip command from step 2 with the same .venv interpreter. |
| Cannot find api or requirements-live.txt | Open the folder containing api.py and start a new terminal there. |
| Port already in use | Stop any previous copy with Ctrl+C. The watcher expects port 8000. |
| Old screen without an upload field | Visit the local root URL, not /lab or dist/index.html. |
| Reading shown as historical | Check the actual timestamp, IST conversion and laptop clock. Select the right road. |
| CSV rejected after editing in Excel | Export as CSV UTF-8 and format timestamps as yyyy-mm-dd hh:mm. Remove extra columns. |

For the developer tests install requirements.txt, then run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
