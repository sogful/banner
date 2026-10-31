package cat.soggy.banner;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.text.InputType;
import android.text.method.PasswordTransformationMethod;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/*//////////////////////////////////////////////////////////////////////*/

public class main extends Activity {
    private final Handler handler = new Handler();
    private SharedPreferences settings;
    private TextView status;
    private EditText endpoint;
    private EditText token;
    private final Runnable refresh = new Runnable() {
        public void run() {
            status.setText(settings.getString("result", "Stopped"));
            handler.postDelayed(this, 5000);
        }
    };

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        settings = getSharedPreferences("connection", MODE_PRIVATE);
        String address = getIntent().getStringExtra("endpoint");
        String secret = getIntent().getStringExtra("token");
        if (address != null && secret != null) {
            settings.edit().putString("endpoint", address).putString("token", secret).apply();
        }
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int padding = Math.round(24 * getResources().getDisplayMetrics().density);
        layout.setPadding(padding, padding, padding, padding);
        TextView title = new TextView(this);
        title.setText("banner");
        title.setTextSize(28);
        layout.addView(title);
        status = new TextView(this);
        status.setTextSize(16);
        status.setPadding(0, padding, 0, padding);
        layout.addView(status);
        endpoint = new EditText(this);
        endpoint.setHint("Worker URL");
        endpoint.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        endpoint.setSingleLine(true);
        endpoint.setText(settings.getString("endpoint", ""));
        layout.addView(endpoint);
        token = new EditText(this);
        token.setHint("Mobile token");
        token.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setSingleLine(true);
        token.setTransformationMethod(PasswordTransformationMethod.getInstance());
        token.setText(settings.getString("token", ""));
        layout.addView(token);
        Button start = new Button(this);
        start.setText("Start");
        start.setOnClickListener(view -> start());
        layout.addView(start);
        Button stop = new Button(this);
        stop.setText("Stop");
        stop.setOnClickListener(view -> {
            settings.edit().putBoolean("enabled", false).putString("result", "Stopped").apply();
            stopService(new Intent(this, mobile.class));
            status.setText("Stopped");
        });
        layout.addView(stop);
        Button draw = new Button(this);
        draw.setText("Draw");
        draw.setOnClickListener(view -> startActivity(new Intent(this, editor.class)));
        layout.addView(draw);
        setContentView(layout);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        if (getIntent().getBooleanExtra("start", false)) start();
    }

    private void start() {
        String address = endpoint.getText().toString().trim();
        String secret = token.getText().toString().trim();
        if (!address.startsWith("https://") || secret.isEmpty()) {
            status.setText("Enter a Worker URL and mobile token");
            return;
        }
        settings.edit().putString("endpoint", address).putString("token", secret)
            .putBoolean("enabled", true).putString("result", "Starting").apply();
        startForegroundService(new Intent(this, mobile.class));
    }

    @Override
    protected void onResume() {
        super.onResume();
        handler.post(refresh);
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(refresh);
        super.onPause();
    }
}
