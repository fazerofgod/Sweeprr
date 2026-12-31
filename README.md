<p align="center"><img src="docs/logo.png" width="128" alt="Sweeprr"></p>

<h1 align="center">Sweeprr</h1>

<p align="center"><img src="docs/ecrans-tri.png" alt="Sweeprr sur un téléphone : la pile de cartes, la vue liste, le dos d'une carte avec la réduction, la Revue"></p>

Fais le ménage dans ta médiathèque Plex depuis ton téléphone, en faisant glisser des cartes :
**à gauche on supprime, à droite on garde, en haut ou en bas on ouvre la liste**. Le bouton **Réduire** allège un fichier (ré-encodage matériel sur le NAS).
Ce que tu supprimes part dans une quarantaine restaurable, jamais directement à la poubelle.

[Installation](#installation) · [Prérequis](#prérequis-et-versions-minimales) · [Schéma](#comment-tout-communique) · [Mise à jour](#mettre-à-jour-vérifier-sentraîner) · [Sécurité](#sécurité) · [Développement](#développement)

<p align="center"><img src="docs/ecrans-fonctions.png" alt="Le choix des doublons à supprimer, la pile des sagas, le menu, les réglages des conversions"></p>

## Installation

Sweeprr s'installe assez facilement : tu lances **[`Installer_Sweeprr.command`](Installer_Sweeprr.command)** depuis ton Mac, tu réponds à quelques questions, et il s'occupe du NAS.

**Le plus simple** : colle cette ligne dans l'application **Terminal** du Mac. Elle télécharge Sweeprr dans ton dossier personnel et ouvre l'installateur.

```sh
mkdir -p ~/Sweeprr && curl -fsSL https://github.com/fazerofgod/Sweeprr/archive/refs/heads/main.tar.gz | tar -xz --strip-components 1 -C ~/Sweeprr && open ~/Sweeprr/Installer_Sweeprr.command
```

**Sans Terminal** : bouton vert **Code** → **Download ZIP**, ouvre le ZIP, puis double-clique sur `Installer_Sweeprr.command`. Si macOS le bloque : **Réglages Système** → **Confidentialité et sécurité** → **Ouvrir quand même**.

| L'installateur s'en charge | Il te reste à faire |
|---|---|
| Trouver le NAS et vérifier qu'il est compatible | Activer SSH dans DSM (il t'ouvre la page) |
| Installer Container Manager s'il manque | Taper ton compte et ton mot de passe DSM, jamais enregistré |
| Choisir le dossier et le port, régler la puce vidéo | Te connecter à Plex dans Sweeprr |
| Installer ou démarrer Plex s'il n'est pas sur le NAS | Choisir tes dossiers dans Plex, s'il est neuf |
| Si tu veux : installer et relier Sonarr, Radarr, Prowlarr, qBittorrent et Kometa | Ajouter tes sources dans Prowlarr, obtenir une clé TMDb gratuite pour Kometa |

Compte quelques minutes si l'image prête à l'emploi se télécharge, 10 à 25 minutes si le NAS doit la construire. Relancer l'installateur met à jour l'installation existante, sans perdre tes choix.

> L'installation automatique de Plex, Sonarr, Radarr, Prowlarr, qBittorrent et Kometa est récente : elle a été vérifiée sur un NAS simulé, pas encore sur un NAS vierge. Elle n'ajoute que ce qui manque et ne modifie aucun réglage existant.

