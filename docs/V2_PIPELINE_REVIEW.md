# How to run a weekly pipeline review

A sales director sees 25 open opportunities on both Mondays. Open value rose by AED 1,150,000. Weighted value fell AED 552,000. A won deal accounted for AED 357,000 of that exit. The other movements netted to −AED 195,000, including AED 60,000 that disappeared from view. The remaining movement cannot be interpreted as a loss. The example uses fictional data throughout. No Salesforce access is needed.

[Download the review](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/v2-commercial-intelligence/examples/v2/pipeline-review.html) and open the downloaded HTML in a browser. GitHub's source viewer shows the code. All filters work offline.

## A 90-second walkthrough

1. Select **CRM probability**. Three deals explain a net reduction of AED 607,500. On DEAL-001, the amount grew from AED 800,000 to AED 1,000,000 while probability fell from 80% to 35%. Weighted value went from AED 640,000 to AED 350,000. Ask what evidence supports the new close date and probability before counting on the larger deal.
2. Select **Closed won**. DEAL-005 left open pipeline, taking AED 357,000 of prior weighted value with it. The negative sign reflects removal from the open population. Check bookings separately.
3. Select **High priority**. Four deals represent AED 1,580,000, or 16.2% of current open value. Check overdue dates and missing next steps. The search field narrows only the evidence table and selection totals.
4. Select **Due without a next step**. Three deals totaling AED 1,830,000 close today through day 30 across all categories. DEAL-009 comes first at AED 1,200,000. Its Pipeline category keeps it outside high priority. DEAL-019 appears on both lists, so do not add their totals.
5. Select **Owner · REP-D** then **Transfers in**. DEAL-011 adds AED 220,000 of weighted value to this owner and removes the same amount from REP-C. Return to **All markets** and search for DEAL-011. The portfolio is unchanged by this reassignment.

## Reproduce from source

Use Python 3.11+ on the V2 branch. Run from the repository root in PowerShell. This path uses the standard library.

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.pipeline_review --demo --output build/review-demo
Invoke-Item build/review-demo/review.html
py -3 -m unittest discover -s tests -p test_pipeline_review.py
```

On macOS or Linux use `PYTHONPATH=src python3 -m revenue_engine.pipeline_review --demo --output build/review-demo`. Open `build/review-demo/review.html`. Use a fresh output directory for each run.

For two saved synthetic captures from the same Developer Edition org, substitute the directories below. Confirm comparable permissions, filters and visibility first. Both snapshots need commercial and advanced fields. The command verifies the four input file hashes in each manifest, checks their agreement and rejects incompatible dates, scopes and currencies. It performs no network calls or writes to Salesforce.

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.pipeline_review --previous-snapshot "build/salesforce_snapshots/EARLIER" --current-snapshot "build/salesforce_snapshots/LATER" --confirm-comparable-captures --output build/review-local
```

Keep capture-derived HTML and JSON private. Both contain identifiers and all included deals even when the display is filtered. Only the fictional offline demo belongs in the repository.

## Repeat the volume check

Run `py -3 -m revenue_engine.pipeline_review --scale-demo --output build/review-scale` with the same PowerShell setup. The generator repeats the original scenario 750 times with distinct IDs, across 100 owner IDs and six markets. It checks 21,000 distinct opportunities across both dates, 107 views, a gain of AED 862,500,000 in open value, a decline of AED 414,000,000 in weighted value and 3,000 high-priority deals worth AED 1,185,000,000.

The browser renders up to 50 evidence rows per page. Search and selection totals include every matching page. Select CRM probability to see 2,250 matching deals. Search for `DEAL-001-749` to find one. The report still loads all data into memory. This test checks repeatability at a larger size using the same 28 patterns. It cannot establish production throughput, user concurrency or forecast accuracy.

## What the bridge measures

For an opportunity open in the same scope at both dates, let A and B be its opening and closing amounts. Let p and q be probabilities written as fractions between zero and one.

| Effect | Formula | DEAL-001 |
|---|---|---:|
| Deal size | (B − A) × (p + q) / 2 | +115,000 |
| CRM probability | (q − p) × (A + B) / 2 | −405,000 |
| Both | Bq − Ap | −290,000 |

Averaging the two possible update orders divides the interaction equally and removes dependence on the calculation order. This is an accounting identity. It cannot establish why a salesperson revised a probability.

| Population change | Contribution to weighted open value |
|---|---|
| First observed open or reopened | Add closing weighted amount. First observation does not prove creation. |
| Closed won or lost | Remove opening weighted amount, regardless of later amount edits. |
| Absent from second capture | Remove opening weighted amount under a separate visibility flag. Investigate before classifying. |
| Open at both dates, crosses a segment boundary | Remove opening weighted amount from old segment and add closing weighted amount to new segment. The portfolio still splits any change in amount and probability. |

The ledger separates won exits and all other movements in `exit_split`. Both are rounded from exact totals, with an explicit rounding adjustment. Incomplete coverage withholds the split. Market uses billing country. Each grouping partitions the portfolio independently. Never add market views to owner views. Reconcile their endpoints, since a transfer can have different driver labels by scope. Each driver count includes its contributing deals, so counts can overlap.

### Reconciliation and missing data

- `ledger.json` stores the two observed states of every opportunity open at either endpoint, per-view membership, exact signed effects and file hashes. A null state means unobserved. The report never fills missing probabilities with zero.
- Amounts use integer minor units. Each probability unit is one millionth of a percentage point. Divide ticks by 200,000,000 for minor units. Use integer-aware JSON readers such as Python for the ledger. The HTML adapter sends money as decimal strings to preserve precision.
- The engine reconciles the portfolio against the existing open-pipeline movement and commercial weighting calculations. It checks exact equality for each deal, each complete scope and the market and owner endpoint totals. Display values round half away from zero. Any difference between the rounded endpoint change and rounded driver sum is shown explicitly.
- Missing probabilities withhold the affected endpoint total and the scope bridge. Complete deals remain inspectable and unaffected groups still reconcile. A zero denominator leaves the share unavailable.
- The two dates are observed endpoints. File hashes protect against accidental file changes relative to the supplied manifests. They cannot prove authenticity, complete visibility or shared organization identity. CRM weighting has no built-in calibration or fixed forecast horizon.

For an enterprise pilot, first establish approved source mappings, identity and access controls, retention, independent coverage checks and a reconciliation with signed-off finance definitions. The demo has no production connector or multi-user access controls.
