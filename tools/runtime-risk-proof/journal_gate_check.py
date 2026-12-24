"""Offline original-repository vs exact BigDecimal gate cases, all simulated."""
import ast
import itertools
import json
import sqlite3
import sys
import tempfile
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

from app.strategy import repository
from app.strategy.lifecycle import TERMINAL

AT=1796083237000
PROFILE=SimpleNamespace(budget=D("100"),notional=D("1000"),capital=D("1000"),leverage=D("1"),max_active=3)


def plan(id,signal,expires,side,lo,hi,risk,notional):
    return dict(id=id,signal=signal,expires=expires,side=side,plan=dict(low=D(lo),high=D(hi)),
                risk=dict(stop_loss=D(risk),notional=D(notional)))


def encode(p):
    return ",".join(map(str,(p["id"],p["signal"],p["expires"],p["side"],p["plan"]["low"],
                            p["plan"]["high"],p["risk"]["stop_loss"],p["risk"]["notional"])))


def database(path):
    db=sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    return db


def schema(db):
    """Execute the original migration function verbatim; no Alembic environment."""
    src=Path("backend/migrations/versions/0006_strategy.py").read_text()
    fn=next(x for x in ast.parse(src).body if isinstance(x,ast.FunctionDef) and x.name=="upgrade")
    scope={"op":SimpleNamespace(execute=db.execute)}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"<migration>","exec"),scope)
    scope["upgrade"]()
    db.commit()


def sql(db):
    def run(q,params=()):
        cursor=db.execute(q,params)
        # SQLAlchemy's original exec_driver_sql result supports .first().
        return SimpleNamespace(first=cursor.fetchone,__iter__=cursor.__iter__) if q.startswith("SELECT 1") else cursor
    return run


def verify(output):
    output.mkdir(parents=True,exist_ok=True)
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        db=database(str(Path(tmp)/"gate.db"))
        schema(db)
        # Exhaustive cross product of boundary amounts, overlap, direction,
        # expiry, and duplicates with one existing active synthetic plan.
        active=plan("old",AT-1000,AT+90000,1,"90","100","40","400")
        for side,lo,risk,nominal,expired,seen in itertools.product(
            (1,-1),("99","100","100.1","101"),("59.99999999","60","60.00000001"),
            ("599.99999999","600","600.00000001"),(False,True),(False,True)
        ):
            candidate=plan("candidate",AT-1,AT if expired else AT+60000,side,lo,str(D(lo)+1),risk,nominal)
            db.execute("BEGIN IMMEDIATE")
            if seen:
                repository.publish(sql(db),candidate,[],PROFILE,AT-2)
            res=repository.publish(sql(db),candidate,[{"snapshot":active}],PROFILE,AT)
            results.append((encode(candidate),encode(active),int(seen),PROFILE.max_active,res or "OK"))
            db.rollback()
        # Max active priority, no existing rows, budget/notional exact edges.
        for n,risk in itertools.product(range(4),("100","100.00000001")):
            cand=plan("candidate",AT-1,AT+60000,1,"120","121",risk,"1000")
            olds=[plan("x"+str(i),AT-100-i,AT+60000,1,str(10+i*2),str(11+i*2),"1","1")
                  for i in range(n)]
            db.execute("BEGIN IMMEDIATE")
            res=repository.publish(sql(db),cand,[{"snapshot":o} for o in olds],PROFILE,AT)
            results.append((encode(cand),";".join(map(encode,olds)),0,PROFILE.max_active,res or "OK"))
            db.rollback()
        # Transaction rollback, native SQLite constraints and persistent restart
        # of the original schema (host only, not Android SQLite execution).
        sample=plan("persisted",AT-1000,AT+90000,1,"90","100","40","400")
        db.execute("BEGIN IMMEDIATE")
        assert repository.publish(sql(db),sample,[],PROFILE,AT) is None
        db.rollback()
        assert db.execute("SELECT count(*) FROM strategy_ticket").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM strategy_event").fetchone()[0]==0
        db.execute("BEGIN IMMEDIATE")
        assert repository.publish(sql(db),sample,[],PROFILE,AT) is None
        db.commit()
        body=db.execute("SELECT body FROM strategy_ticket").fetchone()[0]
        checks={"transaction_rollback":True}
        for name,query,args in [
            ("update_ticket","UPDATE strategy_ticket SET body='{}'",()),
            ("delete_ticket","DELETE FROM strategy_ticket",()),
            ("replace_ticket","INSERT OR REPLACE INTO strategy_ticket VALUES(?,?,?,?)",
             ("persisted",sample["signal"],sample["expires"],"{}")),
            ("update_event","UPDATE strategy_event SET state='已归档'",()),
            ("delete_event","DELETE FROM strategy_event",()),
            ("orphan_event","INSERT INTO strategy_event(ticket,at,state,note) VALUES(?,?,?,?)",
             ("missing",AT,"已归档","simulated")),
        ]:
            try:
                db.execute(query,args)
            except sqlite3.IntegrityError:
                checks[name]=True
                db.rollback()
            else:
                raise AssertionError(name)
        db.close()
        db=database(str(Path(tmp)/"gate.db"))
        assert db.execute("SELECT body FROM strategy_ticket").fetchone()[0]==body
        assert db.execute("SELECT state FROM strategy_event").fetchone()[0]=="等待入场"
        checks["restart_snapshot_immutable"]=True
        db.execute("BEGIN IMMEDIATE")
        assert repository.publish(sql(db),sample,[],PROFILE,AT)=="重复或过期信号"
        db.rollback()
        checks["restart_duplicate_blocked"]=True
        repository.event(sql(db),"persisted",AT+1,"监控暂停","restart")
        db.commit()
        assert db.execute("SELECT state FROM strategy_event ORDER BY seq DESC LIMIT 1").fetchone()[0]=="监控暂停"
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        checks["append_pause_restore"]=True
        db.close()
    path=output/"gate.tsv"
    path.write_text("\n".join("\t".join(map(str,r)) for r in results)+"\n")
    print(json.dumps(dict(cases=len(results),accepted=sum(r[-1]=="OK" for r in results),
                          denied=sum(r[-1]!="OK" for r in results),sqlite=checks,
                          host_sqlite=sqlite3.sqlite_version),ensure_ascii=False))
    return path


if __name__=="__main__":
    verify(Path(sys.argv[1]))
