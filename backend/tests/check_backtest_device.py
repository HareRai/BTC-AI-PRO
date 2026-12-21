"""Android form -> actual private route, simulation and report -> Android. Synthetic only."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from check_execution5 import reproduce
from fastapi.testclient import TestClient
from test_backtest_data import pages, write

from app.backtest.data import DAY, digest
from app.backtest.jobs import execute
from app.main import Feed, create_app


def node(body, script):
    header = """
    import assert from 'node:assert/strict';
    import fs from 'node:fs';
    import {defaults,iso,settings,verify,metric} from './src/research.ts';
    import {names,profile} from './src/strategy.ts';
    const input = JSON.parse(fs.readFileSync(0));
    """
    return subprocess.run(
        ["node", "--experimental-strip-types", "--input-type=module", "-e", header + script],
        input=json.dumps(body, default=str),
        check=True,
        capture_output=True,
        text=True,
        cwd="../apps/mobile",
    ).stdout


with tempfile.TemporaryDirectory() as root:
    rows = list(pages())
    end = rows[0]["end"]
    path = write(Path(root) / "fixture.gz", rows)
    token = "6" * 64
    os.environ.update(
        BTC_DB=str(Path(root) / "fixture.db"),
        BTC_HISTORY=str(path),
        BTC_GIT_SHA="a" * 40,
        BTC_HISTORY_SHA256=digest(path),
        BTC_PRIVATE_OWNER_SHA256=hashlib.sha256(token.encode()).hexdigest(),
    )
    command.upgrade(Config("alembic.ini"), "head")
    app = create_app(Feed())
    app.state.strategies = SimpleNamespace()
    base = "/api/v1/backtests"
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + token
        payload = node(
            [end - DAY, end],
            """
          const form={...defaults,start:iso(input[0]),end:iso(input[1])};
          console.log(JSON.stringify({...settings(form,input[1]),profile:profile(form,names),cadence:"4h"}));
        """,
        )
        res = client.post(base, json=json.loads(payload))
        assert res.status_code == 200, res.text
        key = res.json()["id"]
        execute(key)
        url = base + "/" + key
        status = client.get(url + "/progress").json()["run"]
        report = client.get(url + "/report").json()
        exported = client.get(url + "/export").json()
        node(
            [status, report, exported],
            """
          const [status,row,file]=input;
          verify(row,status.id,Date.now());
          assert.equal(status.state,"已完成");
          assert.equal(status.checksum,row.checksum);
          assert.equal(file.checksum,row.checksum);
          assert.deepEqual(row.data.config.profile.enabled,names);
          assert.equal(row.data.curve.at(-1).at,row.data.config.end);
          assert.equal(row.data.curve[0].at,row.data.config.start);
          assert.deepEqual(file.metrics,row.data.metrics);
          assert.equal(row.data.rows.equity,1441);
          assert.equal(row.data.engine,"minute-3");
          assert.deepEqual(row.data.incidents,file.incidents);
          assert.equal(row.data.metrics.ambiguity_events,0);
          for (const name of names) assert.ok(row.data.validation.table["single/"+name]);
          assert.equal(metric(row.data.metrics.liquidations),"—");
          assert.notEqual(metric(row.data.metrics.net),"—");
          assert.throws(()=>verify(row,"wrong",Date.now()));
        """,
        )
        print(
            "synthetic Android -> API -> eight periods, six strategies, 1440 minutes -> Android OK"
        )


node(
    list(reproduce()),
    """
import {executionNote,incidentPage,entryLabel} from './src/research.ts';
for(const row of input){
  assert.equal(row.fills,0);
  const [e]=incidentPage(row.events,0);
  if(row.model==="market"){
    assert.match(executionNote(e),/未成交/);
    assert.equal(entryLabel(e.entry_phase),"开盘可执行");
  }else{
    assert.match(executionNote(e),/模拟撤单/);
    assert.equal(entryLabel(e.entry_phase),"分钟内触发");
  }
}
""",
)
print("synthetic PR #8 zero volume and competing orders -> Android OK")
