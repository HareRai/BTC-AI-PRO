"""One natural 1h boundary, exact same fixed offsets, no admission."""
import json
import os
from pathlib import Path
import sys
from phase8_higher_settlement import capture, replay

PLAN=("1h",)

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--replay":
        report=replay(Path(sys.argv[2]),PLAN)
    else:
        path=Path(os.environ["HIGHER_SETTLEMENT_EVIDENCE"])
        path.mkdir(parents=True,exist_ok=False)
        report=capture(path,PLAN)
        (path/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
