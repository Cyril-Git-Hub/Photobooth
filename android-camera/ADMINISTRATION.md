# Administration mobile — contrat et fonctionnement

## Invités, groupes et listes d'événements

PC : **Administration → Événements → Invités, groupes et liste** (également dans
Réglages). Android : **Admin → Invités, groupes et liste**. Les données sont dans
la base SQLite du PC, indépendamment du format du tableur initial.

Crée ou modifie une fiche : prénom, nom, pseudo, mail facultatif, sexe/couleur de
fiche facultatif et groupes multiples. Chaque personne a un identifiant interne ;
deux personnes peuvent partager un nom ou un mail. Les groupes sont créables,
renommables et supprimables. Supprimer un groupe ne supprime ni personnes ni
participants des événements. **Supprimer la fiche** sur PC ou **Supprimer cette fiche**
sur Android demande confirmation, puis retire la personne de la base visible, de
ses groupes et de l'événement actif. Les listes des événements clos, photos,
vidéos et envois sont conservés. Une trace interne de la fiche reste nécessaire
à cet historique : il ne s'agit pas d'un effacement de toutes ses données.
Un nouvel import identique ne réactive pas une fiche supprimée ; une création
manuelle reste possible avec un nouvel identifiant.

Pour reprendre les contacts existants, **Importer un tableur** sur PC accepte
XLSX/XLS/ODS. Android importe la liste déjà configurée sur le PC. Le fichier reste
intact ; seules les lignes strictement identiques dans tous leurs champs sont
ignorées. Les mails renseignés doivent être valides. Une fiche créée manuellement
ne fusionne jamais automatiquement avec une autre. Tant que la base n'a pas été
alimentée, la liste historique reste utilisée. Le premier import ou la première
création active la base : importe la liste existante pour retrouver ses contacts.

Au démarrage d'un événement, choisis **Tous les invités de la base** ou les groupes
retenus. Une personne de plusieurs groupes apparaît une seule fois. La liste
devient propre à cet événement ; modifier ensuite les groupes n'y ajoute/retire
personne automatiquement. **Composer la liste** permet de remplacer explicitement
les participants de l'événement actif ; sans groupe sélectionné, elle sera vide.
Tu peux aussi ajouter/retirer une personne uniquement pour cet événement. Sur PC,
un groupe filtré peut être ajouté à la liste sans la remplacer.

La sélection des invités et les défis avec tirage au sort utilisent cette liste.
Sans événement actif, toute la base est proposée. Les personnes non listées
conservent le parcours existant. Une correction de fiche actualise ses coordonnées
si elle figure déjà dans l'événement actif, ainsi que les futures sélections, sans réécrire les listes closes,
les photos ni les envois déjà enregistrés.

Recherche par nom/prénom/pseudo/mail, vingt fiches par page, filtre de groupe et
participants uniquement. Sur PC, clique sur les en-têtes **Personne**, **Mail**
ou **Dans l'événement** pour trier ; un second clic inverse l'ordre. Le tri porte
sur tous les résultats, avant leur répartition en pages, et reste actif pendant
la navigation et le filtrage. Les en-têtes ont un fond clair et un texte foncé.
Le suivi automatique n'envoie pas toutes les fiches au
téléphone : elles sont consultées à la demande via l'accès propriétaire HTTPS.
Les modifications exigent l'accueil et une révision à jour. L'administration PC
ouverte bloque les écritures Android, tout en permettant la consultation. Les
éditeurs privés Android sont fermés quand l'Admin est masqué ou l'app passe en
arrière-plan. Aucun média ou événement ne peut être supprimé depuis le téléphone.

## Préparer un événement avec les thèmes existants

Sur PC : **Administration → Événements → Démarrer un nouvel événement**.
Sur Android : **Administration → Événement et suivi → Démarrer un nouvel événement**.
Donne un nom, sélectionne un thème installé sur le PC et, facultativement, un
profil de préparation. Le contenu des thèmes et les fichiers de visuels restent
administrés sur le PC. Sans profil, les réglages enregistrés sur le PC sont
conservés ; des modifications de formulaire Android non enregistrées ne sont pas
prises en compte. Les thèmes absents ou illisibles ne sont pas proposés.

