"""Stamp generated assets with the SHA-256 of their HTML source.

The stamp lets a cheap test detect a stale PDF or social image without a
browser. The build tools refresh the stamp when they render the asset.
"""
import hashlib
import struct
import zlib
from pathlib import Path

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
PNG_KEY = 'OpenBridge-Source-SHA256'
PDF_KEY = 'OpenBridgeSourceSHA256'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _png_chunks(data):
    if data[:8] != PNG_SIGNATURE:
        raise ValueError('not a PNG file')
    pos = 8
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError('truncated PNG chunk')
        length = int.from_bytes(data[pos:pos + 4], 'big')
        end = pos + 12 + length
        if end > len(data):
            raise ValueError('truncated PNG chunk')
        yield data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length], data[pos:end]
        pos = end


def png_text(path, key=PNG_KEY):
    for kind, payload, _ in _png_chunks(Path(path).read_bytes()):
        if kind == b'tEXt' and payload.split(b'\0', 1)[0] == key.encode('latin-1'):
            return payload.split(b'\0', 1)[1].decode('latin-1')
    return None


def stamp_png(path, source, key=PNG_KEY):
    path = Path(path)
    source_digest = digest(source)
    chunks = list(_png_chunks(path.read_bytes()))
    if not any(kind == b'IHDR' for kind, _, _ in chunks):
        raise ValueError('PNG has no IHDR chunk')
    out = bytearray(PNG_SIGNATURE)
    for kind, payload, raw in chunks:
        if kind == b'tEXt' and payload.split(b'\0', 1)[0] == key.encode('latin-1'):
            continue
        out.extend(raw)
        if kind == b'IHDR':
            text = key.encode('latin-1') + b'\0' + source_digest.encode('ascii')
            out.extend(struct.pack('>I', len(text)))
            out.extend(b'tEXt')
            out.extend(text)
            out.extend(struct.pack('>I', zlib.crc32(b'tEXt' + text) & 0xffffffff))
    path.write_bytes(out)


def pdf_text(path):
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    return '\n'.join(page.extract_text() or '' for page in reader.pages)


def pdf_source_digest(path):
    from pypdf import PdfReader
    metadata = PdfReader(str(path)).metadata or {}
    value = metadata.get('/' + PDF_KEY) or metadata.get(PDF_KEY)
    return str(value) if value else None


def stamp_pdf(path, source, key=PDF_KEY):
    from pypdf import PdfReader, PdfWriter
    path = Path(path)
    reader = PdfReader(str(path))
    writer = PdfWriter(clone_from=reader)
    writer.add_metadata({'/' + key: digest(source)})
    tmp = path.with_name(path.name + '.stamped')
    try:
        writer.write(str(tmp))
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()
