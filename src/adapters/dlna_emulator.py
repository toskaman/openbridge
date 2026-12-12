"""DLNA MediaRenderer emulator: the same read/write/command surface as DlnaTransport, so the adapter,
the tests and the demos run before the hardware arrives. Keep it faithful: copy the renderer's real
delays and quirks here as you learn them."""
import copy

from src.adapters.dlna import DlnaError


class DlnaEmulator:
    def __init__(self, **state):
        self.state = {'player_state': 'PLAYING', 'volume': 30, 'muted': 'off',
                      'title': 'Emulated track', 'position_s': 12.0, 'duration_s': 180.0}
        self.state.update(state)
        self.history = []          # every write and command, for tests and demos
        self.drop_writes = False   # simulate a renderer that acknowledges but does not change
        self.defer_reads = 0       # simulate a slow renderer (stale reads before the write applies)
        self.no_renderer = False   # simulate a renderer without RenderingControl (no volume/mute)
        self.no_media = False      # simulate an empty AVTransport (commands are refused)
        self._pending = []

    def _apply_write(self, name, value):
        self.state['muted' if name == 'mute' else name] = value

    def read(self):
        still = []
        for remaining, name, value in self._pending:
            if remaining <= 0:
                self._apply_write(name, value)
            else:
                still.append((remaining - 1, name, value))
        self._pending = still
        out = copy.deepcopy(self.state)
        if self.no_renderer:
            out.pop('volume', None)
            out.pop('muted', None)
        return out

    def write(self, name, value):
        self.history.append(('write', name, value))
        if self.no_renderer:
            raise DlnaError('the renderer has no RenderingControl service')
        if self.drop_writes:
            return
        if self.defer_reads > 0:
            self._pending.append((self.defer_reads, name, value))
        else:
            self._apply_write(name, value)

    def command(self, name, value=None):
        self.history.append(('command', name, value))
        if self.drop_writes:
            return
        if name == 'load':
            import urllib.parse as _up
            base = _up.urlsplit(str(value or '')).path.rsplit('/', 1)[-1]
            self.state.update(player_state='PLAYING',
                              title=_up.unquote(base).rsplit('.', 1)[0][:120] or 'Loaded media',
                              position_s=0.0)
            return
        if self.no_media:
            raise DlnaError('no media on this renderer')
        if name == 'play':
            self.state['player_state'] = 'PLAYING'
        elif name == 'pause':
            self.state['player_state'] = 'PAUSED_PLAYBACK'
        elif name == 'stop':
            self.state['player_state'] = 'STOPPED'
            self.state['position_s'] = 0.0
        elif name in ('next', 'previous'):
            self.state['position_s'] = 0.0


if __name__ == '__main__':
    emu = DlnaEmulator()
    print('DLNA emulator state:', emu.read())