Le dialogue affiche le déroulement retenu. **Vérifier**, puis **Démarrer** sur
Android (ou **Vérifier et démarrer** sur PC), présente un récapitulatif et avertit
si l’événement courant doit être clôturé. Le thème et le déroulement s'appliquent
aux prochaines prises. Le rappel caméra reste une action séparée depuis les
profils : il ne bloque pas la préparation si le téléphone caméra est absent.
Annuler ne change rien. Le démarrage exige l'accueil sans prise en cours ; un
profil, des réglages ou un événement modifiés depuis l'ouverture imposent de relire
la préparation avant de confirmer à nouveau. L'administration PC ouverte continue
de bloquer les écritures Android.

L’événement conserve son thème et une copie du profil utilisé au démarrage. Modifier
ensuite le profil ne change pas cette copie. L'onglet Événements PC affiche ces choix
pour l’événement sélectionné ; Android les affiche dans le suivi et la bibliothèque.
Consulter un ancien événement n'applique aucun réglage et ne modifie aucun média.
Les choix historiques ne figent pas les fichiers du thème et ne suivent pas les
ajustements faits pendant l’événement. Les anciens événements restent consultables,
avec choix non consignés. Aucun éditeur de thème, visuel spécifique par événement ni
nouvelle commande de suppression n'est ajouté dans ce lot.

## Récupération sur le PC après redémarrage Android

Dans **Administration → Caméra → Récupérer les médias du téléphone**, le PC
consulte les originaux terminés dont il n'a pas confirmé la réception. La connexion
caméra doit être démarrée sur Android et son adresse enregistrée sur le PC.
Les deux applications doivent utiliser cette mise à jour. Aucun appairage
administrateur mobile supplémentaire n'est nécessaire : cet accès utilise le
jeton caméra déjà enregistré, sans le communiquer à un autre programme.

Coche les prises puis **Récupérer la sélection**. Les JPEG/MP4 sont enregistrés
dans `recuperations-smartphone`, sous le dossier de l'application PC. Le dossier
s'ouvre depuis ce dialogue. La date affichée correspond à l'horloge du téléphone.
Ce sont les originaux : pas de montage, restauration de séance, rattachement
automatique à un événement ni envoi. Un fichier PC différent n'est jamais remplacé.
Une copie strictement identique permet de confirmer une réception précédemment
perdue. Les transferts s'effectuent hors interface ; l'arrêt demandé prend effet
entre deux fichiers, sans interrompre une écriture en cours.

Les prochaines prises distantes finalisées persistent après redémarrage Android.
Les prises locales de diagnostic et les anciens temporaires ne sont pas inclus.
Les prises ordinaires sont confirmées automatiquement après écriture de leurs
originaux sur le PC ; les temporaires reçus sont alors libérés quand les reprises
en cours n'en ont plus besoin. Les copies non reçues ne sont pas supprimées par
expiration. À 128 fichiers, ou si 1 Gio est déjà occupé avant la prise suivante,
les nouvelles prises sont refusées jusqu'à récupération. Un enregistrement en
cours peut dépasser ce seuil ; il n'est pas tronqué par ce quota.
Une vidéo interrompue avant sa finalisation ne devient pas un MP4 récupérable.
La consultation mobile des événements reste en lecture seule et aucun bouton de
suppression de médias ou événements n'est ajouté au téléphone.

## Lot du 11 décembre 2026 — bibliothèque et préparation

Comparaison effectuée avec les écrans et services PC existants :

