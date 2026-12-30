> Version 2 update — this page covers the original forecast lab. The server now opens the local monitor at / and the lab at /lab. Start with README.md.

# SecondJam AI

Train a traffic count model and explore how redirecting vehicles changes queue lengths on two hypothetical roads. The included model uses five-minute measurements from one Los Angeles freeway ramp in 2005. The results are historical forecasts. The project does not connect to a live traffic feed, use measured conditions in Bhopal, or provide navigation.

## Open the dashboard immediately

Extract the entire ZIP first. Double-click **dist/index.html** in Chrome, Edge or Firefox. Everything needed to use it offline is inside that file. The Python environment is optional for this step. The separate **original-demo.html** is the earlier fully synthetic example.

1. At the default 8 September 2005, 16:00 replay, 35% of incoming vehicles take the detour. Notice how School Lane backs up.
2. Click **Apply suggestion** to see the 14% dry-weather split. Change to **Rain**, **Roadwork** or **Event** and apply the new suggestion.
3. Expand **Road capacities & queue limit**. Raise local arrivals above lane capacity to see why no diversion can solve every case.
4. Open **Forecast**, select **Next 24 hours** and compare the measured counts against the predictions. Change the issue time to replay a different day. The latest reading has no future observations.
5. Open **Model results** for held-out errors. **Export CSV** saves the raw 24-hour forecast, observations where available and first-hour simulation for the selected settings.

## Windows and VS Code

