// Synthetic reference values only, never an actual user's budget.
import {test} from "node:test";
import assert from "node:assert/strict";
import {registerHooks} from "node:module";
registerHooks({resolve(specifier,context,next){
  if(specifier==="./strategy"&&(context.parentURL?.endsWith("/localRiskSettings.ts")||context.parentURL?.endsWith("/explicitProfileSelection.ts")))
    return next("./strategy.ts",context);
  if(specifier==="./localRiskSettings"&&context.parentURL?.endsWith("/explicitProfileSelection.ts"))
    return next("./localRiskSettings.ts",context);
  return next(specifier,context);
}});
const {localRiskKey,localDraft,decodeLocalDraft,loadLocalDraft,saveLocalDraft,clearLocalDraft}
  =await import("../src/localRiskSettings.ts");
const f={capital:"2000",risk:"1",cap:"20",min_rr:"1.1",notional:"1000",leverage:"1",fee:"0.06",
  slip:"0.1",funding:"0.1",max_rank:"90",max_active:"1",minutes:"10",tp1:"50",tp2:"30",tp3:"20"};
const enabled=["趋势跟随"];
function storage(){
  const map=new Map([["btc.pro.risk.v4","existing backend private config"]]);
  return {map,getItemAsync:async key=>map.get(key)??null,setItemAsync:async(k,v)=>map.set(k,v),
    deleteItemAsync:async k=>map.delete(k)};
}
test("local profile has no defaults and invalid inputs never saved",async()=>{
  const s=storage();
  assert.equal(await loadLocalDraft(s),undefined);
  await assert.rejects(saveLocalDraft(s,{},enabled));
  await assert.rejects(saveLocalDraft(s,{...f,capital:"NaN"},enabled));
  assert.equal(s.map.has(localRiskKey),false);
});
test("draft is private, versioned, not active, separate from backend config",async()=>{
  const s=storage(),result=await saveLocalDraft(s,f,enabled);
  assert.deepEqual(result,{schema:1,form:f,enabled});
  assert.deepEqual(await loadLocalDraft(s),result);
  assert.equal(s.map.get("btc.pro.risk.v4"),"existing backend private config");
  assert.equal("token" in result,false);
  assert.equal("active" in result,false);
  await clearLocalDraft(s);
  assert.equal(await loadLocalDraft(s),undefined);
  assert.equal(s.map.get("btc.pro.risk.v4"),"existing backend private config");
});
test("malformed or old draft must not hydrate",()=>{
  for(const d of [{schema:0,form:f,enabled},{schema:1,form:f,enabled,active:true},
    {schema:1,form:{...f,token:"not a valid field"},enabled},
    {schema:1,form:f,enabled:[]},{schema:1,form:{...f,tp3:"19"},enabled},
    {schema:1,form:{...f,fee:0.06},enabled}])
    assert.throws(()=>decodeLocalDraft(JSON.stringify(d)));
  assert.throws(()=>localDraft(f,["不存在"]));
  assert.throws(()=>localDraft(f,[enabled[0],enabled[0]]));
});
test("failed storage never returns a saved draft",async()=>{
  const s=storage();
  s.setItemAsync=async()=>{throw Error("failed");};
  await assert.rejects(saveLocalDraft(s,f,enabled));
  assert.equal(await loadLocalDraft(s),undefined);
});

test("actual panel requires local save confirmation; no token or active strategy state",async()=>{
  const ts=(await import("typescript")).default;
  const {readFileSync}=await import("node:fs");
  const {runInNewContext}=await import("node:vm");
  const {makeThemeFixture}=await import("./theme-fixture.mjs");
  const strategy=await import("../src/strategy.ts");
  const local=await import("../src/localRiskSettings.ts");
  const code=ts.transpileModule(readFileSync(new URL("../src/LocalRiskDraftPanel.tsx",import.meta.url),"utf8"),{
    compilerOptions:{target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS}
  }).outputText;
  const states=[],refs=[],effects=[],s=storage(),exports={};
  let n=0,dialog;
  const hooks={
    useState(initial){const i=n++;if(!(i in states))states[i]=initial;return [states[i],v=>states[i]=typeof v==="function"?v(states[i]):v];},
    useRef(initial){const i=n++;return refs[i]??={current:initial};},
    useEffect(fn){const i=n++;if(!effects[i])effects[i]=fn();}
  };
  const jsx=(type,props)=>({type,props});
  const native={View:"View",Text:"Text",Pressable:"Pressable",TextInput:"TextInput",StyleSheet:{create:x=>x},
    Alert:{alert:(title,message,buttons)=>{dialog={title,message,buttons}}}};
  const modules={react:hooks,"react/jsx-runtime":{jsx,jsxs:jsx,Fragment:"Fragment"},"react-native":native,
    "expo-secure-store":s,"./strategy":strategy,"./theme":makeThemeFixture(),"./localRiskSettings":local};
  runInNewContext(code,{exports,require:k=>modules[k]});
  const render=()=>{n=0;return exports.LocalRiskDraftPanel()};
  const visit=(x,found=[])=>{if(Array.isArray(x))for(const y of x)visit(y,found);else if(x&&typeof x==="object"){
    if(x.type)found.push(x);visit(x.props?.children,found);
  }return found};
  const text=x=>typeof x==="string"?x:Array.isArray(x)?x.map(text).join(""):text0(x);
  function text0(x){return x&&typeof x==="object"?text(x.props?.children):""}
  const press=(label)=>{const p=visit(render()).find(x=>x.type==="Pressable"&&text(x)===label);assert.ok(p,label);p.props.onPress();};
  render();await Promise.resolve();await Promise.resolve();
  press("设置本地参考方案");
  const inputs=visit(render()).filter(x=>x.type==="TextInput");
  assert.equal(inputs.length,Object.keys(f).length);
  assert.ok(inputs.every(x=>x.props.value===""));
  assert.ok(inputs.every(x=>!String(x.props.accessibilityLabel).includes("凭据")));
  const keys=Object.keys(strategy.fields);
  for(let i=0;i<inputs.length;i++)inputs[i].props.onChangeText(f[keys[i]]);
  press("趋势跟随");
  press("保存草稿");
  assert.equal(s.map.has(localRiskKey),false);
  assert.match(dialog.message,/未启动真实策略/);
  dialog.buttons[1].onPress();
  await new Promise(r=>setTimeout(r,0));
  assert.ok(s.map.has(localRiskKey));
  assert.match(text(render()),/真实策略尚未开放/);
  assert.equal(JSON.parse(s.map.get(localRiskKey)).active,undefined);
});

