# Revenue Intelligence Engine

[![CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml)

**Why did the pipeline move, how uncertain is the forecast, and when should you stop trusting it?**

A Python toolkit for sales operations. It explains week-to-week pipeline changes deal by deal, puts tested ranges around a 60-day revenue forecast, warns when that forecast is going wrong before the results arrive, and shows what to use instead.

[**Try it on your own CRM exports**](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/docs/index.html) · [Example review](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/examples/v2/pipeline-review.html) · [Example outlook](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/examples/v2/outlook.html) · [Forecast replay](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/examples/v2/forecast-ranges.html)

Each is one HTML file. Right-click a link, choose **Save link as**, then open the saved file in a browser. The first one compares two CSV exports without uploading them anywhere, and has sample files built in. [What it accepts](docs/browser-tool.md)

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

Yes, in simulation. A 60-day forecast cannot be marked for 60 days, but deal movement can be checked every week.

The **flow model** steps the pipeline forward stage by stage, then corrects it with three things visible right now: how fast deals are moving, how many are being lost, and what won deals close for. On 60 simulated businesses it had never seen, it beat five rival methods. After a sharp slowdown it cut the original forecast's error by **42%**.

![Average forecast error for seven methods](screenshots/method-contest.png)

The [plan was published before the test](docs/method-contest-protocol.md), and every pass mark was met. The ideas behind it are [established](docs/related-work.md), mostly in insurance. What is offered here is the combination and the evidence. [Results, scenario by scenario](docs/method-contest.md) · [The maths: why a slowdown compounds, and when it does not](docs/slowdown-theory.md)

A simpler alarm based on deal pace flagged 83% of large slowdowns within 8 weeks, with 0.4 false alarms per year in stable businesses. It missed most modest slowdowns that early. [How the alarm works](docs/early-warning.md) · [Is your team big enough for it?](docs/detection-limits.md)

## 4. Does any of this hold on real data?

The alarm did, in one real shutdown. The corrected forecast has not proved itself.

**A real shutdown.** San Francisco's building department closed on 17 March 2020. On its permit records, with the [plan published first](docs/permit-protocol.md):

- The alarm opened **ten days later**, with no false alarm in all of 2019.
- The flow model **failed its main test**. It cut the original forecast's error by 41% by value but only 9% by number of permits, and both could be luck.

![Weekly permit activity, and 60-day forecasts against what happened](screenshots/permit-shutdown.png)

The model could see how fast work was moving, but not when the offices would reopen. [Full results and what went wrong](docs/permit-test.md)

**Steady conditions.** On 27 weeks of real loan applications to a Dutch lender, the simple stage-rate forecast was off by 5.1% on average. The flow model did better for all loans together, at 3.9%, but the difference could be chance, and for home improvement loans it did clearly worse. [Loan results](docs/real-data-test.md) · [All methods on the loans](docs/method-contest.md#real-loan-data)

## 5. So what should you do after a sudden stop?

Stop asking for one number. No forecast can read the recovery date from past data, but a sales leader often has a view on it. So when the alarm opens, the report gives a forecast for each date.

![The outlook report during a simulated slowdown](screenshots/outlook.png)

This idea came from the failure above, so it needed a new test, again with the [plan published first](docs/recovery-protocol.md). On 60 unseen simulated shutdowns:

- The right date cut the flow model's error by 45% to 52%. **A date two weeks wrong still cut it by 37% to 46%.**
- The full range held **89% to 91% of outcomes**. The flow model's own 80% range held about 60%.

All ten pass marks were met. A blind test on a second real shock is still to come. [Results](docs/recovery.md) · [Run it on your own CRM history](docs/outlook.md)

## 6. Does a more complex model help?

There was no consistent winner. Simple historical stage rates had the lowest error in the main 20,000-deal simulation. A richer logistic model beat them in 13 of 20 separate simulations, but the interval for the difference included zero. [Six methods, calibration checks and a six-page Power BI report](docs/forecasting-study.md)

## Run it

Python 3.11 or later.

```bash
git clone https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine.git
cd Revenue-Intelligence-Engine
python -m pip install -e .
revenue-review --demo --output build/review
revenue-ranges --output build/ranges
revenue-outlook --demo --output build/outlook
```

Then open the HTML file in each folder. Use a new output folder each time.

No report makes network calls. The first two need only the Python standard library. On a machine where you cannot install packages, set `PYTHONPATH=src` and run `python -m revenue_engine.pipeline_review` with the same options.

To run the checks:

```bash
python -m pip install -c constraints.txt -e ".[test,dashboard]"
python -m pytest -q
python scripts/audit_release.py
```

## What this does not show

- **The sales data is simulated.** It shows how the methods behave under known conditions. It is not evidence about any real company.
- **The simulated slowdowns are tidy.** They start once and stay, and movement and revenue fall together. The [real shutdown](docs/permit-test.md) was deeper, partly reversed within months, and the flow model struggled with it.
- **The simulator is simplified.** Segment, industry and deal size have little effect on who wins, which limits what a richer model can learn.
- **No real B2B sales data has been tested.** The real datasets cover building permits, loan applications and [lead conversion](results/real_validation/olist_real_data_findings.md).
- **The browser tool and the outlook command have only been run on fictional or simulated exports.**

## Next

The planned work is finished. Three things would add the most, and all of them need other people's data or time:

1. **A sales team's own history**, with a known slowdown in it.
2. **A second real shock**, to test the recovery scenarios blind.
3. **Feedback from sales operations teams** on the browser tool and the outlook report.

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
