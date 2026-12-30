"""Strict 120-minute independent closed-authority research, no admission."""
import json
import os
from pathlib import Path
import sys

from app.market import Invalid
from phase8_period_isolation_online import run
from verify_period_isolation import check

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--replay":
        print(json.dumps(check(Path(sys.argv[2]),long_run=True),ensure_ascii=False,indent=2))
    else:
        path=Path(os.environ["PERIOD_ISOLATION_EVIDENCE"])
        path.mkdir(parents=True,exist_ok=False)
        try:
            run(path,long_run=True)
        except Exception as exc:
            print(json.dumps(dict(event="research_failed",error=type(exc).__name__,
                                  reason=str(exc)[:100] if isinstance(exc,Invalid) else "diagnostic fault",
                                  live_ready=False,publish=False)),flush=True)
            raise
