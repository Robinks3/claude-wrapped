# -*- coding: utf-8 -*-
"""Claude Wrapped : fabrique la story à partir de data/stats.json (produit par extraire.py).

Calcule ce que montre chaque carte, l'injecte dans gabarit.html et écrit sortie/claude-wrapped-<année>.html :
un seul fichier qui marche hors ligne, polices comprises. Seuls les chiffres et les quelques textes
montrés par les cartes entrent dans la page.

Usage :
  python construire.py --lister-projets    projets trouvés, pour leur choisir des noms parlants
  python construire.py                     fabrique la story, avec reglages.json s'il existe
"""
import argparse
import base64
import json
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from extraire import heure_locale

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

VERSION = "1.0.1"
ICI = Path(__file__).resolve().parent
COURS_EUR = 0.92584           # 1 $ en euros, cours BCE du 04/12/2026
DATE_COURS = "4 décembre 2026"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]
MOIS_COURT = ["Janv.", "Févr.", "Mars", "Avril", "Mai", "Juin", "Juil.", "Août", "Sept.", "Oct.", "Nov.", "Déc."]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
NOMBRES = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix"]
HORS_CLASSEMENT = {"Divers", "Conversations claude.ai"}
LANGAGES = {".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
            ".ts": "TypeScript", ".tsx": "TypeScript", ".html": "HTML et CSS", ".css": "HTML et CSS",
            ".scss": "HTML et CSS", ".vue": "JavaScript", ".svelte": "JavaScript", ".md": "Markdown",
            ".kt": "Kotlin", ".kts": "Kotlin", ".java": "Java", ".rs": "Rust", ".go": "Go", ".rb": "Ruby",
            ".php": "PHP", ".swift": "Swift", ".c": "C et C++", ".h": "C et C++", ".cpp": "C et C++",
            ".hpp": "C et C++", ".cs": "C#", ".sh": "Shell", ".ps1": "PowerShell", ".sql": "SQL",
            ".ipynb": "Python", ".r": "R", ".dart": "Dart", ".lua": "Lua"}
CSS_POLICES = ("https://fonts.googleapis.com/css2?family=Anybody:wdth,wght@50..150,300..900"
               "&family=Instrument+Sans:wdth,wght@75..100,400..700&family=IBM+Plex+Mono:wght@400;600&display=swap")
SENSIBLE = {"une adresse mail": r"[\w.+-]+@[\w-]+\.[\w.]+", "une adresse IP": r"\b\d{1,3}(?:\.\d{1,3}){3}\b",
            "un mot de passe ou un identifiant": r"mot de passe|password|passwd|\bmdp\b|\blogin\b|\badmin\b|token|api[_ -]?key|secret",
            "un lien": r"https?://", "un numéro de téléphone": r"(?:\+\d{2}|\b0\d)(?:[ .-]?\d{2}){4}\b"}
NAVIGATEUR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def quand(iso):
    return heure_locale(datetime.fromisoformat(iso))


def date_fr(t, annee=False):
    j = "1er" if t.day == 1 else str(t.day)
    return f"{j} {MOIS[t.month - 1]}" + (f" {t.year}" if annee else "")


def heure_fr(t):
    return f"{t.hour} h {t.minute:02d}"


def de_mois(m):
    return ("d'" if MOIS[m - 1][0] in "aeiouéâ" else "de ") + MOIS[m - 1]


def en_lettres(n):
    return NOMBRES[n] if 0 <= n < len(NOMBRES) else str(n)


def signaler(quoi, texte):
    """Avertit si un texte montré tel quel dans la story contient peut-être une donnée sensible."""
    trouve = [nom for nom, motif in SENSIBLE.items() if re.search(motif, texte or "", re.I)]
    if trouve:
        print(f"Attention : {quoi} contient peut-être {', '.join(trouve)}. Montre-le à la personne "
              "et propose de le remplacer dans reglages.json.")


def lire_reglages():
    f = ICI / "reglages.json"
    r = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    r.setdefault("noms", {})
    r.setdefault("masquer_cartes", [])
    return r


