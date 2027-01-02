"""Run positive original ticket + original SQLite transaction rehearsal on host.

All inputs are existing explicit synthetic fixtures. No real market/account.
"""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from app.strategy.config import Profile, DEFAULT
from app.strategy.repository import publish
from app.strategy.signals import detect
from two_phase_eval import decision_on_fresh_observation
from journal_gate_check import database,schema,sql
from two_phase_check import check

def rehearsal(cases):
    outcomes=[]
    with tempfile.TemporaryDirectory() as tmp:
        db=database(str(Path(tmp)/"rehearsal.db"))
        schema(db)
        for c in cases:
            a,at,q,rule=c["frame"],c["at"],c["quote"],c["contract"]
            p=Profile(**c["params"])
            result=decision_on_fresh_observation(a,detect(a,DEFAULT),{"quote":q},
                {"profile":p.model_dump(mode="json"),"contract":rule,"funding":{}},at)
            assert result["publish"] is False
            ticket=result["ticket"]
            db.execute("BEGIN IMMEDIATE")
            assert publish(sql(db),ticket,[],p,at) is None
            assert db.execute("SELECT count(*) FROM strategy_ticket").fetchone()[0]==1
            assert db.execute("SELECT count(*) FROM strategy_event").fetchone()[0]==1
            db.rollback()
            assert db.execute("SELECT count(*) FROM strategy_ticket").fetchone()[0]==0
            assert db.execute("SELECT count(*) FROM strategy_event").fetchone()[0]==0
            outcomes.append(dict(label=c["label"],original_publication_validated=True,rollback_no_rows=True))
        db.close()
        db=sqlite3.connect(str(Path(tmp)/"rehearsal.db"))
        assert db.execute("SELECT count(*) FROM strategy_ticket").fetchone()[0]==0
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        db.close()
    print(json.dumps(outcomes,ensure_ascii=False))
    return outcomes

if __name__=="__main__":
    protocol=check()
    cases=json.loads(Path(sys.argv[1]).read_text())
    result=rehearsal(cases)
    print(f"Two-phase {len(protocol)} cases; {len(result)} original full synthetic candidates rehearsed and rolled back.")
