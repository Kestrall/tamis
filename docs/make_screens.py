#!/usr/bin/env python3
"""Génère les visuels SVG du README à partir de VRAIES sorties de tamis.

    python3 docs/make_screens.py

Les sorties « avant » sont des exemples synthétiques ; les sorties « après »
sont produites par tamis.filter_text, sans retouche.
"""
import html, importlib.util, os, random, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["TAMIS_HOME"] = tempfile.mkdtemp(prefix="tamis-demo-")
spec = importlib.util.spec_from_file_location("tamis", os.path.join(HERE, "..", "tamis.py"))
tamis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tamis)

FONT = "ui-monospace,SFMono-Regular,'JetBrains Mono',Menlo,Consolas,monospace"
CW, LH, FS = 7.8, 18, 13          # largeur d'un caractère, hauteur de ligne, taille
BG, PANEL, FG, DIM = "#0d1117", "#161b22", "#c9d1d9", "#6e7681"
RED, YEL, GRN, CYA, MAG = "#ff7b72", "#e3b341", "#3fb950", "#39c5cf", "#d2a8ff"
TAMIS_DIR = os.path.join(os.environ["TAMIS_HOME"], "out")


def colour(line):
    if line.startswith("[tamis") or line.startswith("  [tamis") or line.startswith("         →"):
        return CYA
    if re.search(r"error|erreur|traceback|fatal|failed|exception", line, re.I):
        return RED
    if re.search(r"warn", line, re.I):
        return YEL
    if line.startswith("$ "):
        return MAG
    if line.startswith("✓") or "PASSED" in line:
        return GRN
    if re.match(r"^\S+\.(py|ts|js)$", line):
        return MAG
    return FG


def wrap(lines, cols):
    out = []
    for l in lines:
        l = l.replace(TAMIS_DIR, "~/.cache/tamis/out").replace("\x1b", "␛").replace("\r", "␍")
        while len(l) > cols:
            out.append((l[:cols], True))
            l = "  " + l[cols:]
        out.append((l, False))
    return out


def panel(x, y, w, title, sub, lines, cols, max_rows, accent):
    rows = wrap(lines, cols)
    more = 0
    if len(rows) > max_rows:
        more = len(rows) - (max_rows - 1)
        rows = rows[:max_rows - 1]
    h = 70 + (len(rows) + (1 if more else 0)) * LH + 16
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{PANEL}" stroke="#30363d"/>',
         f'<circle cx="{x+20}" cy="{y+20}" r="6" fill="#ff5f57"/><circle cx="{x+40}" cy="{y+20}" r="6" fill="#febc2e"/>'
         f'<circle cx="{x+60}" cy="{y+20}" r="6" fill="#28c840"/>',
         f'<text x="{x+84}" y="{y+25}" fill="{accent}" font-weight="700" font-size="14">{html.escape(title)}</text>',
         f'<text x="{x+w-16}" y="{y+25}" fill="{DIM}" font-size="12" text-anchor="end">{html.escape(sub)}</text>',
         f'<line x1="{x}" y1="{y+40}" x2="{x+w}" y2="{y+40}" stroke="#30363d"/>']
    ty = y + 64
    for text, _ in rows:
        s.append(f'<text x="{x+16}" y="{ty}" fill="{colour(text.strip())}" xml:space="preserve">{html.escape(text)}</text>')
        ty += LH
    if more:
        s.append(f'<text x="{x+16}" y="{ty}" fill="{DIM}" font-style="italic">… {more} lignes de plus (coupé pour l’image)</text>')
    return "\n".join(s), h