def lister_projets(s):
    tot = s["totaux"]["appels"] or 1
    print(f"Projets trouvés dans {s['annee']}, par part des requêtes de Claude Code :")
    for nom, v in list(s["projets"].items())[:15]:
        if nom in HORS_CLASSEMENT:
            continue
        print(f"- {nom} : {v.get('appels', 0) / tot * 100:.1f} %, {v.get('sessions', 0)} sessions, "
              f"{v.get('lignes', 0)} lignes écrites, dossiers : {', '.join(v.get('dossiers') or []) or '?'}")
    print("Noms parlants à ranger dans reglages.json, rubrique \"noms\" (null pour sortir un projet du classement).")


def persona(d):
    """Profil de l'année : règles fixes, dans l'ordre, la première qui colle donne le titre.
    Les jauges sont de vrais pourcentages, pour que la longueur de chaque barre dise la donnée."""
    regles = [
        (d["agents"] >= 25 or d["pic"] >= 10, "Le directeur de projet",
         "Tu ouvres une session qui dirige, elle lance les autres, et toi tu tranches."),
        (d["nuit"] >= 20, "L'oiseau de nuit", "Tes meilleures idées arrivent quand tout le monde dort."),
        (d["serie"] >= 30, "Le marathonien", "Tu ne lâches rien, même le dimanche."),
        (d["mediane"] < 80, "Les ordres brefs", "Peu de mots, beaucoup d'effet."),
    ]
    titre, phrase = next(((t, p) for ok, t, p in regles if ok), ("Le curieux", "Une question, puis une autre."))
    jauges = [
        {"nom": "En équipe", "v": d["agents"], "txt": "des requêtes passent par des agents"},
        {"nom": "Constance", "v": d["constance"], "txt": "des jours de l'année avec Claude"},
        {"nom": "Nuit", "v": d["nuit"], "txt": "des messages entre 23 h et 6 h"},
    ]
    if d["ai"]:
        jauges.insert(2, {"nom": "Claude Code", "v": d["code"], "txt": "de tes messages, le reste sur claude.ai"})
    return {"titre": titre, "phrase": phrase, "jauges": jauges}


def part_en_mots(p):
    for seuil, mot in ((50, "plus de la moitié"), (42, "presque la moitié"), (36, "plus d'un tiers"),
                       (30, "un tiers"), (27, "plus d'un quart"), (22, "un quart")):
        if p >= seuil:
            return mot
    return f"{round(p)} %"


def leurres(vrai):
    """Deux mauvaises réponses plausibles, arrondies, distinctes entre elles et de la bonne."""
    pas = 10 if vrai >= 60 else 5 if vrai >= 20 else 1
    choix = []
    for f in (0.63, 0.36):
        x = max(pas, round(vrai * f / pas) * pas)
        while x == vrai or x in choix:
            x += pas
        choix.append(x)
    return choix


def polices_integrees():
    """Règles @font-face du sous-ensemble latin, en base64. None si Google Fonts est injoignable."""
    cache = ICI / "polices"
    try:
        cache.mkdir(exist_ok=True)
        css_cache = cache / "polices.css"
        if not css_cache.exists():
            req = urllib.request.Request(CSS_POLICES, headers={"User-Agent": NAVIGATEUR})
            css_cache.write_bytes(urllib.request.urlopen(req, timeout=30).read())
        css = css_cache.read_text(encoding="utf-8")
        regles = []
        for sous_ensemble, bloc in re.findall(r"/\* ([a-z-]+) \*/\s*(@font-face\s*\{.*?\})", css, re.S):
            if sous_ensemble != "latin":
                continue
            url = re.search(r"url\((https://[^)]+\.woff2)\)", bloc).group(1)
            fichier = cache / url.rsplit("/", 1)[1]
            if not fichier.exists():
                req = urllib.request.Request(url, headers={"User-Agent": NAVIGATEUR})
                fichier.write_bytes(urllib.request.urlopen(req, timeout=30).read())
            donnees = base64.b64encode(fichier.read_bytes()).decode("ascii")
            regles.append(bloc.replace(url, f"data:font/woff2;base64,{donnees}"))
        return "\n".join(regles) if len(regles) >= 3 else None
    except Exception as e:  # hors ligne : la page garde les liens vers Google Fonts
        print(f"Polices non intégrées ({e}), la page les chargera depuis Google Fonts.")
        return None


