# -*- coding: utf-8 -*-
"""Claude Wrapped : extraction des statistiques d'usage de Claude.

Lit les sessions de Claude Code de cette machine (~/.claude/projects), et si on les donne,
celles d'autres machines et l'export officiel de claude.ai. Écrit data/stats.json, seule entrée
de construire.py. Lecture seule, en flux, en priorité basse. Rien ne sort de la machine.

Usage :
  python extraire.py [--annee 2026] [--claude-ai export.zip] [--autre-machine "Portable=D:/copie/projects"]
"""
import argparse
import ctypes
import json
import os
import re
import statistics
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

VERSION = "1.0.1"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ICI = Path(__file__).resolve().parent
SORTIE = ICI / "data" / "stats.json"

# Tarifs publics de l'API en $ par million de tokens : entrée, sortie, lecture du cache (novembre 2026).
# L'écriture dans le cache coûte 1,25 fois l'entrée (5 min) ou 2 fois (1 h). Modèle inconnu : tarif de Sonnet 4.
TARIFS = [
    ("opus-5-5", 4, 20, 0.20), ("sonnet-5-5", 2, 10, 0.10), ("fable-5-2", 8, 40, 0.20),
    ("fable-5-1", 10, 50, 0.25), ("haiku-5-5", 0.1, 0.5, 0.01), ("fable", 10, 50, 1.0),
    ("opus-5", 5, 25, 0.5), ("opus-4-1", 15, 75, 1.5), ("opus-4-2025", 15, 75, 1.5), ("3-opus", 15, 75, 1.5),
    ("opus-4", 5, 25, 0.5), ("sonnet-5", 2, 10, 0.2),
    ("sonnet-4", 3, 15, 0.3), ("3-7-sonnet", 3, 15, 0.3), ("3-5-sonnet", 3, 15, 0.3),
    ("haiku-4", 1, 5, 0.1), ("haiku", 0.8, 4, 0.08),
]
ECRITURE = ("Write", "Edit", "MultiEdit", "NotebookEdit")
REGLAGES = "Réglages de Claude"
# Dossiers qui rangent des projets sans en être un : on regarde le dossier en dessous
GENERIQUES = {"documents", "desktop", "bureau", "downloads", "téléchargements", "onedrive", "projects",
              "projets", "projet", "dev", "code", "src", "repos", "repositories", "git", "github",
              "workspace", "workspaces", "work", "sites", "dossiers", "perso", "pro", "tmp", "temp"}

MOTS_VIDES = set("""
a à ai al alors as au aussi autre aux avec avoir bah bien bon bonne c ça ca car ce ceci cela celle celles celui
cent ces cet cette ceux chaque chez ci comme comment d dans de des deux dois doit donc dont du e elle elles en
encore es est et étaient était été être eu eux faire fait faut fois font hein ici il ils j je jusqu l la là le
les leur leurs lui m ma mais me même mes moi mon n ne ni non nos notre nous o on ont ou où par parce pas peu
peut peux plus pour pourquoi qu quand que quel quelle quelles quels qui quoi s sa sans se ses si sinon soit son
sont sous sur t ta te tes toi ton tous tout toute toutes très tu un une uns vers via voilà vos votre vous y
the to of and is in it for on that this with be are you i at as if or not can do an by from was have
https http www com fr html json md png jpg py js ts
""".split())

EXPRESSIONS = {
    "merci": r"\bmerci\b|\bthanks?\b", "stp / s'il te plaît": r"\bstp\b|s'il te pla[iî]t|svp|\bplease\b|\bpls\b",
    "parfait": r"\bparfait\b|\bperfect\b", "vas-y / go": r"\bvas[- ]y\b|^go\b|\bgo\b", "continue": r"\bcontinue\b",
    "pourquoi": r"\bpourquoi\b|\bwhy\b", "non": r"^non\b|^no\b", "ok": r"^ok\b|\bok\b",
    "putain / merde": r"\bputain\b|\bmerde\b|\bbordel\b|\bfuck|\bshit\b",
}
RAISON = {
    "Tu as raison": r"tu as (tout à fait |entièrement |bien )?raison|you'?re (absolutely )?right",
    "Bien vu": r"\bbien vu\b|\bgood catch\b",
    "Bonne remarque / question": r"bonne (remarque|question)|great (question|point)",
}
RAISON_RE = {k: re.compile(v, re.I) for k, v in RAISON.items()}
EXPR_RE = {k: re.compile(v, re.I | re.M) for k, v in EXPRESSIONS.items()}
MOT_RE = re.compile(r"[a-zàâäçéèêëîïôöùûüœ]+(?:-[a-zàâäçéèêëîïôöùûüœ]+)*")
TYPE_LIGNE = re.compile(r'^\{"type":"([a-z-]+)"')

