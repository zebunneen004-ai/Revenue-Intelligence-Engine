# Revenue Intelligence Engine

**A growing pipeline can hide a failing forecast. This app shows what moved, what to expect in the next 60 days, and when to stop trusting the number.**

### [Open the live demo](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/) · [Guide](docs/app.md) · [Evidence](#what-the-evidence-shows) · [Run it yourself](#run-it-yourself)

[![CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml) Version 0.10.0. Python 3.11 to 3.13. Nothing to install for the demo.

## The problem

A pipeline report adds up open deals. A stalled deal stays in that total at full value until someone closes it, so the total can rise while the revenue behind it slips.

This is Saudi Arabia in the demo, between 11 and 18 December 2026. The business is simulated.

| What the pipeline report says | What the app adds |
|---|---|
| Open pipeline **up AED 1.14M**, to 20.77M | Deals are moving at **37% of normal speed** |
| Weighted pipeline **up AED 428k**, to 5.03M, with no time limit | Deals due in the next 60 days are **AED 3.69M** of that by CRM probability. The app expects **AED 0.91M to 3.55M** of bookings, depending on when normal speed returns |

A sales director reading only the left column would call it a good week.

![The app's overview: open pipeline rose, weighted value fell, and a chart of what caused the change](screenshots/app-overview.png)

## What it does

- **Explains the change.** It splits every movement into new, won, lost, resized and re-rated deals. The parts add up exactly, and each total opens the deals behind it. If one deal is at least half of the main cause, it names that deal.
- **Forecasts 60 days.** It uses how fast deals are really moving, how many are being lost and what won deals close for, not only the probabilities typed into the CRM.
- **Warns early.** A 60-day forecast cannot be marked for 60 days, but deal movement can be checked every week. When it falls too far, the app opens a caution.
- **Refuses to mix deals.** It matches the forecast to your export by deal ID, stage and amount. If more than 10% differs, the forecast is not shown.
- **Admits what it does not know.** Small teams get no forecast. An amount that goes blank is reported as unknown, never as a price cut. During a slowdown you get one forecast for each recovery date, not a single number.
- **Reads messy exports.** Blank dates and amounts, title lines, totals and mixed pipelines are handled and reported, not hidden. Tested on the layouts of Salesforce, HubSpot and Pipedrive.
- **Asks when your data is unclear.** A stage called "Closed", a date like 03/04/2026 or an amount like 50.000 can mean two things, so it asks instead of guessing. It lists every stage it read as open, so you can correct it.
- **Fits a weekly meeting.** It lists the deals to check, says which were already urgent last time, flags missing data and prints a one-page briefing.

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
| Split a change in size and probability evenly over both orders ([maths](docs/pipeline-review.md)) | Apply one change first, then the other | The answer does not depend on the order. It is less familiar than a price and volume split |
| Exact integer money in the pipeline totals | Ordinary decimals | Totals match to the last fils. The code is a little longer |
| Step deals through the stages week by week, corrected for current speed and scaled to past results when those were clearly off ([results](docs/method-contest.md), [later test](docs/robustness-test.md)) | Average win rate per stage, or a logistic model | Reacts to a slowdown before revenue does. It forecasts totals and should not be used to score one deal |
| Build the 80% range from the forecast's own past misses ([method](docs/forecast-ranges.md)) | Assume a bell curve | No assumption about shape. It fails when conditions change, which is why there is a warning |
| Watch four weeks of deal movement ([method](docs/early-warning.md)) | Wait for revenue results | Weeks earlier. It needs about 10 moves a week and an up-to-date CRM ([is your team big enough?](docs/detection-limits.md)) |
| Ask for the recovery date ([method](docs/recovery.md)) | Predict it | Past data does not contain it. The range is wide |
| One offline HTML file | A server with a live CRM link | Nothing leaves the computer. There is no shared live view, and a forecast on your own data takes a command |

## What the evidence shows

**No sales team has used this yet, and it has not been tested on real B2B sales.** The evidence comes in three kinds, and they are not equally strong.

### 1. Simulated sales

These show how the methods behave when the truth is known. Most use one kind of simulated business, so they do not show how results vary between companies. The large-deal test and the test of [the forecast itself](docs/robustness-test.md) used 200 different ones.

**Ranges stop working when conditions change.** This study tested historical stage rates, the simple method that came before the app's forecast, across 20 pairs of simulated businesses:

| | Stable conditions | After a sales slowdown |
|---|---:|---:|
| Outcomes inside the 80% range | **83.5%** | **63.8%** |
| Average forecast | AED 2.17M | AED 2.18M |
| Average actual revenue | AED 2.03M | AED 1.54M |

After the slowdown the forecast ran about 41% too high. Even in stable conditions, single runs ranged from 58% to 100%, and 7 of 20 fell below 80%. [Study](docs/range-stress-test.md)

In a later test the app's own forecast held 78% of outcomes in stable conditions and 83% after a large slowdown. Its range held 75% in New York's real shutdown.

**The other simulated tests:**

| Question | Result | Limit |
|---|---|---|
| Which of seven methods has the least error? | The app's flow model. Its average error was 24.0%, against 25.1% for the next best and 30.5% for historical stage rates. After a large slowdown it cut the error of those stage rates by **42%** | The lead over the next best is small. A plain average of the two best rivals, worked out afterwards, scores 24.6%, so the extra complexity buys little on average. Also, a price-cutting test is reported separately. [Results](docs/method-contest.md) |
| Does it hold up when businesses differ? | On 200 different ones the flow model's error averaged 38.1%. Scaling it to its own past results cut that to 30.5%, and all five pass marks were met | Still a large error. A plain average corrected the same way scored 31.3%. In a sudden stop the correction made forecasts 12% too low. [Results](docs/robustness-test.md) |
| Does the warning come early? | It flagged 83% of large slowdowns within 8 weeks, with 0.4 false alarms a year | It missed most medium ones that early. On differing businesses it had 0.66 false alarms a year. [Results](docs/early-warning.md) |
| Does it notice when only large deals slow down? | With their own watch, 67% of businesses were flagged within 8 weeks, against 36% without | It adds 0.18 false alarms a year. [Results](docs/large-deals.md) |
| Do recovery scenarios help? | Their full range held 89% to 91% of outcomes, against about 60% for the flow model's own range | It is about half as wide again, and nobody knows the date in advance. Some of the gain needs no date. [Results](docs/recovery.md) |
| Does the app notice when only signing stops? | It said so in 94% of businesses where that was true, and never when nothing changed | The 94% counts up to four weeks after signing restarts, so it is not an instant alarm. It changes no forecast. [Results](docs/stage-speed.md) |
| Does a more complex model win? | No clear winner. A richer model beat simple stage rates in 13 of 20 runs, and the difference could be chance | [Study](docs/forecasting-study.md) |

### 2. Real data from outside sales

| Data | What happened |
|---|---|
| **San Francisco building permits**, through the March 2020 shutdown | The warning opened **ten days after** the closure, with no false alarm in 2019. The flow model **failed its main test**: 41% less error by value, 9% by number of permits, and both could be luck. [Full results](docs/permit-test.md) |
| **New York building applications**, through the city's 2020 shutdown | The warning opened **within a week**, with no false alarm in 2019. Given the true reopening date, the forecast had **63% to 72% less error** than the flow model. The range across all dates **failed**: it held 9 of 12 outcomes and missed the first three weeks. [Full results](docs/new-york-test.md) |
| **Loan applications** to a Dutch lender, 27 weeks | Simple stage rates were off by 5.1% on average. The flow model was off by 3.9%, which could be chance, and it did clearly worse on home improvement loans. [Results](docs/real-data-test.md) |
| **Olist seller sign-ups** | A separate study of lead conversion, not revenue. A simple rate for each lead source had the lowest error, and the richer models did not improve on it. [Findings](results/real_validation/olist_real_data_findings.md) |

![New York permits against forecasts with and without the reopening date](screenshots/new-york-shutdown.png)

### 3. Commercial use

None yet. There are no customers, no measured savings and no real CRM data behind any number on this page.

Only the file reading has met data described as real. Its totals matched a separate sum on a [public sample of 75 anonymised deals](https://github.com/JOGV50/crm-lifecycle-dataset-sample). That sample has no stage history, so it says nothing about the forecast.

**How the tests were run.** For the flow model, early warning, permit, loan, recovery, large-deal, New York and 200-business tests, the plan and pass marks were committed before the results. Plan and results came from the same person, mostly on the same day, and nobody outside the project reviewed them. [The plans](docs/README.md#plans-published-before-each-test)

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

- **Exports opened in the app stay in the browser tab.** The page blocks every outgoing request.
- **A page built with the command contains your deals**, without the values of columns the app does not read. So do the briefing and CSV downloads. Treat them like the exports.
- **The app and its reports make no network calls.** Two optional parts of the repository can: a read-only Salesforce capture and an experimental assistant. The app uses neither.
- Follow your employer's rules before using real CRM data.

[What the files need](docs/app.md#with-your-own-data)

## Limits and failure cases

| Limit | What the app does about it | Can it be fixed? |
|---|---|---|
| **It cannot see the future speed of deals.** In two real shutdowns a single corrected forecast was not good enough | Gives one forecast for each recovery date and lets you choose. In New York the right date cut the error by [63% to 72%](docs/new-york-test.md) | No. The answer is not in past data |
| **Late CRM updates look like a slowdown** | Gives no forecast when stages are updated in batches, such as at month end | Only by updating the CRM as things happen |
| **A few large deals can stall unseen** | Watches the largest fifth of deals on their own. That raised early detection from [36% to 67%](docs/large-deals.md) | Partly. Two or three deals are too few to measure, so check them by name |
| **It can still run too high or too low.** Where large deals are slower or harder to win, forecasts in money lean one way | Scales the forecast to its own past results when those were at least 10% off. In [tests](docs/robustness-test.md) that cut a 21% lean to 5% when nothing changed | Partly. After a sudden stop the scaling made forecasts 12% too low |
| **Small steady discounts are not taken off.** With every win in the demo 10% below its recorded amount, past forecasts missed by 18% instead of 9%, because gaps under 10% in total are left alone | Takes off larger ones: with wins 20% below, the miss was 11%, against 32% without the scaling. It always says what won deals close for | Not without making other forecasts worse |
| **Past forecasts are rebuilt, not saved.** The app works them out today from the history. Rerunning each Friday from scratch moved the average miss by 0.2 points at most in the demo | Says so beside the record | Only by saving each forecast as it is made |
| **It misses mild slowdowns**, especially in small teams | Shows the smallest slowdown your team could detect, and gives small teams no forecast | No. [A few moves a week cannot show it](docs/detection-limits.md) |
| **Its recovery range can be too high at first.** In New York the last step stopped almost completely while earlier ones carried on | Says when signing has almost stopped, and warns beside the range | Not yet. A speed for each stage [was tried and rejected](docs/stage-speed.md): it repaired New York and made other ranges worse |
| **It can warn when nothing is wrong**, about once every 14 months | Shows how often the caution has been open | Only by catching fewer real slowdowns |
| **The simulator is simpler than real sales.** Most simulated slowdowns start once and stay | Says so beside the results | Only with real sales data |

**What would help most:** a sales team's own history, and feedback from people who run pipeline reviews. If you run a pipeline, [here is how to test it](docs/try-your-data.md). A [trial with four people](docs/pilot.md) is planned, with two practice cases and an answer key ready.

## Find your way around

**The app is the product.** The other reports in this repository are earlier work or research, kept as a record. If two ever disagree, the app is the one that is maintained.

| If you have | Read |
|---|---|
| **5 minutes** | The [live demo](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/), then [the New York shutdown](docs/new-york-test.md) |
| **30 minutes** | [The maths of a slowdown](docs/slowdown-theory.md), [the method contest](docs/method-contest.md), [recovery scenarios](docs/recovery.md) and [related work](docs/related-work.md) |
| **Code to review** | [`flow_forecast.py`](src/revenue_engine/flow_forecast.py), [`early_warning.py`](src/revenue_engine/early_warning.py), [`csv_review.js`](src/revenue_engine/web/csv_review.js) and [`tests/`](tests) |
| **A specific question** | [The full documentation index](docs/README.md) |

| Folder | Contents |
|---|---|
| `src/revenue_engine/` | The app, forecasting engine, simulator and read-only Salesforce capture |
| `tests/` | Automated checks, including many of the figures on this page |
| `scripts/` | The published tests, the practice cases and the release check |
| `research/` | Runners for the earlier forecasting study |
| `results/` | Archived outputs behind the published numbers |
| `powerbi/` | An earlier six-page Power BI report from the [forecasting study](docs/forecasting-study.md) |
| `docs/` | Guides, studies, test plans and the research record |

## Licence

The code, documents and simulated data are under the [MIT licence](LICENSE). It does not cover results and charts made from outside data, or the Archivo typeface. Those keep their own terms. Olist results, for example, are CC BY-NC-SA 4.0, so they cannot be used commercially. [What is covered by what](docs/DATA_SOURCES_AND_LICENSES.md)