Tout est détaillé, questions et dépannage compris, dans le **[tutoriel pas à pas](docs/INSTALLATION.md)**. Sans Mac : [installation manuelle](docs/INSTALLATION.md#13-installation-manuelle-sans-mac).

## Prérequis et versions minimales

| Élément | Minimum | À savoir |
|---|---|---|
| **NAS** | Synology, processeur Intel ou AMD 64 bits | Pas de processeur ARM (DS223, DS124…). 3 Go libres. |
| **DSM** | 7.2 | Pour Container Manager, installé au besoin. |
| **Compte DSM** | Administrateur | SSH activé pendant l'installation et les mises à jour. |
| **Mac** (pour installer) | macOS 12 Monterey | Testé sur macOS 27. Rien à y installer. |
| **Téléphone** | iOS 16.4, ou Chrome 111 | Sur ordinateur : Safari 16.4, Chrome 111 ou Firefox 128. |
| **Plex** | Compte gratuit | Bibliothèques Films et Séries déjà remplies. |
| **Réduire** (facultatif) | Puce vidéo Intel qui encode en HEVC | Par ex. DS218+, DS918+, DS920+. Sinon le bouton est grisé, le reste marche. |
| **Trouver plus léger** (facultatif) | Sonarr 4 (saisons), Radarr (films) | Avec une source de recherche et un logiciel de téléchargement. |
| **Sagas** (facultatif) | Kometa et une clé TMDb gratuite | |
| **Hors de chez toi** (facultatif) | Tailscale | Gratuit pour un usage personnel. |

## Comment tout communique

**Au quotidien**

```mermaid
flowchart TB
  tel["Téléphone<br/>navigateur"] <-->|"réseau local ou Tailscale"| sweeprr
  sweeprr["<b>Sweeprr</b><br/>port 8484"] -->|"connexion du compte"| plextv["plex.tv<br/>Internet"]
  sweeprr <-->|"lecture, rescan"| plex["Plex<br/>port 32400"]
  sweeprr <--> base[("Base SQLite<br/>choix, réglages, clés")]
  sweeprr -->|"réduire"| gpu["Puce vidéo Intel<br/>ré-encodage HEVC"]
  sweeprr -->|"supprimer, restaurer"| medias
  plex -->|"lit"| medias[("Films et séries<br/>+ .quarantine")]
  gpu -->|"fichier allégé"| medias
```

**Avec les applications facultatives**

```mermaid
flowchart TB
  sweeprr["<b>Sweeprr</b>"] -->|"trouver plus léger"| sonarr["Sonarr"]
  sweeprr -->|"trouver plus léger"| radarr["Radarr"]
  prowlarr["Prowlarr"] -->|"sources"| sonarr
  prowlarr -->|"sources"| radarr
  sonarr -->|"télécharge"| qbit["qBittorrent"]
  radarr -->|"télécharge"| qbit
  sonarr -->|"remplace la saison"| medias[("Films et séries")]
  radarr -->|"remplace le film"| medias
  tmdb["TMDb<br/>Internet"] -->|"sagas"| kometa["Kometa"]
  kometa -->|"collections « Saga »"| plex["Plex"]
  plex -->|"pile Sagas"| sweeprr
```

**À l'installation et aux mises à jour**

```mermaid
flowchart LR
  github["GitHub"] -->|"code"| mac["Mac<br/>Installer_Sweeprr"]
  mac -->|"SSH"| nas["NAS<br/>Container Manager"]
  github -->|"image Docker"| nas
```

- **Ton téléphone ne parle qu'à Sweeprr.** Sweeprr parle à Plex, Sonarr et Radarr à sa place : les clés restent sur le NAS.
- **Supprimer** déplace le fichier dans `.quarantine`, sur le même disque. **Réduire** passe par la puce vidéo, puis met l'original en quarantaine.
- **Sans les applications facultatives**, seules « Trouver plus léger » (Sonarr pour les saisons, Radarr pour les films) et la pile **Sagas** (Kometa) manquent.

Le fonctionnement détaillé est dans [docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md).

## Mettre à jour, vérifier, s'entraîner

Garde le dossier Sweeprr sur ton Mac, et double-clique :

| Fichier | Ce qu'il fait |
|---|---|
| [`Mettre_a_jour_Sweeprr.command`](Mettre_a_jour_Sweeprr.command) | Télécharge et installe la dernière version. Réglages, choix et quarantaine sont conservés. |
| [`Verifier_Sweeprr.command`](Verifier_Sweeprr.command) | Contrôle Plex, Sonarr, Prowlarr, qBittorrent, Radarr et Kometa, et propose de réparer ce qui manque. |
| [`Demo_Installation.command`](Demo_Installation.command) | Répète l'installation sur un NAS inventé, sans rien contacter ni modifier. |

SSH doit être activé dans DSM pour la mise à jour et la vérification. Nouveautés : [CHANGELOG.md](CHANGELOG.md) (version courante dans [`VERSION`](VERSION)).

## Sécurité

- **Pas de mot de passe dans Sweeprr** : réseau local ou Tailscale uniquement. Ne l'ouvre jamais sur Internet (ni redirection de port, ni QuickConnect).
- Les clés de Plex, de Sonarr et de Radarr sont gardées sur ton NAS (`config/sweeprr.db` ou `.env`) et ne sont jamais renvoyées au navigateur. Ne partage pas ces deux fichiers.
- Le mot de passe DSM n'est jamais enregistré.
- Sweeprr n'efface un fichier que si tu vides la quarantaine et tapes **VIDER**. Exception : « Trouver plus léger » laisse Sonarr (ou Radarr, s'il gérait déjà le film) effacer l'ancienne version, sauf si sa corbeille est activée (Sonarr : menu ☰ → Sonarr et Radarr ; Radarr : dans ses réglages).

