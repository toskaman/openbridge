"""Google Cast: emulator. It speaks the same three-method transport as the real device, so the adapter,
the tests and the demos run before a Chromecast, Google TV or Nest Audio is available. Make it faithful:
copy the real device's delays and quirks here as you learn them."""
import copy


class CastEmulator:
    def __init__(self, playlist=('Song one', 'Song two'), **state):
        self.playlist = [str(title)[:80] for title in playlist]
        self.track = 0
        self.state = {'app': 'Default Media Receiver', 'player_state': 'PLAYING', 'volume': 40,
                      'muted': 'off', 'title': self.playlist[0] if self.playlist else '',
                      'artist': 'Emulated artist', 'position_s': 12, 'duration_s': 180}
        self.state.update(state)
        self.history = []          # every write and command, for tests and demos
        self.drop_writes = False   # simulate a device that acknowledges but does not change
        self.defer_reads = 0       # simulate a slow audio group: stale reads before the write applies
        self.no_media = not self.playlist
        self._pending = []

    def _apply_write(self, name, value):
        if name == 'volume':
            self.state['volume'] = value
        elif name == 'mute':
            self.state['muted'] = value

    def read(self):
        still = []
        for remaining, name, value in self._pending:
            if remaining <= 0:
                self._apply_write(name, value)
            else:
                still.append((remaining - 1, name, value))
        self._pending = still
        doc = copy.deepcopy(self.state)
        if self.no_media or (doc.get('player_state') in ('IDLE', 'STOPPED') and not doc.get('title')):
            doc.update(player_state='IDLE', title='', artist='', position_s=0, duration_s=0)
        return doc

    def write(self, name, value):
        self.history.append(('write', name, value))
        if name == 'volume' and (isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100):
            raise ValueError('volume must be an integer 0..100')
        if name == 'mute' and value not in ('on', 'off'):
            raise ValueError('mute must be on or off')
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
            url = str(value or '')
            stem = url.rsplit('/', 1)[-1].rsplit('.', 1)[0].replace('%20', ' ') or 'Loaded media'
            self.playlist.append(stem[:80])
            self.track = len(self.playlist) - 1
            self.no_media = False
            self.state.update(player_state='PLAYING', title=stem[:80], position_s=0)
            return
        if self.no_media or self.state.get('player_state') == 'IDLE':
            raise OSError('nothing is playing on this Cast device')
        if name == 'play':
            self.state['player_state'] = 'PLAYING'
        elif name == 'pause':
            self.state['player_state'] = 'PAUSED'
        elif name == 'stop':
            self.state.update(player_state='STOPPED', position_s=0)
        elif name in ('next', 'previous'):
            if not self.playlist:
                raise OSError('nothing is playing on this Cast device')
            self.track = (self.track + (1 if name == 'next' else -1)) % len(self.playlist)
            self.state.update(title=self.playlist[self.track], position_s=0)
        else:
            raise OSError('%s is not a Cast command' % (name,))


if __name__ == '__main__':
    emu = CastEmulator()
    print('Google Cast emulator state:', emu.read())
