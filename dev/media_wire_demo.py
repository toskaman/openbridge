"""Cast and DLNA over the wire, end to end on loopback: both wire emulators boot, the real adapters
drive them (TLS CASTV2 with an independently coded emulator codec, SOAP over HTTP from the served
description), volume is set and undone exactly, transport commands land, and one media URL is
loaded on each. Prints the transcript; the assertions live in tests/unit/test_media_wire_emulation.py.
Run: python -m dev.media_wire_demo
"""
from src.adapters.cast import Cast, CastTransport
from src.adapters.cast_wire_emulator import CastWireEmulator
from src.adapters.dlna import Dlna, DlnaTransport
from src.adapters.dlna_wire_emulator import DlnaWireEmulator

LOAD_URL = 'https://cdn.example.net/clips/breaking-news.mp4'


def _facts(adapter):
    return {f['name']: f['value'] for f in adapter.facts()}


def main():
    print('== Google Cast: TLS CASTV2 wire emulator on loopback ==')
    with CastWireEmulator() as emu:
        cast = Cast(CastTransport('127.0.0.1', port=emu.port))
        print('facts          ', _facts(cast))
        print('volume 40 -> 55', cast.set_reversible('volume', 55))
        print('undo volume    ', cast.undo('volume'))
        print('mute on        ', cast.set_reversible('mute', 'on')['after'],
              '-> undo:', cast.undo('mute')['restored'])
        print('pause          ', cast.command('pause')['command'],
              'state now', _facts(cast)['player_state'])
        print('load url       ', cast.command('load', LOAD_URL)['command'])
        print('facts          ', _facts(cast))
        print('frames decoded ', len(emu.history),
              'namespaces', sorted({ns.rsplit('.', 1)[-1] for ns, _ in emu.history}))
    print()
    print('== DLNA: HTTP SOAP wire emulator on loopback ==')
    with DlnaWireEmulator() as emu:
        print('description    ', emu.location)
        dlna = Dlna(DlnaTransport(emu.av_control, emu.rc_control))
        print('facts          ', _facts(dlna))
        print('volume 30 -> 55', dlna.set_reversible('volume', 55))
        print('undo volume    ', dlna.undo('volume'))
        print('pause          ', dlna.command('pause')['command'],
              'state now', _facts(dlna)['player_state'])
        print('load url       ', dlna.command('load', LOAD_URL)['command'])
        print('facts          ', _facts(dlna))
        print('renderer saw   ', 'SetAVTransportURI', '->', emu.uri)
        print('SOAP actions   ', len(emu.history))


if __name__ == '__main__':
    main()
