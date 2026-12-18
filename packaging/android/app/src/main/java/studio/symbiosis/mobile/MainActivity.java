package studio.symbiosis.mobile;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.util.Locale;

/** USB companion. Browsing and downloads stay on the paired Studio endpoint. */
public final class MainActivity extends Activity {
    private static final String ORIGIN = "http://127.0.0.1:8765";
    private static final int PICK = 101;
    private WebView browser;
    private LinearLayout surface;
    private ValueCallback<Uri[]> selection;
    private boolean sr="sr".equals(Locale.getDefault().getLanguage());

    private static boolean local(Uri url) {
        return "http".equals(url.getScheme()) && "127.0.0.1:8765".equals(url.getEncodedAuthority());
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        surface = new LinearLayout(this);
        surface.setOrientation(LinearLayout.VERTICAL);
        surface.setFitsSystemWindows(true);
        setContentView(surface);
        browser = new WebView(this);
        WebSettings settings = browser.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager.getInstance().setAcceptThirdPartyCookies(browser, false);
        browser.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return !local(req.getUrl());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                if (local(req.getUrl())) return null;
                return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError error) {
                if (req.isForMainFrame()) offline();
            }
        });
        browser.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (selection != null) selection.onReceiveValue(null);
                selection = callback;
                Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*");
                picker.addCategory(Intent.CATEGORY_OPENABLE);
                picker.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE);
                startActivityForResult(picker,PICK);
                return true;
            }
        });
        browser.setDownloadListener((url,ua,disposition,mime,size) -> {
            Uri uri = Uri.parse(url);
            if (!local(uri) || !uri.getPath().matches("/studio/files/[a-f0-9]{32}\\.[a-z0-9]+")) return;
            String cookie = CookieManager.getInstance().getCookie(ORIGIN);
            if (cookie == null) return;
            String name = "symbiosis-" + uri.getLastPathSegment();
            DownloadManager.Request request = new DownloadManager.Request(uri);
            request.addRequestHeader("Cookie",cookie);
            request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            request.setDestinationInExternalFilesDir(this,Environment.DIRECTORY_DOWNLOADS,name);
            try {
                getSystemService(DownloadManager.class).enqueue(request);
            } catch (RuntimeException ex) {
                Toast.makeText(this,"Download failed / Preuzimanje nije uspelo", Toast.LENGTH_LONG).show();
            }
        });
        connect();
    }

    private void connect() {
        surface.removeAllViews();
        surface.addView(browser,new LinearLayout.LayoutParams(-1,-1));
        browser.loadUrl(ORIGIN+"/?pair");
    }

    private void offline() {
        surface.removeAllViews();
        TextView help=new TextView(this);
        help.setTextSize(19);
        help.setPadding(44,100,44,56);
        help.setText("Symbiosis Migration Studio\n\n"+(sr?
            "Pokreni Studio na računaru. Poveži telefon preko USB-a i pokreni komandu na računaru.":
            "Start Studio on your computer. Connect this phone by USB and run the command on your computer.")+
            "\n\nadb reverse tcp:8765 tcp:8765");
        surface.addView(help);
        Button retry=new Button(this);
        retry.setText(sr?"Poveži ponovo":"Reconnect");
        retry.setOnClickListener(v -> connect());
        surface.addView(retry);
        Button language=new Button(this);
        language.setText("EN / RS");
        language.setOnClickListener(v -> {sr=!sr; offline();});
        surface.addView(language);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request,result,data);
        if (request!=PICK || selection==null) return;
        Uri[] files=null;
        if (result==RESULT_OK && data!=null) {
            if (data.getClipData()!=null) {
                int count=data.getClipData().getItemCount();
                files=new Uri[count];
                for(int i=0;i<count;i++)files[i]=data.getClipData().getItemAt(i).getUri();
            } else if (data.getData()!=null) files=new Uri[]{data.getData()};
        }
        selection.onReceiveValue(files);
        selection=null;
    }

    @Override protected void onDestroy() {
        if(selection!=null)selection.onReceiveValue(null);
        surface.removeAllViews();
        browser.destroy();
        super.onDestroy();
    }
}
