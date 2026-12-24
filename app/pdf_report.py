from __future__ import annotations

import ctypes
import ctypes.util
import math
import tempfile
from pathlib import Path
from typing import Any

# A4 portrait in points (72 pt/in)
PAGE_W = 595.28
PAGE_H = 841.89
MARGIN_L = 36.0
MARGIN_R = 36.0
MARGIN_T = 36.0
MARGIN_B = 42.0
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R
BODY_BOTTOM = PAGE_H - MARGIN_B

PANGO_SCALE = 1024
PANGO_WRAP_WORD_CHAR = 2
PANGO_ALIGN_LEFT = 0
PANGO_ALIGN_CENTER = 1
PANGO_ALIGN_RIGHT = 2

# Palette (matching web UI clinical slate/teal aesthetic)
C_NAVY = (0.059, 0.161, 0.259)       # #0F2942
C_TEAL = (0.051, 0.478, 0.435)       # #0D7A6F
C_TEXT = (0.118, 0.161, 0.231)       # #1E293B
C_MUTED = (0.392, 0.455, 0.545)      # #64748B
C_BORDER = (0.824, 0.859, 0.902)     # #D2DBE6
C_BG_SOFT = (0.961, 0.973, 0.984)    # #F5F8FB
C_WHITE = (1.0, 1.0, 1.0)

C_OK_BG = (0.906, 0.969, 0.941)
C_OK_FG = (0.043, 0.420, 0.290)
C_ERR_BG = (0.996, 0.918, 0.918)
C_ERR_FG = (0.690, 0.125, 0.125)
C_WARN_BG = (1.000, 0.957, 0.871)
C_WARN_FG = (0.635, 0.353, 0.020)
C_INFO_BG = (0.914, 0.949, 0.992)
C_INFO_FG = (0.114, 0.306, 0.651)
C_GRAY_BG = (0.945, 0.953, 0.965)
C_GRAY_FG = (0.302, 0.357, 0.431)

STATUS_COLORS = {
    "passed": (C_OK_BG, C_OK_FG),
    "failed": (C_ERR_BG, C_ERR_FG),
    "not_testable": (C_GRAY_BG, C_GRAY_FG),
    "pending": (C_INFO_BG, C_INFO_FG),
    "blind_waiting": (C_WARN_BG, C_WARN_FG),
    "conflict": (C_ERR_BG, C_ERR_FG),
}

_LIBS_CACHE: dict[str, Any] | None = None


def _load_libs() -> dict[str, Any]:
    global _LIBS_CACHE
    if _LIBS_CACHE is not None:
        return _LIBS_CACHE

    cairo_name = ctypes.util.find_library("cairo") or "libcairo.so.2"
    pango_name = ctypes.util.find_library("pango-1.0") or "libpango-1.0.so.0"
    pangocairo_name = ctypes.util.find_library("pangocairo-1.0") or "libpangocairo-1.0.so.0"
    gobject_name = ctypes.util.find_library("gobject-2.0") or "libgobject-2.0.so.0"

    cairo = ctypes.CDLL(cairo_name)
    pango = ctypes.CDLL(pango_name)
    pc = ctypes.CDLL(pangocairo_name)
    gobj = ctypes.CDLL(gobject_name)

    vp = ctypes.c_void_p
    d = ctypes.c_double
    i = ctypes.c_int
    cp = ctypes.c_char_p

    # Cairo bindings
    cairo.cairo_pdf_surface_create.argtypes = [cp, d, d]
    cairo.cairo_pdf_surface_create.restype = vp
    cairo.cairo_surface_status.argtypes = [vp]
    cairo.cairo_surface_status.restype = i
    cairo.cairo_surface_finish.argtypes = [vp]
    cairo.cairo_surface_finish.restype = None
    cairo.cairo_surface_destroy.argtypes = [vp]
    cairo.cairo_surface_destroy.restype = None
    cairo.cairo_create.argtypes = [vp]
    cairo.cairo_create.restype = vp
    cairo.cairo_destroy.argtypes = [vp]
    cairo.cairo_destroy.restype = None
    cairo.cairo_show_page.argtypes = [vp]
    cairo.cairo_show_page.restype = None
    cairo.cairo_set_source_rgb.argtypes = [vp, d, d, d]
    cairo.cairo_set_source_rgb.restype = None
    cairo.cairo_set_line_width.argtypes = [vp, d]
    cairo.cairo_set_line_width.restype = None
    cairo.cairo_rectangle.argtypes = [vp, d, d, d, d]
    cairo.cairo_rectangle.restype = None
    cairo.cairo_fill.argtypes = [vp]
    cairo.cairo_fill.restype = None
    cairo.cairo_stroke.argtypes = [vp]
    cairo.cairo_stroke.restype = None
    cairo.cairo_fill_preserve.argtypes = [vp]
    cairo.cairo_fill_preserve.restype = None
    cairo.cairo_move_to.argtypes = [vp, d, d]
    cairo.cairo_move_to.restype = None
    cairo.cairo_line_to.argtypes = [vp, d, d]
    cairo.cairo_line_to.restype = None
    cairo.cairo_new_path.argtypes = [vp]
    cairo.cairo_new_path.restype = None
    cairo.cairo_close_path.argtypes = [vp]
    cairo.cairo_close_path.restype = None
    cairo.cairo_arc.argtypes = [vp, d, d, d, d, d]
    cairo.cairo_arc.restype = None
    cairo.cairo_save.argtypes = [vp]
    cairo.cairo_save.restype = None
    cairo.cairo_restore.argtypes = [vp]
    cairo.cairo_restore.restype = None

    # PangoCairo bindings
    pc.pango_cairo_create_layout.argtypes = [vp]
    pc.pango_cairo_create_layout.restype = vp
    pc.pango_cairo_show_layout.argtypes = [vp, vp]
    pc.pango_cairo_show_layout.restype = None

    # Pango bindings
    pango.pango_font_description_from_string.argtypes = [cp]
    pango.pango_font_description_from_string.restype = vp
    pango.pango_font_description_free.argtypes = [vp]
    pango.pango_font_description_free.restype = None
    pango.pango_layout_set_font_description.argtypes = [vp, vp]
    pango.pango_layout_set_font_description.restype = None
    pango.pango_layout_set_width.argtypes = [vp, i]
    pango.pango_layout_set_width.restype = None
    pango.pango_layout_set_wrap.argtypes = [vp, i]
    pango.pango_layout_set_wrap.restype = None
    pango.pango_layout_set_alignment.argtypes = [vp, i]
    pango.pango_layout_set_alignment.restype = None
    pango.pango_layout_set_text.argtypes = [vp, cp, i]
    pango.pango_layout_set_text.restype = None
    pango.pango_layout_get_size.argtypes = [vp, ctypes.POINTER(i), ctypes.POINTER(i)]
    pango.pango_layout_get_size.restype = None
    pango.pango_layout_set_spacing.argtypes = [vp, i]
    pango.pango_layout_set_spacing.restype = None

    # GObject bindings
    gobj.g_object_unref.argtypes = [vp]
    gobj.g_object_unref.restype = None

    _LIBS_CACHE = {"cairo": cairo, "pango": pango, "pc": pc, "gobj": gobj}
    return _LIBS_CACHE


