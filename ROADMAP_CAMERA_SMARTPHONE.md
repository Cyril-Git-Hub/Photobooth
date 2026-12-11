# Roadmap — caméra smartphone pour le photobooth

Document de suivi vivant. Les statuts et décisions seront mis à jour au fil des jalons.

## Terminologie — événement, 11 décembre 2026

Décision utilisateur : le photobooth doit servir aussi bien en journée qu'en
soirée, pour anniversaires, mariages, salons ou autres animations. Le terme
générique retenu dans le produit est **événement**. Les mentions « soirée » dans
les anciens lots et citations de ce document sont historiques.

- Nouveau : libellés PC/Android harmonisés pour la préparation, le démarrage/la
  clôture, le suivi, l'historique, les messages d'erreur et les indications aux
  invités. Les nouveaux noms proposés sont « Événement du … ». Les messages
  génériques des thèmes livrés et du diaporama utilisent également ce terme.
- Les thèmes, profils, fonctions de préparation et de consultation existaient
  déjà : ce lot change le vocabulaire. Aucun renommage des noms saisis ou des
  événements enregistrés, ni des fichiers `soirees.sqlite3`, `profils-soiree.json`
  et dossiers `soiree_*` / `hors-soiree_*`. Pas de migration ou déplacement des
  médias ; les anciens accès et clients restent compatibles.
- Guides PC/Android actualisés. Vérifications : 25 tests Python ciblés et
  6 sous-tests réussis, notamment recherche du nouveau nom par défaut et
  conservation des anciennes données ; compilation syntaxique et contrôle des
  espaces réussis. APK compilé hors ligne, SHA-256
  `4C3A6C8066E5A1DF83DCE0B4797DCD4D2DF70E888C200D0B8EC4BE6EA08CB91A`.
  Installation tentée : `ZY22L96JQX` absent des appareils connectés et autorisés ;
  cet APK n'est donc pas installé. Utiliser le script d'installation habituel une
  fois le téléphone reconnecté, sans désinstaller l'application.
- Aucun nouvel essai photo/vidéo requis pour ce renommage. Relancer le PC pour
  charger les nouveaux libellés ; les titres d'événements déjà enregistrés restent
  tels que nommés par leur propriétaire.

## Reprise prioritaire — 11 décembre 2026

### Complément livré — suppression des fiches et tri PC

- Nouveau après le lot invités : suppression d'une fiche depuis PC et Android,
  avec confirmation. Retrait de la base visible, des groupes et de l'événement
  actif ; conservation des listes closes, médias et envois. Suppression logique
  avec migration additive SQLite, sans effacement de l'historique. Les listes
  encore implicites sont figées avant le retrait. Une fiche supprimée ne peut
  plus être modifiée ou ajoutée à un événement avec son ancien identifiant.
- Un import strictement identique ne réactive pas la fiche ; il reste possible
  de créer manuellement une nouvelle personne. Recherche et compteurs excluent
  les fiches supprimées. Les gardes d'accueil/révision/administration restent
  applicables. Aucune suppression de photos, vidéos ou événements ajoutée.
- Nouveau PC : en-têtes du tableau invités en texte foncé sur fond clair ; clic
  sur Personne, Mail ou Dans l'événement pour trier, second clic pour inverser.
  Tri de tous les résultats avant pagination, avec sélection par identifiant.
  Actions personnes et groupes sur deux lignes pour garder les boutons lisibles.
- Vérifications ciblées : 20 tests et 6 sous-tests réussis dans
  `tests/test_guest_directory.py`, dont six nouveaux tests couvrant suppression,
  conservation de l'historique, migration, import, refus des écritures invalides,
  tri global et confirmation/sélection dans l'interface PC. Contrôle des espaces
  réussi. APK compilé hors ligne (BUILD SUCCESSFUL), SHA-256
  `FB0AE39CE29A94B306372E495C74CD73FA87E7543F52293124A749E2E066B4E3`.
  Installation tentée : `ZY22L96JQX` absent des appareils ADB connectés/autorisés,
  donc APK non installé. Ce statut remplace celui de l'APK du lot ci-dessous.
- À observer uniquement après mise à jour : affichage/tri PC et confirmation de
  suppression Android, dans le contrôle regroupé des nouvelles interfaces.
  Aucun nouvel essai photo/vidéo demandé. Relancer le PC pour charger le code.

### Lot livré — invités, groupes et événements

Demande utilisateur : terminer le périmètre événements avec une base d'invités
réutilisable, des groupes d'invités et l'association de ces groupes aux événements,
avant de développer la gestion de contenus depuis le téléphone. Ce lot est
développé sur PC et Android ; le lecteur de tableur existant n'est pas présenté
comme nouveau. L'utilisateur autorise SQLite et la création/édition des fiches,
groupes et listes depuis les deux interfaces.

- Existant vérifié : lecture des fichiers invités XLSX/XLS/ODS (nom, prénom,
  pseudo, mail, sexe), sélection des invités et correction de leurs adresses sur
  PC. Ces parcours lisaient une liste globale ; ils utilisent désormais la liste
  propre à l'événement actif lorsque la base a été alimentée.
- Nouveau : tables SQLite dans `data/soirees.sqlite3`, avec identifiants stables
  par personne, groupes multiples et listes d'événements sans doublon de fiche.
  Le mail n'est pas l'identifiant et peut être partagé ou absent. Aucun tableur
  n'est nécessaire après import ou première création de fiche.
- Modèle réalisé : une fiche réutilisable par invité ; un invité peut appartenir
  à plusieurs groupes ; un groupe peut être utilisé pour plusieurs événements.
  Un événement réunit ses groupes sans afficher plusieurs fois la même fiche.
- Nouveau : ajouter/exclure individuellement un invité pour un
  événement, sans devoir modifier un groupe partagé ou créer un groupe provisoire.
  Employer un identifiant interne stable par personne, et non son adresse mail :
  une adresse peut manquer, changer ou être partagée par plusieurs personnes.
- Import facultatif XLSX/XLS/ODS depuis le PC, ou import de la liste configurée PC
  depuis Android. Seules les lignes strictement identiques dans tous leurs champs
  sont ignorées ; aucune fusion sur nom/mail seuls. Une fiche identique créée
  manuellement reste une personne distincte, sans fusion automatique. Le fichier
  source n'est ni modifié ni supprimé. Tant que la base n'est pas alimentée, la
  liste historique reste utilisée. La première création/import active la base ;
  importer la liste existante pour conserver tous ses contacts dans la sélection.
- Fonctionnement réalisé : groupes servant à composer la liste d'un événement,
  puis liste propre à cet événement. Les changements ultérieurs d'un groupe ne
  doivent pas réécrire silencieusement les participants d'un événement passé.
  Les corrections/ajouts explicites pour l'événement actif sont possibles à
  l'accueil. Les corrections de fiche se répercutent dans cet événement et les
  futures sélections, sans réécriture des listes closes ni des envois déjà créés.
- Nouveau PC : **Administration → Événements → Invités, groupes et liste**, aussi
  disponible depuis Réglages. Recherche paginée (20 fiches), création/édition,
  affectation à plusieurs groupes, création/renommage/suppression de groupe,
  filtrage par groupe/participants, composition par groupes ou toute la base,
  ajout/retrait individuel. Supprimer un groupe conserve personnes et listes.
- Nouveau Android : **Admin → Invités, groupes et liste**, mêmes services PC et
  fonctions principales ; import du fichier configuré sur le PC. Les données
  nominatives ne sont envoyées que lors de l'ouverture d'une page de recherche,
  pas dans le suivi automatique. Éditeurs privés fermés en quittant l'Admin ou
  en arrière-plan. Pages et saisies bornées ; réponses JSON bornées à 256 Kio.
- La préparation d'événement sur PC/Android propose toute la base ou les groupes
  retenus. La liste est matérialisée dans la transaction de démarrage, avec
  vérification de révision. Anciennes préparations/anciens clients compatibles.
  Gardes d'accueil et d'administration PC, absence de rejeu automatique et refus
  des écritures périmées conservés. Aucune suppression de photos, vidéos ou
  événements depuis le téléphone. Les médias récupérés restent exclus du Git.
- Vérifications : 14 nouveaux tests de base/services/interface PC/parcours invités et 2 sous-tests
  réussis. Total ciblé avec invités/tableurs, événements, profils, bibliothèque et
  administration : 82 tests et 30 sous-tests réussis. Trois attentes anciennes
  des tests tableur ajustées au lecteur déjà présent (terme tableur, pseudo, sexe),
  sans annoncer ces capacités comme nouvelles. Compilation syntaxique et contrôle
  des espaces réussis. APK final compilé hors ligne, SHA-256
  `8B68700A2F7FA7DB5A2F623C42D9C616A1CA13968071B4212D98FFA7E751EA14`.
  Installation tentée : `ZY22L96JQX` absent d'ADB, APK non installé.
- À observer après installation et relance du PC : un contrôle regroupé de
  création/correction de fiche Android, groupes, choix de groupes au démarrage et
  liste visible aux invités. Pas de nouvelle série de prises photo/vidéo,
  d'éclairage ou d'exposition. Aucun test matériel de ce lot déclaré effectué.
- Fin de lot demandée : consigner ce qui est livré, ce qui existait et les seuls
  contrôles appareil encore nécessaires. L'utilisateur fera ensuite son commit
  avant d'ouvrir une nouvelle conversation. Ne pas créer de commit à sa place sur
  cette seule demande. Fournir à ce moment un prompt de reprise autonome pour le
  lot fonds/défis, incluant la lecture de cette roadmap, la conservation des
  modifications locales, les choix produit, les validations déjà obtenues, les
  reports, les fichiers utiles et l'absence de séries de tests matériels répétés.

### Suite reportée après les invités — gestion des contenus depuis Android

Réflexion utilisateur après le passage au terme événement : pouvoir alimenter
les thèmes et composer les défis depuis le téléphone, sans modifier manuellement
`defis.json` ni copier les images dans les sous-dossiers. Sujet consigné comme
proposition de développement après le lot invités/groupes/événements ; ce relevé ne signifie pas que les
interfaces sont réalisées ni que le périmètre détaillé est déjà validé.

- Priorité proposée : administration propriétaire Android, interface PC dans un
  second temps. Réutiliser la connexion administrateur existante ; le PC conserve
  les contenus des thèmes. Aucun lien avec les téléphones invités ou la publication
  Store, qui restent reportés.
- Premier lot proposé : choisir un thème existant et une catégorie de fonds,
  ajouter des images depuis le sélecteur Android (photos, captures d'écran, images
  téléchargées depuis un navigateur), aperçu avant import et classement paysage
  ou portrait. Réutiliser `themes/<thème>/fonds/<catégorie>/Portrait` pour les
  variantes portrait ; distinguer thème global et catégorie de décors dans l'UI.
  Prévoir la création d'une catégorie sans demander de chemin PC à l'utilisateur.
- Lot suivant proposé : composer un défi (titre, consigne, format, orientation,
  décor choisi/aléatoire/fixe et image modèle facultative), aperçu récapitulatif,
  puis ajout dans le `defis.json` du thème. Préserver les catégories, références
  de dossiers, profils d'accessoires et champs avancés déjà saisis manuellement.
  Édition/désactivation des contenus existants à cadrer avec cette interface.
- Partage Android « Partager → Photobooth » depuis une galerie ou un navigateur :
  amélioration possible ensuite ; l'import d'images déjà enregistrées ne nécessite
  pas cette extension. Pas de récupération automatique d'URL ou de page web prévue.
- Services PC communs et validations pour les futures interfaces : vérifier les
  fichiers et dimensions, éviter les écrasements, écrire le JSON avec sauvegarde
  et contrôle de révision. Application aux prochaines sélections invitées à
  l'accueil, sans changement de contenu au milieu d'une prise.
- Périmètre distinct de la bibliothèque de résultats : aucune suppression de
  photos, vidéos ou événements depuis le téléphone. Les comptes, réglages de
  chemins et partage Drive restent sur le PC. Les éventuelles suppressions de
  contenus de thèmes ne sont pas incluses dans cette proposition initiale.
- Les lots précédents sont développés. Leur rendu réel et la récupération après
  redémarrage restent à observer sans répétition des essais déjà validés ; l'APK
  du renommage événement est compilé et attend la reconnexion du téléphone pour
  installation. Aucun blocage logiciel nouveau n'a été établi pour ouvrir ce sujet.

L'objectif est désormais de livrer des **fonctions utilisables**, en enchaînant
plusieurs changements cohérents. Les sections antérieures et le journal ci-dessous
sont historiques : leurs listes de tests ou de décisions ne sont pas un ordre de
s'arrêter. Avant chaque fonction, vérifier le code pour éviter de refaire ce qui
existe ; conserver les modifications locales présentes dans le dépôt.

### Ce qui existe déjà

- Razr comme caméra pour les photos, le photomaton, les GIF et le livre d'or ;
  choix de la webcam conservé. Le portrait et le paysage vidéo sont disponibles ;
  les fichiers enregistrés dans les deux orientations et leur audio ont été
  constatés sur le Razr. La définition mesurée reste limitée (540 × 960 portrait,
  768 × 432 paysage avec le meilleur profil essayé), sans FHD promis.
- Mode photobooth et sortie par authentification Android déjà confirmés ;
  indications de prise existantes. L'activation qui démarre automatiquement la
  connexion et les réglages d'exposition/mise au point sur Android sont développés,
  mais pas encore vérifiés sur l'appareil.
- Administration mobile propriétaire déjà présente : appairage, soirée active et
  démarrage/fin, réglages usuels, fonctions invitées et suivi des files. Il ne faut
  pas la reconstruire ni présenter ces éléments comme de nouvelles fonctionnalités.

### Priorités fonctionnelles de la reprise

**Ordre corrigé après précision utilisateur : terminer la reprise actuelle avant
les options caméra supplémentaires.** Le point 5 est une étude préparatoire,
pas le prochain chantier avant la réalisation fonctionnelle des points 1 à 3.
Ces fonctions sont développées ; après correction et validation du blocage
photobooth, l'utilisateur autorise la suite. Les observations restantes du lot
précédent ne sont pas déclarées validées par cet accord. Le Razr est l'appareil
de référence actuel ; aucune nouvelle fonction ne
doit dépendre de sa marque ou de son modèle. Un téléphone de remplacement doit
pouvoir conserver les fonctions de base. L'usage futur avec les téléphones des
invités reste l'objectif à préparer, sans lancer maintenant ce chantier reporté.

| Périmètre actuel | État au 11 décembre 2026 | Reste pour la clôture |
| --- | --- | --- |
| 1 — Bibliothèque soirées/photos/vidéos | Développée, vérifications ciblées et compilation réussies, APK installé ; fonctionnement global accueilli favorablement ; lecture GIF animée validée par l'utilisateur | Recherche, navigation entre pages et zoom sans confirmation individuelle consignée ; pas de nouvelle demande de répétition |
| 2 — Gestion courante PC/Android | Comparaison documentée dans `android-camera/ADMINISTRATION.md` ; manques retenus développés | Pas de manque fonctionnel identifié dans le périmètre retenu ; comportement des actions ajoutées pas intégralement confirmé sur appareil |
| 3 — Préparation, connexion, accès photobooth | Développé ; photobooth et sortie authentifiée déjà confirmés | Derniers parcours et rendu ouvert/fermé, démarrage automatique de connexion et indication « Développement en cours… » à confirmer, sans refaire les anciennes validations |
| 4 — Définition vidéo | Investigation bornée terminée sans gain ; variante retirée | Aucun nouvel essai prévu sans piste solide |
| Suivi d'usage | Relevés énergie/température reçus, pauses comprises | L'endurance réelle en soirée n'est pas déclarée validée ; observation en usage normal, sans batterie de tests imposée |

**Après le retour « test ok next » sur les GIF :** les développements du périmètre
retenu sont livrés ; aucun manque fonctionnel supplémentaire n'est identifié dans
la comparaison PC/Android. L'analyse caméra et les lots retenus (anti-scintillement,
stabilité par séquence, torche, flash) sont également développés. Les validations
appareil restent celles explicitement consignées, sans les étendre à toutes les
conditions d'éclairage ou tous les modèles. Cette clôture du développement ne
constitue pas une validation complète de soirée ni de tous les anciens jalons.

