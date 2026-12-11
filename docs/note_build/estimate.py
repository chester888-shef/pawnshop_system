import sys, math
from docx import Document
from docx.shared import Emu
from PIL import ImageFont
TNR = "/System/Library/Fonts/Supplemental/Times New Roman.ttf"
fonts = {}
def width(text, size, bold=False):
    key = (size, bold)
    if key not in fonts:
        path = TNR if not bold else "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"
        fonts[key] = ImageFont.truetype(path, int(size * 10))
    return fonts[key].getlength(text) / 10.0
def lines_for(text, avail, size, first_indent=0, bold=False):
    words = text.split()
    if not words: return 1
    lines, cur, lim = 1, 0.0, avail - first_indent
    sp = width(" ", size, bold)
    for w in words:
        wl = width(w, size, bold)
        if cur == 0: cur = wl
        elif cur + sp + wl <= lim: cur += sp + wl
        else: lines += 1; cur = wl; lim = avail
    return lines
PAGE_H = (29.7 - 2.0 - 2.5) / 2.54 * 72
TEXT_W = 17.0 / 2.54 * 72
doc = Document(sys.argv[1])
body = doc.element.body
from docx.text.paragraph import Paragraph
from docx.table import Table
from docx.oxml.ns import qn
chapters, cur, h = [], None, 0.0
def flush():
    if cur: chapters.append((cur, h))
for el in body.iterchildren():
    if el.tag == qn("w:p"):
        p = Paragraph(el, doc)
        st = p.style.name
        txt = p.text
        if st == "Heading 1":
            flush(); cur = txt; h = 0.0
            h += 16 * 1.15 * 1.15 * lines_for(txt, TEXT_W, 16, bold=True) + 12
            continue
        if cur is None: continue
        if cur.startswith("ДОДАТКИ"): continue
        pics = el.findall(".//" + qn("wp:extent"))
        if pics:
            for ext in pics:
                h += int(ext.get("cy")) / 914400 * 72 + 10
            continue
        sizes = [r.font.size.pt for r in p.runs if r.font.size] or [14]
        size = max(set(sizes), key=sizes.count)
        ls = p.paragraph_format.line_spacing or 1.5
        if isinstance(ls, Emu) or (hasattr(ls, "pt") and not isinstance(ls, float)): ls = 1.0
        fi = p.paragraph_format.first_line_indent
        fi = fi.pt if fi else 0
        li = p.paragraph_format.left_indent
        li = li.pt if li else 0
        sb = p.paragraph_format.space_before.pt if p.paragraph_format.space_before else 0
        sa = p.paragraph_format.space_after.pt if p.paragraph_format.space_after else 0
        if st == "Heading 2": size, ls, sb, sa = 14, 1.15, 12, 10
        n = lines_for(txt, TEXT_W - li, size, max(fi, 0), bold=(st == "Heading 2"))
        if "oMath" in el.xml: n = 1; ls = 1.6
        h += n * size * 1.15 * float(ls) + sb + sa
    elif el.tag == qn("w:tbl") and cur and not cur.startswith("ДОДАТКИ"):
        t = Table(el, doc)
        for row in t.rows:
            mx = 1
            for cell in row.cells:
                w = cell.width.pt if cell.width else TEXT_W / len(row.cells)
                mx = max(mx, sum(lines_for(pp.text, w - 11, 12) for pp in cell.paragraphs))
            h += mx * 12 * 1.15 + 2
flush()
total = 0
for name, hh in chapters:
    if name.startswith("ДОДАТКИ"): continue
    pages = hh / PAGE_H
    total += math.ceil(pages * 10) / 10
    print(f"{pages:5.1f}  {name[:60]}")
print("body pages (sum, без зайвих розривів):", round(total, 1))
