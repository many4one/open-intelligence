"""Generate the small synthetic document fixtures in fixtures/documents/ (deterministic).

- sample-report.pdf: born-digital, two pages, headings in larger bold type, body text
  and a ruled 3x3 table on page 2 (Helvetica, no embedded fonts, uncompressed).
- sample-report.docx: Word document with Heading 1/2 paragraphs, body text and a table.

All content is invented test text. Run: python scripts/make_document_fixtures.py
"""

from pathlib import Path
import zipfile

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "documents"


def _pdf_text(x, y, size, font, text):
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /{font} {size} Tf {x} {y} Td ({escaped}) Tj ET\n"


def pdf() -> bytes:
    page1 = (_pdf_text(72, 760, 20, "F2", "Annual Report 2025")
             + _pdf_text(72, 720, 14, "F2", "1 Business Overview")
             + _pdf_text(72, 696, 11, "F1", "Example Holding AG reported revenue of 12 million euro in 2025.")
             + _pdf_text(72, 680, 11, "F1", "The company operates in Berlin and Hamburg.")
             + _pdf_text(72, 640, 14, "F2", "2 Shareholders")
             + _pdf_text(72, 616, 11, "F1", "Mueller Beteiligungen GmbH holds 40 percent of the shares."))
    rows = [("Shareholder", "Share", "Since"), ("Mueller Beteiligungen GmbH", "40 %", "2019"),
            ("Schmidt Invest AG", "60 %", "2021")]
    table = ""
    top, height, widths, left = 700, 24, (220, 80, 80), 72
    for r, row in enumerate(rows):
        x = left
        for c, cell in enumerate(row):
            table += _pdf_text(x + 4, top - (r + 1) * height + 8, 11, "F2" if r == 0 else "F1", cell)
            x += widths[c]
    lines = ""
    for r in range(len(rows) + 1):
        y = top - r * height
        lines += f"{left} {y} m {left + sum(widths)} {y} l S\n"
    x = left
    for w in (0,) + widths:
        x += w
        lines += f"{x} {top} m {x} {top - len(rows) * height} l S\n"
    page2 = (_pdf_text(72, 760, 14, "F2", "3 Ownership Table") + table + "0.5 w\n" + lines
             + _pdf_text(72, 600, 11, "F1", "Interest rate changes remain the main risk."))
    contents = [page1.encode("latin-1"), page2.encode("latin-1")]
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>"]
    resources = b"<< /Font << /F1 5 0 R /F2 6 0 R >> >>"
    for n in (7, 8):
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources " + resources
                       + f" /Contents {n} 0 R >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for content in contents:
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"endstream")
    out, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _para(text, style=None):
    style_xml = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{style_xml}<w:r><w:t xml:space=\"preserve\">{text}</w:t></w:r></w:p>"


def docx() -> bytes:
    rows = [("Shareholder", "Share"), ("Mueller Beteiligungen GmbH", "40 %"), ("Schmidt Invest AG", "60 %")]
    # tblGrid declares the columns, as every table Word writes does (readers rely on it)
    table = ("<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/><w:tblW w:w=\"0\" w:type=\"auto\"/></w:tblPr>"
             "<w:tblGrid><w:gridCol w:w=\"4500\"/><w:gridCol w:w=\"2000\"/></w:tblGrid>") + "".join(
        "<w:tr>" + "".join(f"<w:tc>{_para(cell)}</w:tc>" for cell in row) + "</w:tr>" for row in rows) + "</w:tbl>"
    body = (_para("Annual Report 2025", "Heading1") + _para("Business Overview", "Heading2")
            + _para("Example Holding AG reported revenue of 12 million euro in 2025.")
            + _para("Shareholders", "Heading2") + _para("Mueller Beteiligungen GmbH holds 40 percent of the shares.")
            + table + _para("Interest rate changes remain the main risk."))
    document = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>{body}</w:body></w:document>'
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {W}>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              + "".join(f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/>'
                        f'<w:pPr><w:outlineLvl w:val="{n - 1}"/></w:pPr></w:style>' for n in (1, 2))
              + '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/></w:style></w:styles>')
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                     '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                     '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '</Relationships>')
    import io
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in (("[Content_Types].xml", content_types), ("_rels/.rels", rels),
                           ("word/document.xml", document), ("word/_rels/document.xml.rels", doc_rels),
                           ("word/styles.xml", styles)):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return buffer.getvalue()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sample-report.pdf").write_bytes(pdf())
    (OUT / "sample-report.docx").write_bytes(docx())
    print("written", sorted(p.name for p in OUT.iterdir()))
