package app.autoapply.mobile;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

public final class WorkspaceActivity extends Activity {
    private EditText address;
    private TextView errorMessage;
    private SharedPreferences settings;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        settings = getSharedPreferences("workspace", MODE_PRIVATE);
        String saved = settings.getString("origin", "");
        ScrollView screen = new ScrollView(this);
        screen.setFillViewport(true);
        screen.setOnApplyWindowInsetsListener((view, insets) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            }
            return insets;
        });
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setGravity(Gravity.CENTER_VERTICAL);
        content.setPadding(dp(28), dp(28), dp(28), dp(28));
        screen.addView(content);
        TextView title = label(content, "AutoApply", 34);
        title.setCompoundDrawablesWithIntrinsicBounds(R.drawable.mark, 0, 0, 0);
        title.setCompoundDrawablePadding(dp(12));
        title.setGravity(Gravity.CENTER_VERTICAL);
        title.setTextColor(getColor(R.color.ink));
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setAccessibilityHeading(true);
        TextView intro = label(content, "Connect to your workspace", 22);
        intro.setPadding(0, dp(24), 0, dp(8));
        intro.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        intro.setTextColor(getColor(R.color.ink));
        label(content, "Use the same server and account on your phone and PC to see your applications on both.", 16);
        TextView fieldLabel = label(content, "Workspace address", 16);
        fieldLabel.setPadding(0, dp(28), 0, 0);
        address = new EditText(this);
        address.setId(View.generateViewId());
        fieldLabel.setLabelFor(address.getId());
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setSingleLine(true);
        address.setImeOptions(EditorInfo.IME_ACTION_GO);
        address.setHint("https://");
        address.setText(state == null ? saved : state.getString("draft", saved));
        address.setSelectAllOnFocus(true);
        content.addView(address);
        errorMessage = label(content, "", 15);
        errorMessage.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        errorMessage.setVisibility(View.GONE);
        Button open = new Button(this);
        open.setText("Open dashboard");
        open.setAllCaps(false);
        open.setTextColor(getColor(R.color.on_action));
        open.setBackgroundTintList(ColorStateList.valueOf(getColor(R.color.action)));
        open.setOnClickListener(v -> connect());
        content.addView(open);
        address.setOnEditorActionListener((v, action, event) -> {
            if (action != EditorInfo.IME_ACTION_GO) return false;
            connect();
            return true;
        });
        setContentView(screen);
        if (state == null && !saved.isEmpty()) connect();
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putString("draft", address.getText().toString());
    }

    private TextView label(LinearLayout parent, String text, int sp) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextSize(sp);
        label.setTextColor(getColor(R.color.secondary));
        parent.addView(label);
        return label;
    }

    private int dp(int size) {
        return Math.round(getResources().getDisplayMetrics().density * size);
    }

    private void connect() {
        try {
            String origin = WorkspaceOrigin.parse(address.getText().toString());
            Intent dashboard = new Intent(Intent.ACTION_VIEW, Uri.parse(origin + "/"));
            Bundle tab = new Bundle();
            tab.putBinder("android.support.customtabs.extra.SESSION", null);
            dashboard.putExtras(tab);
            dashboard.putExtra("android.support.customtabs.extra.TITLE_VISIBILITY", 1);
            startActivity(dashboard);
            errorMessage.setVisibility(View.GONE);
            address.setText(origin);
            settings.edit().putString("origin", origin).apply();
        } catch (IllegalArgumentException error) {
            address.requestFocus();
            showError(error.getMessage());
        } catch (ActivityNotFoundException error) {
            showError("Install or enable a web browser to open your workspace.");
        }
    }

    private void showError(String message) {
        errorMessage.setVisibility(View.VISIBLE);
        errorMessage.setText(message);
    }
}
