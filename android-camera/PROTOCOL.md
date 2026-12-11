# Protocole caméra locale — état du prototype

Le PC est l'interface du photobooth. L'application Android fournit l'aperçu MJPEG, les JPEG natifs et les MP4 avec audio. Les commandes et les fichiers utilisent actuellement HTTP ; aucun WebSocket n'est implémenté.

## Adresse et accès

L'URL affichée sur Android est de la forme `http://IP:8765/?token=JETON`. Toutes les routes exigent ce jeton dans la requête. Le jeton propriétaire est mémorisé sur Android et renouvelable depuis son interface. Il n'expire pas automatiquement. Ce mécanisme reste réservé au réseau local de confiance et ne constitue pas l'appairage temporaire des invités.

L'IP peut changer. Le PC n'effectue pas de découverte automatique. Le renouvellement d'accès, l'effacement des données ou la désinstallation impose de recopier l'URL dans l'administration du photobooth.

## Session de caméra

Le jeton d'accès et la session sont distincts : `sessionId` est recréé avec le serveur de la nouvelle activité Android, même si le jeton reste identique.

Le PC obtient cette session dans `/status` ou l'en-tête `X-Camera-Session` du flux d'aperçu. Toutes les commandes photo/vidéo envoient ensuite cet en-tête. Une session absente ou différente est refusée par HTTP 409 **avant d'exécuter la commande**.

Une prise garde sa session initiale pendant toutes ses tentatives. Une vidéo garde la session de son démarrage jusqu'à son arrêt, même si l'aperçu s'est reconnecté entre-temps. Après redémarrage Android, on peut commencer une nouvelle prise ; la précédente n'est pas restaurée et ne doit pas être redéclenchée automatiquement.

## Routes

| Route | Méthode | Résultat |
|---|---|---|
| `/` | GET | Page de visualisation pour le navigateur |
| `/status` | GET | JSON de diagnostic et identifiant de session |
| `/preview.mjpg` | GET | Flux `multipart/x-mixed-replace` avec images JPEG |
| `/capture?request_id=ID` | POST | JPEG original, `Content-Type: image/jpeg` |
| `/video/start?orientation=portrait` ou `landscape` | POST | JSON `{"recording":true}` après démarrage effectif ; cadrage CameraX 9:16 ou 16:9 |
| `/video/stop` | POST | MP4 finalisé, `Content-Type: video/mp4` |
| `/camera/settings` | GET | Capacités et valeurs courantes zoom/exposition/autofocus |
| `/camera/settings?setting=zoom&value=1.5` | POST | Applique un zoom dans les limites du téléphone |
| `/camera/settings?setting=exposure&value=2` | POST | Applique un indice de compensation AE, pas une valeur EV directe |
| `/camera/focus` | POST | Autofocus et mesure AE au centre ; retourne `focused` |

Le champ optionnel `videoOrientations` de `/status` annonce les formats acceptés. Avant de demander un format, le PC vérifie cette capacité ; un ancien APK n'est pas déclenché avec un choix qu'il ne peut pas appliquer. Une commande sans paramètre reste compatible avec les anciens PC. CameraX reconstruit les cas d'usage ensemble avec un viewport temporaire, puis reconstruit la session standard après finalisation ou tente de la restaurer en cas d'échec. Le rendu et la concordance avec l'aperçu restent à vérifier sur le Razr.

Le paramètre `token` reste requis sur toutes les routes, en plus de `request_id` pour une photo. Les corps de commande sont vides.

Les routes de réglage exigent aussi `X-Camera-Session`. Le JSON de réglages contient `zoomMin`, `zoomMax`, `zoom`, `exposureSupported`, `exposureMin`, `exposureMax`, `exposure`, `exposureStep` et `focusSupported`. Les limites d'exposition sont des indices entiers ; la correction en EV est `indice × exposureStep`. La réponse d'autofocus ajoute `focused`. Zoom et exposition sont mémorisés dans les préférences Android après confirmation de CameraX ; les opérations de réglage ne sont pas retentées automatiquement et sont refusées pendant une capture/enregistrement.