PREFIXES_SYSTEME = (
    "<system-reminder", "<command-", "<local-command", "<task-notification", "<scheduled-task",
    "<artifact-content", "<cross-session", "<relay", "<side-sessions", "<ci-monitor", "<bash-",
    "<user-prompt-submit-hook", "this session is being continued", "caveat:", "another claude session",
    "# autonomous loop", "[image:", "<channel", "<teammate", "<tick", "base directory for this skill",
)
# Blocs système en tête des messages de Claude Design, et messages produits par l'interface
BALISES_TETE = re.compile(r"^(\s*<([a-z][a-z-]*)\b[^>]*>.*?</\2>)+", re.S)
DESIGN_AUTO = ("A background task has completed", "Questions answered:", "Save as standalone HTML",
               '<pasted_text name="Create design system"')


def priorite_basse():
    if sys.platform == "win32":
        try:
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
        except Exception:
            pass
    elif hasattr(os, "nice"):
        try:
            os.nice(10)
        except OSError:
            pass


def heure_locale(ts: datetime) -> datetime:
    """Heure du fuseau de la machine, heure d'été comprise."""
    return ts.astimezone()


def lire_ts(s):
    if not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


def tarif(modele):
    for cle, e, s, l in TARIFS:
        if cle in modele:
            return e, s, l
    return 3, 15, 0.3


def nom_modele(m):
    """claude-opus-5-5, claude-3-5-sonnet-20241022 vers « Opus 5.5 », « Sonnet 3.5 »."""
    x = re.sub(r"-\d{8}$", "", m.replace("claude-", ""))
    parts = re.split(r"[-.]", x)
    mots = [p for p in parts if p.isalpha()]
    nums = [p for p in parts if p.isdigit()]
    if not mots:
        return m
    return mots[0].capitalize() + (" " + ".".join(nums) if nums else "")


# Copies de travail de Claude Code : rattachées au dépôt qui les contient
WORKTREE = re.compile(r"/\.claude/worktrees/[^/]+", re.I)
# Dossiers temporaires et de logiciels : jamais un projet
IGNORES = re.compile(r"/appdata/|^/tmp(/|$)|^/private/|^/var/folders/|/\.cache/|/library/caches/|^[a-z]:/windows/")


def unifie(p):
    return WORKTREE.sub("", p.replace("\\", "/").rstrip("/"))


def norm(p):
    return unifie(p).casefold()


def est_maison(n):
    """Dossier personnel ou racine d'un disque, sous forme normalisée."""
    return bool(re.fullmatch(r"(/home/[^/]+|/users/[^/]+|[a-z]:/users/[^/]+|/root|[a-z]:|)", n))


BLOC_BALISE = re.compile(r"<([a-zA-Z][\w-]*)[^>]*>.*?</\1>", re.S)
BLOC_CODE = re.compile(r"```.*?```", re.S)
URL_CHEMIN = re.compile(r"https?://\S+|[a-zA-Z]:\\\S+|(?:/[\w.-]+){2,}")


def texte_propre(texte):
    """Ce que la personne a vraiment écrit : sans blocs collés, balises, code, adresses et chemins."""
    t = BLOC_BALISE.sub(" ", texte)
    t = re.sub(r"<[^>]+>", " ", t)
    t = BLOC_CODE.sub(" ", t)
    return URL_CHEMIN.sub(" ", t)


def texte_du_message(contenu):
    """Texte tapé d'un message utilisateur, nombre d'images, ou None si ce n'est pas un texte humain."""
    images = 0
    if isinstance(contenu, str):
        blocs = [contenu]
    elif isinstance(contenu, list):
        blocs = []
        for b in contenu:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                return None, 0
            if b.get("type") == "image":
                images += 1
            elif b.get("type") == "text":
                blocs.append(b.get("text") or "")
    else:
        return None, 0
    gardes = []
    for t in blocs:
        t2 = t.strip()
        if t2.lower().startswith(PREFIXES_SYSTEME[0]) or t2.startswith("<ide_"):
            t2 = re.sub(r"<(system-reminder|ide_[a-z_]+)>.*?</\1>", "", t2, flags=re.S).strip()
        if t2:
            gardes.append(t2)
    texte = "\n".join(gardes).strip()
    if not texte and images:
        return "", images
    return texte, images


def minutes_remplies(minutes, ecart_max):
    """Nombre de minutes actives en comblant les trous de moins de ecart_max minutes."""
    if not minutes:
        return 0
    m = sorted(minutes)
    total = 1
    for a, b in zip(m, m[1:]):
        total += (b - a) if b - a <= ecart_max else 1
    return total


