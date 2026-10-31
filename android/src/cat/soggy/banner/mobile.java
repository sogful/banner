package cat.soggy.banner;

import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.PowerManager;
import org.json.JSONObject;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/*//////////////////////////////////////////////////////////////////////*/

public class mobile extends Service {
    private final Handler handler = new Handler();
    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private SharedPreferences settings;
    private boolean wasactive;
    private boolean wasconnected;
    private long lastsent;
    private boolean stopped;
    private ConnectivityManager connectivity;
    private final Runnable tick = new Runnable() {
        public void run() {
            refresh();
        }
    };
    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            refresh();
        }
    };
    private final ConnectivityManager.NetworkCallback connection = new ConnectivityManager.NetworkCallback() {
        @Override
        public void onAvailable(Network available) {
            connectionchanged();
        }
        @Override
        public void onLost(Network lost) {
            connectionchanged();
        }
        @Override
        public void onCapabilitiesChanged(Network available, NetworkCapabilities capabilities) {
            connectionchanged();
        }
    };

    @Override
    public void onCreate() {
        super.onCreate();
        settings = getSharedPreferences("connection", MODE_PRIVATE);
        NotificationManager notifications = getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel("quietpresence", "Banner presence", NotificationManager.IMPORTANCE_MIN);
        channel.setSound(null, null);
        channel.enableVibration(false);
        channel.setShowBadge(false);
        notifications.createNotificationChannel(channel);
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, main.class), PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(this, "quietpresence")
            .setContentTitle("banner").setContentText("Presence running")
            .setSmallIcon(cat.soggy.banner.R.drawable.status).setContentIntent(open)
            .setOnlyAlertOnce(true).setOngoing(true).build();
        startForeground(1, notification);
        IntentFilter filter = new IntentFilter();
        filter.addAction(Intent.ACTION_SCREEN_ON);
        filter.addAction(Intent.ACTION_SCREEN_OFF);
        filter.addAction(Intent.ACTION_USER_PRESENT);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(receiver, filter);
        connectivity = getSystemService(ConnectivityManager.class);
        connectivity.registerDefaultNetworkCallback(connection);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startid) {
        if (!settings.getBoolean("enabled", false)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        refresh();
        return START_STICKY;
    }

    private boolean active() {
        return getSystemService(PowerManager.class).isInteractive()
            && !getSystemService(KeyguardManager.class).isKeyguardLocked();
    }

    private boolean connected() {
        NetworkCapabilities capabilities = connectivity.getNetworkCapabilities(connectivity.getActiveNetwork());
        return capabilities != null && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }

    private void connectionchanged() {
        handler.post(() -> {
            if (connected() != wasconnected) refresh();
        });
    }

    private void refresh() {
        if (stopped) return;
        handler.removeCallbacks(tick);
        boolean current = active();
        boolean available = connected();
        long now = System.currentTimeMillis();
        boolean changed = current != wasactive || available != wasconnected;
        if (current || wasactive) settings.edit().putLong("lastactive", now).apply();
        wasactive = current;
        wasconnected = available;
        if (available && (changed || now - lastsent >= 30000)) {
            lastsent = now;
            send();
        } else if (!available) settings.edit().putString("result", "Offline - no connection").apply();
        handler.postDelayed(tick, 120000);
    }

    private void send() {
        network.execute(() -> {
            HttpURLConnection request = null;
            try {
                JSONObject body = new JSONObject();
                body.put("active", !stopped && active());
                body.put("connected", !stopped && connected());
                body.put("lastactive", settings.getLong("lastactive", 0));
                String endpoint = settings.getString("endpoint", "").replaceAll("/+$", "");
                request = (HttpURLConnection) new URL(endpoint + "/mobile").openConnection();
                request.setRequestMethod("POST");
                request.setConnectTimeout(15000);
                request.setReadTimeout(45000);
                request.setRequestProperty("Authorization", "Bearer " + settings.getString("token", ""));
                request.setRequestProperty("Content-Type", "application/json");
                request.setDoOutput(true);
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                request.setFixedLengthStreamingMode(bytes.length);
                try (java.io.OutputStream output = request.getOutputStream()) {
                    output.write(bytes);
                }
                int code = request.getResponseCode();
                if (code != 200) throw new Exception("HTTP " + code);
                java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream();
                try (InputStream input = request.getInputStream()) {
                    byte[] buffer = new byte[1024];
                    int count;
                    while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
                }
                JSONObject result = new JSONObject(output.toString("UTF-8"));
                String error = result.isNull("error") ? "" : result.optString("error");
                String label = error.isEmpty() ? "Running - " + result.getString("status") : error;
                settings.edit().putString("result", label).apply();
                android.util.Log.i("banner", label);
            } catch (Exception error) {
                settings.edit().putString("result", "Connection failed: " + error.getMessage()).apply();
                android.util.Log.w("banner", "Connection failed", error);
                if (!stopped) {
                    handler.removeCallbacks(tick);
                    handler.postDelayed(tick, 60000);
                }
            } finally {
                if (request != null) request.disconnect();
            }
        });
    }

    @Override
    public void onDestroy() {
        stopped = true;
        handler.removeCallbacksAndMessages(null);
        unregisterReceiver(receiver);
        connectivity.unregisterNetworkCallback(connection);
        if (connected()) send();
        network.shutdown();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
