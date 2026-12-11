# Fonctions caméra exploitables dans le photobooth

**Ordre de travail : terminer le lot fonctionnel actuel avant ces développements.**
L'ordre ci-dessous a été proposé pour cette phase future.
Le Razr sert uniquement de référence aux observations déjà disponibles.

Mise à jour après validation utilisateur du correctif d'activation photobooth :
première piste développée (anti-scintillement via capacités Android), puis
stabilité exposition/couleurs des photomatons et GIF après le nouvel accord
de poursuivre. La torche d'appoint est ensuite développée comme troisième lot.
L'état de livraison et les validations
figurent dans la roadmap.
Après validation utilisateur de la torche, le flash photo (éclair à la prise) est
ajouté à sa demande comme lot distinct : modes selon capacités, réglage propriétaire,
et mesure automatique de l'exposition avec flash. L'utilisateur valide ensuite
l'essai À chaque photo (éclair et rendu). Cela ne valide pas tous les éclairages
du mode Auto ; les états de livraison sont dans la roadmap.

## Compatibilité exigée pour les futurs développements

Les options doivent utiliser les API Android standard, sans dépendance Motorola
ni condition par marque/modèle. Le téléphone peut être remplacé ; l'usage futur
des téléphones des invités est un objectif distinct, encore reporté. Cette étude
ne constitue pas une prise en charge déjà réalisée de ces téléphones.

Lire les capacités de la caméra active, proposer seulement les valeurs prises
en charge et conserver la capture automatique quand une option est absente.
Relire les capacités après changement de téléphone ou de caméra ; ne pas appliquer
aveuglément d'anciens indices d'exposition, plages de zoom ou modes mémorisés.
Une option facultative indisponible ne doit jamais empêcher une photo ou vidéo.
Les possibilités et limites observées sur le Razr ne sont pas universelles.

Analyse du 11 décembre 2026, fondée sur le code actuel, le relevé Razr déjà fourni
et les documentations officielles. **Ce document conserve l'analyse initiale ;
la roadmap décrit les livraisons ultérieures.** Les propositions ci-dessous sont nos choix pour cet usage, pas
des garanties de prise en charge par Motorola.

## Point de départ vérifié

- Application : CameraX **1.6.2**, avec `camera-camera2`, sans `camera-extensions`.
  La session habituelle combine aperçu local, photo, vidéo et analyse MJPEG.
- `MainActivity.kt` expose déjà zoom et compensation d'exposition mémorisés,
  ainsi qu'une mise au point centrale avec mesure d'exposition, annulée après
  cinq secondes. Cela ne constitue pas un verrouillage permanent du point,
  de l'exposition ou des couleurs. Ne pas refaire ces commandes.
- Le relevé du Razr indique les modes AF automatique, macro et continus photo/
  vidéo, une compensation d'exposition de −36 à +36 indices et un zoom numérique
  maximal de 20×. Ces valeurs ne prouvent ni un téléobjectif optique, ni une
  sélection d'objectif utilisable, ni la prise en charge de tous les réglages.
- La photo sélectionnée est en 4096 × 3072. Aucune taille JPEG haute résolution
  supplémentaire n'a été listée. La vidéo réellement enregistrée reste limitée
  au profil documenté dans la roadmap : ne pas confondre UHD annoncé et obtenu.
- À la date de l'analyse initiale, les capacités anti-scintillement, verrous
  AE/AWB, flash, objectifs accessibles et extensions n'avaient pas été relevées.
  Depuis, le lot anti-scintillement a lu Auto/50/60 Hz sur le téléphone connecté
  et confirmé l'application d'Auto. Les autres capacités et le gain visuel sous
  l'éclairage réel restent **à confirmer** ; rien n'est extrapolé à un autre modèle.

Code de référence : [commandes et session](app/src/main/kotlin/com/cyril/photobooth/cameraprobe/MainActivity.kt),
[dépendances](app/build.gradle.kts), [protocole PC/Android](PROTOCOL.md).

## Ce que propose l'application Motorola