class _PdfCanvas:
    def __init__(self, pdf_path: Path, total_pages: int | None, report_title: str, generated_cz: str) -> None:
        libs = _load_libs()
        self.cairo = libs["cairo"]
        self.pango = libs["pango"]
        self.pc = libs["pc"]
        self.gobj = libs["gobj"]
        self.total_pages = total_pages
        self.report_title = report_title
        self.generated_cz = generated_cz
        self.page_num = 1
        self.y = MARGIN_T
        self._font_cache: dict[str, int] = {}

        self.surface = self.cairo.cairo_pdf_surface_create(str(pdf_path).encode("utf-8"), PAGE_W, PAGE_H)
        if not self.surface or self.cairo.cairo_surface_status(self.surface) != 0:
            raise RuntimeError("Nepodařilo se inicializovat PDF povrch (Cairo).")
        self.cr = self.cairo.cairo_create(self.surface)

    def _get_font(self, size: float, bold: bool = False) -> int:
        key = f"{'B' if bold else 'R'}:{size:.1f}"
        if key not in self._font_cache:
            weight = "Bold " if bold else ""
            desc_str = f"DejaVu Sans {weight}{size:.1f}px".encode("utf-8")
            self._font_cache[key] = self.pango.pango_font_description_from_string(desc_str)
        return self._font_cache[key]

    def _make_layout(
        self,
        text: str,
        width: float,
        size: float = 8.0,
        bold: bool = False,
        align: int = PANGO_ALIGN_LEFT,
        line_spacing: float = 0.5,
    ) -> tuple[int, float, float]:
        layout = self.pc.pango_cairo_create_layout(self.cr)
        self.pango.pango_layout_set_font_description(layout, self._get_font(size, bold))
        if width > 0:
            self.pango.pango_layout_set_width(layout, int(width * PANGO_SCALE))
            self.pango.pango_layout_set_wrap(layout, PANGO_WRAP_WORD_CHAR)
        else:
            self.pango.pango_layout_set_width(layout, -1)
        self.pango.pango_layout_set_alignment(layout, align)
        self.pango.pango_layout_set_spacing(layout, int(line_spacing * PANGO_SCALE))
        encoded = (text or "").encode("utf-8")
        self.pango.pango_layout_set_text(layout, encoded, len(encoded))
        w = ctypes.c_int(0)
        h = ctypes.c_int(0)
        self.pango.pango_layout_get_size(layout, ctypes.byref(w), ctypes.byref(h))
        return layout, w.value / PANGO_SCALE, h.value / PANGO_SCALE

    def measure_text(self, text: str, width: float, size: float = 8.0, bold: bool = False, line_spacing: float = 0.5) -> tuple[float, float]:
        layout, tw, th = self._make_layout(text, width, size, bold, PANGO_ALIGN_LEFT, line_spacing)
        self.gobj.g_object_unref(layout)
        return tw, th

    def draw_text(
        self,
        text: str,
        x: float,
        y: float,
        width: float,
        size: float = 8.0,
        bold: bool = False,
        color: tuple[float, float, float] = C_TEXT,
        align: int = PANGO_ALIGN_LEFT,
        line_spacing: float = 0.5,
    ) -> float:
        layout, _tw, th = self._make_layout(text, width, size, bold, align, line_spacing)
        self.cairo.cairo_set_source_rgb(self.cr, *color)
        self.cairo.cairo_move_to(self.cr, x, y)
        self.pc.pango_cairo_show_layout(self.cr, layout)
        self.gobj.g_object_unref(layout)
        return th

    def draw_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: tuple[float, float, float] | None = None,
        stroke: tuple[float, float, float] | None = None,
        line_width: float = 0.6,
        radius: float = 0.0,
    ) -> None:
        self.cairo.cairo_new_path(self.cr)
        if radius > 0:
            r = min(radius, w / 2.0, h / 2.0)
            self.cairo.cairo_arc(self.cr, x + w - r, y + r, r, -math.pi / 2, 0)
            self.cairo.cairo_arc(self.cr, x + w - r, y + h - r, r, 0, math.pi / 2)
            self.cairo.cairo_arc(self.cr, x + r, y + h - r, r, math.pi / 2, math.pi)
            self.cairo.cairo_arc(self.cr, x + r, y + r, r, math.pi, 3 * math.pi / 2)
            self.cairo.cairo_close_path(self.cr)
        else:
            self.cairo.cairo_rectangle(self.cr, x, y, w, h)

        if fill is not None and stroke is not None:
            self.cairo.cairo_set_source_rgb(self.cr, *fill)
            self.cairo.cairo_fill_preserve(self.cr)
            self.cairo.cairo_set_source_rgb(self.cr, *stroke)
            self.cairo.cairo_set_line_width(self.cr, line_width)
            self.cairo.cairo_stroke(self.cr)
        elif fill is not None:
            self.cairo.cairo_set_source_rgb(self.cr, *fill)
            self.cairo.cairo_fill(self.cr)
        elif stroke is not None:
            self.cairo.cairo_set_source_rgb(self.cr, *stroke)
            self.cairo.cairo_set_line_width(self.cr, line_width)
            self.cairo.cairo_stroke(self.cr)

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color: tuple[float, float, float] = C_BORDER, lw: float = 0.6) -> None:
        self.cairo.cairo_new_path(self.cr)
        self.cairo.cairo_set_source_rgb(self.cr, *color)
        self.cairo.cairo_set_line_width(self.cr, lw)
        self.cairo.cairo_move_to(self.cr, x1, y1)
        self.cairo.cairo_line_to(self.cr, x2, y2)
        self.cairo.cairo_stroke(self.cr)

    def _draw_footer(self) -> None:
        fy = PAGE_H - 28.0
        self.draw_line(MARGIN_L, fy - 4, PAGE_W - MARGIN_R, fy - 4, C_BORDER, 0.5)
        self.draw_text(
            f"{self.report_title}  ·  Generováno: {self.generated_cz}",
            MARGIN_L,
            fy,
            CONTENT_W * 0.72,
            size=6.8,
            color=C_MUTED,
        )
        page_label = (
            f"Strana {self.page_num} z {self.total_pages}"
            if self.total_pages is not None
            else f"Strana {self.page_num}"
        )
        self.draw_text(
            page_label,
            MARGIN_L + CONTENT_W * 0.72,
            fy,
            CONTENT_W * 0.28,
            size=6.8,
            bold=True,
            color=C_MUTED,
            align=PANGO_ALIGN_RIGHT,
        )

    def new_page(self) -> None:
        self._draw_footer()
        self.cairo.cairo_show_page(self.cr)
        self.page_num += 1
        self.y = MARGIN_T
        # Subtle running mini header on continuation pages
        self.draw_text(self.report_title, MARGIN_L, self.y - 16, CONTENT_W, size=6.8, color=C_MUTED)
        self.draw_line(MARGIN_L, self.y - 4, PAGE_W - MARGIN_R, self.y - 4, C_BORDER, 0.4)
        self.y += 4

    def ensure_space(self, needed_h: float) -> bool:
        if self.y + needed_h > BODY_BOTTOM:
            self.new_page()
            return True
        return False

    def draw_section_heading(self, num: str, title: str, min_space: float = 72.0) -> None:
        self.ensure_space(min_space)
        self.y += 7
        self.draw_rect(MARGIN_L, self.y + 1, 3.0, 14.0, fill=C_TEAL, radius=1.0)
        self.draw_text(f"{num}. {title}", MARGIN_L + 9, self.y, CONTENT_W - 9, size=10.5, bold=True, color=C_NAVY)
        self.y += 18
        self.draw_line(MARGIN_L, self.y, PAGE_W - MARGIN_R, self.y, C_BORDER, 0.7)
        self.y += 5

    def draw_badge(self, text: str, x: float, y: float, bg: tuple[float, float, float], fg: tuple[float, float, float], size: float = 6.5) -> float:
        tw, th = self.measure_text(text, 0, size=size, bold=True)
        bw = tw + 8
        bh = th + 3.5
        self.draw_rect(x, y, bw, bh, fill=bg, radius=2.5)
        self.draw_text(text, x + 4, y + 1.8, tw + 2, size=size, bold=True, color=fg)
        return bw

    def finish(self) -> int:
        self._draw_footer()
        self.cairo.cairo_show_page(self.cr)
        total = self.page_num
        for fd in self._font_cache.values():
            self.pango.pango_font_description_free(fd)
        self._font_cache.clear()
        self.cairo.cairo_destroy(self.cr)
        self.cairo.cairo_surface_finish(self.surface)
        self.cairo.cairo_surface_destroy(self.surface)
        return total


