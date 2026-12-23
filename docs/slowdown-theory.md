# What a slowdown does to a 60-day forecast

**If every deal moves at 80% of normal speed, how much revenue does a 60-day forecast lose?**

The tempting answer is 20%. That is wrong in both directions. A deal that needs two moves can lose up to 36%. A deal one step from the end loses less than 20%, because it still has time to close late.

![Share of the win chance left, by horizon and number of moves](../screenshots/slowdown-theory.png)

This page works out the limits, proves them, and shows what they mean for this project. The tools are standard. Nothing here is claimed as a new theorem.

## Setup

A deal must pass through $k$ stages to win. In stage $i$, each week it moves on with chance $p_i > 0$, is lost with chance $\ell_i$, or waits. A slowdown multiplies every $p_i$ by $\alpha$, with $0 < \alpha \le 1$. Losses stay the same, so the missing moves become waiting.

Here $p_i$ is the chance of moving **this week**, not of ever moving. That distinction does most of the work below.

Let $W(H)$ be the chance of winning within $H$ weeks, and $W_\alpha(H)$ the same after the slowdown. The share kept is

```math
R(H) = \frac{W_\alpha(H)}{W(H)}, \qquad H \ge k.
```

If a deal's value does not depend on how it wins, $R(H)$ is also the share of its expected revenue that is kept.

## The result

```math
\alpha^k \;\le\; R(H) \;\le\; R(\infty) = \prod_{i=1}^{k} \frac{\alpha\,(p_i + \ell_i)}{\alpha p_i + \ell_i} \;\le\; 1
```

with $R(k) = \alpha^k$ exactly.

### Lower bound: compare one path at a time

Describe a winning path by the weeks it waits in each stage, $w_1, \dots, w_k$. Its chance is $\prod_i (1 - p_i - \ell_i)^{w_i} p_i$.

After the slowdown, the $k$ moves contribute an extra $\alpha^k$. Each waiting term can only grow, since $1 - \alpha p_i - \ell_i \ge 1 - p_i - \ell_i$. So every winning path keeps at least $\alpha^k$ of its chance. Adding up the paths that fit within $H$ weeks gives $W_\alpha(H) \ge \alpha^k W(H)$.

When $H = k$ there is no time to wait. Only one path is left, so the bound is exact.

### The limit: enough time removes lateness, not losses

With no deadline, a deal leaves stage $i$ by moving on with chance $p_i / (p_i + \ell_i)$. Replacing $p_i$ by $\alpha p_i$ and dividing gives the product above. Each factor is at most 1. If nothing is ever lost, $R(\infty) = 1$: every deal wins eventually, only later.

### Upper bound: split conversion from timing

```math
W(H) = P(\text{ever wins}) \times P(\text{in time} \mid \text{wins})
```

Given a win, the wait in stage $i$ is geometric with weekly rate $p_i + \ell_i$, and the waits are independent. The slowdown lowers each rate to $\alpha p_i + \ell_i$, so each wait gets longer in distribution, and so does their sum. The timing part therefore cannot rise, which gives

```math
R(H) = R(\infty) \times \frac{P_\alpha(\text{in time} \mid \text{wins})}{P(\text{in time} \mid \text{wins})} \le R(\infty).
```

The first factor is lost conversion. The second is lateness.

### A worked example

Two moves, $p = 0.15$, $\ell = 0.05$, $\alpha = 0.8$:

| Horizon | Share kept | Fall |
|---|---:|---:|
| 2 weeks | 0.640 | 36% |
| 4 weeks | 0.669 | 33% |
| 9 weeks | 0.736 | 26% |
| 20 weeks | 0.835 | 17% |
| No limit | 0.886 | 11% |

## The flow model is less tidy

In the [flow model](method-contest.md), the weekly chances depend on how long a deal has sat in its stage. Deals can also move back or skip ahead. Some of the results survive.

