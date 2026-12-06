# Claude Wrapped, versions

La version figure en pied de chaque carte de la story, avec la date de fabrication.

## 1.0.0 (2026-12-06)
Première version publique, pour que chacun fabrique son Claude Wrapped en donnant le lien du dépôt à son Claude Code.
- `extraire.py` : lit les sessions de Claude Code de la machine (`~/.claude/projects`, ou `CLAUDE_CONFIG_DIR`), d'autres machines au besoin (`--autre-machine`) et l'export claude.ai en .zip ou en dossier (`--claude-ai`, conversations, salons de Claude Code dans le cloud, Claude Design). Seuls les messages tapés comptent, les sessions reprises une seule fois. Heures dans le fuseau de la machine.
- Projets devinés d'après les dossiers où Claude a lu et écrit : le dossier de lancement de la session, ou pour un dossier qui en range d'autres, le premier sous-dossier parlant. Les copies de travail (`.claude/worktrees`) rejoignent leur dépôt, les dossiers temporaires sont écartés.
- `construire.py` : noms parlants des projets, textes remplacés et cartes retirées par `reglages.json`, story en un seul fichier hors ligne dans `sortie/`, polices intégrées.
- Gabarit : 14 cartes, celles qui manquent de données se retirent seules (courbe sous trois mois, flotte sans sessions en parallèle, chantiers sous 4 %). Textes adaptés aux petites années, bulles réduites ensemble quand deux chantiers pèsent autant.
- `CLAUDE.md` : la marche à suivre pour le Claude de la personne, de l'installation au fichier à partager.