def principal(args):
    s = json.loads((ICI / "data" / "stats.json").read_text(encoding="utf-8"))
    if args.lister_projets:
        return lister_projets(s)
    reglages = lire_reglages()
    annee = s["annee"]
    tot = s["totaux"]
    j = s["jours"]
    t = s["temps"]
    if not tot["appels"]:
        raise SystemExit("Aucune session de Claude Code dans l'année : la story a besoin de Claude Code.")

    # Chantiers : requêtes de Claude Code par projet, sous les noms choisis dans reglages.json
    groupes = defaultdict(Counter)
    for nom, v in s["projets"].items():
        g = reglages["noms"].get(nom, nom)
        if g is None or g in HORS_CLASSEMENT:
            continue
        for k in ("appels", "cout", "lignes"):
            groupes[g][k] += v.get(k, 0)
    escales = sorted(({"nom": g, "part": v["appels"] / tot["appels"] * 100, "lignes": v["lignes"]}
                      for g, v in groupes.items() if v["appels"]), key=lambda x: -x["part"])
    # sous 4 % des requêtes, la bulle serait trop petite pour son nom : hors classement
    escales = [e for e in escales if e["part"] >= 4][:5]

    # Modèles et addition
    modeles = s["modeles"]
    modele_1 = max(modeles.items(), key=lambda kv: kv[1]["appels"])
    # Session la plus chère, hors projets sortis du classement : son titre ne doit pas les trahir
    chere = next((c for c in s["sessions_cheres"] if reglages["noms"].get(c.get("projet"), c.get("projet")) is not None), None)
    if chere and not reglages.get("session_chere"):
        signaler("le titre de la session la plus chère", chere.get("titre"))
    if not reglages.get("premier_message"):
        signaler("le premier message de l'année", s["premier_prompt"]["texte"])

    # Horloge : messages par heure, et l'autre moitié de la journée pour le second pic
    ph = [j["par_heure_prompts"][str(h)] for h in range(24)]
    nuit = round(sum(ph[h] for h in (23, 0, 1, 2, 3, 4, 5)) / sum(ph) * 100)
    sem = [j["par_semaine_prompts"][str(d)] for d in range(7)]
    jour_fav = max(range(7), key=lambda d: sem[d])
    heure_pic = max(range(24), key=lambda h: ph[h])
    pic_du_soir = heure_pic >= 17 or heure_pic <= 2
    autre_moitie = list(range(6, 17)) if pic_du_soir else list(range(17, 24)) + [0, 1, 2]
    second_pic = max(autre_moitie, key=lambda h: ph[h])

    # Mots
    ex = s["divers"]["expressions"]
    debuts = dict(s["debuts"])
    mots = [{"mot": "ok", "n": ex["ok"]}, {"mot": "stp", "n": ex["stp / s'il te plaît"]},
            {"mot": "je veux", "n": debuts.get("je veux", 0)},
            {"mot": "est-ce que", "n": debuts.get("est-ce que", 0) + debuts.get("est ce", 0)},
            {"mot": "tu peux", "n": debuts.get("tu peux", 0) + debuts.get("tu peut", 0)},
            {"mot": "pourquoi", "n": ex["pourquoi"]}, {"mot": "merci", "n": ex["merci"]}]
    mots.sort(key=lambda x: -x["n"])

    # Code
    lignes = sum(s["code"]["lignes"].values())
    langages = Counter()
    for e, n in s["code"]["extensions"].items():
        langages[LANGAGES.get(e, "Le reste")] += n
    langs = [{"nom": k, "lignes": v} for k, v in langages.most_common() if k != "Le reste"][:6]
    langs.append({"nom": "Le reste", "lignes": max(0, lignes - sum(x["lignes"] for x in langs))})

    premier, p_code = s["premier_prompt"], s["premier_prompt_code"]
    t_premier = quand(premier["date"])
    fin = quand(s["periode"]["dernier"])
    jours_ecoules = (fin.date() - date(annee, 1, 1)).days + 1
    jours_code = (fin.date() - quand(p_code["date"]).date()).days + 1 if p_code else 1
    jetons = tot["entree"] + tot["sortie"] + tot["lu"] + tot["ecrit"]
    cout_eur = tot["cout"] * COURS_EUR
    raison = s["divers"]["tu_as_raison"]
    mp = s.get("machines_prompts", {})
    msg_ai = mp.get("claude.ai", 0)
    pic_t = quand(t["pic_quand"]) if t["pic_quand"] else fin

    # D'où viennent les messages, pour la première carte
    machines_code = [m for m in mp if m not in ("claude.ai", "cloud")]
    ou = []
    if msg_ai:
        ou.append("sur claude.ai")
    if len(machines_code) == 1:
        ou.append("dans Claude Code")
    elif machines_code:
        ou.append(f"dans Claude Code sur {en_lettres(len(machines_code))} machines")
    if "cloud" in mp:
        ou.append("dans le cloud")
    ou_sources = ou[0] if len(ou) == 1 else ", ".join(ou[:-1]) + " et " + ou[-1]

    # Série en cours si elle finit au dernier jour actif, hier ou aujourd'hui
    serie_debut = date.fromisoformat(j["serie_debut"])
    dernier_actif = date.fromisoformat(j["dernier_jour_actif"])
    serie_en_cours = (serie_debut + timedelta(days=j["serie_max"] - 1) == dernier_actif
                      and dernier_actif >= date.today() - timedelta(days=1))

    # Courbe de l'année : messages et heures par mois
    msg_mois, min_mois = [0] * 12, [0] * 12
    for jour, n in j["par_jour_prompts"].items():
        msg_mois[int(jour[5:7]) - 1] += n
    for jour, n in j["par_jour_minutes"].items():
        min_mois[int(jour[5:7]) - 1] += n

    vrai = round(t["minutes_ensemble"] / 60)
    faux = leurres(vrai)
    d_persona = {"pic": t["pic_claudes_simultanes"], "serie": j["serie_max"], "nuit": nuit,
                 "mediane": round(s["prompts"]["mediane"]),
                 "agents": round(tot["appels_agents"] / tot["appels"] * 100),
                 "constance": round(j["actifs"] / jours_ecoules * 100),
                 "code": round((s["prompts"]["total"] - msg_ai) / s["prompts"]["total"] * 100), "ai": msg_ai > 0}
    rec_temps = j["jour_record_minutes"] or [j["jour_record"][0], 0]

    D = {
        "version": VERSION, "genere": datetime.now().strftime("%d/%m/%Y"), "annee": annee,
        "debut": date_fr(t_premier), "jusquau": date_fr(fin), "ouSources": ou_sources,
        "masquer": reglages["masquer_cartes"],
        "premier": {"texte": reglages.get("premier_message") or premier["texte"], "heure": heure_fr(t_premier),
                    "jour": JOURS[t_premier.weekday()], "deMois": de_mois(t_premier.month),
                    "ou": "sur claude.ai" if premier["machine"] == "claude.ai" else "dans Claude Code"},
        "premierCode": {"date": date_fr(quand(p_code["date"]))} if p_code and premier["machine"] == "claude.ai" else None,
        "messages": s["prompts"]["total"], "messagesAi": msg_ai, "messagesCode": s["prompts"]["total"] - msg_ai,
        "heures": {"ensemble": vrai, "toi": round(t["minutes_toi"] / 60), "claude": round(t["minutes_claude_total"] / 60)},
        "jours": {"actifs": j["actifs"], "ecoules": jours_ecoules, "serie": j["serie_max"],
                  "serieDebut": date_fr(serie_debut), "serieEnCours": serie_en_cours,
                  "recTemps": date_fr(date.fromisoformat(rec_temps[0])), "recTempsH": round(rec_temps[1] / 60, 1),
                  "minutes": j["par_jour_minutes"], "jetons": j["par_jour_jetons"], "messages": j["par_jour_prompts"],
                  "moisCourt": MOIS_COURT, "serieDebutIso": j["serie_debut"], "recTempsIso": rec_temps[0]},
        "horloge": {"tout": ph, "nuit": nuit, "jourFav": JOURS[jour_fav]},
        "mots": mots, "mediane": round(s["prompts"]["mediane"]), "jurons": ex["putain / merde"],
        "escales": escales, "nbChantiers": en_lettres(len(escales)),
        "partPremierMot": part_en_mots(escales[0]["part"]) if escales else "",
        "slashModel": s["commandes_slash"].get("/model", 0),
        "flotte": {"pic": t["pic_claudes_simultanes"], "picDate": date_fr(pic_t), "picHeure": heure_fr(pic_t),
                   "partAgents": round(tot["appels_agents"] / tot["appels"] * 100),
                   "workflows": s["divers"]["workflows"], "agents": sum(s["agents_types"].values())},
        "code": {"lignes": lignes, "fichiers": s["code"]["fichiers"], "commits": s["code"]["git_commits"], "langs": langs},
        "jetons": {"total": jetons, "lu": tot["lu"] / max(jetons, 1) * 100, "mots": tot["mots_claude"],
                   "romans": round(tot["mots_claude"] / 80000)},
        "addition": {"usd": tot["cout"], "eur": cout_eur, "dateCours": DATE_COURS, "parJour": cout_eur / jours_code,
                     "chere": {"titre": reglages.get("session_chere") or chere.get("titre") or "une session sans titre",
                               "eur": chere["cout"] * COURS_EUR} if chere else None},
        "manies": {"raison": raison.get("Tu as raison", 0), "question": raison.get("Bonne remarque / question", 0),
                   "bienVu": raison.get("Bien vu", 0), "interruptions": s["prompts"]["interruptions"],
                   "images": s["prompts"]["images"], "clear": s["commandes_slash"].get("/clear", 0)},
        "persona": persona(d_persona),
        "annee_mois": {"messages": msg_mois, "heures": [round(m / 60) for m in min_mois], "dernierMois": fin.month,
                       "enCours": annee == date.today().year},
        "quiz": {"vrai": vrai, "choix": [faux[0], vrai, faux[1]]},
        "heurePic": {"h": heure_pic, "n": ph[heure_pic], "second": second_pic, "secondN": ph[second_pic],
                     "secondMot": "Le matin monte" if pic_du_soir else "Le soir remonte"},
        "modele": {"nom": modele_1[0], "part": round(modele_1[1]["appels"] / tot["appels"] * 100)},
    }

    def propre(x):
        """Retire espaces insécables et caractères invisibles des textes cités."""
        if isinstance(x, str):
            return re.sub("[   ​‌‍﻿­]", " ", x).replace("’", "'")
        if isinstance(x, list):
            return [propre(v) for v in x]
        if isinstance(x, dict):
            return {k: propre(v) for k, v in x.items()}
        return x

    D = propre(D)
    page = (ICI / "gabarit.html").read_text(encoding="utf-8")
    page = page.replace("/*DONNEES*/null", json.dumps(D, ensure_ascii=False).replace("</", "<\\/"))
    page = page.replace("{{ANNEE}}", str(annee))
    polices = None if args.sans_polices else polices_integrees()
    if polices:
        liens = re.compile(r'<link rel="preconnect"[^>]*>\s*<link rel="preconnect"[^>]*>\s*<link href="https://fonts\.googleapis\.com[^>]*>')
        page = liens.sub(lambda m: f"<style>\n{polices}\n</style>", page, count=1)
    sortie = ICI / "sortie" / f"claude-wrapped-{annee}.html"
    sortie.parent.mkdir(exist_ok=True)
    sortie.write_text(page, encoding="utf-8")
    print(f"Chantiers : " + ", ".join(f"{e['nom']} ({e['part']:.0f} %)" for e in escales))
    etat = "polices intégrées" if polices else "polices chargées en ligne à l'ouverture"
    print(f"{sortie.relative_to(ICI)} écrit ({sortie.stat().st_size / 1000:.0f} Ko, {etat}), version {VERSION}")
    if s["prompts"]["total"] < 30 or vrai < 3:
        print(f"Peu de données : {s['prompts']['total']} messages et {vrai} h d'usage sur {annee}. La story marche, "
              "mais plusieurs cartes se retirent ou restent maigres. Préviens la personne, et vérifie l'année "
              "et les dossiers des autres machines.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Fabrique la story Claude Wrapped à partir de data/stats.json.")
    ap.add_argument("--lister-projets", action="store_true", help="liste les projets trouvés et s'arrête")
    ap.add_argument("--sans-polices", action="store_true", help="ne pas intégrer les polices (page plus légère, en ligne)")
    principal(ap.parse_args())