| Claim | Chances depend on weeks in stage | Regressions or skips as well |
|---|---|---|
| Lower bound | Holds | Holds in a new form |
| $R(H) \le 1$ | Holds | Can fail once deals can skip |
| $R(H) \le R(\infty)$ | Holds | Can fail |

**Weeks in stage.** The path argument does not change. For the upper bound, the slowed chance of leaving after $a$ weeks, relative to the original, rises with $a$, because more slowed deals are still waiting. That ordering is enough to make each wait longer in distribution.

**A new lower bound.** With skips and regressions, winning paths have different numbers of forward moves, $N$. The path argument then gives

```math
R(H) \;\ge\; E\!\left[\alpha^{N} \mid \text{win by } H\right] \;\ge\; \alpha^{E[N \mid \text{win by } H]}
```

where both averages are taken before the slowdown. The second step is Jensen's inequality.

**When $R(H) \le 1$ is safe.** Let $V_h$ be the chance of winning within $h$ weeks before the slowdown. Then

```math
W(H) - W_\alpha(H) = E_\alpha\!\left[\sum_{t \lt H} (1-\alpha) \sum_{d} p(x_t, d)\,\bigl(V_{H-t-1}(d) - V_{H-t-1}(\text{wait})\bigr)\right]
```

where $x_t$ follows the slowed process and $d$ runs over forward moves, with a win worth 1. It follows by swapping the slowed table for the original one week at a time. So if moving forward is never worse than waiting, every term is at least zero and $R(H) \le 1$.

**Why $R(H) \le R(\infty)$ can fail.** Quick wins take short routes. Later wins may take longer routes, which a slowdown hits harder. Suppose that each week stage A wins outright with chance 0.5%, moves to B with 49.5% and loses 50%. B needs two more moves, each with chance 10% and a 90% chance of loss. With $\alpha = 0.8$, $R(1) = 0.800$ but $R(\infty) = 0.741$.

Each claim was also tried on 32,000 random models, 4,000 of each type. The lower bound never failed. $R(H) \le 1$ failed in 71, and never when moving forward was at least as good as waiting. $R(H) \le R(\infty)$ failed in 1,974, all of them with regressions or skips.

## What it means for this project

These are averages over 40 development businesses, for a new deal in each stage, 9 weeks ahead at 80% speed:

| Stage | Lower bound | Share kept | With no deadline |
|---|---:|---:|---:|
| 1 (earliest) | 0.483 | 0.558 | 0.724 |
| 2 | 0.551 | 0.639 | 0.790 |
| 3 | 0.641 | 0.774 | 0.858 |
| 4 (last) | 0.799 | 0.922 | 0.930 |
| Whole pipeline | | 0.760 | |

**This is why pace works, and why the flow model works better.** [Pace](early-warning.md) would multiply every deal by 0.80. That is too generous to early deals and too harsh on late ones. Across a whole pipeline the errors partly cancel: the true figure is 0.76. The flow model treats each stage separately, so it does not depend on that luck. A pipeline heavy with early deals would be hit much harder than pace suggests.

$R(H) \le 1$ held for every stage, age and horizon up to 40 weeks in all 40 businesses. $R(H) \le R(\infty)$ failed somewhere in 14 of them, so it should not be assumed for the flow model.

## What this leaves out

- The slowdown is the same in every stage, starts at once and lasts. Real ones may not.
- Losses are held fixed. If they rise as well, the fall is larger than these results say.
- **The two simulated tests do not hold losses fixed.** In the [method contest](method-contest.md) a large slowdown also makes deals less likely to move on and more likely to be lost. In the [recovery study](recovery.md) the whole clock slows, so losses slow down too. These limits explain why pace comes close. They do not predict the errors in either test.
- It assumes the slowdown is known. Estimating it from a few weeks of data adds error, which is what the [method contest](method-contest.md) measures.

## Reproduce

```bash
python scripts/slowdown_theory.py project --output results/theory/by_business.csv
python scripts/slowdown_theory.py random --models 4000
```
