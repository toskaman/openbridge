"""Hostile bytes against the parsers that read packets from devices on the network.

Any device on the network can send these bytes, so each parser may only return a value or raise the error it
documents. Security weekly runs this file with atheris (Linux): `python -m tests.fuzz.lan_parsers -max_total_time=300`.
tests/unit/test_lan_parser_fuzz.py replays SEEDS and random changes of them everywhere, without atheris.
"""
import struct
import sys

from src.adapters import airgradient_one, cast, dlna, heltec_lora, mqtt, shelly_ht_g3, upnp_igd
from src.fabric import matter_tlv, mdns, ssdp

XML = b'<?xml version="1.0" encoding="utf-8"?>'
# name: (parser, the errors its caller handles, one valid input)
TARGETS = {
    'mdns': (lambda d: mdns.assemble(mdns.parse_packet(d)), (ValueError, struct.error, IndexError),
             struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0) + mdns.encode_name('_hap._tcp.local')
             + struct.pack('!HHIH', mdns.PTR, 1, 120, 4) + b'\x01a\xc0\x0c'),
    'ssdp_reply': (ssdp.parse_reply, (ValueError,),
                   b'HTTP/1.1 200 OK\r\nLOCATION: http://192.0.2.1/d.xml\r\nUSN: uuid:a::b\r\n\r\n'),
    'ssdp_description': (ssdp.parse_description, (),
                         XML + b'<root xmlns="urn:schemas-upnp-org:device-1-0"><device><UDN>uuid:a</UDN></device></root>'),
    'dlna_soap': (dlna.parse_soap_response, (dlna.DlnaError,), XML + b'<e><Body><CurrentVolume>12</CurrentVolume></Body></e>'),
    'router_xml': (lambda d: upnp_igd._parse(d, 65536), (upnp_igd.IGDBlocked,), XML + b'<root><device/></root>'),
    'mqtt_publish': (lambda d: mqtt.decode_publish(d[1:], d[0] & 15 if d else 0), (mqtt.MqttError,), b'\x02\x00\x03a/b\x00\x01{}'),
    'cast': (cast.unpack_message, (cast.CastError,), b'\x08\x00\x12\x01a\x1a\x01b\x22\x01c\x28\x00\x32\x02{}'),
    'matter': (matter_tlv.decode_all, (matter_tlv.TlvError,), b'\x15\x24\x01\x05\x2c\x02\x02hi\x18'),
    'meshtastic': (heltec_lora.decode_meshtastic_data, (ValueError,), b'\x08\x01\x12\x02hi'),
    'bthome': (shelly_ht_g3.parse_bthome_v2, (shelly_ht_g3.ShellyHtG3Error,), b'\x40\x00\x07\x01\x5d\x02\xc4\x09\x03\xb7\x18'),
    'shelly_mqtt': (lambda d: shelly_ht_g3.parse_mqtt_gen3('shelly/events/rpc', d), (shelly_ht_g3.ShellyHtG3Error,),
                    b'{"method":"NotifyStatus","params":{"temperature:0":{"id":0,"tC":21.5},"humidity:0":{"id":0,"rh":40}}}'),
    'airgradient': (airgradient_one.parse_mqtt_payload, (airgradient_one.AirgradientOneError,),
                    b'{"pm02":12,"rco2":612.5,"wifi":-44,"firmware":"3.3.9","model":"I-9PSL"}'),
}
NAMES = sorted(TARGETS)
SEEDS = [bytes([i]) + TARGETS[name][2] for i, name in enumerate(NAMES)]


def one_input(data):
    """The first byte picks the parser, the rest is the packet."""
    if not data:
        return
    parser, allowed, _ = TARGETS[NAMES[data[0] % len(NAMES)]]
    try:
        parser(data[1:])
    except allowed:
        pass


def main():
    import atheris
    atheris.instrument_all()
    for seed in SEEDS:
        one_input(seed)
    atheris.Setup(sys.argv, one_input)
    atheris.Fuzz()


if __name__ == '__main__':
    main()
