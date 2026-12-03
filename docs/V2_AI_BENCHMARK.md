# Local AI evaluation — initial development benchmark

The fixed 200-case suite includes 8 deterministic exact phrases, 144 supported
model questions (24 templates across six billing countries), and 48 unsupported
model questions (including write and instruction-override requests). These are
correlated template families, not 200 independent examples or a blinded holdout.
Do not tune and report this suite as independent validation.

Use the existing verified advanced synthetic snapshot and a locally running
Ollama instance with cloud features disabled. From repo root:

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.ai_benchmark "build/salesforce_snapshots/<capture>" --model qwen3:4b --suite smoke
```

The 12-case smoke suite includes 2 exact, 6 supported AI and 4 unsupported AI
questions. The full suite is opt-in with --suite full. Each result is saved
in ignored build/ai_benchmarks, including expected and actual scope, outcome
and wall latency. A nonzero exit means at least one failure (or interruption);
partial results are preserved after Ctrl+C. No raw model output, financial
evidence rows, credentials or paid API are required. Use fictional data only.
Execution errors are not counted as successful refusals. Expected result
comparison uses the same deterministic structured engine; separate evidence
arithmetic checks counts and sums (including weighted totals) but is not
independent source reconciliation. Duplicate-screen evidence is compared to
the deterministic engine only. Latency includes cold load if applicable.
Future independent held-out questions, repeated cold/warm tests, and source
reconciliation are required before production claims.
