# Comment fonctionne Sweeprr

Sweeprr t'aide à faire le ménage dans ta médiathèque Plex, depuis ton téléphone, en faisant glisser des cartes comme sur une app de rencontre : **à gauche on supprime, à droite on garde, en haut ou en bas on ouvre la liste**. Le bouton **Réduire** allège un fichier.
Rien n'est effacé : tout ce que tu supprimes ou remplaces part dans une quarantaine restaurable.

---

## 1. Le parcours

```
 Plex ──scan──▶ cartes ──swipe──▶ choix (brouillon) ──Revue + confirmer──▶ actions sur le NAS
                                                                   ├─ Supprimer → .quarantine
                                                                   └─ Réduire   → ré-encodage → original en .quarantine
```

1. **Scan** : Sweeprr lit ta médiathèque dans Plex : un film = une carte, une série = une carte **par saison** (jamais par épisode).
2. **Tri** : tu fais défiler les cartes. Chaque geste enregistre un **choix**, mais **ne touche à aucun fichier**.
3. **Revue** : le bouton *Revue* liste tes choix en attente, avec la place qu'ils libèrent. Tu peux en retirer.
4. **Appliquer** (deux appuis pour confirmer) : les suppressions partent en quarantaine, les réductions entrent dans la file d'encodage du NAS.
5. **Quarantaine** : tant que tu ne la vides pas, tout se restaure d'un appui dans la Revue.

---

## 2. L'écran principal

### La jauge
En haut : l'espace occupé sur tes volumes, l'espace **projeté** après tes choix, ce qui est **libéré** (suppressions, en vert) et **estimé** (réductions, en orange).

### Les onglets
**Tous**, **Films**, **Sagas**, **Séries**, **Doublons**. Chaque onglet indique combien de cartes il reste à trier.

### L'ordre des cartes
Pour aller droit à ce qui rapporte : d'abord **jamais vu**, puis **les plus lourds**, puis **les moins bien notés**.
Menu ☰ → **Tri et gestes** : un autre ordre (poids, note), et **Ignorer les petits fichiers** (> 1 Go ou > 5 Go) pour ne voir que ce qui rapporte.
L'onglet **Sagas** regroupe les films d'une même saga, du premier au dernier sorti, pour trier une saga d'un coup.

### La carte
- **Face avant** : l'affiche (version d'origine, sans les bandeaux ajoutés par Kometa), le **poids**, la langue (VF, VOSTFR…) et la note. Une série porte aussi une étiquette : « Saison 5 · 12 épisodes ».
- **Un tap sur l'affiche** fait apparaître les boutons ; un autre tap les cache.
- **Le dos** (bouton ⓘ, ou *Réduire*) : année, studio, note, poids, dernier visionnage, résolution, codec, langues et sous-titres, **chemin des fichiers** (`Films/xxx.mkv`), le bouton **Dédoublonner le fichier** quand le film existe en plusieurs exemplaires, la saga, la bande-annonce, des liens SensCritique et Letterboxd, et le panneau **Réduire la taille**.

### Gestes et boutons