Le JSON peut aussi contenir `antiBandingChoices` (`auto`, et `50hz` / `60hz`
uniquement si annoncés par la caméra active), `antiBanding`, `antiBandingPending`,
`antiBandingApplied` et `antiBandingDeviceDefault`. Ces champs sont facultatifs
pour les anciens clients. `Applied` signifie que CameraX a confirmé la soumission
des options, pas que l'éclairage ne scintille plus. `DeviceDefault` indique
l'absence de surcharge et le recours aux réglages habituels du téléphone ;
`auto` ne promet donc pas un mode Camera2 AUTO si celui-ci n'est pas annoncé.
Le changement se fait pour ce lot dans **Caméra → Réglages de l'objectif**,
hors photobooth et hors prise : aucune nouvelle commande d'écriture réseau.
Le choix est enregistré pour l'identifiant local de la caméra après confirmation,
puis relu et validé à chaque reconstruction de session. Une valeur devenue
incompatible revient à Auto ou aux réglages du téléphone ; une erreur de réglage
ne bloque pas les captures. Aucun filtrage par constructeur ou modèle.

Le champ facultatif `torch` complète `/camera/settings` : `supported` (unité de
flash annoncée par CameraX), `active` (caméra ouverte), `requested` (choix pour la
session), `state` (`on`, `off`, `unknown`, `unavailable`), `pending` et `error`.
`state` provient de `CameraInfo.torchState`, pas de la simple réussite d'une
commande. Une demande acceptée et l'état observé peuvent arriver séparément.
Le réglage se fait localement dans Caméra → Réglages de l'objectif, hors prise,
enregistrement et séquence. Aucune nouvelle commande d'écriture réseau. Il n'est
pas persisté, et l'absence de torche ne bloque aucun média. Les réouvertures de
caméra au cours de la même session réappliquent le choix après ouverture ; les
confirmations d'une ancienne liaison ne modifient pas l'état de la nouvelle.
La torche utilise `CameraControl.enableTorch`, sans surcharge Camera2 du flash,
pour conserver les options existantes d'anti-scintillement et de verrouillage AE/AWB.
Référence : [commandes CameraX](https://developer.android.com/reference/androidx/camera/core/CameraControl).

Le champ facultatif `flash` contient `supported`, `automaticSupported`, `choices`
(`off`, `auto`, `on` selon les capacités), `mode` et `applied`. Le mode Auto n'est
proposé que si Camera2 annonce AE_ON_AUTO_FLASH ; l'unité de flash est vérifiée
via CameraX. `applied` signifie que `ImageCapture.flashMode` relit le réglage choisi,
pas qu'un éclair a déjà été observé. L'application utilise les modes photo
CameraX, sans flash écran ni modification du flux vidéo. Choix local organisateur,
OFF par défaut, mémorisé par identifiant de caméra après lecture du réglage.
Un choix incompatible sur une nouvelle caméra revient à OFF. Aucun nouveau POST.

La torche doit être éteinte pour activer le flash ; son allumage est refusé si
le flash est actif. Les réglages AE/AWB de séquence sont temporairement suspendus
en mode flash ON ou AUTO pour laisser CameraX gérer sa mesure avant l'éclair.
`sequenceConsistencyEnabled` conserve la préférence ; `sequenceConsistencyEffective`
indique si elle peut s'appliquer compte tenu du flash, des capacités et du réglage
d'anti-scintillement en cours. L'interface montre alors « automatique avec le flash ».
Hors verrouillage de série, les clés AE_LOCK/AWB_LOCK sont retirées des surcharges
Camera2, afin de rendre leur contrôle à CameraX ; l'anti-scintillement est conservé.
Référence : [modes flash ImageCapture](https://developer.android.com/reference/androidx/camera/core/ImageCapture#setFlashMode(int)).

## Rappel caméra d'un profil propriétaire

`cameraProfileSupported: true` et `cameraProfileApplying` complètent la réponse
de `/camera/settings`. La commande `POST /camera/settings?setting=profile&value=...`
utilise les mêmes jeton et `X-Camera-Session` que les réglages existants. `value`
est un JSON encodé dans la query, avec exactement `zoom` (0,1–100), `exposureEv`
(-100–100), `antiBanding` (auto/50hz/60hz), `flash` (off/auto/on) et
`sequenceConsistency` (booléen). Ces bornes de stockage ne sont pas une promesse
de plage matérielle ; les capacités courantes déterminent les valeurs applicables.

Le rappel est refusé si une prise, une série, une vidéo/finalisation, une commande
anti-scintillement ou un autre rappel est en cours, ou si la caméra n'est pas ouverte.
Les options s'appliquent séquentiellement, sans autre commande de réglage intercalée.
La réponse conserve les champs de réglages et ajoute `profileResult` : `applied`
(noms des réglages confirmés) et `notices` (adaptations et refus). Une erreur de
réglage ne vaut pas réussite globale ; une reconstruction de caméra arrête les
étapes restantes. Aucun rollback général ni redéclenchement automatique.

L'exposition EV est convertie en indice selon le pas et les limites courantes ;
zoom et exposition sont bornés, les options absentes reviennent à automatique/OFF.
La torche ne figure pas dans le JSON autorisé et n'est jamais modifiée. Si elle
est allumée/en attente, le rappel d'un flash actif est omis et signalé. Les
préférences confirmées utilisent les mêmes emplacements que les commandes manuelles.

Cette commande étend le protocole caméra privé existant ; elle n'accorde aucun
droit administrateur PC au téléphone. L'administration mobile exige séparément
son autorisation HTTPS du PC avant le rappel local d'un profil.

## Aperçu et état

Chaque partie MJPEG possède `Content-Length` et `X-Capture-Time-Unix-Ms`. Une image est envoyée une fois par connexion ; le serveur n'accumule pas une file d'anciennes images. L'aperçu ne sert jamais de photo finale.

`/status` contient `ready`, `sessionId`, `port`, `serverTimeUnixMs`, `previewAgeMs`, `activeClients` et `memoryUsedBytes`. `ready` indique seulement qu'une image d'aperçu date de moins de trois secondes ; il ne garantit pas une capture réussie. La mémoire indiquée est celle du tas Java, pas toute la mémoire du processus ni sa température. Le nombre de clients inclut la requête de diagnostic elle-même.

Depuis 0.2.0-dev, les champs optionnels `previewClients` et `device` complètent
l'état, sans modifier les commandes caméra. `previewClients` compte uniquement
les connexions au flux MJPEG (PC, navigateur ou outil de mesure), pas les
requêtes ponctuelles. `device` est un relevé renouvelé environ toutes les dix
secondes : `sampledAtUnixMs`, constructeur/modèle, version Android/application,
batterie, alimentation, température de batterie, état thermique Android et espace
disponible. Des valeurs peuvent être nulles selon l'appareil. L'état thermique
rapporté et la température de batterie ne mesurent pas la température du capteur
et ne valident pas à eux seuls l'endurance de la caméra.

## Captures et reprises

### Stabilité facultative des photomatons et GIF

`photoSequenceControl: true` dans `/status` annonce le protocole de séquence.
Le PC ajoute `sequence_id` (32 chiffres hexadécimaux minuscules, nouveau par
série) à chaque `/capture`, et `sequence_last=1` à la dernière pose. Le même
`request_id`, identifiant de séquence et indicateur de dernière pose sont conservés
lors des reprises de transfert. La session Android de la première pose est figée
pour toute la série. Un ancien APK sans cette capacité reçoit les captures
ordinaires ; il n'est pas présenté comme capable de verrouiller une séquence.

Dans Android, **Stabiliser couleurs et luminosité du photomaton/GIF** est désactivé
par défaut, mémorisé par caméra et disponible seulement si les deux capacités
AE_LOCK et AWB_LOCK sont annoncées. Première pose : attente bornée de convergence
AE/AWB (800 ms), puis confirmation CameraX des verrous (800 ms maximum).
En cas d'indisponibilité ou de non-confirmation, la séquence continue en automatique.
La mise au point reste indépendante ; les réglages d'anti-scintillement sont
composés avec les verrous, jamais remplacés par eux.

La dernière pose et les erreurs photo libèrent les verrous. Le PC envoie aussi
`POST /photo-sequence/end?sequence_id=...` lors d'une fin, annulation, erreur ou
sortie d'écran ; réponse `202` = libération mise en file, pas confirmation optique.
Cette route exige le jeton et `X-Camera-Session`, comme les commandes de capture.
Une libération ancienne ne touche pas une nouvelle série. Une annulation reçue
avant la première requête interdit de verrouiller tardivement cette série.
Une expiration de 90 secondes sans demande de pose libère les réglages si le PC
ou le réseau disparaît ; une reprise de la même série reste ensuite en automatique,
sans réacquérir les anciens verrous. Ni le bail, ni les verrous ne sont persistés sur disque.
La reconstruction de session et la destruction de l'activité les libèrent aussi.

La lecture `/camera/settings` expose les champs facultatifs
`sequenceConsistencySupported`, `sequenceConsistencyEnabled`, `photoSequenceActive`,
`photoSequenceLocked` et `photoSequencePhase` (`automatic`, `settling`, `locking`,
`locked`). Ils décrivent le pilotage ; ils ne garantissent pas la constance de
l'éclairage ni des traitements JPEG du constructeur. Les réglages propriétaire
ne peuvent pas changer au milieu d'une série. Les vidéos et les photos uniques
ne demandent pas de verrouillage de séquence.

- Une seule prise distante est pilotée à la fois par le photobooth.
- Le PC crée un identifiant unique par photo et le conserve pour les trois tentatives maximales. Android conserve jusqu'à huit résultats dans des fichiers privés temporaires et mutualise les demandes pour le même identifiant. Les JPEG sont transmis par blocs de 64 Kio ; un fichier utilisé par un transfert ne peut pas être évincé.
- Cette fenêtre n'est pas un historique durable : ne pas redemander un ancien identifiant sorti du cache. Les identifiants ne permettent pas de récupérer une photo après arrêt du processus Android.
- Le démarrage vidéo n'est pas retenté automatiquement, car son résultat peut être incertain après une coupure de la réponse.
- L'arrêt vidéo peut être retenté trois fois dans sa session. Android garde la dernière vidéo distante finalisée jusqu'au prochain enregistrement distant ou à la fermeture de l'activité. Le MP4 est envoyé depuis le fichier, par blocs de 64 Ko.
- Le serveur arrête une vidéo distante après 20 secondes si le PC ne l'a pas arrêtée.
- Le PC vérifie le `Content-Length`, les marqueurs JPEG ou l'en-tête MP4. Une vidéo est écrite dans un fichier temporaire puis renommée seulement si le transfert est complet. Ces contrôles ne sont pas une vérification cryptographique ni un décodage intégral du MP4.

Pour limiter les ressources du PC, un JPEG photo annoncé au-delà de 128 Mio ou une image MJPEG au-delà de 16 Mio est refusé. Le transfert vidéo s'arrête à la longueur annoncée et ne publie le fichier qu'après réception complète.

## Erreurs

| Code | Signification et comportement PC |
|---|---|
| 403 | Jeton refusé ; arrêter les tentatives et actualiser l'URL |
| 409 | Session changée ; abandonner cette prise et en commencer une nouvelle |
| 404/405 sur l'aperçu | Adresse ou application incompatible ; arrêter les tentatives |
| 503 | Caméra indisponible, opération concurrente ou erreur Android ; afficher l'échec |
| 504 | Délai de capture/finalisation dépassé ; reprise possible uniquement pour photo/arrêt vidéo avec la même session |

Une coupure réseau retente le flux avec délai progressif plafonné à cinq secondes. Les médias sont retentés au maximum trois fois. Une erreur de stockage locale ne doit pas relancer le transfert réseau. Le serveur limite les connexions simultanées à huit et ferme les connexions excédentaires.

## Évolutions différées

Appairage invité à durée limitée, découverte réseau, reprise durable des médias après arrêt Android, identification des enregistrements vidéo et compatibilité multi-marques restent à concevoir ou valider. L'orientation vidéo et l'endurance/chauffe restent suivies dans la roadmap.


### Repères visuels facultatifs

`POST /cue?token=...&value=...` accepte `idle`, `look`, `capture`, `processing` ou un chiffre de `1` à `9`. Le jeton caméra est exigé. Le PC envoie les repères du décompte photo et vidéo dans un travailleur séparé, avec au plus une valeur en attente ; les valeurs anciennes sont abandonnées. Android ne les affiche qu'en mode photobooth. L'invitation reste visible jusqu'au prochain état ; les indications temporaires reviennent au fond de veille ou à l'invitation après trois secondes. Pour la photo et la vidéo, le PC envoie `capture` au lieu du dernier chiffre ; Android traite aussi un `1` provenant d'un ancien PC comme `capture`. L'indication vidéo provient des événements réels CameraX et expire au plus tard après 22 secondes. `processing` affiche « Développement en cours… » pendant le traitement photo ou la finalisation/transfert vidéo. Il est remplacé lorsque le résultat est prêt, au retour au cadrage, en cas d'erreur ou d'annulation ; une expiration de secours de 60 secondes évite un message bloqué après perte de connexion. Le canal est indicatif : aucune réponse ne conditionne la capture et la latence peut décaler ou supprimer un repère.
