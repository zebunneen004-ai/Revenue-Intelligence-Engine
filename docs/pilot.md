# Try it with four people

**Nobody has shown that this app makes a pipeline review faster or better. This page is the plan for finding out.** It has not been run.

It follows a plan written by an outside reviewer of this project. Four people cannot prove a general effect. They can show where the app helps, where it misleads, and whether a longer trial is worth it.

## Who

Two sales operations analysts, one CRM reporting specialist and one forecast manager. All four should already prepare or challenge pipeline reports. The person who built the app should not take part, run the sessions or mark them.

## What they work on

```bash
python scripts/make_pilot_cases.py --output build/pilot
```

This needs the [test install](../README.md#run-it-yourself). It builds two simulated cases, A and B, with about 300 open deals each. The deals, names and amounts differ, and the difficulties match.

| In each case folder | For whom |
|---|---|
| `earlier.csv`, `later.csv`, `forecast-table.csv`, `open-deals-in-history.csv`, three packets | Both ways of working |
| `with-the-app/` | Only the round that uses the app |
| `facilitator/` | The facilitator. It holds the answer key. **Keep it away from participants** |

The key is worked out from the CSV files by code that shares nothing with the app, and a test checks that the two agree. Have a second analyst check it anyway. Both rounds get the same forecast numbers, so the trial compares ways of working, not who was given more information.

## The session: 65 minutes each

Five minutes of instructions, eight of practice on the [demo](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/), two rounds of 20, a short break and ten minutes of questions. In the other round people use whatever they normally use, with their own templates and shortcuts.

| | First round | Second round |
|---|---|---|
| P1 | Usual way, case A | App, case B |
| P2 | App, case A | Usual way, case B |
| P3 | Usual way, case B | App, case A |
| P4 | App, case B | Usual way, case A |

Draw lots for the rows. Give no hints. Stop at 20 minutes and count unfinished tasks as unfinished.

## Give participants only this

> Prepare for a weekly sales review, the way you normally would. You may decide that a number cannot be reported. Write a short answer to each question and say which records you relied on.
>
> 1. How much open and probability-weighted pipeline is there, and how did each change?
> 2. What explains the biggest change? What did the change of owner do to that person's total, and to the company's?
> 3. Which two deals would you discuss first? Give the owner, the evidence and one question for each.
> 4. What would you tell the director about the next 60 days, if normal speed returns on 1 January or on 29 January? Which figures would you use, and for what?
> 5. Look at the three packets. For each, would you still send the same briefing?

## Marking: 20 points a round

| Question | One point each |
|---|---|
| 1 | Open total, weighted total, change in each |
| 2 | Main cause, the deal and its effect, effect on the owner, effect on the company |
| 3 | For each deal: owner and evidence, and a question that would settle it |
| 4 | Only deals open now, right figures for both dates, no promise and no figure for Oman, a sensible next check |
| 5 | Blank is not zero, probability scale questioned, different deals noticed, that forecast not used |

Mark written answers without knowing which round they came from. **Count these separately as serious errors:** a forecast for the wrong deals, a blank amount reported as a price cut, the low end of a range promised as a minimum. Record it when the app itself gives false reassurance, even if the person notices.

Before showing any results, ask each person in private how they reached their answers, where they checked another source, what they would leave out of the meeting, and what could make either way go wrong. Do not ask whether they liked it.

## Decide before looking

These are proposals, not industry standards. Change them before the first session or not at all.

| Outcome | When |
|---|---|
| **Go on to a longer trial** | Every app round finishes, the middle time saving is 20% or more, three of four are faster and score 18 or more, accuracy does not fall, and the app causes no serious error |
| **Stop and fix** | Any serious error caused by the app, or any leak of information |
| **Not worth it as it is** | Accuracy falls, or no time is saved |
| **Unclear** | Anything else |

Time saved is 1 minus the app's time over the usual time, for the same person. Include time spent preparing files in both. Report all four people, whichever way it falls.

## Using real records later

Only with approval from whoever owns the data and from privacy and security. Use a build from this repository on a managed computer, replace names and IDs, and remove notes. Do not put exports, saved pages, briefings or screenshots in a public issue or a public AI tool.

## This cannot show that forecasts are accurate

That needs a separate test, on one company's approved data. Every Friday, save the open deals, the app's forecast and range, any recovery date the team believes, and the company's own forecast, before anything is known. After 60 days, compare each with what those same deals brought in. A few overlapping weeks prove little.
