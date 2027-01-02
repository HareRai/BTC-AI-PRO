import { useCallback, useEffect, useState, useRef } from "react";
import { Alert, AppState, Platform, Pressable, Text, type ViewProps } from "react-native";
import { requireNativeView, requireOptionalNativeModule } from "expo";
import { useFocusEffect } from "expo-router";
import { useTheme } from "./theme";
import * as SecureStore from "expo-secure-store";
import { ExplicitProfileSelection } from "./explicitProfileSelection";

const module = Platform.OS === "android" ? requireOptionalNativeModule<{available(): boolean}>("BtcLocalAnalysis") : null;
let NativePane: ReturnType<typeof requireNativeView<ViewProps & {dark: boolean; riskDraft: string}>> | undefined;
try {
  if (module?.available()) NativePane = requireNativeView<ViewProps & {dark: boolean; riskDraft: string}>("BtcLocalAnalysis");
} catch { /* Ordinary app builds without assets keep the existing backend path. */ }

export function LocalClosedAnalysis() {
  const { colors, colorScheme } = useTheme();
  const [opened, setOpened] = useState(false);
  const [riskDraft,setRiskDraft]=useState("");
  const [riskNote,setRiskNote]=useState("");
  const epoch=useRef(0);
  const selection=useRef<ExplicitProfileSelection | null>(null);
  if (!selection.current) selection.current=new ExplicitProfileSelection();
  function clearRisk(){epoch.current++;selection.current?.revoke();setRiskDraft("");setRiskNote("");}
  async function chooseRisk(){
    const id=++epoch.current, gate=selection.current!;
    setRiskDraft("");setRiskNote("");
    const first=await gate.begin(SecureStore);
    if(epoch.current!==id)return;
    if(first.status!=="confirm"){
      if(first.status!=="stale")setRiskNote(first.status==="missing"?"请先在策略中心保存本地参考方案。":"参考方案读取或校验失败，未选择。");
      return;
    }
    const token=first.token;
    Alert.alert("本次实时分析？","仅在本机使用已保存的参考资金和风险限制进行独立实时分析；不发布可执行策略单，也不访问交易账户。",[
      {text:"取消",style:"cancel",onPress:()=>gate.cancel(token)},
      {text:"使用方案",onPress:()=>{void gate.confirm(SecureStore,token).then(result=>{
        if(epoch.current!==id)return;
        if(result.status==="selected"){
          setRiskDraft(result.riskDraft);setRiskNote("本次方案已选择。可点击双通道持续实时分析。");
        }else if(result.status!=="stale"){
          setRiskDraft("");setRiskNote("保存的参考方案已变更或读取失败，请重新选择。");
        }
      });}}
    ],{cancelable:true,onDismiss:()=>gate.cancel(token)});
  }
  const [focused, setFocused] = useState(false);
  const [active, setActive] = useState(AppState.currentState === "active");
  useFocusEffect(useCallback(() => {
    setFocused(true);
    return () => { setFocused(false); setOpened(false); clearRisk(); };
  }, []));
  useEffect(() => {
    const sub = AppState.addEventListener("change", s => {
      setActive(s === "active");
      if (s !== "active") {setOpened(false);clearRisk();}
    });
    return () => sub.remove();
  }, []);
  if (!NativePane) return null;
  return <>
    <Pressable accessibilityRole="button" onPress={() => {clearRisk();setOpened(v => !v);}}
      style={{ minHeight: 48, padding: 14, backgroundColor: colors.surface, borderRadius: 10 }}>
      <Text style={{ color: colors.accent }}>{opened ? "关闭本地收盘观察" : "手机本地分析（真实收盘行情）"}</Text>
    </Pressable>
    {opened && focused && active && <>
      <Text style={{ color: colors.warning, lineHeight: 24 }}>本地收盘观察及前台持续实时分析；独立核验后显示八周期和六类策略结论，尚未开放真实策略单。实时价格由原主界面行情通道独立提供。</Text>
      <Pressable accessibilityRole="button" onPress={()=>riskDraft?clearRisk():void chooseRisk()}
        style={{minHeight:46,padding:12,backgroundColor:colors.surface,borderRadius:10}}>
        <Text style={{color:colors.accent}}>{riskDraft?"取消本次参考方案":"选择已保存方案（独立分析）"}</Text>
      </Pressable>
      {!!riskNote&&<Text style={{color:colors.muted}}>{riskNote}</Text>}
      <NativePane riskDraft={riskDraft} dark={colorScheme === "dark"} style={{ height: 680, width: "100%" }} />
    </>}
  </>;
}