Use 64-bit Python 3.12. Open the extracted SecondJamAI folder in VS Code. Double-click **01_Setup_Windows.bat** once with internet access. It tries the Windows launcher and then python on PATH. Run **02_Start_Dashboard.bat** and open [the dashboard](http://127.0.0.1:8000) or [API docs](http://127.0.0.1:8000/docs). Stop with Ctrl+C. You can select .venv/Scripts/python.exe as the VS Code interpreter.

Equivalent PowerShell commands use the virtual environment directly, without script activation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

To train from scratch and run tests, open another terminal in the same directory.

```powershell
.\.venv\Scripts\python.exe train.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe example_client.py
```

The example client expects the local API to be running with the bundled model. Restart the API after rebuilding files. No GPU or external API key is required.

## Linux or macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python train.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m uvicorn api:app --port 8000
```

## Train on your own road

Use one count series per file. Each timestamp is the end of a five-minute period in a consistent local clock. Each count is the number of vehicles passing one point in one direction during that interval. Cumulative counters must be differenced first. Do not use a speed, a GPS coordinate or hourly totals in the count column.

The first few lines of an illustrative input look like this.

```csv
timestamp,count
2026-01-01 08:00,24
2026-01-01 08:05,31
2026-01-01 08:10,29
2026-01-01 08:15,-1
```

Supply 42 days or more between first and last valid measurements, up to three years. At least 80% of slots must have readings. Use a blank or -1 for missing readings. Duplicate timestamps are rejected and absent intervals become missing. Use a fixed time reference through clock changes. Keep enough measured pairs in the validation and test ranges. A short schema example alone cannot train the model.

On Windows drag your CSV onto **Optional_Train_Offline_Lab.bat** after setup. Alternatively run the following command from a Python environment with the requirements installed.

```bash
python train.py --csv my_counts.csv --out custom
```

Open **custom/index.html**. This keeps the bundled example intact. To serve custom results set the SECONDJAM_DIST environment variable to the custom folder before launching the API. In PowerShell use `$env:SECONDJAM_DIST = "custom"`. The standard training command without --out replaces dist. Back up any changes first.

For an Indian pilot, collect anonymous interval counts on the entry road plus observations on the two candidate routes. Use the first series to retrain demand. Separately measure service rates, existing queues and local traffic. Validate the queue simulation against the other two roads before drawing operational conclusions. The forecast target here is flow. Slow traffic can also produce low counts, so measured speeds or travel times are needed to validate real congestion.

## How the model works

- **train.py** sorts observations, trims invalid endpoints and preserves internal gaps. The bundled data has 50,400 original slots. After trimming, 49,735 remain with 2,238 internal missing readings. The original -1 values are missing, never negative traffic.
- The first 70% of slots train the model, followed by 15% validation and 15% testing. Forecast origins and targets must both be in the appropriate split. Historical observations before each issue time may be used. Missing targets and missing issue readings are excluded.
- One direct histogram gradient boosting regressor predicts counts 1–288 five-minute steps ahead. Training uses reproducible sampled origin and horizon pairs with additional short-term examples, seed 42. Features include issue-time counts and averages, target calendar features, forecast horizon and matching historical counts. Even the 24-hour target's one-day lag is known at forecast issue. No observed future weather enters training.
- Baselines are ridge regression, the last measured count and the same interval last week. Missing historical features use native handling in boosted trees and the training median for ridge or missing weekly predictions. Evaluation uses every eligible origin in each split. Replay is a smaller set of hourly origins with a full day ahead plus the latest valid reading. At most 720 historical origins are stored.
- **dist/model.json** contains numeric tree splits and leaf weights. **inference.py** runs these with standard Python. The exporter uses the pinned scikit-learn tree layout and checks the last 288 predictions against scikit-learn during training. Retrain if changing the model or feature order.
- **static/** contains the editable HTML, CSS and JavaScript. Run `python assemble.py` to rebuild dist/index.html after front-end changes. **dist/results.json** contains precomputed replays. **dist/metrics.json** contains both evaluation splits.

### Bundled test results

The target is a single five-minute count at each future horizon. Errors are vehicles per five-minute interval. Forecasts overlap and are not independent experiments.

| Lead | Scored pairs | Boosted MAE | Boosted RMSE | Ridge MAE | Last week MAE | Last reading MAE |
|---|---:|---:|---:|---:|---:|---:|
| 15 min | 6,960 | 4.546 | 6.100 | 5.161 | 6.828 | 5.684 |
| 30 min | 6,940 | 4.606 | 6.187 | 5.201 | 6.835 | 6.198 |
| 60 min | 6,904 | 4.690 | 6.326 | 5.248 | 6.832 | 7.289 |
| 24 h | 6,235 | 4.646 | 6.230 | 5.245 | 6.778 | 7.026 |

### Simulation

In **static/app.js**, run(p) rounds the incoming forecast and diverts a constant integer percentage p to School Lane. That lane also carries local vehicles. Each queue starts empty. Each next queue is max(0, previous queue + arrivals − service capacity). Combined delay uses the trapezoidal area under both curves during 60 minutes. The optimization tests all 101 integer percentages, limits the maximum School Lane queue and chooses the smallest diversion in a tie.

Main Road capacity defaults to the rounded training 85th percentile, with a floor of two. Side capacity, local traffic and the lane limit default to roughly 43%, 22% and 33% of that value. These are illustrative assumptions. Rain scales both capacities by 0.85. Roadwork scales main capacity by 0.6 from minute 15 through minute 40. Event mode scales incoming demand by 1.5 from minute 15 through minute 45. Each period excludes the interval starting at its ending minute.

These scenarios do not alter the raw model forecasts. The simulation ignores route length, extra driving time, signals, blocked upstream links, initial queues and delay after the hour. Estimated savings are hypothetical queue delay only. They are not validated travel-time reductions.

## Local API and deployment

| Method | Endpoint | Function |
|---|---|---|
| GET | /api/health | Dataset and last reading |
| GET | /api/metrics | Validation and test scores |
| GET | /api/origins | Available replay timestamps |
| GET | /api/forecast | Latest saved forecast, or select with issued_at |
| POST | /api/predict | Compute new predictions from a 14-day history |

The example in **example_client.py** sends exactly 4,032 consecutive five-minute counts ending at issued_at, oldest first, with null for missing readings and a valid final count. The API accepts 1–288 forecast steps. It returns an array starting five minutes after the last reading. This endpoint is stateless. It does not append observations, update the static page or retrain the model. To refresh the dashboard, rebuild it with your updated CSV.

For local Docker use `docker build -t secondjam .` followed by `docker run --rm -p 127.0.0.1:8000:8000 secondjam`. The container serves the bundled dist files and prediction API. For static hosting only index.html is needed. The static file embeds historical observations, so keep private data private. The API is intended for local development. Add appropriate access controls and request limits before external deployment.

## Attribution

Jon Hutchins (2006). [Dodgers Loop Sensor](https://doi.org/10.24432/C51P50). UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Measurements obtained from the [Freeway Performance Measurement System, PeMS](http://pems.eecs.berkeley.edu). The original Dodgers.data and Dodgers.names are included in data. The dashboard transforms counts into supervised examples, metrics and historical forecasts. The source dataset's original event detection task differs from this forecasting adaptation.
