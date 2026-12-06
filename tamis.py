#!/usr/bin/env python3
"""tamis : filtre de sortie façon rtk, pour Claude Code.

Aucune commande n'est réécrite (l'auto mode valide donc exactement ce qui tourne).
Tout se passe APRÈS exécution, via le hook PostToolUse `updatedToolOutput` :
  1. Filtre générique de la sortie Bash : ANSI, barres de progression, lignes
     très longues, lignes répétées, résultats grep regroupés par fichier,
     plafond avec tête + lignes notables + queue (brut complet gardé sur disque).
  2. Anti-relecture : un fichier inchangé déjà lu (Read, cat, sed -n, head, tail)
     n'est pas renvoyé une deuxième fois ; redemander dans les 3 min force.
  3. Compteur temps réel par session pour la barre d'état.

Sortie brute : préfixer la commande par `TAMIS=0 `.
"""
import json, os, re, shlex, subprocess, sys, time

HOME = os.path.expanduser("~")
BASE = os.environ.get("TAMIS_HOME", os.path.join(HOME, ".cache", "tamis"))
OUT_DIR = os.path.join(BASE, "out")
SESS_DIR = os.path.join(BASE, "sessions")
STATS = os.path.join(BASE, "stats.jsonl")

W = int(os.environ.get("TAMIS_W", 300))        # largeur max d'une ligne
CAP = int(os.environ.get("TAMIS_CAP", 8000))  # plafond de la sortie (caractères)
RETRY_WINDOW = 180

IMPORTANT = re.compile(r"error|erreur|fail|échec|exception|traceback|fatal|denied|refus|"
                       r"not found|introuvable|warning|panic|segfault|killed", re.I)
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
GREP_LINE = re.compile(r"^([^:\s][^:]*):(\d+)([:-])(.*)$")


# --------------------------------------------------------------------------- filtre
def compress(text):
    text = ANSI.sub("", text)
    out, prev, rep, blank = [], None, 0, 0

    def flush():
        if rep >= 2:
            out.append(f"  [tamis : ligne précédente répétée {rep} fois de plus]")
        elif rep == 1:
            out.append(prev)

    for line in text.split("\n"):
        if "\r" in line:
            line = line.rstrip("\r").split("\r")[-1]
        line = line.rstrip()
        if len(line) > W:
            keep = W - 40
            line = f"{line[:keep]} …[+{len(line) - keep} car.]"
        if line == prev and line:
            rep += 1
            continue
        flush()
        rep = 0
        prev = line
        if not line:
            blank += 1
            if blank > 1:
                continue
        else:
            blank = 0
        out.append(line)
    flush()
    while out and not out[-1]:
        out.pop()
    return out


def group_grep(lines):
    """`fichier:12:texte` répété → en-tête de fichier puis `  12: texte` (comme rtk grep)."""
    if len(lines) < 8:
        return lines
    parsed = [GREP_LINE.match(l) for l in lines]
    if sum(1 for m in parsed if m) < 0.8 * len(lines):
        return lines
    files = {m.group(1) for m in parsed if m}
    if len(files) >= len(lines) * 0.7:  # presque une ligne par fichier : rien à gagner
        return lines
    out, cur = [], None
    for l, m in zip(lines, parsed):
        if not m:
            out.append(l); cur = None; continue
        if m.group(1) != cur:
            cur = m.group(1); out.append(cur)
        out.append(f"  {m.group(2)}{m.group(3)} {m.group(4).strip()}")
    return out


def _save_raw(text):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, time.strftime("%Y%m%d-%H%M%S-") + str(os.getpid()) + ".log")
    with open(path, "w") as f:
        f.write(text)
    try:
        fs = sorted(os.listdir(OUT_DIR))
        for f in fs[:-300]:
            os.remove(os.path.join(OUT_DIR, f))
    except OSError:
        pass
    return path


def cap(lines, raw, limit=CAP):
    text = "\n".join(lines)
    if len(text) <= limit:
        return text
    head, size = [], 0
    for l in lines:
        if size + len(l) > limit * 0.55:
            break
        head.append(l); size += len(l) + 1
    tail, size = [], 0
    for l in reversed(lines[len(head):]):
        if size + len(l) > limit * 0.30:
            break
        tail.insert(0, l); size += len(l) + 1
    middle = lines[len(head):len(lines) - len(tail)]
    hits = [l for l in middle if IMPORTANT.search(l)][:15]
    keep = _save_raw(raw)
    note = [f"[tamis : {len(middle)} lignes masquées sur {len(lines)} ; sortie brute complète ({len(raw)} car.) : {keep}",
            f"         → cible avec : grep -n 'motif' {keep}   ou   sed -n 'A,Bp' {keep}]"]
    if hits:
        note.append("[tamis : lignes notables dans la partie masquée]")
        note += hits
    return "\n".join(head + note + tail)


def filter_text(text, limit=CAP, grep=False):
    if text.count("\0") > 8:
        return f"[tamis : sortie binaire de {len(text)} octets non affichée]"
    lines = compress(text)
    if grep:
        lines = group_grep(lines)
    return cap(lines, text, limit)