La prochaine étape de développement demande désormais un choix de périmètre :
les téléphones des invités, la tablette et la publication sont encore reportés.
Ne pas lever ces reports sur la seule instruction de poursuivre. Les observations
d'usage encore ouvertes se recueillent en utilisation normale, puis les éventuels
blocages concrets sont corrigés.

**Choix suivant confirmé : profils de préparation.** L'utilisateur maintient
les téléphones des invités et la publication pour plus tard ; la tablette tactile
comme interface invitée reste également en vue et reportée. Il autorise les
profils réutilisables, en commençant par le déroulement de la soirée, puis les
réglages caméra dans une tranche suivante. Voir le lot ci-dessous.
Ne pas fabriquer de nouveaux développements ou redemander les mêmes essais pour
remplir cette attente. Les anciens jalons et les échecs de suite générale signalés
plus bas ne sont pas tous résolus : ils ne permettent pas d'annoncer l'intégralité
du projet terminée, ni ne justifient un chantier général de fiabilisation ici.

**Choix suivant confirmé : personnalisation par soirée.** Après les profils et la
récupération des originaux, l'utilisateur autorise une soirée nommée, associée à
un thème déjà installé et à un profil facultatif. Réutiliser les thèmes existants,
sans nouvel éditeur de thème ni visuels spécifiques dans cette première tranche.
Le démarrage applique le thème et le déroulement après récapitulatif ; le rappel
caméra reste explicite et séparé. La consultation d'une ancienne soirée ne doit
pas appliquer ses réglages. Voir le lot ci-dessous.

1. **Consultation des soirées et des médias depuis Android.** Examiner les écrans
   et services PC existants, puis compléter l'administration mobile avec l'historique
   des soirées et une consultation pratique des photos et vidéos associées, en
   lecture seule. Prévoir des listes et aperçus adaptés au téléphone et la lecture
   vidéo si les fichiers et l'architecture existante le permettent. Le PC reste
   responsable des fichiers ; aucune suppression ni modification des médias ou des
   soirées depuis le téléphone. Si une partie existe déjà, la compléter plutôt que
   la recréer.
2. **Gestion courante mobile.** Comparer les réglages et actions réellement utiles
   disponibles sur le PC avec l'administration Android existante ; implémenter les
   manques courants compatibles avec les décisions ci-dessous, en réutilisant les
   services et validations PC. Afficher clairement les valeurs enregistrées et les
   effets immédiats ou différés. Ne pas transférer comptes mail, dossiers, partage
   Drive ou suppressions vers le téléphone.
3. **Application Android de soirée.** Améliorer les parcours réels de préparation,
   état de connexion et accès rapide au mode photobooth, ainsi que la lisibilité sur
   téléphone ouvert et Razr fermé, à partir de l'interface actuelle. Conserver la
   sortie par authentification système ; le mode actuel protège l'interface de
   l'application mais n'est pas un mode kiosque Android complet.
4. **Qualité vidéo Razr — piste close pour l'instant.** La dernière variante sans
   flux photo n'a pas amélioré les 540 × 960 portrait. Le profil précédent est
   rétabli. Ne pas relancer des variantes de session ni des mesures de définition
   sans élément nouveau solide.
5. **Fonctions photo du smartphone — analyse réalisée le 11 décembre 2026.**
   La [synthèse et la comparaison](android-camera/ANALYSE_FONCTIONS_CAMERA.md)
   distinguent les fonctions déjà développées, les modes Motorola et les accès
   possibles pour notre application. Pistes pour après la clôture de la reprise :
   anti-scintillement, verrouillage temporaire exposition/couleurs pour photomaton
   et GIF, torche facultative. Après l'accord de poursuivre, l'anti-scintillement
   et la stabilité par séquence sont développés (voir les lots ci-dessous) ;
   la torche puis le flash photo sont également livrés et validés sur l'appareil.
   Utiliser
   les API Android standard et les capacités du téléphone connecté, avec retour
   au fonctionnement automatique si une option manque, sans dépendance au Razr
   ni reprise des essais de définition vidéo.

Les détails d'interface et les choix techniques ordinaires sont à trancher de façon
autonome. Ne poser une question que si une décision produit importante ne peut pas
être déduite des préférences ci-dessus. La tablette, le multi-smartphone invité et
la publication sont reportés.

### Fonctions photo du smartphone — cadrage et résultat de l’analyse

**Reprise après validation du blocage photobooth.** L'utilisateur confirme le
correctif EADDRINUSE et autorise la suite. Premier développement réalisé :
anti-scintillement portable, dans les réglages organisateur de la caméra.
Le lot suivant développe exposition/couleurs par séquence, après l'accord de
poursuivre ; la torche est ajoutée dans un troisième lot distinct ci-dessous.

#### Personnalisation par soirée — 11 décembre 2026

- Nouveau sur PC et Android : **Démarrer une nouvelle soirée** ouvre la préparation
  avec un nom personnalisable (80 caractères), les thèmes existants du PC et un
  profil facultatif. Sans profil, le déroulement enregistré sur le PC est conservé.
  Les modifications de formulaire Android non enregistrées ne sont pas incluses.
- Affichage du déroulement retenu, puis récapitulatif nom/thème/profil et clôture
  éventuelle de la soirée courante avant confirmation. Annuler ne modifie aucun
  choix. Le démarrage exige l'accueil sans prise/vidéo en attente ; les requêtes
  fondées sur une ancienne soirée, des réglages modifiés ou une ancienne révision
  de profil sont refusées. Aucun rejeu automatique de cette action.
- Le thème et le déroulement sont enregistrés ensemble dans la configuration PC.
  L'application actualise l'accueil, l'affichage de capture, les sons, les réglages
  mail et le diaporama. Les thèmes et profils existaient déjà : leur création et
  leur contenu ne sont pas une nouveauté. Aucune commande caméra automatique ;
  utiliser le rappel caméra des profils si souhaité, comme auparavant.
- Nouveau : l'historique de soirée conserve le thème (identifiant/nom), une copie
  du profil retenu et les valeurs de déroulement au démarrage. Une modification
  ultérieure du profil ne réécrit pas cet historique. Le thème est référencé, ses
  fichiers ne sont pas dupliqués ni figés. Ces choix décrivent le démarrage, pas
  une trace de tous les réglages modifiés pendant la soirée.
- Consultation des choix dans l'onglet Soirées PC, le suivi Android et la liste
  des soirées Android ; sélectionner une ancienne soirée n'applique rien. Migration
  additive SQLite ; anciennes soirées conservées avec choix non consignés, sans
  attribution inventée. Photos, vidéos, classements de fichiers et suppressions
  inchangés. Les anciens clients restent compatibles avec le démarrage simple.
- Vérifications : 12 nouveaux tests Python et 6 sous-tests réussis ; 37 tests
  existants ciblés et 22 sous-tests réussis (profils, bibliothèque, administration).
  Cas couverts : choix et application, absence de profil, copie historique stable,
  annulation/confirmation PC, anciennes bases, refus d'état périmé, erreurs disque
  et compensation des réglages après échec de commit SQLite. Compilation syntaxique
  et contrôle des espaces réussis. APK compilé hors ligne et installé avec données
  conservées sur `ZY22L96JQX`, SHA-256
  `A7A9D99C9ABAA1218B8C60F747D4EA9616CAA7E25BC11706914E475B9A16DA60`.
- Reste à observer après relance du PC : préparer une soirée nommée depuis Android
  avec un thème et un profil existants, confirmer, puis consulter ses choix sur PC.
  La création réelle de soirée et son rendu visuel n'ont pas été déclenchés par
  l'agent sur le matériel. Aucun nouvel essai photo/vidéo ou d'exposition demandé.
  Tablette tactile invitée, téléphones des invités et Store restent reportés.

#### Récupération des originaux non reçus — 11 décembre 2026

- Après le retour utilisateur positif sur les profils, lot suivant : récupération
  des médias finalisés après fermeture/redémarrage de l'application Android.
  Les reprises Wi-Fi dans une même session existaient déjà et ne sont pas une
  nouveauté. La tablette tactile invitée, les téléphones des invités et le Store
  restent reportés ; aucune nouvelle investigation sur la définition vidéo.
- Nouveau : les prochaines prises distantes terminées restent dans l'espace
  privé Android jusqu'à confirmation PC. Les originaux JPEG sont confirmés après
  leur enregistrement, les MP4 après leur transfert vers le fichier local.
  Une confirmation réseau perdue conserve une copie récupérable supplémentaire.
  Le cache de reprise courant ne libère ses fichiers reçus qu'après ses lecteurs.
- Nouveau : PC → Administration → Caméra → **Récupérer les médias du téléphone**.
  Liste datée des photos/vidéos en attente, sélection, transfert en arrière-plan,
  arrêt entre fichiers et ouverture du dossier `recuperations-smartphone`.
  Aucun rattachement automatique à une soirée, montage reconstitué, envoi ou
  suppression de résultat PC ; aucune commande de suppression ajoutée sur Android.
- Transferts bornés, taille et signature vérifiées, écriture synchronisée avant
  confirmation. Fichier PC existant différent refusé ; copie identique reconnue
  sans remplacement. Identifiants opaques, jeton caméra et session exigés pour
  consulter/télécharger/confirmer ; anciens APK signalés comme incompatibles.
- Limite de 128 fichiers temporaires ; une nouvelle prise est aussi refusée si
  les fichiers conservés occupent déjà 1 Gio. Une prise peut dépasser ce seuil,
  contrôlé au démarrage de la suivante. Aucun original non reçu évincé pour
  faire de la place : récupération PC nécessaire. Les prises déjà temporaires
  avant cette mise à jour ne sont pas migrées ; un MP4 non finalisé au moment
  d'un arrêt brutal reste hors de ce mécanisme.
- Vérifications : 84 tests Python ciblés et 13 sous-tests réussis ; 17 tests JVM
  réussis (conservation après redémarrage simulé, accusés, quota, cache, transfert,
  écoute réseau). Ouverture et mise à jour du nouveau dialogue PC vérifiées hors
  écran ; compilation syntaxique et contrôle des espaces réussis. APK compilé et
  installé avec conservation des données sur le Razr `ZY22L96JQX` ; SHA-256
  `F129D839ED1BD37BC92D13E409EEDDBE2A714395D48F011477B3CA12CBB2C95C`.
  Lecture sur appareil : capacité de récupération annoncée, liste vide valide,
  refus HTTP 409 sans session. Aucune prise ni modification de média déclenchée.
- À observer sur appareil : une prise finalisée dont le transfert est interrompu,
  puis sa récupération PC après relance Android. Relancer le PC pour charger le
  nouveau code. Cette manipulation complète n'a pas été exécutée sur le matériel ;
  ne pas répéter l'ensemble des essais photo/vidéo, profils et éclairage déjà faits.

#### Réutilisation et sauvegarde des profils — 11 décembre 2026

- Nouveau, depuis le PC : Administration → Réglages → Profils de préparation →
  **Réutiliser les profils**. Menu pour dupliquer le profil sélectionné, exporter
  ce profil ou tous les profils, et importer un fichier de profils.
- La duplication crée une copie nommée du contenu enregistré (déroulement et
  caméra éventuelle), avec de nouveaux identifiants ; elle ne capture pas les
  valeurs PC courantes et n'applique rien. Les fonctions de création, mise à jour,
  association et rappel existaient déjà et ne sont pas présentées comme nouvelles.
- Import en ajout seulement, après confirmation du nombre de profils et liste
  détaillée des noms. Les noms en conflit sont renommés « (importé) », puis
  « (importé 2) », en conservant la limite de 60 caractères. Nouveaux identifiants
  et révisions à l'import ; aucun profil existant écrasé. Si la liste change entre
  aperçu et confirmation, l'import est refusé pour permettre une nouvelle revue.
- Format JSON du catalogue existant, borné à 64 Kio et trente profils ; liste
  stricte des champs validée intégralement, y compris les réglages caméra.
  Aucun compte, chemin, connexion ou média ajouté au format. Écriture atomique,
  sans modification partielle en cas de quota, fichier invalide ou erreur disque.
  L'export refuse de remplacer le catalogue en cours d'utilisation par la borne.
- Les opérations d'ajout exigent l'accueil, comme la gestion des profils existante.
  La configuration PC et la caméra ne changent pas. Les profils ajoutés deviennent
  visibles dans Android à l'actualisation habituelle ; import/export restent sur
  le PC, sans nouveau droit d'accès mobile aux fichiers.
- Vérifications : 34 tests Python ciblés et 29 sous-tests réussis, dont dix nouveaux
  tests de transfert/duplication et d'interface PC. Compilation syntaxique réussie.
  Aucun code Android modifié : pas de compilation/réinstallation APK ni nouveau
  test matériel. Relancer le PC pour charger cette mise à jour ; les nouveaux
  parcours de fichiers restent à observer dans l'usage normal, sans essai imposé.
- Retour précédent consigné : « laisses tomber ça fonction maitenant » sur
  l'exposition. Investigation close à la demande de l'utilisateur ; ne pas
  rouvrir ni redemander les mêmes essais sans nouveau défaut signalé.

#### Exposition sélectionnée et zoom Android — 11 décembre 2026

- Retour utilisateur sur le lot caméra : les autres options semblent fonctionner,
  l'exposition ne semble pas enregistrée et le zoom n'est pas trouvé. Le rappel
  d'exposition et le zoom ne sont donc pas déclarés validés sur appareil.
- Code constaté : le zoom était réglable depuis le cadrage et l'administration
  PC, mais n'avait pas de commande locale Android. L'exposition avait un curseur
  et un bouton Appliquer ; l'association au profil utilisait seulement sa valeur
  appliquée, et ignorait une sélection non encore appliquée.
- Nouveau : panneau zoom dans Caméra → Réglages de l'objectif, avec curseur dans
  les limites réelles, bouton Appliquer et retour à 1×. Aucun choix d'objectif ni
  condition de marque. Réutilisation des commandes CameraX et préférences existantes.
- Correction du cas de sélection seule : l'association au profil depuis Android
  inclut les curseurs zoom/exposition non encore appliqués. La sélection est
  distinguée de la valeur appliquée, conservée lors d'une simple réouverture des
  réglages, effacée au rappel du profil et à la reconstruction de caméra.
  Les réponses réseau de réglages continuent à exposer les valeurs de la caméra,
  sans annoncer une sélection locale comme appliquée. Les associations depuis le
  PC continuent à lire les valeurs du téléphone ; aucun changement Python.
- Compilation Android réussie et quatorze tests JVM ciblés réussis (trois sur
  l'exposition sélectionnée, trois sur l'échelle de zoom, huit profils caméra).
  Aucun test Python relancé : aucun code Python modifié. APK prêt :
  `android-camera/app/build/outputs/apk/debug/app-debug.apk`, SHA-256
  `7AE9E334557D45EB3ED09281FC8FFDC09C916C4B3E47222C595BFD0B49B6DD80`.
  Installation tentée puis refusée par le script : le téléphone ZY22L96JQX n'est
  plus présent parmi les appareils ADB connectés et autorisés. Ce nouvel APK
  n'est donc pas déclaré installé ni vérifié sur l'appareil.
- Suite après précision utilisateur : l'exposition avait bien été appliquée
  avant l'association. Le correctif des sélections non appliquées n'explique donc
  pas à lui seul ce retour. Lecture ciblée : profil PC à −0,6667 EV, téléphone et
  préférence Android à +1,5 EV. Reproduction bornée du rappel sur l'appareil :
  indice −4 demandé, renvoyé et relu (−0,6667 EV), les cinq réglages confirmés,
  aucun refus ; exposition initiale +1,5 EV rétablie et relue ensuite. Aucun
  cliché ni éclair déclenché. Aucun défaut de stockage/rappel reproduit par ce
  contrôle ; vérifier le parcours de mise à jour du profil avant de conclure.
  Le bouton de mise à jour du déroulement conserve l'association caméra, tandis
  que l'action Associer les réglages caméra remplace cette association.
  Téléphone reconnecté ensuite : l'APK `7AE9E334…49B6DD80` est installé et lancé
  avec succès, sans effacement des données. Cela confirme l'installation du zoom
  local et du correctif des sélections ; le rendu du nouveau contrôle reste à
  observer en usage normal.
