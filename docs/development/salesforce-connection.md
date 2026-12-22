# Salesforce developer connection — initial V2 smoke test

Use only a personal Developer Edition org containing fictional records. Configure
a local External Client App with OAuth client credentials flow, API scope, a
dedicated integration user, and read-only Account/Opportunity permissions.
Grant the required field reads and record visibility without global administrator
access. The API scope itself does not enforce read-only access; the user
permissions do.

Run from the repo root in PowerShell (Python 3.11+):

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.salesforce_readonly --domain "https://YOUR-DEVELOPER-MY-DOMAIN.develop.my.salesforce.com"
```

Enter the consumer key and secret privately at the masked prompts. Do not put
credentials in source files, command arguments, screenshots or version control.
This smoke test checks object-level write flags and retrieves at most one
synthetic Account and Opportunity (names prefixed SYN -). The opportunity
amount, stage and close date are printed; its currency is not inferred.
It does not enumerate all records, persist CRM data or perform writes. The
connector refuses redirects and unexpected token destinations. Only the
same-origin Developer Edition My Domain is supported at this milestone.
The CLI has mocked tests; a local live run is necessary to validate the
org-specific permissions and field availability. This is not a full ETL system.
