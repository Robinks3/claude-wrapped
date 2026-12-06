# Claude Wrapped : consignes pour Claude

Tu aides quelqu'un à fabriquer son Claude Wrapped, une story de 14 cartes sur son année avec Claude, à taper comme une story Instagram. Tout tourne sur sa machine et la story est en français. Tu fais le travail de bout en bout, et tu ne lui demandes que ce que toi seul ne peux pas trouver ou décider.

## Règles

- Rien ne part sur Internet : pas d'envoi, pas de publication, pas de téléversement des données ni de la story. Le seul accès réseau du kit est le téléchargement des polices depuis Google Fonts, une fois.
- Ne jamais ajouter `data/`, `sortie/`, `polices/`, `reglages.json` ni l'export claude.ai à git. Le `.gitignore` les écarte déjà, ne le contourne pas.
- Des conversations de la personne, tu ne lis que deux textes, à l'étape 5 : son premier message de l'année et le titre de sa session la plus chère. Les scripts font tout le reste du calcul.
- La story ne reçoit que des chiffres, les noms parlants des chantiers, ces deux textes et des mots courants comptés (« merci », « stp »). Ni commandes, ni chemins, ni contenu des conversations.
- Python 3.9 ou plus récent suffit, sans aucune dépendance. Lance `python`, ou `python3` si c'est lui qui répond. Avant de lancer, tu peux relire `extraire.py` et `construire.py` : ils ne font que lire des fichiers locaux et écrire dans `data/` et `sortie/`.

## Étapes

1. Vérifie que Python répond (`python --version`, sinon `python3 --version`). S'il manque, aide à l'installer.

2. Pose ces trois questions en un seul message, en précisant qu'aucune n'est obligatoire. Les noms des projets et les textes visibles viendront plus tard, aux étapes 4 et 5.
   - Utilise-t-elle aussi claude.ai (le site ou l'appli) ? Si oui, son export enrichit la story : dans claude.ai, Paramètres, Confidentialité, « Exporter les données ». Un lien arrive par mail, il faut télécharger le .zip et te donner son chemin.
   - A-t-elle utilisé Claude Code sur d'autres ordinateurs ? Si oui, elle peut copier le dossier `.claude/projects` de chacun sur cette machine et te donner les chemins.
   - Quelle année ? Par défaut, l'année en cours.

   Si l'export claude.ai n'est pas encore arrivé, n'attends pas : fais la story sans, et dis-lui qu'il suffira de relancer l'étape 3 avec `--claude-ai`, puis l'étape 6, quand le mail sera là. Ses réglages seront gardés.

3. Lance l'extraction :
   `python extraire.py --claude-ai "<chemin du zip>" --autre-machine "Portable=<chemin>"`
   Les deux options sont facultatives et se répètent si besoin (plusieurs zip, plusieurs machines). `--annee 2025` pour une autre année. Le script affiche sa progression, de quelques secondes à quelques minutes selon l'historique : ne l'interromps pas.

4. Lance `python construire.py --lister-projets`. Il liste les projets devinés d'après les dossiers où Claude a travaillé, avec leur part des requêtes.
   - Traite ceux qui font au moins 4 % : les plus petits sortent seuls du classement. Pour chacun, jette un œil à son dossier (README, noms des fichiers) et propose un nom parlant pour quelqu'un qui ne connaît pas le projet : « Appli de recettes » plutôt que « recipe-app-v2 ». Si le dossier n'existe plus, décide d'après son nom.
   - Regroupe sous le même nom les projets d'un même sujet.
   - Un dossier de notes ou de configuration se nomme « Notes » ou « Réglages », ou sort du classement.
   - Demande à la personne lesquels sont professionnels ou confidentiels (employeur, clients, école) et doivent disparaître : ne le devine pas d'après le nom du dossier. Ceux-là prennent la valeur `null`, ce qui retire aussi leurs sessions de la carte du prix.
   - Montre-lui la liste, ajuste avec elle, puis écris `reglages.json` sur le modèle de `reglages.exemple.json` (sa clé `_aide` explique chaque réglage).

5. Montre-lui les deux textes qui apparaîtront tels quels : son premier message de l'année (`premier_prompt.texte` dans `data/stats.json`) et le titre de sa session la plus chère parmi les projets gardés (`sessions_cheres`, la première dont le projet n'est pas à `null`). Relis-les d'abord : s'ils contiennent un mot de passe, une adresse, un nom de client ou autre chose de privé, conseille de les remplacer. Elle peut les garder (`null`), les remplacer (`premier_message`, `session_chere` dans `reglages.json`) ou retirer la carte (`masquer_cartes`).

6. Lance `python construire.py`. Il écrit `sortie/claude-wrapped-<année>.html`, un seul fichier qui marche hors ligne, et avertit s'il repère une donnée sensible dans les textes affichés. Ouvre le fichier dans le navigateur (`start` sous Windows, `open` sous macOS, `xdg-open` sous Linux). Si rien ne s'ouvre, ou si la personne travaille sur une machine distante, donne-lui le chemin complet du fichier pour qu'elle l'ouvre ou le récupère. Le pied de chaque carte porte la version du kit et la date de fabrication.

7. Explique-lui comment s'en servir : toucher à droite pour avancer, à gauche pour revenir, appui long pour mettre en pause, bouton « Son » pour la musique. Le fichier s'envoie tel quel (WhatsApp, mail, AirDrop) et s'ouvre dans n'importe quel navigateur, téléphone compris. Pour une story Instagram, une capture d'écran de chaque carte sur le téléphone fait l'affaire.

## Identifiants des cartes, pour `masquer_cartes`

`ouv` (ouverture), `premier` (premier message), `quiz` (heures), `msg` (messages), `serie` (jours d'affilée), `heure` (heure de pointe), `courbe` (mois), `top` (chantiers), `flotte` (Claude en parallèle), `prod` (lignes de code), `addition` (prix au tarif de l'API), `ticket` (mots), `profil`, `recap`.

Certaines cartes se retirent seules quand les données manquent : la courbe sous trois mois d'usage, la flotte sans sessions en parallèle, les chantiers sans projet au-dessus de 4 % des requêtes, le quiz sous trois heures d'usage.

## Si ça coince

- « Aucun message trouvé » : vérifie que `~/.claude/projects` existe (ou le dossier pointé par la variable `CLAUDE_CONFIG_DIR`) et que l'année est la bonne.
- L'export claude.ai peut arriver en plusieurs archives : passe-les toutes, en répétant `--claude-ai`.
- Pas d'Internet pour les polices : `python construire.py --sans-polices` (la page les chargera en ligne à l'ouverture).
- « Peu de données » à la fin de `construire.py` : moins de 30 messages ou moins de 3 heures sur l'année. La story reste juste mais maigre. Vérifie l'année choisie et pense aux autres machines et à l'export claude.ai avant de la livrer.
- Un chiffre semble faux : les heures comptent les minutes où la personne ou Claude étaient actifs, les pauses de moins de 15 minutes comprises. Le prix est calculé au tarif public de l'API, ce n'est pas ce qu'elle a payé avec un abonnement.
