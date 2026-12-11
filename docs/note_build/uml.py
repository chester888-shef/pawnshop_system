"""Tiny UML drawing helpers on top of matplotlib (coordinates in inches, y grows upward)."""
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle, Ellipse

FONT = "DejaVu Sans"
INK = "#1d2b3a"
LINE = "#44546a"
FILL = "#eef3f8"
HEAD_FILL = "#d9e4ef"
FS = 7.6          # member font size, pt
LH = 0.155        # member line height, in
NAME_H = 0.24


class Diagram:
    def __init__(self, w, h):
        self.fig = plt.figure(figsize=(w, h))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, w)
        self.ax.set_ylim(0, h)
        self.ax.set_aspect("equal")
        self.ax.axis("off")
        self.boxes = {}

    def save(self, path):
        self.fig.savefig(path, dpi=220, facecolor="white")
        plt.close(self.fig)

    def text(self, x, y, s, size=FS, **kw):
        kw.setdefault("ha", "center")
        kw.setdefault("va", "center")
        kw.setdefault("color", INK)
        self.ax.text(x, y, s, fontsize=size, family=FONT, **kw)

    # ---- classes -------------------------------------------------------
    def cls(self, key, x, y_top, w, name, stereo=None, attrs=(), methods=(), italic=False, fill=FILL, name_fs=None):
        head = NAME_H + (0.15 if stereo else 0)
        h = head + (len(attrs) * LH + 0.08 if attrs else 0.06) + (len(methods) * LH + 0.08 if methods else 0.06)
        y = y_top - h
        ax = self.ax
        ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=LINE, lw=0.9, zorder=2))
        ax.add_patch(Rectangle((x, y_top - head), w, head, facecolor=HEAD_FILL, edgecolor=LINE, lw=0.9, zorder=2))
        cy = y_top - 0.06
        if stereo:
            self.text(x + w / 2, cy - 0.06, f"«{stereo}»", size=FS - 0.6, zorder=3, style="italic")
            cy -= 0.15
        self.text(x + w / 2, cy - 0.1, name, size=name_fs or FS + 1, weight="bold", zorder=3,
                  style="italic" if italic else "normal")
        cur = y_top - head
        if attrs:
            for i, a in enumerate(attrs):
                self.text(x + 0.07, cur - 0.04 - LH * (i + 0.5), a, ha="left", zorder=3)
            cur -= len(attrs) * LH + 0.08
        else:
            cur -= 0.06
        ax.plot([x, x + w], [cur, cur], color=LINE, lw=0.9, zorder=3)
        for i, m in enumerate(methods):
            style = "italic" if m.endswith("{abstract}") else "normal"
            self.text(x + 0.07, cur - 0.04 - LH * (i + 0.5), m, ha="left", zorder=3, style=style)
        self.boxes[key] = (x, y, w, h)
        return self.boxes[key]

    def block(self, key, x, y, w, h, title, lines=(), fill=FILL, dashed=False, rounded=True, size=FS + 0.6):
        style = "round,pad=0,rounding_size=0.06" if rounded else "square,pad=0"
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, facecolor=fill, edgecolor=LINE,
                                         lw=0.9, ls="--" if dashed else "-", zorder=2))
        total = 1 + len(lines)
        step = 0.17
        top = y + h / 2 + (total - 1) * step / 2
        self.text(x + w / 2, top, title, size=size, weight="bold", zorder=3)
        for i, line in enumerate(lines):
            self.text(x + w / 2, top - step * (i + 1), line, size=FS, zorder=3)
        self.boxes[key] = (x, y, w, h)
        return self.boxes[key]

    def package(self, x, y, w, h, title):
        self.ax.add_patch(Rectangle((x, y), w, h, facecolor="none", edgecolor="#8a99ab", lw=0.9, ls=(0, (4, 3)), zorder=1))
        self.text(x + 0.08, y + h - 0.12, title, ha="left", size=FS, style="italic", color="#56657a", zorder=1)

    def note(self, x, y, w, h, lines):
        fold = 0.12
        pts = [(x, y), (x + w, y), (x + w, y + h - fold), (x + w - fold, y + h), (x, y + h)]
        self.ax.add_patch(Polygon(pts, closed=True, facecolor="#fffbe6", edgecolor=LINE, lw=0.8, zorder=2))
        for i, line in enumerate(lines):
            self.text(x + 0.08, y + h - 0.14 - i * LH, line, ha="left", size=FS - 0.3, zorder=3)

    # ---- anchors -------------------------------------------------------
    def at(self, key, side, frac=0.5):
        x, y, w, h = self.boxes[key]
        return {"top": (x + w * frac, y + h), "bottom": (x + w * frac, y),
                "left": (x, y + h * frac), "right": (x + w, y + h * frac)}[side]

    # ---- relations -----------------------------------------------------
    def link(self, pts, kind="assoc", label=None, label_at=None, label_off=(0, 0.08), start=None, size=FS - 0.3):
        """kind: assoc (open arrow), dep (dashed open arrow), inherit, realize, compose, aggregate, line."""
        dashed = kind in ("dep", "realize")
        xs, ys = zip(*pts)
        end_trim = 0.0
        if kind in ("inherit", "realize"):
            end_trim = 0.13
        line_pts = list(pts)
        (x1, y1), (x2, y2) = pts[-2], pts[-1]
        d = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / d, (y2 - y1) / d
        if end_trim:
            line_pts[-1] = (x2 - ux * end_trim, y2 - uy * end_trim)
        (sx1, sy1), (sx2, sy2) = pts[0], pts[1]
        sd = math.hypot(sx2 - sx1, sy2 - sy1)
        sux, suy = (sx2 - sx1) / sd, (sy2 - sy1) / sd
        if kind in ("compose", "aggregate"):
            line_pts[0] = (sx1 + sux * 0.2, sy1 + suy * 0.2)
        lx, ly = zip(*line_pts)
        self.ax.plot(lx, ly, color=LINE, lw=0.9, ls=(0, (4, 2.5)) if dashed else "-", zorder=1.5,
                     solid_capstyle="butt")
        px, py = -uy, ux
        if kind in ("inherit", "realize"):
            base = (x2 - ux * 0.13, y2 - uy * 0.13)
            tri = [(x2, y2), (base[0] + px * 0.075, base[1] + py * 0.075), (base[0] - px * 0.075, base[1] - py * 0.075)]
            self.ax.add_patch(Polygon(tri, closed=True, facecolor="white", edgecolor=LINE, lw=0.9, zorder=4))
        elif kind in ("assoc", "dep", "compose", "aggregate"):
            if kind in ("assoc", "dep"):
                for sgn in (1, -1):
                    self.ax.plot([x2, x2 - ux * 0.11 + sgn * px * 0.055], [y2, y2 - uy * 0.11 + sgn * py * 0.055],
                                 color=LINE, lw=0.9, zorder=4)
            else:
                for sgn in (1, -1):
                    self.ax.plot([x2, x2 - ux * 0.11 + sgn * px * 0.055], [y2, y2 - uy * 0.11 + sgn * py * 0.055],
                                 color=LINE, lw=0.9, zorder=4)
                qx, qy = -sux, -suy
                ppx, ppy = -suy, sux
                tip = (sx1, sy1)
                mid = (sx1 + sux * 0.1, sy1 + suy * 0.1)
                far = (sx1 + sux * 0.2, sy1 + suy * 0.2)
                dia = [tip, (mid[0] + ppx * 0.055, mid[1] + ppy * 0.055), far, (mid[0] - ppx * 0.055, mid[1] - ppy * 0.055)]
                self.ax.add_patch(Polygon(dia, closed=True, facecolor=LINE if kind == "compose" else "white",
                                          edgecolor=LINE, lw=0.9, zorder=4))
        if label:
            if label_at is None:
                mx, my = (pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2
            else:
                mx, my = label_at
            self.text(mx + label_off[0], my + label_off[1], label, size=size, zorder=5,
                      bbox=dict(facecolor="white", edgecolor="none", pad=0.6))

    def bus(self, parent_pt, child_pts, kind="inherit", bus_y=None):
        """Tree-style generalization: children join a horizontal bus, one arrow to the parent."""
        px, py = parent_pt
        if bus_y is None:
            bus_y = (py + max(c[1] for c in child_pts)) / 2
        xs = [c[0] for c in child_pts] + [px]
        dashed = kind == "realize"
        self.ax.plot([min(xs), max(xs)], [bus_y, bus_y], color=LINE, lw=0.9,
                     ls=(0, (4, 2.5)) if dashed else "-", zorder=1.5)
        for cx, cy in child_pts:
            self.ax.plot([cx, cx], [cy, bus_y], color=LINE, lw=0.9, ls=(0, (4, 2.5)) if dashed else "-", zorder=1.5)
        self.link([(px, bus_y), (px, py)], kind)

    # ---- use case ------------------------------------------------------
    def actor(self, x, y, name):
        ax = self.ax
        ax.add_patch(Ellipse((x, y + 0.42), 0.16, 0.16, facecolor="white", edgecolor=LINE, lw=1, zorder=3))
        ax.plot([x, x], [y + 0.34, y + 0.12], color=LINE, lw=1)
        ax.plot([x - 0.15, x + 0.15], [y + 0.27, y + 0.27], color=LINE, lw=1)
        ax.plot([x, x - 0.12], [y + 0.12, y - 0.06], color=LINE, lw=1)
        ax.plot([x, x + 0.12], [y + 0.12, y - 0.06], color=LINE, lw=1)
        self.text(x, y - 0.17, name, size=FS + 0.8, weight="bold")

    def usecase(self, key, x, y, w, h, label):
        self.ax.add_patch(Ellipse((x, y), w, h, facecolor=FILL, edgecolor=LINE, lw=0.9, zorder=2))
        self.text(x, y, label, size=FS, zorder=3)
        self.boxes[key] = (x - w / 2, y - h / 2, w, h)

    # ---- flowchart -----------------------------------------------------
    def terminal(self, key, x, y, w, h, label):
        self.ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={h/2}",
                                         facecolor=HEAD_FILL, edgecolor=LINE, lw=0.9, zorder=2))
        self.text(x, y, label, size=FS + 0.4, zorder=3)
        self.boxes[key] = (x - w / 2, y - h / 2, w, h)

    def process(self, key, x, y, w, h, lines):
        self.ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, facecolor=FILL, edgecolor=LINE, lw=0.9, zorder=2))
        for i, line in enumerate(lines):
            self.text(x, y + (len(lines) - 1) * 0.085 - i * 0.17, line, size=FS + 0.2, zorder=3)
        self.boxes[key] = (x - w / 2, y - h / 2, w, h)

    def decision(self, key, x, y, w, h, label):
        pts = [(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)]
        self.ax.add_patch(Polygon(pts, closed=True, facecolor="#fff6e0", edgecolor=LINE, lw=0.9, zorder=2))
        self.text(x, y, label, size=FS + 0.2, zorder=3)
        self.boxes[key] = (x - w / 2, y - h / 2, w, h)


def comb(d, parent_pt, children, spine_x, kind="inherit"):
    """Vertical spine straight up to the parent's bottom edge; children hang to the right of it."""
    px, py = parent_pt
    ls = (0, (4, 2.5)) if kind == "realize" else "-"
    ys = []
    for key in children:
        x, y, w, h = d.boxes[key]
        cy = y + h / 2
        ys.append(cy)
        d.ax.plot([spine_x, x], [cy, cy], color=LINE, lw=0.9, ls=ls, zorder=1.5)
    d.link([(spine_x, min(ys)), (spine_x, py)], kind)
