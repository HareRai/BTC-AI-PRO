import { Alert, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { useEffect, useRef, useState } from "react";
import * as SecureStore from "expo-secure-store";
import { fields, names, type Form } from "./strategy";
import { clearLocalDraft, loadLocalDraft, saveLocalDraft } from "./localRiskSettings";
import { themedStyles, useTheme } from "./theme";

/** Local reference settings only. No backend request, account or strategy activation. */
export function LocalRiskDraftPanel() {
  const { colors }=useTheme();
  const s=useStyles();
  const [opened,open]=useState(false);
  const [form,set]=useState<Form>({});
  const [enabled,select]=useState<string[]>([]);
  const [message,show]=useState("");
  const [busy,working]=useState(false);
  const sequence=useRef(0),inFlight=useRef(false),alive=useRef(true);
  useEffect(()=>{
    alive.current=true;
    const id=++sequence.current;
    loadLocalDraft(SecureStore).then(d=>{
      if(alive.current&&sequence.current===id&&d){set(d.form);select(d.enabled);show("已载入本地草稿，未启用策略");}
    }).catch(()=>{if(alive.current&&sequence.current===id)show("本地方案读取失败，不能启用。");});
    return ()=>{alive.current=false;sequence.current++;};
  },[]);
  async function change(remove=false){
    if(inFlight.current)return;
    inFlight.current=true;working(true);const id=++sequence.current;
    try{
      if(remove){
        await clearLocalDraft(SecureStore);
        if(alive.current&&sequence.current===id){set({});select([]);show("已清除本地方案。");}
      }else{
        await saveLocalDraft(SecureStore,form,enabled);
        if(alive.current&&sequence.current===id)show("已保存本地参考方案。真实策略尚未开放。");
      }
    }catch(e){
      if(alive.current&&sequence.current===id)show(e instanceof Error?e.message:"本地方案保存失败");
    }finally{
      inFlight.current=false;
      if(alive.current)working(false);
    }
  }
  return <View style={s.card}>
    <Text style={s.title}>手机本地风险方案</Text>
    <Text style={s.note}>可预先填写模拟参考资金及风险限制，只有你明确配置后才可用于后续校验。不连接交易账户，不需要密钥，不会发送给交易所或外部AI。现在不能生成真实策略单。</Text>
    <Pressable accessibilityRole="button" onPress={()=>open(v=>!v)} style={s.button}>
      <Text style={s.link}>{opened?"收起风险设置":"设置本地参考方案"}</Text>
    </Pressable>
    {opened&&<>
      <Text style={s.note}>百分数填1表示1%；费用与滑点是手动情景假设，名义倍数不代表强平价。没有默认值。</Text>
      {(Object.keys(fields) as (keyof Form)[]).map(k=>
        <View key={k}><Text style={s.note}>{fields[k][0]}</Text>
          <TextInput accessibilityLabel={fields[k][0]} editable={!busy} style={s.input} placeholderTextColor={colors.muted}
            placeholder="未设置" maxLength={19} keyboardType="decimal-pad" value={form[k]??""}
            onChangeText={v=>{sequence.current++;set(f=>({...f,[k]:v}));show("");}}/>
        </View>)}
      <Text style={s.note}>允许的策略 · 至少选一项</Text>
      <View style={s.row}>{names.map(name=><Pressable key={name} accessibilityRole="button"
        accessibilityState={{selected:enabled.includes(name),disabled:busy}} disabled={busy}
        onPress={()=>{sequence.current++;select(a=>a.includes(name)?a.filter(x=>x!==name):[...a,name]);show("");}}
        style={[s.button,enabled.includes(name)&&{backgroundColor:colors.selected}]}>
        <Text style={s.link}>{name}</Text></Pressable>)}</View>
      <View style={s.row}>
        <Pressable accessibilityRole="button" disabled={busy} style={s.button}
          onPress={()=>Alert.alert("保存本地参考方案","仅保存于本机，未启动真实策略。",[
            {text:"取消",style:"cancel"},{text:"保存草稿",onPress:()=>void change()}])}>
          <Text style={s.link}>保存草稿</Text>
        </Pressable>
        <Pressable accessibilityRole="button" disabled={busy} style={s.button}
          onPress={()=>Alert.alert("清除本地方案","不会更改后端配置或历史。",[
            {text:"取消",style:"cancel"},{text:"清除",style:"destructive",onPress:()=>void change(true)}])}>
          <Text style={s.link}>清除草稿</Text>
        </Pressable>
      </View>
    </>}
    {!!message&&<Text accessibilityLiveRegion="polite" style={s.note}>{message}</Text>}
  </View>;
}
const useStyles=themedStyles(colors=>StyleSheet.create({
  card:{padding:14,gap:10,borderRadius:14,backgroundColor:colors.surface,borderWidth:1,borderColor:colors.border},
  title:{fontSize:18,fontWeight:"700",color:colors.text},
  note:{fontSize:14,lineHeight:22,color:colors.muted},
  button:{minHeight:46,padding:12,borderRadius:10,backgroundColor:colors.control},
  link:{fontSize:15,color:colors.accent},
  input:{color:colors.text,fontSize:16,padding:12,backgroundColor:colors.input,borderRadius:10,minHeight:48},
  row:{flexDirection:"row",flexWrap:"wrap",gap:8}
}));
