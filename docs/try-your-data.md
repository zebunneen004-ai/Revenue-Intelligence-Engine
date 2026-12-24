# Test it on your own pipeline

You run a sales pipeline and have an hour. This page says what to export, what to run, and what would help this project most.

**Get permission before you export company data.** Everything runs on your computer and nothing is sent anywhere.

## Ten minutes: read two exports

1. Export your deals to CSV today, with won and lost deals included.
2. Export the same list a week later, or use an older copy.
3. Open the [app](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/), choose **Use your own exports**, and give it both files.

| System | What to export |
|---|---|
| HubSpot | The deals list, as CSV |
| Salesforce | An opportunity report, formatted or details only |
| Pipedrive | The deals list, as CSV |
| Anything else | One row per deal, with an ID, amount, stage and close date |

**Worth telling us:** does the open pipeline match your CRM to the last unit? What did it refuse to read? Was the list of deals to check useful, or did you know it all already?

## An hour: test the forecast on your past

This needs about 74 weeks of history and at least 10 deals moving forward in a normal week.

| System | Where the history is |
|---|---|
| HubSpot | The deals export, with the **Date entered** property for every stage |
| Salesforce | An Opportunity History report |

[Install it](../README.md#run-it-yourself), then:

```bash
revenue-outlook --history deals.csv --stages "Discovery,Demo+Trial,Proposal,Contract Sent" --output build/test
```

The report ends with how far the last forecasts missed what really happened. It was not tuned on your data, so that number is a fair first test.

**Worth telling us:** that average miss, the number of moves a week, and whether any caution matched a slow spell you remember. The file `outlook.json` holds totals and stage names, with no deal names or IDs. Check it yourself before sharing it.

Send either in a [GitHub issue](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/issues). Never attach a real export.
