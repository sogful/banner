package cat.soggy.banner;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/*//////////////////////////////////////////////////////////////////////*/

public class boot extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (context.getSharedPreferences("connection", Context.MODE_PRIVATE).getBoolean("enabled", false)) {
            context.startForegroundService(new Intent(context, mobile.class));
        }
    }
}
