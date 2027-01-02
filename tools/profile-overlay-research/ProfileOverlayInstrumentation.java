package org.btcaipro.profileoverlayresearch;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityNodeInfo;
import java.lang.reflect.Field;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;

/** Disposable emulator only. All persisted values are explicit synthetic UI input.
 * No network, native acquisition, strategy order, user profile or real signer. */
public final class ProfileOverlayInstrumentation extends Instrumentation {
    static final String PKG="com.btcaipro.app.previewhistory";
    static final String PANE="expo.modules.btclocalanalysis.ClosedAnalysisPane";
    static final String[] LABEL={"参考资金 · USDT","单笔风险上限 · %","单笔最大亏损 · USDT","每个目标最低净盈亏比","累计名义上限 · USDT","名义倍数上限 · ≥1","每侧手续费 · %","每侧不利滑点 · %","全期资金费支出情景 · %","波动分位上限 · %","最多同时有效 · 1–6","有效上限 · 分钟","TP1 减仓 · %","TP2 减仓 · %","TP3 减仓 · %"};
    static final String[] VALUE={"7777.25","1.4","55.5","1.3","9000","1.5","0.07","0.03","0.02","84","3","17","37","33","30"};
    static final String[] FAMILIES={"趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"};
    static final String EXPECTED="{\"capital\":\"7777.25\",\"risk\":\"1.4\",\"cap\":\"55.5\",\"min_rr\":\"1.3\",\"notional\":\"9000\",\"leverage\":\"1.5\",\"fee\":\"0.07\",\"slip\":\"0.03\",\"funding\":\"0.02\",\"max_rank\":\"84\",\"max_active\":3,\"minutes\":17,\"shares\":[37,33,30],\"enabled\":[\"趋势回调\",\"结构突破\"]}";
    static final String NEW=EXPECTED.replace("\"risk\":\"1.4\"","\"risk\":\"1.7\"");
    private Activity activity;
    private UiAutomation ui;
    private boolean upgrade;
    @Override public void onCreate(Bundle b){super.onCreate(b);upgrade=b!=null&&"upgrade".equals(b.getString("phase"));start();}
    static void need(boolean b,String m){if(!b)throw new IllegalStateException(m);}
    static String str(CharSequence s){return s==null?"":s.toString();}
    AccessibilityNodeInfo root(){AccessibilityNodeInfo n=ui.getRootInActiveWindow();return n!=null&&PKG.equals(str(n.getPackageName()))?n:null;}
    interface Pred{boolean check(AccessibilityNodeInfo n);}
    AccessibilityNodeInfo find(AccessibilityNodeInfo n,Pred pred){
        if(n==null)return null;if(n.isVisibleToUser()&&PKG.equals(str(n.getPackageName()))&&pred.check(n))return n;
        for(int i=0;i<n.getChildCount();i++){AccessibilityNodeInfo f=find(n.getChild(i),pred);if(f!=null)return f;}return null;
    }
    AccessibilityNodeInfo label(String s){return find(root(),n->s.equals(str(n.getText()))||s.equals(str(n.getContentDescription())));}
    AccessibilityNodeInfo field(String s){return find(root(),n->n.isEditable()&&s.equals(str(n.getContentDescription())));}
    AccessibilityNodeInfo await(Pred p,String m){
        long end=SystemClock.elapsedRealtime()+20000L;
        while(SystemClock.elapsedRealtime()<end){AccessibilityNodeInfo n=find(root(),p);if(n!=null)return n;SystemClock.sleep(150);}
        throw new IllegalStateException("missing "+m);
    }
    void click(AccessibilityNodeInfo n){
        need(n!=null,"click target");
        for(int i=0;n!=null&&i<8;i++,n=n.getParent())if(n.isClickable()&&n.isEnabled()){need(n.performAction(AccessibilityNodeInfo.ACTION_CLICK),"click refused");SystemClock.sleep(250);return;}
        throw new IllegalStateException("no actionable target");
    }
    void tap(String s){click(await(n->s.equals(str(n.getText()))||s.equals(str(n.getContentDescription())),s));}
    boolean scroll(boolean forward){
        AccessibilityNodeInfo n=find(root(),x->x.isScrollable());
        return n!=null&&n.performAction(forward?AccessibilityNodeInfo.ACTION_SCROLL_FORWARD:AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
    }
    void top(){for(int i=0;i<40&&scroll(false);i++)SystemClock.sleep(100);}
    AccessibilityNodeInfo visible(Pred p,String name){
        for(int i=0;i<40;i++){
            AccessibilityNodeInfo n=find(root(),p);if(n!=null)return n;
            if(!scroll(true)){SystemClock.sleep(300);n=find(root(),p);if(n!=null)return n;break;}
            SystemClock.sleep(180);
        }
        throw new IllegalStateException("scroll could not find "+name);
    }
    void setField(String label,String value){
        AccessibilityNodeInfo n=visible(x->x.isEditable()&&label.equals(str(x.getContentDescription())),label);
        Bundle b=new Bundle();b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value);
        need(n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,b),"input failed "+label);
        await(x->x.isEditable()&&label.equals(str(x.getContentDescription()))&&value.equals(str(x.getText())),label);
    }
    void checkField(String label,String value){AccessibilityNodeInfo n=visible(x->x.isEditable()&&label.equals(str(x.getContentDescription())),label);need(value.equals(str(n.getText())),"saved field mismatch "+label);}
    void tab(String name,String evidence){tap(name);top();await(n->evidence.equals(str(n.getText())),evidence);}
    void openRisk(){tab("策略","策略中心");top();tap("设置本地参考方案");}
    void dialog(String title,String positive){
        await(n->title.equals(str(n.getText())),title);
        AccessibilityNodeInfo b=await(n->positive.equals(str(n.getText()))&&str(n.getClassName()).contains("Button"),positive);
        click(b);
    }
    void save(){
        click(visible(n->"保存草稿".equals(str(n.getText())),"保存草稿"));
        dialog("保存本地参考方案","保存草稿");
        await(n->"已保存本地参考方案。真实策略尚未开放。".equals(str(n.getText())),"saved");
    }
    void assertTheme(boolean set){
        tab("设置","设置");visible(x->"外观".equals(str(x.getText())),"外观");AccessibilityNodeInfo n=visible(x->"浅色".equals(str(x.getText()))||"浅色".equals(str(x.getContentDescription())),"浅色");
        if(set)click(n);
        await(x->("浅色".equals(str(x.getText()))||"浅色".equals(str(x.getContentDescription())))&&(x.isChecked()||x.isSelected()||(x.getParent()!=null&&(x.getParent().isChecked()||x.getParent().isSelected()))),"浅色选中");
    }
    void riskOld(){
        openRisk();for(int i=0;i<LABEL.length;i++)setField(LABEL[i],VALUE[i]);
        for(String family:FAMILIES){AccessibilityNodeInfo n=visible(x->family.equals(str(x.getText()))||family.equals(str(x.getContentDescription())),family);
            if(family.equals("趋势回调")||family.equals("结构突破"))click(n);}
        save();
    }
    void riskVerifyAndChange(){
        openRisk();for(int i=0;i<LABEL.length;i++)checkField(LABEL[i],VALUE[i]);
        for(String f:FAMILIES){
            AccessibilityNodeInfo n=visible(x->f.equals(str(x.getText()))||f.equals(str(x.getContentDescription())),f);
            boolean selected=n.isSelected()||(n.getParent()!=null&&n.getParent().isSelected());
            need(selected==(f.equals("趋势回调")||f.equals("结构突破")),"saved family mismatch "+f);
        }
    }
    View findPane(View v){
        if(v.getClass().getName().equals(PANE))return v;
        if(v instanceof ViewGroup){ViewGroup g=(ViewGroup)v;for(int i=0;i<g.getChildCount();i++){View f=findPane(g.getChildAt(i));if(f!=null)return f;}}
        return null;
    }
    static Field field(Class<?> c,String n)throws Exception{Field f=c.getDeclaredField(n);f.setAccessible(true);return f;}
    long nativeProfile(String expected){
        long end=SystemClock.elapsedRealtime()+10000L;IllegalStateException last=null;
        do{try{return nativeProfileOnce(expected);}catch(IllegalStateException e){last=e;SystemClock.sleep(150);}}while(SystemClock.elapsedRealtime()<end);
        throw last==null?new IllegalStateException("native profile unconfirmed"):last;
    }
    long nativeProfileOnce(String expected){
        AtomicReference<Long> actual=new AtomicReference<>();AtomicReference<Throwable> err=new AtomicReference<>();
        runOnMainSync(()->{try{
            View v=findPane(activity.getWindow().getDecorView());need(v!=null&&v.isAttachedToWindow(),"actual native pane missing");
            need(expected.equals(field(v.getClass(),"riskDraft").get(v)),"native explicit profile mismatch");
            actual.set((long)field(v.getClass(),"generation").getInt(v));
        }catch(Throwable t){err.set(t);}});
        if(err.get()!=null)throw new IllegalStateException(err.get());
        return actual.get();
    }
    void analysisOpen(){tab("分析","多周期分析");click(visible(n->"手机本地分析（真实收盘行情）".equals(str(n.getText())),"local analysis entry"));visible(n->"选择已保存方案（独立分析）".equals(str(n.getText())),"explicit profile entry");}
    // Read-only instrumentation, synthetic profile only. Never print the value.
    String nativeSelectionState(String expected){
        AtomicReference<String> state=new AtomicReference<>("unobserved");
        runOnMainSync(()->{try{
            View v=findPane(activity.getWindow().getDecorView());
            if(v==null||!v.isAttachedToWindow()){state.set("pane_absent");return;}
            Object raw=field(v.getClass(),"riskDraft").get(v);
            state.set((expected.equals(raw)?"matches":("".equals(raw)?"empty":"unexpected"))
                    +":generation="+field(v.getClass(),"generation").getInt(v));
        }catch(Throwable e){state.set("inspection_refused:"+e.getClass().getSimpleName());}});
        return state.get();
    }
    String visibleSelectionState(){
        if(label("本次方案已选择。可点击双通道持续实时分析。")!=null)return "selected_note";
        if(label("取消本次参考方案")!=null)return "cancel_action";
        if(label("保存的参考方案已变更或读取失败，请重新选择。")!=null)return "changed_or_read_refused";
        if(label("参考方案读取或校验失败，未选择。")!=null)return "invalid_profile";
        if(label("请先在策略中心保存本地参考方案。")!=null)return "missing_profile";
        if(label("本次实时分析？")!=null)return "dialog_still_visible";
        if(label("选择已保存方案（独立分析）")!=null)return "choose_action";
        return "none_visible";
    }
    void choose(String expected){
        tap("选择已保存方案（独立分析）");dialog("本次实时分析？","使用方案");
        // Same original 20s acceptance budget. Do not repeat confirmation or
        // repair product state. Both native and UI evidence must be present.
        long end=SystemClock.elapsedRealtime()+20000L;
        String last="",nativeState="",uiState="";
        int scrolls=0; long nextScroll=SystemClock.elapsedRealtime()+2000L;
        while(SystemClock.elapsedRealtime()<end){
            nativeState=nativeSelectionState(expected);uiState=visibleSelectionState();
            String pair=nativeState+"|"+uiState;
            if(!pair.equals(last)){
                android.util.Log.i("PROFILE_OVERLAY_DIAG","synthetic_confirm state="+pair);
                last=pair;
            }
            if(nativeState.startsWith("matches:")&&"selected_note".equals(uiState)){
                android.util.Log.i("PROFILE_OVERLAY_DIAG","synthetic_confirm native_match_and_visible_note=true");
                return;
            }
            // If the note was clipped below the confirmation action, reveal it.
            // Read native state regardless of accessibility position; only scroll
            // after exact native confirmation, never to turn a refusal into pass.
            if(nativeState.startsWith("matches:")&&scrolls<4&&SystemClock.elapsedRealtime()>=nextScroll){
                boolean forward=scrolls<2;
                android.util.Log.i("PROFILE_OVERLAY_DIAG","synthetic_confirm scroll="+(forward?"forward":"backward")+" accepted="+scroll(forward));
                scrolls++;nextScroll=SystemClock.elapsedRealtime()+600L;
            }
            SystemClock.sleep(150);
        }
        throw new IllegalStateException("explicit selection unresolved native="+nativeState+" ui="+uiState);
    }
    void verifyNativeAndChange(){
        analysisOpen();nativeProfile("");
        tap("选择已保存方案（独立分析）");dialog("本次实时分析？","取消");nativeProfile("");
        choose(EXPECTED);long before=nativeProfile(EXPECTED);
        top();click(visible(n->"取消本次参考方案".equals(str(n.getText()))||"取消本次参考方案".equals(str(n.getContentDescription())),"cancel action"));await(n->"选择已保存方案（独立分析）".equals(str(n.getText())),"selection cancelled");need(nativeProfile("")>before,"native generation not revoked");
        tab("策略","策略中心");top();
        if(label("设置本地参考方案")!=null)tap("设置本地参考方案");
        top();setField(LABEL[1],"1.7");save();
        analysisOpen();nativeProfile("");choose(NEW);nativeProfile(NEW);
        // No start/market action in this offline UI test.
    }
    @Override public void onStart(){
        Bundle result=new Bundle();Context c=getTargetContext();
        try{
            need(PKG.equals(c.getPackageName()),"disposable package only");
            ui=getUiAutomation();Intent intent=c.getPackageManager().getLaunchIntentForPackage(PKG);need(intent!=null,"launcher");intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity=startActivitySync(intent);
            if(upgrade){assertTheme(false);riskVerifyAndChange();verifyNativeAndChange();}
            else{assertTheme(true);riskOld();}
            result.putString("stream","\nPROFILE_OVERLAY_UI_PASS phase="+(upgrade?"upgrade":"old")+" synthetic=true market=false publication=false\n");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable e){e.printStackTrace();result.putString("stream","\nPROFILE_OVERLAY_UI_REFUSED phase="+(upgrade?"upgrade":"old")+": "+e.getMessage()+"\n");finish(Activity.RESULT_CANCELED,result);}
    }
}