# --------------------------------------------------------------------------- état de session
def _sess(sid, ext="json"):
    os.makedirs(SESS_DIR, exist_ok=True)
    return os.path.join(SESS_DIR, re.sub(r"[^A-Za-z0-9_-]", "_", sid or "x") + "." + ext)


def _jload(p, default):
    try:
        with open(p) as f: return json.load(f)
    except (OSError, ValueError): return default


def _jsave(p, obj):
    try:
        tmp = p + ".tmp"
        with open(tmp, "w") as f: json.dump(obj, f)
        os.replace(tmp, p)
    except OSError:
        pass


def record(sid, label, before, after):
    """Compteurs : par session (barre d'état) et journal global (tamis gain)."""
    g = _jload(_sess(sid, "gain"), {"n": 0, "in": 0, "out": 0, "t0": time.time()})
    g["n"] += 1; g["in"] += before; g["out"] += after; g["t"] = time.time()
    _jsave(_sess(sid, "gain"), g)
    try:
        with open(STATS, "a") as f:
            f.write(json.dumps({"t": int(time.time()), "s": sid[:8], "c": label[:60],
                                "in": before, "out": after}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _sig(paths):
    sig = []
    for p in paths:
        try:
            if not os.path.isfile(p): return None
            s = os.stat(p)
        except OSError:
            return None
        sig.append([p, s.st_mtime_ns, s.st_size])
    return sig


def seen_before(sid, key, paths):
    """Horodatage de la lecture précédente si elle est identique et le fichier inchangé,
    sinon False. Une deuxième demande dans les 3 minutes passe (le modèle en a besoin)."""
    sig = _sig(paths)
    if sig is None:
        return False
    p = _sess(sid)
    st = _jload(p, {})
    now = time.time()
    prev = st.get(key)
    if prev and prev["sig"] == sig:
        if prev.get("warned") and now - prev["warned"] < RETRY_WINDOW:
            prev["warned"] = 0
            _jsave(p, st)
            return False
        prev["warned"] = now
        _jsave(p, st)
        return prev["t"]
    st[key] = {"sig": sig, "t": now, "warned": 0}
    if len(st) > 2000:
        for k in sorted(st, key=lambda k: st[k]["t"])[:500]:
            st.pop(k)
    _jsave(p, st)
    return False


READ_CMD = re.compile(r"^\s*(cat|head|tail|sed|nl)\b")


def bash_read_paths(cmd, cwd):
    """Lecture pure de fichiers : cat F…, sed -n 'a,bp' F, head/tail -n N F, nl F."""
    if not READ_CMD.match(cmd) or re.search(r"[|;&<>`$(){}*?\n]", cmd):
        return None
    try:
        argv = shlex.split(cmd)
    except ValueError:
        return None
    prog, args, files, i = argv[0], argv[1:], [], 0
    while i < len(args):
        a = args[i]
        if prog == "sed" and a == "-n":
            if i + 1 >= len(args) or not re.fullmatch(r"[\d,$]+p", args[i + 1]):
                return None
            i += 2; continue
        if prog in ("head", "tail") and a in ("-n", "-c"):
            i += 2; continue
        if a.startswith("-"):
            if prog == "sed" or (prog == "tail" and "f" in a.lower()):
                return None
            i += 1; continue
        if prog == "sed" and re.fullmatch(r"[\d,$]+p", a):
            i += 1; continue
        files.append(os.path.join(cwd, os.path.expanduser(a)))
        i += 1
    return files or None


def ago(t):
    m = int((time.time() - t) / 60)
    return "à l'instant" if m < 1 else f"il y a {m} min"


# --------------------------------------------------------------------------- hooks
def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))
    return 0


def post_bash(data):
    inp = data.get("tool_input") or {}
    resp = data.get("tool_response")
    if not isinstance(resp, dict) or resp.get("isImage") or inp.get("run_in_background"):
        return 0
    cmd = inp.get("command", "")
    if re.match(r"^\s*(TAMIS=0|rtk bypass)\b", cmd):
        return 0
    sid, cwd = data.get("session_id", ""), data.get("cwd") or os.getcwd()
    out, err = resp.get("stdout") or "", resp.get("stderr") or ""
    before = len(out) + len(err)
    if before < 200:
        return 0

    new = dict(resp)
    paths = bash_read_paths(cmd, cwd)
    t = paths and seen_before(sid, "bash:" + cwd + ":" + cmd.strip(), paths)
    if t:
        new["stdout"] = (f"[tamis : même lecture déjà faite {ago(t)}, fichier inchangé ; le contenu est "
                         f"déjà dans ton contexte. Si tu l'as perdu, relance la même commande (elle passera).]")
        new["stderr"] = ""
    else:
        grep = bool(re.match(r"^\s*(cd\s+\S+\s*(&&|;)\s*)?(grep|rg|git grep)\b", cmd))
        new["stdout"] = filter_text(out, CAP, grep)
        new["stderr"] = filter_text(err, CAP // 3) if err else err
    after = len(new["stdout"]) + len(new["stderr"])
    if after >= before:
        return 0
    record(sid, cmd.strip().split("\n")[0], before, after)
    return emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": new}})


def pre_read(data):
    inp = data.get("tool_input") or {}
    p = inp.get("file_path")
    if not p or inp.get("pages"):
        return 0
    if os.path.splitext(p)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".ipynb"):
        return 0
    sid = data.get("session_id", "")
    t = seen_before(sid, f"read:{p}:{inp.get('offset')}:{inp.get('limit')}", [p])
    if not t:
        return 0
    try:
        size = os.path.getsize(p)
        if inp.get("limit"):
            size = min(size, int(inp["limit"]) * 60)
    except OSError:
        size = 0
    record(sid, "Read " + os.path.basename(p), size, 200)
    return emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": (f"tamis : {p} déjà lu {ago(t)} avec les mêmes paramètres et inchangé "
                                     "depuis ; son contenu est déjà dans ton contexte. Si tu l'as perdu, "
                                     "relance exactement la même lecture : elle passera.")}})


