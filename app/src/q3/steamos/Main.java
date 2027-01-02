package q3.steamos;
import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.List;

/** One button: starts SteamOS, and a choice for the fan. All checks and the switch itself are in /data/steamos/switch.sh. */
public class Main extends Activity {
    private TextView text; private Button start, again; private CheckBox fan; private boolean busy, known;
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout box = new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL); box.setGravity(Gravity.CENTER); box.setPadding(60, 40, 60, 40); box.setBackgroundColor(Color.rgb(20, 28, 44));
        TextView title = new TextView(this); title.setText("SteamOS"); title.setTextSize(34); title.setTextColor(Color.WHITE); title.setGravity(Gravity.CENTER);
        text = new TextView(this); text.setTextSize(20); text.setTextColor(Color.LTGRAY); text.setGravity(Gravity.CENTER); text.setPadding(0, 30, 0, 30);
        start = new Button(this); start.setText("Start SteamOS"); start.setTextSize(26); start.setOnClickListener(v -> run("go"));
        again = new Button(this); again.setText("Check again"); again.setTextSize(16); again.setOnClickListener(v -> run("check"));
        fan = new CheckBox(this); fan.setText("Fan always on full in SteamOS (louder, cooler)"); fan.setTextSize(18); fan.setTextColor(Color.LTGRAY); fan.setPadding(16, 24, 16, 24); fan.setEnabled(false);
        fan.setOnClickListener(v -> choose(fan.isChecked()));
        TextView note = new TextView(this); note.setText("The headset restarts. To come back to Quest OS, restart it again."); note.setTextSize(15); note.setTextColor(Color.GRAY); note.setGravity(Gravity.CENTER); note.setPadding(0, 30, 0, 0);
        box.addView(title); box.addView(text); box.addView(start); box.addView(fan); box.addView(again); box.addView(note); setContentView(box);
    }
    @Override protected void onResume() { super.onResume(); run("check"); choose(null); }
    /** null: what was chosen. An older switch.sh does not know it, then the choice stays gray. */
    private void choose(Boolean full) {
        fan.setEnabled(false);
        new Thread(() -> {
            String said = "";
            if (full != null) ask("fan " + (full ? "full" : "auto"));
            for (String line : ask("fan")) if (line.startsWith("FAN ")) said = line;
            String got = said;
            runOnUiThread(() -> { known = !got.isEmpty(); fan.setChecked(got.equals("FAN full")); fan.setEnabled(known); });
        }).start();
    }
    private static List<String> ask(String what) {
        List<String> lines = new ArrayList<>();
        try {
            Process p = new ProcessBuilder("su", "-c", "sh /data/steamos/switch.sh " + what).redirectErrorStream(true).start(); p.getOutputStream().close();
            BufferedReader in = new BufferedReader(new InputStreamReader(p.getInputStream()));
            for (String line; (line = in.readLine()) != null; ) lines.add(line);
            p.waitFor();
        } catch (Exception e) { }
        return lines;
    }
    private void run(String what) {
        if (busy) return;
        busy = true; start.setEnabled(false); again.setEnabled(false); text.setText(what.equals("go") ? "Checking everything, then starting ..." : "Checking ...");
        boolean full = fan.isChecked(), tell = known && what.equals("go");   // ticked just now: it has to count for this start
        new Thread(() -> {
            if (tell) ask("fan " + (full ? "full" : "auto"));
            String last = "NO The app has no root. Allow it in Magisk.";
            for (String line : ask(what)) if (line.startsWith("OK ") || line.startsWith("NO ")) last = line;
            String got = last;
            runOnUiThread(() -> { boolean ok = got.startsWith("OK "); text.setText(got.substring(3)); text.setTextColor(ok ? Color.rgb(120, 220, 140) : Color.rgb(255, 170, 90)); busy = what.equals("go") && ok; start.setEnabled(ok && !busy); again.setEnabled(!busy); });
        }).start();
    }
}
