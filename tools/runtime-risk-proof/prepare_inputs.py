"""Package original strategy arithmetic and public REST field checks for proof."""
import ast
import json
import sys
from pathlib import Path

backend, existing, output = map(Path, sys.argv[1:])
sources=json.loads(existing.read_text())
# Conditional reference is an observation-only module, never installed into the strategy worker.
for name in ("reference_clock.py","interval_study.py","receipt_replay.py","projection_study.py",
             "market_projection_study.py","native_capture_replay.py"):
    sources.pop(name,None)
for name in ("config","engine","validation","risk","lifecycle","repository"):
    path=f"app/strategy/{name}.py"
    sources[path]=(backend/path).read_text()
audit=(backend/"app/audit.py").read_text()
check=next(ast.get_source_segment(audit,n) for n in ast.parse(audit).body
           if isinstance(n,ast.FunctionDef) and n.name=="check_fields")
sources["public_fields.py"]=(
    "from decimal import Decimal\nfrom app.market import SYMBOL, Invalid, number, timestamp, quote\n"
    "from app.archive import now\n\n"+check+"\n"
)
sources["risk_inputs.py"]=(Path(__file__).parent/"risk_inputs.py").read_text()
sources["shadow_eval.py"]=(Path(__file__).parent/"shadow_eval.py").read_text()
sources["two_phase_eval.py"]=(Path(__file__).parent/"two_phase_eval.py").read_text()
sources["closed_settlement_policy.py"]=(Path(__file__).parent/"closed_settlement_policy.py").read_text()
sources["continuous_observation.py"]=(Path(__file__).parent/"continuous_observation.py").read_text()
output.write_text(json.dumps(sources,ensure_ascii=False))