class Export:
    """Export officiel de claude.ai : une ou plusieurs archives .zip, ou leurs dossiers décompressés."""

    def __init__(self, chemins):
        self.sources = []  # (zip ou dossier, nom de fichier relatif)
        for c in chemins or []:
            p = Path(c).expanduser()
            if p.is_file() and zipfile.is_zipfile(p):
                z = zipfile.ZipFile(p)
                self.sources += [(z, n) for n in z.namelist() if not n.endswith("/")]
            elif p.is_dir():
                self.sources += [(p, str(f.relative_to(p)).replace("\\", "/")) for f in p.rglob("*") if f.is_file()]
            else:
                raise SystemExit(f"Export claude.ai introuvable ou illisible : {p}")

    def _lire(self, src, nom):
        data = src.read(nom) if isinstance(src, zipfile.ZipFile) else (src / nom).read_bytes()
        return json.loads(data.decode("utf-8"))

    def un(self, fin):
        """Contenu du premier fichier dont le chemin se termine par fin, ou None."""
        for src, nom in self.sources:
            if nom == fin or nom.endswith("/" + fin):
                return self._lire(src, nom)
        return None

    def tous(self, dossier):
        """Contenus des fichiers .json d'un dossier de l'export."""
        return [self._lire(src, nom) for src, nom in self.sources
                if ("/" + nom).find("/" + dossier + "/") >= 0 and nom.endswith(".json")]


def sources_claude_code(args):
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
    s = [("cette machine", base / "projects")]
    for x in args.autre_machine or []:
        nom, sep, chemin = x.partition("=")
        if not sep:
            nom, chemin = f"machine {len(s) + 1}", nom
        s.append((nom.strip(), Path(chemin.strip()).expanduser()))
    return s