- Pas de redémarrage PC requis pour ce correctif Android seul. Après mise à jour,
  seul le parcours exposition sélectionnée → association caméra → rappel et le
  nouveau contrôle zoom restent à observer, sans nouvelle photo/vidéo.

#### Profils caméra et éclairage — 11 décembre 2026

- La correction de mise à jour directe du déroulement est validée par le retour
  utilisateur « test ok, next ». Ne pas refaire ce contrôle aux prochains lots.
- Nouveau : associer à un profil existant les réglages caméra confirmés, puis les
  rappeler depuis Android ou le PC. Cinq valeurs portables : zoom, correction
  d'exposition en EV, anti-scintillement, flash photo et préférence de stabilité
  des séries. Aucun modèle, identifiant de caméra, adresse ou jeton dans le profil.
  Les commandes individuelles existaient ; elles sont réutilisées.
- Stockage dans le fichier de profils PC existant, comme objet `camera` facultatif.
  Les anciens profils sans caméra restent lisibles. Mettre à jour le déroulement
  conserve la caméra associée ; il faut une action explicite pour la remplacer.
- Deux actions claires : **Appliquer le déroulement** et **Rappeler la caméra**.
  Cette séparation évite de prétendre à une application atomique entre PC et
  téléphone. Le rappel caméra ne démarre pas de soirée ni de mode photobooth et
  ne change pas la source webcam/smartphone. Le PC fait ses lectures/commandes
  caméra hors du fil Qt ; Android les exécute localement après autorisation HTTPS
  propriétaire du PC (accueil, valeurs et révision inchangées).
- Adaptation aux capacités : zoom borné, EV convertis au pas d'exposition du
  téléphone et bornés, options absentes ramenées à Auto/OFF, bilan des adaptations
  et refus. Les étapes sont séquentielles, les réglages concurrents et captures
  refusés pendant le rappel ; une reconstruction de caméra interrompt les étapes
  restantes. Aucune nouvelle tentative automatique après coupure réseau.
- La torche reste strictement manuelle : ni mémorisation ni commande par les
  profils. Si elle est allumée/en attente, le rappel d'un flash actif est omis,
  avec indication de l'éteindre manuellement. Aucun changement de flux vidéo,
  aucune dépendance au Razr, aucun nouveau test de définition.
- Vérifications : 37 tests Python distincts réussis sur profils, bibliothèque et
  interface PC (24 profils dont six nouveaux tests caméra/client/interface,
  onze bibliothèque et deux administration), plus 22 sous-tests ; le parcours
  HTTPS existant est étendu à l'association/autorisation caméra. Douze tests JVM
  ciblés réussis (huit nouveaux pour capacités, EV, torche, refus et interruption ;
  quatre pour les modifications directes du déroulement).
- Compilation Android réussie ; APK installé et lancé sans effacer les données.
  SHA-256 : `E5699569E3F53A667332EEF6F3C2A8B44871704CC6B59F20EE2E18F1870601B1`.
  Lecture sur appareil : `cameraProfileSupported=true`, aucun rappel en cours,
  anti-scintillement confirmé. Aucun réglage, éclair ni capture déclenché par
  cette lecture ; le rappel physique n'est pas déclaré validé.
- Relancer le PC puis refaire l'appairage Admin. Seul essai nouveau à regrouper :
  associer la caméra à un profil, changer un réglage puis le rappeler et constater
  la valeur retrouvée/le bilan. Pas besoin de nouvelle photo ni de vidéo ; ne pas
  redemander les validations des anciens parcours.

#### Correction mise à jour des profils Android — 11 décembre 2026

- Retour utilisateur : le reste du lot profils fonctionne, mais modifier les
  poses ou le décompte puis mettre directement à jour le profil conserve les
  anciennes valeurs. Précision confirmée : modification depuis Android, sans
  enregistrement préalable de chaque rubrique. Le premier comportement exigeait
  cette étape et ne correspondait pas au parcours attendu.
- Correction : création et mise à jour prennent désormais les modifications des
  formulaires Android. Les champs laissés intacts utilisent les dernières valeurs
  PC connues ; les lectures silencieuses ne remplacent pas les saisies. La
  confirmation montre le contenu réellement enregistré. Aucun enregistrement de
  rubrique préalable requis ; appliquer le profil à la borne reste une action
  distincte. Le format des profils existants ne change pas.
- API : `values` facultatif pour `profileCreate` / `profileUpdate`, strictement
  validé ; `expected` reste l'état PC connu, contrôlé séparément. Les anciens
  clients sans `values` restent compatibles. Les gardes d'accueil et de révision
  du profil restent actives. Aucun changement de média ni de caméra.
- Vérification Python : 18 tests profils et quinze sous-tests réussis, dont
  sauvegarde directe des poses/décompte, relecture après recréation du service,
  application du profil révisé, absence d'application lors de l'enregistrement,
  refus des valeurs invalides et parcours HTTPS avec contenu modifié.
- Compilation Android réussie et quatre tests JVM ciblés réussis : saisies
  poses/décompte incluses, champs intacts conservés depuis les valeurs PC récentes,
  enregistrement d'une rubrique sans perdre les autres saisies et nouveau point
  de comparaison après actualisation/application. APK installé et lancé sans
  effacement des données. SHA-256 :
  `700D4561FA0FAED4E0110B9030FB0CF32C38252F403BA5D11C85EEA05E204007`.
  Relancer le PC puis refaire l'appairage Admin est nécessaire pour accepter
  le contenu des champs envoyé par le nouvel APK.
- Seul parcours restant à observer sur appareil : modifier poses/décompte, mettre
  directement à jour le profil puis l'appliquer et constater les valeurs rappelées.
  Les validations précédentes des autres fonctions ne sont pas à recommencer.

#### Profils de préparation — déroulement, 11 décembre 2026

- Nouveau : création depuis les valeurs enregistrées, mise à jour et changement
  de nom d'un profil, comparaison de tous les réglages (différences mises en
  évidence) et application depuis le PC ou l'administration Android. PC :
  Administration → Réglages → Profils de préparation ; Android : Admin →
  Profils de préparation. La mise à jour remplace explicitement le contenu par
  les réglages courants, après confirmation. Aucun formulaire Android non
  enregistré n'est implicitement capturé.
