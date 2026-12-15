
import csv
import html
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict, defaultdict
from datetime import date, datetime, timedelta

# =============================================================== CONFIG
SUCCESS, PARTIAL, FAILED = "Success", "Partial", "Failed"
PARTIAL_PATTERN = r"corrupt|\d+ img(s)? copied"

SPORT_RULES = [  # first match wins, matched against the lower-cased title
    ("Women's Basketball", r"women'?s[_ ]*basketball|woman'?s basketball|(?<![a-z])wbb(?![a-z])"),
    ("Men's Basketball", r"(?<![a-z])men'?s[_ ]*basketball|(?<![a-z])mbb(?![a-z])|mbball|josh_lehman-men"),
    ("Basketball (mixed / general)", r"basketball|\bbb\b"),
    ("Women's Soccer", r"soccer"),
    ("Volleyball", r"volleyball|(?<![a-z])mvb(?![a-z])"),
    ("Baseball", r"basebal"),
    ("Softball", r"softball|solfball"),
    ("Football", r"football"),
    ("Wrestling", r"wrestling"),
    ("Track & Field", r"track"),
    ("Swimming", r"swim"),
    ("Tennis", r"tennis"),
    ("Cross Country", r"cross[_ ]*c"),
    ("Golf", r"golf"),
    ("Dance / Cheer / Mascot", r"danc|cheer|mascot"),
]
MULTI_SPORT = (r"media[_ ]guide|(?<![a-z])mg(?![a-z])|winter|mug|headshot|highlights|mvc|dome|ncc|"
               r"hall_of|mcleod|athletic|fall_sports|miscellaneous|(?<![a-z])bb_sb")

COLORS = {SUCCESS: "#2e7d4f", PARTIAL: "#e0a100", FAILED: "#c0392b", "No date": "#7a7a7a",
          "Single year": "#2f6db5", "Year range": "#8fb4e3", "bar": "#2f6db5"}