def demo(name, title, cmd, before, grep=False, max_rows=34, limit=None):
    after = tamis.filter_text(before, limit or tamis.CAP, grep)
    b, a = len(before), len(after)
    cols = 78
    w = int(cols * CW + 40)
    gain = 100 * (b - a) / b
    p1, h1 = panel(20, 76, w, "sans tamis", f"{b:,} car. ≈ {b//4:,} tokens".replace(",", " "),
                   ["$ " + cmd] + before.rstrip("\n").split("\n"), cols, max_rows, DIM)
    p2, h2 = panel(40 + w, 76, w, "avec tamis", f"{a:,} car. ≈ {a//4:,} tokens".replace(",", " "),
                   ["$ " + cmd] + after.split("\n"), cols, max_rows, CYA)
    W, H = 60 + 2 * w, 76 + max(h1, h2) + 20
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}" font-size="{FS}">
<rect width="{W}" height="{H}" rx="14" fill="{BG}"/>
<text x="20" y="44" fill="#f0f6fc" font-size="20" font-weight="700">{html.escape(title)}</text>
<rect x="{W-200}" y="22" width="180" height="32" rx="16" fill="#0f2e1a" stroke="{GRN}"/>
<text x="{W-110}" y="43" fill="{GRN}" font-size="15" font-weight="700" text-anchor="middle">−{gain:.0f} % de tokens</text>
{p1}
{p2}
</svg>'''
    open(os.path.join(HERE, name), "w").write(svg)
    print(f"{name}: {b} → {a} car. (−{gain:.0f} %)")


# --------------------------------------------------------------- exemples
random.seed(7)

build = ["> app@2.4.0 build", "> vite build", "vite v6.0.3 building for production..."]
build += ["\x1b[32m✓\x1b[0m transforming src/components/Widget.tsx"] * 28
build += ["\r 12% [=====               ] modules\r 48% [==========          ] modules\r100% [====================] modules"]
build += ["(!) warning: chunk vendor-react.js is larger than 500 kB after minification. Consider: - Using dynamic "
          "import() to code-split the application - Use build.rollupOptions.output.manualChunks to improve chunking: "
          "https://rollupjs.org/configuration-options/#output-manualchunks - Adjust chunk size limit for this warning "
          "via build.chunkSizeWarningLimit. " + "Generated sourcemap vendor-react.js.map (base64 inline) " + "A" * 220]
build += ["", "", "", "dist/index.html                 0.46 kB │ gzip:   0.30 kB",
          "dist/assets/index-4f2a.css     18.12 kB │ gzip:   4.07 kB",
          "dist/assets/index-9c1b.js     512.80 kB │ gzip: 165.02 kB", "✓ built in 4.21s"]
demo("demo-build.svg", "Lignes répétées, barres de progression, lignes géantes", "npm run build",
     "\n".join(build) + "\n")

grep = []
for f, n in [("packages/web/src/features/checkout/api/client.ts", 9), ("packages/web/src/features/account/api/users.ts", 7), ("packages/web/src/features/cart/store/cart.ts", 6), ("packages/shared/src/utils/http.ts", 5)]:
    for ln in sorted(random.sample(range(10, 400), n)):
        grep.append(f"{f}:{ln}:    return fetchJson(url, opts);")
demo("demo-grep.svg", "Résultats grep regroupés par fichier", "grep -rn fetchJson src/", "\n".join(grep) + "\n", grep=True)

log = []
for i in range(1, 420):
    log.append(f"tests/test_module_{i//12:02d}.py::test_case_{i:03d} PASSED [{100*i//420:3d}%]")
    if i == 233:
        log.append("tests/test_module_19.py::test_case_233 FAILED")
        log.append("E   AssertionError: expected 200, got 503 (upstream timeout)")
log.append("=========== 1 failed, 418 passed in 12.84s ===========")
demo("demo-cap.svg", "Plafond : tête + erreurs repêchées + queue (plafond 1 500 car. ici, 8 000 par défaut)",
     "pytest -v", "\n".join(log) + "\n", max_rows=32, limit=1500)

# --------------------------------------------------------------- status line
W, H = 900, 96
sl = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}" font-size="14">
<rect width="{W}" height="{H}" rx="12" fill="{BG}" stroke="#30363d"/>
<text x="20" y="36" fill="{DIM}">&gt; <tspan fill="{FG}">corrige le test qui échoue</tspan></text>
<line x1="20" y1="52" x2="{W-20}" y2="52" stroke="#30363d"/>
<text x="20" y="78" fill="{CYA}" font-weight="700">🧹 tamis <tspan fill="{FG}" font-weight="400">session −12.4k tok (48 %, 23 sorties) · jour −42.9k</tspan></text>
</svg>'''
open(os.path.join(HERE, "statusline.svg"), "w").write(sl)

# --------------------------------------------------------------- bannière
W, H = 1200, 300
mesh = "".join(f'<line x1="{x}" y1="0" x2="{x}" y2="{H}" stroke="#39c5cf" stroke-opacity=".06"/>' for x in range(0, W, 24))
mesh += "".join(f'<line x1="0" y1="{y}" x2="{W}" y2="{y}" stroke="#39c5cf" stroke-opacity=".06"/>' for y in range(0, H, 24))
grains = "".join(f'<rect x="{80+random.randint(0,220)}" y="{40+i*9}" width="{random.randint(30,190)}" height="4" rx="2" fill="#6e7681" opacity=".55"/>' for i in range(10))
kept = "".join(f'<rect x="{80+random.randint(0,40)}" y="{190+i*11}" width="{random.randint(40,90)}" height="5" rx="2" fill="#39c5cf"/>' for i in range(5))
banner = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0d1117"/><stop offset="1" stop-color="#10232b"/></linearGradient></defs>
<rect width="{W}" height="{H}" rx="18" fill="url(#g)"/>
{mesh}
{grains}
<path d="M70 150 L360 150 L300 178 L130 178 Z" fill="none" stroke="#39c5cf" stroke-width="3"/>
<path d="M140 164 h150" stroke="#39c5cf" stroke-dasharray="4 6" stroke-width="2"/>
{kept}
<text x="440" y="140" fill="#f0f6fc" font-size="76" font-weight="800">tamis</text>
<text x="444" y="186" fill="#8b949e" font-size="20">Un filtre de sortie pour Claude Code.</text>
<g transform="translate(975 96)"><rect width="200" height="108" rx="14" fill="#0f2e1a" stroke="#3fb950"/>
<text x="100" y="54" fill="#3fb950" font-size="40" font-weight="800" text-anchor="middle">−49 %</text>
<text x="100" y="84" fill="#8b949e" font-size="14" text-anchor="middle">mesuré sur 30 jours</text></g>
<text x="444" y="218" fill="#8b949e" font-size="20">Même info, <tspan fill="#3fb950" font-weight="700">moitié moins de tokens</tspan>.</text>
</svg>'''
open(os.path.join(HERE, "banner.svg"), "w").write(banner)
print("statusline.svg, banner.svg")