- Contenu de cette tranche : décompte, nombre de poses, délai entre poses,
  miroir, décor dans l'aperçu, activation/volume des sons, fonctions invitées
  (GIF, Casting, livre d'or, mail, sauvegarde, diaporama). Réglages individuels
  et API propriétaire existaient déjà ; seuls les profils et leurs parcours
  de comparaison/rappel sont nouveaux.
- Stockage sur le PC dans `profils-soiree.json`, dans le dossier de données
  existant ; trente profils au maximum, noms uniques de 1 à 60 caractères.
  Aucun compte, secret, dossier, identifiant de connexion, soirée active ou
  choix d'écran/caméra n'est enregistré dans un profil. Aucun média modifié.
- Création, mise à jour et application à l'accueil uniquement, avec contrôle
  des valeurs courantes et de la révision du profil au moment de la commande.
  Le blocage existant des écritures mobiles pendant l'administration PC est
  conservé. Pas de nouvelle tentative automatique d'une écriture réseau perdue.
- Application de tous les réglages dans un seul remplacement atomique de
  `config.ini`, sauvegarde `.ini.bak`, conservation des commentaires et valeurs
  hors profil. Refus préalable si la sauvegarde doit être activée sans dossier
  configuré. Réutilisation des mises à jour des services son/mail/sauvegarde/
  diaporama ; aucun démarrage automatique de soirée ou du mode photobooth.
- Vérifications : 90 tests Python distincts réussis (85 profils/configuration/
  bibliothèque/interface PC, quatre réglages administrateur existants et un
  parcours HTTPS supplémentaire), plus douze sous-tests. Quatorze nouveaux tests
  de profils au total : persistance, comparaison PC, conflits, occupation,
  refus de valeurs et identifiants invalides, échecs disque sans application
  partielle, fichier corrompu préservé, garde de sauvegarde et accès HTTPS.
  Compilation Android réussie ; APK installé et lancé sans effacer les données.
  SHA-256 : `64FB65DDE1F13E035811DE5915EE32A449FB4B831067D15622C62CE294B5F776`.
- À observer dans un parcours regroupé : après relance PC et nouvel appairage
  Admin, créer un profil, modifier un réglage puis comparer/appliquer le profil
  depuis Android et constater le rappel sur le PC. Aucune capture nécessaire.
  Le rendu tactile Android n'est pas déclaré validé par la compilation.
- Suite prévue : réglages caméra/éclairage dans les profils, avec contrôle des
  capacités du téléphone et sans allumage automatique de la torche. Cette partie
  n'est pas implémentée dans la tranche de déroulement.

#### Consultation animée des GIF — 11 décembre 2026

Complément de la priorité bibliothèque : les GIF existaient dans les listes et
les aperçus, mais leur consultation Android affichait seulement une image fixe.

- Nouveau : lecture en boucle dans le lecteur propriétaire, avec pause/reprise.
  Précédent/Suivant et retour à la liste conservent leur fonctionnement existant.
  Quitter le lecteur ou changer de média retire l'animation et annule le transfert.
- Le PC fournit le GIF original par la route HTTPS propriétaire `/file`, désormais
  ouverte aux MP4 et GIF uniquement. Les contrôles de session, chemins et plages
  sont conservés ; aucune écriture ni suppression de média ajoutée.
- Transfert limité à 16 Mio et décodage limité à quatre millions de pixels par
  image, hors du fil d'interface. Si l'animation ne peut pas être consultée, ou si
  le PC n'a pas encore été redémarré avec ce code, l'aperçu fixe reste disponible
  et explicitement indiqué. Aucun lecteur externe ni nouvelle dépendance.
- Vérification serveur : 11 tests ciblés réussis, dont transmission exacte d'un
  GIF à deux images, type MIME, plage partielle, refus d'écriture et révocation.
  Compilation Android réussie ; APK installé et lancé sans effacer les données.
  SHA-256 : `42718B4298F3C60DB51F00F9C2778F8D7B04174C1D243593A3625A8F81C1AAD7`.
  Lecture native via Movie, disponible dès Android 8 (minimum du projet), sans
  dépendance de bibliothèque ; API dépréciée depuis Android 9 mais toujours
  disponible, utilisée ici pour un lecteur commun aux versions prises en charge.
  Référence : [API Android Movie](https://developer.android.com/reference/android/graphics/Movie).
- Retour utilisateur : « test ok next » après l'essai proposé de lecture et
  pause/reprise d'un GIF existant. Consultation animée considérée comme validée
  sur l'appareil utilisé ; ne pas redemander cet essai sans régression pertinente.
  Redémarrer l'application PC reste nécessaire après installation de cette mise
  à jour sur un autre poste pour activer la nouvelle route GIF.

#### Lot flash photo — 11 décembre 2026

Demande utilisateur après validation de la torche : exploiter aussi l'éclair du
téléphone pendant les prises. Fonction distincte de l'éclairage continu déjà livré.

- Nouveau : **Flash photo**, dans Caméra → Réglages de l'objectif. Désactivé par
  défaut, À chaque photo si unité de flash présente, Automatique seulement si le
  mode AE correspondant est annoncé. Choix mémorisé par caméra, validé et restauré
  à chaque reconstruction ; valeur incompatible ramenée à Désactivé. Pas de
  condition Motorola/Razr et aucune promesse de flash sur un appareil non équipé.
- Applicable aux photos et aux poses photomaton/GIF, pas aux vidéos. Le flash et
  la torche ne s'activent pas ensemble ; un message indique le réglage à désactiver.
  Les modifications sont refusées pendant une prise, une série ou une vidéo.
- Avec le flash actif, les verrous de stabilité AE/AWB sont suspendus pour laisser
  CameraX mesurer avant l'éclair. La préférence de stabilité reste enregistrée et
  reprend effet sans flash ; l'interface indique le fonctionnement automatique.
  Hors séquence verrouillée, les surcharges AE/AWB sont supprimées, en conservant
  l'anti-scintillement, pour ne pas entraver la mesure du flash.
- La torche et la stabilité de séquence existaient et sont déjà validées par
  l'utilisateur. Elles sont réutilisées ici, pas présentées comme nouvelles.
  Aucun changement Python ni nouvelle variante de définition vidéo.
- Compilation réussie et 20 tests JVM ciblés réussis : six nouveaux pour le flash,
  six torche et huit séquence. Ils couvrent les capacités, les choix mémorisés
  incompatibles, les valeurs CameraX, la suspension des verrous avec flash et
  l'exclusion avec la torche. Aucun test Python relancé pour ce lot Android seul.
- APK installé et lancé sans effacement des données. Lecture sur téléphone : flash
  disponible, Auto annoncé, modes off/auto/on, Désactivé relu dans ImageCapture,
  torche éteinte, aucun verrou de séquence actif, anti-scintillement Auto confirmé,
  aperçu récent. Aucun éclair ni prise déclenché automatiquement.
  SHA-256 : `658F4087A720CDD21DAF20031873E205DC5CA50E17E0E7CE128EABBB8AF2EC28`.
- Retour utilisateur : « test ok continu » après l'essai proposé À chaque photo,
  éclair et rendu, puis retour Désactivé. Flash photo considéré comme validé sur
  l'appareil utilisé ; ne pas redemander cet essai. Ce retour ne valide pas tous
  les éclairages du mode Auto ni tous les appareils. Aucun redémarrage du PC
  requis pour ce lot.

#### Lot torche d'appoint — 11 décembre 2026

- Nouveau : commande **Torche d'appoint** dans Caméra → Réglages de l'objectif,
  hors mode invité. Disponibilité lue par CameraX sur la caméra active, sans
  dépendance au Razr, à Motorola ou à une plage de puissance présumée. Si elle
  manque, la commande est désactivée et les captures restent disponibles.
- Éteinte par défaut, choix limité à la session courante et non enregistré sur
  disque. Réapplication après ouverture lors des reconstructions photo/vidéo et
  des reprises de caméra ; extinction demandée à la fermeture de l'application.
  Les confirmations anciennes sont ignorées après changement de liaison.
- État réel observé via CameraX, distingué de la demande et de sa confirmation.
  Un refus conserve l'état connu et ne prétend pas allumer ou éteindre la lampe.
  Modification manuelle refusée pendant une prise, une finalisation vidéo, une
  série ou une application d'anti-scintillement. Aucune nouvelle écriture réseau.
- Le correctif EADDRINUSE, l'anti-scintillement et la stabilité par séquence sont
  déjà présents et conservés ; ce lot ajoute seulement la torche. Aucun changement
  Python ni reprise des profils vidéo. Compilation et six tests JVM ciblés réussis :
  caméra non équipée, état observé distinct de la demande, refus pendant occupation/
  pause, restauration après reconstruction et rejet des réponses anciennes,
  refus matériel sans faux état, extinction/retour éteint à la prochaine session.
- APK installé et lancé sans effacement des données. Lecture sur téléphone :
  torche disponible, caméra ouverte, demande désactivée, état réel `off`, aucune
  commande en attente ni erreur ; anti-scintillement Auto confirmé, aucun verrou
  de séquence actif, aperçu récent. Aucun allumage ni capture déclenché à distance.
  SHA-256 : `955027029DA67F8E668CCA510A79D86B7E2DD9E04BFECA978CA50BBC3494AA4B`.
- Retour utilisateur : « test ok on continu » après l'essai proposé
  d'allumage/extinction et d'aperçu. Torche considérée comme validée sur l'appareil
  utilisé ; ne pas redemander cet essai aux lots suivants sans régression pertinente.
  Ce retour ne valide pas tous les éclairages ni d'autres modèles de téléphone.
  Aucun redémarrage du PC requis pour ce lot Android uniquement.

#### Lot stabilité des photomatons et GIF — 11 décembre 2026

- Nouveau : option **Stabiliser couleurs et luminosité du photomaton/GIF** dans
  Caméra → Réglages de l'objectif, désactivée par défaut, enregistrée par caméra.
  Elle est proposée seulement si AE_LOCK et AWB_LOCK sont tous deux disponibles ;
  aucune dépendance au modèle ou au constructeur. La photo unique, la vidéo et
  la mise au point gardent leur fonctionnement habituel.
- Le PC identifie chaque série et sa dernière pose. Android attend brièvement
  que l'exposition et la balance des blancs soient adaptées à la scène avant de
  les verrouiller ; en cas de non-convergence ou de refus, la série continue en
  automatique. Les réglages d'anti-scintillement sont conservés dans les mêmes
  requêtes Camera2. Zoom/exposition et réglages propriétaire ne changent pas en
  cours de série.
- Libération après dernière pose, erreur, annulation et sortie d'écran ; expiration
  après 90 secondes sans demande de pose si le PC ou le réseau disparaît.
  Après expiration, une reprise peut continuer en automatique. Les libérations
  anciennes ne touchent pas la série suivante ; une annulation antérieure à la
  première requête empêche un verrouillage tardif. Aucun verrou n'est persisté.
- Compatibilité : capacité annoncée dans `/status`, champs de réglage facultatifs,
  ancien APK utilisé en captures ordinaires. L'identifiant de session de la
  première pose reste figé pour la série et ses reprises, afin de refuser une
  continuation incorrecte après redémarrage du téléphone.
- Vérification PC : 79 tests Python ciblés et 10 sous-tests réussis, dont six
  nouveaux contrôles de protocole de série, reprises, ancien APK, libération,
  dernière pose et photo simple. Huit tests JVM de séquence réussis, dont
  annulation précoce/en attente, fin/erreur, expiration, reprise automatique,
  libération ancienne et confirmation tardive ; les suites ciblées anti-scintillement
  et serveur passent aussi lors du premier ensemble. Compilation finale réussie.
- APK final installé et lancé sans effacement des données. Lecture sur téléphone :
  protocole de séquence annoncé, deux verrous pris en charge, option désactivée,
  aucune série active ni verrou détenu, anti-scintillement Auto confirmé, aperçu
  récent. Aucun photomaton, GIF ou vidéo déclenché automatiquement.
  SHA-256 : `54427F56380C56E1D1474A711774267CB2AE11F8CCF42A806E05B4A9CB5EC6EB`.
- Retour utilisateur : « c'est ok » après l'essai regroupé demandé (option activée,
  photomaton ou GIF, cohérence des poses et photo suivante). Ce parcours et le
  retour à l'automatique sont considérés comme validés sur l'appareil utilisé.
  Ne pas redemander cet essai aux lots suivants sans régression pertinente.
  Ce retour ne valide pas séparément tous les éclairages, les deux modes
  photomaton/GIF, les scénarios d'interruption ou d'autres modèles de téléphone.
  Pour une installation ultérieure, ce lot nécessite l'APK mis à jour **et la
  relance du PC**.

#### Lot anti-scintillement — 11 décembre 2026

- Nouveau : choix **Auto / 50 Hz / 60 Hz** dans Caméra → Réglages de l'objectif,
  selon les modes annoncés par la caméra active. En l'absence de réglage manuel,
  le téléphone garde ses réglages habituels et la capture reste disponible.
- Choix enregistré après confirmation CameraX, pour l'identifiant local de la
  caméra ; capacités relues et choix revalidé après chaque reconstruction de
  session, y compris le passage photo/vidéo. Les valeurs incompatibles reviennent
  à Auto ou aux réglages du téléphone. Aucun cas particulier par marque/modèle.
- Modification refusée pendant une prise/finalisation vidéo ou photo. Les options
  sont absentes du mode invité ; les nouveaux champs de lecture du protocole
  sont facultatifs pour les anciens PC. Les réglages zoom/exposition/mise au point
  existaient déjà ; ni leurs fonctions ni le correctif EADDRINUSE ne sont de
  nouvelles réalisations de ce lot.
- Quatre tests JVM ciblés réussis : choix selon les capacités, valeur mémorisée
  devenue incompatible, absence du mode automatique, restauration des fréquences
  disponibles. Compilation APK réussie. Première lecture sur le téléphone après
  installation : Auto/50/60 annoncés, Auto confirmé, aucun réglage en attente,
  aperçu récent ; aucune capture ni modification de l'éclairage imposée.
- APK final compilé puis installé et lancé, données conservées. Nouvelle lecture
  de l'état final : `antiBanding=auto`, `antiBandingPending=false`,
  `antiBandingApplied=true`, `antiBandingDeviceDefault=false`, aperçu récent.
  SHA-256 : `DE9E0C11959AB46512F856A91397C217B473F0F49C10BE300097AEFD327ADB74`.
  Aucune modification Python, aucun nouvel appairage Admin nécessaire pour
  utiliser ce réglage local de caméra.
- Reste à observer lors d'un usage normal : effet réel de 50/60 Hz sous l'éclairage
  utilisé et rendu du sélecteur. Ce réglage ne garantit pas la disparition de
  tous les scintillements LED. Aucun essai vidéo ou d'orientation déjà validé
  n'est demandé à nouveau.

Ajout demandé par l'utilisateur le 11 décembre 2026. Objectif : identifier les
capacités Android qui apporteraient un bénéfice visible aux invités ou
faciliteraient la préparation d'une soirée, avec un effort de développement
raisonnable. **Analyse réalisée** dans
[ANALYSE_FONCTIONS_CAMERA.md](android-camera/ANALYSE_FONCTIONS_CAMERA.md) ;
les autres options proposées ne sont pas encore développées ni confirmées sur appareil.
Cette étude a été réalisée trop tôt dans l'enchaînement ; elle reste en réserve
jusqu'à la clôture du lot actuel. Les observations Motorola sont des exemples et
des preuves locales, pas des exigences de compatibilité.

Exigence pour toute future option : détection sur la caméra active, présentation
des seuls réglages pris en charge, valeurs validées avec les plages du téléphone
connecté, absence d'option tolérée sans bloquer la prise, relecture des capacités
après changement d'appareil et repli automatique. Ne pas réutiliser aveuglément
les indices ou limites mémorisés pour un autre téléphone. Éviter les branches
par marque/modèle et toute dépendance à l'application photo du constructeur.

Le zoom, la compensation d'exposition et la mise au point sont déjà développés
dans le projet : les prendre comme base, sans les compter comme nouveautés.
La présence d'une option dans l'application photo Motorola ne garantit pas
qu'une application tierce puisse l'utiliser. Vérifier la disponibilité réelle
sur le téléphone connecté, les API CameraX/Camera2 et la version des bibliothèques du dépôt,
ainsi que les éventuelles fonctions réservées à Motorola.

Premières pistes à comparer, sans présumer de leur disponibilité :

| Piste | Intérêt à évaluer pour le photobooth |
| --- | --- |
| Verrouillage d'exposition et de balance des blancs | Garder une luminosité et des couleurs cohérentes entre invités et entre les poses d'une bande/GIF ; compléter l'exposition déjà réglable |
| Mise au point continue, zone de mesure et verrouillage du point | Adapter la netteté à une borne fixe, aux groupes et aux déplacements, en complément de la mise au point déjà présente |
| Anti-scintillement, vitesse d'obturation et sensibilité ISO | Réduire les bandes sous éclairage LED et le flou des invités en mouvement ; mesurer le compromis lumière/bruit plutôt que multiplier les réglages |
| Flash photo et éclairage continu | Évaluer leur utilité en salle sombre, la portée, le rendu des visages et la cohérence aperçu/photo ; comparer à un éclairage externe |
| Choix de l'objectif et cadrage | Examiner les objectifs réellement exposés aux applications tierces, dont un éventuel grand-angle pour les groupes ; distinguer changement d'objectif et zoom numérique |
| HDR et modes de faible lumière | Étudier le gain sur contre-jours ou salles sombres, le délai de capture, les mouvements et la compatibilité avec notre session et les traitements PC |
| Stabilisation et cadence vidéo | Priorité moindre sur support fixe ; vérifier le bénéfice réel, le recadrage et la compatibilité audio/aperçu, sans relancer la recherche de définition déjà close |
| Formats avancés, haute définition photo et traitements constructeur | Déterminer s'ils apportent quelque chose au résultat final et aux temps de traitement ; écarter les options lourdes ou propriétaires sans bénéfice pratique |

Livrable attendu : une synthèse courte indiquant, pour chaque option retenue,
son utilité en photo / photomaton / GIF / vidéo, ce qui existe déjà, l'accès
technique possible, le niveau de preuve sur le Razr, les contraintes de session,
le coût estimé et les conséquences sur le cadrage, la latence et le rendu PC.
Classer les pistes en « utile et faisable », « à confirmer » ou « à écarter »,
puis proposer au maximum deux ou trois premiers développements à fort intérêt.

Réutiliser les informations et capacités déjà relevées. Ne pas transformer
l'analyse en nouveau chantier de diagnostic ou en inventaire interminable.
Réserver les réglages techniques à l'organisateur, conserver le mode photobooth
protégé, le moteur PC et le choix webcam/smartphone. Regrouper les rares essais
matériels réellement nécessaires après la sélection des pistes ; ne pas refaire
les séries photo/vidéo déjà confirmées.

Sources initiales pour l'analyse :
[commandes CameraX](https://developer.android.com/media/camera/camerax/configuration)
et [extensions constructeur CameraX](https://developer.android.com/media/camera/camerax/extensions-api).
Leur existence dans la documentation ne confirme pas leur disponibilité ni leur
compatibilité avec notre session sur le Razr.

### Méthode de travail et validation

- Enchaîner les livrables compatibles sans attendre une validation à chaque étape.
  Ne pas remplacer un chantier fonctionnel par du diagnostic ou de la fiabilisation
  générale ; corriger les problèmes qui bloquent directement la fonction en cours.
- Faire les vérifications automatiques utiles aux modifications sans répéter celles
  déjà réussies sans raison. Regrouper compilation et éventuels essais matériels.
  Demander un essai à l'utilisateur uniquement s'il débloque la suite ou à la fin
  d'un lot fonctionnel cohérent ; préciser ce qui est nouveau et ce qui est attendu.
- Distinguer clairement développé, vérifié automatiquement et confirmé sur le Razr.
  Signaler les échecs pertinents sans prétendre qu'une suite complète est verte.
  Ne jamais annoncer un travail en arrière-plan après la fin de la réponse.

## Lot développé — bibliothèque Android et préparation, 11 décembre 2026

Les modifications locales préexistantes ont été conservées. La comparaison
détaillée PC / Android figure dans `android-camera/ADMINISTRATION.md`.

### Nouveau dans ce lot

- Bibliothèque Android en lecture seule : historique des soirées, pages de
  douze résultats, filtre photos/GIF ou vidéos, vignettes, photo agrandie et
  lecture vidéo avec commandes Android. Les GIF sont présentés en image fixe.
- API HTTPS de consultation propriétaire, distincte des opérations de réglage :
  identifiants de médias opaques, aucun chemin transmis, miniatures calculées
  hors du fil Qt et vidéos transférées par blocs. Les anciens dossiers vidéo
  sont lus sans migration ni modification des fichiers PC.
- Index des prochaines photos validées, y compris sans adresse mail, en
  complément de l'index historique par invité. Les photos historiques indexées
  restent disponibles. Les anciennes prises sans mail ne sont pas attribuées
  rétroactivement : un dossier par date peut regrouper plusieurs soirées.
- Relance mobile des mails en échec et sauvegardes en attente, en réutilisant
  les services PC ; sélection de l'écran de la borne parmi les écrans connectés,
  appliquée au prochain lancement, avec validation du choix précédemment lu.
- Récapitulatif des valeurs enregistrées qui n'écrase pas les formulaires ;
  aide à la préparation (classement actif, source caméra, redémarrage éventuel),
  accès direct Caméra → Admin et Admin → mode photobooth existant. L'état caméra
  distingue serveur disponible et aperçu réellement consulté. Le lecteur réduit
  sa hauteur selon l'écran disponible et ferme ses médias en arrière-plan.

### Déjà présent avant ce lot

Appairage propriétaire, démarrage/fin de soirée, réglages photo, son, veille,
détourage, fonctions invitées et source caméra au prochain démarrage, compteurs
mails/sauvegardes, mode photobooth et sortie par authentification Android.
Ces fonctions ont été réutilisées, pas recréées. Comptes mail, dossiers, partage
Drive, calibration et suppressions restent sur le PC.

### Vérifications automatiques de ce lot

- 55 tests Python distincts réussis sur les suites ciblées : 9 bibliothèque et
  gestion mobile, 44 fiabilité smartphone et 2 administration PC. Le parcours
  HTTPS vérifie l'authentification, les aperçus JPEG, le transfert partiel MP4,
  le refus des écritures de bibliothèque et la révocation. L'indexation réelle
  du parcours d'envoi sans mail est également couverte.
- Compilation syntaxique des six modules Python modifiés et `git diff --check`
  réussis. La suite Python générale n'a pas été relancée.
- `:app:assembleDebug` et `:app:testDebugUnitTest` réussis ; 14 tests unitaires
  Android réussis. Les premiers lancements ont rencontré les chemins Android du
  bac à sable et un déplacement de cache Gradle Windows ; la compilation locale
  autorisée hors du bac à sable a abouti.
- APK debug : `android-camera/app/build/outputs/apk/debug/app-debug.apk`,
  Après correction de signature décrite ci-dessous : 7 776 660 octets, SHA-256
  `e3cd0e55fd8f09fee2cdf25234af6ab1b0d729e7bb2f5e54aa724942b6c5cc1e`.

### Blocage photobooth — port déjà occupé, 11 décembre

Retour utilisateur : activation du mode photobooth impossible avec `EADDRINUSE`.
Inspection ADB : deux instances de `MainActivity` dans la même tâche, l'une
lancée par ADB et l'autre par le lanceur d'écran extérieur ; le port 8765 était
déjà en écoute. Le mode de lancement standard autorisait cette duplication.
Correction : réutiliser l'activité existante avec `singleTask`, sans condition
de marque ou de modèle. Le serveur lie et publie aussi sa socket sous le même
verrou que démarrage/arrêt, configure la réutilisation du port avant liaison et
ferme sa propre socket à la sortie, sans effacer celle d'un démarrage suivant.
Les demandes de démarrage déjà en cours sont ignorées par le bouton de connexion.
Vérifications : quatre tests JVM ciblés réussis (démarrage répété, arrêt immédiat
et reprise, remplacement d'instance, conflit réel puis reprise), APK final compilé
et installé avec `-r`, données conservées. Deux relancements ADB, dont un avec
les action/catégorie/drapeaux observés sur le lanceur extérieur, sont transmis à
l'activité existante : une seule entrée `MainActivity` constatée dans la tâche.
Le port 8765 écoute après la mise à jour ; aucune nouvelle erreur EADDRINUSE ou
exception fatale repérée dans les logs récents consultés. Après installation,
l'utilisateur confirme « test ok et validés » : le blocage d'activation photobooth
est considéré comme résolu. Ne pas redemander ce test à chaque lot suivant ni
en déduire une validation d'endurance ou de téléphones non essayés.
APK : SHA-256 `266EE82C9B094620F7ED4EEC2C337C1993DD3D900CB588D126BD35AEEAFC39A9`.
Référence : [modes de lancement Android](https://developer.android.com/guide/components/activities/tasks-and-back-stack).

### Correction d'installation du 11 décembre — signature et script

Le premier APK du lot avait été signé avec une nouvelle clé debug dans le cache
Android isolé. ADB a refusé la mise à jour avec
`INSTALL_FAILED_UPDATE_INCOMPATIBLE`. Le certificat de l'application installée
a été comparé à la clé `%USERPROFILE%\.android\debug.keystore` : correspondance
SHA-256 `a5f9dc32e7aea94323f8a5e70ac5ac976e57fef914b90d4c14d4757d7253bada`.
L'APK a été resigné avec cette clé d'origine, vérifié par `apksigner`, puis
installé avec `-r` et lancé avec succès sur le Razr, sans désinstallation ni
effacement des données. Cela confirme l'installation et le lancement, pas les
nouveaux parcours de bibliothèque sur appareil.

La configuration Gradle fixe désormais le choix de la clé debug du profil
utilisateur, indépendamment de `ANDROID_USER_HOME`, avec surcharge possible par
`photobooth.debugKeystore`. Le script d'installation conserve le détail ADB dans
ses erreurs et explique le refus de signature. Son analyse PowerShell et la
vérification Gradle `:app:validateSigningDebug` sont réussies ; le script corrigé
a effectué la mise à jour et le lancement avec succès.

### Retour utilisateur et indication de développement

L'utilisateur confirme que le lot installé fonctionne globalement bien. À sa
demande, le Razr affiche désormais « Développement en cours… » après une photo,
pendant son traitement, et pendant la finalisation/transfert d'une vidéo. Le
message est remplacé au résultat, entre les poses du photomaton, en cas
d'annulation ou d'erreur. Le repère `processing` utilise le canal existant ;
Android ne revient pas au cadrage au bout de trois secondes pendant ce traitement
(expiration de secours de 60 secondes si la connexion est perdue).
Vérification ciblée : 17 tests Python réussis sur les parcours capture et repères
photo/vidéo, dont trois nouveaux contrôles du repère de traitement.
APK compilé avec succès, puis installé et lancé sur le Razr avec la clé d'origine,
sans effacement des données. APK actuel : 7 731 641 octets, SHA-256
`fc3fa6d7431d50c7edbfbbe7a2b4ab21b3b4714b44d7ded30d5f0ffea73be761`.
Le PC doit être relancé pour émettre le nouveau repère ; l'affichage en situation
n'a pas été vérifié automatiquement sur le téléphone.

### Suite fonctionnelle — recherche et lecteur Android

La consultation de base (soirées, filtre photos/vidéos, vignettes et lecture
unitaire) existait déjà. Ce lot la complète sans changer le périmètre en lecture
seule :

- Recherche des soirées par nom/date et des médias par nom de fichier, combinée
  au filtre photo/vidéo, sur toutes les pages. Accents, casse, espaces, tirets et
  soulignements sont normalisés ; recherche limitée à 120 caractères. Le PC ne
  recherche ni ne transmet les chemins ou les adresses mail des invités.
- Lecteur plein écran, précédent/suivant au-delà des douze médias de la page,
  date et position visibles. Retour à la liste sans perdre recherche, filtre,
  page et défilement d'origine. Le retour aux soirées conserve leur recherche
  et leur page précédentes.
- Zoom photo par pincement jusqu'à 5×, déplacement, double toucher pour
  agrandir/ajuster et bouton Ajuster la photo. L'image reste l'aperçu 1600 pixels,
  les GIF restent en image fixe. Les vidéos réutilisent le lecteur existant.
- À chaque changement de média, arrêt du lecteur et suppression de son cache,
  annulation du transfert abandonné et rejet des réponses tardives. Les
  protections de session propriétaire et la sortie authentifiée du photobooth
  restent celles déjà présentes.

Vérifications Python ciblées : les 11 tests de bibliothèque réussissent, dont
la recherche avec accents, dates, filtres, pagination et accès HTTPS. Compilation
syntaxique des deux modules PC et vérification des espaces Git réussies. Les
modifications du lecteur sont compilées ; le zoom, le passage entre pages et le
rendu ouvert/fermé restent à observer sur le Razr lors d'un usage regroupé. Relancer le PC et
refaire l'appairage Admin après installation pour activer la recherche serveur.
Aucun essai de définition vidéo à refaire.

APK final compilé puis installé et lancé sur le Razr, sans effacement des données.
Le lancement et l'installation sont constatés ; les nouveaux gestes et parcours
de consultation ne sont pas déclarés confirmés sur appareil. APK : 7 869 671
octets, SHA-256
`BDF0F89A00392E975CCF344AA78414F23CB1DD0591B4CF6A521E5B9668E41A71`.

### Qualité vidéo et essai regroupé

**État après retour Razr du 11 décembre : piste close, variante retirée.** Le
journal confirme que la session sans flux photo a été utilisée (`flux photo=false`)
et que le MP4 obtenu reste à **540 × 960**, sans recadrage supplémentaire annoncé,
rotation 0°, durée 13 695 ms, audio présent, 6 790 996 octets. La session photo a
ensuite été restaurée. Il n'y a aucun gain de définition par rapport au profil
4:3 précédent : retour à ce profil avec ImageCapture, sans nouveau test matériel.
Le message « Développement en cours… » et les fonctions d'administration restent
présents. Aucune autre variante de session ni migration Camera2 n'est engagée.

Retour au profil précédent compilé, avec les cinq tests ciblés de sélection/repli
et restauration réussis. APK installé et lancé sur le Razr sans effacement des
données, sans refaire de capture. APK de retour : 7 859 409 octets, SHA-256
`0BA3795CDEBA5C6EDA28974EB1721B9A4E7E74220DB0D937CDA3F48098E64C35`.

La justification et les vérifications de la tentative retirée sont conservées
ci-dessous comme historique, et non comme prochaines actions :

Reprise courte demandée par l'utilisateur après le lot Android. Le code demande
déjà FHD puis HD/SD ; répéter ce choix ou retirer encore le Preview local ne
constitue pas une nouvelle piste. Un point concret reste exploitable : la session
vidéo invitée lie également `ImageCapture`, inutilisé pendant ce parcours, en
plus de Preview, VideoCapture et ImageAnalysis. La
[documentation officielle CameraX](https://developer.android.com/media/camera/camerax/architecture#concurrent-use-cases)
indique que certaines combinaisons de flux peuvent limiter la résolution.

Une seule variante est donc développée : retirer `ImageCapture` uniquement de
la session vidéo invitée, sans changer l'aperçu réseau/local, le profil source
4:3, le choix portrait/paysage ou l'audio. La session photo habituelle est
restaurée à la finalisation par `VideoSessionRebinder`, déjà présent. Si la
liaison échoue, retour au profil 4:3 avec photo déjà mesuré, puis au compatible.
La prise photo simultanée est indisponible pendant cette session vidéo, ce qui
ne retire aucune action du parcours invité. La sonde vidéo locale garde sa
session existante. Le journal de session indique si le flux photo est lié.

Cette réduction des contraintes ne prouve pas un gain sur le Razr ; aucune
nouvelle résolution obtenue n'est annoncée. Au prochain usage, comparer une vidéo
portrait au résultat précédent de 540 × 960 suffit pour une première décision.
Si aucun gain concret n'apparaît, arrêter cette piste sans enchaîner des variantes
de session, sans migration Camera2 ni nouveau chantier de diagnostic.

Vérifications de cette reprise courte : compilation APK réussie et 16 tests
unitaires Android réussis, dont quatre contrôles des profils/replis et trois de
la restauration de session. APK installé et lancé sur le Razr avec conservation
des données ; aucune capture ni mesure matérielle effectuée. APK actuel :
7 860 886 octets, SHA-256
`6485C86B0D54AA05C6A4ECF4C57144F0DAB0AABEA12B3E977BCF902C65FC49C4`.

Un seul essai de ce nouveau lot reste à faire sur le Razr, après mise à jour de
l'APK, relance du PC et nouvel appairage Admin : ouvrir une soirée et ses médias,
lire une vidéo avec son, consulter/enregistrer les réglages ajoutés et parcourir
Préparation → Photobooth sur téléphone ouvert puis fermé. Les anciennes séries
photo/vidéo, orientations et sortie authentifiée déjà confirmées ne sont pas à
recommencer systématiquement.

## Historique — état et suivis précédents

## Lot autonome préparé pour le prochain essai groupé

- Application Android : réglage local de l'exposition mémorisée et mise au point
  depuis l'onglet Caméra, hors prise ; entrée en mode photobooth et connexion
  automatique préparées dans le lot précédent. Le profil vidéo 4:3 le mieux
  mesuré reste le profil par défaut ; le FHD reste à étudier sur appareil.
- Parcours PC : « Souriez ! » remplace le 1 sur les écrans photo et vidéo, y
  compris l'écran de capture déporté ; le décompte vidéo est annulable et remet
  l'invité au cadrage. Le Razr reçoit l'invitation à regarder l'objectif à
  l'entrée ou au retour au cadrage vidéo.
- Après une annulation ou un délai dépassé, les tâches photo arrêtent les étapes
  suivantes dès que l'inférence en cours rend la main. Le classement d'une vidéo
  validée garde la prise en attente en cas d'échec d'écriture du classement.
  Une nouvelle demande de photo smartphone attend une éventuelle requête encore
  en cours ; les demandes abandonnées en attente ne sont pas exécutées.
- Le livre d'or webcam ignore les réponses tardives d'un enregistrement quitté,
  sans perturber un nouveau parcours ; les deux sources restent disponibles.
- Sauvegarde : quand elle est active mais que sa destination n'est pas encore
  configurée, les photos sont conservées en attente pour une destination future.
  Une désactivation explicite ne met pas de nouvelles photos en attente.
- Vérifications ciblées du lot : 155 tests Python et 5 sous-tests réussis, dont
  un MP4 webcam créé et relu avec vidéo et audio simulé ; APK
  debug compilé et tests Android réussis. Une suite Python générale exécutée en
  parallèle signale 18 échecs et 621 réussites (60 sous-tests réussis), notamment
  dans sauvegarde, mails, invités, diagnostic, documentation et mise à l'échelle.
  Les deux sous-tests de styles non mis à l'échelle repérés dans l'admin et
  l'aperçu, ainsi que l'échec de rattrapage de sauvegarde, ont ensuite été
  corrigés et revérifiés. Les autres écarts ne sont pas
  déclarés résolus ni attribués à ce lot sans analyse.
- Les modifications Android ci-dessus demandent une validation matérielle
  regroupée ; les résultats observés précédemment ne valident pas ce nouveau lot.

## Priorités retenues après le retour utilisateur

- Qualité vidéo : source CameraX 4:3 avec retour au profil précédent si la
  combinaison ne peut pas être liée. Le Razr a produit 540 × 960 en portrait et
  768 × 432 en paysage ; la recherche d'une meilleure définition reste ouverte.
- Parcours Android : mode photobooth, protection par authentification système,
  mise en avant de l'entrée en mode photobooth et messages d'état/alertes lisibles.
- Administration courante depuis Android : soirée, fonctions invitées, son,
  veille, détourage, source webcam/smartphone pour le prochain démarrage et
  options usuelles photo/photomaton. Les comptes mail, dossiers et partage Drive
  restent sur le PC. Les suppressions de photos, vidéos et soirées sont réservées
  au PC, selon le choix utilisateur.
- Tablette et compatibilité multi-smartphone restent reportées. Les contrôles
  matériels sont à regrouper ; les anciens points de reprise du journal sont
  historiques et ne doivent pas être redemandés individuellement.

## Résultats Razr : profil vidéo 4:3

Le 10 décembre, le profil 4:3 a produit 540 × 960 en portrait et 768 × 432 en
paysage, avec audio : amélioration par rapport aux 360 × 640 et 720 × 404
précédemment observés, sans atteindre le FHD. Le diagnostic indique des zones
vidéo pleines et une rotation à 0° pour ces deux fichiers. Sur 216 minutes
incluant des pauses et 232 relevés, le maximum thermique Android était 3/6,
la température batterie maximale 32 °C et 31 relevés sur 227 avec serveur actif
n'avaient pas d'image récente ; ces données ne prouvent pas une panne de l'aperçu
sur le PC ni une utilisation continue pendant 216 minutes.

Variante sans Preview local essayée ensuite sur le Razr : portrait 432 × 768 et
paysage 768 × 432, avec audio ; la photo suivante est bien reçue en 4096 × 3072.
Le portrait étant moins défini et le paysage inchangé, cette variante est retirée.
Le profil 4:3 avec Preview local, précédemment mesuré à 540 × 960 et 768 × 432,
est rétabli, avec repli compatible en cas d'échec. Le FHD reste ouvert : d'autres
modifications de session ne doivent pas être considérées comme une amélioration
sans mesure. Pas de nouvelle série d'essais demandée pour ce retour au profil déjà
essayé.

L'activation du mode photobooth démarre aussi la connexion caméra si elle est
arrêtée, puis active le mode après démarrage réussi. La sortie du mode conserve
le maintien de l'écran allumé tant que le serveur caméra fonctionne. Ces
ajustements sont développés mais pas encore validés sur le téléphone.

## Retour Razr du 10 décembre : vidéo, photo et interface

Le diagnostic transmis confirme trois vidéos finalisées avec audio (360 × 640,
720 × 404, puis 360 × 640) et une photo JPEG de 4096 × 3072 après les vidéos,
sans nouvelle erreur de restauration de session. La résolution vidéo reste
modeste et les dimensions seules ne valident pas le rendu visuel. Sur 25 min :
batterie branchée, 27 °C maximum, état thermique normal, un relevé sans image
récente sur 53 ; ce relevé ne suffit pas à caractériser une panne.

Le retour utilisateur signale un retard d'aperçu en photo après la vidéo, des
décors tronqués, un ralentissement PC après capture et des boutons persistants.
Le PC lit maintenant le flux smartphone indépendamment du traitement de l'aperçu ;
le cadrage photo paysage smartphone est harmonisé en 16:9 pour l'aperçu et le
JPEG traité (l'original reste intact). Le traitement de la photo smartphone
standard et avec cadre est déplacé hors du fil de l'interface ; les effets avec
masque virtuel ou accessoire conservent leur chemin existant. Les boutons du livre
d'or sont masqués pendant le décompte et la finalisation et le sélecteur de format
disparaît pendant l'enregistrement. Ces modifications PC demandent une validation
groupée en situation ; la fluidité réelle et le temps de développement complet
ne peuvent pas être déduits des seuls tests automatiques.

L'utilisateur a ensuite confirmé que le parcours était bien meilleur. Les
commandes photo ont été masquées pendant la prise et le développement, avec
une action d'annulation pour la photo et le photomaton ; les résultats tardifs
d'une prise annulée sont ignorés. Le défi danse conserve son annulation propre.

Suite du travail : le flux MJPEG Android respecte désormais le rectangle de
cadrage `ImageAnalysis` fourni par CameraX, pour que l'aperçu réseau corresponde
au champ vidéo négocié. Le diagnostic indique pour chaque orientation les
résolutions et rectangles CameraX ainsi que la rotation enregistrée dans le MP4 ;
les capacités complètes ne sont plus répétées à chaque changement de session.
Le mélange photo avec décor est calculé par bandes pour limiter les allocations
temporaires sur les JPEG haute résolution, sans modifier la formule. La qualité
vidéo effective n'est pas considérée comme améliorée avant mesure ; le rectangle
CameraX et la rotation aideront à distinguer résolution choisie et recadrage.

## Reprise du matin — lot 0.2.0-dev du 9 décembre 2026

Plusieurs étapes regroupées ont été développées pendant la session autonome.
Le rendu final sur le Razr et les parcours modifiés ne sont pas déclarés validés
sur appareil. Le détail d'installation est au début de `android-camera/README.md`.

| Chantier | Livrable |
|---|---|
| Design Android | Identité native commune : palette bleu/ardoise, cartes, navigation avec icônes et état sélectionné, écran caméra contrasté, boutons tactiles, aperçu arrondi, icône de lancement adaptative |
| Administration | État d'accès et motif de blocage visibles, durée restante, confirmations d'enregistrement, lecture silencieuse des états sans écraser les formulaires ; état relu avant une confirmation de soirée |
| Appairage PC | Compte à rebours réel du QR, état appairé, retrait du QR utilisé/expiré, réaffichage d'un QR inutilisé valide, dialogue défilant et QR redimensionné sans flou |
| Diagnostic soirée | Batterie/alimentation/température de batterie, état thermique Android et stockage ; nombre réel de connexions à l'aperçu ; diagnostic copiable et journal borné |
| Zoom PC | Un seul travailleur réseau et une demande en attente maximum ; navigation rapide ne permet plus à une ancienne commande de dépasser la réinitialisation suivante |
| Maintenance | Client HTTPS propriétaire extrait de l'interface, arrêt de sa connexion et protection des réponses tardives ; script Windows d'installation avec détection ADB/JDK et appareil explicite si plusieurs |
| Documentation | README réorganisé pour l'usage courant, puis l'installation initiale ; contrats caméra/admin mis à jour |

### Vérifications du lot

- APK debug compilé par Gradle, version `0.2.0-dev` / code `2`, paquet conservé `com.cyril.photobooth.cameraprobe`.
- Compilation syntaxique des modules Python concernés réussie.
- Analyse syntaxique du script PowerShell réussie ; il n'a pas été exécuté sur le téléphone.
- APK du lot du 9 décembre : 7 769 757 octets ; SHA-256 `5730f0deae86d861d66090c29f28a0b2ee28e5ae15427a1a04ff5bd5b8be8be1`. Le fichier debug a depuis été recompilé pour les lots suivants.
- Aucun test automatisé ajouté ou exécuté pendant ce lot ; aucune installation ni manipulation du Razr effectuée à distance.
- Les validations matérielles antérieures restent celles consignées dans le journal ; elles ne couvrent pas automatiquement cette version.
- La suite du widget zoom a depuis été adaptée au curseur et exécutée avec succès.

### Une seule reprise regroupée

1. Installer le nouvel APK avec `android-camera/tools/install_debug.ps1 -Launch`, relancer Python et générer un nouveau QR Admin.
2. Examiner l'interface ouverte/fermée, appairer, puis fermer l'administration PC ; le motif de blocage doit se mettre à jour. Enregistrer un réglage et constater sa confirmation.
3. Faire une prise photo en ajustant le curseur, quitter/revenir au cadrage pour voir 1×. Les nouveaux réglages d'activation et de détourage peuvent être contrôlés dans cette même séance, selon l'usage réel.

Il n'est pas demandé de refaire les séries de coupures réseau ou tous les formats.
L'endurance/chauffe reste une observation en conditions réelles à organiser.

### Choix à reprendre avec l'utilisateur

- Vidéo : l'utilisateur a choisi un sélecteur invité portrait/paysage avec portrait par défaut ; développé et à valider sur le Razr.
- Écran externe : invitation, décomptes, déclenchement et état vidéo facultatifs développés ; rendu et latence à observer lors d'un futur essai groupé.
- Administration : périmètre des opérations restantes (comptes mail, partage Drive, chemins, actions de suppression) ; les fonctions sensibles restent dans l'admin PC.
- Tablette : modèle/version du système nécessaires avant de choisir la solution de déport d'interface ; PC moteur conservé.
- Distribution : signature de version finale et politique d'installation/appairage des invités avant publication publique ; aucune publication ni changement d'identité du paquet.

Cette ancienne conclusion est remplacée par les priorités du 11 décembre en tête
de document : les décisions d'administration sont prises et le développement peut
continuer sans attendre un nouvel essai matériel.

## Objectif

Utiliser un smartphone Android comme caméra pilotée par le photobooth Python, en conservant l'interface, les séances et le pipeline photo existants. Le projet Android reste dans ce dépôt, mais possède son propre cycle de compilation Gradle et produit un APK installé sur le téléphone.

## Décisions actuelles

- Dépôt Git unique : photobooth Python et application Android versionnés ensemble.
- Premier appareil : Motorola Razr 60 Ultra (Android 16 selon le diagnostic utilisateur du 10 décembre 2026 ; Android 15 au début du projet).
- Première API caméra : CameraX. Camera2 ne sera étudié que si un besoin mesuré le justifie.
- Première étape isolée : sonde Android locale, sans réseau et sans modification du pipeline Python.
- Prototype actuel : commandes et fichiers par HTTP, aperçu MJPEG séparé ; WebSocket était envisagé au départ et reste une évolution éventuelle si un besoin le justifie. Contrat réel documenté dans `android-camera/PROTOCOL.md`.
- Aperçu actuel : analyse 640 × 360, JPEG qualité 55, environ 16 images/s observées ; H.264 reste une optimisation éventuelle.
- Les JPEG originaux sont conservés séparément des résultats traités.
- Une seule caméra active à la fois. L'appairage caméra des invités et le multi-smartphone sont différés ; le QR d'administration propriétaire est déjà implémenté et distinct.
- Source caméra configurable dans le `config.ini` : `webcam` (défaut) ou `smartphone`. L'URL réseau du smartphone est une option séparée ; elle ne bascule jamais implicitement le choix de caméra.
- L'APK propose caméra/connexion, administration propriétaire et diagnostic séparé ; la version 0.2.0-dev ajoute une identité visuelle native commune, encore à voir sur l'appareil.
- Razr fermé : capture validée par l'utilisateur après autorisation de transition sur l'écran externe Motorola. L'aperçu local absent ne bloque pas cet usage et n'est pas demandé sur l'écran externe.
- Animations facultatives sur l'écran externe des pliables compatibles : invitation à regarder l'objectif, décompte, déclenchement, état vidéo. Elles devront être synchronisées avec le PC et ne sont pas un prérequis caméra.
- Administration mobile propriétaire : l'application ouverte pourra administrer le photobooth, en complément de l'administration PC qui reste disponible. Le PC conserve l'autorité sur sa configuration et ses séances ; les mêmes validations et services Python devront servir aux deux interfaces.

## Jalons

| Jalon | Statut | Résultat attendu | Critère de sortie |
|---|---|---|---|
| 0. Préparer l'environnement Android | Terminé | Android Studio, SDK, JDK 21, Razr détecté par ADB | Projet compilable et APK installable sur le Razr |
| 1. Sonde CameraX sur le Razr | Terminé pour le prototype initial | Aperçu local, capacités Camera2 exposées, tailles JPEG, qualités vidéo, capture photo/vidéo et comparaison visuelle | CameraX répond au besoin photo initial ; endurance et chauffe suivies au jalon fiabilité |
| 2. Aperçu réseau | Validé sur le Razr dans les parcours photo/vidéo et les reprises testées | Flux MJPEG reçu et affiché dans l'interface Python | Fluidité acceptée pour le prototype ; endurance suivie au jalon 7 |
| 3. Protocole et transfert photo | Photo, multi-poses et récupération après coupure validées par l'utilisateur | Accès propriétaire par jeton mémorisé sur Android, commande photo HTTP, retour JPEG natif | Originaux conservés ; récupération des médias limitée à la session Android |
| 4. Intégration configurable aperçu/photo | Photo unique, photomaton 4 poses, GIF et choix en administration validés par l'utilisateur | Source webcam/smartphone appliquée au lancement, interface existante, original + rendu | Reprises testées validées ; endurance suivie au jalon 7 |
| 5. GIF par captures indépendantes | Validé sur le Razr via l'interface photobooth | Captures séquentielles, une par image, assemblage existant et originaux | Cadence/rendu acceptés par l'utilisateur ; ordre complet |
| 6. Livre d'or vidéo natif | Validé sur le Razr | Commandes start/stop, permission micro, transfert MP4, reprise de la revue existante | Vidéo et son validés auparavant ; nouveau choix portrait/paysage à valider sur Razr |
| 7. Fiabilité événementielle | Reprises Wi-Fi/veille et redémarrage Android avec renouvellement d'accès validés ; maîtrise des ressources en cours | Essai prolongé, chauffe, transferts avec mémoire bornée et erreurs de stockage | Reprise sans bloquer la borne, fichiers valides et ressources libérées |
| Réglages photo à distance | Validés par l'utilisateur sur le Razr | Réglages depuis l'administration, limites lues sur l'appareil, zoom/exposition mémorisés | Réglages fonctionnels ; zoom dans le parcours invité développé séparément |
| Zoom dans l'aperçu PC | Zoom natif et retour à 1× validés ; curseur et travailleur ordonné développés ensuite | Curseur tactile, icône de réinitialisation et retour 1× avant une nouvelle séance | Commande native existante ; zoom figé pendant décompte, GIF et photomaton |
| Application Android conviviale | Interface initiale validée ; nouveau design 0.2.0-dev compilé, à voir sur appareil | Navigation avec icônes, cartes, mode caméra compact, aperçu local facultatif, diagnostic séparé | Fonctionnement Razr fermé validé sur l'interface précédente ; nouveau rendu à contrôler |
| Administration depuis Android ouvert | Appairage et messages utilisés/validés ; extensions développées, à contrôler | HTTPS local/QR, soirées, son/décompte/veille, fonctions invitées et détourage ; suivi mails/sauvegarde | Écritures sérialisées ; administration PC conservée, accès distinct du rôle caméra ; nouveau rendu et actualisation à valider |
| Animations sur écran externe | Mode photobooth et sortie par empreinte confirmés par l'utilisateur ; remplacement du dernier chiffre corrigé | Animations optionnelles sur pliables compatibles, pas d'aperçu local requis | Synchronisation avec la séance PC sans modifier la capture ; fonctionnement standard sur les autres téléphones |
| 8. Compatibilité multi-smartphone | Différé | Appairage QR, capacités par appareil, tests multi-marques | Plusieurs modèles Android validés avant distribution aux invités |

## Jalon 1 — périmètre de la sonde

Projet indépendant dans `android-camera/`, compilé en APK debug et installé manuellement. Il ne contient pas encore de serveur réseau.

La sonde doit afficher l'aperçu de la caméra arrière, l'identifiant/logical camera, les tailles JPEG disponibles et choisies, les modes AF/AE utiles, les qualités vidéo proposées par CameraX, permettre une photo, démarrer/arrêter une vidéo et essayer une photo pendant la vidéo. Les fichiers restent dans l'espace privé de l'application et seront récupérés pour comparaison.

## Tablette comme interface invitée — évolution ultérieure

Le PC reste le moteur du photobooth, accessible en permanence pour l'administration, la gestion des deux écrans externes, les envois mail, les traitements et le stockage. Une ancienne tablette pourrait remplacer uniquement l'écran tactile destiné aux invités, par réseau local ou liaison filaire adaptée. Le Razr reste le périphérique caméra indépendant.

Étudier cette évolution après la partie Razr : relever le modèle et la version du système de la tablette, comparer une déportation de l'écran PyQt existant et une interface invitée web. Vérifier le tactile, la latence, le plein écran, la reprise de connexion et l'alimentation. Ne pas supposer que la tablette accepte une entrée vidéo USB/HDMI. L'administration PC reste disponible ; le rôle invité ne donne aucun droit administrateur. Aucun développement tablette dans la tranche actuelle.

## Ordre des évolutions d'interface

1. Zoom tactile dans le cadrage sur le PC, en réutilisant les commandes Android existantes.
2. Transformer l'interface de la sonde en application de soirée : état de connexion clair, écran compact compatible Razr fermé, configuration et diagnostic séparés. Le moteur caméra/réseau existant est conservé.
3. Extraire les opérations d'administration en services Python communs, puis exposer une API locale avec authentification propriétaire. L'APK ne modifie pas directement le config.ini du PC. Les effets différés (réglages au prochain lancement, par exemple) restent explicites.
4. Ajouter l'administration mobile pour le téléphone ouvert : d'abord les réglages usuels, puis les soirées et les outils d'administration selon leur utilité. Interface Android native ou interface web locale intégrée à l'application : choix à trancher lors de ce jalon. L'administration PyQt reste accessible ; on partage les règles et services, sans réécrire toute son interface.
5. Ajouter les animations d'écran externe après définition d'événements de séance envoyés par le PC. Cette option dépendra des capacités de chaque pliable et restera désactivable.

L'accès administrateur mobile sera distinct de l'accès caméra : installer ou appairer un téléphone invité ne doit pas lui donner les droits d'administration. Ouvrir les réglages mobiles devra aussi préserver l'usage caméra lorsqu'il reste nécessaire. La continuité caméra écran éteint n'est pas promise par la validation actuelle du Razr fermé.

## État d'implémentation intégré — 2026-12-09

- `config.ini` conserve la webcam comme source par défaut et propose `camera_source = webcam` ou `smartphone`. `smartphone_preview_url` reste distinct et ne change pas la source à lui seul.
- `CameraWorker` garde la webcam inchangée et peut recevoir le MJPEG du smartphone dans le même canal d'aperçu PyQt.
- `CaptureScreen` demande les photos smartphone hors du fil UI, puis applique le même pipeline Python (miroir, décor, détourages, cadres et accessoires). Les GIF et photomatons réutilisent leurs séquences existantes et demandent chaque photo séparément.
- Le JPEG reçu est gardé à l'identique sous `originaux/` auprès du rendu final.
- L'APK expose les commandes photo et vidéo natives, `/status` et un aperçu MJPEG. Les commandes média utilisent le jeton propriétaire et un identifiant de session Android ; l'appairage invité n'est pas implémenté.
- Compilation et installation faites depuis Android Studio ; l'utilisateur a confirmé la photo unique, le photomaton de quatre poses avec quatre originaux et le GIF par captures indépendantes depuis le photobooth.
- Le livre d'or utilise `POST /video/start` et `/video/stop`, l'audio autorisé sur Android, un arrêt automatique de secours à 20 s et le transfert MP4 avant revue/validation sur le PC. Lecture, son et récupération après coupure Wi-Fi ont été validés sur l'ancien parcours. Le choix invité portrait/paysage a depuis été développé et reste à valider sur l'appareil.
- `CameraWorker` retente les coupures réseau avec un délai progressif plafonné à 5 s ; les reprises Wi-Fi et après veille ont été validées. Un jeton refusé ou un serveur incompatible arrête les tentatives et demande une correction de configuration.

### Mesures à relever sur le Razr

- Plus grande taille JPEG exposée par Camera2 et taille effectivement choisie par CameraX.
- Comparaison visuelle et métadonnées face à la caméra native Motorola, même scène/cadrage/lumière.
- Délai de capture, taille des fichiers et temps de finalisation vidéo.
- Qualité vidéo réellement produite en FHD/1080p.
- Résultat du test photo pendant vidéo et disponibilité de l'aperçu pendant la vidéo.
- Température perçue, stabilité et consommation après 30 minutes puis plusieurs heures alimenté.

## État de travail

- [x] Confirmer que le dépôt est propre avant de commencer la sonde.
- [x] Créer cette roadmap et le squelette autonome Android.
- [x] Installer/repérer Android Studio, SDK Android et connecter le Razr.
- [x] Compiler, installer et exécuter la sonde sur le Razr.
- [x] Faire une première comparaison visuelle avec une photo HDR de l'application Motorola.
- [ ] Mesurer la stabilité et la chauffe prolongées au jalon fiabilité.
- [x] Compiler, installer et mesurer le prototype MJPEG depuis le PC (mesures initiales ; endurance non validée).

## Journal des décisions / résultats

- 2026-12-10 : diagnostic utilisateur après essai vidéo sur Razr sous Android 16 : vidéo finalisée de 9,164 s avec piste audio, dimensions rapportées 360 × 640, puis échec de restauration CameraX (surfaces 720 × 1280 et 360 × 640 incompatibles). Batterie 98 % branchée, 26 °C, état thermique normal, 0/30 relevés sans image locale récente sur cinq minutes. Correction : reconstruire ensemble les cas d'usage pour appliquer puis retirer le viewport, au lieu de rattacher isolément la vidéo ; retour à la configuration standard tenté si la configuration choisie échoue. Les dimensions et le comportement réels après correction restent à vérifier sur le Razr.


- 2026-12-10 : choix invité portrait par défaut ou paysage pour un groupe dans le livre d'or. L'aperçu et l'enregistrement webcam sont recadrés ; sur Android un viewport CameraX temporaire reçoit le format puis la configuration vidéo précédente est restaurée. Capacité déclarée par le protocole ; les anciennes versions Android sont refusées plutôt que d'ignorer le choix. Validation matérielle des deux formats, de l'aperçu et d'une photo suivante nécessaire.


- 2026-12-10 : la vérification de connexion du téléphone dans l'administration PC affiche les observations disponibles de batterie, alimentation, état thermique et stockage, sans quitter le mode photobooth. Compatible avec les anciens serveurs qui ne fournissent pas ces données.


- 2026-12-10 : lectures réseau PC bornées pour les photos (128 Mio maximum), images MJPEG (16 Mio maximum) et MP4 (longueur annoncée). Les tests vérifient le refus préalable des tailles excessives et les reprises de médias.


- 2026-12-10 : suivi d'endurance conservé lors des recréations et redémarrages de l'application, avec remise à zéro explicite dans Diagnostic. La période inclut les interruptions de l'application sur un même démarrage du téléphone ; le nombre de relevés indique la couverture, sans certifier la disponibilité.


- 2026-12-10 : l'administration Android affiche en lecture seule la source webcam/smartphone effectivement sélectionnée par le moteur PC, avec rappel du redémarrage. Le choix reste modifiable depuis le PC.


- 2026-12-10 : suivi d'endurance en mémoire constante ajouté au diagnostic Android et au rapport copié : extrêmes batterie, température batterie, état thermique et stockage, durée, relevés sans alimentation et sans image locale récente. Compteur réinitialisé à la recréation de l'activité ; l'observation réelle prolongée reste à réaliser en soirée.


- 2026-12-10 : fiabilité mémoire des photos : cache des huit derniers JPEG sur disque privé au lieu du tas Java, transfert par blocs de 64 Kio, partage des requêtes et protection des fichiers en cours d'utilisation. Les fichiers sont nettoyés à l'éviction ou à la fermeture, y compris si une capture se termine après celle-ci. Compilation et tests JVM réussis ; aucune validation Razr supplémentaire revendiquée.


- 2026-12-10 : lecture du JPEG distant déplacée sur un travailleur Android pour ne pas bloquer l'interface pendant la lecture du fichier. Les commandes et la conservation des originaux restent inchangées.


- 2026-12-10 : l'utilisateur confirme le mode photobooth et la sortie par empreinte sur le Razr ; il demande que le 1 soit remplacé par « Souriez ! ». Le livre d'or transmet désormais le même repère que la photo et Android interprète aussi un ancien repère 1 comme « Souriez ! ».


- 2026-12-10 : sortie du mode photobooth adaptée à l'authentification Android : biométrie forte enregistrée ou verrouillage du téléphone sur Android 11+, verrouillage seul sur les versions précédentes. Aucun secret photobooth enregistré. Empreinte et repli restent à vérifier sur le Razr.


- 2026-12-10 : retour utilisateur sur les sauts d'affichage et l'accès invité : mode photobooth dédié sur fond fixe ; invitation maintenue, « Souriez ! » à la place du 1, sortie par appui de trois secondes et confirmation du verrouillage Android. Reprise automatique du mode si l'activité est recréée. Ce mode n'est pas un kiosque Android administré. Rendu, sortie par schéma et fonctionnement plié restent à valider ensemble sur Razr.


- 2026-12-10 : alertes visibles sur l'écran Caméra si batterie faible non branchée, état thermique Android élevé ou stockage faible ; elles restent indicatives et ne bloquent pas les captures. Les erreurs immédiates de lancement photo/vidéo sont aussi récupérées et les contrôles libérés.


- 2026-12-10 : repères facultatifs ajoutés sur Android : invitation, décompte photo et livre d'or, déclenchement et état vidéo issu de CameraX. Commandes sans blocage, expiration et option désactivée par défaut ; les essais visuels seront regroupés plus tard. Le choix webcam/smartphone est conservé.
- 2026-12-10 : médias distants temporaires isolés des captures de diagnostic et restes de sessions précédentes nettoyés à la prochaine capture distante. Les reprises de transfert restent possibles dans la session courante. APK debug compilé hors ligne.
- 2026-12-10 : tests du curseur zoom mis à jour et exécutés ; EADDRINUSE signalé comme non bloquant par l'utilisateur.


- 2026-12-09, lot autonome 0.2.0-dev : regroupement du design natif, navigation à icônes et icône de lancement, états d'accès/confirmations, actualisation non destructive, cycle de QR explicite côté PC, diagnostic énergie/stockage et journal borné, sérialisation des commandes de zoom, extraction OwnerAdminClient et script d'installation Windows. APK final compilé avec succès (Gradle/JDK 21 hors ligne), modules Python compilés syntaxiquement et script PowerShell analysé sans exécution. Aucun test automatisé ni essai sur appareil. Bilan de reprise, validations regroupées et décisions reportées placés en tête de roadmap.

- 2026-12-09 : organisation de l'administration Android en rubriques repliables : connexion (lien manuel dans une sous-rubrique), soirée/suivi, fonctions invitées, prise de vue/détourage, veille et son. Repli automatique de la connexion après appairage, saisies conservées lors des ouvertures/fermetures de rubriques. Fermer la rubrique connexion interrompt aussi le scan pour restituer la surface caméra habituelle. Aucun changement de protocole ou de réglage PC ; pas de test automatisé exécuté. Présentation sur appareil à regrouper avec la prochaine installation.

- 2026-12-09 : APK incluant le choix distant IA/fond vert compilé avec succès (assembleDebug hors ligne). Aucun test automatisé exécuté. Installation de cet APK et redémarrage Python nécessaires pour exposer le nouveau choix ; contrôle matériel à regrouper avec les autres réglages mobiles non encore validés.

- 2026-12-09 : ajout du choix IA/fond vert à l'administration Android. Opération commune avec le dialogue PC : sauvegarde de mode et libération du moteur de détourage. Conditions mobiles : accueil, aucune vidéo en attente, caméra libérée, administration PC fermée ; mode précédent vérifié pour éviter un écrasement depuis un écran ancien. Calibration fond vert conservée sur le PC. Extension en cours de compilation, validation terrain non réalisée et aucun test automatisé exécuté. Validation précédente des activations non présumée à partir du simple accord de poursuivre.

- 2026-12-09 : message visible de refus validé par l'utilisateur après réinstallation. Extension mobile aux activations GIF/casting/livre d'or/mails/sauvegarde/diaporama : liste blanche typée, modification à l'accueil uniquement, un enregistrement groupé, vérification des valeurs précédentes pour éviter un écrasement depuis un écran ancien. Services PC mail/sauvegarde/diaporama mis à jour via leurs méthodes existantes. Dossier de sauvegarde requis pour son activation ; comptes, chemins et partage Drive restent côté PC. APK compilé avec succès (assembleDebug hors ligne), aucun test automatisé exécuté ; validation terrain des activations non encore faite. À regrouper lors de la prochaine installation : activer/désactiver une fonction invitée, vérifier le menu correspondant et le retour de la valeur dans l'admin PC.

- 2026-12-09 : l'utilisateur confirme que le refus de démarrer/terminer une soirée venait de l'administration PC restée ouverte, et non d'une panne du service soirées. Défaut d'interface corrigé : les erreurs et refus mobiles sont désormais affichés dans une boîte de dialogue visible, en plus du texte d'état qui pouvait être hors écran. Message d'indisponibilité soirée clarifié (accueil, fermer l'administration PC, actualiser). Aucun changement de la règle de concurrence ni des opérations soirées. Aucun test automatisé exécuté pour cette correction.

- 2026-12-09 : signalement d'un scan QR difficile/intermittent. Réduction de la densité du QR : empreinte SHA-256 du certificat plutôt que certificat complet doublement encodé ; contrôle de cette empreinte et de la validité du certificat en TLS, vérification nom/IP conservée. Rendu PC avec modules de largeur entière et bordure blanche. Scanner limité aux QR, mode TRY_HARDER et seconde tentative sur zone centrale. Mise au point au démarrage et au toucher dans le viseur ; zoom temporaire 1× hors enregistrement, restauré ensuite. Résolution du flux caméra inchangée pour préserver la session combinée déjà validée. Ancien format accepté pour migration. Nouveau QR requis après redémarrage Python pour profiter du format compact ; efficacité réelle à confirmer sur Razr. Aucun test automatisé exécuté pour cette correction.

- 2026-12-09 : APK regroupant gestion de soirée et suivi mails/sauvegardes compilé avec succès (assembleDebug hors ligne). Validation sur appareil de ces nouvelles fonctions encore à faire ; validation du viseur précédemment confirmée uniquement, sans supposer que toutes les opérations d'administration ont été essayées.

- 2026-12-09 : tranche mobile étendue au suivi de soirée : compteurs mails et sauvegarde, état connu de la connexion mail et indicateur d'erreur sauvegarde, sans destinataires, secrets ni chemins. Lecture seule et actualisation manuelle ; aucun test réseau ajouté à chaque consultation. Compilation de l'APK regroupant soirées et suivi en cours ; aucun test automatisé exécuté ni nouveau test de coupure demandé.

- 2026-12-09 : l'utilisateur valide le scan avec viseur sur le Razr. Extension de l'administration mobile aux soirées : affichage de la soirée active, démarrage/fin avec confirmation, sans suppression de médias. Opérations PC réutilisant le service partagé. Côté mobile, changements autorisés uniquement à l'accueil et hors vidéo en attente ; identifiant de soirée attendu exigé pour refuser une commande ancienne ou répétée après changement. Aucun test automatisé exécuté ; compilation APK et validation matérielle de cette extension suivies séparément.

- 2026-12-09 : retour utilisateur : le scan QR n'affichait aucun viseur. Ajout d'un aperçu visible dans l'onglet Admin pendant le scan, via redirection de la surface Preview CameraX existante (sans rouvrir ni relier les autres flux). Retour à l'aperçu habituel après détection, annulation ou changement d'onglet. Contrôle réel du scan toujours à faire sur le Razr.

- 2026-12-09 : signalement utilisateur : boutons Android recouverts par la barre système sur Razr ouvert. Correction du conteneur racine avec les marges système réelles (barres, découpes et clavier), recalculées lors des changements d'écran. Aucun décalage fixe propre au Razr ; vérification visuelle sur appareil encore nécessaire après mise à jour de l'APK. Référence : https://developer.android.com/develop/ui/views/layout/edge-to-edge.

- 2026-12-09 : compilation de l'APK avec administration et scanner QR réussie (assembleDebug). Dépendance ZXing téléchargée ; cryptography déjà présente dans l'environnement Python du projet et ajoutée aux dépendances explicites. Aucun test automatisé exécuté. Contrôle terrain restant : appairage HTTPS/QR, changement d'un décompte puis capture sur la borne et vérification de la valeur dans l'admin PC.

- 2026-12-09 : première administration mobile implémentée : activation/révocation dans l'admin PC, HTTPS local sur l'IPv4 choisie/port 8766, QR temporaire à usage unique contenant certificat public et code d'appairage, session propriétaire de deux heures en mémoire. Écran Admin Android avec scanner ZXing utilisant ImageAnalysis existant, vérification TLS du certificat appairé et du nom/IP conservée. Premiers réglages : décompte, veille et son ; exécution sur le thread principal PC via file bornée. Écritures mobiles refusées tant que l'admin PC est ouverte. Aucun code admin PC ni jeton caméra réutilisé. Guide d'installation et contrôle matériel regroupé ajoutés ; validation terrain et compilation en cours, aucun test automatisé exécuté pour cette tranche. Soirées/écrans/mails restent sur le PC.

- 2026-12-09 : préparation de l'administration partagée : service Python sans dépendance Qt, instance appartenant à MainWindow, utilisé par l'administration PC pour décompte/veille/son/écran principal/source caméra. Opérations photo (capacités, zoom/exposition, mise au point) extraites du dialogue et conservées sur son thread réseau. Résultats immédiat/redémarrage explicites ; lecture limitée de configuration sans secrets. Contrat et limites dans android-camera/ADMINISTRATION.md. Aucun port ouvert ni accès mobile activé à ce stade. Pas de test exécuté pour cette tranche ; comportement PC à confirmer lors d'une validation regroupée ultérieure.

- 2026-12-09 : à la demande de l'utilisateur, remplacement des boutons de zoom −/+ par un curseur horizontal tactile, poignée large et valeur affichée, avec icône de réinitialisation. Hauteur conservée et largeur flexible plafonnée ; échelle logarithmique pour faciliter les petits zooms malgré les grandes limites numériques du téléphone. Commandes regroupées pendant le glissement, une seule requête en vol et dernière position transmise ; capture bloquée jusqu'à application. Retour automatique à 1× conservé. Modification Python uniquement, sans nouvel APK. Présentation et geste tactile non encore validés sur le matériel ; aucun test exécuté pour cette tranche.

- 2026-12-09 : l'utilisateur confirme le contrôle regroupé de la nouvelle interface Caméra/Diagnostic : capture Razr fermé avec maintien de l'aperçu PC et retour à 1× après sortie puis retour au cadrage. Cette tranche est validée ; aucune nouvelle série de tests réseau requise. Prochaine évolution prévue : préparer les services d'administration communs côté PC avant l'accès mobile authentifié.

- 2026-12-09 : nouvelle interface Android compilée avec succès en APK debug (assembleDebug hors ligne, JDK 21). Aucun test automatisé exécuté pour cette tranche ; les validations antérieures ne couvrent pas encore cette présentation ni la réinitialisation du zoom. Contrôle matériel regroupé utile : application ouverte puis Razr fermé, maintien de l'aperçu PC et capture ; quitter/revenir au cadrage après zoom pour constater 1×. Pas de nouvelle série de coupures Wi-Fi demandée.

- 2026-12-09 : zoom PC validé par l'utilisateur. Correction du zoom conservé entre séances : chaque entrée dans le cadrage photo recharge les capacités puis revient à 1× (borné aux limites de l'appareil), avant d'autoriser le déclenchement. Zoom conservé entre poses d'une même séquence. Tablette invitée consignée comme évolution ultérieure, PC conservant toutes ses responsabilités. Début de transformation de l'APK : onglet Caméra compact, aperçu local facultatif, adresse copiable, outils locaux et rapport dans Diagnostic ; nom affiché « Caméra Photobooth ». Validation matérielle de cette nouvelle présentation à faire lors de la prochaine installation regroupée.

- 2026-12-09 : zoom tactile ajouté au parcours de capture photo PC : − / + par pas de 0,1×, valeur native affichée et retour 1×, limites chargées depuis le téléphone. Requêtes asynchrones identifiées ; une seule commande par contrôle, réponses anciennes ignorées après navigation, déclenchement bloqué jusqu'à la fin du changement. Zoom désactivé pendant décompte/capture/revue de poses afin de garder un cadrage constant pour GIF/photomaton ; webcam sans contrôle de zoom distant. Réutilise l'API Android déjà installée, sans nouvel APK. Ensemble ciblé Python : 150 tests réussis, dont limites, commandes concurrentes, navigation et mode webcam. Aucun nouvel essai de panne imposé pour cette tranche.
- 2026-12-09 : l'utilisateur valide les réglages photo depuis le PC et l'utilisation du Razr fermé après autorisation sur l'écran externe. Décisions acceptées : vraie interface finale, diagnostic conservé à part, animations ultérieures sur écran externe sans aperçu local obligatoire, administration du photobooth depuis Android ouvert avec maintien de l'administration PC. Ordre et responsabilités ajoutés ci-dessus. Reprise du développement sur le zoom tactile dans l'aperçu PC.
- 2026-12-09 : à la demande de l'utilisateur, clôture de la phase de tests détaillés des coupures : les deux derniers contrôles (redémarrage pendant vidéo, départ pendant transfert) ne sont pas déclarés réalisés et ne bloquent pas les fonctionnalités suivantes. Passage aux réglages photo utiles depuis le PC : lecture des capacités CameraX, zoom, correction d'exposition en EV et autofocus/AE au centre, via HTTP lié à la session. Zoom/exposition mémorisés sur le téléphone et réappliqués dans ses limites à l'ouverture. Contrôles d'administration adaptés aux capacités et onglet défilant pour l'écran tactile. APK compilé et tests JVM existants réussis ; tests Python du protocole et de l'interface complétés. Validation terrain limitée à une photo après ajustement des réglages, sans nouveau test Wi-Fi demandé. Orientation vidéo toujours différée.
- 2026-12-09 : tranche configuration/navigation/session vérifiée : 139 tests Python réussis et 3 tests JVM Android réussis ; nouvel APK compilé. Tests ajoutés pour le maintien de la session sur une reprise photo, le refus 409 sans nouvel essai, la session de démarrage conservée à l'arrêt vidéo malgré la reconnexion de l'aperçu, le démarrage tardif après départ du livre d'or et le nettoyage de sa livraison annulée. Contrôle matériel regroupé restant : interruption par redémarrage Android pendant vidéo, puis départ de l'écran pendant un transfert interrompu ; nouveau message possible après chaque cas. Procédure dans le README Android.
- 2026-12-09 : l'utilisateur valide le transfert vidéo par blocs et sa reprise après coupure Wi-Fi sur le Razr. Tranche suivante : source/URL figées au lancement pour respecter le redémarrage requis malgré les rechargements des autres réglages ; départ du livre d'or annulant les opérations natives en cours et refus d'une nouvelle vidéo avant leur fin ; erreurs de protocole et jeton refusé sans boucle de tentatives ; confirmation positive exigée au démarrage vidéo ; validation des ports/adresses ; erreurs disque locales sans nouvelle tentative réseau. Les commandes médias sont désormais liées à la session Android (X-Camera-Session) : un redémarrage refuse une commande ancienne par HTTP 409 avant toute exécution, afin d'éviter une recapture ou un mauvais fichier. Protocole réel documenté dans android-camera/PROTOCOL.md. Validation matérielle de cette protection de session et du départ pendant transfert à faire avec le nouvel APK.
- 2026-12-09 : maîtrise des ressources : transfert MP4 depuis le fichier par blocs de 64 Ko sur un fil réseau, suppression de la lecture intégrale du MP4 sur le fil UI Android, conservation du fichier pour les reprises. Serveur limité à huit connexions simultanées, connexions excédentaires fermées, pool de fils arrêté à la destruction de l'activité. /status expose l'âge de l'aperçu, les connexions actives et la mémoire Java ; ready exige une image de moins de 3 s. Côté PC, une erreur d'écriture d'original nettoie aussi le fichier temporaire partiel et un original existant est refusé sans écrasement. Vérifications : 123 tests Python réussis et 3 tests JVM Kotlin réussis (octets/longueur/blocs de transfert, fichier conservé après erreur, rejet d'un fichier vide) ; APK compilé. Contrôle Razr restant pour cette tranche : vidéo de 15 s et récupération d'une seconde vidéo après coupure Wi-Fi. Endurance et chauffe réelles restent à observer.
- 2026-12-09 : l'utilisateur valide le redémarrage de l'application Android avec reprise à URL identique ainsi que le renouvellement volontaire d'accès et la reconnexion avec la nouvelle URL. Cette validation porte sur la connexion ; la restauration d'un média après arrêt du processus reste hors périmètre.
- 2026-12-09 : tranche redémarrage Android implémentée et APK debug compilé avec succès (Gradle 8.13/JDK 21, hors ligne). Jeton propriétaire conservé dans les préférences privées de l'application ; serveur relancé à l'ouverture si actif avant fermeture ; arrêt volontaire conservé. Bouton de renouvellement avec confirmation, invalidation de l'ancien accès et fermeture des connexions existantes. Protection contre les anciennes tentatives de démarrage serveur et suppression de l'image d'aperçu en cache à l'arrêt. Le PC signale un accès refusé sans boucle de reconnexion sur 403. Ensemble ciblé Python : 120 tests réussis. À valider sur le Razr : fermer/réouvrir l'application hors capture, retour de l'aperçu à URL inchangée, puis renouvellement volontaire et refus de l'ancienne URL. Première migration : recopier une fois l'URL de cette version. IP changeante, reprise des médias après arrêt Android et appairage invités ne sont pas couverts.
- 2026-12-09 : l'utilisateur valide le contrôle matériel regroupé après les corrections de fiabilité Python : photomaton complet avec montage et quatre originaux, puis relecture locale et validation d'une vidéo pendant la coupure Wi-Fi du Razr. Les parcours principaux photo/GIF/photomaton/vidéo, la reprise après veille et les coupures réseau testées sont validés sur le premier appareil. Cette validation ne clôt pas l'endurance/chauffe, la récupération après redémarrage Android, les erreurs de stockage réelles ni la compatibilité avec d'autres appareils. Orientation vidéo conservée comme sujet ultérieur.
- 2026-12-09 : tranche regroupée de fiabilité Python : perte de l'aperçu ignorée pendant une capture smartphone en transfert/traitement ou une revue de pose ; une reconnexion ne masque plus une erreur de traitement ; première image stockée avant le signal de reprise ; redémarrage du thread refusé si son arrêt précédent n'est pas terminé ; disposition du livre d'or construite une seule fois, indépendamment des changements de thème. Tests persistants ajoutés pour transferts tronqués, identifiants photo, conservation des fichiers existants, transitions de capture, changements répétés de boutons et reprise du flux. Anciennes attentes de tests adaptées au classement hors-soiree et au champ de session before_after_stage. Ensemble ciblé configuration/caméra/stockage/GIF/photomaton/veille/navigation : 118 tests réussis. Prochain contrôle regroupé sur le matériel : une séance photomaton complète et maintien des commandes de revue/validation vidéo pendant une coupure Wi-Fi. Endurance et récupération après redémarrage Android restent ouvertes.
- 2026-12-09 : ajout d'une vérification de connexion dans l'onglet Caméra : interrogation authentifiée de /status depuis un thread, résultat affiché sans sauvegarde ni capture. Messages distincts pour serveur joignable avec/sans aperçu, jeton refusé et téléphone injoignable. Tests automatisés connexion et affichage administrateur : 5 réussis. Aucun changement Android nécessaire ; l'état « ready » reste celui annoncé par le serveur, sans mesure de fraîcheur du flux.
- 2026-12-09 : échec du test de configuration résolu : le test attendait encore un décompte de 3 s, alors que DEFAULTS, le modèle et la configuration utilisent 5 s. Attente du test corrigée, sans modifier le comportement du logiciel. Ajout de contrôles persistants pour la sauvegarde caméra : application au prochain lancement, préservation des réglages et commentaires, sauvegarde .ini.bak, retour webcam et rejet d'entrées invalides sans toucher au fichier. Suite configuration : 58 tests réussis dans .venv.
- 2026-12-09 : onglet Caméra validé par l'utilisateur. Correction des transitions du livre d'or lors d'une coupure/reprise de l'aperçu : les commandes d'enregistrement/transfert et de revue locale sont préservées ; suppression d'un appel qui masquait les boutons juste après leur restauration. Vérifications ciblées avec objets simulés réussies. Environnement Python du projet retrouvé dans .venv ; suite configuration exécutée : 55 tests réussis, un échec sur la valeur par défaut du décompte (5 obtenues contre 3 attendues), à examiner séparément.
- 2026-12-09 : l'utilisateur valide la tranche de récupération photo. Ajout d'un onglet « Caméra » dans l'administration Python : sélection webcam/téléphone et saisie de l'URL Android, validation locale du format et du jeton, sauvegarde préservant les autres réglages avec copie .ini.bak. Application au redémarrage du photobooth. Vérification de sauvegarde/relecture, rejet d'URL invalide et retour webcam effectuée ; affichage de l'onglet à vérifier dans l'application.
- 2026-12-09 : récupération photo implémentée avec un identifiant unique par prise, conservé pour les trois tentatives Python. Le serveur Android mutualise les demandes du même identifiant (y compris pendant la capture) et conserve au maximum huit résultats en mémoire pour retransmettre le JPEG sans redéclencher. Fenêtre limitée à la session serveur et aux huit derniers résultats ; récupération après redémarrage non couverte. Vérification Python réussie : après transfert tronqué, même identifiant réutilisé ; une nouvelle photo utilise un nouvel identifiant. Compilation Android et validation Razr restent à faire.
- 2026-12-09 : l'utilisateur valide sur le Razr le scénario de récupération vidéo après coupure Wi-Fi : arrêt demandé depuis le PC pendant la coupure, réactivation du Wi-Fi, puis transfert et relecture de la même vidéo avec son sans nouvel enregistrement. La récupération après redémarrage de l'application Android et celle des photos restent à traiter séparément.
- 2026-12-09 : récupération vidéo après transfert interrompu implémentée : Android conserve la dernière vidéo distante finalisée jusqu'au prochain enregistrement distant ou à la destruction de l'activité ; une nouvelle demande d'arrêt renvoie le même fichier. Le PC effectue jusqu'à trois tentatives en cas d'erreur réseau/transfert tronqué. Vérification Python simulant un premier transfert tronqué puis complet réussie. APK à recompiler et comportement Android à valider sur le Razr ; récupération après redémarrage Android et récupération des photos restent hors de cette tranche.
- 2026-12-09 : contrôle de complétude des transferts photo/vidéo renforcé côté Python : la taille reçue doit correspondre au Content-Length annoncé par Android avant acceptation. Un MP4 tronqué est rejeté et son fichier temporaire supprimé, sans remplacer un fichier existant. Vérification avec réponses HTTP simulées réussie : rejet d'une vidéo tronquée, nettoyage temporaire, préservation du fichier existant et acceptation des médias complets. Aucun nouvel essai Razr nécessaire pour ce contrôle local ; la récupération du même média après une coupure de transfert reste à développer.
- 2026-12-09 : reprise après la veille habituelle du logiciel (retour à l'écran de départ après 3–4 minutes) validée par l'utilisateur : une nouvelle séance retrouve l'aperçu et permet une photo. L'endurance et la chauffe restent à observer pendant une utilisation normale ; aucun essai prolongé n'est déclaré validé.
- 2026-12-07 : choix du dépôt unique et lancement du jalon CameraX autonome.
- 2026-12-07 : l'environnement d'exécution de Codex ne dispose pas de `java`, `gradle`, `adb`, ni d'Android Studio dans les emplacements habituels. La compilation et les mesures sur le Razr attendent l'installation/outillage du poste.
- 2026-12-08 : sonde installée et lancée sur le Motorola Razr 60 Ultra sous Android 15. CameraX ouvre la caméra arrière (ID logique 0, niveau matériel Camera2 3) et lie simultanément `Preview + ImageCapture + VideoCapture`.
- 2026-12-08 : CameraX sélectionne des photos JPEG 4096 × 3072 (12,58 MP). Camera2 expose 16 tailles JPEG, avec un maximum de 4096 × 3072 ; aucune taille JPEG haute résolution supplémentaire n'est listée. Quatre photos de test sont rapportées à environ 2,93–3,56 MB chacune.
- 2026-12-08 : photo capturée pendant l'enregistrement vidéo avec succès. Le fichier vidéo final est 1920 × 1080 avec audio, durée 4,432 s, taille 4,01 MB. CameraX annonce aussi une qualité UHD 4K disponible, mais la vidéo enregistrée dans cet essai était en FHD.
- 2026-12-08 : modes AF rapportés `[0, 1, 2, 3, 4]`, compensation AE `[-36, 36]`, zoom numérique maximum 20×. À vérifier par inspection des fichiers et essais en conditions réelles ; ces mesures décrivent les capacités Android exposées, pas la qualité de traitement de l'application Motorola.
- 2026-12-08 : première paire visuelle reçue pour une scène avec une personne. La photo CameraX et le JPEG Motorola HDR ont tous deux 4096 × 3072 ; le fichier Motorola `IMG_20261208_193523872_HDR.jpg` fait 1,72 MB. À l'écran, le Motorola HDR paraît appliquer un rendu tonal plus marqué et mieux préserver certains détails du sujet ; cadrage/exposition ne sont pas strictement identiques, donc cette observation reste indicative et ne prouve pas une différence intrinsèque de capteur ou de résolution.
- 2026-12-08 : après validation visuelle par l'utilisateur, démarrage du jalon 2. La sonde ajoute `ImageAnalysis` ciblé à 1280 × 720, conversion MJPEG à environ 15 i/s, serveur HTTP local sur le port 8765, jeton aléatoire par lancement, affichage des URL réseau et page navigateur de visualisation. Le PC dispose d'un script Python standard-library qui mesure la cadence reçue et l'âge estimé à partir de l'horloge du Razr.
- 2026-12-08 : compilation Android `:app:assembleDebug` réussie avec Gradle 8.13/JDK 21. Le flux réseau n'est pas encore validé sur le téléphone ; l'APK mis à jour doit être installé puis essayé sur le même Wi-Fi que le PC.
- 2026-12-08 : premier essai MJPEG sur le Razr : environ 16 i/s reçues. Sans enregistrement vidéo, âge médian mesuré entre 179 et 241 ms et p95 entre 242 et 388 ms. La photo pendant l'aperçu a réussi en 4096 × 3072.
- 2026-12-08 : aperçu navigateur jugé saccadé pendant une vidéo d'environ 30 s. La vidéo finale est lisible, avec audio, mais en 720 × 1280 (HD portrait) malgré la disponibilité FHD annoncée. L'âge mesuré pendant l'essai était plus élevé, p95 jusqu'à environ 485 ms. Réduire l'analyse réseau à 640 × 360 et qualité JPEG 70 avant de reprendre les mesures ; conserver 15 i/s visées et vérifier l'effet sur la qualité vidéo simultanée.
- 2026-12-08 : compilation du réglage 360p non réalisée dans l'environnement Codex : le wrapper Gradle doit télécharger Gradle 8.13, et l'installation Gradle locale ne peut pas résoudre le plugin Android hors ligne. Compiler depuis Android Studio sur le poste, où les dépendances sont déjà configurées.
- 2026-12-09 : nouvel essai vidéo après réduction de l'analyse d'aperçu : vidéo finalisée en 720 × 1280 (HD portrait), 39,120 s, audio présent, fichier de 27,3 MB. La réduction de l'analyse à 640 × 360 n'a donc pas suffi à faire sélectionner le FHD dans la session combinée. Cadence/latence MJPEG et fluidité perçue de cet essai à relever avant de décider s'il faut isoler la limitation de qualité vidéo.
- 2026-12-09 : mesure MJPEG après passage à 640 × 360 : 16,1–16,2 i/s, médiane 232–266 ms, p95 289–466 ms. L'utilisateur constate une nette amélioration de fluidité, sans fluidité parfaite. Prochaine variante : conserver 640 × 360 et 15 i/s visées, abaisser la qualité JPEG de 70 à 55 pour réduire le coût d'encodage et le volume réseau ; les résultats restent à mesurer sur le Razr.
- 2026-12-09 : l'utilisateur confirme le bon fonctionnement de la capture vidéo du livre d'or, du transfert, de la relecture et du son. La vidéo testée est en portrait ; cette orientation convient pour la première version. Le jalon 6 est validé. La prochaine étape est le jalon de fiabilité (coupure Wi-Fi/reprise, puis essai prolongé et chauffe).
- 2026-12-09 : lors d'un nouvel essai, l'utilisateur observe une vidéo en paysage alors qu'un essai précédent était en portrait. Comportement à étudier ultérieurement : déterminer si l'orientation physique du Razr, sa rotation d'écran ou la configuration CameraX détermine l'orientation/les dimensions du fichier, puis décider s'il faut fixer l'orientation ou proposer un choix portrait/paysage. Aucune modification demandée pour le moment.
- 2026-12-09 : constat en revue du jalon fiabilité : avant correction, `CameraWorker` abandonnait le flux après trois erreurs et l'invité devait appuyer sur « Réessayer ». Le worker Python retente désormais avec un délai progressif et les écrans repassent à l'état prêt à la réception du flux. Prochain contrôle terrain : couper puis rétablir le Wi-Fi du Razr pendant l'aperçu.
- 2026-12-09 : l'utilisateur confirme que l'essai de coupure/rétablissement Wi-Fi est concluant. La reconnexion automatique de l'aperçu ne nécessite pas de redémarrer le photobooth. Restent l'essai prolongé, la chauffe et les scénarios de redémarrage/erreur de stockage.
- 2026-12-09 : qualité JPEG 55 : cadence reçue toujours autour de 16 i/s et fluidité perçue inchangée. Les âges affichés étaient négatifs (environ -850 ms), ce qui indique que l'horloge du Razr était en avance sur celle du PC ; ces valeurs ne mesurent pas la latence réelle. Le serveur a été ajusté pour n'envoyer chaque image distincte qu'une seule fois (au lieu de répéter la dernière image toutes les 60 ms), et `preview_probe.py` calibre maintenant le décalage d'horloge sur `/status`. Nouvelle compilation/mesure requise ; ces changements ne sont pas encore validés sur le téléphone.