La documentation Motorola décrit notamment Portrait, Night Vision, Ultra-Res,
Pro, Photo Booth, Group Shot et plusieurs modes vidéo. Elle signale explicitement
que Spot Color et Dual Capture photo ne sont pas disponibles sur le Razr 60 Ultra.
Ce catalogue décrit l'application Motorola, pas une API offerte à notre application.
Source : [modes Motorola](https://help.motorola.com/hc/apps/camera/c100f/en-us/CGT1805150809.html).

Le mode Pro permet des réglages de point, balance des blancs, vitesse, ISO et
exposition, ainsi que JPEG/RAW. Cela aide à identifier les usages possibles,
mais ne permet pas de reprendre ses traitements ni ses plages de réglage dans
CameraX. Source : [mode Pro Motorola](https://help.motorola.com/hc/apps/camera/c100f/en-us/CGT1900104236.html).

Group Shot fusionne plusieurs prises pour éviter les yeux fermés ; Photo Booth
enchaîne quatre photos. Notre application assure déjà son propre photomaton :
ne pas lancer l'application Motorola à sa place, ce qui ferait perdre la maîtrise
du parcours et de la récupération des fichiers. Aucun accès standard à Group Shot
n'est établi par les sources consultées. Source : [mouvement et photos de groupe](https://help.motorola.com/hc/apps/camera/c100f/en-us/CG1461121584.html).

## Comparaison et sélection

Coût relatif : faible = commande locale et interface ; moyen = coordination PC/
Android ou états de capture ; élevé = autre session, traitement ou chaîne de fichiers.
Les coûts incluent la validation, sans engagement en nombre de jours.

| Option | Utilité photo / photomaton / GIF / vidéo | Accès et preuve Razr | Contraintes et effet sur le résultat | Conclusion / coût |
| --- | --- | --- | --- | --- |
| Anti-scintillement Auto / 50 Hz / 60 Hz | Les quatre, si l'éclairage produit des bandes ou variations | Camera2 `CONTROL_AE_ANTIBANDING_MODE` ; modes disponibles à lire, effet Razr non vérifié | Garder Auto par défaut ; 50 Hz peut aider sous certains éclairages secteur en France, sans garantir les LED à modulation indépendante. Pas de nouveau format ni recadrage ; peut influer sur le temps de pose et donc le flou. | **Utile et faisable sous réserve des modes exposés ; premier développement. Faible à moyen.** |
| Verrouillage temporaire exposition + balance des blancs | Surtout cohérence des poses du photomaton/GIF ; intérêt limité pour une photo seule ; vidéo laissée en automatique au départ | Camera2 `CONTROL_AE_LOCK` / `CONTROL_AWB_LOCK`, indicateurs de disponibilité à lire ; absents du code actuel | Attendre la convergence avec une limite de temps, verrouiller pour une seule séquence, libérer au résultat, à l'annulation ou à l'erreur. Ne pas figer toute la soirée : les groupes et la lumière changent. Coordination PC nécessaire entre les poses ; pas de changement de format. | **Utile ; prise en charge et effet à confirmer. Deuxième développement. Moyen.** |
| Mise au point et zone de mesure | Les quatre, particulièrement les groupes et les déplacements | Commande centrale AF/AE déjà développée ; modes continus exposés par le Razr | Ne pas forcer une distance ou un verrou permanent : un nouvel invité peut être à une autre distance. Une zone réglable n'apporte pas de bénéfice établi dans le cadrage actuel ; un succès AF ne garantit pas la netteté de tout un groupe. | **Conserver l'existant ; extension à différer. Moyen.** |
| Torche continue / flash photo | Torche : les quatre ; flash : photo/photomaton, rendu irrégulier possible en GIF | CameraX `hasFlashUnit`, `enableTorch`, `ImageCapture.flashMode` ; disponibilité sur la caméra sélectionnée à vérifier | Torche désactivée par défaut, commande propriétaire. Consommation, chauffe, reflets et confort à observer ; le flash peut ajouter un délai et diverger de l'aperçu. Ne remplace pas forcément une lumière externe diffuse. | **À confirmer ; troisième piste facultative, torche seule en premier. Faible à moyen.** |
| Vitesse / ISO manuels | Réduire le flou en photo/photomaton/GIF ; vidéo plus contraignante | Camera2, capacités et plages du capteur à lire ; le mode Pro Motorola n'en est pas la preuve pour notre session | Désactiver l'exposition automatique impose de gérer ensemble vitesse, ISO et lumière ; risque de bruit ou sous-exposition, interaction avec l'anti-scintillement. Pas de panneau Pro à ajouter sans problème observé. | **À différer. Moyen à élevé.** |
| Objectif plus large pour les groupes | Les quatre si le recul manque | Plage de zoom minimale et caméras exposées à vérifier ; le maximum numérique 20× ne répond pas à cette question | Objectif physique distinct et zoom inférieur à 1× sont deux chemins possibles, sans garantie. Bords déformés, cadrages et réglages à reprendre ; changement de caméra potentiellement nécessaire. | **À confirmer seulement si besoin de recul. Moyen.** |
| HDR / nuit / flou de portrait / retouche | HDR éventuellement utile aux photos en contre-jour ; nuit peu adaptée aux invités mobiles ; portrait délicat pour groupes/détourage | Extensions constructeur conditionnelles ; dépendance absente ; aucune extension constatée sur le Razr | Disponibilité par caméra/mode à vérifier. La documentation limite les extensions à aperçu/photo, sans vidéo : compatibilité avec notre session complète non acquise. Capture potentiellement plus lente ; traitements visage/fond pouvant gêner le rendu PC. | **À différer ; aucun remplacement de session maintenant. Élevé.** |
| Stabilisation / cadence vidéo / ralenti | Vidéo ; intérêt faible pour une borne fixe, ralenti différent du livre d'or avec audio | Support et combinaisons non établis par les seules qualités annoncées | Recadrage ou contraintes supplémentaires possibles ; cadence élevée moins favorable en salle sombre. Aucun lien démontré avec notre limite de définition actuelle. | **À écarter du prochain lot. Moyen à élevé.** |
| RAW / Ultra-Res / fusion anti-yeux fermés | Éventuel gain spécialisé sur photo, faible pour les sorties actuelles | JPEG 12,6 MP déjà obtenu ; aucun accès confirmé à Ultra-Res ou Group Shot ; RAW non exploité par notre chaîne | Fichiers et transfert plus lourds, développement RAW ou fusion nouveaux ; latence et risques sur les mouvements. Ne pas promettre les traitements Motorola. | **À écarter du prochain lot. Élevé.** |
| Panorama / macro / pose longue / timelapse / double caméra | Peu adaptés au portrait de groupe et au livre d'or actuels | Modes de l'application constructeur ou pipelines spécifiques, sans intégration actuelle | Parcours différents, participants mobiles, attente ou cadrage inadaptés ; aucun manque courant identifié. | **Hors périmètre actuel.** |

## Ordre proposé après clôture du lot actuel

1. **Anti-scintillement dans les réglages organisateur** : exposer uniquement les
   modes réellement disponibles, conserver Auto par défaut, mémoriser le choix et
   le réappliquer aux sessions suivantes. Rendre l'état lu depuis la caméra visible.
2. **Couleurs et luminosité stables pendant une séquence** : option photomaton/GIF
   désactivée par défaut, verrouillage après adaptation à la scène et libération
   systématique. Ne pas promettre la stabilité de l'éclairage lui-même ni étendre
   d'emblée à la vidéo. Si un verrou manque, ne pas annoncer un verrouillage complet.
3. **Torche d'appoint facultative**, seulement si disponible et utile à la préparation.
   Priorité inférieure aux deux précédentes ; ne pas ajouter simultanément un
   système de flash automatique, un mode Pro et une sélection d'objectifs.

Ce sont des choix techniques de suite, **pas des fonctions livrées**. Conserver
les réglages hors du parcours invité, la sortie authentifiée, les traitements PC
et le choix webcam/smartphone. Les commandes Camera2 doivent être regroupées pour
ne pas écraser les autres options ; conserver les réglages persistants lors des
réouvertures, mais ne jamais restaurer un verrou temporaire d'une ancienne prise.
Utiliser l'interopérabilité de la version 1.6.2 déjà installée, sans importer des
exemples d'API 1.7 ni changer de bibliothèque pour ce lot.

## Validation limitée au nouveau lot

L'analyse documentaire ne nécessite ni compilation ni nouvelle série de prises.
Lors de l'implémentation, lire uniquement les capacités nécessaires sur la caméra
active ; aucune demande de relevé matériel n'est nécessaire avant cela.

Vérifications automatiques utiles : valeurs admises selon les capacités,
mémorisation et restauration de l'anti-scintillement, début/fin/annulation/erreur
de séquence pour les verrous, absence d'écriture pendant un enregistrement.
Compiler une fois le lot cohérent. Ensuite, regrouper un essai court sous
l'éclairage réel (Auto puis 50 Hz si disponible) et une bande/GIF avec variation
modérée du décor ; vérifier retour en automatique pour l'invité suivant. Ajouter
la torche à cette même séance seulement si elle a été développée. Ne pas répéter
les orientations vidéo, les mesures de définition ou les essais déjà confirmés.

## Références techniques officielles

- [Commandes CameraX : point, exposition, zoom et torche](https://developer.android.com/media/camera/camerax/configuration).
- [Capacités Camera2 : modes et verrous disponibles](https://developer.android.com/reference/android/hardware/camera2/CameraCharacteristics).
- [Requêtes Camera2 : anti-scintillement, exposition et balance des blancs](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest).
- [Interopérabilité Camera2CameraControl](https://developer.android.com/reference/androidx/camera/camera2/interop/Camera2CameraControl).
- [Extensions : modes conditionnels et limites des usages](https://developer.android.com/media/camera/camera-extensions).

Les références expliquent les mécanismes généraux. Le relevé déjà transmis et le
code du dépôt constituent les preuves propres à notre appareil et à notre
application ; aucune nouvelle observation matérielle n'a été réalisée pour cette analyse.
