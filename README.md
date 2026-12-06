# Claude Wrapped

Ton année avec Claude en story de 14 cartes, à taper comme une story Instagram : tes heures avec Claude, ta série de jours d'affilée, ton heure de pointe, tes grands chantiers, les lignes de code écrites, ce que ton année vaudrait au prix de l'API, ton profil et un récap final.

Tout est calculé sur ta machine, à partir de tes sessions Claude Code et, si tu le donnes, de ton export claude.ai. Rien n'est envoyé nulle part. Le résultat est un seul fichier HTML qui marche hors ligne, à ouvrir sur ton téléphone ou à envoyer à tes potes.

## Comment faire

Il te faut Claude Code. Ouvre-le dans un dossier de travail et donne-lui cette phrase :

> Fais-moi mon Claude Wrapped avec https://github.com/Robinks3/claude-wrapped

Il récupère le dépôt, lance les scripts et ne te pose que deux ou trois questions (ton export claude.ai si tu en as un, les noms à donner à tes projets). Compte dix minutes, plus le temps que l'export claude.ai arrive par mail si tu veux l'inclure : dans claude.ai, Paramètres, Confidentialité, « Exporter les données ».

## Tu es Claude ?

Récupère ce dépôt dans le dossier de travail : `git clone https://github.com/Robinks3/claude-wrapped`, ou sans git, l'archive https://github.com/Robinks3/claude-wrapped/archive/refs/heads/main.zip à décompresser. Place-toi dans le dossier obtenu, puis suis [CLAUDE.md](CLAUDE.md) de bout en bout.

## À la main

Python 3.9 ou plus récent, sans dépendance (`python3` au lieu de `python` sous macOS et Linux).

```
python extraire.py --claude-ai chemin/vers/export.zip
python construire.py --lister-projets
python construire.py
```

L'option `--claude-ai` est facultative. Les noms parlants des projets se règlent dans `reglages.json` (modèle : `reglages.exemple.json`). La story sort dans `sortie/`.

## Ce que le kit lit, et ce qui finit dans la story

`extraire.py` lit les journaux de sessions de Claude Code (`~/.claude/projects`) et l'export claude.ai, et écrit des totaux dans `data/stats.json`. La story ne reçoit que des chiffres, le décompte de quelques mots courants, les noms parlants de tes projets, ton premier message de l'année et le titre de ta session la plus chère : Claude te montre ces textes avant de fabriquer la page, et tu peux les changer ou retirer une carte. Un projet que tu sors du classement disparaît partout, sessions comprises. `data/`, `sortie/` et `reglages.json` sont exclus de git.

Les heures comptent les minutes où toi ou Claude étiez actifs, en comblant les pauses de moins d'un quart d'heure. Le prix est celui de l'API publique d'Anthropic, pas ce que tu as payé avec ton abonnement.

## Inspirations

Ce kit reprend des idées, jamais de code ni de visuel, à ces projets et produits :

- [Spotify Wrapped](https://www.spotify.com/wrapped/) : le format story, un chiffre par écran, les révélations en plusieurs temps et le récap à partager.
- [Reflect](https://www.anthropic.com/news/reflect-with-claude), la rétrospective d'Anthropic dans claude.ai : le jour et l'heure les plus actifs, la courbe d'activité.
- [tipsai/claude-wrapped-2026](https://github.com/tipsai/claude-wrapped-2026) : les fonds animés en WebGL qui se fondent d'une carte à l'autre, la musique générée dans le navigateur, le compte à rebours du top 5.
- [nateherkai/claude-wrapped](https://github.com/nateherkai/claude-wrapped) : le quiz avant de révéler les heures, le profil en jauges, le compte des « tu as raison ».
- [potakaaa/claude-wrapped](https://github.com/potakaaa/claude-wrapped) : les dégradés liquides sous un grain de film, l'heure de pointe dessinée comme un astre, l'appui long pour mettre en pause, les cartes en 1080x1920.
- [technonium/ai-wrapped](https://github.com/technonium/ai-wrapped) : le ton qui charrie un peu et le compte des gros mots.
- [LaXnZ/agents-wrapped](https://github.com/LaXnZ/agents-wrapped) : une story qui se vit aussi avec le son.
- [claudekit.app/wrapped](https://claudekit.app/wrapped) : lire l'export officiel de claude.ai sans que rien ne quitte la machine.

Polices : [Anybody](https://fonts.google.com/specimen/Anybody), [Instrument Sans](https://fonts.google.com/specimen/Instrument+Sans) et [IBM Plex Mono](https://fonts.google.com/specimen/IBM+Plex+Mono), sous licence SIL Open Font License, téléchargées depuis Google Fonts au moment de fabriquer la story.

## Licence

MIT, voir [LICENSE](LICENSE). Version et historique dans [VERSION.md](VERSION.md), la version figure aussi en pied de chaque carte.