def hook_reset(data):
    """SessionStart compact/clear : le contexte a été résumé, on oublie les lectures."""
    try: os.remove(_sess(data.get("session_id", "")))
    except OSError: pass
    return 0


def cmd_hook(kind):
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        return {"post": post_bash, "read": pre_read, "reset": hook_reset}.get(kind, lambda d: 0)(data)
    except Exception as e:  # un hook qui plante ne doit jamais gêner Claude
        print(f"tamis: {e}", file=sys.stderr)
        return 0


# --------------------------------------------------------------------------- affichage
def human(n):
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.1f}k" if n >= 1e3 else str(int(n))


def cmd_status(sid=None):
    """Segment de barre d'état : économies de la session et du jour (en tokens ≈ car./4)."""
    if sid is None:
        try: sid = json.load(sys.stdin).get("session_id", "")
        except ValueError: sid = ""
    g = _jload(_sess(sid, "gain"), None) if sid else None
    day_in = day_out = 0
    since = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    try:
        with open(STATS, "rb") as f:
            f.seek(0, 2); start = max(0, f.tell() - 400_000); f.seek(start)
            for line in f.read().decode(errors="replace").splitlines()[1 if start else 0:]:
                try: d = json.loads(line)
                except ValueError: continue
                if d["t"] >= since:
                    day_in += d["in"]; day_out += d["out"]
    except OSError:
        pass
    parts = []
    if g and g["in"]:
        s = (g["in"] - g["out"]) / 4
        parts.append(f"session −{human(s)} tok ({100*(g['in']-g['out'])/g['in']:.0f} %, {g['n']} sorties)")
    if day_in:
        parts.append(f"jour −{human((day_in-day_out)/4)}")
    print("\033[36m🧹 tamis\033[0m " + (" · ".join(parts) if parts else "en attente"))
    return 0


def cmd_gain(days=30):
    since = time.time() - days * 86400
    tot_in = tot_out = n = 0
    per = {}
    try:
        for line in open(STATS):
            d = json.loads(line)
            if d["t"] < since: continue
            n += 1; tot_in += d["in"]; tot_out += d["out"]
            k = " ".join(d["c"].split()[:2])[:40]
            a = per.setdefault(k, [0, 0, 0]); a[0] += 1; a[1] += d["in"]; a[2] += d["out"]
    except (OSError, ValueError, KeyError):
        pass
    if not n:
        print("Aucune statistique pour l'instant."); return 0
    s = tot_in - tot_out
    print(f"tamis, {days} derniers jours : {n} sorties filtrées, {tot_in//4:,} → {tot_out//4:,} tokens "
          f"(≈ {s//4:,} économisés, {100*s/max(1,tot_in):.1f} %)")
    print(f"{'commande':40} {'n':>6} {'économisé':>10}")
    for k, (c, i, o) in sorted(per.items(), key=lambda kv: kv[1][2] - kv[1][1])[:20]:
        print(f"{k:40} {c:>6} {(i-o)//4:>10,}")
    return 0


def main(argv):
    if len(argv) >= 2 and argv[0] == "hook":
        return cmd_hook(argv[1])
    if argv and argv[0] == "filter":  # filtre manuel : commande | tamis filter
        text = open(argv[1], errors="replace").read() if len(argv) > 1 else sys.stdin.read()
        print(filter_text(text)); return 0
    if argv and argv[0] == "status":
        return cmd_status(argv[1] if len(argv) > 1 else None)
    if argv and argv[0] == "gain":
        return cmd_gain(int(argv[1]) if len(argv) > 1 else 30)
    if argv and argv[0] == "analyse":
        here = os.path.dirname(os.path.realpath(__file__))
        return subprocess.call([sys.executable, "-I", os.path.join(here, "analyse.py")] + argv[1:])
    print(__doc__)
    print("usage : tamis gain [jours] | status [session] | analyse [jours] | filter [fichier]")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
