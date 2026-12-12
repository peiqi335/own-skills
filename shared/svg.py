"""Validate optional static image attachments without loading the GDV renderer."""
import base64
import binascii
import re
import xml.etree.ElementTree as ET


def static_svg(raw):
    # Restricted UTF-8 static input, not a general SVG/CSS sanitizer. ET drops
    # processing instructions, so reject them before constructing the tree.
    text = raw.decode('utf-8-sig')
    without_declaration = re.sub(r'^<\?xml\s[^?]*\?>', '', text, count=1)
    if '<?' in without_declaration:
        raise ValueError('GDV SVG 不接收 processing instruction')
    if re.search(rb'<!DOCTYPE|<!ENTITY', raw, re.I):
        raise ValueError('GDV SVG 不接收 DTD/entity')

    def css_resources(value):
        # Attribute values have already had XML entities decoded by ET.
        # Check every attribute, including unknown presentation attributes.
        if '\\' in value or re.search(r'@import', value, re.I):
            raise ValueError('GDV SVG 不接收转义/外部 CSS 资源')
        for match in re.finditer(r'url\s*\(', value, re.I):
            tail = value[match.end():]
            local = re.match(r'\s*(?:#[^\s\"\'()]+|\"#[^\s\"()]+\"|\'#[^\s\'()]+\')\s*\)', tail)
            if local is None:
                raise ValueError('GDV SVG 包含隐式资源')

    def local_reference(value, tag):
        if re.fullmatch(r'#[^\s\"\'()]+', value):
            return True
        # Only raster image data, never nested SVG/HTML or remote resources.
        match = re.fullmatch(r'data:image/(png|jpeg);base64,([A-Za-z0-9+/=]+)', value)
        if tag != 'image' or match is None:
            return False
        try:
            data = base64.b64decode(match[2], validate=True)
        except binascii.Error:
            return False
        return data.startswith(b'\x89PNG\r\n\x1a\n') if match[1] == 'png' else data.startswith(b'\xff\xd8\xff')

    root = ET.fromstring(raw)
    if root.tag.split('}')[-1].lower() != 'svg':
        raise ValueError('GDV SVG 根节点错误')
    for node in root.iter():
        tag = node.tag.split('}')[-1].lower()
        if tag in ('script', 'foreignobject', 'iframe', 'object', 'embed', 'set') or tag.startswith('animate'):
            raise ValueError('GDV SVG 包含主动资源')
        for key, value in node.attrib.items():
            key = key.split('}')[-1].lower()
            if key.startswith('on') or key == 'base' or (key in ('href', 'src') and not local_reference(value, tag)):
                raise ValueError('GDV SVG 包含事件/外部引用')
            css_resources(value)
        if tag == 'style':
            css_resources(''.join(node.itertext()))
