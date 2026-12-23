# Has this been done before?

**The ideas behind this project are not new. The combination, and the way it is tested, is what it offers.**

This is a short review from searches and abstracts in December 2026. It is not a systematic survey, and it could have missed closer work. Corrections are welcome.

| Field | What it already does | Link to this project |
|---|---|---|
| Insurance reserving | [Berquist and Sherman (1977)](https://casact.org/sites/default/files/database/proceed_proceed77_77123.pdf) adjust reserve estimates when claims settle faster or slower than they used to | The closest ancestor of pace adjustment. An open deal is like an unsettled claim |
| Multi-state reserving | [Bladt and Pittarello (2025)](https://doi.org/10.1017/asb.2024.28) model claims moving between states | The same family as the flow model |
| Sales pipelines as Markov chains | [A 2019 conference paper](https://aircconline.com/csit/papers/vol9/csit91408.pdf) forecasts conversions with transition tables, and [an earlier study](https://www.researchgate.net/publication/307572306_An_Optimization_Approach_to_Services_Sales_Forecasting_in_a_Multi-staged_Sales_Pipeline) does so for services sales | Stage-to-stage sales forecasting is established |
| Win prediction | [Yan and others (2015)](https://arxiv.org/abs/1502.06229) estimate the chance of winning within a time window | Scores single deals. This project forecasts the total and watches for failure |
| Delayed outcomes | [Vernade and others (2020)](https://arxiv.org/abs/2006.02119) learn from early signals when final results arrive late in a changing setting | The same core problem, in online recommendation |
| Process forecasting | [De Smedt and others (2021)](https://arxiv.org/abs/2105.01092) forecast how a whole process will look from its event log | Forecasts process structure instead of revenue |

## What we can fairly claim

- It brings the insurer's settlement-speed idea to sales forecasting, with an alarm and a price check attached.
- It compares that idea with established alternatives on the same businesses, with pass marks published first.
- It reports where the method fails.

## What we do not claim

We do not claim a new statistical method, or to be the first to forecast a pipeline this way.
