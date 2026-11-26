#!/usr/bin/env python3
"""Make the pandoc reference.docx for the handover docs.

It copies the look of the "[Shaping] Acordo de Vendas" doc
(Google doc 1XmFxr352N9iePocNg3xRTM_w58K8mGbGdeTLJh23uWc),
read from its Google docx export on 2026-11-25: Poppins Light
body, 1.12 line height, 6pt after a paragraph or a list, no
gap inside a list, 0.5in side and 0.75in top/bottom margins.

Usage:
  pandoc -o default-ref.docx \\
    --print-default-data-file reference.docx
  mkref.py default-ref.docx out.docx [body] [table]

Sizes are in half-points (21 = 10.5pt). Build with
  pandoc ... --reference-doc out.docx \\
    --lua-filter tablecell.lua --lua-filter listend.lua
since only the filters tag table cells as "Table Text" and
the last paragraph of each list item as "List End".
"""
import re
import sys
import zipfile

# 240ths of a line: 269 = 1.12, the reference doc's 268.8.
LINE = 269

# Twentieths of a point: 120 = 6pt after a paragraph.
AFTER = 120

EXTRA_STYLES = """<w:style w:type="paragraph" w:customStyle="1" w:styleId="TableText">
    <w:name w:val="Table Text" />
    <w:basedOn w:val="Compact" />
    <w:qFormat />
    <w:pPr><w:spacing w:before="0" w:after="0" /><w:jc w:val="left" /></w:pPr>
    <w:rPr><w:sz w:val="{table}" /><w:szCs w:val="{table}" /></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:customStyle="1" w:styleId="ListEnd">
    <w:name w:val="List End" />
    <w:basedOn w:val="Normal" />
    <w:qFormat />
    <w:pPr><w:spacing w:after="{after}" /></w:pPr>
  </w:style>
</w:styles>"""

# Our markdown uses # for the doc title and ## for sections,
# one level above the reference doc, which has a Title style
# and Heading 1 sections. So each Heading N here takes the
# look of the reference doc's level above it.
HEADINGS = {
    "Heading1": ("Poppins", True, 40, None, 0, 120),
    "Heading2": ("Poppins", True, 32, "666666", 360, 100),
    "Heading3": ("Poppins Light", False, 26, None, 240, 100),
    "Heading4": ("Poppins Medium", False, 21, "434343", 180, 60),
}

PAGE = ('<w:sectPr><w:pgSz w:w="12240" w:h="15840" />'
        '<w:pgMar w:top="1080" w:right="720" w:bottom="1080"'
        ' w:left="720" w:header="720" w:footer="720" w:gutter="0" />')


def fonts(name):
    return (f'<w:rFonts w:ascii="{name}" w:hAnsi="{name}"'
            f' w:eastAsia="{name}" w:cs="{name}" />')


def spacing(before, after):
    return (f'<w:spacing w:before="{before}" w:after="{after}"'
            f' w:line="{LINE}" w:lineRule="auto" />')


def edit_style(styles, style_id, fn):
    pattern = r'<w:style [^>]*w:styleId="%s".*?</w:style>' % style_id
    m = re.search(pattern, styles, re.S)
    if m is None:
        sys.exit(f"style {style_id} not found")
    return styles[:m.start()] + fn(m.group(0)) + styles[m.end():]


def set_spacing(xml, before, after):
    xml, n = re.subn(r'<w:spacing [^>]*/>', spacing(before, after), xml,
                     count=1)
    if n == 0:
        sys.exit("style has no spacing to replace")
    return xml


def heading(xml, font, bold, sz, color, before, after):
    xml = set_spacing(xml, before, after)
    rpr = fonts(font) + ("<w:b /><w:bCs />" if bold else "")
    rpr += f'<w:color w:val="{color}" />' if color else ""
    rpr += f'<w:sz w:val="{sz}" /><w:szCs w:val="{sz}" />'
    return re.sub(r'<w:rPr>.*?</w:rPr>', f"<w:rPr>{rpr}</w:rPr>", xml,
                  count=1, flags=re.S)


def house_styles(styles, body, table):
    defaults = re.search(r'<w:docDefaults>.*?</w:docDefaults>', styles, re.S)
    if defaults is None:
        sys.exit("docDefaults not found")

    # pandoc 3.10 gives a loose-list paragraph no style, so it
    # takes these defaults: no gap after it, and the List End
    # filter style adds the gap after each item's last line.
    new_defaults = (
        "<w:docDefaults><w:rPrDefault><w:rPr>" + fonts("Poppins Light")
        + f'<w:sz w:val="{body}" /><w:szCs w:val="{body}" />'
        + '<w:lang w:val="pt-BR" w:eastAsia="zh-CN" w:bidi="ar-SA" />'
        + "</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>"
        + spacing(0, 0) + '<w:jc w:val="both" />'
        + "</w:pPr></w:pPrDefault></w:docDefaults>")
    styles = styles[:defaults.start()] + new_defaults + styles[defaults.end():]

    styles = edit_style(styles, "BodyText",
                        lambda t: set_spacing(t, 0, AFTER))
    styles = edit_style(styles, "Compact", lambda t: set_spacing(t, 0, 0))
    styles = edit_style(styles, "BlockText",
                        lambda t: set_spacing(t, 0, AFTER))
    styles = edit_style(styles, "Hyperlink", lambda t: re.sub(
        r'<w:color [^>]*/>', '<w:color w:val="1155CC" />', t))
    for style_id, look in HEADINGS.items():
        styles = edit_style(styles, style_id,
                            lambda t, look=look: heading(t, *look))
    return styles.replace("</w:styles>",
                          EXTRA_STYLES.format(table=table, after=AFTER))


def page_setup(document):
    if document.count("<w:sectPr>") != 1:
        sys.exit("expected one sectPr in the reference document")
    return document.replace("<w:sectPr>", PAGE, 1)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    body = int(sys.argv[3]) if len(sys.argv) > 3 else 21
    table = int(sys.argv[4]) if len(sys.argv) > 4 else 18
    zin = zipfile.ZipFile(src)
    edits = {
        "word/styles.xml": lambda x: house_styles(x, body, table),
        "word/document.xml": page_setup,
    }
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in edits:
                data = edits[item.filename](data.decode())
            zout.writestr(item, data)
    print(dst)


if __name__ == "__main__":
    main()
