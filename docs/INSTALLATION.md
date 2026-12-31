# Installer Sweeprr — tutoriel pas à pas

Tu lances **un seul fichier** depuis ton Mac. Il cherche ton NAS, vérifie tout, installe ce qui manque, et ne te demande que ce qu'il ne peut pas deviner : **l'adresse du NAS** (s'il ne la trouve pas), **ton compte** et **ton mot de passe DSM**.

- Trois gestes restent à faire à la main : activer SSH dans DSM (2 clics, l'installateur t'y emmène), taper ton mot de passe, autoriser Plex.
- À la fin de chaque étape, un encadré **✅ Vérification** te dit ce que tu dois voir. Si ce n'est pas le cas, regarde la section [Dépannage](#11-dépannage).

## Sommaire

0. [Les mots à connaître](#0-les-mots-à-connaître)
1. [Vérifier que ton NAS est compatible](#1-vérifier-que-ton-nas-est-compatible)
2. [Vérifier Plex](#2-vérifier-plex)
3. [Lancer l'installateur](#3-lancer-linstallateur)
4. [Répondre aux questions](#4-répondre-aux-questions)
5. [Laisser faire](#5-laisser-faire)
6. [Ouvrir Sweeprr sur le Mac](#6-ouvrir-sweeprr-sur-le-mac)
7. [Ouvrir Sweeprr sur le téléphone, à la maison](#7-ouvrir-sweeprr-sur-le-téléphone-à-la-maison)
8. [Ouvrir Sweeprr hors de chez toi avec Tailscale](#8-ouvrir-sweeprr-hors-de-chez-toi-avec-tailscale)
9. [Mettre Sweeprr sur l'écran d'accueil](#9-mettre-sweeprr-sur-lécran-daccueil)
10. [Premier essai prudent](#10-premier-essai-prudent)
11. [Dépannage](#11-dépannage)
12. [Mettre à jour, libérer la place, désinstaller](#12-mettre-à-jour-libérer-la-place-désinstaller)
13. [Installation manuelle (sans Mac)](#13-installation-manuelle-sans-mac)

---

## 0. Les mots à connaître

| Mot | Ce que c'est |
|---|---|
| **NAS** | Ton serveur Synology, où sont stockés tes films et séries. |
| **DSM** | Le système du NAS, celui que tu ouvres dans le navigateur pour le régler. |
| **Container Manager** | L'application Synology qui fait tourner des « conteneurs » Docker. Sweeprr est un conteneur. |
| **SSH** | Un moyen pour le Mac de donner des ordres au NAS. L'installateur s'en sert ; toi, tu n'as rien à taper. |
| **Terminal** | L'application du Mac où s'affichent les questions de l'installateur. |
| **Adresse IP** | Le « numéro de téléphone » d'un appareil sur le réseau, par ex. `192.168.1.20`. |
| **Port** | Le « numéro de poste » d'un service sur un appareil. Sweeprr répond sur le port **8484**. |
| **Tailscale** | Un réseau privé qui relie ton téléphone à ton NAS où que tu sois, sans rien ouvrir sur Internet. |

---

## 1. Vérifier que ton NAS est compatible

### Ce qu'il te faut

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

### Regarder la version et le processeur du NAS

1. Sur le Mac, ouvre ton navigateur et va sur l'adresse de ton DSM (par ex. `http://192.168.1.20:5000`). Si tu ne la connais pas, va sur **https://finds.synology.com** : la page trouve ton NAS sur le réseau.
2. Connecte-toi avec ton compte DSM.
3. Clique sur le menu principal (les 4 carrés en haut à gauche) → **Panneau de configuration** → **Centre d'infos** → onglet **Général**.
4. Regarde deux lignes :
   - **Version DSM** : il faut **DSM 7.2** ou plus récent. Sinon : Panneau de configuration → **Mise à jour et restauration** → mets à jour.
   - **Processeur** : note le nom.

| Processeur | Exemples | Résultat |
|---|---|---|
| Intel Celeron **J4025 / J4125** (Gemini Lake) | DS220+, DS224+, DS420+, DS423+, DS720+, DS920+, DS1520+ | ✔ Tout marche, y compris **Réduire**. |
| Intel Celeron **J3355 / J3455** (Apollo Lake) | DS218+, DS418play, DS718+, DS918+ | ✔ Tout marche, y compris **Réduire** (testé sur DS918+). |
| Intel Celeron **N3050 / N3150 / N3160 / N3710** (Braswell) | DS216+, DS216+II, DS416play, DS716+, DS716+II | ✔ Tout marche **sauf Réduire** : la puce ne sait pas encoder en HEVC. Sweeprr le détecte et grise le bouton. |
| Intel **Atom C** / **Xeon**, AMD **Ryzen** / **Embedded V** | DS1618+, DS1819+, DS723+, DS923+, DS1522+, DS1823xs+ | ✔ Tout marche **sauf Réduire** (pas de puce vidéo). |
| Processeur **ARM** (Realtek, Annapurna : DS223, DS223j, DS124, DS423…) | ✘ Pas pris en charge pour l'instant : l'image Sweeprr installe des pilotes vidéo Intel qui n'existent que pour Intel/AMD, la construction échouerait. |

> ✅ **Vérification** : DSM 7.2 ou plus, et un processeur Intel ou AMD.

---

## 2. Vérifier Plex

Sweeprr lit ta médiathèque dans Plex : tes films et séries doivent déjà y être ajoutés.

> ✅ **Vérification** : dans Plex, tu vois tes bibliothèques **Films** et **Séries** avec leurs affiches.
> Pas de Plex ? DSM → Centre de paquets → **Plex Media Server** → Installer, puis ajoute tes bibliothèques avant de continuer.

---

## 3. Lancer l'installateur

### Le plus simple : une ligne à coller

1. Ouvre l'application **Terminal** (⌘ Espace, tape *Terminal*, Entrée).
2. Colle cette ligne, puis **Entrée** :
   ```sh
   mkdir -p ~/Sweeprr && curl -fsSL https://github.com/fazerofgod/Sweeprr/archive/refs/heads/main.tar.gz | tar -xz --strip-components 1 -C ~/Sweeprr && open ~/Sweeprr/Installer_Sweeprr.command
   ```

Elle télécharge Sweeprr dans le dossier **Sweeprr** de ton dossier personnel et ouvre l'installateur, sans alerte de macOS. **Garde ce dossier** : il sert aux mises à jour.

### Ou sans Terminal : le ZIP

1. Sur **https://github.com/fazerofgod/Sweeprr** : bouton vert **Code** → **Download ZIP**, puis ouvre le ZIP.
2. Range le dossier où tu veux et **garde-le**, puis double-clique sur **Installer_Sweeprr.command**.
3. macOS dit qu'il « ne peut pas vérifier » le fichier ? Clique sur **Terminé** (pas sur la corbeille), puis **Réglages Système** → **Confidentialité et sécurité** → **Ouvrir quand même**.

> ✅ **Vérification** : une fenêtre Terminal affiche **« Installation de Sweeprr sur un NAS Synology »**.

---

## 4. Répondre aux questions

Tape ta réponse puis **Entrée**. Une valeur entre crochets est proposée par défaut : Entrée la garde.

| Question | Ce que tu réponds |
|---|---|
| `Adresse du NAS` | **Entrée** si l'installateur l'a trouvée. Plusieurs NAS : le numéro du bon. Rien trouvé : tape l'adresse IP, ou Entrée pour ouvrir la page Synology qui l'affiche. |
| `Compte DSM (administrateur)` | Ton identifiant DSM. |
| `Mot de passe DSM` | Demandé **une seule fois**. Rien ne s'affiche quand tu tapes : c'est normal. Il n'est jamais enregistré. |
| `Installer Plex sur ce NAS ? (O/n)` | Posée seulement si Plex n'est pas sur le NAS. **n** s'il est sur un autre appareil. |
| `Les installer et les relier entre eux ? (O/n)` | Posée seulement si **Sonarr**, **Radarr** ou **Kometa** manque. **Entrée** pour les installer, **n** pour t'en passer : ils ne servent qu'à « Trouver plus léger » et à la pile Sagas. |
| `Colle la clé ici` | Clé **TMDb**, pour Kometa. L'installateur ouvre la page : crée un compte gratuit, demande une clé, copie la « Clé d'API » de 32 caractères. **Entrée** seule pour te passer de Kometa. |
| `On y va ? (O/n)` | **Entrée**. Rien n'a été modifié sur le NAS avant ce moment. |

**Si SSH n'est pas activé**, l'installateur ouvre DSM et attend. Connecte-toi, puis Panneau de configuration → **Terminal et SNMP** → coche **Activer le service SSH** → **Appliquer**. La suite démarre toute seule. Tu pourras le décocher après l'installation, et le réactiver pour les mises à jour.

**Si le port 8484 est déjà pris**, il t'en propose un autre : garde sa proposition.

---

## 5. Laisser faire

L'installateur ajoute **Container Manager** s'il manque, copie Sweeprr, télécharge son image et le démarre. Ne ferme pas la fenêtre et ne mets pas le Mac en veille.

Si l'image ne peut pas être téléchargée, le NAS la construit lui-même : ⏳ 10 à 25 minutes, beaucoup de lignes défilent, c'est normal.

Il s'occupe aussi des applications dont Sweeprr se sert. Il **ajoute** ce qui manque et ne modifie jamais un réglage existant :

| Application | À quoi elle sert | Ce qu'il fait | Ce qui te reste |
|---|---|---|---|
| **Plex** (indispensable) | Ta médiathèque | L'installe ou le démarre, vérifie que Sweeprr peut écrire dans tes dossiers | Te connecter et choisir tes dossiers |
| **Sonarr** | « Trouver plus léger » sur les saisons | L'installe, reprend les dossiers et les séries de Plex **sans rien télécharger**, donne sa clé à Sweeprr | Créer ton compte à la première ouverture |
| **Prowlarr** | Les sources de recherche de Sonarr | L'installe et le relie | Ajouter tes sources, avec ton propre compte |
| **qBittorrent** | Les téléchargements de Sonarr | L'installe et le relie, avec un mot de passe rangé dans `qbittorrent/mot-de-passe.txt` sur le NAS | Rien |
| **Radarr** (facultatif) | « Trouver plus léger » sur les films | L'installe, le relie et donne sa clé à Sweeprr ; Sweeprr y ajoute ensuite les films de Plex, non surveillés | Créer ton compte à la première ouverture |
| **Kometa** (facultatif) | La pile **Sagas** | L'installe, crée les collections de sagas dans Plex, puis recommence chaque nuit à 5 h. Tes affiches ne changent pas | Obtenir la clé TMDb gratuite |

De nouveaux films ? Une fois Kometa passé, relis la médiathèque dans Sweeprr pour voir leurs sagas.

> ✅ **Vérification** : **« C'est prêt 🎉 »**, et Sweeprr s'ouvre dans ton navigateur. L'adresse affichée contient l'**IP du NAS** : note-la pour le téléphone.

---

## 6. Ouvrir Sweeprr sur le Mac

Dans le navigateur : **`http://<IP du NAS>:8484`**, par ex. `http://192.168.1.20:8484`.

**Premier lancement** :
1. Écran **Bienvenue dans Sweeprr** : il résume les gestes. Touche **Commencer**.
2. **Se connecter avec Plex** : un onglet plex.tv s'ouvre. Connecte-toi si besoin, puis touche **Autoriser**. Reviens sur l'onglet Sweeprr : il continue tout seul.
3. **Lecture de ta médiathèque** : ⏳ 1 à 10 minutes. Garde la page ouverte.
4. **« … films et saisons trouvés »** → **Trier ma médiathèque**.

> Plex sur un autre appareil que le NAS ? Dans **Options avancées**, remplace l'adresse par celle de ce serveur (par ex. `http://192.168.1.30:32400`).
> Tu peux changer de compte plus tard : menu **☰** → **Compte et serveur Plex**.

> ✅ **Vérification** : tu vois le logo Sweeprr en haut à gauche, la jauge de stockage, le menu **Tous ▾** (Films, Sagas, Séries…), et une affiche de film.

---

## 7. Ouvrir Sweeprr sur le téléphone, à la maison

1. Le téléphone doit être sur le **Wi-Fi de la maison** (le même réseau que le NAS).
2. Ouvre **Safari** (iPhone) ou **Chrome** (Android).
3. Tape **`http://<IP du NAS>:8484`**, en entier, avec **`http://`** et **`:8484`**.

> ✅ **Vérification** : même écran que sur le Mac.

⚠️ Les erreurs les plus fréquentes :
- oublier **`:8484`** à la fin (sans lui, tu tombes sur autre chose, ou sur rien) ;
- utiliser l'adresse **du Mac** au lieu de celle **du NAS** : Sweeprr tourne sur le NAS ;
- utiliser le port **8000** : c'est le port de développement, pas celui du NAS.

---

## 8. Ouvrir Sweeprr hors de chez toi avec Tailscale

Sweeprr n'a **pas de mot de passe** : il ne faut **jamais** l'ouvrir sur Internet (pas de redirection de port sur la box, pas de QuickConnect).
Pour y accéder hors de chez toi, utilise **Tailscale**, gratuit pour un usage personnel.

### 8.1 Créer un compte Tailscale
Sur **https://tailscale.com** → **Get started** → connecte-toi avec un compte Google, Apple ou Microsoft.

### 8.2 Installer Tailscale sur le NAS
1. DSM → **Centre de paquets** → cherche **Tailscale** → **Installer**.
2. Ouvre **Tailscale** depuis le menu principal → **Log in** → connecte-toi avec **le même compte** qu'en 8.1.
3. Une fois connecté, le NAS apparaît dans la liste avec une adresse en **`100.x.y.z`**. Note-la : c'est l'**IP Tailscale du NAS**.

### 8.3 Installer Tailscale sur le téléphone
1. App Store / Play Store → **Tailscale** → installe-la.
2. Ouvre-la → connecte-toi avec **le même compte**.
3. Autorise la configuration VPN quand le téléphone le demande.
4. L'interrupteur en haut doit être **activé** (Connected).
5. Dans la liste des appareils, tu vois ton NAS (son nom DSM) et son adresse **`100.x.y.z`**.

### 8.4 Ouvrir Sweeprr
Dans Safari/Chrome : **`http://<IP Tailscale du NAS>:8484`**, par ex. `http://100.101.102.103:8484`.

> ✅ **Vérification** : Sweeprr s'affiche, en Wi-Fi comme en 4G/5G.

⚠️ Dans l'app Tailscale, **chaque appareil a sa propre adresse `100.x`** : prends bien celle **du NAS**, pas celle de ton Mac ou de ton téléphone.

---

## 9. Mettre Sweeprr sur l'écran d'accueil

Il s'ouvrira alors en plein écran, comme une vraie application, avec son logo.

**iPhone / iPad (Safari obligatoire)**
1. Ouvre Sweeprr dans **Safari** (adresse de l'étape 7 ou 8).
2. Touche le bouton **Partager** (le carré avec une flèche vers le haut, en bas de l'écran).
3. Fais défiler et touche **Sur l'écran d'accueil**.
4. Laisse le nom **Sweeprr** → **Ajouter**.

**Android (Chrome)**
1. Ouvre Sweeprr dans **Chrome**.
2. Touche **⋮** (en haut à droite) → **Ajouter à l'écran d'accueil** (ou **Installer l'application**).
3. **Ajouter**.

> ✅ **Vérification** : l'icône orange et rose de Sweeprr est sur ton écran d'accueil ; elle ouvre Sweeprr sans barre d'adresse.
> Astuce : si tu utilises Sweeprr à la maison **et** dehors, ajoute le raccourci avec l'**adresse Tailscale** : elle marche partout tant que Tailscale est activé.

---

## 10. Premier essai prudent

Sweeprr n'efface jamais rien, mais vérifie une fois que tout se passe comme prévu :

1. **Prends en main la pile** :
   - tap sur l'affiche : les boutons apparaissent ;
   - double tap : la carte se retourne et montre les détails ;
   - glisse à **gauche** pour Supprimer, à **droite** pour Garder ;
   - glisse vers le **haut** ou le **bas** pour voir la liste, puis touche un film pour revenir à son affiche ;
   - **Passer** remet la carte à plus tard.
2. Marque **un seul** petit film à supprimer et **un seul** film à réduire (bouton **Réduire** → curseur → **Gagner X Go**).
3. Touche **Revue** (en haut à droite) → **Appliquer** → **Confirmer**.
4. **Pour la suppression** : le film passe dans *En quarantaine*. Dans File Station, active **Afficher les fichiers cachés** (⚙ en haut à droite) : le film est dans `Films/.quarantine/…`. Touche **Restaurer** dans la Revue : il revient à sa place.
5. **Pour la réduction** : la Revue affiche *Encodage sur le NAS* avec une barre de progression (environ la durée du film). Une fois *Réduit*, lance le film dans Plex pour juger la qualité.

> ✅ **Vérification** : le film restauré se relit normalement dans Plex ; le film réduit aussi, avec un poids plus faible.

---

## 11. Dépannage

### Je n'arrive pas à me connecter au site
Vérifie dans cet ordre :
1. **L'adresse est celle du NAS**, pas celle du Mac ni du téléphone (celle affichée à la fin de l'installation, ou l'étape 8.2 avec Tailscale).
2. **Le port est `:8484`** (pas 8000, pas 5000, pas 32400).
3. **`http://`** et pas `https://`.
4. **Hors de chez toi** : Tailscale est **activé** sur le téléphone (interrupteur *Connected*) et le NAS apparaît **connecté** dans l'app.
5. **Le conteneur tourne** : DSM → Container Manager → Conteneur → **sweeprr-sweeprr-1** a un rond vert. Sinon, sélectionne-le → **Action** → **Démarrer**, puis regarde l'onglet **Journal** en cas d'erreur.
6. Depuis le Mac, `http://<IP du NAS>:8484` marche-t-il ? Si oui mais pas sur le téléphone : le téléphone n'est pas sur le même réseau (Wi-Fi invité, 4G sans Tailscale).

### Messages de l'installateur
| Message | Solution |
|---|---|
| « aucun NAS trouvé automatiquement » | Le NAS est sur un autre réseau que le Mac, ou son port DSM n'est pas 5000 : tape son adresse IP. |
| « SSH ne répond pas » | Active SSH (étape 4). La page DSM ne s'ouvre pas non plus ? L'adresse est fausse. |
| « mot de passe refusé », « Connexion refusée » | Vérifie le compte et le mot de passe. Après trop d'essais, DSM bloque l'adresse du Mac : Panneau de configuration → **Sécurité** → **Protection**. |
| « n'est pas administrateur » | Panneau de configuration → **Utilisateur et groupe** → ton compte → **Groupes d'utilisateurs** → coche **administrators**. |
| « Le NAS a changé d'identité » | S'il a été réinstallé : dans Terminal, tape `ssh-keygen -R <IP du NAS>`, Entrée, puis relance. |
| « Je n'ai pas pu l'installer » (Container Manager) | DSM → **Centre de paquets** → **Container Manager** → **Installer** : l'installateur attend et reprend tout seul. |
| « Plex ne répond pas sur ce NAS » | Plex est-il démarré ? S'il est sur un autre appareil, tu indiqueras son adresse dans l'app. |
| « n'a aucune source de recherche » | Ouvre Prowlarr (`http://<IP du NAS>:9696`) → **Indexers** → **Add Indexer**. Sonarr reçoit la source tout seul. |
| « je n'ai pas son mot de passe » | qBittorrent était déjà là : relie-le dans Sonarr → **Settings** → **Download Clients**. |
| « ne voit pas ce dossier de Plex », « pas le droit d'écrire » | DSM → **Dossier partagé** → **Modifier** → **Permissions** : donne Lecture/écriture à ton compte. |
| « Copie impossible » | Dans File Station, vérifie que le dossier partagé `docker` existe et que ton compte peut y écrire. |
| La construction échoue | Vérifie qu'il reste au moins 3 Go libres, puis relance l'installateur : il reprend sans rien casser. |
| « Sweeprr ne répond pas » | Container Manager → Conteneur → sweeprr-sweeprr-1 → **Journal** : la dernière erreur explique pourquoi. |

### Dans l'application
| Symptôme | Solution |
|---|---|
| « fichier introuvable » dans la Revue | Tes fichiers ont été renommés ou déplacés depuis la dernière lecture de Plex. Dans Plex, rescanne la bibliothèque, puis lance **Mettre_a_jour_Sweeprr.command** et réponds **o** à « Relire la médiathèque ». Rien n'a été déplacé. |
| « Réduire » est grisé | Le fichier est déjà bien compressé, ou en 4K (non pris en charge), ou ton NAS n'a pas de puce vidéo capable d'encoder en HEVC (étape 1). Le Journal du conteneur indique alors « re-encoding disabled ». |
| Les affiches ne s'affichent pas | Plex est-il démarré ? Sinon reconnecte ton compte : menu ☰ → **Compte et serveur Plex**. |
| iPhone : haut de l'écran flou, bande vide en bas | L'icône a été ajoutée avant la version 0.8.0. Supprime-la et ajoute-la de nouveau (étape 9) : iOS ne relit pas ce réglage autrement. Tes choix sont gardés sur le NAS. |
| L'icône de l'écran d'accueil est l'ancienne | Supprime le raccourci et ajoute-le de nouveau (étape 9). |

---

## 12. Mettre à jour, libérer la place, désinstaller

### Répéter l'installation, sans rien installer
Double-clique **Demo_Installation.command** : les mêmes questions et les mêmes étapes que la vraie installation, sur un NAS inventé. Rien n'est contacté ni modifié ; les lignes en bleu disent ce qui serait fait. N'y tape pas ton vrai mot de passe.

### Vérifier que tout fonctionne
Double-clique **Verifier_Sweeprr.command** : il teste Plex, Sonarr, Prowlarr, qBittorrent, Radarr et Kometa, et dit ce qui manque ou ne répond pas. S'il peut réparer, il te le propose ; rien ne change sans ton accord.

### Mettre à jour
1. SSH doit être activé (étape 4).
2. Dans le dossier Sweeprr, double-clique **Mettre_a_jour_Sweeprr.command** : il télécharge la dernière version et l'installe. Tape le mot de passe DSM quand il est demandé.

Tu n'as plus le dossier, ou tu as changé de Mac ? Relance l'installateur (étape 3) : il retrouve l'installation sur le NAS et la met à jour.

Tes réglages, tes choix et ta quarantaine sont conservés. Si un ré-encodage tournait, l'épisode en cours reprend depuis le début.

### Libérer vraiment la place
Sweeprr **n'efface jamais rien** : un film supprimé, ou l'original d'un film réduit, va dans un dossier **`.quarantine`** du même dossier partagé (par ex. `Films/.quarantine/`). La place n'est libérée que quand tu le vides :
- **Depuis Sweeprr** : menu ☰ → **Vider la quarantaine**, puis tape **VIDER**. C'est définitif (pas de corbeille).
- **Ou à la main, pour trier fichier par fichier** : **File Station** → ⚙ → coche **Afficher les fichiers cachés**, ouvre `Films/.quarantine` (et `Series/.quarantine`…), supprime ce dont tu es sûr, puis vide **#recycle** si la corbeille du dossier partagé est activée.

### Désinstaller
1. DSM → Container Manager → Conteneur → **sweeprr-sweeprr-1** → **Action** → **Arrêter**, puis **Action** → **Supprimer**.
2. Container Manager → **Image** → supprime **sweeprr-sweeprr**.
3. File Station → supprime le dossier **docker/sweeprr**.
4. Tes dossiers `.quarantine` restent dans tes médias : vide-les ou restaure leur contenu à la main.

---

## 13. Installation manuelle (sans Mac)

Pour les personnes à l'aise avec SSH, depuis n'importe quel ordinateur :

1. Copie le dossier Sweeprr dans `docker/sweeprr` avec File Station.
2. Dans ce dossier, copie `.env.example` en `.env` et remplis-le : `PUID` / `PGID` (résultat de la commande `id` en SSH), et `PLEX_TOKEN` seulement si tu ne veux pas te connecter depuis l'app.
3. Copie `docker-compose.override.example.yml` en `docker-compose.override.yml` :
   - une ligne par volume qui contient des médias (`/volume1:/volume1`, `/volume2:/volume2`…) et la même liste dans `SWEEPRR_VOLUMES` ;
   - avec une puce vidéo Intel : le groupe de `/dev/dri/renderD128` (commande `stat -c %g /dev/dri/renderD128`) dans `group_add` ;
   - sans puce vidéo : supprime `SWEEPRR_ENCODE`, `devices` et `group_add`.
4. En SSH :
   ```sh
   cd /volume1/docker/sweeprr
   sudo docker compose -p sweeprr up -d --build
   ```
5. Ouvre `http://<IP du NAS>:8484` : l'app te guide pour connecter Plex et lire la médiathèque.