test("local independent analysis profile needs explicit selection and cannot survive background or exit",async()=>{
  const ts=(await import("typescript")).default;
  const {readFileSync}=await import("node:fs");
  const {runInNewContext}=await import("node:vm");
  const {makeThemeFixture}=await import("./theme-fixture.mjs");
  const strategy=await import("../src/strategy.ts");
  const local=await import("../src/localRiskSettings.ts");
  const explicit=await import("../src/explicitProfileSelection.ts");
  const s=storage();await saveLocalDraft(s,f,enabled);
  const code=ts.transpileModule(readFileSync(new URL("../src/LocalClosedAnalysis.tsx",import.meta.url),"utf8"),{
    compilerOptions:{target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS}
  }).outputText;
  const states=[],refs=[],effects=[],exports={};
  let n=0,dialog,appListener,focusCleanup;
  const hooks={
    useState(initial){const i=n++;if(!(i in states))states[i]=initial;return [states[i],v=>states[i]=typeof v==="function"?v(states[i]):v];},
    useRef(initial){const i=n++;return refs[i]??={current:initial};},
    useEffect(fn){const i=n++;if(!effects[i])effects[i]=fn()||true;},
    useCallback(fn){return fn;}
  };
  const jsx=(type,props)=>({type,props});
  const native={Platform:{OS:"android"},AppState:{currentState:"active",addEventListener:(_,fn)=>{appListener=fn;return {remove(){}}}},
    Pressable:"Pressable",Text:"Text",Alert:{alert:(title,message,buttons)=>{dialog={title,message,buttons}}}};
  const modules={react:hooks,"react/jsx-runtime":{jsx,jsxs:jsx,Fragment:"Fragment"},"react-native":native,
    "expo":{requireOptionalNativeModule:()=>({available:()=>true}),requireNativeView:()=>"NativePane"},
    "expo-router":{useFocusEffect:fn=>{if(!focusCleanup)focusCleanup=fn();}},
    "expo-secure-store":s,"./strategy":strategy,"./theme":makeThemeFixture(),"./localRiskSettings":local,"./explicitProfileSelection":explicit};
  runInNewContext(code,{exports,require:k=>modules[k]});
  const render=()=>{n=0;return exports.LocalClosedAnalysis()};
  const walk=(x,found=[])=>{if(Array.isArray(x))for(const y of x)walk(y,found);else if(x&&typeof x==="object"){
    if(x.type)found.push(x);walk(x.props?.children,found);
  }return found};
  const text=x=>typeof x==="string"?x:Array.isArray(x)?x.map(text).join(""):x&&typeof x==="object"?text(x.props?.children):"";
  const press=label=>{const p=walk(render()).find(x=>x.type==="Pressable"&&text(x)===label);assert.ok(p,label);p.props.onPress();};
  const pane=()=>walk(render()).find(x=>x.type==="NativePane");
  render();
  press("手机本地分析（真实收盘行情）");
  assert.equal(pane().props.riskDraft,"");
  press("选择已保存方案（独立分析）");
  await new Promise(r=>setTimeout(r,0));
  assert.match(dialog.message,/不发布可执行策略单/);
  assert.match(dialog.message,/不访问交易账户/);
  assert.match(dialog.message,/仅在本机/);
  assert.equal(pane().props.riskDraft,"");
  appListener("background");
  dialog.buttons[1].onPress();
  await new Promise(r=>setTimeout(r,0));
  assert.equal(pane(),undefined);
  appListener("active");
  press("手机本地分析（真实收盘行情）");
  assert.equal(pane().props.riskDraft,"");
  press("选择已保存方案（独立分析）");
  await new Promise(r=>setTimeout(r,0));
  assert.equal(pane().props.riskDraft,"");
  assert.match(dialog.message,/不发布可执行策略单/);
  dialog.buttons[1].onPress();
  await new Promise(r=>setTimeout(r,0));
  assert.deepEqual(JSON.parse(pane().props.riskDraft),strategy.profile(f,enabled));
  press("取消本次参考方案");
  assert.equal(pane().props.riskDraft,"");
  // A user-approved dialog may never consume a changed persisted draft.
  press("选择已保存方案（独立分析）");
  await new Promise(r=>setTimeout(r,0));
  await saveLocalDraft(s,{...f,risk:"1.7"},enabled);
  dialog.buttons[1].onPress();
  await new Promise(r=>setTimeout(r,0));
  assert.equal(pane().props.riskDraft,"");
  assert.match(text(render()),/参考方案已变更/);
  await saveLocalDraft(s,f,enabled);
  // Pending explicit confirmation must also be revoked on navigation away.
  press("选择已保存方案（独立分析）");
  await new Promise(r=>setTimeout(r,0));
  const staleConfirmation=dialog.buttons[1].onPress;
  focusCleanup();
  staleConfirmation();
  await new Promise(r=>setTimeout(r,0));
  assert.equal(pane(),undefined);
});

