# Claude Wrapped : consignes pour Claude

Tu aides quelqu'un à fabriquer son Claude Wrapped, une story de 14 cartes sur son année avec Claude, à taper comme une story Instagram. Tout tourne sur sa machine et la story est en français. Tu fais le travail de bout en bout, et tu ne lui demandes que ce que toi seul ne peux pas trouver.

## Règles

- Rien ne part sur Internet : pas d'envoi, pas de publication, pas de téléversement des données ni de la story. Le seul accès réseau du kit est le téléchargement des polices depuis Google Fonts, une fois.
- Ne jamais ajouter `data/`, `sortie/`, `polices/`, `reglages.json` ni l'export claude.ai à git. Le `.gitignore` les écarte déjà, ne le contourne pas.
- Ne lis pas les conversations de la personne au-delà de ce que demandent les étapes, les scripts font le calcul.
- Python 3.9 ou plus récent suffit, sans aucune dépendance. Avant de lancer, tu peux relire `extraire.py` et `construire.py` : ils ne font que lire des fichiers locaux et écrire dans `data/` et `sortie/`.

## Étapes

1. Vérifie que Python répond (`python --version`, sinon `python3`). S'il manque, aide à l'installer.

2. Pose en un seul message les trois questions suivantes, en expliquant que les deux premières sont facultatives.
   - Utilise-t-elle aussi claude.ai (le site ou l'appli) ? Si oui, il faut son export : dans claude.ai, Paramètres, Confidentialité, « Exporter les données ». Un lien arrive par mail, il faut télécharger le .zip et te donner son chemin. Sans export, la story ne compte que Claude Code. Si le mail n'est pas encore arrivé, propose de continuer sans et de refaire la story plus tard.
   - A-t-elle utilisé Claude Code sur d'autres ordinateurs ? Si oui, elle peut copier le dossier `.claude/projects` de chacun sur cette machine et te donner les chemins.
   - Quelle année ? Par défaut, l'année en cours.

3. Lance l'extraction, qui prend de quelques secondes à quelques minutes selon l'historique :
   `python extraire.py --claude-ai "<chemin du zip>" --autre-machine "Portable=<chemin>"`
   Les deux options sont facultatives et se répètent si besoin (plusieurs zip, plusieurs machines). `--annee 2025` pour une autre année.

4. Lance `python construire.py --lister-projets`. Pour chaque projet en tête de liste, jette un œil à son dossier (README, noms des fichiers) et propose un nom parlant pour quelqu'un qui ne connaît pas le projet : « Appli de recettes » plutôt que « recipe-app-v2 ». Regroupe sous le même nom les projets d'un même sujet. Mets `null` pour ce qui ne doit pas apparaître (projet confidentiel, essais, dossier de configuration). Montre la liste à la personne, ajuste avec elle, puis écris `reglages.json` sur le modèle de `reglages.exemple.json`.

5. Montre-lui les deux textes qui apparaîtront tels quels dans la story : son premier message de l'année (`premier_prompt.texte` dans `data/stats.json`) et le titre de sa session la plus chère (`sessions_cheres[0].titre`). Elle peut les garder, les remplacer (`premier_message` et `session_chere` dans `reglages.json`) ou retirer une carte (`masquer_cartes`).

6. Lance `python construire.py`. Il écrit `sortie/claude-wrapped-<année>.html`, un seul fichier qui marche hors ligne. Ouvre-le dans le navigateur (`start` sous Windows, `open` sous macOS, `xdg-open` sous Linux).

7. Explique-lui comment s'en servir : toucher à droite pour avancer, à gauche pour revenir, appui long pour mettre en pause, bouton « Son » pour la musique. Le fichier s'envoie tel quel (WhatsApp, mail, AirDrop) et s'ouvre dans n'importe quel navigateur, téléphone compris. Pour une story Instagram, une capture d'écran de chaque carte sur le téléphone fait l'affaire.

## Identifiants des cartes, pour `masquer_cartes`

`ouv` (ouverture), `premier` (premier message), `quiz` (heures), `msg` (messages), `serie` (jours d'affilée), `heure` (heure de pointe), `courbe` (mois), `top` (chantiers), `flotte` (Claude en parallèle), `prod` (lignes de code), `addition` (prix au tarif de l'API), `ticket` (mots), `profil`, `recap`.

Certaines cartes se retirent seules quand les données manquent : la courbe sous trois mois d'usage, la flotte sans sessions en parallèle, les chantiers sans projet au-dessus de 4 % des requêtes.

## Si ça coince

- « Aucun message trouvé » : vérifie que `~/.claude/projects` existe (ou le dossier pointé par la variable `CLAUDE_CONFIG_DIR`) et que l'année est la bonne.
- L'export claude.ai peut arriver en plusieurs archives : passe-les toutes, en répétant `--claude-ai`.
- Pas d'Internet pour les polices : `python construire.py --sans-polices` (la page les chargera en ligne à l'ouverture).
- Un chiffre semble faux : les heures comptent les minutes où la personne ou Claude étaient actifs, les pauses de moins de 15 minutes comprises. Le prix est calculé au tarif public de l'API, ce n'est pas ce qu'elle a payé avec un abonnement.
