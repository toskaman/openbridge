"""XML from devices and files we do not control: never a DTD, never an unexpected exception."""
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat


def _refuse_dtd(*_):
    raise ValueError('XML with a DTD or entities is refused')


def _name(name):
    return '{' + name if '}' in name else name           # expat gives `uri}tag`, ElementTree uses `{uri}tag`


def parse_xml(raw):
    """Return the root element, or raise ValueError for any document that is malformed or has a DTD.

    The parser that builds the tree also refuses the DTD, before any entity exists. Searching the bytes for
    `<!DOCTYPE` misses a document written in UTF-16.
    """
    tree = TreeBuilder()
    parser = expat.ParserCreate(namespace_separator='}')
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = _refuse_dtd
    parser.StartElementHandler = lambda tag, attrs: tree.start(_name(tag), {_name(k): v for k, v in attrs.items()})
    parser.EndElementHandler = lambda tag: tree.end(_name(tag))
    parser.CharacterDataHandler = tree.data
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as e:
        raise ValueError('malformed XML: %s' % e) from None
    except LookupError:                                  # the document names an encoding Python does not have
        raise ValueError('XML with an unknown encoding') from None
    return tree.close()
