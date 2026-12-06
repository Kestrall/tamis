<p align="center">
  <img src="docs/banner.svg" alt="tamis : un filtre de sortie pour Claude Code" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Claude_Code-hook_PostToolUse-d97757?style=for-the-badge&logo=anthropic&logoColor=white" alt="Claude Code hook">
  <img src="https://img.shields.io/badge/python-3.8+-3776ab?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/d%C3%A9pendances-0-3fb950?style=for-the-badge" alt="0 dépendance">
  <img src="https://img.shields.io/badge/tokens-%E2%88%9249%25-39c5cf?style=for-the-badge" alt="−49 % de tokens">
  <img src="https://img.shields.io/badge/licence-MIT-8b949e?style=for-the-badge" alt="MIT">
</p>

<p align="center">
  <b>Même info, moitié moins de tokens.</b><br>
  tamis condense ce que Claude Code reçoit de ses commandes : répétitions, barres de progression,<br>
  lignes géantes, sorties interminables. Sans jamais toucher à la commande elle-même.
</p>

<p align="center">
  <a href="#-en-images">En images</a> ·
  <a href="#-comment-ça-marche">Comment ça marche</a> ·
  <a href="#-installation">Installation</a> ·
  <a href="#-commandes">Commandes</a> ·
  <a href="#%EF%B8%8F-réglages">Réglages</a>
</p>

---

## ✨ Pourquoi

Chaque `npm run build`, `pytest -v` ou `grep -rn` renvoie à Claude des centaines de lignes inutiles qui remplissent la fenêtre de contexte et brûlent du quota.

[rtk](https://github.com/rtk-ai/rtk) règle ça en **réécrivant les commandes avant** qu'elles tournent. Efficace, mais seulement pour les commandes qu'il connaît, et une commande réécrite n'est plus celle que l'auto mode a validée.

**tamis agit après** : la commande tourne telle quelle, et c'est sa sortie qui passe au tamis avant d'arriver dans le contexte. Toutes les commandes en profitent, même `ssh`, `python3` ou un script maison.

| | sans tamis | avec tamis |
|---|---|---|
| 59 sorties réelles, 30 jours | 86 976 tokens | **44 034 tokens** |
| Économie | | **≈ 42 900 tokens (−49 %)** |

## 📸 En images

Les sorties « avec tamis » ci-dessous sont produites par le vrai filtre, sans retouche ([`docs/make_screens.py`](docs/make_screens.py) les régénère).

<p align="center"><img src="docs/demo-build.svg" alt="Build : lignes répétées, progression, ligne géante" width="100%"></p>
<p align="center"><img src="docs/demo-cap.svg" alt="Plafond : l'erreur cachée au milieu est repêchée" width="100%"></p>
<p align="center"><img src="docs/demo-grep.svg" alt="grep regroupé par fichier" width="100%"></p>

Et un compteur en direct dans la status line :

<p align="center"><img src="docs/statusline.svg" alt="Compteur tamis dans la status line" width="80%"></p>

## 🧠 Comment ça marche

```mermaid
flowchart LR
    A[Claude lance<br/>une commande Bash] --> B[La commande tourne<br/>telle quelle]
    B --> C{{tamis<br/>hook PostToolUse}}
    C -->|sortie condensée| D[Contexte de Claude]
    C -->|sortie brute complète| E[(~/.cache/tamis/out)]
    C -->|compteur| F[Status line]
```

| Étape | Ce que fait tamis |
|---|---|
| 🎨 **Nettoyage** | retire les codes ANSI et ne garde que l'état final des barres de progression (`\r`) |
| ✂️ **Lignes géantes** | coupe au-delà de 300 caractères : `…[+N car.]` |
| 🔁 **Répétitions** | `ligne × 40` devient une ligne + `[répétée 39 fois de plus]` |
| 📂 **grep** | `fichier:12:texte` répété devient un en-tête de fichier suivi des lignes |
| 🧯 **Plafond** | au-delà de 8 000 caractères : tête + **lignes notables** (erreurs, warnings, tracebacks…) + queue, et le chemin du brut complet pour y revenir avec `grep` ou `sed` |
| 👀 **Anti-relecture** | un fichier inchangé déjà lu dans la session (`Read`, `cat`, `sed -n`, `head`, `tail`) n'est pas renvoyé. Redemander dans les 3 minutes force l'envoi |

Besoin de la sortie brute une fois ? Préfixer la commande par `TAMIS=0 `.

Un hook qui plante ne gêne jamais Claude : en cas d'erreur, la sortie d'origine passe telle quelle.

## 📦 Installation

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

> [!NOTE]
> `updatedToolOutput` dans `PostToolUse` demande Claude Code **2.1.337 ou plus récent**.

Pour le compteur, ajouter la sortie de `tamis status` à votre script de status line (il lit le JSON de Claude Code sur stdin) :

```bash
input=$(cat)
echo "$input" | tamis status
```

## 🛠️ Commandes

| Commande | Rôle |
|---|---|
| `tamis gain [jours]` | tokens économisés, au total et par commande |
| `tamis status [session]` | segment pour la status line |
| `tamis analyse [jours]` | parcourt les transcripts `~/.claude/projects` : quels outils coûtent le plus de contexte |
| `tamis filter [fichier]` | filtre à la main : `make 2>&1 \| tamis filter` |

```console
$ tamis gain
tamis, 30 derniers jours : 59 sorties filtrées, 86,976 → 44,034 tokens (≈ 42,942 économisés, 49.4 %)
```

## ⚙️ Réglages

| Variable | Défaut | Rôle |
|---|---|---|
| `TAMIS_W` | `300` | largeur max d'une ligne |
| `TAMIS_CAP` | `8000` | plafond de la sortie, en caractères |
| `TAMIS_HOME` | `~/.cache/tamis` | sorties brutes (300 dernières), sessions, statistiques |

## 🤝 Avec rtk

Les deux se complètent très bien : **rtk avant** (réécrit les commandes qu'il connaît : git, grep…), **tamis après** (filtre tout ce qui reste).

Au-delà d'environ 30 000 caractères, Claude Code enregistre lui-même la sortie sur disque avant que le hook ne la voie : tamis travaille donc sur tout ce qui se trouve entre 200 et 30 000 caractères.

## 📄 Licence

[MIT](LICENSE)
