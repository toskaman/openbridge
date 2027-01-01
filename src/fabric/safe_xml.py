"""XML from devices and files we do not control: never a DTD, never an unexpected exception."""
import xml.etree.ElementTree as ET
from xml.parsers import expat


def _refuse_dtd(*_):
    raise ValueError('XML with a DTD or entities is refused')


def parse_xml(raw):
    """Return the root element, or raise ValueError for any document that is malformed or has a DTD.

    The parser itself reports the DTD. Searching the bytes for `<!DOCTYPE` misses a document written in UTF-16.
    """
    try:
        check = expat.ParserCreate()
        check.StartDoctypeDeclHandler = _refuse_dtd      # called before any entity is declared
        check.Parse(raw, True)
        return ET.fromstring(raw)
    except (expat.ExpatError, ET.ParseError) as e:
        raise ValueError('malformed XML: %s' % e) from None
    except LookupError:                                  # the document names an encoding Python does not have
        raise ValueError('XML with an unknown encoding') from None
