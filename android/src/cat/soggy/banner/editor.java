package cat.soggy.banner;

import android.app.Activity;
import android.os.Bundle;
import android.content.SharedPreferences;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import java.util.Collections;

/*//////////////////////////////////////////////////////////////////////*/

public class editor extends Activity {
    private WebView view;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        SharedPreferences settings = getSharedPreferences("connection", MODE_PRIVATE);
        String endpoint = settings.getString("endpoint", "").replaceAll("/+$", "");
        String token = settings.getString("token", "");
        if (!endpoint.startsWith("https://") || token.isEmpty()) {
            finish();
            return;
        }
        view = new WebView(this);
        view.getSettings().setJavaScriptEnabled(true);
        view.getSettings().setDomStorageEnabled(true);
        view.setWebViewClient(new WebViewClient());
        FrameLayout layout = new FrameLayout(this);
        layout.setOnApplyWindowInsetsListener((target, insets) -> {
            target.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        layout.addView(view, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(layout);
        view.loadUrl(endpoint + "/editor", Collections.singletonMap("Authorization", "Bearer " + token));
    }

    @Override
    protected void onDestroy() {
        if (view != null) view.destroy();
        super.onDestroy();
    }
}