| Geste | Bouton | Clavier | Effet |
|---|---|---|---|
| Glisser à gauche | Supprimer | ← | Choix « supprimer » |
| Glisser à droite | Garder | → | Choix « garder » (la carte ne revient plus) |
| Glisser en haut ou en bas | — | ↓ | Ouvre la vue liste (**Échap** revient à l'affiche) |
| Au dos de la carte, glisser vers le bas | — | ↓ | Revient à la vue liste. Si le contenu a défilé, le glissement le remonte d'abord. Glisser à gauche ou à droite n'y fait rien |
| Dans le menu ☰, glisser vers la droite | — | Échap | Ferme le menu (toucher à côté aussi) |
| — | Réduire | — | Ouvre le dos pour choisir le niveau, puis choix « réduire » |
| — | Passer | ↑ | Rien n'est enregistré : la carte retourne au fond de la pile |
| — | Annuler | Z | Annule le dernier choix |

Le bouton **Passer** est le seul visible au repos, en grand ; après un tap sur l'affiche, il rejoint la rangée des autres boutons. Un glissement peut commencer sur un bouton : seul un tap sans bouger le déclenche.

### La vue liste
Chaque film y est un bandeau : image, titre, poids et mention **Doublon**. La liste s'ouvre sur le film en cours et charge la suite en défilant.

- **Tap** sur un bloc : il redevient l'affiche. **ⓘ** : la même chose, côté détails.
- **Glisser un bloc** à gauche ou à droite : supprimer ou garder, comme sur l'affiche. Désactivable (menu ☰ → Tri et gestes → **Glisser dans la liste**).
- **Rechercher** : en haut de la liste, tire un peu vers le bas. Le champ apparaît au-dessus du premier bloc ; repousse la liste pour le ranger. La recherche porte sur toute la pile.

### Les épisodes d'une saison
Une saison s'ouvre comme un sous-dossier : chaque épisode y est une carte, à garder, supprimer, dédoublonner, réduire ou remplacer par une version plus légère. Les épisodes ne sont lus dans Plex qu'à l'ouverture, et n'apparaissent ni dans les piles ni dans les compteurs.

- **Revenir à la saison** : chevron en haut à gauche, Échap, ou un grand tirage vers le bas en haut de la liste (« Relâche pour revenir à la saison »). Un petit tirage montre la recherche.
- **Le choix d'un épisode l'emporte sur celui de la saison.** Supprimer ou réduire la saison laisse de côté tout épisode qui a son propre choix (« Garder » compris), qui est en quarantaine ou en cours de remplacement. La Revue ne compte que les fichiers encore concernés.
- **Deux épisodes dans un même fichier** (S01E03-E04) ne font qu'une carte : supprimer l'un supprimerait l'autre.
- **Saison déjà traitée** (en quarantaine, en conversion, réduite ou en remplacement) : ses épisodes ne peuvent plus être choisis tant qu'elle n'est pas restaurée ou terminée. Dans l'autre sens, une saison dont un épisode est à supprimer ou à réduire ne peut pas être remplacée.
- **Fichiers renommés** : la saison refuse d'agir tant que tu n'as pas rouvert la liste de ses épisodes, pour que les choix retrouvent leurs fichiers.
- **Limite** : les trackers proposent peu de releases à l'épisode. S'il n'y en a pas, cherche plutôt sur la saison entière. Une release qui contient aussi l'épisode voisin n'est pas téléchargeable.

**Mode gaucher** (menu ☰ → Tri et gestes) : tout est inversé, glisser à **droite** supprime et à **gauche** garde ; les boutons Supprimer et Garder changent de côté.

---

## 3. Supprimer = mettre en quarantaine

Quand tu confirmes une suppression dans la Revue :
- chaque fichier du film (ou de la saison) est **déplacé** dans un dossier `.quarantine` **du même dossier partagé**, en gardant son chemin :
  `/volume2/Films/Alien (1979)/Alien.mkv` → `/volume2/Films/.quarantine/Alien (1979)/Alien.mkv` ;
- les **fichiers compagnons** partent avec lui (sous-titres `.srt`, `.nfo`…). Une autre **version vidéo** du même film reste en place ;
- c'est un simple renommage sur le même disque : **instantané**, aucune copie ;
- c'est **tout ou rien** : si un fichier ne peut pas bouger, ceux déjà déplacés reviennent à leur place, et la Revue affiche l'erreur ;
- chaque déplacement est noté dans un **journal**, ce qui permet de **restaurer** exactement ;
- Plex est prévenu et rescanne le dossier concerné.

Garde-fous : Sweeprr refuse de toucher un fichier hors de tes volumes, à la racine d'un volume, déjà en quarantaine, ou de remplacer un fichier existant.
Le dossier `.quarantine` commence par un point : Plex et l'indexation de DSM l'ignorent.

**La place n'est libérée que quand tu vides la quarantaine** : menu ☰ → **Vider la quarantaine**. Sweeprr affiche ce qui sera effacé (poids, éléments supprimés, originaux de films réduits) et demande de taper **VIDER**. C'est le seul endroit où Sweeprr efface un fichier, et c'est **définitif** : la corbeille Synology (`#recycle`) n'est pas utilisée. Seuls les éléments terminés (supprimés ou réduits) sont concernés ; une réduction en cours ou en erreur n'est jamais touchée. Après coup, « Restaurer l'original » disparaît pour les films réduits.

---

## 4. Réduire = ré-encoder sur le NAS

### Le principe
Le film est ré-encodé en **HEVC (H.265)** par la **puce vidéo Intel** du NAS (encodage matériel, VAAPI). C'est environ **1 à 1,5 fois plus rapide que la lecture** : un film de 2 h prend 1 h 20 à 2 h. Un seul fichier à la fois.

### Le réglage
Au dos de la carte, un curseur **Moins / Plus** autour d'un réglage **idéal** calculé pour chaque fichier :

| Niveau | Débit vidéo | Qualité |
|---|---|---|
| Très léger | × 0,6 | perte visible |
| Léger | × 0,8 | légère perte |
| **Idéal** | × 1 | aucune différence visible sur une TV |
| Haute qualité | × 1,25 | |
| Qualité max | × 1,6 | |

Le réglage idéal = **le plus petit** de ces deux débits :
- un plafond par résolution (1080p : 4 500 kb/s, 720p : 2 500 kb/s, en dessous : 1 200 kb/s) ;
- une part du débit actuel (H.264 : 80 %, MPEG-4/Xvid : 70 %, MPEG-2 : 60 %, HEVC : 100 %).

Ces chiffres viennent de **mesures réelles** sur un DS918+ (indice de qualité SSIM : 0,975 à 80 % du débit d'un H.264, contre 0,967 à 60 %). L'encodeur matériel compresse moins bien qu'un encodeur logiciel, d'où des gains plus modestes sur des fichiers déjà compressés, et de gros gains sur les fichiers très lourds.
Si le gain est inférieur à 10 %, Sweeprr ne propose pas la réduction (« Déjà bien optimisé »).
Les **4K** ne sont pas proposées : la sortie est en 8 bits, le HDR serait perdu.

### Selon la puce Intel du NAS
Au démarrage, Sweeprr fait un **essai d'encodage d'une seconde** avec chacun des deux pilotes Intel (`iHD` pour les puces récentes, `i965` pour les anciennes) et garde le premier qui fonctionne. Si aucun ne marche (pas de puce vidéo, ou puce sans encodeur HEVC comme les Braswell), le ré-encodage est **désactivé proprement** : « Réduire » est grisé, et le reste de Sweeprr fonctionne normalement.

Les sources **10 bits** (HEVC 10 bits en 1080p) sont converties en 8 bits directement sur la puce avant l'encodage : la plupart des puces Intel des NAS n'encodent pas en 10 bits. Les formats que la puce ne sait pas décoder (Xvid, DivX…) sont décodés par le processeur, puis encodés par la puce.

### L'audio et les sous-titres
- Pistes audio légères (AAC, AC3, E-AC3, MP3, Opus) : **copiées telles quelles**.
- Pistes lourdes (DTS, TrueHD, FLAC, PCM) : converties en **AAC** (384 kb/s en 5.1, 160 kb/s en stéréo).
- Sous-titres, chapitres, polices : conservés. Le fichier final est un `.mkv`.

### La sécurité du remplacement
1. Le nouveau fichier est écrit **à côté** de l'original, sous un nom caché (`.sweeprr-tmp-…`).
2. Il est **vérifié** : même durée que l'original, et plus léger. Sinon il est jeté et l'original reste intact.
3. Seulement alors, l'original part en **quarantaine** et le nouveau prend sa place.
4. Dans la Revue, **Restaurer l'original** remet l'original et range la version réduite en quarantaine (`….reencode.mkv`).

Pour une saison, chaque épisode est remplacé dès qu'il est prêt. Si un épisode échoue, ceux déjà faits sont gardés et une nouvelle tentative ne les refait pas. Si le conteneur redémarre, l'épisode en cours reprend depuis le début.

### Quand convertir
Menu ☰ → **Quand et comment réduire**. Les réglages se cumulent, et sont gardés sur le NAS : ils valent pour tous les appareils.
- **Mettre en pause** : tout s'arrête jusqu'à ce que tu réactives.
- **Limiter à des plages horaires** : une ou plusieurs plages, les mêmes tous les jours ; une plage peut passer minuit (23:00 à 07:00). L'heure est celle du conteneur (`TZ`, Europe/Paris par défaut).
- **Pause pendant une lecture Plex** : dès qu'une vidéo est ouverte dans Plex (même en pause), pas pour la musique. Vérifié toutes les 30 s.
- **Seulement quand le NAS est au repos** : pause si le reste du NAS dépasse 25 % du processeur, reprise après 5 min de calme. La conversion elle-même ne compte pas.

Une conversion en cours est **figée** (signal `SIGSTOP`), puis reprend exactement où elle en était (`SIGCONT`). Seul un redémarrage du conteneur fait recommencer le fichier.

---

### L'autre solution : trouver une version plus légère
Au dos d'une **saison** ou d'un **film**, **Trouver plus léger** demande à Sonarr (saisons) ou à Radarr (films) les releases de C411 (10 à 60 s). Il faut leur clé API dans Sweeprr, C411 comme indexeur, et pour une saison que Sonarr connaisse tous ses fichiers. Un film que Radarr ne connaît pas encore y est ajouté, **non surveillé** et sans recherche.

**Toutes** les releases sont affichées, y compris les plus lourdes (« +X Go »), les SD et celles que Sonarr ou Radarr marquent « rejected ». Seules restent non téléchargeables celles qui ne peuvent pas remplacer la carte : un épisode seul face à une saison (ou une saison entière face à un épisode), une autre série, une autre saison, un autre épisode ou un autre film.

**Remplacer** lance le téléchargement, et la Revue montre l'avancement. L'ancienne version reste en place pendant tout ce temps.

#### Comment un choix « hors profil » passe quand même
Aucun profil de qualité n'est modifié, ni dans Sonarr ni dans Radarr.
1. **Le téléchargement** : Sweeprr envoie la release choisie (`POST /release`). Cette commande n'est **pas soumise au profil** : la release part même en SD ou rejetée.
2. **L'import** : c'est là que Sonarr et Radarr bloquent un fichier qu'ils jugent « moins bien » que l'ancien. Sweeprr lance alors la commande `ManualImport`, qui passe outre.
3. **Seuls ces motifs sont ignorés** : « Not an upgrade for existing… », « Not a Custom Format upgrade… », « Not a quality revision upgrade… ».
4. **Restent refusés** : un fichier `Sample` ou tout autre motif, une mauvaise série, saison ou un mauvais film, des épisodes manquants, un « film » de moins de la moitié du poids annoncé (bonus), et un résultat aussi lourd que l'ancien alors que la release était annoncée plus légère. Rien ne bouge et la Revue dit pourquoi.

#### Que devient l'ancienne version ?
- **Saison, ou film que Radarr gérait déjà** : Sonarr ou Radarr la remplace. Ce n'est **pas** la quarantaine de Sweeprr : elle est **effacée définitivement**, sauf si sa corbeille est activée : **menu ☰ → Sonarr et Radarr → Garder l'ancienne version**, un réglage pour chacun. Il vaut pour tout ce que l'application supprime, et la place n'est libérée qu'à la fin du délai.
- **Libérer la place tout de suite** : **menu ☰ → Vider la corbeille Sonarr et Radarr**. C'est définitif. Seuls les dossiers nommés `.corbeille-…` dans un volume média sont vidés, jamais pendant un remplacement.
- **Film que Radarr ne gérait pas** (le cas habituel) : l'ancien fichier reste en place. La carte liste les deux fichiers et l'ancien passe dans « À supprimer » : il ne part en quarantaine qu'après ta confirmation dans la Revue.
- Si Radarr gère **un autre** fichier de ce film, la recherche est refusée : il l'écraserait.

### La synchronisation Plex → Radarr et Sonarr
**Menu ☰ → Sonarr et Radarr → Synchroniser Plex et Radarr** (activée par défaut). Sweeprr ajoute à Radarr les films de Plex qu'il ne connaît pas, et à Sonarr les séries, **non surveillés** : rien n'est recherché, rien n'est téléchargé, aucun fichier n'est déplacé. Elle démarre avec Sweeprr, après chaque relecture de la médiathèque, à l'activation et à l'enregistrement d'une clé. Le menu affiche l'avancement et le temps restant. Un refus sur un média est compté et n'arrête pas les autres ; si une application ne répond pas, nouvel essai 10 minutes plus tard. Les films sans identifiant IMDb sont comptés à part. Elle ne tourne que si un volume média est visible.

Les partages qui contiennent tes films (par exemple `/volume2/Films`) sont ajoutés aux dossiers racine de Radarr : sans cela, il affiche une alerte pour chaque saga.

Radarr affiche « manquants » les films dont le fichier n'est pas dans un dossier à leur nom : sans effet, ils ne sont pas surveillés.

---

## 5. Doublons et sagas

- **Doublons** : le même film (même identifiant IMDb) ou la même saison en plusieurs exemplaires, que Plex les range dans une seule fiche ou dans plusieurs. Une pastille bleue sur l'affiche indique le nombre de fichiers.
  - **Dédoublonner le fichier** (au dos) liste les fichiers avec leur poids, leur résolution et leur durée. Coche ceux à supprimer : ils vont dans la Revue, puis en quarantaine comme les autres. Au moins un fichier est toujours gardé.
  - L'onglet **Doublons** montre une carte par film à dédoublonner. Y glisser vers « Supprimer » ouvre le choix des fichiers au lieu de supprimer tout le film ; « Garder » conserve tous les exemplaires et sort le film de la pile.
  - Ne sont pas des doublons : les bonus et bandes-annonces (moins de 60 % de la durée du film) et un film coupé en deux parties dans Plex. Plex se trompe parfois de film : vérifie le nom du fichier avant de cocher.
- **Versions multiples** : un même élément Plex avec plusieurs fichiers (« 2 versions »).
- **Sagas** : tirées des collections « … - Saga » créées par Kometa dans Plex. Les grands « univers » (Marvel…) et les listes (Tendances, Oscars…) ne comptent pas. Une saga doit avoir au moins deux films dans ta médiathèque.

---

## 6. Ce que Sweeprr fait (et ne fait pas) avec Plex

- **Connexion** : au premier lancement, « Se connecter avec Plex » utilise la connexion officielle par code (plex.tv) ; Sweeprr apparaît ensuite dans *Plex → Paramètres → Appareils autorisés*, d'où tu peux le révoquer. Le token est gardé sur le NAS (table `config`, ou `.env` en installation manuelle) et n'est jamais renvoyé au navigateur.
- Il **lit** : bibliothèques, films, saisons, fichiers, visionnages, notes, langues, collections, affiches, bandes-annonces.
- Il **demande un rescan** d'un dossier après chaque déplacement ou ré-encodage.
- Il ne modifie **rien d'autre** dans Plex (ni métadonnées, ni collections, ni historique).
- Il ne télécharge rien lui-même : « Trouver plus léger » passe par Sonarr et Radarr.

---

## 7. Sous le capot

### Architecture
Le [schéma du README](../README.md#comment-tout-communique) montre qui parle à qui. Sweeprr lui-même est un seul conteneur Docker sur le NAS :
- **Backend** : Python 3.12, FastAPI, SQLite (bibliothèque standard), httpx pour Plex, ffmpeg + pilotes Intel iHD et i965 pour l'encodage.
- **Frontend** : React 19, Vite, TypeScript, Tailwind ; servi par le backend. Gestes tactiles en *pointer events*, sans bibliothèque.
- Les médias sont montés **aux mêmes chemins que dans Plex** (`/volume1`, `/volume2`…) : aucune correspondance de chemins à configurer.
- Le conteneur tourne avec **ton compte DSM** (pas root), avec accès à la puce vidéo.

### Les données (`config/sweeprr.db`)
| Table | Contenu |
|---|---|
| `cards` | une ligne par film, saison ou épisode déjà ouvert : titre, poids, chemin, fichiers, métadonnées Plex |
| `queue` | tes choix : action (`delete`, `keep`, `compress`), réglage de réduction, état, erreur, poids final |
| `journal` | chaque fichier déplacé : origine, destination, date, date de restauration |
| `replacements` | saisons et films en cours de remplacement par Sonarr ou Radarr : release, anciens fichiers, état, erreur |
| `config` | clés API Sonarr et Radarr, compte Plex lié (adresse + token), synchronisation activée ou non, identifiant de l'installation |

États d'un choix : `pending` (brouillon) → `quarantined` pour une suppression ; `pending` → `queued` → `encoding` → `encoded` pour une réduction ; `error` si quelque chose a échoué (rien n'a été perdu).

### L'API
| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/api/cards?library=all\|films\|series\|sagas\|duplicates` | cartes à trier, dans l'ordre de tri |
| POST | `/api/scan` | relire la médiathèque Plex |
| GET | `/api/stats` | nombre de cartes, sagas, doublons, espace disque |
| POST | `/api/dedupe/{id}` | marque des exemplaires d'un film à supprimer (jamais le dernier) |
| GET | `/api/thumb/{id}` | affiche (sans bandeaux Kometa, mise en cache) |
| GET | `/api/trailer/{id}` | bande-annonce |
| GET | `/api/queue` | choix, états, progression de l'encodage |
| PUT / DELETE | `/api/queue/{id}` | enregistrer / annuler un choix |
| POST | `/api/apply` | confirmer des choix (Revue) |
| POST | `/api/restore/{id}` | restaurer depuis la quarantaine |
| GET | `/api/c411/lighter?card_id=` | releases d'une saison ou d'un film |
| POST | `/api/sonarr/replace` | lancer un remplacement (saison ou film) |
| GET | `/api/saga/{id}` | les films de la saga d'une carte, avec leur choix |
| GET | `/api/episodes/{id}` | les épisodes d'une saison, avec leur choix |
| GET, POST | `/api/recycle-bin`, `/api/recycle-bin/purge` | corbeilles de Sonarr et Radarr : poids, vidage |
| GET / PUT | `/api/settings/sync` | synchronisation Plex → Radarr et Sonarr : activation, avancement |
| GET / PUT | `/api/settings/sonarr` | corbeille de Sonarr, ou de Radarr avec `?app=radarr` |
| GET / PUT | `/api/settings/encoder` | pause et plages horaires des conversions |
| GET / POST | `/api/settings/config` | clés API : lesquelles sont connues, en enregistrer une |
| GET | `/api/quarantine` | poids et contenu de la quarantaine |
| POST | `/api/quarantine/purge` | vider la quarantaine, définitif |
| GET / POST | `/api/setup` | état et connexion de Plex |
| POST | `/api/setup/pin`, `/api/setup/pin/{id}` | connexion par plex.tv |
| GET | `/api/health` | état et version |

### Variables d'environnement
| Variable | Rôle |
|---|---|
| `PLEX_URL`, `PLEX_TOKEN` | accès à Plex |
| `SONARR_URL`, `SONARR_API_KEY` | accès à Sonarr (la clé peut aussi être saisie dans le menu ☰ → Sonarr et Radarr) |
| `RADARR_URL`, `RADARR_API_KEY` | accès à Radarr (même principe) |
| `PUID`, `PGID` | compte DSM utilisé par le conteneur |
| `SWEEPRR_VOLUMES` | volumes autorisés (déplacements, jauge) |
| `SWEEPRR_ENCODE=1` | active l'encodeur (seulement avec `/dev/dri`) |
| `SWEEPRR_PORT` | port de l'application (8484) |
| `TZ` | fuseau horaire des plages de conversion (Europe/Paris) |
| `SWEEPRR_DB`, `SWEEPRR_STATIC` | emplacement de la base et du front buildé (développement) |

### Les fichiers du projet
```
backend/app/
  adapters/plex.py   lecture de Plex, doublons, sagas, affiches propres, rescan
  adapters/sonarr.py Sonarr : recherche de versions plus légères
  adapters/radarr.py Radarr : la même chose pour les films
  sync.py            synchronisation Plex → Radarr et Sonarr
  replace.py         suivi des remplacements
  routes.py          l'API
  db.py              la base SQLite
  quarantine.py      déplacements sûrs et restauration
  encoder.py         ré-encodage matériel, vérification, remplacement
  setup.py           connexion à Plex au premier lancement
  services.py        contrôle et réglage des applications liées
  schedule.py        quand convertir : pause, plages, lecture Plex, NAS au repos
frontend/src/
  App.tsx            écran principal, pile, jauge, onglets
  Card.tsx           la carte (avant / dos)
  List.tsx           la vue liste
  Lighter.tsx        les releases plus légères
  Saga.tsx           les films d'une saga
  filter.ts          la recherche dans la liste
  Review.tsx         la Revue
  Reduce.tsx         le panneau « Réduire la taille »
  Dedupe.tsx         le choix des doublons à supprimer
  Settings.tsx       le menu ☰
  Onboarding.tsx     le premier lancement
  Install.tsx        l'ajout à l'écran d'accueil
  estimate.ts        l'estimation du poids après réduction
  useSwipe.ts        les gestes
scripts/nas.sh       installation et mise à jour sur le NAS
scripts/services.sh  recherche des applications liées, lancé sur le NAS
scripts/demo.sh      la démo de l'installation
```

### Limites connues
- Pas de mot de passe : réseau local ou Tailscale uniquement.
- Le scan est complet à chaque fois (environ 5 min pour 1 200 éléments).
- Photos et musique : pas encore pris en charge.
- 4K HDR : pas de réduction (limite de la puce vidéo).
