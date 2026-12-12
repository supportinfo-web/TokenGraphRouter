#!/usr/bin/env python3
"""Write today's scored research report to reports/YYYY-MM-DD.md."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tokengraphrouter.bots import load_bots
from tokengraphrouter.research import generate_report, score_report
from tokengraphrouter.router import load_models

if __name__ == "__main__":
    report = generate_report(load_models(), load_bots())
    out = Path(__file__).resolve().parents[1] / "reports" / f"{date.today().isoformat()}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"Wrote {out} (report score {score_report(report)}/100)")
