package fr.openbridge.companion;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * Receives openbridge://pair links (the QR code shown by OpenBridge on the PC, opened by the camera app or a QR
 * scanner) and hands them to the one Companion screen, so a scan never opens a second copy of the app inside the
 * camera's task. No UI of its own.
 */
public class PairLinkActivity extends Activity {
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        Intent i = new Intent(this, MainActivity.class).setAction(Intent.ACTION_VIEW).setData(getIntent().getData())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        startActivity(i);
        finish();
    }
}
