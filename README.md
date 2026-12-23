# Revenue Intelligence Engine

[![CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml)

**Why did the pipeline move, how uncertain is the forecast, and when should you stop trusting it?**

A Python toolkit for sales operations. It explains week-to-week pipeline changes deal by deal, puts tested ranges around a 60-day revenue forecast, and warns when that forecast is going wrong before the results arrive.

[**Download the pipeline review**](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/examples/v2/pipeline-review.html) · [**Download the forecast replay**](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/examples/v2/forecast-ranges.html)

Both are single HTML files. Open them in a browser. They work offline and contain only synthetic data.

## 1. Why did the pipeline move?

> Open pipeline rose AED 1.15M, but weighted pipeline fell AED 552k. Is that bad news?

Mostly not. AED 357k of the drop is a deal that was **won** and left the open pipeline. The other changes net to −AED 195k, and every dirham traces to a named deal.

![Weekly pipeline review with reconciled movements and a manager review list](screenshots/v2-pipeline-review.png)

When a deal's size and probability change together, the review splits the effect so the answer does not depend on which change is applied first. [Walkthrough and formulas](docs/pipeline-review.md)

## 2. How uncertain is the forecast, and when does it break?

An 80% range should contain the outcome about 80% of the time. Across 20 pairs of simulated businesses:

| | Stable conditions | After a sales slowdown |
|---|---:|---:|
| Outcomes inside the 80% range | **83.5%** | **63.8%** |
| Average forecast | AED 2.17M | AED 2.18M |
| Average actual revenue | AED 2.03M | AED 1.54M |

The forecast barely moved while revenue fell, so it ran about 41% too high. Of the 188 misses after the slowdown, 183 were on the low side. The stable average also hides a wide spread: individual runs ranged from 58% to 100%, and 7 of 20 fell below 80%.

![Coverage of the 80% range in each simulated pair](screenshots/forecast-stress.png)

[Study, limitations and data](docs/range-stress-test.md) · [How the ranges work](docs/forecast-ranges.md)

## 3. Can you catch it before the results arrive?

A 60-day forecast cannot be marked for 60 days, but deal movement can be checked every week. Scaling the forecast by how quickly deals are moving **cut its error by 36%** after a large slowdown and left it level in stable conditions.

![Forecast error before and after pace adjustment](screenshots/early-warning.png)

The pass marks were [published before the test](docs/early-warning-protocol.md), which used 60 simulated businesses that played no part in the design. All six were met. It flagged 83% of large slowdowns within 8 weeks, with 0.4 false alarms per year in stable businesses. It missed most modest slowdowns that early, and it cannot see discounting at all. [Results and failures](docs/early-warning.md)

## 4. Does a more complex model help?

There was no consistent winner. Simple historical stage rates had the lowest error in the main 20,000-deal simulation. A richer logistic model beat them in 13 of 20 separate simulations, but the interval for the difference included zero. [Six methods, calibration checks and a six-page Power BI report](docs/forecasting-study.md)

## Run it

Python 3.11 or later.

```bash
git clone https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine.git
cd Revenue-Intelligence-Engine
python -m pip install -e .
revenue-review --demo --output build/review
revenue-ranges --output build/ranges
```

Then open `build/review/review.html` and `build/ranges/forecast-ranges.html`. Use a new output folder each time.

These two reports need only the Python standard library and make no network calls. On a machine where you cannot install packages, set `PYTHONPATH=src` and run `python -m revenue_engine.pipeline_review` with the same options.

To run the checks:

```bash
python -m pip install -c constraints.txt -e ".[test,dashboard]"
python -m pytest -q
python scripts/audit_release.py
```

## What this does not show

- **The sales data is simulated.** It shows how the methods behave under known conditions. It is not evidence about any real company.
- **The slowdowns are tidy.** Deal movement and revenue fall together. Late or batched CRM updates were not tested.
- **The simulator is simplified.** Segment, industry and deal size have little effect on who wins, which limits what a richer model can learn.
- **The one real dataset covers lead conversion, not revenue.** See the [Olist study](results/real_validation/olist_real_data_findings.md).
- **No real CRM export has been tested.** The review currently reads the project's own Salesforce snapshot format, not any CSV file.

## Next

1. **Real process data:** repeat the early warning test on a public event log.
2. **Any CRM export:** column mapping and data checks, with everything kept on the user's machine.
3. **Early warning in the weekly review:** show the caution and the adjusted forecast beside the pipeline changes.

## Find your way around

| Path | Contents |
|---|---|
| `src/revenue_engine/` | Pipeline review, forecast ranges, simulator, models, read-only Salesforce capture |
| `src/revenue_engine/assistant/` | Experimental question-and-answer workspace. Optional, and no report depends on it |
| `tests/` | Automated checks, including published figures, documentation links and package boundaries |
| `results/` | Archived outputs behind the published numbers |
| `powerbi/` | Power BI project and its synthetic data |
| `docs/` | [Guide to the documentation](docs/README.md) |

## Licence

No open-source licence has been chosen yet, so please ask before reusing the code. Results derived from the Olist dataset follow that dataset's CC BY-NC-SA 4.0 terms. See [data sources](docs/DATA_SOURCES_AND_LICENSES.md).
