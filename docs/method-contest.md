# Which forecasting method holds up best?

**The flow model beat all five rivals on 60 simulated businesses it had never seen. On real loan data the result was mixed.**

The [plan](method-contest-protocol.md) was published in commit [`3741237`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/37412371787c795a67f8a702d722889279212ca2) before the test businesses were generated.

![Average forecast error for seven methods](../screenshots/method-contest.png)

## The flow model in plain words

Think of the pipeline as people moving through a building, room by room. History says how likely someone is to move on each week, given the room and how long they have waited. The flow model steps that forward 60 days, then corrects it with three things it can see right now:

1. Are deals moving forward faster or slower than usual?
2. Are more or fewer being lost?
3. Are won deals closing for more or less than their recorded value?

None of these needs a 60-day wait.

## Results against the pass marks

| Check | Pass mark | Result | 95% interval | |
|---|---:|---:|---:|---|
| Against pace | Below 0% | **−5.0%** | −6.7% to −3.6% | Pass |
| Against the recent multi-state chain | Below 0% | **−4.4%** | −6.0% to −2.9% | Pass |
| Against refreshed win rates | Below 0% | **−8.4%** | −10.5% to −6.5% | Pass |
| Against the multi-state chain | Below 0% | **−15.0%** | −17.3% to −12.7% | Pass |
| Against rescaling by past results | Below 0% | **−19.4%** | −21.6% to −17.1% | Pass |
| Large slowdown, against the original | ≤ −20% | **−42.3%** | −47.1% to −37.2% | Pass |
| Discounting, against the original | ≤ −20% | **−36.1%** | −41.6% to −30.1% | Pass |
| Stable, against the original | ≤ +2% | **−5.2%** | −9.8% to −0.5% | Pass |

Each figure is the change in forecast error. The first five average six scenarios and leave discounting out, because only the flow model watches closing prices.

## Error in every scenario

| Scenario | Original | Rescaled | Refreshed | Chain | Recent chain | Pace | Flow |
|---|---:|---:|---:|---:|---:|---:|---:|
| Stable | 23.9% | 26.8% | 23.0% | 22.8% | 22.9% | 23.7% | 22.7% |
| Seasonal | 23.5% | 27.5% | 23.1% | 22.7% | 23.1% | 24.6% | 23.0% |
| Small slowdown | 25.6% | 25.8% | 22.6% | 23.6% | 22.2% | 23.4% | 22.0% |
| Medium slowdown | 29.3% | 32.3% | 26.3% | 27.7% | 25.5% | 25.5% | 24.5% |
| Large slowdown | 47.7% | 36.5% | 34.9% | 42.6% | 31.2% | 29.1% | 27.5% |
| Seasonal and medium | 32.9% | 29.8% | 27.4% | 30.1% | 25.9% | 25.4% | 24.4% |
| Discounting | 37.5% | 28.4% | 32.7% | 35.2% | 32.7% | 35.8% | 24.0% |

## What we learned

- **Pace was not the best simple idea.** A multi-state chain refreshed with the last 26 weeks matched it, 25.1% against 25.3%. Pace is still useful because it can be worked out by hand.
- **There is a reason pace comes close.** It treats every stage alike, and the errors partly cancel. The [theory page](slowdown-theory.md) proves the limits.
- **The lead is real but modest.** The flow model beat pace by about 5% on average, and in 57% to 73% of businesses depending on the scenario, discounting aside.
- **The discounting blind spot is largely closed.** The [first test](early-warning.md) could not see price cuts at all. Checking closing prices cut that error by 36%.
- **Its 80% ranges held up fairly well.** They contained 75% to 84% of outcomes across the scenarios, against 62% to 77% for the original. In quiet seasonal conditions they were still too narrow.

## Real loan data

This comparison is exploratory. The [loan log](real-data-test.md) had already been examined, so it has no pass mark.

| Loans | Original | Rescaled | Refreshed | Chain | Recent chain | Pace | Flow |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 5.1% | 5.0% | 5.2% | 3.4% | 3.6% | 4.8% | 3.9% |
| Car | 8.0% | 9.1% | 9.7% | 5.9% | 6.5% | 9.1% | 6.1% |
| Home improvement | 5.3% | 6.3% | 5.6% | 8.7% | 8.0% | 5.3% | 8.7% |
| Existing loan takeover | 7.3% | 7.6% | 7.3% | 6.4% | 8.2% | 7.1% | 8.3% |
| Other, see explanation | 6.9% | 7.9% | 6.8% | 8.1% | 8.1% | 7.4% | 7.4% |

**The flow model was better overall, but not reliably.** Its error was 22% lower than the original for all loans, with an interval from −36% to +8%. For home improvement loans it was 65% higher, and that interval is entirely on the wrong side of zero. The plain chain, without live corrections, did better than the flow model for all loans together.

This fits what we knew. The lender had no sharp slowdown, so live corrections had little to correct. Pace figures differ slightly from the earlier study because weeks in stage are grouped more finely here.

## Which should you use?

- **Selling conditions may be changing gradually:** the flow model.
- **Work has suddenly stopped:** none of these alone. In a [real shutdown](permit-test.md) every method missed badly until the recovery was under way. Use [recovery scenarios](recovery.md).
- **Conditions are steady and you have plenty of history:** simple stage rates or a plain chain may do as well.
- **You need something to check by hand:** pace.

## What this does not prove

- **It did not carry over to a real shutdown.** On San Francisco building permits the flow model [failed its main pass mark](permit-test.md).
- **The 60 businesses are one business drawn 60 times.** They share the same number of deals, win rates, stage lengths and deal sizes, and differ only by chance and the date of the change. The intervals show how sure we are for that business, not for others. A later [test on 200 different businesses](robustness-test.md) showed that **the flow model runs about 20% too high where large deals are slower than small ones**, which no business here could reveal.
- **The rivals had less tuning.** Seven versions of the live corrections were compared during development, against two versions each of the chain and refreshed rates. That could flatter the flow model.
- **A plain average of the two best rivals nearly matches it.** It was not in the plan. Worked out afterwards from the same archive, it scores 24.6% against 24.0% for the flow model. The later test made it the main rival, and the flow model had 5.9% less error.
- Every method was tested on a simulator that moves deals through stages, which suits stage-based models.
- The real data is loans, over one half-year at one lender. The home improvement result shows the flow model can lose.
- The method is assembled from established ideas. See [related work](related-work.md).

## Reproduce

```bash
PYTHONPATH=src python scripts/contest_study.py evaluate --input results/method_contest/forecasts.csv
PYTHONPATH=src python scripts/contest_loans.py --weekly results/method_contest/loans.csv
```

To simulate the businesses again, use `generate --first-seed 93001 --runs 60 --output build/contest.csv`.
