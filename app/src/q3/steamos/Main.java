package q3.steamos;
import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.InputStreamReader;

/** One button: starts SteamOS. All checks and the switch itself are in /data/steamos/switch.sh. */
public class Main extends Activity {
    private TextView text; private Button start, again; private boolean busy;
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout box = new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL); box.setGravity(Gravity.CENTER); box.setPadding(60, 40, 60, 40); box.setBackgroundColor(Color.rgb(20, 28, 44));
        TextView title = new TextView(this); title.setText("SteamOS"); title.setTextSize(34); title.setTextColor(Color.WHITE); title.setGravity(Gravity.CENTER);
        text = new TextView(this); text.setTextSize(20); text.setTextColor(Color.LTGRAY); text.setGravity(Gravity.CENTER); text.setPadding(0, 30, 0, 30);
        start = new Button(this); start.setText("Start SteamOS"); start.setTextSize(26); start.setOnClickListener(v -> run("go"));
        again = new Button(this); again.setText("Check again"); again.setTextSize(16); again.setOnClickListener(v -> run("check"));
        TextView note = new TextView(this); note.setText("The headset restarts. To come back to Quest OS, restart it again."); note.setTextSize(15); note.setTextColor(Color.GRAY); note.setGravity(Gravity.CENTER); note.setPadding(0, 30, 0, 0);
        box.addView(title); box.addView(text); box.addView(start); box.addView(again); box.addView(note); setContentView(box);
    }
    @Override protected void onResume() { super.onResume(); run("check"); }
    private void run(String what) {
        if (busy) return;
        busy = true; start.setEnabled(false); again.setEnabled(false); text.setText(what.equals("go") ? "Checking everything, then starting ..." : "Checking ...");
        new Thread(() -> {
            String last = "NO The app has no root. Allow it in Magisk.";
            try {
                Process p = new ProcessBuilder("su", "-c", "sh /data/steamos/switch.sh " + what).redirectErrorStream(true).start(); p.getOutputStream().close();
                BufferedReader in = new BufferedReader(new InputStreamReader(p.getInputStream()));
                for (String line; (line = in.readLine()) != null; ) if (line.startsWith("OK ") || line.startsWith("NO ")) last = line;
                p.waitFor();
            } catch (Exception e) { }
            String got = last;
            runOnUiThread(() -> { boolean ok = got.startsWith("OK "); text.setText(got.substring(3)); text.setTextColor(ok ? Color.rgb(120, 220, 140) : Color.rgb(255, 170, 90)); busy = what.equals("go") && ok; start.setEnabled(ok && !busy); again.setEnabled(!busy); });
        }).start();
    }
}
