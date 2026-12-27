# The evidence, and the limits

Every test, what it found and where it failed. The [front page](../README.md) shows the main ones.

**No sales team has used this yet, and it has not been tested on real B2B sales.** The evidence comes in three kinds, and they are not equally strong.

## 1. Simulated sales

These show how the methods behave when the truth is known. Most use one kind of simulated business, so they do not show how results vary between companies. The large-deal test and the test of [the forecast itself](robustness-test.md) used 200 different ones.

**Ranges stop working when conditions change.** This study tested historical stage rates, the simple method that came before the app's forecast, across 20 pairs of simulated businesses:

| | Stable conditions | After a sales slowdown |
|---|---:|---:|
| Outcomes inside the 80% range | **83.5%** | **63.8%** |
| Average forecast | AED 2.17M | AED 2.18M |
| Average actual revenue | AED 2.03M | AED 1.54M |

After the slowdown the forecast ran about 41% too high. Even in stable conditions, single runs ranged from 58% to 100%, and 7 of 20 fell below 80%. [Study](range-stress-test.md)

In a later test the app's own forecast held 78% of outcomes in stable conditions and 83% after a large slowdown. Its range held 75% in New York's real shutdown.

**The other simulated tests:**

| Question | Result | Limit |
|---|---|---|
| Which of seven methods has the least error? | The app's flow model. Its average error was 24.0%, against 25.1% for the next best and 30.5% for historical stage rates. After a large slowdown it cut the error of those stage rates by **42%** | The lead over the next best is small. A plain average of the two best rivals, worked out afterwards, scores 24.6%, so the extra complexity buys little on average. Also, a price-cutting test is reported separately. [Results](method-contest.md) |
| Does it hold up when businesses differ? | On 200 different ones the flow model's error averaged 38.1%. Scaling it to its own past results cut that to 30.5%, and all five pass marks were met | Still a large error. A plain average corrected the same way scored 31.3%. In a sudden stop the correction made forecasts 12% too low. [Results](robustness-test.md) |
| Does the warning come early? | It flagged 83% of large slowdowns within 8 weeks, with 0.4 false alarms a year | It missed most medium ones that early. On differing businesses it had 0.66 false alarms a year. [Results](early-warning.md) |
| Does it notice when only large deals slow down? | With their own watch, 67% of businesses were flagged within 8 weeks, against 36% without | It adds 0.18 false alarms a year. [Results](large-deals.md) |
| Do recovery scenarios help? | Their full range held 89% to 91% of outcomes, against about 60% for the flow model's own range | It is about half as wide again, and nobody knows the date in advance. Some of the gain needs no date. [Results](recovery.md) |
| Does the app notice when only signing stops? | It said so in 94% of businesses where that was true, and never when nothing changed | The 94% counts up to four weeks after signing restarts, so it is not an instant alarm. It changes no forecast. [Results](stage-speed.md) |
| Does a more complex model win? | No clear winner. A richer model beat simple stage rates in 13 of 20 runs, and the difference could be chance | [Study](forecasting-study.md) |

## 2. Real data from outside sales

| Data | What happened |
|---|---|
| **San Francisco building permits**, through the March 2020 shutdown | The warning opened **ten days after** the closure, with no false alarm in 2019. The flow model **failed its main test**: 41% less error by value, 9% by number of permits, and both could be luck. [Full results](permit-test.md) |
| **New York building applications**, through the city's 2020 shutdown | The warning opened **within a week**, with no false alarm in 2019. Given the true reopening date, the forecast had **63% to 72% less error** than the flow model. The range across all dates **failed**: it held 9 of 12 outcomes and missed the first three weeks. [Full results](new-york-test.md) |
| **Loan applications** to a Dutch lender, 27 weeks | Simple stage rates were off by 5.1% on average. The flow model was off by 3.9%, which could be chance, and it did clearly worse on home improvement loans. [Results](real-data-test.md) |
| **Olist seller sign-ups** | A separate study of lead conversion, not revenue. A simple rate for each lead source had the lowest error, and the richer models did not improve on it. [Findings](../results/real_validation/olist_real_data_findings.md) |

![New York permits against forecasts with and without the reopening date](../screenshots/new-york-shutdown.png)

## 3. Commercial use

None yet. There are no customers, no measured savings and no real CRM data behind any number here.

