# Has this been done before?

**The ideas behind this project are not new. The combination, and the way it is tested, is what it offers.**

This is a short review from December 2026. Most entries rest on abstracts, and a full reading might change how they are described. It is not a systematic survey, and it could have missed closer work. Corrections are welcome.

| Field | What it already does | Link to this project |
|---|---|---|
| Insurance reserving | [Berquist and Sherman (1977)](https://casact.org/sites/default/files/database/proceed_proceed77_77123.pdf) adjust reserve estimates when claims settle faster or slower than they used to | The closest ancestor of pace adjustment. An open deal is like an unsettled claim |
| Multi-state reserving | [Bladt and Pittarello (2025)](https://doi.org/10.1017/asb.2024.28) estimate how an insurance claim develops with a multi-state model, treating the periods it is reported in as states and claim size as the running variable | The same family as the flow model. Theirs follows claim size, not weeks, and does not adjust for a change in settlement speed |
| Sales pipelines as Markov chains | [A 2019 conference paper](https://aircconline.com/csit/papers/vol9/csit91408.pdf) forecasts conversions with transition tables, and [an earlier study](https://www.researchgate.net/publication/307572306_An_Optimization_Approach_to_Services_Sales_Forecasting_in_a_Multi-staged_Sales_Pipeline) does so for services sales | Stage-to-stage sales forecasting is established |
| Win prediction | [Yan and others (2015)](https://arxiv.org/abs/1502.06229) estimate the chance of winning within a time window | Scores single deals. This project forecasts the total and watches for failure |
| Delayed outcomes | [Vernade and others (2020)](https://arxiv.org/abs/2006.02119) learn from early signals when final results arrive late in a changing setting | The same core problem, in online recommendation |
| Process forecasting | [De Smedt and others (2021)](https://arxiv.org/abs/2105.01092) forecast how a whole process will look from its event log | Forecasts process structure instead of revenue |

## Older foundations

These cover the parts, not the combination.

| Part of this project | Where it comes from |
|---|---|
| Stepping weekly moves forward to a win chance | The Aalen–Johansen estimator from 1978. The chain here is a weekly version with ages grouped |
| Deals that remember their past | The chain assumes only stage and weeks in stage matter. [Datta and Satten (2001)](https://doi.org/10.1016/s0167-7152%2801%2900155-9) study when such estimates stay valid without that assumption. [Putter and Spitoni (2018)](https://doi.org/10.1177/0962280216674497) propose a version for when they do not. Neither has been tried here |
| Adding up evidence of a slowdown | [Page (1954)](https://doi.org/10.1093/biomet/41.1-2.100) introduced cumulative sum charts. [Steiner and others (2000)](https://doi.org/10.1093/biostatistics/1.4.441) adjust them for each case's own risk, close to comparing moves with expected moves |
| Noticing that a forecast has broken | [Giacomini and Rossi (2009)](https://doi.org/10.1111/j.1467-937X.2009.00545.x) test for forecast breakdowns. [Eklund and others (2013)](https://doi.org/10.1111/manc.12011) compare monitoring for change with methods that are robust to it |
| Ranges that fail when conditions change | [Barber and others (2023)](https://doi.org/10.1214/23-aos2276) bound the loss of coverage when the past stops resembling the present |
| Designing the simulation tests | [Morris and others (2019)](https://doi.org/10.1002/sim.8086) set out how to plan and report such studies |

The monitoring papers wait for forecast errors to appear. The caution here watches deal moves, which arrive weeks earlier. That is a difference in the data available, not an improvement on their methods, and the two have not been compared.

## What we can fairly claim

- It brings the insurer's settlement-speed idea to sales forecasting, with an alarm and a price check attached.
- It compares that idea with established alternatives on the same businesses, with pass marks published first.
- It reports where the method fails.

## What we do not claim

We do not claim a new statistical method, or to be the first to forecast a pipeline this way.
