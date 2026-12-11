"""Build the explanatory note (DOCX) following the course methodology formatting rules."""
import re
import sys
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt, RGBColor

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import note_content as C  # noqa: E402

FONT = "Times New Roman"
TEXT_WIDTH_CM = 21.0 - 2.5 - 1.5


# ---------------------------------------------------------------- helpers
def set_cell_shading(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def set_run_font(run, size=None, bold=None, italic=None, font=FONT):
    run.font.name = font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def para_format(p, *, align=None, indent=None, before=0, after=0, spacing=1.5, keep_next=False, left=None):
    pf = p.paragraph_format
    if align is not None:
        p.alignment = align
    if indent is not None:
        pf.first_line_indent = Cm(indent)
    if left is not None:
        pf.left_indent = Cm(left)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if spacing == 1.0:
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    else:
        pf.line_spacing = spacing
    pf.keep_with_next = keep_next
    pf.widow_control = True


def add_field(paragraph, instr, placeholder=""):
    run = paragraph.add_run()
    fld = OxmlElement("w:fldChar")
    fld.set(qn("w:fldCharType"), "begin")
    run._r.append(fld)
    run2 = paragraph.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    run2._r.append(it)
    run3 = paragraph.add_run()
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    run3._r.append(sep)
    run4 = paragraph.add_run(placeholder)
    run5 = paragraph.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run5._r.append(end)
    for r in (run, run2, run3, run4, run5):
        set_run_font(r, 14)
    return run4


# ------------------------------------------------------------- citations
class Citations:
    def __init__(self, sources):
        self.sources = sources
        self.order = []

    def number(self, key):
        if key not in self.sources:
            raise KeyError(f"Unknown source {key}")
        if key not in self.order:
            self.order.append(key)
        return self.order.index(key) + 1

    def render(self, text):
        def repl(m):
            keys = [k.strip() for k in m.group(1).split(",")]
            nums = sorted(self.number(k) for k in keys)
            parts, i = [], 0
            while i < len(nums):
                j = i
                while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                    j += 1
                parts.append(f"{nums[i]}–{nums[j]}" if j - i >= 2 else ", ".join(map(str, nums[i:j + 1])))
                i = j + 1
            return "[" + ", ".join(parts) + "]"
        return re.sub(r"\{([a-z0-9_, ]+)\}", repl, text)


# ------------------------------------------------------------ inline text
TOKEN = re.compile(r"(\*\*.+?\*\*|\*[^*]+?\*|`[^`]+?`)")


def add_inline(p, text, size=14, bold=False, italic=False):
    for part in TOKEN.split(text):
        if not part:
            continue
        b, i, font = bold, italic, FONT
        if part.startswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("`"):
            part = part[1:-1]
        elif part.startswith("*"):
            part, i = part[1:-1], True
        run = p.add_run(part)
        set_run_font(run, size, b, i, font)


# ------------------------------------------------------------------ OMML
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def m_el(tag, *children, text=None):
    el = OxmlElement(f"m:{tag}")
    for c in children:
        el.append(c)
    if text is not None:
        el.text = text
    return el


def m_run(text, plain=False):
    r = OxmlElement("m:r")
    if plain:
        rpr = OxmlElement("m:rPr")
        sty = OxmlElement("m:sty")
        sty.set(qn("m:val"), "p")
        rpr.append(sty)
        r.append(rpr)
    wrpr = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Cambria Math")
    fonts.set(qn("w:hAnsi"), "Cambria Math")
    wrpr.append(fonts)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "28")
    wrpr.append(sz)
    r.append(wrpr)
    t = OxmlElement("m:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    return r


def omml(parts):
    """parts: str (math italic letters), ('t', text) plain, ('frac', a, b), ('sub', base, sub)."""
    om = OxmlElement("m:oMath")

    def build(container, items):
        for item in items:
            if isinstance(item, str):
                container.append(m_run(item))
            elif item[0] == "t":
                container.append(m_run(item[1], plain=True))
            elif item[0] == "frac":
                f = OxmlElement("m:f")
                num = OxmlElement("m:num")
                den = OxmlElement("m:den")
                build(num, item[1] if isinstance(item[1], list) else [item[1]])
                build(den, item[2] if isinstance(item[2], list) else [item[2]])
                f.append(num)
                f.append(den)
                container.append(f)
            elif item[0] == "sub":
                s = OxmlElement("m:sSub")
                e = OxmlElement("m:e")
                sub = OxmlElement("m:sub")
                build(e, [item[1]])
                build(sub, [item[2]])
                s.append(e)
                s.append(sub)
                container.append(s)
    build(om, parts)
    return om


# ------------------------------------------------------------------ builder
class Note:
    def __init__(self):
        self.doc = Document()
        self.cit = Citations(C.SOURCES)
        self.toc_entries = []
        self.counters = {}
        self._setup_styles()
        sec = self.doc.sections[0]
        self._page(sec)

    # ---------- setup
    def _page(self, sec, landscape=False):
        if landscape:
            sec.orientation = WD_ORIENT.LANDSCAPE
            sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
        else:
            sec.orientation = WD_ORIENT.PORTRAIT
            sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.left_margin, sec.right_margin = Cm(2.5), Cm(1.5)
        sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.5)
        sec.footer_distance = Cm(1.2)
        sec.header_distance = Cm(1.25)

    def _setup_styles(self):
        st = self.doc.styles
        normal = st["Normal"]
        normal.font.name = FONT
        normal.font.size = Pt(14)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        normal.element.rPr.rFonts.set(qn("w:cs"), FONT)
        pf = normal.paragraph_format
        pf.line_spacing = 1.5
        pf.first_line_indent = Cm(1.25)
        pf.space_after = Pt(0)
        pf.space_before = Pt(0)
        normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for name, size, upper in (("Heading 1", 16, True), ("Heading 2", 14, False)):
            h = st[name]
            h.font.name = FONT
            h.font.size = Pt(size)
            h.font.bold = True
            h.font.italic = False
            h.font.color.rgb = RGBColor(0, 0, 0)
            h.font.all_caps = False
            rpr = h.element.get_or_add_rPr()
            rfonts = rpr.find(qn("w:rFonts"))
            if rfonts is None:
                rfonts = OxmlElement("w:rFonts")
                rpr.append(rfonts)
            for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                rfonts.set(qn(attr), FONT)
            for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
                if rfonts.get(qn(attr)) is not None:
                    del rfonts.attrib[qn(attr)]
            hp = h.paragraph_format
            hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            hp.first_line_indent = Cm(0)
            hp.space_before = Pt(0 if name == "Heading 1" else 12)
            hp.space_after = Pt(12 if name == "Heading 1" else 10)
            hp.line_spacing = 1.15
            hp.keep_with_next = True
        # Word-friendly TOC styles
        for lvl, left in ((1, 0), (2, 0.6)):
            try:
                ts = st[f"TOC {lvl}"]
            except KeyError:
                ts = st.add_style(f"TOC {lvl}", 1)
            ts.base_style = normal
            ts.font.name = FONT
            ts.font.size = Pt(14)
            tp = ts.paragraph_format
            tp.first_line_indent = Cm(0)
            tp.left_indent = Cm(left)
            tp.line_spacing = 1.5
            tp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            tp.tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM), WD_TAB_ALIGNMENT.RIGHT, 1)  # dotted leader

    # ---------- basic blocks
    def p(self, text, *, indent=1.25, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=14, bold=False, italic=False,
          before=0, after=0, spacing=1.5, keep_next=False, left=None):
        para = self.doc.add_paragraph()
        para_format(para, align=align, indent=indent, before=before, after=after, spacing=spacing,
                    keep_next=keep_next, left=left)
        add_inline(para, self.cit.render(text), size=size, bold=bold, italic=italic)
        return para

    def page_break(self):
        para = self.doc.add_paragraph()
        para_format(para, indent=0, spacing=1.0)
        para.add_run().add_break(WD_BREAK.PAGE)

    def h1(self, text, numbered_chapter=None, toc=True):
        para = self.doc.add_paragraph(style="Heading 1")
        para.paragraph_format.page_break_before = True
        run = para.add_run(text.upper())
        set_run_font(run, 16, True)
        if toc:
            self.toc_entries.append((1, text.upper()))
        if numbered_chapter is not None:
            self.chapter = numbered_chapter
            self.counters = {"fig": 0, "tab": 0, "eq": 0}
        return para

    def h2(self, text, toc=True):
        para = self.doc.add_paragraph(style="Heading 2")
        run = para.add_run(text)
        set_run_font(run, 14, True)
        if toc:
            self.toc_entries.append((2, text))
        return para

    def bullets(self, items):
        for item in items:
            para = self.doc.add_paragraph()
            para_format(para, indent=1.25, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
            add_inline(para, "– " + self.cit.render(item))

    def _next(self, kind):
        self.counters[kind] = self.counters.get(kind, 0) + 1
        return f"{self.chapter}.{self.counters[kind]}"

    def fig(self, path, width_cm, caption, label=None):
        num = label or self._next("fig")
        para = self.doc.add_paragraph()
        para_format(para, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, before=6, spacing=1.0, keep_next=True)
        path = Path(path)
        if path.exists():
            para.add_run().add_picture(str(path), width=Cm(width_cm))
        else:
            run = para.add_run(f"[ЕКРАНОГРАМА ЩЕ НЕ ДОДАНА: {path.name}]")
            set_run_font(run, 14, True)
            run.font.color.rgb = RGBColor(0xC0, 0, 0)
        cap = self.doc.add_paragraph()
        para_format(cap, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, before=4, after=8, spacing=1.0)
        add_inline(cap, f"Рис. {num}. {self.cit.render(caption)}", size=14)
        return num

    def table(self, title, header, rows, widths, label=None, size=12, align_cols=None):
        num = label or self._next("tab")
        p1 = self.doc.add_paragraph()
        para_format(p1, align=WD_ALIGN_PARAGRAPH.RIGHT, indent=0, before=6, spacing=1.0, keep_next=True)
        add_inline(p1, f"*Таблиця {num}*", size=14)
        p2 = self.doc.add_paragraph()
        para_format(p2, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, after=4, spacing=1.0, keep_next=True)
        add_inline(p2, f"**{title}**", size=14)
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for r, values in enumerate([header] + rows):
            for c, value in enumerate(values):
                cell = t.cell(r, c)
                cell.width = Cm(widths[c])
                cell.text = ""
                para = cell.paragraphs[0]
                al = WD_ALIGN_PARAGRAPH.CENTER if r == 0 else (align_cols[c] if align_cols else WD_ALIGN_PARAGRAPH.LEFT)
                para_format(para, align=al, indent=0, spacing=1.0, keep_next=r == 0)
                add_inline(para, self.cit.render(str(value)), size=size, bold=(r == 0))
                if r == 0:
                    set_cell_shading(cell, "E7ECF2")
        # repeat header row on page breaks
        trPr = t.rows[0]._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader")
        th.set(qn("w:val"), "true")
        trPr.append(th)
        tail = self.doc.add_paragraph()
        para_format(tail, indent=0, spacing=1.0, after=2)
        return num

    def formula(self, parts):
        num = self._next("eq")
        para = self.doc.add_paragraph()
        para_format(para, align=WD_ALIGN_PARAGRAPH.LEFT, indent=0, before=4, after=4, spacing=1.15)
        para.paragraph_format.tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM / 2), WD_TAB_ALIGNMENT.CENTER)
        para.paragraph_format.tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM), WD_TAB_ALIGNMENT.RIGHT)
        r = para.add_run("\t")
        set_run_font(r, 14)
        para._p.append(omml(parts))
        r2 = para.add_run(f"\t({num})")
        set_run_font(r2, 14)
        return num

    def where(self, text):
        return self.p(text, indent=0)

    def command(self, lines, size=11):
        for i, line in enumerate(lines):
            para = self.doc.add_paragraph()
            para_format(para, align=WD_ALIGN_PARAGRAPH.LEFT, indent=0, left=1.25, spacing=1.0,
                        before=4 if i == 0 else 0, after=4 if i == len(lines) - 1 else 0,
                        keep_next=i < len(lines) - 1)
            run = para.add_run(line)
            set_run_font(run, size, font="Courier New")

    def code_file(self, title, path):
        para = self.doc.add_paragraph()
        para_format(para, align=WD_ALIGN_PARAGRAPH.LEFT, indent=0, before=8, after=4, spacing=1.0, keep_next=True)
        add_inline(para, f"**Файл {title}**", size=12)
        text = Path(path).read_text(encoding="utf-8").rstrip("\n").split("\n")
        for line in text:
            q = self.doc.add_paragraph()
            para_format(q, align=WD_ALIGN_PARAGRAPH.LEFT, indent=0, spacing=1.0)
            run = q.add_run(line.replace("\t", "    ") if line else " ")
            set_run_font(run, 8.5, font="Courier New")

    # ---------- sections and footers
    def new_section(self, landscape=False):
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        self._page(sec, landscape)
        return sec

    def page_numbers(self, sec):
        sec.footer.is_linked_to_previous = False
        fp = sec.footer.paragraphs[0]
        para_format(fp, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, spacing=1.0)
        add_field(fp, "PAGE", "1")

    # ---------- title, task, contents
    def title_page(self):
        for line in C.TITLE_HEADER:
            self.p(line, indent=0, align=WD_ALIGN_PARAGRAPH.CENTER, spacing=1.15)
        logo = self.doc.add_paragraph()
        para_format(logo, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, before=18, after=18, spacing=1.0)
        logo.add_run().add_picture(str(C.LOGO), width=Cm(5.0))
        self.p("Курсова робота", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER, size=16, bold=True, before=6,
               spacing=1.15)
        self.p("з дисципліни «Об’єктно-орієнтоване програмування»", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER,
               spacing=1.15)
        self.p("на тему", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER, spacing=1.15)
        self.p("«Програмне рішення для організації роботи ломбарду»", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER,
               size=16, bold=True, spacing=1.15, after=36)
        for i, (text, bold) in enumerate(C.TITLE_SIGNATURE):
            self.p(text, indent=0, align=WD_ALIGN_PARAGRAPH.LEFT, left=10.5, bold=bold, spacing=1.15,
                   before=12 if i == 3 else 0)
        sp = self.doc.add_paragraph()
        para_format(sp, indent=0, spacing=1.0, before=60)
        self.p("Львів – 2026", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER, spacing=1.15)

    def task_page(self):
        self.page_break()
        for line in C.TITLE_HEADER:
            self.p(line, indent=0, align=WD_ALIGN_PARAGRAPH.CENTER, spacing=1.15)
        self.p("Завдання до курсової роботи", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER, size=16, bold=True,
               before=12, spacing=1.15)
        self.p("з дисципліни «Об’єктно-орієнтоване програмування»", indent=0, align=WD_ALIGN_PARAGRAPH.CENTER,
               spacing=1.15, after=12)
        t = self.doc.add_table(rows=3, cols=2)
        t.autofit = False
        for r, (k, v) in enumerate(C.TASK_HEAD):
            for c, (val, width, b, it) in enumerate(((k, 6.0, True, False), (v, 11.0, False, True))):
                cell = t.cell(r, c)
                cell.width = Cm(width)
                para = cell.paragraphs[0]
                para_format(para, indent=0, align=WD_ALIGN_PARAGRAPH.LEFT, spacing=1.15, after=4)
                add_inline(para, val, size=14, bold=b, italic=it)
        self.p("**Спеціальна частина завдання:**", indent=0, before=6, spacing=1.0, after=2)
        for item, lvl in C.TASK_ITEMS:
            para = self.doc.add_paragraph()
            para_format(para, indent=0, left=0.6 + 0.8 * lvl, align=WD_ALIGN_PARAGRAPH.JUSTIFY, spacing=1.0,
                        after=2)
            add_inline(para, item, size=12, italic=True)
        t2 = self.doc.add_table(rows=2, cols=2)
        for r, (k, v) in enumerate(C.TASK_FOOT):
            for c, (val, it) in enumerate(((k, False), (v, True))):
                cell = t2.cell(r, c)
                cell.width = Cm(8.5)
                para = cell.paragraphs[0]
                para_format(para, indent=0, spacing=1.0, before=10 if r == 0 else 4,
                            align=WD_ALIGN_PARAGRAPH.LEFT if c == 0 else WD_ALIGN_PARAGRAPH.RIGHT)
                add_inline(para, val, size=14, italic=it)

    def contents(self, pages):
        para = self.doc.add_paragraph()
        para_format(para, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, after=12, spacing=1.15, keep_next=True)
        run = para.add_run("ЗМІСТ")
        set_run_font(run, 16, True)
        # TOC field with pre-filled entries; Word refreshes page numbers on open (updateFields).
        first = True
        for (lvl, text), page in zip(self.toc_entries, pages):
            q = self.doc.add_paragraph(style=f"TOC {lvl}")
            if first:
                r = q.add_run()
                f = OxmlElement("w:fldChar")
                f.set(qn("w:fldCharType"), "begin")
                r._r.append(f)
                r2 = q.add_run()
                it = OxmlElement("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = ' TOC \\o "1-2" \\h \\z \\u '
                r2._r.append(it)
                r3 = q.add_run()
                s = OxmlElement("w:fldChar")
                s.set(qn("w:fldCharType"), "separate")
                r3._r.append(s)
                first = False
            run = q.add_run(f"{text}\t{page}")
            set_run_font(run, 14)
        end = self.doc.add_paragraph(style="TOC 1")
        r = end.add_run()
        f = OxmlElement("w:fldChar")
        f.set(qn("w:fldCharType"), "end")
        r._r.append(f)

    def references(self):
        self.h1("Літературні джерела")
        for i, key in enumerate(self.cit.order, 1):
            para = self.doc.add_paragraph()
            para_format(para, indent=0, align=WD_ALIGN_PARAGRAPH.JUSTIFY, spacing=1.5, left=0.75)
            para.paragraph_format.first_line_indent = Cm(-0.75)
            add_inline(para, f"{i}. {C.SOURCES[key]}", size=14)


def update_fields_on_open(doc):
    settings = doc.settings.element
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    settings.append(uf)


def build(out, toc_pages=None):
    note = Note()
    note.title_page()
    note.task_page()
    # body section with page numbers; title and task pages stay unnumbered but are counted
    body = note.new_section()
    note.page_numbers(body)
    toc_index = len(note.doc.paragraphs)
    C.write(note)  # appendix A switches to landscape and back inside write()
    # contents is generated after the body so the entries are known; move it to the front of the body
    toc_doc_start = len(note.doc.element.body) - 1  # new paragraphs go before the trailing sectPr
    pages = toc_pages or ["" for _ in note.toc_entries]
    note.contents(pages)
    body_el = note.doc.element.body
    toc_elements = list(body_el)[toc_doc_start:]
    sectpr_last = body_el[-1] if body_el[-1].tag == qn("w:sectPr") else None
    anchor = note.doc.paragraphs[toc_index]._p
    for el in toc_elements:
        if el is sectpr_last:
            continue
        anchor.addprevious(el)
    # the first body heading (ВСТУП) already breaks the page; the contents heading must not break again
    update_fields_on_open(note.doc)
    note.doc.core_properties.author = "Федунь Максим"
    note.doc.core_properties.title = "Програмне рішення для організації роботи ломбарду"
    note.doc.save(out)
    return note


if __name__ == "__main__":
    out = Path(sys.argv[1])
    pages = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    n = build(out, pages)
    print("toc entries:", len(n.toc_entries))
    for e in n.toc_entries:
        print(e)
