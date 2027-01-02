"""Test-only passive exact original request order trace, no runtime choice changes."""
import hashlib,pathlib,sys
def stage(p):
 assert hashlib.sha256(p.read_bytes()).hexdigest()=='761fc71644c2d8c8815a6504f8f50a7e69f869fdaf7a01137bbc82bd6698cae9'
 s=p.read_text()
 def x(a,b):
  nonlocal s
  assert s.count(a)==1,a
  s=s.replace(a,b,1)
 x('    private NtsTimeLedger.Bounds batchBounds;','    private NtsTimeLedger.Bounds batchBounds;\n    private List<String> originalRefreshNeeds=Collections.emptyList();\n    private String selectedRefresh="";')
 x('                mostRecent=b;','                mostRecent=b;selectedRefresh="";')
 x('                return new RollingForegroundController.Step(b.next(),Boolean.TRUE.equals(r.opt("conditional_current"))&&minuteAgrees,',
   '                originalRefreshNeeds=new ArrayList<>(names);\n                return new RollingForegroundController.Step(b.next(),Boolean.TRUE.equals(r.opt("conditional_current"))&&minuteAgrees,')
 x('            public Future<JSONObject> refresh(String name){','            public Future<JSONObject> refresh(String name){\n                selectedRefresh=name;')
 x('.put("action",action).put("state",state).put("ready",false).put("publish",false));steps++;}',
   '.put("action",action).put("state",state).put("original_needs",new JSONArray(originalRefreshNeeds))\n                    .put("ordered_needs",new JSONArray(step.needs)).put("selected_refresh",selectedRefresh)\n                    .put("ready",false).put("publish",false));steps++;}')
 p.write_text(s)
if __name__=='__main__':stage(pathlib.Path(sys.argv[1]))
