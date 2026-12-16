"""Generate the styled project diagrams (context, DFD level 1, Chen ERD, Gantt) as SVG.

Run:  python generate.py <out_dir>
Then render to PNG with render.js (Playwright).
"""
import sys
from pathlib import Path
from datetime import date
from xml.sax.saxutils import escape

NAVY = "#1f3a5a"
INK = "#1b1b1b"

# ---------------------------------------------------------------- helpers

def esc(s):
    return escape(s)


def text(x, y, s, size=16, weight=700, anchor="middle", family=None, fill=INK, italic=False, underline=False, lh=1.2):
    lines = s.split("\n")
    fam = f' font-family="{family}"' if family else ""
    style = ' font-style="italic"' if italic else ""
    deco = ' text-decoration="underline"' if underline else ""
    y0 = y - (len(lines) - 1) * size * lh / 2
    out = []
    for i, ln in enumerate(lines):
        out.append(
            f'<text x="{x}" y="{y0 + i * size * lh:.1f}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" dominant-baseline="central" fill="{fill}"{fam}{style}{deco}>{esc(ln)}</text>'
        )
    return "\n".join(out)


def rect(x, y, w, h, fill="#fff", stroke=INK, sw=2.2, r=10):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def path(points, arrow_end=True, arrow_start=False, sw=2.2, color=INK):
    d = "M " + " L ".join(f"{x},{y}" for x, y in points)
    me = ' marker-end="url(#arr)"' if arrow_end else ""
    ms = ' marker-start="url(#arrs)"' if arrow_start else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{me}{ms}/>'


DEFS = f"""
<defs>
  <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
    <path d="M0,0 L10,5 L0,10 z" fill="{INK}"/>
  </marker>
  <marker id="arrs" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto">
    <path d="M10,0 L0,5 L10,10 z" fill="{INK}"/>
  </marker>
  <filter id="shadow" x="-10%" y="-10%" width="120%" height="130%">
    <feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#000" flood-opacity="0.18"/>
  </filter>
</defs>
"""


def svg(w, h, body, family):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="{family}">\n{DEFS}\n<rect width="{w}" height="{h}" fill="#fff"/>\n{body}\n</svg>\n'
    )


# ---------------------------------------------------------------- icons (24x24 grid, scaled)

def icon(name, cx, cy, s=1.6, color=NAVY):
    g = f'<g transform="translate({cx - 12 * s},{cy - 12 * s}) scale({s})" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    if name == "user":
        b = '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1.5a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6V21z"/>'
    elif name == "guest":
        b = '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1.5a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6V21" stroke-dasharray="2.5 2.5"/>'
    elif name == "gear":
        b = ('<circle cx="12" cy="12" r="3.2"/>'
             '<path d="M12 2.5l1.6 2.6 3-.8.8 3 2.6 1.6-1.3 2.8 1.3 2.8-2.6 1.6-.8 3-3-.8L12 21.5l-1.6-2.6-3 .8-.8-3-2.6-1.6L5.3 12 4 9.2l2.6-1.6.8-3 3 .8z"/>')
    elif name == "database":
        b = ('<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/>'
             '<path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>')
    elif name == "ai":
        b = ('<rect x="5" y="5" width="14" height="14" rx="2"/>'
             '<path d="M9 2v3M12 2v3M15 2v3M9 19v3M12 19v3M15 19v3M2 9h3M2 12h3M2 15h3M19 9h3M19 12h3M19 15h3"/>'
             '</g>' + f'<text x="{cx}" y="{cy + 0.5}" font-size="{7.5 * s}" font-weight="800" text-anchor="middle" '
             f'dominant-baseline="central" fill="{color}">AI</text><g>')
    elif name == "molecule":
        b = ('<path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z"/><circle cx="12" cy="12" r="3.6"/>')
    else:
        b = ""
    return g + b + "</g>"


# ================================================================ 1. Context diagram