def _draw_table_header(c: _PdfCanvas, cols: list[tuple[str, float, int]]) -> None:
    max_h = 10.0
    for label, w, _align in cols:
        _, th = c.measure_text(label, w - 8, size=6.6, bold=True)
        if th > max_h:
            max_h = th
    h = max(18.0, max_h + 8.0)
    c.draw_rect(MARGIN_L, c.y, CONTENT_W, h, fill=C_NAVY)
    x = MARGIN_L
    for label, w, align in cols:
        c.draw_text(label, x + 4, c.y + 4.0, w - 8, size=6.6, bold=True, color=C_WHITE, align=align)
        x += w
    c.y += h


def _render_report(pdf_path: Path, report_data: dict[str, Any], exported_by_name: str, total_pages: int | None) -> int:
    main_v = report_data["main_version"]
    inc_vs = report_data["incremental_versions"]
    combined = report_data["combined_counts"]
    groups = report_data["groups"]
    pending_items = report_data["pending_items"]
    conflicts = report_data["conflicts"]
    version_items_map = report_data["version_items"]
    generated_cz = report_data["generated_at_cz"]

    title_str = f"NIS Chameleon — Report testování verze {main_v['version_number']}"
    c = _PdfCanvas(pdf_path, total_pages, title_str, generated_cz)

    # ── Top Cover Banner ─────────────────────────────────────────
    banner_h = 62.0
    c.draw_rect(MARGIN_L, c.y, CONTENT_W, banner_h, fill=C_NAVY, radius=4.0)
    c.draw_text("RELEASE MANAGER · NIS CHAMELEON", MARGIN_L + 14, c.y + 10, CONTENT_W - 28, size=7.2, bold=True, color=(0.56, 0.85, 0.82))
    c.draw_text(f"Souhrnný report testování — hlavní verze {main_v['version_number']}", MARGIN_L + 14, c.y + 23, CONTENT_W - 140, size=14.0, bold=True, color=C_WHITE)
    meta_line = f"Založeno: {main_v['created_at_cz']}  ·  Termín: {main_v['due_at_cz']}  ·  Exportoval: {exported_by_name} ({generated_cz})"
    c.draw_text(meta_line, MARGIN_L + 14, c.y + 44, CONTENT_W - 28, size=7.0, color=(0.82, 0.87, 0.92))

    # Status pill on top right of banner
    st_text = main_v["status_label"].upper()
    st_w, st_h = c.measure_text(st_text, 0, size=7.0, bold=True)
    pill_bg = C_OK_BG if main_v["status"] == "deployed" else (C_INFO_BG if main_v["status"] == "open" else C_GRAY_BG)
    pill_fg = C_OK_FG if main_v["status"] == "deployed" else (C_INFO_FG if main_v["status"] == "open" else C_GRAY_FG)
    c.draw_rect(MARGIN_L + CONTENT_W - st_w - 28, c.y + 20, st_w + 16, st_h + 7, fill=pill_bg, radius=3.0)
    c.draw_text(st_text, MARGIN_L + CONTENT_W - st_w - 20, c.y + 23.5, st_w + 4, size=7.0, bold=True, color=pill_fg)
    c.y += banner_h + 10

    # Approval box (if deployed)
    if main_v["status"] == "deployed" and main_v.get("approved_by"):
        box_h = 34.0
        c.draw_rect(MARGIN_L, c.y, CONTENT_W, box_h, fill=C_OK_BG, stroke=C_OK_FG, line_width=0.7, radius=3.0)
        c.draw_text("SCHVÁLENÍ NASAZENÍ (VERZE UZAMČENA)", MARGIN_L + 10, c.y + 6, CONTENT_W - 20, size=6.6, bold=True, color=C_OK_FG)
        c.draw_text(
            f"Schválil(a): {main_v['approved_by']}   ·   Datum schválení: {main_v.get('approved_at_cz') or main_v.get('approved_at') or '-'}   ·   Uzamčeno: {main_v.get('locked_at_cz') or '-'}",
            MARGIN_L + 10,
            c.y + 18,
            CONTENT_W - 20,
            size=8.0,
            bold=True,
            color=C_TEXT,
        )
        c.y += box_h + 10

    # KPI summary strip
    kpis = [
        ("Celkem scénářů", str(combined["total"]), C_BG_SOFT, C_NAVY),
        ("Úspěšné", str(combined["passed"]), C_OK_BG, C_OK_FG),
        ("Neúspěšné / Blokry", f"{combined['failed']} ({combined['blockers']})", C_ERR_BG if combined["blockers"] else C_BG_SOFT, C_ERR_FG if combined["failed"] else C_NAVY),
        ("Neprovedené / Po term.", f"{combined['pending']} ({combined['overdue']})", C_WARN_BG if combined["overdue"] else C_BG_SOFT, C_WARN_FG if combined["overdue"] else C_NAVY),
        ("Nelze otestovat", str(combined["not_testable"]), C_GRAY_BG, C_GRAY_FG),
    ]
    gap = 6.0
    kw = (CONTENT_W - gap * (len(kpis) - 1)) / len(kpis)
    kh = 38.0
    for idx, (label, val, bg, fg) in enumerate(kpis):
        kx = MARGIN_L + idx * (kw + gap)
        c.draw_rect(kx, c.y, kw, kh, fill=bg, stroke=C_BORDER, line_width=0.5, radius=3.0)
        c.draw_text(label, kx + 7, c.y + 6, kw - 14, size=6.2, bold=True, color=C_MUTED)
        c.draw_text(val, kx + 7, c.y + 18, kw - 14, size=11.5, bold=True, color=fg)
    c.y += kh + 6

    # Note if main version has a note
    if main_v.get("note"):
        _, nh = c.measure_text(f"Poznámka k verzi: {main_v['note']}", CONTENT_W - 16, size=7.2)
        c.draw_rect(MARGIN_L, c.y, CONTENT_W, nh + 8, fill=C_BG_SOFT, stroke=C_BORDER, line_width=0.4, radius=2.0)
        c.draw_text(f"Poznámka k verzi: {main_v['note']}", MARGIN_L + 8, c.y + 4, CONTENT_W - 16, size=7.2, color=C_TEXT)
        c.y += nh + 12

    # ── 1. Rozsah testování ───────────────────────────────────────
    c.draw_section_heading("1", "Rozsah testování (hlavní a přírůstkové verze)")
    scope_cols = [
        ("Verze", 56, PANGO_ALIGN_LEFT),
        ("Typ", 68, PANGO_ALIGN_LEFT),
        ("Stav", 90, PANGO_ALIGN_LEFT),
        ("Založeno", 80, PANGO_ALIGN_LEFT),
        ("Termín (2 dny)", 80, PANGO_ALIGN_LEFT),
        ("Skupin", 44, PANGO_ALIGN_CENTER),
        ("Scénářů", 48, PANGO_ALIGN_CENTER),
        ("Blokry", 57.28, PANGO_ALIGN_CENTER),
    ]
    _draw_table_header(c, scope_cols)
    for idx, vm in enumerate([main_v, *inc_vs]):
        c.ensure_space(18)
        bg = C_WHITE if idx % 2 == 0 else C_BG_SOFT
        rh = 16.5
        c.draw_rect(MARGIN_L, c.y, CONTENT_W, rh, fill=bg, stroke=C_BORDER, line_width=0.35)
        vals = [
            f"v{vm['version_number']}",
            vm["kind_label"],
            vm["status_label"],
            vm["created_at_cz"],
            vm["due_at_cz"],
            str(vm["group_count"]),
            str(vm["counts"]["total"]),
            str(vm["counts"]["blockers"]),
        ]
        x = MARGIN_L
        for vtxt, (_, cw, align) in zip(vals, scope_cols):
            color = C_ERR_FG if (vtxt == str(vm["counts"]["blockers"]) and vm["counts"]["blockers"] > 0 and align == PANGO_ALIGN_CENTER and cw > 50) else C_TEXT
            c.draw_text(vtxt, x + 4, c.y + 4, cw - 8, size=7.0, bold=(cw == 56), color=color, align=align)
            x += cw
        c.y += rh
    c.y += 4

    # ── 2. Souhrnná tabulka po skupinách ──────────────────────────
    c.draw_section_heading("2", "Souhrnný stav testování po skupinách (hlavní + přírůstky)")
    grp_cols = [
        ("Skupina", 136, PANGO_ALIGN_LEFT),
        ("Hlavní tester", 102, PANGO_ALIGN_LEFT),
        ("Celk.", 38, PANGO_ALIGN_CENTER),
        ("Úspěš.", 44, PANGO_ALIGN_CENTER),
        ("Neúsp. (Blokr)", 72, PANGO_ALIGN_CENTER),
        ("Neprov. (Po term.)", 80, PANGO_ALIGN_CENTER),
        ("Nelze", 51.28, PANGO_ALIGN_CENTER),
    ]
    _draw_table_header(c, grp_cols)
    for idx, g in enumerate(groups):
        lead_name = g["lead_tester"]["full_name"] if g.get("lead_tester") else "—"
        cnt = g["counts"]
        _, gh = c.measure_text(g["group_name"], grp_cols[0][1] - 8, size=7.2, bold=True)
        _, lh = c.measure_text(lead_name, grp_cols[1][1] - 8, size=7.0)
        rh = max(17.0, max(gh, lh) + 7.0)
        if c.ensure_space(rh):
            _draw_table_header(c, grp_cols)
        bg = C_WHITE if idx % 2 == 0 else C_BG_SOFT
        c.draw_rect(MARGIN_L, c.y, CONTENT_W, rh, fill=bg, stroke=C_BORDER, line_width=0.35)
        cells = [
            (g["group_name"], True, C_TEXT),
            (lead_name, False, C_MUTED),
            (str(cnt["total"]), True, C_TEXT),
            (str(cnt["passed"]), True, C_OK_FG if cnt["passed"] else C_MUTED),
            (f"{cnt['failed']} ({cnt['blockers']})", bool(cnt["failed"]), C_ERR_FG if cnt["blockers"] else (C_TEXT if cnt["failed"] else C_MUTED)),
            (f"{cnt['pending']} ({cnt['overdue']})", bool(cnt["overdue"]), C_WARN_FG if cnt["overdue"] else (C_TEXT if cnt["pending"] else C_MUTED)),
            (str(cnt["not_testable"]), False, C_GRAY_FG if cnt["not_testable"] else C_MUTED),
        ]
        x = MARGIN_L
        for (txt, bold, color), (_, cw, align) in zip(cells, grp_cols):
            c.draw_text(txt, x + 4, c.y + 4, cw - 8, size=7.0, bold=bold, color=color, align=align)
            x += cw
        c.y += rh
    c.y += 4

    # ── 3. Neprovedené testy ──────────────────────────────────────
    c.draw_section_heading("3", f"Neprovedené testy a čekající dvojí kontroly ({len(pending_items)})")
    if not pending_items:
        c.draw_text("Všechny testy v rozsahu hlavní verze a jejích přírůstkových verzí jsou dokončeny.", MARGIN_L, c.y, CONTENT_W, size=7.8, color=C_OK_FG, bold=True)
        c.y += 14
    else:
        p_cols = [
            ("Verze", 42, PANGO_ALIGN_LEFT),
            ("Skupina", 104, PANGO_ALIGN_LEFT),
            ("Scénář", 175, PANGO_ALIGN_LEFT),
            ("Stav / Dvojí kontrola", 108, PANGO_ALIGN_LEFT),
            ("Termín", 94.28, PANGO_ALIGN_LEFT),
        ]
        _draw_table_header(c, p_cols)
        for idx, it in enumerate(pending_items):
            st_lbl = it["effective_status_label"]
            if it["is_blind_hidden"]:
                st_lbl = "Dvojí kontrola (1/2) — skryto"
            term_lbl = f"{it['version_due_at_cz']}\nPO TERMÍNU" if it["is_overdue"] else it["version_due_at_cz"]
            _, h1 = c.measure_text(it["group_name"], p_cols[1][1] - 8, size=6.9)
            _, h2 = c.measure_text(it["scenario_title"], p_cols[2][1] - 8, size=7.0, bold=True)
            _, h3 = c.measure_text(st_lbl, p_cols[3][1] - 8, size=6.8)
            _, h4 = c.measure_text(term_lbl, p_cols[4][1] - 8, size=6.6, bold=it["is_overdue"])
            rh = max(17.5, max(h1, h2, h3, h4) + 7.5)
            if c.ensure_space(rh):
                _draw_table_header(c, p_cols)
            bg = C_WARN_BG if it["is_overdue"] else (C_WHITE if idx % 2 == 0 else C_BG_SOFT)
            c.draw_rect(MARGIN_L, c.y, CONTENT_W, rh, fill=bg, stroke=C_BORDER, line_width=0.35)
            row_data = [
                (f"v{it['version_number']}", True, C_TEXT),
                (it["group_name"], False, C_MUTED),
                (it["scenario_title"], True, C_TEXT),
                (st_lbl, it["effective_status"] == "conflict", C_ERR_FG if it["effective_status"] == "conflict" else C_WARN_FG if it["is_blind_hidden"] else C_TEXT),
                (term_lbl, it["is_overdue"], C_ERR_FG if it["is_overdue"] else C_MUTED),
            ]
            x = MARGIN_L
            for (txt, bold, color), (_, cw, align) in zip(row_data, p_cols):
                c.draw_text(txt, x + 4, c.y + 3.8, cw - 8, size=6.8, bold=bold, color=color, align=align)
                x += cw
            c.y += rh
        c.y += 4

    # ── 4. Rozpory dvojí slepé kontroly ───────────────────────────
    c.draw_section_heading("4", f"Rozpory dvojí slepé kontroly a jejich rozhodnutí ({len(conflicts)})")
    if not conflicts:
        c.draw_text("V rozsahu této verze nevznikl žádný rozpor v režimu dvojí slepé kontroly.", MARGIN_L, c.y, CONTENT_W, size=7.8, color=C_MUTED)
        c.y += 14
    else:
        for it in conflicts:
            ex_lines = []
            for ex in it["executions"]:
                u_name = ex["executed_by"]["full_name"] if ex.get("executed_by") else "—"
                blk = " [BLOKR]" if ex["result"] == "failed" and ex["is_blocker"] else ""
                hd = f" | HD: {ex['hd_link']}" if ex.get("hd_link") else ""
                note = f"\n   Poznámka: {ex['note']}" if ex.get("note") else ""
                ex_lines.append(f"• {ex['slot']}. kontrola ({ex['executed_role_label']}): {u_name}, {ex['executed_at_cz']} → {ex['result_label']}{blk}{hd}{note}")
            exec_block = "\n".join(ex_lines)
            if it["conflict_resolved"] and it.get("resolution"):
                res = it["resolution"]
                rb = res["resolved_by"]["full_name"] if res.get("resolved_by") else "—"
                r_blk = " [BLOKR]" if res["result"] == "failed" and res["is_blocker"] else ""
                r_hd = f" | HD: {res['hd_link']}" if res.get("hd_link") else ""
                r_note = f" — {res['note']}" if res.get("note") else ""
                res_line = f"ROZHODNUTÍ ({it.get('conflict_decider_label') or ''}): {rb}, {res['resolved_at_cz']} → {res['result_label']}{r_blk}{r_hd}{r_note}"
                res_color = C_OK_FG
            else:
                res_line = f"ROZHODNUTÍ: Čeká na rozhodnutí ({it.get('conflict_decider_label') or 'oprávněný tester'})"
                res_color = C_ERR_FG

            header_txt = f"v{it['version_number']} · {it['group_name']} · {it['scenario_title']}"
            _, hh = c.measure_text(header_txt, CONTENT_W - 16, size=7.8, bold=True)
            _, eh = c.measure_text(exec_block, CONTENT_W - 16, size=7.0)
            _, rlh = c.measure_text(res_line, CONTENT_W - 16, size=7.1, bold=True)
            card_h = hh + eh + rlh + 19.0
            c.ensure_space(card_h + 4)
            c.draw_rect(MARGIN_L, c.y, CONTENT_W, card_h, fill=C_BG_SOFT, stroke=C_ERR_FG if not it["conflict_resolved"] else C_BORDER, line_width=0.6, radius=3.0)
            ty = c.y + 6
            ty += c.draw_text(header_txt, MARGIN_L + 8, ty, CONTENT_W - 16, size=7.8, bold=True, color=C_NAVY) + 3
            ty += c.draw_text(exec_block, MARGIN_L + 8, ty, CONTENT_W - 16, size=7.0, color=C_TEXT) + 4
            c.draw_text(res_line, MARGIN_L + 8, ty, CONTENT_W - 16, size=7.1, bold=True, color=res_color)
            c.y += card_h + 6

    # ── 5. Detailní výsledky testování ────────────────────────────
    c.draw_section_heading("5", "Detailní výsledky testování podle verzí a skupin", min_space=105.0)
    for vm in [main_v, *inc_vs]:
        v_items = version_items_map.get(str(vm["id"]), [])
        c.ensure_space(48)
        sub_txt = f"Verze {vm['version_number']} — {vm['kind_label']}  ({vm['status_label']})  ·  Založeno: {vm['created_at_cz']}  ·  Termín: {vm['due_at_cz']}"
        c.draw_rect(MARGIN_L, c.y, CONTENT_W, 18.0, fill=C_INFO_BG if vm["kind"] == "incremental" else C_BG_SOFT, stroke=C_BORDER, line_width=0.5, radius=2.5)
        c.draw_text(sub_txt, MARGIN_L + 8, c.y + 4.3, CONTENT_W - 16, size=7.8, bold=True, color=C_NAVY)
        c.y += 21

        if not v_items:
            c.draw_text("Žádné scénáře v této verzi.", MARGIN_L + 6, c.y, CONTENT_W, size=7.2, color=C_MUTED)
            c.y += 14
            continue

        # Group items by group name preserving order
        grouped: list[tuple[str, list[dict[str, Any]]]] = []
        seen_g: dict[int, list[dict[str, Any]]] = {}
        for it in v_items:
            gid = it["group_id"]
            if gid not in seen_g:
                bucket: list[dict[str, Any]] = []
                seen_g[gid] = bucket
                grouped.append((it["group_name"], bucket))
            seen_g[gid].append(it)

        det_cols = [
            ("Scénář", 168, PANGO_ALIGN_LEFT),
            ("Výsledek", 94, PANGO_ALIGN_LEFT),
            ("Provedl a čas", 112, PANGO_ALIGN_LEFT),
            ("Poznámka / HD odkaz / Historie", 149.28, PANGO_ALIGN_LEFT),
        ]

        for gname, gitems in grouped:
            c.ensure_space(64)
            c.draw_text(gname, MARGIN_L, c.y + 1, CONTENT_W, size=7.8, bold=True, color=C_TEAL)
            c.y += 12
            _draw_table_header(c, det_cols)

            for idx, it in enumerate(gitems):
                title_txt = it["scenario_title"]
                if it["scenario_is_archived"]:
                    title_txt += " (archivováno)"
                if it["double_check_enabled"]:
                    title_txt += "\n[Dvojí slepá kontrola]"

                res_txt = it["effective_status_label"]
                if it["effective_status"] == "failed" and it["effective_is_blocker"]:
                    res_txt += "\nBLOKR"
                if it["is_overdue"]:
                    res_txt += "\nPO TERMÍNU"

                if it["is_blind_hidden"]:
                    # STRICT BLIND MASKING in PDF!
                    res_txt = "Čeká na 2. kontrolu"
                    if it["is_overdue"]:
                        res_txt += "\nPO TERMÍNU"
                    who_txt = "1/2 dokončeno\n(výsledek skryt)"
                    detail_txt = "Dvojí slepá kontrola není dokončena — výsledek i poznámka prvního testera jsou skryty."
                elif it["effective_status"] == "pending":
                    who_txt = "—"
                    detail_txt = "Dosud neprovedeno."
                else:
                    who_lines = []
                    note_lines = []
                    for ex in it["executions"]:
                        u_name = ex["executed_by"]["full_name"] if ex.get("executed_by") else "—"
                        if it["double_check_enabled"]:
                            who_lines.append(f"{ex['slot']}. {u_name}\n{ex['executed_at_cz']}")
                            ex_lbl = f"{ex['slot']}. kontrola ({ex['result_label']}{' · BLOKR' if ex['result']=='failed' and ex['is_blocker'] else ''})"
                            if ex.get("note"):
                                note_lines.append(f"{ex_lbl}: {ex['note']}")
                            if ex.get("hd_link"):
                                note_lines.append(f"HD: {ex['hd_link']}")
                        else:
                            who_lines.append(f"{u_name}\n{ex['executed_at_cz']}")
                            if ex.get("note"):
                                note_lines.append(ex["note"])
                            if ex.get("hd_link"):
                                note_lines.append(f"HD: {ex['hd_link']}")
                    who_txt = "\n".join(who_lines) if who_lines else "—"

                    if it["has_conflict"] and it["conflict_resolved"] and it.get("resolution"):
                        r = it["resolution"]
                        rb = r["resolved_by"]["full_name"] if r.get("resolved_by") else "—"
                        note_lines.append(f"Rozpor rozhodl(a) {rb} ({r['resolved_at_cz']}): {r['result_label']}{' [BLOKR]' if r['result']=='failed' and r['is_blocker'] else ''}")
                        if r.get("hd_link"):
                            note_lines.append(f"HD rozhodnutí: {r['hd_link']}")
                        if r.get("note"):
                            note_lines.append(f"Zdůvodnění: {r['note']}")
                    elif it["has_conflict"] and not it["conflict_resolved"]:
                        note_lines.append(f"ROZPOR — čeká na rozhodnutí ({it.get('conflict_decider_label') or ''})")

                    if it.get("admin_blocker_override") is not None:
                        note_lines.append(
                            "Překvalifikováno administrátorem: " + ("BLOKR" if it["admin_blocker_override"] else "neblokující")
                        )

                    for h in it["history"][:3]:
                        cb = h["changed_by"]["full_name"] if h.get("changed_by") else "—"
                        if h["change_type"] == "result_edit":
                            note_lines.append(f"Úprava {h['changed_at_cz']} ({cb}): {h['old_result_label']} → {h['new_result_label']}")
                        elif h["change_type"] == "blocker_reclassify":
                            note_lines.append(
                                f"Překval. {h['changed_at_cz']} ({cb}): {'blokr' if h['old_is_blocker'] else 'neblok.'} → {'blokr' if h['new_is_blocker'] else 'neblok.'}"
                            )

                    detail_txt = "\n".join(note_lines) if note_lines else "—"

                _, h0 = c.measure_text(title_txt, det_cols[0][1] - 8, size=6.9, bold=True)
                _, h1 = c.measure_text(res_txt, det_cols[1][1] - 8, size=6.8, bold=True)
                _, h2 = c.measure_text(who_txt, det_cols[2][1] - 8, size=6.6)
                _, h3 = c.measure_text(detail_txt, det_cols[3][1] - 8, size=6.6)
                rh = max(18.0, max(h0, h1, h2, h3) + 6.0)

                if c.ensure_space(rh):
                    c.draw_text(f"{gname} (pokračování)", MARGIN_L, c.y, CONTENT_W, size=7.4, bold=True, color=C_TEAL)
                    c.y += 12
                    _draw_table_header(c, det_cols)

                bg = C_WHITE if idx % 2 == 0 else C_BG_SOFT
                if it["is_overdue"]:
                    bg = C_WARN_BG
                c.draw_rect(MARGIN_L, c.y, CONTENT_W, rh, fill=bg, stroke=C_BORDER, line_width=0.35)

                st_bg, st_fg = STATUS_COLORS.get(it["effective_status"], (C_GRAY_BG, C_GRAY_FG))
                # Draw subtle left color indicator strip for instant visual scan
                c.draw_rect(MARGIN_L, c.y, 2.5, rh, fill=st_fg)

                x = MARGIN_L
                c.draw_text(title_txt, x + 5, c.y + 3.0, det_cols[0][1] - 9, size=6.9, bold=True, color=C_TEXT)
                x += det_cols[0][1]
                c.draw_text(res_txt, x + 4, c.y + 3.0, det_cols[1][1] - 8, size=6.8, bold=True, color=st_fg)
                x += det_cols[1][1]
                c.draw_text(who_txt, x + 4, c.y + 3.0, det_cols[2][1] - 8, size=6.6, color=C_TEXT)
                x += det_cols[2][1]
                c.draw_text(detail_txt, x + 4, c.y + 3.0, det_cols[3][1] - 8, size=6.5, color=C_MUTED if it["effective_status"] == "pending" else C_TEXT)
                c.y += rh
            c.y += 4

    return c.finish()


def generate_version_report_pdf(report_data: dict[str, Any], exported_by_name: str) -> bytes:
    """Dynamicky vygeneruje PDF report v paměti pomocí PangoCairo (neukládá se na disk)."""
    with tempfile.TemporaryDirectory(prefix="rm_pdf_") as tmpdir:
        tmp_path = Path(tmpdir) / "report.pdf"
        # Pass 1: compute total pages
        total_pages = _render_report(tmp_path, report_data, exported_by_name, total_pages=None)
        # Pass 2: render final PDF with exact "Strana X z Y"
        _render_report(tmp_path, report_data, exported_by_name, total_pages=total_pages)
        return tmp_path.read_bytes()