# READ XLSX (stdlib)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path):
    """Return a list of dicts (one per row) from the first sheet of an .xlsx file."""
    with zipfile.ZipFile(path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                strings.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        sheet = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml", n))[0]
        root = ET.fromstring(z.read(sheet))
    rows = []
    for row in root.iter("{%s}row" % NS["m"]):
        cells = {}
        for c in row.findall("m:c", NS):
            t, v = c.get("t"), c.find("m:v", NS)
            if t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
            elif v is None or v.text is None:
                continue
            elif t == "s":
                val = strings[int(v.text)]
            elif t in ("str", "e", "b"):
                val = v.text
            else:
                val = float(v.text)
            cells[col_index(c.get("r"))] = val
        rows.append(cells)
    header = {i: str(v).strip() for i, v in rows[0].items()}
    return [{header[i]: v for i, v in r.items() if i in header} for r in rows[1:]]


def excel_date(serial):
    return (datetime(1899, 12, 30) + timedelta(days=float(serial))).date()


# CLEAN
def year_text(v):
    """Excel stores a year like 2007 as the number 2007.0; show it as text '2007'."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "" if v is None else str(v).strip()

def parse_year(v):
    s = str(v).strip() if v is not None else ""
    m = re.fullmatch(r"(\d{4})(?:\.0)?", s)
    if m:
        return int(m.group(1)), int(m.group(1)), "Single year", m.group(1)
    m = re.fullmatch(r"(\d{4})\s*-\s*(\d{4})", s)
    if m:
        return int(m.group(1)), int(m.group(2)), "Year range", s
    return "", "", "No date", "No date"


def detect_sport(title):
    t = title.lower()
    for name, pat in SPORT_RULES:
        if re.search(pat, t):
            return name
    if re.search(MULTI_SPORT, t):
        return "Multi-sport / General"
    return "Unclassified"


def clean(raw_rows):
    out = []
    for r in raw_rows:
        title = str(r.get("CD Title", "") or "").strip()
        if not title:                       # empty pre-filled rows are not CDs
            continue
        notes = str(r.get("Notes", "") or "").replace("\n", " | ").strip()
        done = str(r.get("Status", "") or "").strip().lower() == "done"
        if not done:
            result = FAILED
        elif re.search(PARTIAL_PATTERN, notes, re.I):
            result = PARTIAL
        else:
            result = SUCCESS
        ys, ye, dtype, ylabel = parse_year(r.get("Year"))
        d = r.get("Date of Digitalization")
        d = excel_date(d) if isinstance(d, float) else None
        m = re.match(r"(\d+) files? corrupted", notes)
        out.append(OrderedDict(
            cd_id=len(out) + 1, box=int(float(r.get("BOX", 0) or 0)), title=title,
            year_raw="Unknown" if dtype == "No date" else year_text(r.get("Year"))  , year_start=ys, year_end=ye,
            date_type=dtype, year_label=ylabel, sport=detect_sport(title),
            result=result, is_success=int(result == SUCCESS), is_partial=int(result == PARTIAL),
            is_failed=int(result == FAILED), no_date_flag=int(dtype == "No date"),
            files_corrupted=m.group(1) if m else "", notes=notes,
            date_digitized=d.isoformat() if d else "", date_ymd=d.strftime("%Y%m%d") if d else "",
        ))
    return out


# SVG HELPERS
def esc(x):
    return html.escape(str(x))


def donut(counts, size=300):
    total = sum(counts.values()) or 1
    cx = cy = size / 2
    r, w = size / 2 - 30, 60
    import math
    parts, ang = [], -math.pi / 2
    for label, n in counts.items():
        if n == 0:
            continue
        a2 = ang + 2 * math.pi * n / total
        large = 1 if a2 - ang > math.pi else 0
        if n == total:  # full circle
            a2 -= 0.0001
        x1, y1, x2, y2 = cx + r * math.cos(ang), cy + r * math.sin(ang), cx + r * math.cos(a2), cy + r * math.sin(a2)
        parts.append(f'<path d="M{x1:.1f},{y1:.1f} A{r},{r} 0 {large} 1 {x2:.1f},{y2:.1f}" fill="none" '
                     f'stroke="{COLORS[label]}" stroke-width="{w}"><title>{esc(label)}: {n}</title></path>')
        ang = a2
    legend = "".join(
        f'<div class="lg"><span style="background:{COLORS[k]}"></span>{esc(k)} <b>{v}</b> '
        f'({v / total:.1%})</div>' for k, v in counts.items())
    return (f'<div class="donutwrap"><svg viewBox="0 0 {size} {size}" width="{size}" height="{size}">{"".join(parts)}'
            f'<text x="{cx}" y="{cy - 2}" text-anchor="middle" class="big">{total}</text>'
            f'<text x="{cx}" y="{cy + 18}" text-anchor="middle" class="sm">CDs</text></svg>'
            f'<div>{legend}</div></div>')


def vbars(labels, series, colors, height=260, bar_w=36, gap=14):
    """Vertical stacked bars. series = list of (name, [values])."""
    n = len(labels)
    left, bottom, top = 36, 56, 12
    width = left + n * (bar_w + gap) + 10
    totals = [sum(s[1][i] for s in series) for i in range(n)]
    mx = max(totals) or 1
    ph = height - bottom - top
    g = []
    step = max(1, round(mx / 5 / 5) * 5) if mx > 10 else 1
    for t in range(0, mx + 1, step):
        y = top + ph - ph * t / mx
        g.append(f'<line x1="{left}" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                 f'<text x="{left - 5}" y="{y + 3:.1f}" text-anchor="end" class="sm">{t}</text>')
    for i, lab in enumerate(labels):
        x, ybase = left + i * (bar_w + gap) + gap / 2, top + ph
        for (name, vals), col in zip(series, colors):
            h = ph * vals[i] / mx
            if vals[i]:
                ybase -= h
                g.append(f'<rect x="{x}" y="{ybase:.1f}" width="{bar_w}" height="{h:.1f}" fill="{col}">'
                         f'<title>{esc(lab)} - {esc(name)}: {vals[i]}</title></rect>')
        g.append(f'<text x="{x + bar_w / 2}" y="{top + ph - ph * totals[i] / mx - 4:.1f}" text-anchor="middle" '
                 f'class="sm">{totals[i] or ""}</text>')
        g.append(f'<text transform="translate({x + bar_w / 2 + 3},{top + ph + 8}) rotate(60)" class="sm">{esc(lab)}</text>')
    return f'<div class="scroll"><svg viewBox="0 0 {width} {height}" width="{width}" height="{height}">{"".join(g)}</svg></div>'


def hbars(labels, series, colors, bar_h=28, gap=12, label_w=190, plot_w=400):
    """Horizontal stacked bars."""
    n = len(labels)
    totals = [sum(s[1][i] for s in series) for i in range(n)]
    mx = max(totals) or 1
    height = n * (bar_h + gap) + 8
    g = []
    for i, lab in enumerate(labels):
        y, x = 4 + i * (bar_h + gap), label_w
        g.append(f'<text x="{label_w - 8}" y="{y + bar_h - 6}" text-anchor="end" class="sm">{esc(lab)}</text>')
        for (name, vals), col in zip(series, colors):
            w = plot_w * vals[i] / mx
            if vals[i]:
                g.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{col}">'
                         f'<title>{esc(lab)} - {esc(name)}: {vals[i]}</title></rect>')
                x += w
        g.append(f'<text x="{x + 5:.1f}" y="{y + bar_h - 6}" class="sm"><tspan font-weight="600">{totals[i]}</tspan></text>')
    return f'<svg viewBox="0 0 {label_w + plot_w + 50} {height}" width="100%">{"".join(g)}</svg>'


def key(items):
    return '<div class="key">' + "".join(f'<span><i style="background:{c}"></i>{esc(n)}</span>' for n, c in items) + '</div>'


# DASHBOARD
def build_dashboard(rows, path):
    total = len(rows)
    res = Counter(r["result"] for r in rows)
    nodate = sum(r["no_date_flag"] for r in rows)
    ok = res[SUCCESS]

    # by year (start year); stacked single year / range
    years = sorted({r["year_start"] for r in rows if r["year_start"] != ""})
    single = [sum(1 for r in rows if r["year_start"] == y and r["date_type"] == "Single year") for y in years]
    rng = [sum(1 for r in rows if r["year_start"] == y and r["date_type"] == "Year range") for y in years]
    year_chart = vbars([str(y) for y in years], [("Single year", single), ("Year range", rng)],
                       [COLORS["Single year"], COLORS["Year range"]])

    # by sport x result
    by_sport = defaultdict(Counter)
    for r in rows:
        by_sport[r["sport"]][r["result"]] += 1
    sports = sorted(by_sport, key=lambda s: -sum(by_sport[s].values()))
    sport_chart = hbars(sports, [(k, [by_sport[s][k] for s in sports]) for k in (SUCCESS, PARTIAL, FAILED)],
                        [COLORS[SUCCESS], COLORS[PARTIAL], COLORS[FAILED]])

    # progress by digitization date
    days = sorted({r["date_digitized"] for r in rows if r["date_digitized"]})
    per_day = [[sum(1 for r in rows if r["date_digitized"] == d and r["result"] == k) for d in days]
               for k in (SUCCESS, PARTIAL, FAILED)]
    day_chart = vbars([d[5:] for d in days], list(zip((SUCCESS, PARTIAL, FAILED), per_day)),
                      [COLORS[SUCCESS], COLORS[PARTIAL], COLORS[FAILED]], bar_w=22)

    # by box
    boxes = sorted({r["box"] for r in rows})
    box_chart = vbars([f"Box {b}" for b in boxes],
                      [(k, [sum(1 for r in rows if r["box"] == b and r["result"] == k) for b in boxes])
                       for k in (SUCCESS, PARTIAL, FAILED)],
                      [COLORS[SUCCESS], COLORS[PARTIAL], COLORS[FAILED]], bar_w=34, gap=14)

    # no-date list and problem table
    def table(sel, cols):
        head = "".join(f"<th>{c}</th>" for c, _ in cols)
        body = "".join("<tr>" + "".join(f"<td>{esc(r[k])}</td>" for _, k in cols) + "</tr>" for r in sel)
        return f'<div class="scroll tall"><table><tr>{head}</tr>{body}</table></div>'

    problems = [r for r in rows if r["result"] != SUCCESS]
    problem_tbl = table(problems, [("Box", "box"), ("Result", "result"), ("CD title", "title"),
                                   ("Year", "year_raw"), ("Notes", "notes")])
    nodate_tbl = table([r for r in rows if r["no_date_flag"]],
                       [("Box", "box"), ("CD title", "title"), ("Year field", "year_raw"), ("Result", "result")])

    def card(label, value, sub, color):
        return (f'<div class="card" style="border-top:4px solid {color}"><div class="v">{value}</div>'
                f'<div class="l">{label}</div><div class="s">{sub}</div></div>')

    cards = "".join([
        card("CDs in archive", total, f"{len({r['box'] for r in rows})} boxes", "#2f6db5"),
        card("Processed successfully", ok, f"{ok / total:.1%}", COLORS[SUCCESS]),
        card("Corrupted - only some files", res[PARTIAL], f"{res[PARTIAL] / total:.1%}", COLORS[PARTIAL]),
        card("Corrupted - nothing processed", res[FAILED], f"{res[FAILED] / total:.1%}", COLORS[FAILED]),
        card("CDs without date", nodate, f"{nodate / total:.1%}", COLORS["No date"]),
    ])
    lost = sum(int(r["files_corrupted"]) for r in rows if r["files_corrupted"])
    dmin, dmax = (days[0], days[-1]) if days else ("", "")

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Digitization of CDs from the Athletics Media Collection </title>
<style>
body{{font-family:Arial,Helvetica,sans-serif;background:#f3f5f8;color:#222;margin:0;padding:24px}}
h1{{margin:0 0 4px}} .sub{{color:#666;margin-bottom:18px;font-size:14px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin-bottom:18px}}
.card{{background:#fff;border-radius:8px;padding:14px 16px;box-shadow:0 1px 3px #0002}}
.card .v{{font-size:34px;font-weight:700}} .card .l{{font-size:14px}} .card .s{{font-size:12px;color:#777}}
.grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:14px;margin-bottom:14px}}

.layout{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;margin-bottom:14px}}
.col{{display:flex;flex-direction:column;gap:14px;min-width:0}}
@media(max-width:900px){{.layout{{grid-template-columns:1fr}}}}

.panel{{background:#fff;border-radius:8px;padding:14px 16px;box-shadow:0 1px 3px #0002}}
h2{{font-size:16px;margin:0 0 10px}} .sm{{font-size:11px;fill:#555}} .big{{font-size:34px;font-weight:700}}
.grid{{stroke:#e3e3e3}} .scroll{{overflow-x:auto}} .tall{{max-height:340px;overflow-y:auto}}
.donutwrap{{display:flex;gap:20px;align-items:center;flex-wrap:wrap}} .lg{{margin:5px 0;font-size:14px}}
.lg span{{display:inline-block;width:12px;height:12px;margin-right:7px;border-radius:2px}}
.key{{font-size:12px;margin-bottom:6px}} .key span{{margin-right:14px}} .key i{{display:inline-block;width:11px;height:11px;margin-right:5px;border-radius:2px}}
table{{border-collapse:collapse;font-size:12px;width:100%}} th{{position:sticky;top:0;background:#eef1f5;text-align:left}}
th,td{{padding:4px 8px;border-bottom:1px solid #eee}}
@media print{{body{{background:#fff}}.tall{{max-height:none}}}}
</style></head><body>
<h1>Digitization of CDs from the Athletics Media Collection</h1>
<div class="sub">Athletics Media Collection 2000-2012 &middot; Digitized {dmin} to {dmax}</div>
<div class="cards">{cards}</div>


<div class="layout">
 <div class="col">
  <div class="panel"><h2>Result of the digitization</h2>{donut(OrderedDict([(SUCCESS, ok), (PARTIAL, res[PARTIAL]), (FAILED, res[FAILED])]))}</div>
  <div class="panel"><h2>CDs per year (start year; ranges like 2007-2008 are counted in 2007)</h2>
  {key([("Single year", COLORS["Single year"]), ("Year range", COLORS["Year range"])])}{year_chart}
  <div class="sub" style="margin:8px 0 0">Not shown: {nodate} CDs without a date.</div></div>
 </div>
 <div class="panel"><h2>CDs per sport and result</h2>{key([(k, COLORS[k]) for k in (SUCCESS, PARTIAL, FAILED)])}{sport_chart}</div>
</div>



<div class="grid2">
 <div class="panel"><h2>Results per box</h2>{key([(k, COLORS[k]) for k in (SUCCESS, PARTIAL, FAILED)])}{box_chart}</div>
 <div class="panel"><h2>CDs digitized per work session</h2>{key([(k, COLORS[k]) for k in (SUCCESS, PARTIAL, FAILED)])}{day_chart}</div>
</div>
<div class="grid2">
 <div class="panel"><h2>CDs without date ({nodate})</h2>{nodate_tbl}</div>
 <div class="panel"><h2>Corrupted CDs - partial and failed ({len(problems)})</h2>{problem_tbl}</div>
</div>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


# MAIN
def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "CDs_tracking.xlsx"
    rows = clean(read_xlsx(src))
    with open("cds_clean.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    build_dashboard(rows, "dashboard.html")

    res = Counter(r["result"] for r in rows)
    print(f"Total CDs: {len(rows)}")
    for k in (SUCCESS, PARTIAL, FAILED):
        print(f"  {k:8s}: {res[k]}")
    print(f"  Without date: {sum(r['no_date_flag'] for r in rows)}")
    print("Sports:", dict(Counter(r["sport"] for r in rows).most_common()))
    print("Written: cds_clean.csv, dashboard.html")


if __name__ == "__main__":
    main()
