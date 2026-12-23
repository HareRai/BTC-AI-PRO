"""Package only the pure analysis/detector subset for an isolated test."""
import ast
import json
import sys
from pathlib import Path

backend = Path(sys.argv[1])
files = {}
analysis = "alignment config history indicators references regime service structure".split()
modules = ["__init__", "candle_archive", "data_version", "archive", "market"] + [
    f"analysis/{n}" for n in ["__init__", *analysis]
] + [f"strategy/{n}" for n in ["__init__", "config", "signals", "continuity"]]
for module in modules:
    path = f"app/{module}.py"
    source = (backend / path).read_text()
    if module == "archive":
        # Take the original pure UTC boundary helpers verbatim. No storage/collector.
        functions = {"boundary", "now", "candle", "equal"}
        chunks = [ast.get_source_segment(source, n) for n in ast.parse(source).body
                  if isinstance(n, ast.FunctionDef) and n.name in functions]
        assert len(chunks) == len(functions)
        archive = next(n for n in ast.parse(source).body
                       if isinstance(n, ast.ClassDef) and n.name == "Archive")
        verified = next(n for n in archive.body
                        if isinstance(n, ast.FunctionDef) and n.name == "verified")
        verified = "    " + ast.get_source_segment(source, verified)
        source = (
            "import time\nfrom decimal import Decimal\nfrom .candle_archive import normalize\n"
            "from .market import STEPS, SYMBOL, Invalid, bars\n\n"
            + "\n\n".join(chunks) + "\n\nclass Archive:\n" + verified + "\n"
        )
    elif module == "market":
        left, marker, _ = source.partition("\nclass Market:")
        assert marker and left.count("import httpx\n") == 1
        source = left.replace("import httpx\n", "")
    elif module == "strategy/config":
        # Cut off before Profile to retain detector constants/rules but never
        # instantiate, replace or bypass the actual risk-profile validator.
        left, marker, _ = source.partition("\nPositive = ")
        assert marker and left.count("from pydantic import BaseModel, ConfigDict, Field, model_validator\n") == 1
        source = left.replace("from pydantic import BaseModel, ConfigDict, Field, model_validator\n", "")
    files[path] = source

Path(sys.argv[2]).write_text(json.dumps(files, ensure_ascii=False), encoding="utf-8")