Only the file reading has met data described as real. Its totals matched a separate sum on a [public sample of 75 anonymised deals](https://github.com/JOGV50/crm-lifecycle-dataset-sample). That sample has no stage history, so it says nothing about the forecast.

**How the tests were run.** For the flow model, early warning, permit, loan, recovery, large-deal, New York and 200-business tests, the plan and pass marks were committed before the results. Plan and results came from the same person, mostly on the same day, and nobody outside the project reviewed them. [The plans](README.md#plans-published-before-each-test)

## Limits and failure cases

| Limit | What the app does about it | Can it be fixed? |
|---|---|---|
| **It cannot see the future speed of deals.** In two real shutdowns a single corrected forecast was not good enough | Gives one forecast for each recovery date and lets you choose. In New York the right date cut the error by [63% to 72%](new-york-test.md) | No. The answer is not in past data |
| **Late CRM updates look like a slowdown** | Gives no forecast when stages are updated in batches, such as at month end | Only by updating the CRM as things happen |
| **A few large deals can stall unseen** | Watches the largest fifth of deals on their own. That raised early detection from [36% to 67%](large-deals.md) | Partly. Two or three deals are too few to measure, so check them by name |
| **It can still run too high or too low.** Where large deals are slower or harder to win, forecasts in money lean one way | Scales the forecast to its own past results when those were at least 10% off. In [tests](robustness-test.md) that cut a 21% lean to 5% when nothing changed | Partly. After a sudden stop the scaling made forecasts 12% too low |
| **Small steady discounts are not taken off.** With every win in the demo 10% below its recorded amount, past forecasts missed by 18% instead of 9%, because gaps under 10% in total are left alone | Takes off larger ones: with wins 20% below, the miss was 11%, against 32% without the scaling. It always says what won deals close for | Not without making other forecasts worse |
| **Past forecasts are rebuilt, not saved.** The app works them out today from the history. Rerunning each Friday from scratch moved the average miss by 0.2 points at most in the demo | Says so beside the record | Only by saving each forecast as it is made |
| **It misses mild slowdowns**, especially in small teams | Shows the smallest slowdown your team could detect, and gives small teams no forecast | No. [A few moves a week cannot show it](detection-limits.md) |
| **Its recovery range can be too high at first.** In New York the last step stopped almost completely while earlier ones carried on | Says when signing has almost stopped, and warns beside the range | Not yet. A speed for each stage [was tried and rejected](stage-speed.md): it repaired New York and made other ranges worse |
| **It can warn when nothing is wrong**, about once every 14 months | Shows how often the caution has been open | Only by catching fewer real slowdowns |
| **The simulator is simpler than real sales.** Most simulated slowdowns start once and stay | Says so beside the results | Only with real sales data |

**What would help most:** a sales team's own history, and feedback from people who run pipeline reviews. If you run a pipeline, [here is how to test it](try-your-data.md). A [trial with four people](pilot.md) is planned, with two practice cases and an answer key ready.

## All the main decisions

| Decision | Alternative | Why, and what it costs |
|---|---|---|
| Split a change in size and probability evenly over both orders ([maths](pipeline-review.md)) | Apply one change first, then the other | The answer does not depend on the order. It is less familiar than a price and volume split |
| Exact integer money in the pipeline totals | Ordinary decimals | Totals match to the last fils. The code is a little longer |
| Step deals through the stages week by week, corrected for current speed and scaled to past results when those were clearly off ([results](method-contest.md), [later test](robustness-test.md)) | Average win rate per stage, or a logistic model | Reacts to a slowdown before revenue does. It forecasts totals and should not be used to score one deal |
| Build the 80% range from the forecast's own past misses ([method](forecast-ranges.md)) | Assume a bell curve | No assumption about shape. It fails when conditions change, which is why there is a warning |
| Watch four weeks of deal movement ([method](early-warning.md)) | Wait for revenue results | Weeks earlier. It needs about 10 moves a week and an up-to-date CRM ([is your team big enough?](detection-limits.md)) |
| Ask for the recovery date ([method](recovery.md)) | Predict it | Past data does not contain it. The range is wide |
| One offline HTML file | A server with a live CRM link | Nothing leaves the computer. There is no shared live view, and a forecast on your own data takes a command |
