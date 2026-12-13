# Research report artifacts

`report.py` renders paper tables only from successful runs whose manifest has
`paper_eligible: true`. It produces:

- `table-ii.csv` and `table-ii.tex`: answer quality, grounding, safety,
  retrieval, calibration, and abstention;
- `table-iii.csv` and `table-iii.tex`: latency and orchestration counts;
- `comparison.json`: single-system and paired bootstrap intervals.

For a paper-grade report, provide six successful, paper-eligible runs over the
same reviewed record IDs and corpus. The recorded dataset protocol is one human
reviewer plus automated consistency checks; it does not establish independent
reviewer agreement. Verify the human decisions and semantic labels before
using the export as gold data. The sample export and pilot runs do not replace
the full benchmark.

```powershell
ai-service/.venv/Scripts/python.exe -c "from experiments.report import render_comparison_report; render_comparison_report(['runs/baseline-rag', 'runs/reranked-rag', 'runs/rag-verification', 'runs/multi-agent-rag', 'runs/trustrag-no-external', 'runs/trustrag'], 'runs/report', baseline='baseline-rag')"
```

Smoke runs and draft datasets are intentionally rejected. Exploratory runs can
be rendered only when explicitly requested with `allow_provisional=True`; label
those tables exploratory and do not copy them into paper results as if they
were paper eligible. Confirm every run has the same complete ID set before
rendering; a report function accepting paths does not itself prove the matrix
contains all six variants.
