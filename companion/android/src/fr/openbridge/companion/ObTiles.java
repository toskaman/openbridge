package fr.openbridge.companion;

import android.content.Intent;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/** Quick Settings tiles: Ask OpenBridge (opens voice) and Bridge relay (pause/resume scans). API 24+. */
public final class ObTiles {
    private ObTiles() { }

    public static class Ask extends TileService {
        @Override public void onStartListening() {
            super.onStartListening();
            Tile t = getQsTile();
            if (t == null) return;
            if (BgPrefs.get(this, BgPrefs.KEY_USER_QUIT, false)) {
                t.setState(Tile.STATE_INACTIVE);
                t.updateTile();
            }
        }

        @Override public void onClick() {
            try {
                CompanionExit.onUserLaunch(this);
                Intent i = new Intent(this, MainActivity.class)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                startActivityAndCollapse(i);
            } catch (Exception ignored) { }
        }
    }

    public static class Relay extends TileService {
        @Override public void onStartListening() {
            super.onStartListening();
            refresh();
        }

        @Override public void onClick() {
            try {
                boolean wasQuit = BgPrefs.get(this, BgPrefs.KEY_USER_QUIT, false);
                if (wasQuit) CompanionExit.onUserLaunch(this);
                RelayServer r = RelayServer.get(this, null);
                boolean target = wasQuit || !r.ownerEnabled();
                if (!wasQuit && target) CompanionExit.onUserLaunch(this);
                r.setOwnerEnabled(target);
                L.init(this);
                Tile t = getQsTile();
                if (t != null) {
                    boolean on = r.ownerEnabled();
                    t.setState(on ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
                    t.setSubtitle(L.t(on ? "Scans on" : "Scans off"));
                    t.updateTile();
                }
            } catch (Exception ignored) { }
        }

        private void refresh() {
            try {
                Tile t = getQsTile();
                if (t == null) return;
                L.init(this);
                if (BgPrefs.get(this, BgPrefs.KEY_USER_QUIT, false)) {
                    t.setState(Tile.STATE_INACTIVE);
                    t.setSubtitle(L.t("Stopped"));
                    t.updateTile();
                    return;
                }
                RelayServer r = RelayServer.get(this, null);
                boolean on = r.ownerEnabled();
                t.setState(on ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
                t.setSubtitle(L.t(on ? "Scans on" : "Scans off"));
                t.updateTile();
            } catch (Exception ignored) { }
        }
    }
}
