# Caméra Photobooth — application Android

Application caméra du photobooth, développée dans le même dépôt que Python. Le PC garde son interface, les séances et les traitements ; Android fournit l'aperçu MJPEG, les JPEG natifs et les vidéos avec audio. L'administration mobile propriétaire se connecte au PC par un appairage HTTPS distinct. Les outils de l'ancienne sonde restent dans **Diagnostic**.

## Mettre à jour simplement le Razr

Dernier lot : **Invités, groupes et liste**, sur PC et Android, gère une base
SQLite de personnes réutilisables, leurs groupes et les participants de l'événement
actif. Création/correction/suppression confirmée des fiches (historique conservé),
tri des résultats sur PC, import facultatif de la liste existante,
choix de groupes au démarrage puis ajustements individuels. Le fichier d'origine
reste intact. Le dernier APK est compilé et attend la reconnexion du téléphone
pour installation ; relancer le PC également. Voir [le fonctionnement des listes](ADMINISTRATION.md#invités-groupes-et-listes-dévénements).

Terminologie actuelle : **Événement** remplace « soirée » dans les interfaces PC
et Android, pour couvrir aussi les usages en journée. Les données, noms déjà
enregistrés et fichiers internes restent conservés. L'APK de ce renommage est
compilé ; son installation attend la reconnexion du téléphone. Utiliser la
commande ci-dessous, puis relancer le PC pour ses nouveaux libellés.

Dernier lot : **Démarrer un nouvel événement**, sur PC ou dans l'administration
Android, propose un nom, un thème existant et un profil facultatif. Un récapitulatif
précède l'application du thème et du déroulement ; les réglages caméra se rappellent
séparément. Les choix sont conservés dans l'historique, sans changement des anciens
médias. Relancer le PC après mise à jour ; l'APK de ce lot est installé sur le
téléphone connecté. Voir [la préparation des événements](ADMINISTRATION.md#préparer-un-événement-avec-les-thèmes-existants).

Nouveau lot : les prises distantes finalisées mais non reçues survivent au
redémarrage de l'application. Leur récupération se fait sur le PC dans
**Administration → Caméra → Récupérer les médias du téléphone**. Les originaux
arrivent dans `recuperations-smartphone`, sans attribution automatique à un
événement. Mettre à jour l'APK et relancer l'application PC ; les anciennes reprises
Wi-Fi restent disponibles. Voir [le fonctionnement et les limites](ADMINISTRATION.md#récupération-sur-le-pc-après-redémarrage-android).

Version de développement actuelle : **0.2.0-dev**. L'APK utilise le même identifiant
que la sonde ; une installation avec `-r` conserve ses données et son accès caméra.

Depuis **`C:\repo\Photobooth`**, Razr branché et déverrouillé :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\android-camera\tools\install_debug.ps1 -Launch
```

Depuis **`C:\repo\Photobooth\android-camera`**, la même opération :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\install_debug.ps1 -Launch
```

Le script cherche ADB, exige un seul appareil autorisé et installe l'APK déjà
compilé. Avec plusieurs appareils, indique `-DeviceSerial NUMERO`. `-Launch`
ouvre l'application après installation ; sans cette option, elle n'est pas lancée.
Le paramètre `-Build` ajoute une compilation hors ligne, avec recherche d'un JDK 21
dans `JAVA_HOME` ou `.jdks`. Il ne configure pas Java globalement et n'exécute pas de tests.
L'option `ExecutionPolicy Bypass` concerne uniquement ce processus PowerShell.

Commande directe équivalente, depuis `android-camera`, si nécessaire :

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install -r ".\app\build\outputs\apk\debug\app-debug.apk"
```

Après une mise à jour comportant aussi des changements Python, relance le
photobooth et refais l'appairage Admin. L'accès caméra mémorisé et l'accès Admin
temporaire sont indépendants.

La signature debug utilise la clé d'origine du profil Windows
`%USERPROFILE%\.android\debug.keystore`, même si les caches Android sont déplacés.
Un autre emplacement peut être fourni à Gradle avec
`-Pphotobooth.debugKeystore=C:\chemin\debug.keystore`.
En cas de `INSTALL_FAILED_UPDATE_INCOMPATIBLE`, les signatures diffèrent :
recompiler avec la clé d'origine, sans désinstaller l'application ni effacer ses
données. Le script affiche désormais la cause ADB dans son message d'erreur.

## Format du livre d'or vidéo

Avant l'enregistrement, l'invité choisit **Portrait** (par défaut) ou **Paysage (groupe)** sur l'écran PC. L'aperçu y est recadré selon le choix ; sur webcam le même cadrage est utilisé pour l'enregistrement, et sur smartphone le choix est transmis à CameraX. Après une mise à jour, installer le nouvel APK et relancer Python : une ancienne version Android est refusée pour éviter d'ignorer le choix. Les fichiers dans les deux orientations, leur audio et le retour à la photo ont déjà été constatés sur le Razr, avant le lot bibliothèque du 11 décembre.

Le profil source 4:3 reste utilisé, avec repli compatible si la session ne peut
pas être liée. Sur le Razr, les fichiers mesurés sont de 540 × 960 en portrait et
768 × 432 en paysage ; le FHD n'est pas obtenu.

La tentative du 11 décembre sans flux photo pendant la vidéo a également produit
540 × 960 en portrait, avec audio : aucun gain. Elle est retirée et le profil
précédent avec flux photo est rétabli. La variante plus ancienne sans aperçu local
avait réduit la définition portrait et reste retirée elle aussi. Cette piste est
close pour l'instant ; aucune nouvelle série d'essais vidéo n'est demandée.

## Mode photobooth

Dans Caméra, toucher **Activer le mode photobooth**. Si la connexion caméra est arrêtée, l'application la démarre avant d'activer le mode. Le téléphone doit d'abord avoir un schéma, un code ou un mot de passe Android. L'écran affiche Photobooth au repos, puis les indications de prise sur un fond fixe. L'invitation reste affichée pendant le cadrage ; pour la photo, « Souriez ! » remplace le dernier chiffre.

Après la prise, **Développement en cours…** accompagne le traitement photo et
la finalisation/transfert vidéo. Le message disparaît lorsque le résultat est
prêt sur le PC, ou en cas d'annulation ou d'erreur.

Pour revenir à l'application, maintenir le doigt trois secondes sur l'écran. Sur Android 11 et suivants, Android propose les données biométriques fortes enregistrées (comme une empreinte compatible) ou le code, schéma ou mot de passe du téléphone. Les appareils plus anciens utilisent directement ce code, schéma ou mot de passe. L'application n'enregistre aucune empreinte ni aucun secret. Si la vérification est annulée, le mode reste actif. Il est conservé si l'application est recréée.

Ce mode masque et protège l'interface de l'application, mais n'est pas un mode kiosque administré : Android peut toujours permettre d'accéder aux gestes système ou à d'autres applications. Les indications transmises par le réseau sont informatives et ne commandent pas la capture. Le mode et sa sortie authentifiée ont déjà été confirmés sur le Razr ; seuls les nouveaux parcours et leur présentation sur l'écran fermé restent à observer dans le prochain essai regroupé.

## Usage quotidien

Sur PC, **Profils de préparation → Réutiliser les profils** permet aussi de
dupliquer un profil pour préparer une variante, d'exporter un ou tous les profils
et d'en importer sur une autre borne. Le déroulement et la caméra associée sont
conservés. L'import ajoute des profils sans remplacer ceux qui existent, avec
aperçu des noms avant confirmation ; aucun réglage de la borne n'est appliqué.
Cette mise à jour nécessite de relancer le PC, sans nouvel APK ni essai caméra.

**Profils de préparation** (dans Admin, et dans Administration → Réglages sur le
PC) permet de nommer et conserver les réglages de déroulement actuels : décompte,
poses, miroir, décor dans l'aperçu, sons et fonctions invitées. Sélectionner un
profil permet de comparer ses valeurs avec celles du PC avant de l'appliquer à
l'accueil. **Mettre à jour** remplace son contenu par les valeurs courantes.
Les profils sont conservés sur le PC. Sur Android, créer ou mettre à jour inclut
directement les modifications saisies dans les rubriques, sans devoir enregistrer
chaque rubrique auparavant. La confirmation affiche les valeurs à conserver.
Enregistrer le profil ne change pas les réglages de la borne : **Appliquer**
reste une action distincte. **Associer les réglages caméra actuels** ajoute zoom,
correction d'exposition, anti-scintillement, flash et stabilité des séries au profil.
Le bouton **Rappeler la caméra** les applique séparément du déroulement, avec un
bilan des adaptations et refus selon le téléphone. La torche reste manuelle ;
les comptes, dossiers et événement actif restent exclus. Relancer le PC et refaire l'appairage Admin après la
mise à jour pour disposer de cette fonction.

Nouveau lot du 11 décembre : dans **Admin → Événements, photos et vidéos**, parcourir
l'historique et consulter les résultats en lecture seule, avec aperçus photo et
lecture vidéo. Les GIF sont animés, avec pause/reprise ; un aperçu fixe indiqué
comme tel reste disponible si l'animation ne peut pas être chargée. Redémarrer
l'application PC après cette mise à jour pour activer le transfert des GIF.
Les anciennes photos non
indexées (prises sans mail) restent accessibles sur le PC ; les prochaines
photos validées sont indexées même sans mail.

**Événement et suivi** permet maintenant de relancer les files mails/sauvegardes et
de rejoindre directement le mode photobooth. **Écran de la borne** choisit l'écran
PC au prochain lancement ; **Valeurs enregistrées sur le PC** rappelle les
réglages sauvegardés sans effacer les modifications de formulaire en cours.
Depuis Caméra, **Préparer l’événement dans Admin** rejoint ces outils.
Le détail du périmètre et du protocole est dans [ADMINISTRATION.md](ADMINISTRATION.md).

Dans la bibliothèque, **Rechercher** trouve un événement par nom/date ou un média
par nom de fichier, sans tenir compte des accents. Le lecteur plein écran
permet **Précédent / Suivant**, même entre pages ; **Retour à la liste** conserve
la recherche, le filtre et le défilement. Pour examiner une photo, pincer pour
zoomer, glisser pour déplacer, double-toucher ou utiliser **Ajuster la photo**.
La date et la position du média sont affichées. Relancer le PC après cette mise
à jour pour activer la recherche côté serveur.

- **Caméra** : état principal, connexion réseau, aperçu local facultatif. Déplie
  **Adresse et connexion** pour copier l'URL à configurer sur le PC.
- **Admin** : scanner le QR affiché par l'admin PC, puis gérer les réglages par
  rubriques. Les erreurs sont affichées dans une boîte de dialogue et chaque
  enregistrement accepté est confirmé.
- **Diagnostic** : outils locaux, état batterie/stockage/thermique et rapport
  copiable. La température indiquée est celle de la batterie, pas celle du capteur.

Dans **Caméra → Réglages de l'objectif**, ajuste la compensation d'exposition et
applique-la, ou demande une mise au point au centre. L'exposition est mémorisée
sur le téléphone ; le zoom invité reste contrôlé depuis la borne. Ces commandes
sont indisponibles pendant une prise et peuvent dépendre des capacités de l'appareil.

Le bouton **Anti-scintillement** propose aussi **Automatique**, **50 Hz** et
**60 Hz**, selon les possibilités de la caméra connectée. Garde Auto par défaut ;
si des bandes apparaissent sous l'éclairage de la salle, compare une fréquence
disponible avec Auto. Le choix est mémorisé pour cette caméra et réappliqué aux
sessions suivantes. Si le téléphone n'offre pas ce réglage, ses paramètres
habituels sont conservés sans empêcher la prise. Une confirmation d'application
ne garantit pas la disparition de tous les scintillements LED. Aucun réglage
spécifique à Motorola ; cette option ne nécessite pas de modification Python.

Dans la même rubrique, **Stabiliser couleurs et luminosité du photomaton/GIF**
permet de garder les réglages entre les poses d'une série. L'option est désactivée
par défaut et proposée seulement si la caméra prend en charge les deux verrous.
Le téléphone s'adapte à la scène avant la première photo, puis libère les réglages
après la dernière, une annulation ou une erreur. Une mesure non stabilisée garde
la série en automatique. Une courte attente supplémentaire peut précéder la
première photo (1,6 seconde maximum pour la préparation des verrous).
Ce lot nécessite le nouvel APK **et la relance du photobooth Python** ; les anciens
APK continuent à prendre des photos ordinaires. L'option ne modifie pas les vidéos.

**Torche d'appoint**, dans cette même rubrique, commande la lumière continue de
la caméra si celle-ci dispose d'une unité de flash. L'état affiché vient de la
caméra : allumée, éteinte ou non confirmé. La torche reste éteinte par défaut ;
le choix n'est pas enregistré sur disque. Un allumage volontaire reste valable
pour la session en cours, y compris les reconstructions de caméra photo/vidéo.
La lumière s'éteint avec la fermeture de la caméra ; à la reprise de cette même
session, le choix est réappliqué. Aucun changement manuel pendant une prise,
une vidéo ou une série. La commande reste hors du mode photobooth invité.
Cette fonction nécessite seulement le nouvel APK, sans changement Python.

**Flash photo** propose **Désactivé**, **Automatique** si annoncé par la caméra,
et **À chaque photo** si elle dispose d'un flash. Le premier réglage est Désactivé ;
le choix est ensuite mémorisé par caméra et restauré lors des changements de
session photo/vidéo. Le flash concerne les photos, les poses de photomaton et
les GIF. Il ne modifie pas les vidéos ; il peut ralentir la cadence d'un GIF.
Éteins la torche avant d'activer le flash ; désactive le flash pour allumer la torche.
Avec le flash activé, la mesure de luminosité et de couleurs reste automatique
pour chaque pose. Le choix de stabilité de série est conservé et reprend effet
quand le flash est désactivé. Les commandes restent hors du mode invité et
refusent les changements pendant une prise, une série ou une vidéo. Mise à jour
Android uniquement, sans redémarrage du PC pour cette option.

L'identité visuelle native regroupe navigation avec icônes, cartes, boutons
tactiles et aperçu à coins arrondis ; aucun téléchargement de police ou d'image
n'est nécessaire. L'icône de lancement est aussi propre à l'application.

Le diagnostic conserve un bilan d'endurance : période de suivi, nombre de relevés, batterie et stockage minimaux, température maximale de batterie, état thermique maximal et nombre de relevés sur batterie. Lorsque le serveur est actif, il compte les relevés sans image locale de moins de trois secondes ; cela ne mesure pas la connexion PC. Les relevés ont lieu environ toutes les dix secondes lorsque l'activité fonctionne. Le bilan est conservé lors des recréations et redémarrages de l'application ; la durée inclut les interruptions sur un même démarrage du téléphone et ne mesure donc pas sa disponibilité. Après redémarrage du téléphone, les périodes sont additionnées sans compter la durée de l'arrêt. Le rapport est inclus dans **Copier le diagnostic** et peut être effacé avec **Réinitialiser le suivi d'endurance**.

Le suivi de batterie utilise les [informations d'énergie Android](https://developer.android.com/training/monitoring-device-state/battery-monitoring)
et l'[état thermique rapporté par Android](https://developer.android.com/reference/android/os/PowerManager#getCurrentThermalStatus()).
Ces informations aident à observer un événement ; elles ne remplacent pas une
validation réelle de stabilité. Le journal local garde environ 32 000 caractères.

Les états d’événement, l'accès propriétaire et les compteurs s'actualisent toutes
les 15 secondes lorsque l'Admin est visible et la fenêtre active. Cette lecture
ne remplace pas les saisies des formulaires. **Actualiser les réglages** recharge
volontairement tous les champs ; un enregistrement ne recharge que sa rubrique.

L'accès Admin est refusé pour les écritures pendant que l'administration PC est
ouverte. L'indication visible le précise ; le démarrage ou la clôture d’un événement
relit aussi l'état du PC avant de demander confirmation.

Sur le PC, **Administration → Caméra → Vérifier la connexion du téléphone** affiche aussi le dernier niveau de batterie, l'alimentation, l'état thermique Android et le stockage libre quand le téléphone les fournit. La lecture s'effectue sans quitter le mode photobooth.

## Préparer le projet dans Android Studio (Windows)

Cette partie concerne l'installation initiale des outils ou un nouveau poste.
Le wrapper est déjà généré sur le poste de développement actuel. Sa régénération
ci-dessous n'est utile que si `gradlew.bat` ou son JAR sont absents.

### 1. Installer les composants Android

Dans Android Studio, ouvre **Tools > SDK Manager**. Dans **SDK Platforms**, installe **Android 16.0 (API 36)**. Dans **SDK Tools**, installe **Android SDK Platform-Tools**. Clique **Apply**.

### 2. Régler le JDK utilisé par Gradle

Dans Android Studio, ouvre **File > Settings > Build, Execution, Deployment > Build Tools > Gradle** (sur macOS : **Android Studio > Settings**). Dans **Gradle JDK**, sélectionne un JDK **21**. Si la liste n'en propose pas, utilise **Download JDK**, choisis la version 21, installe-la, puis sélectionne cette installation comme **Gradle JDK**.

**Attention :** `C:\Program Files\Android\Android Studio\jbr` désigne le JDK intégré à Android Studio. Chez toi, il s'agit de Java 25, donc ne l'utilise pas pour Gradle 8.13. Le chemin du JDK dans `JAVA_HOME` doit mener à une installation de JDK 21 distincte. Vérifie-le avant de continuer avec `java -version` : la sortie doit commencer par `21`, et non `25`.

Ce réglage d'Android Studio ne configure pas automatiquement les autres fenêtres PowerShell. Gradle 8.13 s'exécute avec JDK 21 ; Java 25 n'est pris en charge pour exécuter Gradle qu'à partir de Gradle 9.1. La cible de compilation Java/Kotlin du projet reste 17. [Matrice Gradle/JVM](https://docs.gradle.org/current/userguide/compatibility.html) · [JDK Android](https://developer.android.com/build/jdks)

### 3. Générer le Gradle Wrapper depuis PowerShell

Il faut une distribution Gradle 8.13 temporaire pour créer le wrapper. Télécharge [gradle-8.13-bin.zip](https://services.gradle.org/distributions/gradle-8.13-bin.zip) et extrais son contenu sous `C:\Gradle\gradle-8.13`. Vérifie que le fichier `C:\Gradle\gradle-8.13\bin\gradle.bat` existe.

Dans Android Studio, copie le chemin du **Gradle JDK 21** de l'étape 2 (bouton de copie ou détail de l'installation). Ouvre une fenêtre PowerShell et remplace ci-dessous le chemin d'exemple par ce chemin exact. Ne mets pas `\bin` à la fin de `JAVA_HOME`. Puis exécute les commandes une par une :

```powershell
$env:JAVA_HOME = 'C:\chemin\reel\vers\jdk-21'
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
java -version
Set-Location C:\repo\Photobooth\android-camera
& 'C:\Gradle\gradle-8.13\bin\gradle.bat' wrapper --gradle-version 8.13
```

À vérifier : `java -version` doit commencer par `21`, et la dernière commande doit se terminer sans erreur. Elle doit créer `gradlew`, `gradlew.bat` et `gradle\wrapper\gradle-wrapper.jar` dans `android-camera`. Si ton dépôt est situé ailleurs que `C:\repo\Photobooth`, adapte le chemin de `Set-Location`.

### 4. Synchroniser et compiler dans Android Studio

Dans Android Studio, ouvre le dossier **`C:\repo\Photobooth\android-camera`** (menu **File > Open**). Si le dossier est déjà ouvert, clique **File > Sync Project with Gradle Files**. Si Android Studio demande de faire confiance au projet, accepte pour ce dépôt. Attends que la synchronisation se termine ; les dépendances seront téléchargées lors de cette première synchronisation.

Pour compiler sans téléphone, ouvre le terminal intégré d'Android Studio (**View > Tool Windows > Terminal**) ; son dossier courant doit être `android-camera`. Le choix **Gradle JDK** fait dans les paramètres Android Studio ne définit pas toujours `JAVA_HOME` dans ce terminal. Dans chaque nouvelle fenêtre PowerShell, définis donc `JAVA_HOME` vers le JDK 21 installé (reprends le chemin utilisé à l'étape 3), puis vérifie la version avant de lancer le wrapper :

```powershell
$env:JAVA_HOME = 'C:\chemin\reel\vers\jdk-21'
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
java -version
.\gradlew.bat :app:assembleDebug
```

La sortie de `java -version` doit commencer par `21`. La compilation réussie affiche `BUILD SUCCESSFUL`. Le fichier APK de diagnostic sera créé sous `app\build\outputs\apk\debug\app-debug.apk`.

## Installer et lancer sur le Razr

1. Sur le téléphone, active les **Options pour les développeurs**, puis **Débogage USB**. Branche-le au PC avec un câble USB permettant le transfert de données et accepte sur le téléphone l'autorisation de débogage proposée.
2. Dans PowerShell, lance `adb` avec son chemin complet dans le SDK (ce chemin évite d'avoir à modifier le `PATH`). Avec l'installation Android Studio standard :

   ```powershell
   & "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" devices
   ```

   Si PowerShell indique que le fichier est introuvable, ouvre **Android Studio > Tools > SDK Manager > SDK Tools**, installe **Android SDK Platform-Tools**, puis vérifie l'emplacement **Android SDK Location** en haut de la fenêtre. Utilise ce chemin à la place de `$env:LOCALAPPDATA\Android\Sdk`. Le Razr doit apparaître avec l'état `device`. S'il affiche `unauthorized`, déverrouille le téléphone et accepte la demande de débogage USB.
3. Depuis `android-camera`, avec `JAVA_HOME` toujours défini dans cette fenêtre PowerShell, installe l'application :

   ```powershell
   .\gradlew.bat :app:installDebug
   ```

4. L'application est installée. Ouvre-la sur le téléphone depuis la liste des applications (**Sonde CameraX Photobooth**) et autorise l'accès à la caméra. L'accès au microphone ne sera demandé qu'au démarrage d'une vidéo avec audio.

   **Autre méthode :** le bouton vert **Run** d'Android Studio installe puis ouvre l'application en une seule action. Pour cela, sélectionne la configuration **app** et le Razr comme appareil cible dans la barre du haut, puis clique **Run**. Cette méthode remplace les étapes `installDebug` et ouverture manuelle ci-dessus ; il n'est pas nécessaire de faire les deux.

## Essais photo et vidéo sur le téléphone

Laisse l'application ouverte et vérifie les points suivants dans l'aperçu et dans le rapport sous les boutons :

1. **Aperçu et initialisation :** l'image de la caméra arrière apparaît. Le rapport indique `Session active : Preview + ImageCapture + VideoCapture + ImageAnalysis` (ou indique le repli si les quatre flux simultanés ne sont pas supportés).
2. **Photo :** appuie sur **Photo**. Le rapport doit indiquer `Photo enregistrée` et afficher les dimensions JPEG. Note les dimensions et le nom du fichier.
3. **Vidéo avec photo simultanée :** appuie sur **Démarrer vidéo**, accepte l'autorisation microphone si elle est demandée, attends quelques secondes, puis appuie sur **Photo** pendant l'enregistrement. Arrête la vidéo. Le rapport doit confirmer la photo et la finalisation de la vidéo, avec ses dimensions et sa durée.
4. Fais défiler le rapport jusqu'aux capacités : note la résolution choisie par CameraX, les plus grandes tailles JPEG listées et les qualités vidéo disponibles.

Si une étape échoue, copie le message correspondant dans le rapport ou envoie une capture de l'écran avant de poursuivre.

## Tester l'aperçu réseau depuis le PC

1. Connecte le Razr et le PC au même réseau Wi-Fi. Laisse la sonde ouverte au premier plan sur le Razr.
2. Sur le téléphone, appuie sur **Démarrer aperçu réseau**. La sonde affiche une ou plusieurs URL contenant une adresse IP et un jeton d'accès mémorisé sur ce téléphone.
3. Depuis le PC, ouvre dans un navigateur l'URL affichée. La vidéo MJPEG doit apparaître. Si plusieurs URL sont listées, essaie celle du même sous-réseau que le PC.
4. Pour mesurer la cadence et l'âge estimé des images, ouvre un terminal à la racine du dépôt et lance le script avec l'URL du flux (reprends l'adresse et le jeton affichés ; remplace `/` par `/preview.mjpg`) :

   ```powershell
   python android-camera\tools\preview_probe.py "http://ADRESSE_DU_RAZR:8765/preview.mjpg?token=JETON"
   ```

   Le script calibre automatiquement le décalage d'horloge PC/Razr avec cinq requêtes locales, puis affiche la cadence d'images distinctes et l'âge médian / p95. L'estimation d'âge garde une incertitude liée au temps aller-retour réseau affiché. Arrête la mesure avec **Ctrl+C** et arrête le serveur avec le bouton sur le téléphone.

Le flux d'analyse est limité à **640 × 360**, encodé en JPEG qualité **55**. Pendant la vidéo, il respecte le rectangle de cadrage calculé par CameraX pour le groupe de flux ; le diagnostic indique les résolutions et rectangles négociés ainsi que la rotation du fichier vidéo. Les essais PC ont reçu environ 16 images/s ; la fluidité s'est améliorée après la réduction de taille, mais reste imparfaite. La mesure de latence navigateur n'est pas concluante. Cela ne change ni la résolution des photos ni celle demandée pour la vidéo. Le flux est destiné à un réseau local de confiance pour ce prototype ; le jeton mémorisé sert à l'accès du PC propriétaire, l'appairage temporaire des invités reste à développer.

## Utiliser le Razr comme source du photobooth Python

Le contrat technique des routes, sessions et reprises est décrit dans [PROTOCOL.md](PROTOCOL.md). Les versions PC et APK doivent être mises à jour ensemble pour les commandes liées à la session Android.

Depuis l'administration du photobooth, ouvre l'onglet **Caméra**, choisis **Téléphone Android**, colle l'URL complète affichée sur le Razr et clique **Enregistrer la caméra**. Redémarre le photobooth pour appliquer le choix. Pour revenir à la webcam, sélectionne **Webcam USB**, enregistre puis redémarre. Les réglages existants de la webcam sont conservés.

L'application Android mémorise désormais son jeton d'accès dans son espace privé. Si son serveur était actif à la fermeture, elle le relance après l'initialisation caméra à la prochaine ouverture. L'arrêter volontairement avec **Arrêter aperçu réseau** désactive cette reprise. Il faut ouvrir l'application manuellement ; elle ne se lance pas au démarrage du téléphone.

Après la première installation de cette version, recopie une fois la nouvelle URL dans le photobooth. Ensuite, un redémarrage de l'application Android conserve cet accès. Si l'IP du téléphone change, actualise l'URL côté PC. **Renouveler l'accès du PC**, sur le téléphone, invalide l'ancien jeton après confirmation et affiche un nouvel accès si le serveur était actif. Cette opération est refusée pendant une vidéo en cours/finalisation ; effectue-la hors séance. Une désinstallation ou un effacement des données réinitialise également l'accès.

La reprise de connexion ne restaure pas une photo ou une vidéo interrompue par l'arrêt du processus Android : la récupération des médias reste limitée à la session courante.

Une commande photo/vidéo garde l'identifiant de la session Android qui l'a reçue. Si l'application Android redémarre pendant la prise, l'ancienne commande est refusée : le PC affiche l'échec et demande de recommencer. Une nouvelle prise est possible après la reconnexion ; aucune ancienne photo ne doit être redéclenchée automatiquement.

### Contrôle regroupé : redémarrage pendant vidéo et départ pendant transfert

Après réinstallation de l'APK avec **Run** et redémarrage du photobooth Python (URL conservée) :

1. Démarrer une vidéo depuis le livre d'or. Fermer réellement la sonde Android depuis les applications récentes pendant l'enregistrement, puis la rouvrir. La prise interrompue doit échouer clairement, sans autre vidéo servie à sa place. Revenir au parcours et commencer un nouveau message : il doit pouvoir être enregistré et validé.
2. Pendant une autre courte vidéo, couper le Wi-Fi, demander l'arrêt depuis le PC puis toucher **Retour** pendant l'attente de transfert. Réactiver le Wi-Fi après quelques secondes. Le PC doit rester sur le parcours quitté, sans rouvrir la revue de cette vidéo annulée. Revenir au livre d'or et enregistrer un nouveau message.

Ces contrôles vérifient les opérations asynchrones réelles et la nouvelle protection de session ; les modifications mineures de configuration/messages sont couvertes par les tests PC.

### Validation du redémarrage Android et du renouvellement d'accès

APK compilé côté développement ; redémarrage et renouvellement d'accès validés par l'utilisateur sur le Razr le 2026-12-09. Cette procédure reste disponible comme contrôle de régression.

1. Réinstaller avec **Run** sans désinstaller l'application. Démarrer l'aperçu réseau si nécessaire, recopier une fois la nouvelle URL dans **Administration → Caméra**, enregistrer puis redémarrer le photobooth Python.
2. Hors capture/enregistrement, laisser le PC sur l'aperçu, fermer réellement la sonde Android depuis les applications récentes puis la rouvrir. Le serveur doit repartir sans toucher son bouton et le PC doit retrouver l'aperçu avec la même URL, si l'IP n'a pas changé. Prendre une photo.
3. Hors séance, choisir **Renouveler l'accès du PC** sur le Razr et confirmer. L'ancienne adresse doit être refusée. Copier la nouvelle adresse dans l'administration, enregistrer puis redémarrer le photobooth ; la connexion doit de nouveau fonctionner.

Ne pas effacer les données ou désinstaller pour le contrôle de persistance : ces actions réinitialisent volontairement l'accès.

Le bouton **Vérifier la connexion du téléphone** interroge l'adresse saisie et charge les réglages disponibles, sans déclencher de photo. Le résultat distingue un téléphone connecté, un aperçu encore indisponible, un jeton refusé ou un téléphone injoignable. La vérification s'exécute sans bloquer l'interface.

### Zoom et exposition dans Android

Dans **Caméra → Réglages de l'objectif**, le curseur **Zoom** utilise la plage
annoncée par la caméra active. **Appliquer le zoom** confirme le changement sur
la caméra ; **Revenir à 1×** le réinitialise. Le contrôle n'est pas proposé aux
invités en mode photobooth et ne change pas d'objectif physique.

Pour l'exposition comme pour le zoom, l'écran distingue la valeur appliquée et
la sélection encore à appliquer. L'association de la caméra à un profil depuis
Android inclut ces sélections même sans application préalable. La confirmation
montre les valeurs réellement enregistrées dans le profil ; l'enregistrement
seul ne modifie pas la caméra. Rappeler la caméra remplace les anciennes sélections
par les valeurs rappelées. Une reconstruction de caméra retire les anciennes
sélections locales, pour ne pas les réutiliser avec une autre liaison.

### Zoom, exposition et mise au point depuis le PC

Sur l'écran de capture photo, le curseur et l'icône de réinitialisation règlent le zoom natif. Il revient à 1× à chaque entrée dans le cadrage. La capture attend les commandes de zoom, puis les contrôles sont verrouillés pendant la séquence.

Dans **Administration → Caméra**, cliquer **Vérifier la connexion du téléphone** pour activer les contrôles selon les capacités annoncées par le téléphone :

- **Zoom** : valeur dans la plage réellement disponible. Un zoom élevé peut réduire les détails de la photo ; il ne signifie pas que le téléphone change d'objectif.
- **Correction d'exposition** : valeurs exprimées en EV à partir du pas fourni par CameraX. Une valeur positive éclaircit, une valeur négative assombrit. Cela ne règle pas manuellement l'ISO ou le temps de pose.
- **Appliquer zoom et exposition** : applique les valeurs immédiatement et les mémorise sur le téléphone pour les prochaines ouvertures. Elles affectent les sorties de cette caméra (aperçu, photo et vidéo). Les deux réglages sont appliqués successivement, pas comme une transaction atomique.
- **Mise au point au centre** : demande autofocus et mesure d'exposition au centre. Après cinq secondes, CameraX annule cette priorité pour laisser reprendre son fonctionnement automatique. Une demande acceptée ne garantit pas la netteté d'un sujet en mouvement.

Effectuer ces réglages hors prise/enregistrement. Les contrôles non pris en charge sont désactivés ; modifier l'URL exige de vérifier à nouveau la connexion. Cette tranche demande un APK à jour. Premier contrôle utile : ajuster légèrement zoom/exposition, demander la mise au point puis prendre une photo depuis le photobooth et regarder le cadrage/la luminosité obtenus. Aucun nouveau test de coupure Wi-Fi n'est demandé pour cette tranche.

L'évolution vers une application d’événement avec diagnostic séparé, les animations facultatives sur l'écran externe des pliables et l'administration du photobooth depuis Android ouvert sont planifiées dans la roadmap à la racine du dépôt. L'administration PC sera conservée ; les règles et services de configuration Python devront être communs aux deux accès.

Le choix reste configurable : `[general] camera_source = webcam` conserve le fonctionnement webcam (valeur par défaut) ; `camera_source = smartphone` sélectionne le Razr. Dans ce dernier cas, lance l'application sur le Razr, démarre son serveur avec **Démarrer aperçu réseau**, puis copie l'URL racine affichée (format `http://IP:8765/?token=...`) dans `smartphone_preview_url` du `config.ini` du photobooth. Redémarre ou recharge la configuration.

Le photobooth utilise l'aperçu MJPEG dans l'écran Python, déclenche des photos CameraX pleine résolution par HTTP et demande le démarrage/arrêt de la vidéo native. Le PC conserve les JPEG photo originaux dans `originaux`; le MP4 du livre d'or est transféré dans son dossier temporaire habituel avant la revue et la validation. Au premier enregistrement vidéo, Android peut demander l'autorisation microphone sur le Razr : accepte-la. Le fonctionnement vidéo avec son et la relecture ont été validés sur le Razr. L'orientation est choisie par l'invité ; les deux formats restent à valider sur le Razr. La reprise automatique du flux MJPEG après coupure Wi-Fi a également été validée sur le Razr ; l'appairage invité reste un jalon distinct.

Pour utiliser la vidéo, laisse l'application Android au premier plan et démarre son aperçu réseau. Lance ensuite le photobooth Python avec `camera_source = smartphone`, ouvre le livre d'or et démarre un message. Le PC transfère le MP4, l'affiche dans l'écran de revue, puis permet de le valider ou de le refaire. Ce parcours, avec son et vidéo portrait, a été validé sur le Razr. La sonde arrête aussi une vidéo distante abandonnée après 20 secondes.

## Ce que la sonde mesure

### Ressources et transfert vidéo

Les JPEG distants et le MP4 finalisé sont transmis depuis leurs fichiers par blocs de 64 Kio, sur un fil réseau. Les huit derniers résultats photo restent disponibles sur disque pour les reprises de la session ; un transfert en cours protège son fichier contre l'éviction. Il n'est plus chargé intégralement en mémoire sur le fil de l'interface Android. Le fichier est conservé pour les nouvelles tentatives de transfert. Le serveur limite les connexions simultanées à huit, refuse les connexions excédentaires et libère ses fils à la fermeture de l'activité.

Le diagnostic `/status` indique aussi `previewAgeMs`, `activeClients` et `memoryUsedBytes` (mémoire Java utilisée, pas la mémoire totale du processus). L'état `ready` exige une image reçue depuis moins de trois secondes. Ces données aident au diagnostic et ne remplacent pas une observation réelle de chauffe/endurance.

Après installation de cette version, contrôle regroupé : une vidéo de 15 secondes avec son, puis une seconde vidéo dont le transfert est interrompu brièvement par une coupure Wi-Fi et récupéré après réactivation. Vérifier la relecture des deux fichiers. Les tests JVM vérifient séparément les octets transmis, la limite de taille des blocs et la conservation du fichier après erreur réseau.

### Contrôle regroupé après les corrections de fiabilité Python

**Validé par l'utilisateur sur le Razr le 2026-12-09** : photomaton et quatre originaux, puis relecture et validation vidéo pendant une coupure Wi-Fi. La procédure ci-dessous reste disponible comme contrôle de régression ; il n'est pas nécessaire de la répéter à chaque mise à jour.

Redémarrer uniquement le photobooth Python ; ces corrections ne nécessitent pas de nouvel APK.

1. Réaliser un photomaton de quatre poses et vérifier le montage et les quatre originaux.
2. Enregistrer une vidéo dans le livre d'or. Pendant sa relecture sur le PC, couper le Wi-Fi du Razr pendant une dizaine de secondes : la lecture locale et les boutons de validation/refaire/annuler doivent rester utilisables. Valider la vidéo, puis réactiver le Wi-Fi.

Ces contrôles complètent les tests automatisés du PC par la vérification des transitions réelles Qt/caméra. Ils ne constituent pas une validation d'endurance ni une récupération après redémarrage Android.

Les transferts photo peuvent être retentés automatiquement trois fois par le PC avec le même `request_id`. Le serveur conserve les huit derniers résultats photo dans ses fichiers temporaires pendant sa session pour renvoyer le même JPEG sans refaire la prise. La dernière vidéo distante finalisée est également conservée jusqu'au prochain enregistrement distant ou à la fermeture de l'activité. Ces mécanismes ne permettent pas de récupérer un média après redémarrage de l'application Android. La récupération vidéo et la tranche de récupération photo ont été validées par l'utilisateur sur le Razr.

- Capacités déclarées par Camera2 pour la caméra arrière choisie : tailles de sortie JPEG, autofocus, plage de compensation d'exposition et niveau matériel.
- Résolution de `ImageCapture` sélectionnée par CameraX.
- Qualités vidéo disponibles à CameraX (dont FHD si supportée).
- Fonctionnement d'une session combinant `Preview`, `ImageCapture`, `VideoCapture` et `ImageAnalysis` si le Razr accepte les quatre flux.
- Aperçu MJPEG 360p vers le PC avec un outil de mesure de cadence et d'âge estimé.
- Capture d'une photo pendant un enregistrement vidéo.

Photos et vidéos sont écrites dans le répertoire privé de l'application, sous `files/camera-probe/`. L'écran affiche leurs chemins, tailles et dimensions lorsque disponibles. La mesure de stabilité et de chauffe sur une longue durée reste à faire sur le téléphone.

Après activation du débogage USB, lister ces fichiers avec :

```powershell
adb shell run-as com.cyril.photobooth.cameraprobe ls files/camera-probe
```

## Versions

- Android Gradle Plugin 8.13.2 / Gradle 8.13 / JDK 21 pour exécuter Gradle ; compilation Java/Kotlin ciblée en 17.
- CameraX 1.6.2.
- `minSdk` 26 ; `targetSdk` 35 pour le premier essai Android 15.
## Interface courante de l'application

L'APK apparaît maintenant sous le nom **Caméra Photobooth** (même application et mêmes données que la sonde).

- **Caméra** : démarrer/arrêter la connexion locale, consulter et copier son adresse. « Caméra disponible sur le réseau local » signifie que le serveur est ouvert, sans garantir qu'un PC est connecté.
- **Afficher l'aperçu sur ce téléphone** : option locale, désactivée initialement pour garder un écran compact. L'aperçu envoyé au PC et les captures natives restent indépendants de cet affichage.
- **Diagnostic** : captures locales de contrôle, renouvellement de l'accès et rapport technique.
- **Admin** : appairage propriétaire avec le PC, suivi d’événement et réglages distants rangés en rubriques repliables.

Les invités continuent d'utiliser l'écran du PC. Sur le Razr fermé, l'autorisation Motorola d'afficher l'application sur l'écran externe reste nécessaire. Les indications sont décrites dans la section Mode photobooth.

Le zoom invité se règle depuis le PC avec un **curseur horizontal** (doigt ou souris), une valeur affichée et une icône de réinitialisation à 1×. Les commandes sont regroupées pendant le glissement pour préserver la réactivité. Il revient à **1× à chaque entrée dans le cadrage photo** et reste stable entre les poses d'un GIF ou photomaton. Aucun nouvel APK nécessaire pour ce contrôle Python.

## Administration depuis le téléphone (première version)

L'écran Admin est organisé en rubriques repliables : **Connexion au PC**,
**Événement et suivi**, **Fonctions proposées aux invités**, **Prise de vue et
détourage**, **Écran de veille** et **Son**. Touche leur titre pour ouvrir/fermer.
Après l'appairage, la connexion se replie automatiquement. Replier une rubrique
conserve ses saisies ; **Actualiser les réglages** recharge les valeurs du PC
et remplace les changements non enregistrés.

**Détourage des photos** propose IA ou fond vert. Enregistre ce choix lorsque le
photobooth est à l'accueil et sa caméra libérée. Les valeurs sont enregistrées
sur le PC, qui continue d'effectuer tous les traitements. La calibration du fond
vert se fait depuis l'administration PC ; sélectionner Fond vert sur Android ne
remplace pas cette calibration.

Dans **Prise de vue et détourage**, tu peux aussi choisir la source webcam ou
smartphone pour le prochain démarrage du PC, puis régler le nombre de poses,
le décompte entre les poses, le miroir et l'aperçu avec décor. L'adresse du
smartphone reste configurée sur le PC. Les options photo s'appliquent aux
prochaines prises depuis l'accueil ; le changement de source nécessite de
redémarrer le photobooth. L'administration mobile ne permet pas de supprimer les
photos, vidéos ou événements ; ces opérations restent sur le PC.

La rubrique **Fonctions proposées aux invités** permet d'activer les GIF, le
casting/audition, le livre d'or vidéo, les mails, la sauvegarde et le diaporama du
second écran. Modifie les interrupteurs puis touche **Enregistrer les fonctions**.
Le PC doit être à l'accueil et son administration fermée. Les changements sont
enregistrés ensemble ; si les mêmes fonctions ont été modifiées depuis ta dernière
lecture, une actualisation est demandée plutôt que d'écraser ces changements.
La sauvegarde nécessite un dossier préalablement configuré sur le PC. Les
identifiants mail, le dossier de sauvegarde et le partage Google Drive restent
administrés sur le PC.

L'onglet Admin propose aussi l’événement actif et les boutons de démarrage/fin.
Ces actions demandent confirmation et nécessitent que le photobooth soit revenu
à l'accueil, sans vidéo en attente. Touche **Actualiser les réglages** après ce
retour à l'accueil. Les médias existants restent conservés ; après clôture, les
prochaines prises sont classées hors événement. Si l’événement a changé sur le PC,
actualise avant de confirmer à nouveau. Aucune commande n'est répétée automatiquement.

Le même écran affiche les compteurs de mails et de sauvegarde et leur état connu
du PC. Utilise **Actualiser les réglages** pour les mettre à jour. Aucun destinataire
ni détail de configuration mail n'est affiché sur Android ; les outils détaillés
et les relances restent accessibles sur le PC.

Après installation du nouvel APK et redémarrage Python :

1. Sur le PC, ouvre **Administration → Caméra → Administration sur le téléphone**.
2. Choisis l'adresse Wi-Fi du PC puis **Générer un nouvel accès**. Si Windows demande une autorisation réseau, choisis le réseau privé du photobooth.
3. Sur le Razr ouvert, onglet **Admin**, touche **Scanner le QR du PC**. Un aperçu de l'objectif arrière s'affiche pour viser le QR de l'écran PC. Il disparaît après détection ou annulation. Le scan fonctionne sur les images caméra existantes ; il ne demande pas de fermer l'application.

   Cadre le QR entier avec sa bordure blanche ; touche le viseur pour refaire la
   mise au point si nécessaire. Après la mise à jour du scan, **redémarre le PC
   Python et génère un nouveau QR** : le format compact remplace le certificat
   complet par son empreinte vérifiée en HTTPS. L'ancien QR reste compatible mais
   conserve sa densité élevée. Le zoom de scan revient temporairement à 1× hors
   enregistrement, puis le zoom précédent est restauré à la sortie du scan.
4. Attends l'affichage des réglages. Le QR expire après cinq minutes et ne peut servir qu'une fois ; génère-en un nouveau si nécessaire.
5. Ferme les dialogues d'administration sur le PC (sans quitter le photobooth). Ils bloquent volontairement les écritures mobiles pendant qu'ils sont ouverts.
6. Sur Android, change le décompte, la veille ou le son et touche le bouton **Enregistrer** correspondant. **Actualiser les réglages** recharge les valeurs du PC.

Pour arrêter l'accès : reviens au dialogue PC et touche **Révoquer et arrêter l'accès mobile**. Fermer simplement le dialogue le laisse actif, pour deux heures au maximum pour la session appairée. Un redémarrage PC ou Android nécessite un nouvel appairage. L'accès administrateur est distinct de l'accès caméra.

Contrôle matériel regroupé : appairer, modifier un décompte depuis Android après fermeture de l'admin PC, puis prendre une photo depuis le photobooth. Vérifier ensuite la nouvelle valeur en rouvrant l'admin PC. Cela valide ensemble QR, HTTPS, application du réglage et maintien de la capture. Voir [le contrat et les limites](ADMINISTRATION.md).

