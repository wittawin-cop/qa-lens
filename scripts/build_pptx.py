#!/usr/bin/env python3
"""Build or update the developer handoff deck from qa-lens.json + images/<ID>.png.

New deck (default):
  summary slide(s), then one slide per bug, sorted Critical → Suggestion.

Update an existing deck in place (e.g. a file synced from SharePoint by OneDrive):
  build_pptx.py --root <root> --update "C:\\Users\\me\\OneDrive - Company\\QA\\deck.pptx"
  * slides are matched by bug code; only what qa-lens drew is replaced, so slides,
    shapes, comments and speaker-note text that people added are kept
  * bugs already in the deck are refreshed (Fixed ones get a FIXED badge, not deleted)
  * new Open/Retest bugs are added after the last bug slide
  * the summary slide(s) are rebuilt at the front
  * the original is backed up to qa-lens/.work/ first; the save is refused if the file
    changed on disk meanwhile (a co-author's edit synced down) or is open in PowerPoint
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_lens import (COVERAGE_ICON, SEVERITIES, fail, has_text_evidence, is_low_confidence,  # noqa: E402
                     is_md_only, load_config,
                     load_store, out, out_dir, resolve_root, sort_key)

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Inches, Pt
except ImportError:
    fail("python-pptx is not installed: python -m pip install python-pptx")

SEV_COLOR = {"Critical": "C62828", "High": "EF6C00", "Medium": "F9A825", "Low": "1E88E5", "Suggestion": "757575"}
STATUS_BADGE = {"Fixed": ("FIXED ✓", "2E7D32"), "Retest": ("RETEST", "8E24AA"),
                "Won't fix": ("WON'T FIX", "616161"), "Duplicate": ("DUPLICATE", "616161")}
NAVY, INK, MUTED, LINE = "1F4E79", "212121", "616161", "E0E0E0"
FONT = "Leelawadee UI"
TABLE_ROWS_PER_SLIDE = 12
TAG = "qa-lens"
NOTES_BEGIN = "▼ qa-lens (auto: this block is rewritten on update; write your notes above or below it)"
NOTES_END = "▲ qa-lens"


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


# ---------------------------------------------------------------- tagging

def tag_slide(slide, key: str) -> None:
    slide._element.cSld.set("name", f"{TAG}:{key}")


def slide_key(slide) -> str | None:
    name = slide._element.cSld.get("name") or ""
    return name[len(TAG) + 1:] if name.startswith(TAG + ":") else None


def tag_shapes_from(slide, start: int, key: str) -> None:
    for i, sh in enumerate(list(slide.shapes)[start:]):
        sh.name = f"{TAG}:{key}:{i}"


# Where qa-lens 1.0/1.1 put its shapes (inches), for decks made before tagging existed.
LEGACY_SPOTS = [(0, 0), (0.4, 0.2), (0.4, 0.25), (11.5, 0.35), (0.4, 1.25), (0.4, 1.4),
                (9.2, 1.25), (9.2, 1.4), (9.3, 1.35), (9.3, 1.5)]


def is_ours(sh) -> bool:
    if sh.name.startswith(TAG + ":"):
        return True
    x, y = sh.left / 914400, sh.top / 914400
    if any(abs(x - lx) < 0.02 and abs(y - ly) < 0.02 for lx, ly in LEGACY_SPOTS):
        return True
    # legacy URL line under the screenshot
    return (sh.shape_type == MSO_SHAPE_TYPE.TEXT_BOX and abs(x - 0.4) < 0.02 and y > 5.5
            and abs(sh.height / 914400 - 0.5) < 0.02)


def remove_shape(slide, sh) -> None:
    el = sh._element
    rid = None
    if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
        blip = el.find(".//" + qn("a:blip"))
        rid = blip.get(qn("r:embed")) if blip is not None else None
    el.getparent().remove(el)
    if rid:
        try:
            slide.part.drop_rel(rid)  # let the old screenshot leave the file
        except Exception:
            pass


def renumber(prs) -> None:
    """Name slide parts slide1..N in deck order.

    add_slide() names the new part slide{N+1}. After a slide is deleted or moved, that
    name can already be taken, and the saved zip then holds two 'slide7.xml' entries,
    which PowerPoint reports as a damaged file. python-pptx renames only on its first
    `prs.slides` access, so do it before every add and before saving.
    """
    prs.part.rename_slide_parts([sid.rId for sid in prs.slides._sldIdLst])


def add_blank_slide(prs):
    renumber(prs)
    return prs.slides.add_slide(prs.slide_layouts[6])


def delete_slide(prs, slide) -> None:
    lst = prs.slides._sldIdLst
    for sid in list(lst):
        if prs.part.related_part(sid.rId) is slide.part:
            prs.part.drop_rel(sid.rId)
            lst.remove(sid)
            return


def move_slide(prs, slide, index: int) -> None:
    lst = prs.slides._sldIdLst
    for sid in list(lst):
        if prs.part.related_part(sid.rId) is slide.part:
            lst.remove(sid)
            lst.insert(index, sid)
            return


# ---------------------------------------------------------------- drawing

def draw_summary(prs, s, data, chunk, bugs, project, page_no, pages):
    start = len(s.shapes)
    run = data["runs"][-1] if data["runs"] else {}
    more = f"  (ต่อ {page_no}/{pages})" if pages > 1 else ""
    header(s, prs, f"QA Lens: {project}{more}",
           f"Run {run.get('id', '-')} · {run.get('date', '-')} · {run.get('base_url', '')} {run.get('env', '')}")
    x = Inches(0.4)
    open_bugs = [b for b in bugs if b["status"] in ("Open", "Retest")]
    for sev in SEVERITIES:
        n = sum(1 for b in open_bugs if b["severity"] == sev)
        badge(s, x, Inches(1.25), f"{sev}  {n}", SEV_COLOR[sev], w=Inches(1.9), h=Inches(0.42), size=13)
        x += Inches(2.05)
    if not chunk:
        text_box(s, Inches(0.4), Inches(2.0), Inches(12), Inches(1), [("ไม่มี bug ในรอบนี้", 18, False, MUTED)])
    else:
        rows, cols = len(chunk) + 1, 5
        tbl = s.shapes.add_table(rows, cols, Inches(0.4), Inches(1.9), Inches(12.5), Inches(0.4) * rows).table
        for i, w in enumerate([0.8, 6.2, 1.5, 1.6, 2.4]):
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
                done = b["status"] not in ("Open", "Retest")
                style_run(r, 11, c in (0, 2), MUTED if done else SEV_COLOR[b["severity"]] if c == 2 else INK)
    tag_shapes_from(s, start, f"summary{page_no}")
    tag_slide(s, f"summary:{page_no}")


COVERAGE_COLOR = {"Tested": "2E7D32", "Partly tested": "F9A825", "Blocked": "C62828",
                  "Not tested": "757575", "Planned": "757575"}


def draw_coverage(prs, s, data):
    """What was and was not tested: the part of a QA report a lead reads first."""
    start = len(s.shapes)
    cov = data.get("coverage", [])
    done = sum(1 for c in cov if c["status"] in ("Tested", "Partly tested"))
    header(s, prs, "Coverage: ทดสอบอะไรไปแล้วบ้าง",
           f"Tested {done} of {len(cov)} planned areas"
           + (f" · sources: {', '.join(data.get('plan_sources', []))}" if data.get("plan_sources") else ""))
    rows = cov[:14]
    tbl = s.shapes.add_table(len(rows) + 1, 5, Inches(0.4), Inches(1.35), Inches(12.5),
                             Inches(0.36) * (len(rows) + 1)).table
    for i, w in enumerate([0.7, 1.6, 4.9, 1.3, 4.0]):
        tbl.columns[i].width = Inches(w)
    for c, h in enumerate(["Area", "Status", "What", "Risk", "Bugs / why not tested"]):
        cell = tbl.cell(0, c); cell.fill.solid(); cell.fill.fore_color.rgb = rgb(NAVY)
        r = cell.text_frame.paragraphs[0].add_run(); r.text = h; style_run(r, 12, True, "FFFFFF")
    for ri, a in enumerate(rows, 1):
        why = ", ".join(a["bugs"]) if a["status"] == "Tested" and a["bugs"] else (a.get("note") or ", ".join(a["bugs"]) or "-")
        vals = [a["id"], f"{COVERAGE_ICON.get(a['status'], '')} {a['status']}", clip(a["area"], 60),
                a["risk"], clip(why, 50)]
        for c, v in enumerate(vals):
            cell = tbl.cell(ri, c); cell.fill.solid()
            cell.fill.fore_color.rgb = rgb("FFFFFF" if ri % 2 else "F5F7FA")
            r = cell.text_frame.paragraphs[0].add_run(); r.text = str(v)
            style_run(r, 11, c == 1, COVERAGE_COLOR.get(a["status"], INK) if c == 1 else INK)
    if len(cov) > len(rows):
        text_box(s, Inches(0.4), Inches(7.0), Inches(12), Inches(0.4),
                 [(f"+ {len(cov) - len(rows)} more areas in qa-lens.md", 11, False, MUTED)])
    tag_shapes_from(s, start, "coverage")
    tag_slide(s, "summary:coverage")


def summary_slides(prs, data, bugs, project):
    chunks = [bugs[i:i + TABLE_ROWS_PER_SLIDE] for i in range(0, len(bugs), TABLE_ROWS_PER_SLIDE)] or [[]]
    made = []
    for page_no, chunk in enumerate(chunks, 1):
        s = add_blank_slide(prs)
        draw_summary(prs, s, data, chunk, bugs, project, page_no, len(chunks))
        made.append(s)
    if data.get("coverage"):
        s = add_blank_slide(prs)
        draw_coverage(prs, s, data)
        made.append(s)
    return made


def notes_block(b) -> list[str]:
    env = " · ".join(str(v) for v in (b.get("environment") or {}).values() if v)
    lines = [f"{b['id']} [{b['severity']}] [{b['status']}] {b['title']}", f"Page: {b['page']}",
             f"Confidence: {b.get('confidence') or '-'}/10 · Why it is a bug: {b.get('oracle') or '-'}",
             "URL: " + ", ".join(b["urls"]), f"Environment: {env}", "Steps:"]
    lines += [f"  {i}. {st}" for i, st in enumerate(b["steps"], 1)]
    lines += [f"Expected: {b['expected']}", f"Actual: {b['actual']}",
              f"Code: {b['code_location']}", f"Fix: {b['suggested_fix']}"]
    if b.get("repro_curl"):
        lines.append(f"curl: {b['repro_curl']}")
    if b.get("evidence"):
        lines.append(f"Evidence: {b['evidence']}")
    if b["notes"]:
        lines.append(f"Notes: {b['notes']}")
    return lines


def write_notes(slide, b) -> None:
    """Rewrite only the qa-lens block; anything people typed around it stays."""
    tf = slide.notes_slide.notes_text_frame
    old = tf.text.split("\n") if tf.text else []
    if NOTES_BEGIN in old:
        i = old.index(NOTES_BEGIN)
        j = old.index(NOTES_END, i) if NOTES_END in old[i:] else len(old) - 1
        before, after = old[:i], old[j + 1:]
    elif old and old[0].startswith(f"{b['id']} ["):
        # deck from qa-lens 1.x: the generated note ends with "Fix:" (+ optional "Notes:");
        # keep whatever someone typed after it
        end = max((i for i, ln in enumerate(old) if ln.startswith("Fix: ")), default=len(old) - 1)
        if end + 1 < len(old) and old[end + 1].startswith("Notes: "):
            end += 1
        before, after = [], old[end + 1:]
    else:
        before, after = old, []
    lines = before + [NOTES_BEGIN] + notes_block(b) + [NOTES_END] + after
    tf.text = "\n".join(lines)


def draw_bug(prs, s, b, od: Path):
    start = len(s.shapes)
    conf = f" · Confidence {b['confidence']}/10" if b.get("confidence") else ""
    header(s, prs, f"{b['id']} – {b['title']}", f"{b['category']} · {b['page']} · Status: {b['status']}{conf}")
    badge(s, Inches(11.5), Inches(0.35), b["severity"], SEV_COLOR[b["severity"]])
    if b["status"] in STATUS_BADGE:
        text, color = STATUS_BADGE[b["status"]]
        badge(s, Inches(11.5), Inches(0.78), text, color)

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
        # no screenshot: show the text evidence (already masked by qa_lens.py add)
        text = "\n\n".join(x for x in (b.get("repro_curl"), b.get("evidence")) if x) \
            or f"ไม่พบภาพ {b['image']}"
        ph = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, ax, ay, aw, ah)
        ph.fill.solid(); ph.fill.fore_color.rgb = rgb("263238"); ph.line.color.rgb = rgb(LINE)
        tf = ph.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.TOP
        for side in ("margin_left", "margin_right", "margin_top"):
            setattr(tf, side, Inches(0.2))
        lines = text.splitlines()[:28]
        for i, ln in enumerate(lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.alignment = PP_ALIGN.LEFT
            r = para.add_run(); r.text = clip(ln, 150)
            style_run(r, 10, False, "ECEFF1")
            r.font.name = "Consolas"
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
    for label, val, cap in (("Why it is a bug", b.get("oracle", ""), 90),
                            ("Expected", b["expected"], 140), ("Actual", b["actual"], 140),
                            ("Suggested fix", b["suggested_fix"], 120),
                            ("Code", b["code_location"], 80)):
        if val:
            paras.append((label, 11, True, MUTED))
            paras.append((clip(val, cap), 12, label == "Actual", INK))
    if b["steps"]:
        paras.append((f"Steps to reproduce: {len(b['steps'])} ขั้นตอน (ดูใน speaker notes)", 10, False, MUTED))
    panel = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.2), Inches(1.4), Inches(3.75), Inches(5.45))
    panel.fill.solid(); panel.fill.fore_color.rgb = rgb("F5F7FA"); panel.line.fill.background()
    text_box(s, Inches(9.3), Inches(1.5), Inches(3.55), Inches(5.25), paras or [("-", 12, False, MUTED)])

    # Our shapes go to the back, so boxes and arrows people drew on top stay visible.
    tree = s.shapes._spTree
    new = list(s.shapes)[start:]
    for i, sh in enumerate(new):
        sh.name = f"{TAG}:{b['id']}:{i}"
        tree.remove(sh._element)
        tree.insert(2 + i, sh._element)  # after nvGrpSpPr and grpSpPr
    tag_slide(s, b["id"])
    write_notes(s, b)


def bug_slide(prs, b, od: Path):
    s = add_blank_slide(prs)
    draw_bug(prs, s, b, od)
    return s


# ---------------------------------------------------------------- update mode

def find_slides(prs) -> tuple[dict, list]:
    """Map bug code → slide, and list summary slides (tagged, or titled by qa-lens 1.x)."""
    by_code, summaries = {}, []
    for s in prs.slides:
        key = slide_key(s)
        if key:
            (summaries.append(s) if key.startswith("summary") else by_code.setdefault(key, s))
            continue
        for sh in s.shapes:
            if not sh.has_text_frame:
                continue
            first = sh.text_frame.text.split("\n")[0].strip()
            if first.startswith("QA Lens:"):
                summaries.append(s)
                break
            code = first.split(" – ")[0].strip()
            if " – " in first and code[:1].isalpha() and code[1:].isdigit():
                by_code.setdefault(code, s)
                break
    return by_code, summaries


def update_deck(path: Path, data, all_bugs, wanted, od: Path) -> dict:
    prs = Presentation(str(path))
    by_code, summaries = find_slides(prs)
    known = {b["id"]: b for b in all_bugs}
    refreshed, added, orphaned = [], [], []

    for code, s in by_code.items():
        b = known.get(code)
        if not b:
            orphaned.append(code)  # in the deck but not in qa-lens.json: leave it alone
            continue
        for sh in [sh for sh in s.shapes if is_ours(sh)]:
            remove_shape(s, sh)
        draw_bug(prs, s, b, od)
        refreshed.append(code)

    # new bugs go after the last bug slide, in severity order
    order = [sid for sid in prs.slides._sldIdLst]
    last_bug_idx = max((order.index(next(x for x in order if prs.part.related_part(x.rId) is s.part))
                        for s in by_code.values()), default=len(order) - 1)
    insert_at = last_bug_idx + 1
    for b in sorted(all_bugs, key=sort_key):
        if b["id"] in by_code or b["status"] not in wanted or is_low_confidence(b) or is_md_only(b):
            continue
        s = bug_slide(prs, b, od)
        move_slide(prs, s, insert_at)
        insert_at += 1
        added.append(b["id"])

    # rebuild the summary at the front
    for s in summaries:
        delete_slide(prs, s)
    in_deck = [known[c] for c in refreshed] + [known[c] for c in added]
    for i, s in enumerate(summary_slides(prs, data, sorted(in_deck, key=sort_key), data["project"])):
        move_slide(prs, s, i)
    renumber(prs)
    return {"prs": prs, "refreshed": refreshed, "added": added, "not_in_report": orphaned}


# ---------------------------------------------------------------- cli

def main() -> None:
    global FONT
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root")
    p.add_argument("--status", default="Open,Retest", help="statuses to include as NEW slides")
    p.add_argument("--all", action="store_true", help="include every status")
    p.add_argument("--out", help="output .pptx path (new deck)")
    p.add_argument("--update", metavar="PPTX", help="update this existing deck in place")
    a = p.parse_args()

    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    FONT = cfg.get("pptx_font", FONT)
    data = load_store(root)
    od = out_dir(root, cfg)
    wanted = {"Open", "Retest", "Fixed", "Won't fix", "Duplicate"} if a.all else {s.strip() for s in a.status.split(",")}

    if a.update:
        dest = Path(a.update).expanduser().resolve()
        if not dest.exists() or dest.suffix.lower() != ".pptx":
            fail(f"{dest} is not an existing .pptx. For a SharePoint file, sync its folder with "
                 "OneDrive (Sync / Add shortcut to My files) and pass the local path.")
        before = dest.stat().st_mtime_ns
        work = od / ".work"
        work.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = work / f"{dest.stem}.backup-{stamp}.pptx"
        shutil.copy2(dest, backup)
        try:
            res = update_deck(dest, data, data["bugs"], wanted, od)
        except Exception as e:  # a deck we cannot parse: the original is untouched
            fail(f"Could not update {dest.name}: {e}", backup=str(backup))
        tmp = work / f"{dest.stem}.new-{stamp}.pptx"
        res["prs"].save(tmp)
        if dest.stat().st_mtime_ns != before:
            fail("The deck changed on disk while updating (a co-author's edit may have synced). "
                 "Nothing was overwritten; run again.", new_version=str(tmp))
        try:
            shutil.copyfile(tmp, dest)
        except PermissionError:
            fail(f"{dest.name} is open in PowerPoint; close it and run again.", new_version=str(tmp))
        tmp.unlink(missing_ok=True)
        out({"ok": True, "mode": "update", "pptx": str(dest), "backup": str(backup),
             "slides": len(res["prs"].slides), "refreshed": res["refreshed"], "added": res["added"],
             "in_deck_but_not_in_report": res["not_in_report"],
             "note": "If this file is synced by OneDrive, it uploads on its own; keep it closed "
                     "in PowerPoint Online until the sync icon shows done."})
        return

    # low-confidence observations and Low a11y stay in qa-lens.md; they are not slides
    bugs = sorted((b for b in data["bugs"] if b["status"] in wanted
                   and not is_low_confidence(b) and not is_md_only(b)),
                  key=sort_key)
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
    out({"ok": True, "mode": "new", "pptx": str(dest), "slides": len(prs.slides),
         "bugs": [b["id"] for b in bugs],
         "missing_images": [b["id"] for b in bugs
                            if not (od / b["image"]).exists() and not has_text_evidence(b)]})


if __name__ == "__main__":
    main()
