"""Build an experimental, storage-free copy of original public-market functions.
No runtime app, database, account, or publication is included.
"""
import ast
import json
import sys
from pathlib import Path

backend, existing, output = map(Path, sys.argv[1:])
sources = json.loads(existing.read_text())
collector = (backend / "app/collector.py").read_text()
stream = (backend / "app/stream.py").read_text()
tree = ast.parse(collector)
cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name=="Collector")
methods = {"accept", "publish", "item", "age", "status"}
selected = [ast.get_source_segment(collector, n) for n in cls.body
            if isinstance(n, ast.FunctionDef) and n.name in methods]
assert len(selected)==len(methods)
globals_ = [ast.get_source_segment(collector, n) for n in tree.body
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"TOPICS", "TTL"}
                                                for t in n.targets)]
quality = next(ast.get_source_segment(collector,n) for n in tree.body
               if isinstance(n,ast.FunctionDef) and n.name=="quality")
decode = next(ast.get_source_segment(stream,n) for n in ast.parse(stream).body
              if isinstance(n,ast.FunctionDef) and n.name=="decode")
sources["app/quote_order.py"] = (backend / "app/quote_order.py").read_text()
sources["live_core.py"] = (
    "import gzip, io, json, math, time\n"
    "from app.archive import now, boundary, candle\n"
    "from app.market import STEPS, SYMBOL, Invalid, number\n"
    "TOPIC = 'BTC-USDT@trade'\n" + "\n".join(globals_) + "\n\n"
    + decode + "\n\n" + quality + "\n\nclass Core:\n"
    + "\n\n".join("    "+m for m in selected) + "\n"
)
# Extract the original public contract and market checks without pulling a
# different Pydantic into the observation-only app runtime.
config=(backend/"app/strategy/config.py").read_text()
ct=ast.parse(config)
wanted={"specification","contract"}
funcs=[ast.get_source_segment(config,n) for n in ct.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
constants=[ast.get_source_segment(config,n) for n in ct.body if isinstance(n,ast.Assign) and
           any(isinstance(t,ast.Name) and t.id in {"TICK","STEP","MIN_VALUE"} for t in n.targets)]
assert len(funcs)==2 and len(constants)==3
sources["public_contract.py"]="from decimal import Decimal as D\nfrom app.market import SYMBOL\n"+"\n".join(constants)+"\n"+"\n\n".join(funcs)+"\n"
audit=(backend/"app/audit.py").read_text()
check=next(ast.get_source_segment(audit,n) for n in ast.parse(audit).body if isinstance(n,ast.FunctionDef) and n.name=="check_fields")
sources["public_fields.py"]="from decimal import Decimal\nfrom app.market import SYMBOL, Invalid, number, timestamp, quote\nfrom app.archive import now\n"+check+"\n"
sources["closed_feed.py"] = (Path(__file__).parent.parent/"android-runtime-lab/assets/closed_feed.py").read_text()
sources["live_observation.py"] = (Path(__file__).parent/"live_observation.py").read_text()
sources["dual_observation.py"] = (Path(__file__).parent/"dual_observation.py").read_text()
sources["cross_period_coherence.py"] = (Path(__file__).parent/"cross_period_coherence.py").read_text()
sources["live_replay.py"] = (Path(__file__).parent/"live_replay.py").read_text()
sources["reference_clock.py"] = (Path(__file__).parent/"reference_clock.py").read_text()
# Exact independent clock observation-only modules; never install in risk worker.
tools=Path(__file__).parent.parent
for folder,names in (("clock-authority-lab",("interval_study.py",)),
    ("nts-authority-lab",("receipt_replay.py","projection_study.py","market_projection_study.py")),
    ("nts-streaming-provider",("native_capture_replay.py",))):
    for name in names:sources[name]=(tools/folder/name).read_text()
output.write_text(json.dumps(sources,ensure_ascii=False))
