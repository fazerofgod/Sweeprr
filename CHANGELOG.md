# Changelog

Versions au format [SemVer](https://semver.org/lang/fr/). La version courante est dans le fichier `VERSION` (affichée dans Réglages et renvoyée par `/api/health`).

## [0.16.0] — 2026-12-31

### Ajouté
- **Tirer pour revenir** : dans la liste des épisodes, un grand tirage vers le bas ramène à la page de la saison.
- Animation entre la saison et ses épisodes : la liste monte par-dessus la saison, et redescend au retour.

### Modifié
- Au dos d'une carte, glisser à gauche ou à droite ne supprime et ne garde plus rien.
- **Tirer pour rechercher** : dans la vue liste, la recherche se cache au-dessus du premier bloc. Tire un peu la liste pour la voir, repousse-la pour la ranger. Avant, elle n'apparaissait qu'après avoir défilé.

## [0.15.1] — 2026-12-31

### Ajouté
- Les cartes de séries portent une étiquette avec la saison et le nombre d'épisodes, sur l'affiche et dans la liste.

### Corrigé
- Une suppression partielle (saison avec des épisodes gardés, doublon d'un film) garde son vrai poids dans la Revue après une relecture de la médiathèque.

## [0.15.0] — 2026-12-31

### Ajouté
- **Épisodes d'une saison** : une saison s'ouvre comme un dossier, et chaque épisode se trie comme un film (garder, supprimer, dédoublonner, réduire, trouver plus léger avec Sonarr). Le choix fait sur un épisode l'emporte sur celui de la saison. Deux épisodes dans un même fichier ne font qu'une carte.

## [0.14.1] — 2026-12-31

### Corrigé
- **Synchronisation** : un film dont la recherche dépasse le délai est compté en échec au lieu de bloquer tous les suivants.
- **Synchronisation** : un film que Radarr enregistrait au même moment, en rafraîchissant sa saga, est réessayé à la fin au lieu d'être compté en échec.
- **Radarr** : les partages de tes films sont déclarés comme dossiers racine, ce qui supprime l'alerte « Missing root folder for movie collection ».
- **Quarantaine vidée** : une carte sans plus aucun fichier disparaît au lieu de rester à 0 Go.

## [0.14.0] — 2026-12-31

### Ajouté
- **Trouver plus léger** sur les films, avec Radarr : un film qu'il ne connaît pas y est ajouté, non surveillé. L'ancien fichier que Radarr ne gérait pas passe dans « À supprimer », à confirmer dans la Revue.
- **Synchronisation** de tous les films et séries de Plex vers Radarr et Sonarr (activée par défaut, sans rien surveiller ni télécharger), avec avancement et temps restant dans le menu.
- **Recherche dans la liste** : la barre apparaît en descendant. Et **saga navigable** : la liste de ses films, avec leur statut.
- **Corbeille** : « Vider la corbeille Sonarr et Radarr » dans le menu, et « Garder l'ancienne version » réglable aussi pour Radarr.
- **Gestes** : glisser vers le bas au dos d'une carte revient à la liste ; glisser vers la droite ferme le menu.

### Changé
- « Chercher plus léger » devient **Trouver plus léger** et affiche toutes les releases, plus lourdes et SD comprises ; seules celles qui ne peuvent pas remplacer la carte sont désactivées.
- Dos de la carte réorganisé : Saga, Trouver plus léger et Diminuer la taille du fichier forment un groupe de boutons, le format est en haut à droite.
- **ⓘ dans la liste** : le bloc s'agrandit, puis la carte se retourne.
- Menu un peu moins large : plus de place pour le fermer en touchant à côté.

### Corrigé
- Une affiche demandée au même moment par deux appareils pouvait ne pas s'afficher.

## [0.13.1] — 2026-12-30

### Corrigé
- **Garder l'ancienne version** : le dossier créé pour la corbeille de Sonarr lui est maintenant accessible en écriture ; Sonarr refusait le réglage.

## [0.13.0] — 2026-12-30

### Ajouté
- **Vue liste** : glisser l'affiche vers le haut ou le bas (ou ↓) montre les films en bandeaux. Un tap rouvre l'affiche, ⓘ ses détails, et un glissement à gauche ou à droite supprime ou garde.
- Réglage **Glisser dans la liste** (Tri et gestes) pour désactiver ce glissement sur les blocs.

### Changé
- Glisser vers le bas ne réduit plus : utilise le bouton **Réduire** ou le dos de la carte.
- **Documentation** : prérequis et versions minimales, installation résumée et schéma des échanges entre les applications dans le README.

### Retiré
- `Tester_Installation.command` : `Demo_Installation.command` suffit pour s'entraîner. Le mode reste disponible avec `scripts/nas.sh test`.

## [0.12.0] — 2026-12-30

### Ajouté
- **Applications liées** : l'installateur vérifie Plex, Sonarr, Prowlarr, qBittorrent et Radarr (présents, reliés entre eux, en état de marche), propose d'installer ceux qui manquent et les relie : dossiers de Plex, téléchargement, sources, séries déjà sur le disque, clé de Sonarr dans Sweeprr. Il ajoute ce qui manque, sans modifier un réglage existant.
- **Plex** : installé ou démarré par l'installateur s'il n'est pas sur le NAS.
- **Kometa** : installé s'il manque et réglé pour les sagas seulement (aucun badge sur les affiches), avec un premier passage tout de suite puis un chaque nuit. Demande une clé TMDb gratuite.
- **Verifier_Sweeprr.command** : refait ces contrôles à tout moment et propose de réparer.

### Changé
- **Affiche entière** : sur téléphone, l'affiche n'est plus rognée sur les côtés ; les boutons se placent dans la bande libre en dessous.

## [0.11.0] — 2026-12-30

### Ajouté
- **Chercher plus léger** : au dos d'une saison, liste les releases C411 moins lourdes que la version actuelle. « Remplacer » confie le téléchargement, le renommage et l'échange à Sonarr ; l'avancement est dans la Revue.
- **Garder l'ancienne version** : réglage de la corbeille de Sonarr (7 ou 30 jours) depuis le menu, Sonarr et Radarr.
- **Demo_Installation.command** : répétition de l'installation sur un NAS inventé, avec les vraies questions, sans rien contacter ni modifier. Se termine par la liste de ce qu'il faut préparer.
- **Doublons** : jaquette du film à côté de chaque fichier à cocher.

### Changé
- **Menu** : une liste courte par thème (Réduction, Médiathèque, Réglages, Connexions, Application), chaque groupe de réglages sur sa page, ouverture et fermeture animées, textes et boutons plus grands.
- Plus de champ « Clé API C411 » : la recherche passe par Sonarr, qui connaît déjà C411.

### Corrigé
- Les clés API saisies dans les Réglages sont maintenant enregistrées, et ne sont jamais renvoyées à l'app.
- Après une relecture, un choix « Supprimer » ne peut plus passer à l'autre exemplaire d'un film quand les deux ont le même poids.

## [0.10.1] — 2026-12-30

### Corrigé
- **Affiches manquantes** : quand l'affiche choisie dans Plex est illisible, Sweeprr en prend une autre ; s'il n'y en a aucune, le titre s'affiche à la place.
- **Fichiers renommés** : Plex leur donne une nouvelle fiche. À la relecture de la médiathèque, le choix déjà fait (garder, supprimer, réduire) suit le fichier au lieu de rester sur une fiche morte.

## [0.10.0] — 2026-12-30

### Ajouté
- **Doublons** : pastille avec le nombre de fichiers sur l'affiche, bouton « Dédoublonner le fichier » au dos (choix des fichiers à supprimer, le dernier est protégé), et pile « Doublons (XX) » dans le menu.
- **Radarr et Sonarr** : l'installateur propose de les installer s'ils manquent.
- **Tester_Installation.command** : joue une première installation complète à côté de la vraie, puis la supprime.

### Changé
- Les bonus, bandes-annonces et films coupés en deux ne sont plus pris pour des doublons.
- Relire la médiathèque oublie les fiches que Plex n'a plus (sauf celles avec un choix ou en quarantaine).
- Watchtower ne met plus Sweeprr à jour de lui-même : il pourrait couper une conversion.

### Corrigé
- « Vider la quarantaine » affiche de nouveau le poids et le contenu (route `/api/quarantine` rétablie).

## [0.9.0] — 2026-12-30

### Ajouté
- **Installation presque sans questions** : l'installateur cherche le NAS sur le réseau, guide l'activation de SSH et attend, installe Container Manager s'il manque, choisit le dossier et le port. Le mot de passe DSM est demandé une seule fois et jamais enregistré.
- **Image prête à l'emploi** (`ghcr.io/fazerofgod/sweeprr`) : le NAS la télécharge au lieu de la construire ; la construction sur place reste la solution de secours.
- **Installation existante reconnue** : relancer l'installateur, même depuis un autre Mac, met à jour au lieu de créer une seconde installation vide.
- Installation en une ligne depuis le Terminal, sans alerte de macOS.
- `scripts/test_nas.sh` : vérification de l'installateur sur un faux NAS.

### Changé
- `Mettre_a_jour_Sweeprr.command` télécharge lui-même la dernière version.
- L'installateur ne demande plus l'adresse ni le token Plex : la connexion se fait dans l'app.

## [0.8.0] — 2026-12-30

### Ajouté
- **Vider la quarantaine** depuis les Réglages : poids et contenu affichés, confirmation en tapant VIDER. Seuls les éléments terminés sont concernés ; suppression définitive (sans corbeille).
- **Conversions en pause** : ffmpeg est figé puis reprend exactement où il en était.
- **Conversions aux heures choisies** : une ou plusieurs plages par jour (01:00 – 08:00 par défaut).
- **Pause pendant une lecture Plex** et **seulement quand le NAS est au repos** (détection des creux d'activité du processeur), en option.
- Ces réglages sont partagés par tous les appareils (gardés sur le NAS) ; la raison d'une pause s'affiche dans les Réglages et la page Conversions.
- **Mode gaucher** : glisser à droite pour supprimer, à gauche pour garder, boutons inversés.
- **Ignorer les petits fichiers** (> 1 Go, > 5 Go).
- API : `/api/settings/encoder`, `/api/quarantine`, `/api/quarantine/purge`, paramètre `min_size` sur `/api/cards`, `restorable` sur `/api/queue`, `hold` sur `/api/stats`.

### Changé
- Le conteneur a un fuseau horaire (`TZ`, Europe/Paris par défaut) : paquet `tzdata` ajouté à l'image.
- L'affiche descend plus bas, et les messages ne couvrent plus le bouton Passer.

### Corrigé
- **iPhone (iOS 26 et plus)** : haut de l'écran flou et bande vide en bas. iOS fige ce réglage à l'installation : **supprimer l'icône de l'écran d'accueil et l'ajouter de nouveau**.

## [0.7.1] — 2026-12-30

### Corrigé
- **Swipe** : un glissement qui démarre sur un bouton (Passer, la rangée d'actions) déplace maintenant la carte ; un simple tap sur le bouton reste un clic. Un doigt arrêté avant de lâcher ne déclenche plus d'action par élan.

### Changé
- **Bande-annonce** : lecteur plein écran, centré, fond opaque ; en paysage la vidéo occupe tout l'écran. L'app n'est plus verrouillée en portrait.
- **Paysage** : la bannière d'installation et la jauge s'effacent sur un téléphone couché pour laisser la place à la carte ; sur une carte étroite, le poids et la langue passent au-dessus du bouton Passer, désormais bien centré.
- **Réduction** : au verso, le curseur est replié derrière « Diminuer la taille du fichier » (le bouton Réduire de l'affiche l'ouvre directement).

## [0.7.0] — 2026-12-30

### Ajouté
- **Onboarding au premier lancement** : bienvenue et rappel des gestes, **« Se connecter avec Plex »** (connexion officielle par code plex.tv, sans token à copier) ou token collé en option, adresse du serveur modifiable, première lecture de la médiathèque.
- Réglages → **Compte et serveur Plex** pour changer de compte ou d'adresse.
- API `/api/setup` (état, connexion par token, connexion par code) ; le token est stocké sur le NAS et jamais renvoyé au navigateur.

### Changé
- L'installateur ne demande plus le token Plex (facultatif) : la connexion se fait dans l'app.
- La maquette de design (`mockup_gemini/`) n'est plus dans le dépôt.

## [0.6.0] — 2026-12-30

### Ajouté
- **Bannière d'installation** dans le navigateur, avec un bouton « Installer » : invite native sur Android/Chrome, sinon guide pas à pas (iPhone : Partager → Sur l'écran d'accueil). Masquée une semaine si on la ferme, et jamais affichée dans l'app installée.
- **Menu ☰ Réglages** :
  - affichage : navigation par menu déroulant ou par onglets, jauge de stockage, boutons toujours visibles ;
  - organisation : ordre des cartes (intelligent, poids, note), niveau de réduction du glissement vers le bas ;
  - actions : confirmer avant de supprimer, alerte en fin de conversion, vibrations ;
  - relire la médiathèque Plex, installer l'app, guide, version.
- **Page Conversions** : liste des réductions prévues, en cours (avec progression en direct), terminées ou en erreur, et bouton « Annuler » pour celles qui n'ont pas commencé.
- Paramètre `sort` sur `/api/cards` (`smart`, `size`, `rating`) ; `version` dans `/api/health`.
- **NAS Intel** : détection automatique du pilote vidéo (iHD puis i965), sources 10 bits converties en 8 bits côté GPU, tableau de compatibilité dans `docs/INSTALLATION.md`.

### Changé
- Navigation par **menu déroulant** dans l'en-tête (les onglets restent disponibles dans les Réglages).
- Bouton Revue réduit à l'icône et au nombre.
- Bouton « Passer » en violet.
- Plein écran sans aucun défilement vertical, en tenant compte des zones sûres (Dynamic Island, encoche, barre d'accueil).

## [0.5.0] — 2026-12-30
- Écran Revue, quarantaine restaurable (`<partage>/.quarantine`), journal des déplacements.
- Ré-encodage matériel HEVC sur le NAS (VAAPI), avec contrôle de durée et de gain, et « Restaurer l'original ».
- Onglet Sagas (collections Plex « … - Saga »), studio sur les cartes.
- Bouton « Passer » (la carte part en fin de pile), double tap pour retourner la carte.
- Installateur NAS guidé (`Installer_Sweeprr.command`, `Mettre_a_jour_Sweeprr.command`), docs d'installation et de fonctionnement.
- Logo, icônes, capture d'écran.

## [0.4.0] — 2026-12-29
- Déploiement Synology : Docker Compose pour DSM, script de déploiement.

## [0.3.0] — 2026-12-29
- Choix persistés, réglages de compression, bandes-annonces Plex, vraie jauge de stockage.

## [0.2.0] — 2026-12-29
- Écran principal d'après la maquette, `/api/stats`.

## [0.1.0] — 2026-12-29
- Connecteur Plex, pile de cartes à swiper, ajout à l'écran d'accueil.