def context_diagram():
    W, H = 1400, 900
    fam = "Inter, 'Liberation Sans', sans-serif"
    o = []
    o.append(text(W / 2, 62, "Drug Design Platform Context Diagram", size=38, weight=800))
    o.append(f'<rect x="{W/2-345}" y="92" width="690" height="5" fill="#2a64b0" rx="2"/>')

    # center system
    cx, cy, cw, ch = 520, 380, 360, 240
    o.append(rect(cx, cy, cw, ch, fill="#d7e8f5", stroke="#2a64b0", sw=3.2, r=30))
    o.append(icon("molecule", cx + cw / 2, cy + 62, s=2.0, color="#2a64b0"))
    o.append(text(cx + cw / 2, cy + 150, "Drug Design\nPlatform", size=30, weight=800))

    def ext(x, y, w, h, ic, label, fs=24):
        r = [rect(x, y, w, h, fill="#fff", stroke=INK, sw=2.6, r=12)]
        r.append(icon(ic, x + 42, y + h / 2, s=1.6))
        r.append(f'<line x1="{x+76}" y1="{y+16}" x2="{x+76}" y2="{y+h-16}" stroke="{NAVY}" stroke-width="2.4"/>')
        r.append(text(x + 92, y + h / 2, label, size=fs, weight=800, anchor="start"))
        return "\n".join(r)

    tx, ty, tw, th = 480, 150, 440, 96
    o.append(ext(tx, ty, tw, th, "database", "Public Bio Databases\n(ChEMBL, UniProt, PDB)", fs=21))
    bx, by, bw, bh = 495, 760, 410, 96
    o.append(ext(bx, by, bw, bh, "ai", "AI Prediction Models\n(DTI, Tox21 ADMET)", fs=21))
    o.append(ext(25, 390, 255, 84, "user", "Researcher"))
    o.append(ext(25, 526, 255, 84, "guest", "Guest"))
    o.append(ext(1080, 458, 260, 84, "gear", "Administrator", fs=22))

    L = 15
    # top flows
    o.append(path([(650, cy), (650, ty + th)]))
    o.append(text(560, 322, "API Queries\n(targets, compounds)", size=L, anchor="middle"))
    o.append(path([(750, ty + th), (750, cy)]))
    o.append(text(850, 322, "Compounds, Targets,\nActivities, Sequences", size=L))
    # bottom flows
    o.append(path([(650, cy + ch), (650, by)]))
    o.append(text(555, 675, "Protein Sequence\n+ SMILES", size=L))
    o.append(path([(750, by), (750, cy + ch)]))
    o.append(text(855, 675, "Affinity Scores,\nToxicity Endpoints", size=L))
    # researcher
    o.append(path([(280, 410), (cx, 410)]))
    o.append(text(400, 394, "Credentials, SMILES, Datasets", size=14))
    o.append(path([(cx, 455), (280, 455)]))
    o.append(text(400, 439, "Ranked Predictions, Reports", size=14))
    # guest
    o.append(path([(280, 546), (cx, 546)]))
    o.append(text(400, 530, "Search Queries", size=14))
    o.append(path([(cx, 591), (280, 591)]))
    o.append(text(400, 575, "Targets, Compounds, Statistics", size=14))
    # admin
    o.append(path([(1080, 483), (cx + cw, 483)]))
    o.append(text(980, 440, "Import Commands,\nModeration", size=L))
    o.append(path([(cx + cw, 517), (1080, 517)]))
    o.append(text(980, 560, "Data-Quality Reports,\nUsage Logs", size=L))
    return svg(W, H, "\n".join(o), fam)


# ================================================================ 2. DFD level 1

DFD_HEAD = "#8fb6cc"
DFD_FILL = "#d3e4ee"


