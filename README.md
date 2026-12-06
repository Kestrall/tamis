# tamis 🧹

Filtre de sortie pour **Claude Code**, dans l'esprit de [rtk](https://github.com/rtk-ai/rtk), mais qui agit **après** l'exécution : aucune commande n'est réécrite, donc l'auto mode valide exactement ce qui tourne.

Sur mes sessions : environ **50 % de tokens en moins** sur les sorties filtrées.

## Ce qu'il fait

Via le hook `PostToolUse` (`updatedToolOutput`, Claude Code ≥ 2.1.337) :

- **Sortie Bash condensée** : codes ANSI et barres de progression retirés, lignes de plus de 300 caractères coupées (`…[+N car.]`), lignes répétées regroupées, résultats `grep` groupés par fichier.
- **Plafond** de ~8 000 caractères : tête + lignes notables (erreurs, warnings, tracebacks…) + queue. La sortie brute complète est gardée dans `~/.cache/tamis/out/` et son chemin est indiqué.
- **Anti-relecture** : un fichier inchangé déjà lu dans la session (Read, `cat`, `sed -n`, `head`, `tail`) n'est pas renvoyé une seconde fois. Redemander la même lecture dans les 3 minutes force l'envoi.
- **Compteur** temps réel par session et par jour, pour la status line.

Sortie brute ponctuelle : préfixer la commande par `TAMIS=0 `.

## Installation

```bash
git clone https://github.com/Kestrall/tamis.git ~/Projects/tamis
ln -s ~/Projects/tamis/tamis.py ~/.local/bin/tamis
```

Puis dans `~/.claude/settings.json` :

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Read", "hooks": [{ "type": "command", "command": "tamis hook read" }] }
    ],
    "PostToolUse": [
      { "matcher": "Bash", "hooks": [{ "type": "command", "command": "tamis hook post" }] }
    ],
    "SessionStart": [
      { "matcher": "compact|clear", "hooks": [{ "type": "command", "command": "tamis hook reset" }] }
    ]
  }
}
```

Python 3 seul, aucune dépendance.

## Commandes

| Commande | Rôle |
|---|---|
| `tamis gain [jours]` | tokens économisés, par commande |
| `tamis status [session]` | segment pour la status line (lit le JSON de Claude Code sur stdin) |
| `tamis analyse [jours]` | analyse des transcripts `~/.claude/projects` : quels outils coûtent le plus |
| `tamis filter [fichier]` | filtre manuel : `commande \| tamis filter` |

## Réglages

| Variable | Défaut | |
|---|---|---|
| `TAMIS_W` | `300` | largeur max d'une ligne |
| `TAMIS_CAP` | `8000` | plafond de la sortie (caractères) |
| `TAMIS_HOME` | `~/.cache/tamis` | sorties brutes, sessions, stats |

## Avec rtk

Les deux se complètent : rtk réécrit les commandes connues avant (git, grep…), tamis filtre tout le reste après. Au-delà d'environ 30k caractères, Claude Code enregistre lui-même la sortie sur disque avant le hook.

## Licence

MIT