## Développement

`_Run_Sweeprr.command` (ou `./run.sh`) lance l'app en local sur http://localhost:8000.

Backend (Python 3.12), sur http://localhost:8000 :

```sh
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
env $(grep -E '^[A-Z_]+=' .env | xargs) .venv/bin/uvicorn app.main:app --reload
.venv/bin/pytest
```

`backend/.env` (non versionné) : `PLEX_URL=…` et `PLEX_TOKEN=…`. Scan : `curl -X POST localhost:8000/api/scan`.

### Essayer sur le téléphone (Tailscale)

Un seul serveur qui sert aussi le front buildé :

```sh
cd frontend && npm run build && cd ../backend
env $(grep -E '^[A-Z_]+=' .env | xargs) SWEEPRR_DB=../config/sweeprr.db SWEEPRR_STATIC=../frontend/dist \
  SWEEPRR_VOLUMES=/Volumes/Web,/Volumes/Random \
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Ouvrir `http://<tailscale ip -4 du Mac>:8000` puis « Ajouter à l'écran d'accueil ». En dev (`npm run dev`), même chose sur le port 5173.
`SWEEPRR_VOLUMES` : dossiers dont la capacité est additionnée pour la jauge (un partage par volume NAS ; défaut `/volume1,/volume2` dans Docker).
Pas d'authentification : à garder sur le LAN / Tailscale, jamais exposé sur Internet.

Frontend (Node 22.12+), avec proxy `/api` vers le backend :

```sh
cd frontend
npm install
npm run dev
npm test
npm run build
```

### Déployer sa copie de travail sur le NAS

`scripts/deploy_nas.sh` copie le code **commité** dans le partage monté (`/Volumes/Web/Sweeprr` par défaut), puis `Mettre_a_jour_Sweeprr.command` (ou `sudo docker compose -p sweeprr up -d --build` en SSH) reconstruit. Depuis un clone git, c'est toujours ta copie qui est construite ; sinon l'image publiée à chaque tag `v*` (`.github/workflows/image.yml`) est téléchargée.
`scripts/test_nas.sh` vérifie l'installateur sur un faux NAS, sans rien installer. `scripts/nas.sh test` fait une vraie première installation à côté de la tienne (port 8485, films en lecture seule), puis la supprime.
La partie propre au NAS (volumes, puce vidéo) est dans `docker-compose.override.yml`, non versionné : voir `docker-compose.override.example.yml`.
