package org.btcaipro.clockmaplab;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import java.io.ByteArrayInputStream;
import java.util.HashMap;
import java.util.Map;

public final class ClockMapActivity extends Activity {
    WebView web;
    @Override public void onCreate(Bundle b){
        super.onCreate(b);web=new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setAllowFileAccess(false);web.getSettings().setAllowContentAccess(false);
        // Same intercepted local HTTPS context as actual pane; disposable
        // emulator radios are OFF, and every nonlocal request is denied.
        web.getSettings().setBlockNetworkLoads(false);
        web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest request){
                try{
                    android.net.Uri u=request.getUrl();String path=u.getPath();
                    if("https".equals(u.getScheme())&&"appassets.androidplatform.net".equals(u.getHost())&&
                        ("/index.html".equals(path)||"/map.js".equals(path)||"/worker.js".equals(path))){
                        Map<String,String> headers=new HashMap<>();headers.put("Content-Security-Policy","default-src 'none'; script-src 'self'; worker-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'");
                        headers.put("Cache-Control","no-store");
                        return new WebResourceResponse(path.endsWith(".html")?"text/html":"application/javascript","UTF-8",200,"OK",headers,getAssets().open(path.substring(1)));
                    }
                }catch(Exception ignored){}
                return new WebResourceResponse("text/plain","UTF-8",403,"Denied",null,new ByteArrayInputStream(new byte[0]));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
        });
        setContentView(web);web.loadUrl("https://appassets.androidplatform.net/index.html");
    }
    @Override protected void onDestroy(){if(web!=null){web.stopLoading();web.destroy();web=null;}super.onDestroy();}
}