def principal(args):
    priorite_basse()
    t0 = time.time()
    annee = args.annee
    debut_annee = datetime(annee, 1, 1).astimezone()
    fin_annee = datetime(annee + 1, 1, 1).astimezone()
    dans_annee = lambda ts: debut_annee <= ts < fin_annee
    SOURCES = sources_claude_code(args)

    vus_msg, vus_outil, vus_texte, vus_user = set(), set(), set(), set()
    prompts = []           # (ts, texte, images, session, machine)
    interruptions = 0
    commandes = Counter()
    modeles = defaultdict(Counter)
    modeles_agents = defaultdict(Counter)
    mois = defaultdict(Counter)
    jours = defaultdict(Counter)
    machines = defaultdict(Counter)
    outils, outils_agents, skills, agents_types, mcp, bash_cmd, raison = (Counter() for _ in range(7))
    lignes_ecrites = Counter()
    lignes_chemin = Counter()           # chemin absolu du fichier écrit -> lignes
    chemins_session = defaultdict(Counter)  # session -> chemin touché -> poids
    ext_lignes = Counter()
    fichiers_touches = set()
    git_commits = sessions_lancees = publications = recherches_web = workflows = 0
    mots_claude = blocs_texte_claude = 0

    minutes_globales = set()
    minutes_session = defaultdict(set)
    minutes_principales = defaultdict(set)
    projet_salon = {}
    session_cwd, session_titre, session_ai_titre, session_machine = {}, {}, {}, {}
    session_appels, session_cout = Counter(), Counter()
    session_debut, session_fin = {}, {}
    cout_etat = {}
    entrees = Counter()

    fichiers = []
    for machine, racine in SOURCES:
        if not racine.exists():
            print(f"absent : {racine}")
            continue
        fichiers += [(machine, f) for f in racine.rglob("*.jsonl")]
    if args.max_fichiers:
        fichiers = fichiers[: args.max_fichiers]
    print(f"{len(fichiers)} fichiers de sessions Claude Code à lire")

    octets = 0
    for n, (machine, f) in enumerate(fichiers, 1):
        est_agent = "subagents" in f.parts
        cle_transcript = f"{machine}|{f.stem}|{f.parent.name if est_agent else ''}"
        try:
            octets += f.stat().st_size
            flux = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with flux:
            for ligne in flux:
                m = TYPE_LIGNE.match(ligne)
                if m:
                    if m.group(1) not in ("custom-title", "ai-title", "cost-state"):
                        continue
                elif '"type":"assistant"' not in ligne and '"type":"user"' not in ligne:
                    continue
                try:
                    d = json.loads(ligne)
                except ValueError:
                    continue
                t = d.get("type")
                sid = d.get("sessionId") or f.stem
                if t == "custom-title":
                    session_titre[sid] = d.get("customTitle")
                    continue
                if t == "ai-title":
                    session_ai_titre[sid] = d.get("aiTitle") or d.get("title")
                    continue
                if t == "cost-state":
                    cout_etat[sid] = float(d.get("totalCostUSD") or 0)
                    continue
                ts = lire_ts(d.get("timestamp"))
                if ts is None or not dans_annee(ts):
                    continue
                minute = int(ts.timestamp() // 60)
                cwd = d.get("cwd")
                if cwd and sid not in session_cwd:
                    session_cwd[sid] = cwd
                session_machine.setdefault(sid, machine)
                session_debut[sid] = min(session_debut.get(sid, ts), ts)
                session_fin[sid] = max(session_fin.get(sid, ts), ts)
                msg = d.get("message") if isinstance(d.get("message"), dict) else {}
                lateral = est_agent or d.get("isSidechain")

                if t == "assistant":
                    mid = msg.get("id") or d.get("requestId") or d.get("uuid")
                    modele = msg.get("model") or "?"
                    if modele == "<synthetic>":
                        continue
                    if mid not in vus_msg:
                        # Les sessions reprises recopient l'historique : on ne date un message qu'une fois
                        vus_msg.add(mid)
                        minutes_session[cle_transcript].add(minute)
                        if not lateral:
                            minutes_globales.add(minute)
                            minutes_principales[cle_transcript].add(minute)
                        u = msg.get("usage") or {}
                        ent = u.get("input_tokens") or 0
                        sor = u.get("output_tokens") or 0
                        lu = u.get("cache_read_input_tokens") or 0
                        ecr = u.get("cache_creation_input_tokens") or 0
                        e1h = (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
                        e5m = max(0, ecr - e1h)
                        pe, ps, pl = tarif(modele)
                        cout = (ent * pe + sor * ps + lu * pl + e5m * pe * 1.25 + e1h * pe * 2) / 1e6
                        cible = modeles_agents if lateral else modeles
                        for k, v in (("appels", 1), ("entree", ent), ("sortie", sor), ("lu", lu),
                                     ("ecrit", ecr), ("cout", cout)):
                            cible[modele][k] += v
                        loc = heure_locale(ts)
                        for c2 in (mois[loc.strftime("%Y-%m")], jours[loc.strftime("%Y-%m-%d")], machines[machine]):
                            c2["appels"] += 1
                            c2["jetons"] += ent + sor + lu + ecr
                            c2["cout"] += cout
                        session_appels[sid] += 1
                        session_cout[sid] += cout
                    for b in msg.get("content") or []:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "text":
                            txt = b.get("text") or ""
                            cle = (mid, txt[:40])
                            if cle in vus_texte:
                                continue
                            vus_texte.add(cle)
                            blocs_texte_claude += 1
                            mots_claude += len(txt.split())
                            for k, r in RAISON_RE.items():
                                if r.search(txt):
                                    raison[k] += 1
                        elif b.get("type") == "tool_use":
                            bid = b.get("id")
                            if bid in vus_outil:
                                continue
                            vus_outil.add(bid)
                            nom = b.get("name") or "?"
                            e = b.get("input") if isinstance(b.get("input"), dict) else {}
                            (outils_agents if lateral else outils)[nom] += 1
                            if nom.startswith("mcp__"):
                                mcp[nom.split("__")[1] if nom.count("__") >= 2 else nom] += 1
                            if nom == "Skill":
                                skills[e.get("skill") or e.get("command") or "?"] += 1
                            if nom in ("Agent", "Task"):
                                agents_types[e.get("subagent_type") or "general-purpose"] += 1
                            if nom in ("WebSearch", "WebFetch"):
                                recherches_web += 1
                            if nom == "Workflow":
                                workflows += 1
                            if nom.endswith("start_session"):
                                sessions_lancees += 1
                            if "publish_version" in nom or "publish_files" in nom or "edit_version" in nom:
                                publications += 1
                            if nom in ("Bash", "PowerShell"):
                                cmd = (e.get("command") or "").strip()
                                premier = re.split(r"[\s;|&]", cmd, maxsplit=1)[0].lower() if cmd else ""
                                premier = premier.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
                                if premier:
                                    bash_cmd[premier] += 1
                                if "git commit" in cmd:
                                    git_commits += 1
                            chemin = e.get("file_path") or e.get("notebook_path") or e.get("path")
                            if isinstance(chemin, str) and chemin.strip():
                                chemin = chemin.strip()
                                if not re.match(r"^([a-zA-Z]:[\\/]|/|~)", chemin) and session_cwd.get(sid):
                                    chemin = session_cwd[sid].rstrip("/\\") + "/" + chemin
                                chemins_session[sid][chemin] += 3 if nom in ECRITURE else 1
                                if nom in ECRITURE:
                                    fichiers_touches.add(norm(chemin))
                                    contenu = e.get("content") or e.get("new_string") or e.get("new_source") or ""
                                    if nom == "MultiEdit":
                                        contenu = "\n".join(x.get("new_string", "") for x in e.get("edits") or [] if isinstance(x, dict))
                                    nb = contenu.count("\n") + 1 if contenu else 0
                                    lignes_ecrites["agents" if lateral else "principal"] += nb
                                    lignes_chemin[chemin] += nb
                                    ext_lignes[Path(chemin).suffix.lower() or "(sans)"] += nb
                    continue

                # Messages tapés par la personne
                if lateral or d.get("isMeta") or d.get("textNotTyped"):
                    continue
                if d.get("promptSource") == "system":
                    continue
                if d.get("turnOrigin") in ("peer", "task_notification", "host_synthetic", "scheduled", "sdk", "system"):
                    continue
                texte, images = texte_du_message(msg.get("content"))
                if texte is None:
                    continue
                bas = texte.lower()
                if bas.startswith("[request interrupted"):
                    cle = d.get("uuid") or (d.get("timestamp"), "int")
                    if cle not in vus_user:
                        vus_user.add(cle)
                        interruptions += 1
                    continue
                if bas.startswith("<command-name>"):
                    c = re.search(r"<command-name>/?([^<]+)</command-name>", texte)
                    cle = d.get("uuid") or (d.get("timestamp"), texte[:30])
                    if c and cle not in vus_user:
                        vus_user.add(cle)
                        commandes["/" + c.group(1).strip().lstrip("/")] += 1
                    continue
                if any(bas.startswith(p) for p in PREFIXES_SYSTEME):
                    continue
                if not texte and not images:
                    continue
                cle = (d.get("timestamp", "")[:19], texte[:60])
                if cle in vus_user or d.get("uuid") in vus_user:
                    continue
                vus_user.add(cle)
                if d.get("uuid"):
                    vus_user.add(d["uuid"])
                propre = re.sub(r"</?pasted_content[^>]*>", "", texte)
                prompts.append((ts, propre, images, sid, machine))
                minutes_globales.add(minute)
                minutes_principales[cle_transcript].add(minute)
                entrees[d.get("entrypoint") or "?"] += 1

        if n % 200 == 0:
            print(f"{n}/{len(fichiers)} fichiers, {octets / 1e9:.1f} Go, {time.time() - t0:.0f} s", flush=True)

    # ---------- Export claude.ai : conversations, salons de Claude Code dans le cloud, Claude Design ----------
    export = Export(args.claude_ai)
    claude_ai = {"present": False}
    convs = export.un("conversations.json")
    if convs is not None:
        retenues, par_mois_ai, longues_ai, humains_ai = 0, Counter(), [], 0
        for c in convs:
            msgs = c.get("chat_messages") or []
            ts_c = lire_ts(c.get("created_at"))
            if ts_c is not None and dans_annee(ts_c):
                retenues += 1
                par_mois_ai[heure_locale(ts_c).strftime("%Y-%m")] += 1
                longues_ai.append((len(msgs), c.get("name") or "", c.get("created_at")))
            for m in msgs:
                ts = lire_ts(m.get("created_at"))
                if ts is None or not dans_annee(ts):
                    continue
                minutes_globales.add(int(ts.timestamp() // 60))
                if m.get("sender") != "human":
                    for k, r in RAISON_RE.items():
                        if r.search(m.get("text") or ""):
                            raison[k] += 1
                    continue
                texte = (m.get("text") or "").strip()
                pj = len(m.get("attachments") or []) + len(m.get("files") or [])
                if not texte and not pj:
                    continue
                humains_ai += 1
                prompts.append((ts, texte, pj, c.get("uuid"), "claude.ai"))
                session_cwd.setdefault(c.get("uuid"), "claude.ai")
        longues_ai.sort(reverse=True)
        claude_ai = {
            "present": True, "conversations_annee": retenues, "conversations_total": len(convs),
            "messages_humains_annee": humains_ai, "par_mois": dict(sorted(par_mois_ai.items())),
            "plus_longues": [{"messages": n, "titre": t, "date": d} for n, t, d in longues_ai[:6]],
        }

    cloud = {"present": False}
    salons_msgs = export.un("claude_code_cloud/channels/messages.json")
    if salons_msgs is not None:
        lire_cc = lambda fin: (export.un("claude_code_cloud/" + fin) or {}).get("claude_code_cloud", [])
        noms_salons = {c["channel_id"]: (c.get("content") or {}).get("name") or "?" for c in lire_cc("channels/channels.json")}
        tapes_salons = Counter()
        for m in salons_msgs.get("claude_code_cloud", []):
            ts = lire_ts(m.get("created_at"))
            if ts is None or not dans_annee(ts):
                continue
            minutes_globales.add(int(ts.timestamp() // 60))
            texte = (m.get("text") or "").strip()
            # seuls comptent les messages tapés, pas les clics sur les boutons des cartes
            if not m.get("author_account_uuid") or not texte or texte.startswith("Pressed the button"):
                continue
            nom = noms_salons.get(m.get("channel_id"), "?")
            sid = "salon:" + (m.get("channel_id") or "?")
            prompts.append((ts, texte, len(m.get("attachments") or []), sid, "cloud"))
            session_cwd.setdefault(sid, "cloud")
            projet_salon[sid] = nom
            tapes_salons[nom] += 1
        transcriptions = lire_cc("channel_session_transcripts.json")
        for t in transcriptions:
            ts = lire_ts(t.get("created_at"))
            if ts is not None and dans_annee(ts):
                minutes_session[f"cloud|{t.get('session_id')}|"].add(int(ts.timestamp() // 60))
        cloud = {"present": True, "messages_tapes": sum(tapes_salons.values()),
                 "sessions": len({t.get("session_id") for t in transcriptions})}

    design = {"present": False}
    chats = export.tous("design_chats")
    if chats:
        tapes_design = 0
        for k, c in enumerate(chats):
            for m in c.get("messages") or []:
                ts = lire_ts(m.get("created_at"))
                if ts is None or not dans_annee(ts):
                    continue
                minutes_globales.add(int(ts.timestamp() // 60))
                contenu = m.get("content") or {}
                if m.get("role") != "user":
                    continue
                texte = contenu.get("content") if isinstance(contenu.get("content"), str) else ""
                texte = BALISES_TETE.sub("", texte).strip()
                pj = len(contenu.get("attachments") or [])
                if (not texte and not pj) or texte.startswith(DESIGN_AUTO):
                    continue
                sid = "design:" + (c.get("uuid") or str(k))
                prompts.append((ts, texte, pj, sid, "claude.ai"))
                session_cwd.setdefault(sid, "claude.ai")
                tapes_design += 1
        design = {"present": True, "conversations": len(chats), "messages_tapes": tapes_design}

    if not prompts:
        raise SystemExit(f"Aucun message trouvé pour {annee}. Vérifie les dossiers de sessions et l'export claude.ai.")

    # ---------- Projets : d'après les dossiers où Claude a travaillé ----------
    dossiers = {}
    for c in session_cwd.values():
        if c and c not in ("claude.ai", "cloud") and not IGNORES.search(norm(c)):
            dossiers.setdefault(norm(c), unifie(c))
    racines = sorted(dossiers, key=len, reverse=True)
    conteneurs = {r for r in dossiers if est_maison(r) or any(o != r and o.startswith(r + "/") for o in dossiers)}

    @lru_cache(maxsize=None)
    def projet_du_chemin(chemin):
        """(nom du projet, dossier racine) d'un fichier, ou (None, None)."""
        n = norm(chemin)
        if IGNORES.search(n):
            return None, None
        m = re.match(r"(.*?)/\.claude(/|$)", n)
        if m and est_maison(m.group(1)):
            return REGLAGES, unifie(chemin)[:len(m.group(0))]
        orig = unifie(chemin).split("/")
        for r in racines:
            if n != r and not n.startswith(r + "/"):
                continue
            if r not in conteneurs:
                return orig[len(r.split("/")) - 1], dossiers[r]
            base = len(r.split("/"))
            for k in range(base, min(base + 3, len(orig) - 1)):
                comp = orig[k]
                if comp.casefold() not in GENERIQUES and not comp.startswith("."):
                    return comp, "/".join(orig[:k + 1])
            return None, None
        return None, None

    @lru_cache(maxsize=None)
    def projet_session(sid):
        cwd = session_cwd.get(sid, "")
        if cwd == "claude.ai":
            return "Conversations claude.ai"
        if sid in projet_salon:
            return projet_salon[sid]
        poids = Counter()
        for chemin, p in chemins_session[sid].items():
            nom, _ = projet_du_chemin(chemin)
            if nom:
                poids[nom] += p * (0.05 if nom == REGLAGES else 1)
        if poids:
            return poids.most_common(1)[0][0]
        nom = projet_du_chemin(cwd.rstrip("/\\") + "/x")[0] if cwd else None
        return nom or "Divers"

    projets = defaultdict(Counter)
    exemples = defaultdict(Counter)
    for sid in set(session_appels) | {p[3] for p in prompts}:
        proj = projet_session(sid) or "Divers"
        projets[proj]["appels"] += session_appels[sid]
        projets[proj]["cout"] += session_cout[sid]
        projets[proj]["sessions"] += 1
    for p in prompts:
        projets[projet_session(p[3]) or "Divers"]["prompts"] += 1
    for chemin, nb in lignes_chemin.items():
        nom, racine = projet_du_chemin(chemin)
        if nom:
            projets[nom]["lignes"] += nb
            exemples[nom][racine] += nb
    for chemins in chemins_session.values():
        for chemin, p in chemins.items():
            nom, racine = projet_du_chemin(chemin)
            if nom:
                exemples[nom][racine] += p

    # ---------- Agrégats ----------
    prompts.sort(key=lambda p: p[0])
    minutes_toi = minutes_remplies({int(p[0].timestamp() // 60) for p in prompts}, 20)
    jours_actifs = sorted({heure_locale(p[0]).date() for p in prompts})
    serie, meilleure, debut_serie, meilleure_debut, precedent = 0, 0, None, None, None
    for j in jours_actifs:
        if precedent and (j - precedent).days == 1:
            serie += 1
        else:
            serie, debut_serie = 1, j
        if serie >= meilleure:
            meilleure, meilleure_debut = serie, debut_serie
        precedent = j

    par_jour = Counter(heure_locale(p[0]).strftime("%Y-%m-%d") for p in prompts)
    par_heure = Counter(heure_locale(p[0]).hour for p in prompts)
    par_semaine = Counter(heure_locale(p[0]).weekday() for p in prompts)
    par_heure_ai = Counter(heure_locale(p[0]).hour for p in prompts if p[4] == "claude.ai")
    longueurs = [len(p[1]) for p in prompts]

    minutes_ensemble = minutes_remplies(minutes_globales, 15)
    m_tries = sorted(minutes_globales)
    actif_jour, actif_heure = Counter(), Counter()
    for a, b in zip(m_tries, m_tries[1:] + [None]):
        duree = (b - a) if b is not None and b - a <= 15 else 1
        dt = heure_locale(datetime.fromtimestamp(a * 60, tz=timezone.utc))
        actif_jour[dt.strftime("%Y-%m-%d")] += duree
        actif_heure[dt.hour] += duree
    minutes_claude = sum(minutes_remplies(s, 5) for s in minutes_session.values())
    minutes_claude_principal = sum(minutes_remplies(s, 5) for s in minutes_principales.values())

    # Claude en parallèle : transcriptions qui répondent dans la même minute
    par_minute = Counter()
    for s in minutes_session.values():
        for mnt in s:
            par_minute[mnt] += 1
    pic_minute, pic = par_minute.most_common(1)[0] if par_minute else (0, 0)

    duree_session = Counter()
    for cle, s in minutes_principales.items():
        duree_session[cle.split("|")[1]] += minutes_remplies(s, 15)
    titre = lambda sid: session_titre.get(sid) or session_ai_titre.get(sid)
    cheres = [{"session": sid, "cout": round(c, 2), "appels": session_appels[sid], "titre": titre(sid),
               "projet": projet_session(sid)} for sid, c in session_cout.most_common(5)]

    mots, debuts = Counter(), Counter()
    propres = [texte_propre(p[1]) for p in prompts]
    for t in propres:
        bas = t.lower().replace("’", "'")
        liste = [w for w in MOT_RE.findall(re.sub(r"\b[a-z]+'", " ", bas)) if len(w) > 2 and w not in MOTS_VIDES]
        mots.update(set(liste))
        tete = " ".join(MOT_RE.findall(bas.replace("'", " "))[:2])
        if tete:
            debuts[tete] += 1
    expressions = {k: sum(1 for t in propres if r.search(t)) for k, r in EXPR_RE.items()}
    code_prompts = [p for p in prompts if p[4] != "claude.ai"]

    def total(dico, cle):
        return sum(v[cle] for v in dico.values())

    tout_modeles = defaultdict(Counter)
    for src in (modeles, modeles_agents):
        for k, v in src.items():
            tout_modeles[nom_modele(k)].update(v)

    stats = {
        "version_extraction": VERSION, "annee": annee,
        "genere_le": datetime.now(timezone.utc).isoformat(),
        "sources": [{"machine": m, "present": r.exists()} for m, r in SOURCES],
        "fichiers_lus": len(fichiers), "octets_lus": octets, "duree_extraction_s": round(time.time() - t0),
        "periode": {"premier": prompts[0][0].isoformat(), "dernier": prompts[-1][0].isoformat()},
        "premier_prompt": {"texte": prompts[0][1][:600], "date": prompts[0][0].isoformat(), "machine": prompts[0][4]},
        "premier_prompt_code": {"texte": code_prompts[0][1][:600], "date": code_prompts[0][0].isoformat(),
                                "machine": code_prompts[0][4]} if code_prompts else None,
        "claude_ai": claude_ai, "cloud": cloud, "claude_design": design,
        "prompts": {
            "total": len(prompts), "images": sum(p[2] for p in prompts),
            "caracteres": sum(longueurs), "mediane": statistics.median(longueurs),
            "interruptions": interruptions,
        },
        "sessions": {"avec_prompt": len({p[3] for p in prompts}), "toutes": len(session_appels),
                     "lancees_par_claude": sessions_lancees},
        "jours": {
            "actifs": len(jours_actifs), "serie_max": meilleure,
            "serie_debut": meilleure_debut.isoformat() if meilleure_debut else None,
            "dernier_jour_actif": jours_actifs[-1].isoformat() if jours_actifs else None,
            "jour_record": par_jour.most_common(1)[0],
            "jour_record_minutes": actif_jour.most_common(1)[0] if actif_jour else None,
            "par_jour_prompts": dict(sorted(par_jour.items())),
            "par_jour_minutes": dict(sorted(actif_jour.items())),
            "par_jour_jetons": {k: v["jetons"] for k, v in sorted(jours.items())},
            "par_heure_prompts": {h: par_heure[h] for h in range(24)},
            "par_heure_claude_ai": {h: par_heure_ai[h] for h in range(24)},
            "par_semaine_prompts": {d: par_semaine[d] for d in range(7)},
        },
        "temps": {
            "minutes_ensemble": minutes_ensemble, "minutes_toi": minutes_toi,
            "minutes_claude_principal": minutes_claude_principal, "minutes_claude_total": minutes_claude,
            "pic_claudes_simultanes": pic,
            "pic_quand": datetime.fromtimestamp(pic_minute * 60, tz=timezone.utc).isoformat() if pic else None,
        },
        "modeles": {k: dict(v) for k, v in sorted(tout_modeles.items(), key=lambda kv: -kv[1]["appels"])},
        "totaux": {
            "appels": total(tout_modeles, "appels"), "appels_agents": total(modeles_agents, "appels"),
            "entree": total(tout_modeles, "entree"), "sortie": total(tout_modeles, "sortie"),
            "lu": total(tout_modeles, "lu"), "ecrit": total(tout_modeles, "ecrit"),
            "cout": round(total(tout_modeles, "cout"), 2),
            "cout_etat_claude_code": round(sum(cout_etat.values()), 2),
            "mots_claude": mots_claude, "blocs_texte_claude": blocs_texte_claude,
        },
        "mois": {k: dict(v) for k, v in sorted(mois.items())},
        "machines": {k: dict(v) for k, v in machines.items()},
        "machines_prompts": dict(Counter(p[4] for p in prompts)),
        "projets": {k: {**dict(v), "dossiers": [r for r, _ in exemples[k].most_common(3)]}
                    for k, v in sorted(projets.items(), key=lambda kv: -kv[1]["appels"])},
        "outils": dict(outils.most_common(40)), "outils_agents": dict(outils_agents.most_common(25)),
        "skills": dict(skills.most_common(25)), "agents_types": dict(agents_types.most_common(20)),
        "mcp": dict(mcp.most_common(25)), "commandes_shell": dict(bash_cmd.most_common(30)),
        "commandes_slash": dict(commandes.most_common(25)),
        "code": {"lignes": dict(lignes_ecrites), "fichiers": len(fichiers_touches),
                 "extensions": dict(ext_lignes.most_common(15)), "git_commits": git_commits},
        "divers": {"recherches_web": recherches_web, "workflows": workflows, "publications_artefacts": publications,
                   "tu_as_raison": dict(raison), "expressions": expressions, "entrees": dict(entrees)},
        "mots": mots.most_common(80), "debuts": debuts.most_common(25),
        "sessions_cheres": cheres,
    }
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(stats, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Écrit {SORTIE.relative_to(ICI)} en {time.time() - t0:.0f} s : {len(prompts)} messages, "
          f"{len(session_appels)} sessions Claude Code, export claude.ai {'lu' if convs is not None else 'absent'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Extrait les statistiques d'usage de Claude pour une année.")
    ap.add_argument("--annee", type=int, default=datetime.now().year)
    ap.add_argument("--claude-ai", action="append", metavar="CHEMIN",
                    help="archive .zip de l'export claude.ai, ou son dossier décompressé (répétable)")
    ap.add_argument("--autre-machine", action="append", metavar="NOM=CHEMIN",
                    help="copie du dossier ~/.claude/projects d'une autre machine (répétable)")
    ap.add_argument("--max-fichiers", type=int, default=0, help=argparse.SUPPRESS)
    principal(ap.parse_args())
