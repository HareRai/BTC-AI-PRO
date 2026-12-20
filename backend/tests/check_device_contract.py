"""Pipe twelve offline serialized snapshots to the phone's actual parser. Requires Node 24."""

import subprocess

from test_strategy import AT, ticket

from app.strategy.repository import dump

rows = [
    dict(snapshot=dict(ticket(j, d), published=AT), state="等待入场", note="合成测试", updated=AT)
    for j in range(6)
    for d in (1, -1)
]
script = """
import {validRecord,copyText,currentRows,lines} from './src/strategy.ts';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const rows=JSON.parse(fs.readFileSync(0));
assert.equal(rows.length,12);
for(const row of rows){
  assert.ok(validRecord(row));
  const text=copyText(row,row.updated);
  assert.doesNotMatch(text,/undefined|NaN/);
  assert.ok(text.includes(row.snapshot.id));
  for(const value of row.snapshot.plan.targets) assert.ok(text.includes(value));
  const t=row.snapshot;
  const overlay=rows=>lines(rows,"15m",t.versions["15m"],t.analysis,t.analysis_config);
  const body={ready:true,configured:true,connection:"live",config_version:t.config,
              time:row.updated,as_of:row.updated,active:[row]};
  assert.equal(overlay(currentRows(body,row.updated)).id,t.id);
  const invalid={...row,state:"已失效"};
  assert.deepEqual(currentRows({...body,active:[invalid]},row.updated),[]);
  assert.equal(overlay([invalid]),null);
  assert.throws(()=>copyText(invalid,row.updated));
  console.log("synthetic",row.snapshot.name,row.snapshot.side,"OK");
}
"""
subprocess.run(
    ["node", "--experimental-strip-types", "--input-type=module", "-e", script],
    input=dump(rows),
    text=True,
    cwd="../apps/mobile",
    check=True,
)
