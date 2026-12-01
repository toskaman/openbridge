package fr.openbridge.companion;

import android.content.Intent;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/** Quick Settings tiles: Ask OpenBridge (opens voice) and Bridge relay (pause/resume scans). API 24+. */
public final class ObTiles {
    private ObTiles() { }

    public static class Ask extends TileService {
        @Override public void onClick() {
            try {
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
                RelayServer r = RelayServer.get(this, null);
                r.setOwnerEnabled(!r.ownerEnabled());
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
                L.init(this);
                RelayServer r = RelayServer.get(this, null);
                Tile t = getQsTile();
                if (t == null) return;
                boolean on = r.ownerEnabled();
                t.setState(on ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
                t.setSubtitle(L.t(on ? "Scans on" : "Scans off"));
                t.updateTile();
            } catch (Exception ignored) { }
        }
    }
}