| Gestion courante | PC | Android |
| --- | --- | --- |
| Événement actif, démarrer / terminer | Présent | Déjà présent avant ce lot |
| Son, décompte, veille, options photomaton, miroir, décor, détourage | Présent | Déjà présent avant ce lot |
| Fonctions invitées, source webcam / smartphone au prochain lancement | Présent | Déjà présent avant ce lot |
| Compteurs mails / sauvegardes | Présent | Déjà présent avant ce lot |
| Historique des événements et consultation des résultats | Présent, dossiers et planches-contact | **Nouveau : bibliothèque paginée en lecture seule** |
| Réessayer mails en échec et sauvegardes en attente | Présent | **Nouveau : même relance des services PC** |
| Écran de la borne au prochain lancement | Présent | **Nouveau : sélection parmi les écrans connectés et Automatique** |
| Comptes mail, chemins, partage Drive, suppressions, calibration fond vert | Présent | Conservé sur PC |

Dans Android, **Événements, photos et vidéos** ouvre l'historique, puis les médias
d’un événement, avec filtre photos/GIF ou vidéos, douze éléments par page et
vignettes. Les photos s'ouvrent en aperçu agrandi (1600 pixels maximum), les GIF
en animation avec pause/reprise. Les vidéos sont chargées en HTTPS dans le cache privé de
l'application (256 Mio maximum), puis lues avec les commandes Android : lecture,
pause et déplacement. Le cache de lecture est supprimé à la fermeture de
l'aperçu, au changement de page de l'application ou à sa mise en arrière-plan ;
les éventuels fichiers de lecture laissés par un arrêt brutal sont nettoyés au
prochain démarrage. Aucun lecteur externe ne reçoit de jeton ou d'URL privée.

Le lecteur plein écran ajoute **Précédent / Suivant**, y compris au-delà des
douze médias de la page, avec position et date de prise. **Retour à la liste**
conserve la page, le filtre, la recherche et le défilement d'origine. Sur les
photos : pincement jusqu'à 5×, déplacement, double toucher pour agrandir/ajuster
et bouton **Ajuster la photo**. Le zoom porte sur l'aperçu 1600 pixels, sans
télécharger l'original. Les vidéos conservent leurs commandes de lecture et les
GIF sont lus en boucle. Leur transfert est limité à 16 Mio et leur décodage à
quatre millions de pixels par image. En cas d'animation indisponible (notamment
avec un PC pas encore redémarré après cette mise à jour), un aperçu fixe indiqué
comme tel reste consultable avec le zoom photo. Changer de média arrête le lecteur précédent et
annule son transfert ; les réponses tardives ne remplacent pas le nouveau média.

Le champ de recherche trouve les événements par leur nom ou date (`11/12/2026` ou
`2026-12-11`), puis les médias par leur nom de fichier. Il ignore casse, accents
et séparateurs : `Léa Martin` retrouve par exemple `094500_lea-martin.jpg`.
Le bouton **Rechercher** ou la touche Recherche du clavier applique la recherche ;
**Effacer** retire le filtre textuel. La recherche est combinée au filtre de
type et effectuée avant la pagination. Elle ne consulte pas les adresses mail
des invités ni les chemins PC. Revenir aux événements restaure la recherche et la
page d’événements précédents.

La lecture utilise la session propriétaire existante, y compris lorsque
l'administration PC est ouverte. Elle ne modifie aucun fichier PC, ne migre pas
les dossiers vidéo historiques et n'expose aucun chemin ni adresse mail.
`AdminLibrary` interroge l'index des résultats validés et les deux dispositions
existantes des dossiers du livre d'or. Les fichiers manquants et les chemins
hors des racines photo/livre d'or sont ignorés. Les prises non validées et les
originaux ne sont pas inclus.

Les anciennes photos déjà indexées par mail restent consultables. Un nouvel
index `event_media` complète désormais ce suivi pour toutes les prochaines
photos validées, même sans adresse mail ; le suivi par invité du PC est conservé.
Les anciens résultats sans mail ne sont pas attribués rétroactivement à un
événement : les dossiers photo sont partagés par date et ne suffisent pas à
distinguer deux événements le même jour. Les fichiers restent sur le PC.

Routes supplémentaires, toutes authentifiées et exclusivement en `GET` :

