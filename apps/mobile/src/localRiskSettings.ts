import { fields, names, profile, type Form } from "./strategy";
export const localRiskKey = "btc.pro.local.risk.draft.v1";
export type LocalRiskDraft = { schema: 1; form: Form; enabled: string[] };
export type PrivateRiskStorage = {
  getItemAsync: (key:string)=>Promise<string|null>;
  setItemAsync: (key:string,value:string)=>Promise<void>;
  deleteItemAsync: (key:string)=>Promise<void>;
};
function object(x:unknown): x is Record<string,unknown> {
  return !!x && typeof x==="object" && !Array.isArray(x);
}
export function localDraft(form:Form, enabled:string[]):LocalRiskDraft {
  if(!object(form)||Object.keys(form).length!==Object.keys(fields).length||
    Object.keys(form).some(k=>!Object.hasOwn(fields,k))||
    Object.values(form).some(v=>typeof v!=="string")) throw Error("风险方案字段不完整或异常");
  profile(form,enabled);
  const clean: Form={};
  for(const k of Object.keys(fields) as (keyof Form)[]) clean[k]=form[k]!.trim();
  return {schema:1,form:clean,enabled:names.filter(x=>enabled.includes(x))};
}
export function decodeLocalDraft(raw:string):LocalRiskDraft {
  if(raw.length>4096)throw Error("风险方案过长");
  const d:unknown=JSON.parse(raw);
  if(!object(d)||d.schema!==1||Object.keys(d).sort().join(",")!=="enabled,form,schema"||
     !object(d.form)||!Array.isArray(d.enabled)||!d.enabled.every(x=>typeof x==="string"))
    throw Error("风险方案版本或结构异常");
  return localDraft(d.form as Form,d.enabled as string[]);
}
export async function loadLocalDraft(storage:PrivateRiskStorage):Promise<LocalRiskDraft|undefined> {
  const raw=await storage.getItemAsync(localRiskKey);
  return raw===null?undefined:decodeLocalDraft(raw);
}
export async function saveLocalDraft(storage:PrivateRiskStorage,form:Form,enabled:string[]):Promise<LocalRiskDraft> {
  const clean=localDraft(form,enabled);
  await storage.setItemAsync(localRiskKey,JSON.stringify(clean));
  return clean;
}
export async function clearLocalDraft(storage:PrivateRiskStorage):Promise<void> {
  await storage.deleteItemAsync(localRiskKey);
}
