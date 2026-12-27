# Revenue Intelligence Engine

**A growing pipeline can hide a failing forecast. This app shows what moved, what to expect in the next 60 days, and when to stop trusting the number.**

### [Open the live demo](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/) · [Guide](docs/app.md) · [All the evidence](docs/evidence.md) · [Run it yourself](#run-it-yourself)

[![CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml) Version 0.10.0. Python 3.11 to 3.13. Nothing to install for the demo.

## The problem

A pipeline report adds up open deals. A stalled deal stays in that total at full value until someone closes it, so the total can rise while the revenue behind it slips.

This is Saudi Arabia in the demo, over one week. The business is simulated.

| What the pipeline report says | What the app adds |
|---|---|
| Open pipeline **up AED 1.14M**, to 20.77M | Deals are moving at **37% of normal speed** |
| Weighted pipeline **up AED 428k**, to 5.03M | The app expects **AED 0.91M to 3.55M** of bookings in 60 days, depending on when normal speed returns |

A sales director reading only the left column would call it a good week.

![The app's overview: the headline, four main figures and a chart of what caused the change](screenshots/app-overview.png)

## What it does

- **Explains the change.** It splits every movement into new, won, lost, resized and re-rated deals. The parts add up exactly, and each total opens the deals behind it.
- **Forecasts 60 days** from how fast deals are really moving, not only the probabilities typed into the CRM.
- **Warns early.** It checks deal movement every week and opens a caution when it falls too far.
- **Says when it doesn't know.** Small teams get no forecast. During a slowdown you get one forecast for each recovery date, not a single number.
- **Reads messy exports.** Tested on the layouts of Salesforce, HubSpot and Pipedrive. If a date, amount or stage can mean two things, it asks.
- **Fits a weekly meeting.** It lists the deals to check and prints a one-page briefing.

## How it works

```mermaid
flowchart TB
    A["<b>Two CRM exports</b>"] --> C["<b>Validation</b><br/>columns, dates, currency, probabilities, duplicates"]
    B["<b>Stage history</b><br/>74 weeks or more"] --> H["<b>Historical processing</b><br/>who was in each stage, who moved, who was lost"]
    C --> D["<b>Change analysis</b><br/>exact split by cause"]
    H --> F["<b>60-day forecast</b><br/>stage by stage, with a range"]
    H --> M["<b>Monitoring</b><br/>deal moves against expected"]
    M -->|"caution open"| S["<b>Recovery scenarios</b><br/>one forecast per date"]
    F --> S
    D --> R["<b>Reconciliation</b><br/>totals match their deals, both sources hold the same deals by ID, stage and amount"]
    F --> R
    S --> R
    R --> O["<b>Management outputs</b><br/>five screens, one-page briefing"]
```

Comparing two exports runs entirely in the browser. The forecast runs in Python on your own computer and is saved into the same single-page app.

## Main decisions

| Decision | Alternative | Why, and what it costs |
|---|---|---|
| Step deals through the stages week by week, at their current speed ([results](docs/method-contest.md)) | Average win rate per stage, or a logistic model | Reacts to a slowdown before revenue does. It forecasts totals and should not be used to score one deal |
| Build the range from the forecast's own past misses ([method](docs/forecast-ranges.md)) | Assume a bell curve | No assumption about shape. It fails when conditions change, which is why there is a warning |
| Ask for the recovery date ([method](docs/recovery.md)) | Predict it | Past data does not contain it. The range is wide |
| One offline HTML file | A server with a live CRM link | Nothing leaves the computer. There is no shared live view |

## What the evidence shows

**No sales team has used this yet, and it has not been tested on real B2B sales.** It was tested on simulated businesses and public data from outside sales.

| Question | Result | But |
|---|---|---|
| Is the forecast better than simple win rates? | Its average error was **24.0%**, against 30.5% for historical stage rates | The next best of seven methods scored 25.1%, so the lead is small. Simulated data |
| Does it hold up on 200 different businesses? | All five pass marks were met | The average error was still 30.5% after correction |
| Does the warning come early? | It flagged **83% of large slowdowns** within 8 weeks, with 0.4 false alarms a year | It missed most medium ones that early. Simulated data |
| New York building applications, through the 2020 shutdown | The warning opened **within a week**. Given the true reopening date, the forecast had 63% to 72% less error than without it | **The range failed.** It held 9 of 12 outcomes and missed the first three weeks |
| San Francisco building permits, through the 2020 shutdown | The warning opened ten days after the closure | **The forecast failed its main test.** The improvement could be luck |

The plan and pass marks for these tests were committed before the results. Plan and results came from the same person, and nobody outside the project reviewed them. [Every test, including the ones that failed](docs/evidence.md)

## Run it yourself

You need Python 3.11 or later and Git.

**Windows (PowerShell)**

```powershell
git clone https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine.git
cd Revenue-Intelligence-Engine
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\revenue-app --demo --output build/app.html
start build/app.html
```

**Linux**

```bash
git clone https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine.git
cd Revenue-Intelligence-Engine
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/revenue-app --demo --output build/app.html
xdg-open build/app.html
```

This installs one library, NumPy, and builds the same page as the live demo. CI checks that on every change, on Linux and Windows.

<details>
<summary>Run the tests</summary>

With the environment above activated:

```bash
python -m pip install -c constraints.txt -e ".[test,browser,dashboard]"
python -m pytest -q
python scripts/audit_release.py
```

The browser tests need Chrome and skip themselves without it. `constraints.txt` pins the main libraries used in the research.

</details>

## Your own data

| You have | You get |
|---|---|
| Two CRM exports from different days: deal ID, amount, stage, close date | What moved, deals to check, data quality and the briefing |
| The same, plus 74 weeks of stage history and about 10 stage moves a week | Everything, including the forecast and the warning |

Exports opened in the app stay in the browser tab, and the page blocks every outgoing request. A page built with the command contains your deals, so treat it like the export. Two optional parts of the repository can use the network, a read-only Salesforce capture and an experimental assistant. The app uses neither. Follow your employer's rules before using real CRM data. [What the files need](docs/app.md#with-your-own-data)

## Main limits

| Limit | What the app does about it |
|---|---|
| **It cannot see the future speed of deals** | Gives one forecast for each recovery date and lets you choose |
| **Late CRM updates look like a slowdown** | Gives no forecast when stages are updated in batches, such as at month end |
| **It misses mild slowdowns**, especially in small teams | Shows the smallest slowdown your team could detect |
| **It can warn when nothing is wrong**, about once every 14 months | Shows how often the caution has been open |
| **The simulator is simpler than real sales** | Says so beside the results |

[All ten limits, and which ones can be fixed](docs/evidence.md#limits-and-failure-cases)

## Find your way around

| If you have | Read |
|---|---|
| **5 minutes** | The [live demo](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/), then [the New York shutdown](docs/new-york-test.md) |
| **30 minutes** | [All the evidence](docs/evidence.md), [the method contest](docs/method-contest.md) and [related work](docs/related-work.md) |
| **Code to review** | [`flow_forecast.py`](src/revenue_engine/flow_forecast.py), [`early_warning.py`](src/revenue_engine/early_warning.py), [`csv_review.js`](src/revenue_engine/web/csv_review.js) and [`tests/`](tests) |
| **A specific question** | [The full documentation index](docs/README.md) |

The app is in `src/revenue_engine/`. Older reports and studies in this repository are kept as a record. If two ever disagree, the app is the one that is maintained.

If you run a pipeline, [here is how to test it on your own data](docs/try-your-data.md).

## Licence

The code, documents and simulated data are under the [MIT licence](LICENSE). It does not cover results and charts made from outside data, or the Archivo typeface. Those keep their own terms. Olist results, for example, are CC BY-NC-SA 4.0, so they cannot be used commercially. [What is covered by what](docs/DATA_SOURCES_AND_LICENSES.md)
