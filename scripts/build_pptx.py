#!/usr/bin/env python3
"""Build the developer handoff deck from qa-lens.json + images/<ID>.png.

Slide 1..n: summary (run info, counts by severity, code table).
Then one slide per bug, sorted Critical → Suggestion.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_lens import SEVERITIES, fail, load_config, load_store, out, out_dir, resolve_root, sort_key  # noqa: E402

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Inches, Pt
except ImportError:
    fail("python-pptx is not installed: python -m pip install python-pptx")

SEV_COLOR = {"Critical": "C62828", "High": "EF6C00", "Medium": "F9A825", "Low": "1E88E5", "Suggestion": "757575"}
NAVY, INK, MUTED, LINE = "1F4E79", "212121", "616161", "E0E0E0"
FONT = "Leelawadee UI"
TABLE_ROWS_PER_SLIDE = 12


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


def style_run(run, size=14, bold=False, color=INK):
    f = run.font
    f.size, f.bold, f.color.rgb = Pt(size), bold, rgb(color)
    f.name = FONT
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):  # Thai lives in the complex-script slot
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", FONT)


def text_box(slide, x, y, w, h, paragraphs, anchor=MSO_ANCHOR.TOP):
    """paragraphs: list of (text, size, bold, color) or list of such lists for mixed runs."""
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap, tf.vertical_anchor = True, anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        for text, size, bold, color in (para if isinstance(para, list) else [para]):
            r = p.add_run()
            r.text = text
            style_run(r, size, bold, color)
        p.space_after = Pt(4)
    return tb


def badge(slide, x, y, text, color, w=Inches(1.4), h=Inches(0.36), size=12):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    s.fill.solid(); s.fill.fore_color.rgb = rgb(color); s.line.fill.background()
    tf = s.text_frame; tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = text; style_run(r, size, True, "FFFFFF")
    return s


def clip(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def header(slide, prs, title, subtitle=None):
    """Title shrinks with length and is capped at two lines, so it never reaches the image."""
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.12))
    bar.fill.solid(); bar.fill.fore_color.rgb = rgb(NAVY); bar.line.fill.background()
    size = 26 if len(title) <= 45 else 22 if len(title) <= 65 else 20
    paras = [(clip(title, 90), size, True, INK)]
    if subtitle:
        paras.append((clip(subtitle, 120), 12, False, MUTED))
    text_box(slide, Inches(0.4), Inches(0.2), Inches(10.8), Inches(1.0), paras)


def summary_slides(prs, data, bugs, project):
    blank = prs.slide_layouts[6]
    run = data["runs"][-1] if data["runs"] else {}
    chunks = [bugs[i:i + TABLE_ROWS_PER_SLIDE] for i in range(0, len(bugs), TABLE_ROWS_PER_SLIDE)] or [[]]
    for page_no, chunk in enumerate(chunks, 1):
        s = prs.slides.add_slide(blank)
        more = f"  (ต่อ {page_no}/{len(chunks)})" if len(chunks) > 1 else ""
        header(s, prs, f"QA Lens: {project}{more}",
               f"Run {run.get('id', '-')} · {run.get('date', '-')} · {run.get('base_url', '')} {run.get('env', '')}")
        x = Inches(0.4)
        for sev in SEVERITIES:
            n = sum(1 for b in bugs if b["severity"] == sev)
            badge(s, x, Inches(1.25), f"{sev}  {n}", SEV_COLOR[sev], w=Inches(1.9), h=Inches(0.42), size=13)
            x += Inches(2.05)
        if not chunk:
            text_box(s, Inches(0.4), Inches(2.0), Inches(12), Inches(1), [("ไม่มี bug ในรอบนี้", 18, False, MUTED)])
            continue
        rows, cols = len(chunk) + 1, 5
        tbl = s.shapes.add_table(rows, cols, Inches(0.4), Inches(1.9), Inches(12.5), Inches(0.4) * rows).table
        widths = [0.8, 6.2, 1.5, 1.6, 2.4]
        for i, w in enumerate(widths):
            tbl.columns[i].width = Inches(w)
        for c, h in enumerate(["ID", "Title", "Severity", "Status", "Page"]):
            cell = tbl.cell(0, c); cell.fill.solid(); cell.fill.fore_color.rgb = rgb(NAVY)
            r = cell.text_frame.paragraphs[0].add_run(); r.text = h; style_run(r, 12, True, "FFFFFF")
        for ri, b in enumerate(chunk, 1):
            vals = [b["id"], clip(b["title"], 70), b["severity"], b["status"], clip(b["page"], 28)]
            for c, v in enumerate(vals):
                cell = tbl.cell(ri, c); cell.fill.solid()
                cell.fill.fore_color.rgb = rgb("FFFFFF" if ri % 2 else "F5F7FA")
                r = cell.text_frame.paragraphs[0].add_run(); r.text = str(v)
                style_run(r, 11, c in (0, 2), SEV_COLOR[b["severity"]] if c == 2 else INK)


def bug_slide(prs, b, od: Path):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, prs, f"{b['id']} – {b['title']}", f"{b['category']} · {b['page']} · Status: {b['status']}")
    badge(s, Inches(11.5), Inches(0.35), b["severity"], SEV_COLOR[b["severity"]])

    # image area (left); prefer the readable crop capture.py makes for tall full-page shots
    ax, ay, aw, ah = Inches(0.4), Inches(1.4), Inches(8.6), Inches(5.15)
    crop = od / ".deck" / f"{b['id']}.png"
    img = crop if crop.exists() else od / b["image"]
    if img.exists():
        from PIL import Image
        with Image.open(img) as im:
            iw, ih = im.size
        scale = min(aw / iw, ah / ih)
        w, h = int(iw * scale), int(ih * scale)
        pic = s.shapes.add_picture(str(img), ax, ay, Emu(w), Emu(h))
        pic.line.color.rgb = rgb(LINE)
        url_y = ay + Emu(h) + Inches(0.08)
    else:
        ph = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, ax, ay, aw, ah)
        ph.fill.solid(); ph.fill.fore_color.rgb = rgb("F5F5F5"); ph.line.color.rgb = rgb(LINE)
        r = ph.text_frame.paragraphs[0].add_run(); r.text = f"ไม่พบภาพ {b['image']}"
        style_run(r, 16, False, MUTED)
        url_y = ay + ah + Inches(0.08)

    if b["urls"]:
        tb = s.shapes.add_textbox(ax, url_y, aw, Inches(0.5))
        tb.text_frame.word_wrap = True
        r = tb.text_frame.paragraphs[0].add_run(); r.text = b["urls"][0]
        style_run(r, 10, False, "1565C0"); r.font.underline = True
        r.hyperlink.address = b["urls"][0]

    # detail panel (right). Each value is capped so four sections always fit the panel;
    # the full text and the repro steps are in the speaker notes and in qa-lens.md.
    paras = []
    for label, val, cap in (("Expected", b["expected"], 170), ("Actual", b["actual"], 170),
                            ("Suggested fix", b["suggested_fix"], 150),
                            ("Code", b["code_location"], 90)):
        if val:
            paras.append((label, 11, True, MUTED))
            paras.append((clip(val, cap), 12, label == "Actual", INK))
    if b["steps"]:
        paras.append((f"Steps to reproduce: {len(b['steps'])} ขั้นตอน (ดูใน speaker notes)", 10, False, MUTED))
    panel = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.2), Inches(1.4), Inches(3.75), Inches(5.45))
    panel.fill.solid(); panel.fill.fore_color.rgb = rgb("F5F7FA"); panel.line.fill.background()
    text_box(s, Inches(9.3), Inches(1.5), Inches(3.55), Inches(5.25), paras or [("-", 12, False, MUTED)])

    # speaker notes: everything a dev needs, copyable
    env = " · ".join(str(v) for v in (b.get("environment") or {}).values() if v)
    notes = [f"{b['id']} [{b['severity']}] {b['title']}", f"Page: {b['page']}",
             "URL: " + ", ".join(b["urls"]), f"Environment: {env}", "Steps:"]
    notes += [f"  {i}. {st}" for i, st in enumerate(b["steps"], 1)]
    notes += [f"Expected: {b['expected']}", f"Actual: {b['actual']}",
              f"Code: {b['code_location']}", f"Fix: {b['suggested_fix']}"]
    if b["notes"]:
        notes.append(f"Notes: {b['notes']}")
    s.notes_slide.notes_text_frame.text = "\n".join(notes)


def main() -> None:
    global FONT
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root")
    p.add_argument("--status", default="Open,Retest", help="comma list of statuses to include")
    p.add_argument("--all", action="store_true", help="include every status")
    p.add_argument("--out", help="output .pptx path")
    a = p.parse_args()

    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    FONT = cfg.get("pptx_font", FONT)
    data = load_store(root)
    od = out_dir(root, cfg)
    wanted = {s.strip() for s in a.status.split(",")}
    bugs = sorted((b for b in data["bugs"] if a.all or b["status"] in wanted), key=sort_key)

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    summary_slides(prs, data, bugs, data["project"])
    for b in bugs:
        bug_slide(prs, b, od)

    dest = Path(a.out) if a.out else od / f"qa-lens-{dt.date.today().isoformat()}.pptx"
    try:
        prs.save(dest)
    except PermissionError:
        fail(f"{dest} is open in PowerPoint; close it and run again.")
    out({"ok": True, "pptx": str(dest), "slides": len(prs.slides), "bugs": [b["id"] for b in bugs],
         "missing_images": [b["id"] for b in bugs if not (od / b["image"]).exists()]})


if __name__ == "__main__":
    main()