| Route | Réponse |
| --- | --- |
| `/events?offset=0&q=...` | `items` (id, name, active, startedAt), total, nextOffset ; q facultatif, 120 caractères maximum |
| `/events/{event}/media?offset=0&kind=all&q=...` | `items` (id opaque, name, kind, createdAt), total, nextOffset ; kind = all/photo/video, q facultatif |
| `/events/{event}/media/{id}/preview` | JPEG 360 pixels ; `large=1` : 1600 pixels |
| `/events/{event}/media/{id}/file` | MP4 ou GIF original, avec prise en charge des plages `bytes=début-fin` |

Les lectures de fichiers et aperçus tournent dans les travailleurs HTTPS,
indépendamment du fil Qt. Les écritures restent dans la file Qt existante :
`retryServices` n'accepte aucun autre champ ; `mainScreen` exige `name`, la valeur
précédemment lue `expected` et un écran toujours connecté. Les validations de
`Config.save_main_screen` sont réutilisées. Comme les autres écritures, elles
sont refusées tant que l'administration PC est ouverte.

Le récapitulatif **Valeurs enregistrées sur le PC** se met à jour sans remplacer
les champs en cours d'édition. **Événement et suivi** rappelle le classement actif,
la caméra utilisée et un éventuel redémarrage à effectuer. Le bouton **Passer au
mode photobooth** rejoint l'action protégée existante ; **Caméra** propose aussi
un accès direct à la préparation dans Admin. L'état caméra distingue connexion
arrêtée, serveur disponible sans aperçu consulté (normal à l'accueil) et aperçu
consulté. Il ne présente pas l'appairage Admin comme une preuve de connexion caméra.

Ce lot ne change pas la capture vidéo Razr : le profil 4:3 déjà mesuré reste
utilisé. Il n'annonce aucune nouvelle définition obtenue.

## État actuel

### Profils de préparation (déroulement)

Sur PC : **Administration → Réglages → Profils de préparation**. Sur Android :
**Admin → Profils de préparation**, après appairage propriétaire. Créer un profil
enregistre les valeurs actuelles ; sur Android, les modifications saisies dans
les rubriques sont incluses directement, même sans les enregistrer séparément.
La confirmation montre les valeurs à enregistrer dans le profil ; l'enregistrement
ne les applique pas à la borne. Sélectionner un profil affiche
toutes ses valeurs et les différences ; Appliquer les rappelle pour les prochaines
prises. Mettre à jour remplace le nom et le contenu du profil par les valeurs
actuelles, après confirmation. Aucun profil actif permanent n'est annoncé :
les réglages peuvent ensuite évoluer indépendamment.

Le déroulement comprend décompte, poses, délai entre poses, miroir, décor dans l'aperçu,
sons/volume et les six fonctions invitées. Les réglages caméra peuvent désormais
être associés et rappelés séparément dans le même profil. Comptes, dossiers, Drive, connexions, événement actif,
écran et source caméra restent exclus. Stockage PC : `profils-soiree.json` dans
le dossier de données ; au maximum trente profils, noms uniques de 1 à 60 caractères.

`GET /settings` ajoute `profiles` : `available`, `items` (id, revision, name,
values), `current` et `changesAllowed`. En cas de catalogue illisible, `available`
est faux et `error` explique le refus ; les réglages ordinaires restent disponibles
et le catalogue n'est pas remplacé par un fichier vide. Un ancien serveur sans
ce champ affiche une invitation à mettre à jour le PC.

`POST /settings` accepte les opérations suivantes, sans champ supplémentaire :

| Opération | Champs en plus de `operation` |
| --- | --- |
| `profileCreate` | `name`, `expected` (valeurs courantes vues par l'organisateur), `values` facultatif |
| `profileUpdate` | `id`, `revision`, `name`, `expected`, `values` facultatif |
| `profileApply` | `id`, `revision`, `expected` |
| `profileCameraSave` | `id`, `revision`, `expected`, `camera` |
| `profileCameraCheck` | `id`, `revision`, `expected` |

Le contenu est une liste stricte de treize valeurs : `countdownSeconds`, `poses`,
`betweenPoses`, `mirror`, `liveBackground`, `soundActive`, `soundVolume`, `mail`,
`backup`, `gif`, `challenges`, `guestbook`, `slideshow`. Aucun chemin ne traverse
l'API. Les bornes sont les mêmes que dans les réglages individuels.
`values` est le contenu complet à enregistrer, après validation de la même liste
stricte. Android y inclut les champs modifiés depuis leur dernier chargement,
et les dernières valeurs connues du PC pour les champs laissés intacts. Une
lecture silencieuse ne fait pas perdre les modifications saisies. `expected`
reste l'état PC connu, distinct du contenu à enregistrer, pour conserver la
protection contre les changements concurrents. Sans `values`, les anciens
clients continuent à enregistrer les valeurs PC. Enregistrer un profil ne change
pas la configuration de la borne : seule l'application du profil le fait.
Toutes les commandes exigent l'accueil, l'absence de vidéo en attente, des valeurs
courantes inchangées et, pour les profils existants, une révision identique.
Les écritures Android restent refusées pendant l'ouverture de l'administration PC.
Une application identique aux valeurs courantes n'écrit pas le fichier et ne
relance pas les services. Sinon une seule écriture atomique de la configuration,
avec sauvegarde, précède l'actualisation des services existants.

Relancer le PC après cette mise à jour, puis refaire l'appairage Admin. Les profils
exigent le service PC à jour ; aucune nouvelle prise photo/vidéo n'est nécessaire
pour vérifier le parcours de création, comparaison et rappel.

### Réutiliser et transférer les profils depuis le PC

Dans **Administration → Réglages → Profils de préparation → Réutiliser les profils** :

- **Dupliquer le profil sélectionné** demande un nouveau nom et copie le déroulement
  et la caméra enregistrés, sans appliquer de réglage. La copie apparaît directement
  dans le comparatif, prête à être adaptée.
- **Exporter le profil sélectionné** ou **Exporter tous les profils** écrit un fichier
  JSON à l'endroit choisi. Le format contient seulement les données des profils,
  sans connexion, compte, chemin de stockage, événement ou média.
- **Importer des profils** propose un aperçu du nombre et, dans les détails, tous
  les noms ajoutés. Les profils existants restent intacts ; un nom déjà pris reçoit
  un suffixe « importé ». Les réglages caméra associés sont conservés.

L'import réattribue identifiants et révisions ; il ne remplace pas un profil d'une
autre borne et ne change aucun réglage courant. Le fichier est limité à 64 Kio,
le catalogue à trente profils, et tout le contenu est validé avant une écriture
atomique. Une erreur ou une annulation n'importe rien. Si le catalogue a changé
depuis l'aperçu, une nouvelle revue est exigée. L'export ne peut pas écraser le
catalogue utilisé par la borne. Les imports et duplications exigent l'accueil.

Ces actions restent sur le PC. Les profils ajoutés sont ensuite consultables sur
Android avec l'actualisation existante ; aucun APK supplémentaire n'est nécessaire.
Relancer l'application PC après mise à jour, puis réappairer l'Admin si nécessaire.

### Association et rappel caméra

Dans un profil existant, **Associer les réglages caméra actuels** conserve sur le
PC un objet `camera` facultatif : `zoom` (ratio), `exposureEv` (correction en EV,
et non indice propre au téléphone), `antiBanding`, `flash`, `sequenceConsistency`.
Sur PC le bouton s'appelle **Associer la caméra actuelle** et lit la caméra
smartphone à l'adresse déjà configurée ; cette adresse et son jeton ne sont jamais
enregistrés dans le profil ni transmis à l'administration Android. Sur Android,
les valeurs sont lues directement dans la caméra de l'application.

Les valeurs sont présentées avant l'enregistrement. Depuis Android, les sélections
des curseurs zoom/exposition sont incluses même sans toucher Appliquer ; elles
restent distinctes des valeurs réellement appliquées à la caméra. Le PC lit les
valeurs appliquées du téléphone, sans accéder aux sélections locales Android.
Anti-scintillement et flash doivent être confirmés avant association.
Les anciens profils sans caméra restent utilisables. Une
mise à jour du déroulement conserve l'association caméra, son contenu n'est pas
remplacé implicitement par les valeurs actuelles du téléphone.

**Appliquer le déroulement** et **Rappeler la caméra** sont deux actions explicites.
Le rappel caméra ne modifie pas le déroulement, l’événement actif ni la source
webcam/smartphone. Le zoom est borné aux limites du téléphone ; la correction EV
est convertie au pas d'exposition disponible et bornée. Les modes anti-scintillement,
flash et stabilité non disponibles sont ramenés à Auto/OFF, avec bilan des adaptations.
Avec un flash actif, la préférence de stabilité reste conservée mais son effet
est suspendu, comme pour le réglage manuel existant.

La torche n'est ni enregistrée ni commandée par les profils. Si elle est allumée
ou en cours de changement, le rappel d'un flash actif est omis et le bilan demande
de l'éteindre manuellement. Aucun changement de marque, d'objectif ou de flux vidéo.

Android fait autoriser le rappel par `profileCameraCheck` (session propriétaire,
accueil, valeurs PC et révision du profil inchangées) avant l'application locale.
Le PC utilise les mêmes gardes puis appelle le téléphone depuis un travailleur,
sans bloquer Qt. Les réglages sont séquentiels, les autres écritures caméra et
captures sont refusées pendant le rappel ; une reconstruction de caméra interrompt
les réglages restants. Un bilan distingue les réglages confirmés des refus. Le
rappel n'est pas atomique : une partie peut avoir été appliquée avant un refus ou
une coupure, et aucune nouvelle tentative automatique n'est effectuée.

`profiles.cameraSupported` annonce le stockage caméra sur le PC. Le protocole du
téléphone annonce séparément `cameraProfileSupported` ; un ancien APK n'est pas
présenté comme capable de rappeler ces réglages. Les anciens clients peuvent
continuer à mettre à jour le déroulement sans effacer l'association caméra.

### Services partagés

Le PC possède un service `AdminSettingsService` partagé pendant toute la durée de
l'application. L'administration PyQt l'utilise pour le décompte, les photos de
veille, le son, le choix de l'écran principal et la source caméra. La persistance,
les validations et sauvegardes restent celles de `Config`.

Le service ne dépend pas de Qt. Les opérations caméra bloquantes sont isolées
dans `camera_admin_action`, appelée depuis le thread de travail existant.
Les boîtes de dialogue, aperçus et erreurs restent gérés par l'interface PC.

`snapshot()` renvoie une liste explicite de réglages partageables : aucun code
administrateur, mot de passe mail, chemin de stockage ou jeton caméra. C'est une
vue de la configuration en mémoire ; la source enregistrée au prochain démarrage
est distinguée de la source effectivement utilisée. Les opérations retournent
`SettingResult.application` :

| Opération | Application |
| --- | --- |
| Décompte, nombre de photos de veille, son | Immédiate |
| Source caméra et adresse du téléphone | Au prochain lancement |
| Écran principal | Au prochain lancement |

Le retour sonore pendant le glissement sur le PC utilise `preview_sound` ; sa
sauvegarde est différée par l'interface existante. La commande mobile enregistre
le son et applique sa valeur lorsque l'organisateur touche Enregistrer, sans
écrire à chaque mouvement du curseur.

Dans Prise de vue et détourage, Android affiche la source de caméra utilisée par
le moteur PC et permet de choisir la source au prochain démarrage. L'adresse du
smartphone reste configurée sur le PC et n'est pas transmise au téléphone.

## Accès propriétaire implémenté — validation matérielle à faire

L'administration PC → Caméra propose maintenant « Administration sur le
téléphone ». L'accès est arrêté au lancement, s'active volontairement et se
révoque depuis ce dialogue. Le serveur HTTPS écoute uniquement l'adresse IPv4
sélectionnée du PC sur le port 8766. La fermeture du dialogue laisse l'accès
actif ; la fermeture du photobooth le révoque.

Un nouveau QR contient l'adresse, un code aléatoire valable cinq minutes à usage
unique et l'empreinte SHA-256 du certificat éphémère. Le scanner intégré Android utilise les
images CameraX existantes (ZXing), sans ouvrir une seconde application caméra.
Le téléphone exige que le certificat présenté en TLS corresponde exactement à
cette empreinte, vérifie sa validité temporelle, conserve la vérification standard
du nom/IP et échange le code en
HTTPS contre une session de deux heures. Aucun certificat global Android n'est
installé, aucun vérificateur de nom n'est désactivé. Les identifiants restent en
mémoire, sans journalisation des requêtes HTTP ni stockage sur Android. Les anciens
QR contenant le certificat complet restent lisibles, mais génère un nouveau QR
compact pour améliorer la lecture à faible résolution. Le QR
est un accès propriétaire à garder privé. En régénérer un révoque aussi la session
précédente. Après fermeture du processus Android, un nouvel appairage est requis.

Référence : [connexion HTTPS et ancres de confiance Android](https://developer.android.com/privacy-and-security/security-ssl).

Premiers réglages mobiles : décompte, nombre de photos de veille et son. Chaque
bouton envoie une opération typée distincte ; pas de sauvegarde à chaque mouvement.
Les requêtes sont traitées par le timer Qt du PC, avec file bornée et expiration.
Les modifications mobiles sont refusées pendant que l'administration PC est
ouverte, afin d'éviter les conflits avec ses champs et ses sauvegardes différées.
Fermer l'administration PC après le scan permet ensuite les modifications. Le
téléphone peut actualiser explicitement les valeurs. Il n'y a pas de nouvelle
tentative automatique d'une écriture dont la réponse s'est perdue.

### États et expérience de connexion (0.2.0-dev)

Les réponses de `/settings` incluent `access` : `writesAllowed`, `blockedReason`
et `sessionRemainingSeconds`. Une écriture acceptée ajoute `applied` avec le nom
de l'opération et sa prise d'effet (`immediate`/`restart`). Ces métadonnées ne
contiennent aucune clé d'accès. Le client affiche le motif de blocage et confirme
les sauvegardes. Avant une confirmation de démarrage/fin d’événement, il relit les
états du PC plutôt que de se fonder sur ceux obtenus pendant l'appairage.

Une lecture silencieuse toutes les 15 secondes, uniquement lorsque l'Admin est
visible et la fenêtre active, renouvelle les états et compteurs. Elle ne modifie
pas les formulaires. Une sauvegarde recharge seulement sa rubrique ; Actualiser
recharge explicitement tous les champs. Un accès expiré masque les formulaires
et propose un nouvel appairage. Les erreurs des lectures silencieuses restent
dans l'état de connexion ; les commandes manuelles affichent leurs refus.

Le client HTTPS est isolé dans `OwnerAdminClient.kt`, les éléments visuels dans
`AdminPanel.kt` et `CameraUi.kt`. Fermer l'activité ferme aussi sa connexion
administrateur en cours et ignore les réponses tardives. Les identifiants restent
en mémoire ; la reconnexion après arrêt du processus demande un nouveau QR.

Le dialogue PC affiche le temps restant, retire le QR après utilisation ou
expiration et indique quand le téléphone est appairé. Un QR inutilisé encore
valide peut être réaffiché en rouvrant le dialogue sans révoquer l'accès. La
révocation invalide aussi les requêtes en attente avant leur exécution.

Le serveur limite les connexions simultanées, tailles de corps JSON et délais de
lecture. Le pare-feu Windows peut nécessiter une autorisation du réseau privé.
`cryptography`, déjà présente sur le poste, est maintenant une dépendance Python
explicite pour la génération des certificats ; les fichiers éphémères sont nettoyés
à l'arrêt normal. Une interruption brutale peut laisser leur répertoire temporaire,
mais aucune session ne survit au redémarrage.

## Principes conservés pour les évolutions

### Caméra et options photo

`cameraSource` choisit `webcam` ou `smartphone` pour le prochain démarrage,
avec la source précédemment lue (`expectedSource`). L'adresse et le jeton ne
sont pas transmis à l'administration mobile ; l'adresse smartphone doit déjà
être configurée sur le PC. `captureOptions` enregistre ensemble le nombre de
poses (1–6), le décompte entre poses (1–10), le miroir et l'aperçu avec décor.
Cette opération exige l'accueil et les valeurs précédemment lues. Les deux
commandes restent refusées pendant l'ouverture de l'administration PC.

### Détourage

La commande `segmentation` accepte `ia` ou `fond_vert` et le mode précédemment
lu (`expectedMode`). Le PC exige l'accueil, l'absence de vidéo en attente et une
caméra libérée. Il refuse un mode précédent devenu obsolète. La persistance et
la libération du moteur de détourage sont partagées avec le dialogue PC. Le
moteur sera recréé par le parcours existant lors du prochain besoin. La calibration
du fond vert et les modèles IA restent gérés sur le PC.

### Activation des fonctions

La commande `features` accepte uniquement six booléens nommés : `mail`, `backup`,
`gif`, `challenges`, `guestbook` et `slideshow`, ainsi que les valeurs précédemment
lues (`expected`). Le PC refuse une liste ancienne, une commande hors accueil ou
l'activation d'une sauvegarde sans dossier configuré. Un seul enregistrement
`Config.save_activation_settings` porte les valeurs modifiées. Les services mail,
sauvegarde et diaporama sont ensuite mis à jour avec leurs opérations existantes.
Une réponse perdue ne provoque aucune répétition automatique : actualiser pour
connaître l'état réel. La désactivation des mails suspend la file sans la supprimer.

Le partage Google Drive et les réglages de comptes restent sur le PC ; le client
mobile n'obtient aucun secret ni chemin local. L'interface PC d'activation reste
disponible comme auparavant.

Contraintes à conserver lors de l'extension du périmètre :

- Un accès d'administration local distinct du jeton de caméra Android, désactivé
  tant que l'organisateur ne l'a pas activé sur le PC.
- Un appairage propriétaire temporaire et des sessions révocables. Un téléphone
  invité autorisé comme caméra ne devient jamais administrateur.
- Une transmission protégée des identifiants ; ne pas réutiliser simplement le
  protocole HTTP de la caméra pour transporter le code administrateur.
- Une exécution des changements de configuration sur le thread principal PC :
  `Config.reload()` modifie un objet partagé avec l'interface. Les écritures ne
  doivent pas être lancées en parallèle par plusieurs clients.
- Une liste explicite des opérations accessibles, des valeurs typées et des
  réponses indiquant si un redémarrage reste nécessaire.
- Si l'on autorise à terme les modifications simultanées PC/mobile, ajouter des
  notifications et une gestion des versions pour éviter qu'une ancienne valeur
  affichée écrase un changement récent. La première version interdit cette concurrence.

Les événements, activations, écrans externes, files de mails et actions de suppression
ne sont pas tous modifiables depuis ce service. Leur intégration se fera avec leurs
services métier existants et leurs effets sur la session en cours.

Le suivi Android affiche désormais les compteurs mails (en attente/envoyés/en
échec) et l'état de connexion annoncé par le service PC, ainsi que les compteurs
de sauvegarde et la présence d'une erreur. Il n'effectue pas un nouveau test réseau
à chaque lecture. Aucun destinataire, mot de passe, chemin de destination ou
message d'erreur détaillé n'est transféré. Actualisation des états toutes les
15 secondes lorsque l'Admin est visible, ou avec le bouton existant ; la relance
des mails et les outils détaillés restent sur le PC.

L’événement actif est désormais visible sur Android, avec démarrage/fin confirmés.
Ces commandes passent par le même EventStore que le PC, sans suppression des
fichiers. Elles sont refusées hors accueil ou pendant une vidéo en attente. Un
identifiant attendu d’événement empêche une requête ancienne de remplacer une
nouvel événement ou de recréer un événement après une réponse perdue.

Les écrans et les outils d'historique des événements restent administrés sur le PC.
Les suppressions de photos, vidéos et événements sont réservées au PC, conformément
au choix utilisateur. L'accès caméra reste indépendant de la session mobile.
