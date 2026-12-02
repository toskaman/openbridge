package fr.openbridge.companion;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Français / English for the Companion screen. Settings > Language / Langue: Auto (system language, English when
 * it is neither), Français or English. The choice is saved and reported to the paired PC, so the glasses follow it
 * unless the owner set a separate glasses language there. Internal codes and log lines from the relay stay English.
 */
final class L {
    static final String PREF = "language";      // auto | fr | en
    static String lang = "en";
    private static final Map<String, String> FR = new HashMap<>();

    static {
        // ---- 0.30: header settings, ribbon labels ----
        FR.put("PC", "PC");
        // ---- 0.28: relay replies localized ----
        FR.put("Not paired with a PC", "Non appairé à un PC");
        FR.put("This control is no longer authorized", "Ce contrôle n'est plus autorisé");
        FR.put("This item only shows information", "Cet élément n'affiche que des informations");
        FR.put("Too many pending requests; wait for the PC", "Trop de demandes en attente ; attendez le PC");
        FR.put("Already sending…", "Envoi en cours…");
        FR.put("Could not queue the request", "Impossible de mettre la demande en file");
        FR.put("Could not queue the command", "Impossible de mettre la commande en file");
        FR.put("Could not queue oracle request", "Impossible de mettre la demande Oracle en file");
        FR.put("Could not queue the voice clip", "Impossible de mettre l'audio en file");
        FR.put("Could not queue the photo", "Impossible de mettre la photo en file");
        FR.put("Type a command first", "Saisissez d'abord une commande");
        FR.put("Command too long (500 characters max)", "Commande trop longue (500 caractères max)");
        FR.put("Too many pending commands; wait for the PC", "Trop de commandes en attente ; attendez le PC");
        FR.put("Empty transcript", "Transcription vide");
        FR.put("Photo too large", "Photo trop lourde");
        FR.put("Sent voice to your PC…", "Audio envoyé à votre PC…");
        FR.put("Oracle queued…", "Oracle mis en file…");
        FR.put("Sent — the answer will show on your glasses", "Envoyé — la réponse s'affichera sur vos lunettes");
        // ---- 0.27: themed dialogs, TalkBack, narrow pad ----
        FR.put("selected", "sélectionné");
        FR.put("9 themes, 3 button shapes: Nebula, Arctic, Aegis HUD…", "9 thèmes, 3 formes de boutons : Nebula, Arctic, Aegis HUD…");
        FR.put("Devices is now a station: tablet status, quick actions, self-test.", "Appareils est une station : état tablette, actions rapides, auto-test.");
        FR.put("Home widget, quick tiles and a live relay notification.", "Widget d'accueil, tuiles rapides et notification relais en direct.");
        // ---- 0.26: rich notification, tiles, shortcuts, dashboard widget ----
        FR.put("OpenBridge relay", "Relais OpenBridge");
        FR.put("Connected", "Connecté");
        FR.put("Talk", "Parler");
        FR.put("Pause scans", "Suspendre les scans");
        FR.put("Resume scans", "Reprendre les scans");
        FR.put("Scans on", "Scans actifs");
        FR.put("Scans off", "Scans coupés");
        FR.put("Voice", "Voix");
        // ---- 0.25: tablet command center ----
        FR.put("DEVICES", "APPAREILS");
        FR.put("tap to manage", "toucher pour gérer");
        FR.put("PC online", "PC en ligne");
        FR.put("PC offline", "PC hors ligne");
        // ---- 0.24: guided pairing, hold tip, humanized errors, string audit ----
        FR.put("PAIR WITH YOUR PC", "APPAIREZ VOTRE PC");
        FR.put("Open OpenBridge on your PC", "Ouvrez OpenBridge sur votre PC");
        FR.put("Put both on the same Wi-Fi", "Mettez les deux sur le même Wi-Fi");
        FR.put("this tablet", "cette tablette");
        FR.put("Click Pair on the PC, then scan its QR code", "Cliquez sur Appairer sur le PC, puis scannez son QR code");
        FR.put("Tip: hold a button to send — a tap never sends.", "Astuce : maintenez un bouton pour envoyer — un appui bref n'envoie jamais.");
        FR.put("Found automatically on your network", "Trouvé automatiquement sur votre réseau");
        FR.put("Not found automatically (network err ", "Non trouvé automatiquement (réseau err ");
        FR.put("). On the PC, use address: ", "). Sur le PC, utilisez l'adresse : ");
        FR.put("control", "contrôle");
        FR.put("controls", "contrôles");
        FR.put("authorized by your PC", "autorisés par votre PC");
        FR.put("Watch", "Montre");
        FR.put("Phone", "Téléphone");
        FR.put("relay", "relais");
        FR.put("OUT", "ÉMIS");
        FR.put("IN", "REÇU");
        FR.put("msgs", "msgs");
        FR.put("Turn on location (needed by Android %s)", "Activez la localisation (exigée par Android %s)");
        FR.put("Scans run only while this app is open, only on a signed request from your paired PC, and never use location data. ", "Les scans ne tournent que quand cette app est ouverte, uniquement sur demande signée de votre PC appairé, et n'utilisent jamais la localisation. ");
        FR.put("The relay itself can run in the background (notification shown). Voice is sent only to your paired PC.", "Le relais lui-même peut tourner en fond (notification affichée). La voix n'est envoyée qu'à votre PC appairé.");
        FR.put("OpenBridge on your PC will be able to send ALL commands to this device's controls without asking you each time. Only allow this on your own devices. You can revoke it here at any moment.", "OpenBridge sur votre PC pourra envoyer TOUTES les commandes aux contrôles de cet appareil sans demander à chaque fois. N'autorisez que vos propres appareils. Vous pouvez révoquer ici à tout moment.");
        FR.put("Paired. Ask me anything — type, or tap the orb to talk.", "Appairé. Demandez-moi ce que vous voulez — écrivez, ou touchez l'orbe pour parler.");
        FR.put("Pairing removed. Open OpenBridge on your PC to pair again.", "Appairage supprimé. Ouvrez OpenBridge sur votre PC pour appairer de nouveau.");
        FR.put("Send", "Envoyer");
        FR.put("Stop recording", "Arrêter l'enregistrement");
        FR.put("Speak", "Parler");
        // ---- 0.23: Devices staleness + connection self-test + station mode ----
        FR.put("Station", "Station");
        FR.put("Station mode (desk display)", "Mode station (écran de bureau)");
        FR.put("Keeps the screen on; dims to a clock after 10 idle minutes.", "Garde l'écran allumé ; bascule sur une horloge après 10 minutes sans toucher.");
        FR.put("alerts", "alertes");
        FR.put("Connection test", "Test de connexion");
        FR.put("Run connection test", "Lancer le test de connexion");
        FR.put("Testing…", "Test en cours…");
        FR.put("Stale", "Périmé");
        FR.put("Stale - PC offline?", "Périmé - PC hors ligne ?");
        FR.put("Bluetooth", "Bluetooth");
        // ---- 0.22: SettingsActivity async apps list ----
        FR.put("Loading apps…", "Chargement des apps…");
        // ---- 0.21: Aegis cinematic HUD theme ----
        FR.put("Tactical HUD, phosphor on black", "HUD tactique, phosphore sur noir");
        // ---- 0.20: P0/P1 stability fixes ----
        FR.put("Sent to your PC…", "Envoyé à votre PC…");
        // ---- 0.19: editorial Devices dashboard & theme mood swatches ----
        FR.put("Your devices", "Vos appareils");
        FR.put("checking…", "vérification…");
        FR.put("Midnight slate, cornflower blue", "Ardoise minuit, bleu barbeau");
        FR.put("True black, glacial ice", "Noir profond, glace polaire");
        FR.put("Warm paper, petrol ink", "Papier chaud, encre pétrole");
        FR.put("Umber dusk, terracotta", "Crépuscule ombre, terracotta");
        FR.put("Deep pine, aged brass", "Pin profond, laiton patiné");
        FR.put("Oxblood, rose garnet", "Lie-de-vin, grenat rose");
        FR.put("Smoked plum, satin gold", "Prune fumée, or satiné");
        FR.put("Graphite, platinum", "Graphite, platine");
        // ---- 0.18: appearance themes, button shapes, Devices station ----
        FR.put("Appearance", "Apparence");
        FR.put("Theme", "Thème");
        FR.put("Button shape", "Forme des boutons");
        FR.put("mDNS", "mDNS");
FR.put("Live", "Actif");
FR.put("Idle", "Veille");
FR.put("No devices", "Aucun appareil");
FR.put("Auto brightness (light sensor)", "LuminositÃ© auto (capteur de lumiÃ¨re)");
FR.put("Turn off in dark rooms for full manual slider control.", "DÃ©sactivez dans le noir pour un contrÃ´le manuel complet.");
FR.put("Keep relay awake (CPU + Wi-Fi)", "Garder le relais Ã©veillÃ© (CPU + Wi-Fi)");
FR.put("Uses more battery; keeps the relay reachable with the screen off.", "Consomme plus de batterie ; garde le relais joignable Ã©cran Ã©teint.");
        FR.put("LAN only", "R\u00e9seau local");
        FR.put("announced", "annonc\u00e9");
        FR.put("Aegis HUD uses fixed angular corners.", "Aegis HUD utilise des coins anguleux fixes.");
        FR.put("Pill", "Pilule");
        FR.put("Rounded", "Arrondi");
        FR.put("Square", "Carré");
        FR.put("Applies at once, on every screen.", "Appliqué aussitôt, sur tous les écrans.");
        FR.put("This tablet", "Cette tablette");
        FR.put("Quick actions", "Actions rapides");
        FR.put("Wi-Fi", "Wi-Fi");
        FR.put("Relay", "Relais");
        FR.put("listening", "à l'écoute");
        FR.put("not running", "arrêté");
        FR.put("Unknown", "Inconnu");
        FR.put("charging", "en charge");
        // ---- 0.17: QR-code pairing ----
        FR.put("Pair by scanning the QR code shown on the PC: nothing to type.", "Appairez en scannant le QR code affiché sur le PC : rien à saisir.");
        FR.put("PAIRING: SCAN THE QR CODE ON YOUR PC", "APPAIRAGE : SCANNEZ LE QR CODE SUR VOTRE PC");
        FR.put("Scan the QR code", "Scanner le QR code");
        FR.put("Type the code", "Saisir le code");
        FR.put("Code shown on the PC", "Code affiché sur le PC");
        FR.put("Pair", "Appairer");
        FR.put("Scan the QR code shown on your PC.", "Scannez le QR code affiché sur votre PC.");
        FR.put("Type the code shown under the QR code on your PC.", "Saisissez le code affiché sous le QR code sur votre PC.");
        FR.put("Point the camera at the QR code on the PC, then open the link it shows.", "Visez le QR code du PC avec l'appareil photo, puis ouvrez le lien proposé.");
        FR.put("Code received. Finishing the pairing with your PC…", "Code reçu. Fin de l'appairage avec votre PC…");
        FR.put("Pairing code received from the PC", "Code d'appairage reçu du PC");
        FR.put("No pairing is waiting. Press Pair on the PC, then scan again.", "Aucun appairage en attente. Appuyez sur Appairer sur le PC, puis scannez de nouveau.");
        FR.put("Pairing locked; reopen the app.", "Appairage bloqué ; rouvrez l'app.");
        FR.put("This pairing code was already used.", "Ce code d'appairage a déjà servi.");
        FR.put("This QR code is for another device.", "Ce QR code est pour un autre appareil.");
        FR.put("This QR code is from an older pairing. Scan the one on the PC now.", "Ce QR code vient d'un ancien appairage. Scannez celui affiché maintenant sur le PC.");
        FR.put("Not an OpenBridge pairing code.", "Ce n'est pas un code d'appairage OpenBridge.");
        FR.put("Pairing failed on this device; press Pair on the PC again.", "L'appairage a échoué sur cet appareil ; appuyez de nouveau sur Appairer sur le PC.");
        // ---- 0.16: custom controls (layout v3) and on-device editor ----
        FR.put("New in", "Nouveau dans la");
        FR.put("Your own screens: tabs, sections, switches, sliders, theme.", "Vos propres écrans : onglets, sections, interrupteurs, curseurs, thème.");
        FR.put("Edit them here: tap Edit, then a control.", "Modifiez-les ici : touchez Modifier, puis un contrôle.");
        FR.put("Name your devices on the PC, then say \"start PC1\" or \"turn on the USB lamp port\".", "Nommez vos appareils sur le PC, puis dites « démarre le PC1 » ou « allume le port USB lampe ».");
        FR.put("Messages in your language, and the PC updates this app for you.", "Des messages dans votre langue, et le PC met cette app à jour pour vous.");
        FR.put("Edit", "Modifier");
        FR.put("Done", "Terminé");
        FR.put("Edit mode: tap a control to change it", "Mode édition : touchez un contrôle pour le modifier");
        FR.put("Edit mode off", "Mode édition terminé");
        FR.put("Add", "Ajouter");
        FR.put("Generate", "Générer");
        FR.put("Generate from my devices", "Générer depuis mes appareils");
        FR.put("Replace this screen with a layout made from the devices your PC found? You can edit it afterwards.", "Remplacer cet écran par une mise en page faite à partir des appareils trouvés par votre PC ? Vous pourrez la modifier ensuite.");
        FR.put("Columns", "Colonnes");
        FR.put("Main", "Principal");
        FR.put("no result yet", "pas encore de résultat");
        FR.put("Hold the control to send", "Maintenez le contrôle pour envoyer");
        FR.put("Run", "Lancer");
        FR.put("Set", "Régler");
        FR.put("Hold Set to send", "Maintenez Régler pour envoyer");
        FR.put("Move up", "Monter");
        FR.put("Move down", "Descendre");
        FR.put("Icon…", "Icône…");
        FR.put("Color…", "Couleur…");
        FR.put("Normal width", "Largeur normale");
        FR.put("Full width", "Pleine largeur");
        FR.put("Page…", "Page…");
        FR.put("Remove", "Retirer");
        FR.put("No icon", "Sans icône");
        FR.put("Theme color", "Couleur du thème");
        FR.put("Icon", "Icône");
        FR.put("Color", "Couleur");
        FR.put("Page (tab)", "Page (onglet)");
        FR.put("Save", "Enregistrer");
        FR.put("Sent to your PC…", "Envoyé à votre PC…");
        FR.put("green", "vert"); FR.put("amber", "ambre"); FR.put("red", "rouge"); FR.put("blue", "bleu"); FR.put("grey", "gris");
        FR.put("It disappears from this screen; your PC keeps the profile so you can add it back.", "Il disparaît de cet écran ; votre PC garde le profil pour pouvoir le remettre.");
        FR.put("Nothing to add: your PC has no other ready control for this screen", "Rien à ajouter : votre PC n'a pas d'autre contrôle prêt pour cet écran");
        FR.put("Add a control", "Ajouter un contrôle");
        FR.put("  (switch)", "  (interrupteur)");
        FR.put("  (slider)", "  (curseur)");
        FR.put("Tap Add to put your first control here.", "Touchez Ajouter pour placer votre premier contrôle ici.");
        FR.put("No controls yet.", "Aucun contrôle pour l'instant.");
        FR.put("Run \"%s\" now?", "Lancer « %s » maintenant ?");
        FR.put("Remove \"%s\"?", "Retirer « %s » ?");
        FR.put("Hold Set to send %s", "Maintenez Régler pour envoyer %s");
        FR.put("This screen has no custom layout yet", "Cet écran n'a pas encore de mise en page personnalisée");
        FR.put("Editing from this screen is turned off on the PC", "La modification depuis cet écran est désactivée sur le PC");
        // ---- 0.15: Glasses, Devices, Sensors, Settings, Diagnostics, AI pages ----
        FR.put("connected", "connectées");
        FR.put("At home", "Maison");
        FR.put("Turn the phone sensors on in the Sensors page.", "Activez les capteurs du téléphone depuis la page Capteurs.");
        FR.put("Phone mode", "Mode telephone");
        FR.put("Session started", "Séance démarrée");
        FR.put("Session stopped", "Séance arrêtée");
        FR.put("Command model", "Modèle de commandes");
        FR.put("Last command", "Dernière commande");
        FR.put("not connected", "non connectées");
        FR.put("AI on this phone", "IA sur ce téléphone");
        FR.put("A small model and speech-to-text running on the phone, without the PC or the internet.", "Un petit modèle et la dictée qui tournent sur le téléphone, sans le PC ni internet.");
        FR.put("Engine and models", "Moteur et modèles");
        FR.put("Models are copied from the PC: openbridge companion ai push (USB debugging on).", "Les modèles sont copiés depuis le PC : openbridge companion ai push (débogage USB activé).");
        FR.put("When the phone answers", "Quand le téléphone répond");
        FR.put("Summarise long messages for the glasses", "Résumer les longs messages pour les lunettes");
        FR.put("Wake word \"OK Bridge\"", "Mot d'éveil \"OK Bridge\"");
        FR.put("The wake word needs the speech model on the phone.", "Le mot d'éveil a besoin du modèle de dictée sur le téléphone.");
        FR.put("The wake word keeps the microphone on with a visible notification and uses more battery. Off by default.", "Le mot d'éveil garde le micro allumé avec une notification visible et consomme plus de batterie. Désactivé par défaut.");
        FR.put("Try it", "Essayer");
        FR.put("Ask the phone…", "Demandez au téléphone…");
        FR.put("Ask the phone", "Demander au téléphone");
        FR.put("Open the Oracle (voice)", "Ouvrir l'Oracle (voix)");
        FR.put("Always on the phone", "Toujours sur le téléphone");
        FR.put("Always on the PC", "Toujours sur le PC");
        FR.put("Auto: on the phone when the PC is away", "Auto : sur le téléphone quand le PC est absent");
        FR.put("Engine", "Moteur");
        FR.put("not in this build", "absent de cette version");
        FR.put("Language model", "Modèle de langage");
        FR.put("Speech model", "Modèle de dictée");
        FR.put("Threads", "Cœurs utilisés");
        FR.put("Last answer", "Dernière réponse");
        FR.put("Last dictation", "Dernière dictée");
        FR.put("No model on the phone yet.", "Pas encore de modèle sur le téléphone.");
        FR.put("Thinking…", "Je réfléchis…");
        FR.put("No answer.", "Pas de réponse.");
        FR.put("Devices", "Appareils");
        FR.put("What each device is doing, sent by your PC.", "Ce que fait chaque appareil, envoyé par votre PC.");
        FR.put("Glasses", "Lunettes");
        FR.put("Phone sensors", "Capteurs du téléphone");
        FR.put("on", "activés");
        FR.put("off", "désactivés");
        FR.put("The PC sends the other devices while OpenBridge runs on it (glasses hub).", "Le PC envoie les autres appareils quand OpenBridge tourne dessus (hub des lunettes).");
        FR.put("Updated", "Mis à jour il y a");
        FR.put("Diagnostics", "Diagnostic");
        FR.put("Kept in memory only. Export it when you report a problem.", "Gardé en mémoire uniquement. Exportez-le pour signaler un problème.");
        FR.put("Link", "Liaison");
        FR.put("PC requests (answer time)", "Requêtes du PC (temps de réponse)");
        FR.put("Recent log", "Journal récent");
        FR.put("Export", "Exporter");
        FR.put("chunks", "paquets");
        FR.put("errors", "erreurs");
        FR.put("gestures", "gestes");
        FR.put("Mirror frames", "Images de l'aperçu");
        FR.put("Profile", "Profil");
        FR.put("Standalone", "Mode autonome");
        FR.put("driving the glasses", "pilote les lunettes");
        FR.put("ready", "prêt");
        FR.put("What your glasses show, and how to drive them from the phone.", "Ce qu'affichent vos lunettes, et comment les piloter depuis le téléphone.");
        FR.put("On the glasses now", "Sur les lunettes en ce moment");
        FR.put("Navigate", "Naviguer");
        FR.put("Next", "Suivant");
        FR.put("Open", "Ouvrir");
        FR.put("Back", "Retour");
        FR.put("Home", "Accueil");
        FR.put("Volume keys: up = next, down = back", "Touches volume : + suivant, − retour");
        FR.put("Controls in the notification and lock screen", "Commandes dans la notification et l'écran verrouillé");
        FR.put("With the notification controls on, the volume keys drive the glasses even with the screen off.", "Avec les commandes en notification, les touches de volume pilotent les lunettes même écran éteint.");
        FR.put("Brightness", "Luminosité");
        FR.put("Reconnect the glasses", "Reconnecter les lunettes");
        FR.put("Close the ENGO app first: the glasses accept one connection at a time.", "Fermez d'abord l'app ENGO : les lunettes n'acceptent qu'une connexion à la fois.");
        FR.put("Turn the crown: next / back", "Tournez la couronne : suivant / retour");
        FR.put("The glasses are not connected.", "Les lunettes ne sont pas connectées.");
        FR.put("Connecting…", "Connexion…");
        FR.put("Connected.", "Connectées.");
        FR.put("Not connected.", "Non connectées.");
        FR.put("Updated live from the frames sent to the glasses", "Mis à jour en direct depuis les images envoyées aux lunettes");
        FR.put("Battery", "Batterie");
        FR.put("Battery unknown", "Batterie inconnue");
        FR.put("Nothing shown yet: the picture appears as soon as something is sent to the glasses.", "Rien d'affiché pour l'instant : l'image apparaît dès que quelque chose est envoyé aux lunettes.");
        FR.put("Glasses remote", "Télécommande des lunettes");
        FR.put("Volume up = next, volume down = back", "Volume + = suivant, volume − = retour");
        FR.put("Glasses: next", "Lunettes : suivant");
        FR.put("Oracle", "Oracle");
        FR.put("Settings", "Réglages");
        FR.put("Sensors", "Capteurs");
        FR.put("The Oracle is turned off for this device.", "L'Oracle est désactivé sur cet appareil.");
        FR.put("Not paired — pair PC first", "Non appairé — appairez d'abord le PC");
        FR.put("phone", "téléphone");
        FR.put("Bike", "Vélo");
        FR.put("Work", "Bureau");
        FR.put("Phone sensors on", "Capteurs du téléphone actifs");
        FR.put("GPS, compass and sport sensors for your glasses", "GPS, boussole et capteurs sport pour vos lunettes");
        FR.put("The phone's GPS, compass and your sport sensors, for the glasses' sport and navigation screens.", "Le GPS, la boussole du téléphone et vos capteurs sport, pour les écrans sport et navigation des lunettes.");
        FR.put("Share with the PC for the glasses", "Partager avec le PC pour les lunettes");
        FR.put("Off by default. When on, your position and sensor values go only to your paired PC, encrypted, and a notification stays visible.", "Désactivé par défaut. Activé, votre position et vos capteurs vont uniquement à votre PC appairé, chiffrés, et une notification reste visible.");
        FR.put("Sport sensors", "Capteurs sport");
        FR.put("Search for sensors (10 s)", "Chercher des capteurs (10 s)");
        FR.put("Heart rate belts, foot pods, speed / cadence sensors, power meters and smart trainers (standard Bluetooth profiles).", "Ceintures cardio, capteurs de foulée, vitesse / cadence, capteurs de puissance et home-trainers (profils Bluetooth standard).");
        FR.put("Visual Oracle", "Oracle visuel");
        FR.put("Take a photo, ask a question: the answer appears on your glasses.", "Prenez une photo, posez une question : la réponse s'affiche dans vos lunettes.");
        FR.put("Photo → Oracle", "Photo → Oracle");
        FR.put("No sensor added yet.", "Aucun capteur ajouté.");
        FR.put("Searching…", "Recherche…");
        FR.put("Tap a sensor to add it", "Touchez un capteur pour l'ajouter");
        FR.put("No sensor found. Wake it up (wear the belt, spin the wheel) and search again.", "Aucun capteur trouvé. Réveillez-le (mettez la ceinture, faites tourner la roue) et relancez.");
        FR.put("heart rate", "cardio");
        FR.put("running speed", "vitesse de course");
        FR.put("speed / cadence", "vitesse / cadence");
        FR.put("power", "puissance");
        FR.put("smart trainer", "home-trainer");
        FR.put("waiting for a fix…", "recherche du signal…");
        FR.put("Compass", "Boussole");
        FR.put("Possible fall", "Chute possible");
        FR.put("Modules, profiles, messages on the glasses, standalone mode.", "Modules, profils, messages sur les lunettes, mode autonome.");
        FR.put("Modules", "Modules");
        FR.put("The PC sees the same switches (Controls > Modules) and the glasses hide the menus that are off.", "Le PC voit les mêmes interrupteurs (Contrôles > Modules) et les lunettes masquent les menus désactivés.");
        FR.put("Profiles", "Profils");
        FR.put("Switch automatically", "Changer automatiquement");
        FR.put("Messages on the glasses", "Messages sur les lunettes");
        FR.put("Notification access: allowed", "Accès aux notifications : autorisé");
        FR.put("Allow notification access", "Autoriser l'accès aux notifications");
        FR.put("Hide the text (sender only)", "Masquer le texte (expéditeur seul)");
        FR.put("Change the quiet hours", "Changer les heures calmes");
        FR.put("Apps whose messages reach the glasses:", "Apps dont les messages arrivent dans les lunettes :");
        FR.put("Show all apps", "Afficher toutes les apps");
        FR.put("Standalone mode", "Mode autonome");
        FR.put("Drive the glasses from the phone when the PC is away", "Piloter les lunettes depuis le téléphone quand le PC est absent");
        FR.put("After 20 s without the PC, the phone shows the clock, messages, sport and Oracle answers on the glasses. The PC takes over again by itself, and gets the sport sessions.", "Après 20 s sans le PC, le téléphone affiche l'heure, les messages, le sport et les réponses de l'Oracle dans les lunettes. Le PC reprend la main tout seul et récupère les séances de sport.");
        FR.put("More", "Plus");
        FR.put("Diagnostics and log", "Diagnostic et journal");
        FR.put("Messages", "Messages");
        FR.put("Sport", "Sport");
        FR.put("TV", "TV");
        FR.put("Vacuum", "Aspirateur");
        FR.put("Tap to use a profile now; hold to change its rule.", "Touchez pour utiliser un profil ; appui long pour changer sa règle.");
        FR.put("by hand", "à la main");
        FR.put("when a sport sensor connects", "quand un capteur sport se connecte");
        FR.put("on a Wi-Fi network (to set)", "sur un réseau Wi-Fi (à choisir)");
        FR.put("on Wi-Fi", "sur le Wi-Fi");
        FR.put("Connect to the network first (Android needs location access to read its name).", "Connectez-vous d'abord au réseau (Android demande l'accès à la position pour lire son nom).");
        FR.put("Quiet hours", "Heures calmes");
        FR.put("No messaging app found.", "Aucune app de messagerie trouvée.");
        FR.put("No PC: phone mode", "Sans PC : mode telephone");
        FR.put("messages", "messages");
        FR.put("No messages", "Aucun message");
        FR.put("New message", "Nouveau message");
        FR.put("SPEED", "VITESSE");
        FR.put("DIST", "DIST");
        FR.put("TIME", "TEMPS");
        FR.put("Open = start", "Ouvrir = depart");
        FR.put("Ask on the phone", "Demandez sur le telephone");
        FR.put("Photo + question → the answer on your glasses.", "Photo + question → la réponse dans vos lunettes.");
        FR.put("Take a photo", "Prendre une photo");
        FR.put("What is this?", "Qu'est-ce que c'est ?");
        FR.put("Ask the Oracle", "Demander à l'Oracle");
        FR.put("No camera app on this phone.", "Aucune app appareil photo sur ce téléphone.");
        FR.put("The photo could not be read.", "La photo n'a pas pu être lue.");
        FR.put("Wake word", "Mot d'éveil");
        FR.put("Listening for \"OK Bridge\"", "À l'écoute de \"OK Bridge\"");
        FR.put("On the phone only. Tap to turn off.", "Sur le téléphone uniquement. Touchez pour désactiver.");
        FR.put("Sent — the answer will show on your glasses", "Envoyé — la réponse s'affichera dans vos lunettes");
        FR.put("Photo too large", "Photo trop grande");
        FR.put("Could not queue the photo", "Impossible d'envoyer la photo");
        FR.put("Paired", "Appairé");
        FR.put("ACTIVITY", "ACTIVITÉ");
        FR.put("Allow", "Autoriser");
        FR.put("Allow Bluetooth scanning", "Autoriser le scan Bluetooth");
        FR.put("Allow full control?", "Autoriser le contrôle total ?");
        FR.put("Allowed", "Autorisé");
        FR.put("Allowed — the PC may act without asking", "Autorisé — le PC peut agir sans demander");
        FR.put("Android blocked the request dialog. Allow the permission on the page that just opened.", "Android a bloqué la demande. Autorisez la permission sur la page qui vient de s'ouvrir.");
        FR.put("Ask OpenBridge…", "Demandez à OpenBridge…");
        FR.put("Ask OpenBridge…  e.g. Start my vacuum", "Demandez à OpenBridge…  ex. Lance l'aspirateur");
        FR.put("Auto", "Auto");
        FR.put("Available", "Disponible");
        FR.put("BLUETOOTH", "BLUETOOTH");
        FR.put("Background relay", "Relais en arrière-plan");
        FR.put("Background relay started", "Relais en arrière-plan démarré");
        FR.put("Background relay stopped", "Relais en arrière-plan arrêté");
        FR.put("Bluetooth LE hardware", "Matériel Bluetooth LE");
        FR.put("Bluetooth scans", "Scans Bluetooth");
        FR.put("CONTROLS", "COMMANDES");
        FR.put("Cancel", "Annuler");
        FR.put("Cancelled", "Annulé");
        FR.put("Companion", "Companion");
        FR.put("Companion started", "Companion démarré");
        FR.put("Confirm", "Confirmer");
        FR.put("Disabled in Settings", "Désactivée dans les paramètres");
        FR.put("ENTER THIS CODE IN OPENBRIDGE ON YOUR PC", "SAISISSEZ CE CODE DANS OPENBRIDGE SUR VOTRE PC");
        FR.put("EXCHANGING", "ÉCHANGE");
        FR.put("Enter the code shown below on your PC.", "Saisissez sur votre PC le code affiché ci-dessous.");
        FR.put("Flow view off", "Vue des flux désactivée");
        FR.put("Flow view on", "Vue des flux activée");
        FR.put("Full control", "Contrôle total");
        FR.put("Full control allowed on this device", "Contrôle total autorisé sur cet appareil");
        FR.put("Full control revoked on this device", "Contrôle total retiré sur cet appareil");
        FR.put("Got it — working on it…", "Compris — je m'en occupe…");
        FR.put("Granted", "Accordée");
        FR.put("Hi. Ask me anything — type, or tap the orb to talk.", "Bonjour. Demandez-moi ce que vous voulez — écrivez, ou touchez l'orbe pour parler.");
        FR.put("Hide", "Masquer");
        FR.put("Hold the button to send", "Maintenez le bouton pour envoyer");
        FR.put("Hold, then confirm", "Maintenez, puis confirmez");
        FR.put("I didn't catch that.", "Je n'ai pas compris.");
        FR.put("I'm listening…", "Je vous écoute…");
        FR.put("LINK", "LIAISON");
        FR.put("LISTENING", "J'ÉCOUTE");
        FR.put("LIVE", "EN DIRECT");
        FR.put("Language", "Langue");
        FR.put("Location services", "Localisation");
        FR.put("Messages on my glasses", "Messages sur mes lunettes");
        FR.put("Microphone declined — type instead.", "Micro refusé — écrivez plutôt.");
        FR.put("Microphone unavailable.", "Micro indisponible.");
        FR.put("NOT PAIRED", "NON APPAIRÉ");
        FR.put("No BLE", "Pas de BLE");
        FR.put("No Bluetooth adapter on this device.", "Pas d'adaptateur Bluetooth sur cet appareil.");
        FR.put("No answer from the PC — timed out.", "Pas de réponse du PC — délai dépassé.");
        FR.put("None", "Aucune");
        FR.put("Not granted yet", "Pas encore accordée");
        FR.put("Not paired", "Non appairé");
        FR.put("Not present", "Absent");
        FR.put("Not yet", "Pas encore");
        FR.put("OFFLINE", "HORS LIGNE");
        FR.put("Off", "Désactivé");
        FR.put("Off (Android 11 and older)", "Désactivée (Android 11 et avant)");
        FR.put("Offline", "Hors ligne");
        FR.put("On", "Activé");
        FR.put("Open OpenBridge on your PC to pair this device.", "Ouvrez OpenBridge sur votre PC pour appairer cet appareil.");
        FR.put("PAIRED", "APPAIRÉ");
        FR.put("PAIRING", "APPAIRAGE");
        FR.put("Pair with your PC first.", "Appairez d'abord votre PC.");
        FR.put("Paired", "Appairé");
        FR.put("Paired with a PC", "Appairé à un PC");
        FR.put("Paired. Ask me anything — type, or tap the orb to talk.", "Appairé. Demandez-moi ce que vous voulez — écrivez, ou touchez l'orbe pour parler.");
        FR.put("Pairing removed. Open OpenBridge on your PC to pair again.", "Appairage supprimé. Ouvrez OpenBridge sur votre PC pour appairer à nouveau.");
        FR.put("Pairing requested by a PC", "Appairage demandé par un PC");
        FR.put("Pairing…", "Appairage…");
        FR.put("Paused", "En pause");
        FR.put("Paused by you", "Mis en pause par vous");
        FR.put("QUICK CONTROLS", "COMMANDES RAPIDES");
        FR.put("READY", "PRÊT");
        FR.put("RECEIVING", "RÉCEPTION");
        FR.put("Remove pairing", "Supprimer l'appairage");
        FR.put("SCANNING NEARBY", "SCAN À PROXIMITÉ");
        FR.put("SCANS", "SCANS");
        FR.put("SENDING", "ENVOI");
        FR.put("SPEAKING", "JE PARLE");
        FR.put("SYSTEM & PERMISSIONS", "SYSTÈME ET AUTORISATIONS");
        FR.put("Scan permission", "Permission de scan");
        FR.put("Scanning", "Scan en cours");
        FR.put("Scans", "Scans");
        FR.put("Scans paused by you", "Scans mis en pause par vous");
        FR.put("Scans resumed", "Scans repris");
        FR.put("Sending…", "Envoi…");
        FR.put("Set up everything", "Tout configurer");
        FR.put("Show", "Afficher");
        FR.put("Starting…", "Démarrage…");
        FR.put("System Bluetooth app", "Appli Bluetooth système");
        FR.put("THINKING", "RÉFLEXION");
        FR.put("Tap the orb or Stop to send (15 s max).", "Touchez l'orbe ou Stop pour envoyer (15 s max).");
        FR.put("Too short — hold a little longer.", "Trop court — maintenez un peu plus.");
        FR.put("Turn Bluetooth on from the quick settings panel, then come back.", "Activez le Bluetooth depuis les réglages rapides, puis revenez.");
        FR.put("Turn Bluetooth on in Settings > Remotes & Accessories, then come back.", "Activez le Bluetooth dans Paramètres > Télécommandes et accessoires, puis revenez.");
        FR.put("Turn on Bluetooth", "Activer le Bluetooth");
        FR.put("Turning Bluetooth on…", "Activation du Bluetooth…");
        FR.put("View flows", "Voir les flux");
        FR.put("Voice cancelled.", "Voix annulée.");
        FR.put("Voice recording is not supported on this device.", "L'enregistrement vocal n'est pas pris en charge sur cet appareil.");
        FR.put("WAITING FOR YOUR PC", "EN ATTENTE DE VOTRE PC");
        FR.put("While this app is open", "Tant que l'appli est ouverte");
        FR.put("Yes", "Oui");
        FR.put("hold to send", "maintenir pour envoyer");
        FR.put("Oracle ENGO", "Oracle ENGO");
        FR.put("Live mic -> ENGO 3", "Micro direct -> ENGO 3");
        FR.put("Listening… speak naturally", "J'écoute… parlez naturellement");
        FR.put("Stop Oracle", "Arrêter Oracle");
        FR.put("Last question", "Dernière question");
        FR.put("ENGO 3 answer", "Réponse ENGO 3");
        FR.put("ENGO 3 Controls", "Contrôles ENGO 3");
        FR.put("Requested ENGO 3 controls…", "Contrôles ENGO 3 demandés…");
    }

    private L() {}

    static String setting(Context c) {
        return prefs(c).getString(PREF, "auto");
    }

    static void init(Context c) {
        String s = setting(c);
        lang = "fr".equals(s) || "en".equals(s) ? s : ("fr".equals(Locale.getDefault().getLanguage()) ? "fr" : "en");
    }

    /** The language in use (fr or en), resolving Auto against the system language. */
    static String resolved(Context c) {
        init(c);
        return lang;
    }

    /** auto -> fr -> en -> auto. Returns the new setting. */
    static String cycle(Context c) {
        String s = setting(c);
        String next = "auto".equals(s) ? "fr" : "fr".equals(s) ? "en" : "auto";
        prefs(c).edit().putString(PREF, next).apply();
        init(c);
        return next;
    }

    static String label(Context c) {
        String s = setting(c);
        return "Language / Langue : " + ("fr".equals(s) ? "Français" : "en".equals(s) ? "English" : t("Auto"));
    }

    static String t(String en) {
        if (!"fr".equals(lang)) return en;
        String f = FR.get(en);
        return f != null ? f : en;
    }

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences("openbridge-ui", Context.MODE_PRIVATE);
    }
}