def dfd():
    W, H = 1460, 880
    fam = "Merriweather, 'DejaVu Serif', serif"
    o = []
    o.append(rect(430, 22, 600, 62, fill=DFD_FILL, stroke=INK, sw=2.2, r=10))
    o.append(text(730, 53, "Drug Design Data Flow Diagram", size=27, weight=900))

    def proc(x, y, num, label, w=200, h=96):
        r = [rect(x, y, w, h, fill="#fff", stroke=INK, sw=2.2, r=8),
             f'<path d="M{x},{y+30} L{x},{y+8} Q{x},{y} {x+8},{y} L{x+w-8},{y} Q{x+w},{y} {x+w},{y+8} L{x+w},{y+30} Z" fill="{DFD_HEAD}" stroke="{INK}" stroke-width="2.2"/>',
             text(x + w / 2, y + 16, num, size=17, weight=900),
             text(x + w / 2, y + 63, label, size=17, weight=800)]
        return "\n".join(r)

    def store(x, y, code, label, w=240, h=48):
        return "\n".join([
            rect(x, y, w, h, fill="#fff", stroke=INK, sw=2.2, r=2),
            f'<rect x="{x}" y="{y}" width="48" height="{h}" fill="{DFD_HEAD}" stroke="{INK}" stroke-width="2.2"/>',
            text(x + 24, y + h / 2, code, size=17, weight=900),
            text(x + 60, y + h / 2, label, size=16, weight=800, anchor="start"),
        ])

    def entity(x, y, w, h, label, fs=20):
        return "\n".join([
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{DFD_FILL}" stroke="{INK}" stroke-width="2.2" filter="url(#shadow)"/>',
            text(x + w / 2, y + h / 2, label, size=fs, weight=900),
        ])

    L = 14
    PX, PW, PH = 560, 200, 96
    rows = [130, 280, 430, 580, 730]
    o.append(entity(70, 140, 170, 76, "Researcher"))
    o.append(proc(PX, rows[0], "1.0", "Authenticate\nUser"))
    o.append(proc(PX, rows[1], "2.0", "Search and\nBrowse Data"))
    o.append(proc(PX, rows[2], "3.0", "Predict Binding\nAffinity"))
    o.append(proc(PX, rows[3], "4.0", "Predict\nToxicity"))
    o.append(proc(PX, rows[4], "5.0", "Manage Shared\nWorkspaces"))

    SX = 920
    o.append(store(SX, rows[0] + 24, "D1", "Users and Sessions"))
    o.append(store(SX, rows[1] + 24, "D2", "Compounds & Targets"))
    o.append(store(SX, rows[3] + 24, "D3", "Trained Models"))
    o.append(store(SX, rows[4] + 24, "D4", "Projects and Results"))

    # 6.0 + right-side externals
    o.append(entity(1230, 110, 190, 70, "Administrator", fs=19))
    o.append(proc(1225, rows[1], "6.0", "Import and\nClean Data"))
    o.append(entity(1215, 470, 220, 76, "ChEMBL / UniProt\n/ PDB", fs=17))

    # Researcher <-> 1.0
    o.append(path([(240, 160), (PX, 160)]))
    o.append(text(400, 146, "Email, Password", size=L))
    o.append(path([(PX, 198), (240, 198)]))
    o.append(text(400, 214, "Session Token", size=L))

    # buses: input bus x=200 (down from researcher), output bus x=120 (up into researcher)
    IN_X, OUT_X = 200, 120
    ins = [(rows[1] + 40, "Search Query"), (rows[2] + 40, "Target + SMILES List"),
           (rows[3] + 40, "SMILES"), (rows[4] + 40, "Dataset, Invite, Share")]
    outs = [(rows[1] + 76, "Results Tables"), (rows[2] + 76, "Ranked Predicted Affinities"),
            (rows[3] + 76, "Toxicity Endpoints"), (rows[4] + 76, "Shared Results")]
    o.append(path([(IN_X, 216), (IN_X, ins[-1][0])], arrow_end=False))
    for y, lbl in ins:
        o.append(path([(IN_X, y), (PX, y)]))
        o.append(text(385, y - 13, lbl, size=L))
    o.append(path([(OUT_X, outs[-1][0]), (OUT_X, 216)]))
    for y, lbl in outs:
        o.append(path([(PX, y), (OUT_X, y)], arrow_end=False))
        o.append(text(385, y - 13, lbl, size=L))

    # 1.0 <-> D1
    o.append(path([(PX + PW, rows[0] + 48), (SX, rows[0] + 48)], arrow_start=True))
    o.append(text((PX + PW + SX) / 2, rows[0] + 32, "User Record", size=L))
    # D2 -> 2.0
    o.append(path([(SX, rows[1] + 48), (PX + PW, rows[1] + 48)]))
    o.append(text((PX + PW + SX) / 2, rows[1] + 32, "Matching Records", size=L))
    # D2 -> 3.0 (L-shape)
    o.append(path([(SX + 80, rows[1] + 72), (SX + 80, rows[2] + 34), (PX + PW, rows[2] + 34)]))
    o.append(text(SX - 50, rows[2] + 18, "Sequence, Compounds", size=L))
    # D3 -> 3.0 (L-shape up)
    o.append(path([(SX + 190, rows[3] + 24), (SX + 190, rows[2] + 70), (PX + PW, rows[2] + 70)]))
    o.append(text(SX - 50, rows[2] + 54, "DTI Model", size=L))
    # D3 -> 4.0
    o.append(path([(SX, rows[3] + 48), (PX + PW, rows[3] + 48)]))
    o.append(text(862, rows[3] + 32, "Tox21 Model", size=L))
    # 5.0 <-> D4
    o.append(path([(PX + PW, rows[4] + 48), (SX, rows[4] + 48)], arrow_start=True))
    o.append(text(862, rows[4] + 34, "Projects, Results", size=L))
    # 5.0 -> 3.0 shared dataset run (left of stores)
    o.append(path([(PX + PW, rows[4] + 22), (PX + PW + 40, rows[4] + 22), (PX + PW + 40, rows[2] + PH + 22),
                   (PX + PW - 40, rows[2] + PH + 22), (PX + PW - 40, rows[2] + PH)]))
    o.append(text(PX + PW + 52, rows[4] - 40, "Shared Dataset Run", size=L, anchor="start"))

    # 6.0 -> D2
    o.append(path([(1225, rows[1] + 48), (SX + 240, rows[1] + 48)]))
    o.append(text(1193, rows[1] + 22, "Cleaned\nRecords", size=12))
    # admin <-> 6.0
    o.append(path([(1300, 180), (1300, rows[1])]))
    o.append(text(1225, 225, "Import\nCommand", size=L))
    o.append(path([(1360, rows[1]), (1360, 180)]))
    o.append(text(1412, 225, "Import\nLog", size=L))
    # ext <-> 6.0
    o.append(path([(1300, rows[1] + PH), (1300, 470)]))
    o.append(text(1230, 422, "API\nQueries", size=L))
    o.append(path([(1360, 470), (1360, rows[1] + PH)]))
    o.append(text(1412, 422, "Raw\nRecords", size=L))
    return svg(W, H, "\n".join(o), fam)


# ================================================================ 3. Chen ERD

ERD_FILL = "#cfdbe5"


def erd():
    W, H = 1500, 1080
    fam = "'Liberation Serif', 'Times New Roman', serif"
    o_lines, o_shapes = [], []
    o_shapes.append(rect(300, 22, 900, 64, fill=ERD_FILL, stroke=INK, sw=2, r=8))
    o_shapes.append(text(750, 54, "Drug Design Entity Relationship Diagram", size=34, weight=700))

    EW, EH = 156, 56
    ents = {
        "User": (200, 300), "Project": (620, 300), "Dataset": (1040, 300),
        "Result": (1040, 590), "Model": (1360, 590),
        "Compound": (200, 880), "Activity": (620, 880), "Protein": (1040, 880),
    }

    def ent(name):
        x, y = ents[name]
        return "\n".join([rect(x - EW / 2, y - EH / 2, EW, EH, fill=ERD_FILL, stroke=INK, sw=2, r=0),
                          text(x, y, name, size=26, weight=700)])

    def attr(ename, ax, ay, label, pk=False):
        x, y = ents[ename]
        w = max(92, len(label) * 9.6 + 26)
        o_lines.append(f'<line x1="{x}" y1="{y}" x2="{ax}" y2="{ay}" stroke="{INK}" stroke-width="1.6"/>')
        o_shapes.append(f'<ellipse cx="{ax}" cy="{ay}" rx="{w/2}" ry="19" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
        o_shapes.append(text(ax, ay, label, size=16, weight=700 if pk else 400, underline=pk))

    def rel(a, b, label, ca, cb, rx, ry, double_a=False, double_b=False):
        (xa, ya), (xb, yb) = ents[a], ents[b]
        for (xe, ye), dbl in (((xa, ya), double_a), ((xb, yb), double_b)):
            if dbl:
                dx, dy = (0, 4) if ye == ry else (4, 0)
                for s in (-1, 1):
                    o_lines.append(f'<line x1="{xe+dx*s}" y1="{ye+dy*s}" x2="{rx+dx*s}" y2="{ry+dy*s}" stroke="{INK}" stroke-width="1.8"/>')
            else:
                o_lines.append(f'<line x1="{xe}" y1="{ye}" x2="{rx}" y2="{ry}" stroke="{INK}" stroke-width="1.8"/>')
        dw, dh = 124, 62
        o_shapes.append(f'<path d="M{rx-dw/2},{ry} L{rx},{ry-dh/2} L{rx+dw/2},{ry} L{rx},{ry+dh/2} Z" fill="{ERD_FILL}" stroke="{INK}" stroke-width="2"/>')
        o_shapes.append(text(rx, ry, label, size=17, weight=700, italic=True))

        def card(xe, ye, c):
            if ye == ry:  # horizontal
                d = 1 if rx > xe else -1
                return text(xe + d * (EW / 2 + 16), ye - 16, c, size=19, weight=700)
            d = 1 if ry > ye else -1
            return text(xe + 16, ye + d * (EH / 2 + 18), c, size=19, weight=700)
        o_shapes.append(card(xa, ya, ca))
        o_shapes.append(card(xb, yb, cb))

    rel("User", "Project", "owns", "1", "M", 410, 300, double_b=True)
    rel("Project", "Dataset", "contains", "1", "M", 830, 300, double_b=True)
    rel("Dataset", "Result", "produces", "1", "M", 1040, 445, double_b=True)
    rel("Result", "Model", "generated by", "M", "1", 1200, 590, double_a=True)
    rel("Result", "Protein", "screens", "M", "1", 1040, 735, double_a=True)
    rel("Compound", "Activity", "has", "1", "M", 410, 880, double_b=True)
    rel("Activity", "Protein", "measured on", "M", "1", 830, 880, double_a=True)

    # attributes
    for (ax, ay, lb, pk) in [(85, 200, "user_id", True), (70, 262, "email", False),
                             (110, 405, "password_hash", False), (290, 420, "created_at", False)]:
        attr("User", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(470, 175, "project_id", True), (590, 160, "title", False),
                             (705, 165, "visibility", False), (810, 190, "created_at", False)]:
        attr("Project", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(1215, 190, "dataset_id", True), (1290, 250, "file_path", False),
                             (1300, 310, "row_count", False), (1265, 372, "uploaded_by", False)]:
        attr("Dataset", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(840, 515, "result_id", True), (815, 570, "visibility", False),
                             (815, 625, "result_path", False), (840, 680, "created_at", False)]:
        attr("Result", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(1290, 478, "model_id", True), (1420, 490, "name", False),
                             (1290, 700, "version", False), (1420, 690, "task", False)]:
        attr("Model", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(80, 770, "compound_id", True), (64, 828, "name", False),
                             (64, 888, "smiles", False), (80, 948, "alogp", False),
                             (250, 1010, "molecular_weight", False)]:
        attr("Compound", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(420, 985, "activity_id", True), (540, 1035, "standard_type", False),
                             (720, 1035, "standard_value", False), (845, 985, "pchembl_value", False),
                             (620, 768, "assay_type", False)]:
        attr("Activity", ax, ay, lb, pk)
    for (ax, ay, lb, pk) in [(1225, 785, "protein_id", True), (1300, 840, "name", False),
                             (1305, 900, "organism", False), (1270, 960, "uniprot_id", False),
                             (1120, 1020, "pdb_id", False)]:
        attr("Protein", ax, ay, lb, pk)

    ents_svg = [ent(n) for n in ents]
    return svg(W, H, "\n".join(o_lines + o_shapes + ents_svg), fam)


# ================================================================ 4. Gantt

def gantt():
    W, H = 1460, 820
    fam = "Merriweather, 'DejaVu Serif', serif"
    o = []
    o.append(f'<rect x="250" y="20" width="960" height="96" rx="16" fill="#e4eef6" stroke="{INK}" stroke-width="2.4"/>')
    o.append(icon("molecule", 320, 68, s=2.1, color=NAVY))
    o.append(f'<line x1="370" y1="36" x2="370" y2="100" stroke="{INK}" stroke-width="2.2"/>')
    o.append(text(785, 52, "Drug Design Project Gantt Chart", size=34, weight=900))
    o.append(text(785, 93, "October 2026 to February 2027 — project schedule", size=18, weight=400))

    months = [("Oct", date(2026, 10, 1), date(2026, 11, 1)), ("Nov", date(2026, 11, 1), date(2026, 12, 1)),
              ("Dec", date(2026, 12, 1), date(2027, 1, 1)), ("Jan", date(2027, 1, 1), date(2027, 2, 1)),
              ("Feb", date(2027, 2, 1), date(2027, 3, 1))]
    tasks = [
        ("Requirements & literature review", date(2026, 10, 1), date(2026, 10, 21), "#8e6fbf"),
        ("UI design (Figma)", date(2026, 10, 15), date(2026, 11, 4), "#3b8fd9"),
        ("Data collection & cleaning", date(2026, 10, 22), date(2026, 11, 11), "#4caf50"),
        ("Frontend implementation", date(2026, 11, 5), date(2026, 12, 2), "#f2c230"),
        ("Backend API & database", date(2026, 11, 12), date(2026, 12, 9), "#ff9f43"),
        ("Model training & evaluation", date(2026, 11, 12), date(2026, 12, 16), "#f26b5b"),
        ("Deployment (Vercel + Render)", date(2026, 12, 7), date(2026, 12, 13), "#3fb39a"),
        ("Collaborative platform feature", date(2026, 12, 15), date(2027, 1, 25), "#5b8fe0"),
        ("Testing & documentation", date(2027, 1, 20), date(2027, 2, 18), "#e879a6"),
        ("Final review & presentation", date(2027, 2, 15), date(2027, 2, 28), "#7cc46a"),
    ]
    X0, Y0 = 60, 150
    TW = 470
    MW = (W - 60 - X0 - TW) / len(months)
    RH, HH = 50, 54
    total_h = HH + RH * len(tasks)
    o.append(f'<rect x="{X0}" y="{Y0}" width="{TW + MW*len(months)}" height="{total_h}" rx="10" fill="#fff" stroke="{INK}" stroke-width="2.6"/>')
    o.append(f'<path d="M{X0},{Y0+HH} L{X0},{Y0+10} Q{X0},{Y0} {X0+10},{Y0} L{X0+TW+MW*len(months)-10},{Y0} Q{X0+TW+MW*len(months)},{Y0} {X0+TW+MW*len(months)},{Y0+10} L{X0+TW+MW*len(months)},{Y0+HH} Z" fill="#8ec5e8" stroke="{INK}" stroke-width="2.6"/>')
    o.append(text(X0 + TW / 2, Y0 + HH / 2, "Task", size=22, weight=900))
    for i, (m, _, _) in enumerate(months):
        o.append(text(X0 + TW + MW * (i + 0.5), Y0 + HH / 2, m, size=21, weight=900))
    # grid
    for i in range(len(months) + 1):
        x = X0 + TW + MW * i
        if 0 < i < len(months) or i == 0:
            o.append(f'<line x1="{x}" y1="{Y0}" x2="{x}" y2="{Y0+total_h}" stroke="{INK}" stroke-width="{2.4 if i == 0 else 1.6}"/>')
    # half-month guides
    for i in range(len(months)):
        x = X0 + TW + MW * (i + 0.5)
        o.append(f'<line x1="{x}" y1="{Y0+HH}" x2="{x}" y2="{Y0+total_h}" stroke="#c9d3dc" stroke-width="1" stroke-dasharray="4 4"/>')
    for r in range(len(tasks) + 1):
        y = Y0 + HH + RH * r
        if r < len(tasks):
            o.append(f'<line x1="{X0}" y1="{y}" x2="{X0+TW+MW*len(months)}" y2="{y}" stroke="{INK}" stroke-width="{2.4 if r == 0 else 1.6}"/>')

    def xpos(d):
        for i, (_, s, e) in enumerate(months):
            if s <= d < e:
                return X0 + TW + MW * (i + (d - s).days / (e - s).days)
        return X0 + TW + MW * len(months)

    def darker(hexc, f=0.72):
        c = [int(hexc[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{int(v*f):02x}" for v in c)

    for r, (name, s, e, col) in enumerate(tasks):
        y = Y0 + HH + RH * r
        o.append(text(X0 + 18, y + RH / 2, name, size=18, weight=800, anchor="start"))
        x1, x2 = xpos(s), xpos(e + (date(2026, 1, 2) - date(2026, 1, 1)))
        o.append(f'<rect x="{x1+2:.1f}" y="{y+14}" width="{x2-x1-4:.1f}" height="{RH-28}" rx="3" fill="{col}" stroke="{darker(col)}" stroke-width="2"/>')

    my = Y0 + total_h + 34
    o.append(f'<rect x="{X0+30}" y="{my}" width="{W-2*X0-60}" height="58" rx="14" fill="#fff" stroke="{INK}" stroke-width="2.4"/>')
    ms = ("<tspan font-weight=\"900\">Milestones: Nov</tspan> — data ready  |  <tspan font-weight=\"900\">Dec</tspan> — deployed MVP  |  "
          "<tspan font-weight=\"900\">Jan</tspan> — collaboration features  |  <tspan font-weight=\"900\">Feb</tspan> — testing &amp; defense")
    o.append(f'<text x="{W/2}" y="{my+29}" font-size="19" font-weight="400" text-anchor="middle" dominant-baseline="central" fill="{INK}">{ms}</text>')
    return svg(W, H, "\n".join(o), fam)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in [("01_context_diagram", context_diagram), ("02_data_flow_diagram", dfd),
                     ("03_entity_relationship_diagram", erd), ("04_gantt_chart", gantt)]:
        (out / f"{name}.svg").write_text(fn(), encoding="utf-8")
        print("wrote", name)
