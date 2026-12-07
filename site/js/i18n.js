/* OpenBridge site: English is in the HTML; French lives here. Choice: ?lang=, then saved choice, then browser language. */
(function () {
  'use strict';
  var FR = {
    /* nav & footer */
    'nav.skip': 'Aller au contenu', 'nav.try': 'Essayer', 'nav.compat': 'Compatibilité', 'nav.bench': 'Benchmarks',
    'nav.partners': 'Partenaires', 'nav.cta': 'Devenir partenaire', 'nav.integrate': 'Intégrer',
    'foot.by': 'OpenBridge, conçu par un développeur indépendant.', 'foot.start': 'Par où commencer',
    'foot.security': 'Sécurité', 'foot.privacy': 'Confidentialité', 'foot.licensing': 'Licences', 'foot.new': 'Nouveautés', 'foot.roadmap': 'Feuille de route',
    'foot.notrack': 'Open source sous licence GNU AGPL-3.0 ; kit d\'intégration sous Apache 2.0. Aucun traceur sur ce site. La vidéo ne se charge depuis YouTube que si vous appuyez sur lecture.',
    'lvl.real': 'Matériel réel', 'lvl.vm': 'Machines virtuelles', 'lvl.off': 'Émulateurs officiels', 'lvl.emu': 'Émulateur, matériel à venir', 'lvl.emuwait': 'Émulateur, lunettes en route',

    /* integrate */
    'int.title': 'Venez avec votre appareil, repartez avec une intégration : OpenBridge',
    'int.h1': 'Venez avec votre appareil, repartez avec une intégration.',
    'int.p': 'Déposez la description OpenAPI de votre appareil. Vous obtenez un adaptateur OpenBridge (réglages typés relus sur l’appareil avec annulation exacte, commandes, refus), un émulateur de votre appareil et des tests qui passent dès le premier jour. Tout est généré ici, dans votre navigateur : rien n’est envoyé.',
    'int.in': '1. Votre description d’API', 'int.drop': 'Déposez ici un fichier OpenAPI 3 (JSON), ou cliquez pour en choisir un',
    'int.paste': 'Ou collez-la', 'int.name': 'Nom de l’appareil', 'int.cat': 'Catégorie', 'int.go': 'Générer l’intégration',
    'int.example': 'Charger l’exemple',
    'int.rules': 'Les règles sont fixes et publiques : un champ borné que l’appareil renvoie aussi devient un réglage (relu, annulation exacte) ; un POST sans corps, ou un champ qu’il ne renvoie pas, devient une commande ; tout ce qui touche au firmware, aux mises à jour, aux réinitialisations, au déverrouillage ou aux mots de passe est toujours refusé ; le reste est listé avec la raison. Même résultat que <code>openbridge partner new NOM --from-openapi FICHIER</code>.',
    'int.out': '2. Ce qu’OpenBridge en fera', 'int.th.what': 'Quoi', 'int.th.name': 'Nom', 'int.th.ep': 'Point d’accès', 'int.th.allowed': 'Autorisé',
    'int.files': '3. Vos fichiers', 'int.zip': 'Tout télécharger (.zip)', 'int.one': 'Télécharger ce fichier',
    'int.next': 'Décompressez à la racine de votre dossier OpenBridge et lancez <code>python -m unittest tests.partners.test_SLUG -v</code>. Le code généré est sous Apache-2.0 et vous appartient. Envoyez-nous ensuite le README : un ingénieur partenaire relit le mapping avec vous.',
    'int.guide': 'Guide d’intégration', 'int.plans': 'Formules',
    'int.k.read': 'Lu', 'int.k.set': 'Réglage', 'int.k.cmd': 'Commande', 'int.k.no': 'Refusé', 'int.k.skip': 'Écarté :',
    'int.e.json': 'Ce n’est pas du JSON valide. Descriptions YAML : convertissez-les d’abord en JSON.',

    /* home */
    'home.title': 'OpenBridge : donnez à votre matériel des pouvoirs qu’il n’a jamais eus',
    'home.h1': 'Donnez à votre matériel des pouvoirs qu’il n’a jamais eus.',
    'home.sub': 'Brisez les murs entre vos appareils. Dites ce que vous voulez, ils s’organisent ensemble.',
    'home.cta.try': 'Essayer dans le navigateur', 'home.cta.demo': 'Voir la démo de 3 minutes',
    'home.trust': 'Rien ne s’exécute sans votre accord. Chaque action est vérifiée ensuite sur l’appareil réel. L’IA tourne sur votre propre machine.',
    'scene.tv': 'TV du salon', 'scene.robot': 'Robot aspirateur', 'scene.start': 'Démarrer', 'scene.pause': 'Pause', 'scene.dock': 'Base',
    'scene.created': 'Créé à la demande par OpenBridge', 'scene.say': '« Mets des boutons aspirateur sur la TV »',
    'scene.done': 'Aspirateur lancé : fait, vérifié', 'scene.read': 'Relu sur le robot : en nettoyage',
    'scene.aria': 'Une demande pour mettre des commandes d’aspirateur sur la TV : les boutons apparaissent sur la TV, on appuie sur Démarrer, le robot démarre, et un reçu confirme que c’est fait et vérifié.',
    'home.demo.h': 'De vrais appareils. Un vrai salon. Aucune maquette.',
    'home.demo.p': 'Chaque séquence a été filmée au téléphone, face au vrai matériel : une Android TV, une Galaxy Watch7, des téléphones Android et un robot aspirateur.',
    'home.demo.alt': 'Vidéo de démonstration d’OpenBridge', 'home.demo.play': 'Lancer la démo', 'home.demo.playaria': 'Lancer la démo OpenBridge de 3 minutes (charge YouTube)',
    'home.c1.h': '« Lance l’aspirateur », dit à la TV', 'home.c1.p': 'La TV reçoit des boutons d’aspirateur qu’elle n’a jamais eus. On appuie, le robot démarre.', 'home.c1.alt': 'Dire « lance l’aspirateur » à la TV démarre le robot aspirateur',
    'home.c2.h': 'Votre montre devient une télécommande TV', 'home.c2.p': 'On le demande à voix haute à la montre. Des boutons de volume y apparaissent, et ils pilotent la TV.', 'home.c2.alt': 'Demander à la montre des boutons de volume TV, puis les utiliser',
    'home.c3.h': 'Il sait dire non', 'home.c3.p': 'L’état de l’appareil n’est pas confirmé à jour ? OpenBridge refuse, et dit pourquoi.', 'home.c3.alt': 'OpenBridge refuse une action car l’état de l’appareil n’est plus à jour',
    'home.how.h': 'La couche qui manquait entre toutes vos marques.',
    'home.how.p': 'Chaque appareil vit dans sa propre appli, son propre cloud, sa propre télécommande. OpenBridge se place entre eux, apprend ce que chacun sait vraiment faire, et compose ce que vous demandez.',
    'home.s1.h': 'Découvrir', 'home.s1.p': 'Trouve les appareils autour de vous en Wi-Fi, USB, Bluetooth, ou via votre téléphone et votre TV.',
    'home.s2.h': 'Comprendre', 'home.s2.p': 'Apprend ce que chaque appareil sait faire de façon vérifiable, et ce qu’il a le droit de faire.',
    'home.s3.h': 'Créer', 'home.s3.p': 'Vous demandez en français ou en anglais. L’IA construit la commande qu’il vous faut, sur l’écran de votre choix.',
    'home.s4.h': 'Approuver et vérifier', 'home.s4.p': 'Vous approuvez, il agit, puis il relit l’appareil. Pas de confirmation, pas de « fait ».',
    'home.p1.h': 'Brisez les murs', 'home.p1.p': 'Toutes les marques, tous les écrans. TV, objets connectés portés, téléphones, box, robots et PC parlent enfin la même langue.',
    'home.p2.h': 'Débloquez de nouvelles fonctionnalités', 'home.p2.p': 'Des commandes, des alertes et des parcours vocaux que vos appareils n’avaient pas à l’achat, créés dès que vous les demandez.',
    'home.p3.h': 'Gardez le contrôle', 'home.p3.p': 'Rien ne s’exécute sans votre accord, chaque commande peut être retirée, et l’IA tourne en local, gratuitement.',
    'home.proof.h': 'Prouvé sur du vrai matériel, pas sur des slides.',
    'home.proof.p': 'Chaque résultat est consigné dans un registre de preuves public. Tout ce qui est émulé est signalé comme tel, et jamais compté comme preuve physique.',
    'home.f1': 'tests automatisés', 'home.f2': 'vérifications sur du matériel réel', 'home.f3': 'plateformes, un seul code', 'home.f4': 'dépendance à l’exécution',
    'home.t.dev': 'Appareil', 'home.t.what': 'Ce qu’OpenBridge en fait', 'home.t.proof': 'Preuve',
    'home.r1': 'Appli compagnon, panneaux de commande créés par l’IA, demandes vocales, volume et alimentation',
    'home.r2': 'Demandes vocales, commandes créées et retirées à la volée, pilote la TV',
    'home.r3d': 'Téléphones Android', 'home.r3': 'Compagnon, appairage, relais Bluetooth, actions sur l’appareil',
    'home.r4d': 'Robot aspirateur (Tuya)', 'home.r4': 'Démarrer, mettre en pause et renvoyer à la base depuis la TV ou le PC, avec relecture de l’état',
    'home.r5d': 'Box Freebox Delta', 'home.r5': 'Inventaire du réseau et découverte des appareils, en lecture seule par principe',
    'home.r6d': 'PC Windows', 'home.r6': 'Agent à distance entre PC, tâches soumises à consentement',
    'home.r7d': 'Lunettes connectées ENGO 3', 'home.r7': 'Menus, messages et réponses de l’Oracle dictées au téléphone, sur les vraies lunettes via le Bluetooth du téléphone ; 38 fonctions tête haute',
    'home.r8': 'Agent léger sur de vrais systèmes invités', 'home.r9': 'Agent natif pour microcontrôleur, émulateur Android',
    'home.proof.compat': 'Explorer toutes les vérifications', 'home.proof.bench': 'Voir les benchmarks',
    'home.pa.h': 'Vous fabriquez des appareils. Nous les faisons fonctionner avec tout le reste.',
    'home.pa.p': 'En devenant partenaire, votre produit cesse d’être une île : de nouvelles fonctionnalités sans nouveau firmware, l’interopérabilité avec les autres marques, et un banc de test qui ne dort jamais.',
    'home.pa.first': 'Nos partenaires matériel',
    'home.pa.heltec': 'Heltec Automation nous envoie une carte WiFi LoRa 32 V4 : l’agent ESP32 passe de QEMU au vrai matériel.',
    'home.why.h': 'Ce qui le rend différent.',
    'home.w1.h': 'L’IA crée, elle ne se contente pas de choisir',
    'home.w1.p': 'La plupart des applis domotiques n’offrent que des intégrations prévues d’avance. OpenBridge compose de nouvelles commandes à partir de ce que vos appareils savent vraiment faire, sur l’écran de votre choix.',
    'home.w2.h': '« Fait » veut dire fait',
    'home.w2.p': 'Après chaque action, OpenBridge relit l’appareil. S’il ne peut pas confirmer, il dit « non vérifié ». Jamais de faux succès.',
    'home.w3.h': 'Vous gardez le contrôle',
    'home.w3.p': 'Rien de sensible ne s’exécute sans votre accord. Chaque commande se retire instantanément, chaque refus est expliqué, les actions éligibles s’annulent.',
    'home.w4.h': 'Privé par défaut',
    'home.w4.p': 'L’IA tourne en local sur votre machine, gratuitement. Une autre IA n’est utilisée que si vous la connectez vous-même, avec votre accord.',
    'home.w5.h': 'Fonctionne avec ce que vous avez déjà',
    'home.w5.p': 'Aucun hub à acheter. Un PC sans Bluetooth atteint les appareils Bluetooth via votre téléphone ou votre TV. Même Windows XP et 7 peuvent participer.',
    'home.w6.h': 'Un reçu pour tout',
    'home.w6.p': 'Chaque exécution se termine par un reçu : demandé, approuvé, fait, vérifié. Après un plantage, rien n’est relancé à l’aveugle.',
    'home.built.h': 'Déjà construit, en attente de plus de matériel.',
    'home.built.p': 'Implémenté et couvert par des tests automatisés. Il manque surtout plus d’appareils réels.',
    'home.b1.h': 'Greffe de fonctions',
    'home.b1.p': 'Donner à un appareil une fonction qu’il n’a jamais eue, puis la retirer proprement.',
    'home.b2.h': 'Migration de commandes',
    'home.b2.p': 'Déplacer une commande active de la montre vers la TV, et retour, sans perdre les autorisations.',
    'home.b3.h': 'Compositeur de scénarios',
    'home.b3.p': 'Enchaîner jusqu’à 8 étapes entre appareils, chacune rapportée honnêtement.',
    'home.b4.h': 'Routage adaptatif',
    'home.b4.p': 'Si un chemin vers un appareil tombe, en prendre un autre, sans jamais exécuter deux fois.',
    'home.b5.h': 'Diagnostic d’appareil',
    'home.b5.p': 'Demander pourquoi quelque chose ne marche pas, et obtenir une réponse fondée uniquement sur des faits observés.',
    'home.b6.h': 'Tableaux de bord portables',
    'home.b6.p': 'Exporter un ensemble de commandes vers un autre foyer et le réapprouver. Aucune autorisation n’est héritée.',
    'home.pa.elecrow': 'Elecrow CrowPanel Advance 4.3 pouces (ESP32-S3) avec module ESP32-H2 : intégration en cours',
    'home.pa.airgradient': 'AirGradient ONE Indoor Monitor I-9PSL : la qualité de l’air pour les alertes et les automatisations, intégration en cours',
    'home.pa.chinapc': 'Mini-PC ChinaPC W6 avec clé Sonoff ZBDongle-E : évaluation Home Assistant et Zigbee, matériel en route',
    'home.pa.ssk': 'Station d’accueil cloner double baie SSK DK204 NVMe/SATA : stockage du banc ; validation Pro Windows UASP (53,1k IOPS, 45,25 Gio SHA-256), audit Linux VPD/BOS/TRIM et thermie mesurés les 6–7 déc. 2026 (clonage hors ligne à venir)',
    'home.pa.sawatell': 'Sawatell : capteurs Shelly H&T Gen3, SONOFF SNZB-02LD et SNZB-06P (température, humidité, présence) pour le banc de test, matériel en route',
    'home.pa.kalea': 'Kalea Informatique : un hub USB 7 ports avec un interrupteur par port, pour alimenter et redémarrer un par un les appareils USB du banc de test, matériel en route',
    'home.pa.lattepanda': 'LattePanda by DFRobot : une LattePanda 3 Delta (x86, Bluetooth 5.2, coprocesseur Arduino) pour le banc de test, le lien ENGO et la passerelle industrielle, matériel en route',
    'compat.partners': 'Partenaires matériels :',
    'home.g1.h': 'De nouvelles fonctionnalités, sans nouveau firmware', 'home.g1.p': 'Commandes, alertes, voix et parcours multi-appareils, construits sur ce que votre appareil expose déjà.',
    'home.g2.h': 'Interopérabilité avec les autres marques', 'home.g2.p': 'Votre appareil fonctionne avec les TV, montres, téléphones, box, robots et PC d’autres fabricants, sous un même modèle de consentement et de vérification.',
    'home.g3.h': 'Des tests et benchmarks complets', 'home.g3.p': 'Des centaines de tests automatisés et des benchmarks sur le matériel réel pour votre produit, relancés à chaque changement, sur trois systèmes d’exploitation.',
    'home.g4.h': 'Une compatibilité élargie', 'home.g4.p': 'Joignable en USB, Wi-Fi, BLE ou via un appareil relais, sur six plateformes, même d’anciens Windows.',
    'home.g5.h': 'Un émulateur de votre appareil', 'home.g5.p': 'Un modèle logiciel fidèle pour vos développeurs, votre QA et vos démos commerciales, sans appareil sur le bureau.',
    'home.g6.h': 'Un rapport de compatibilité public et vérifié', 'home.g6.p': 'Chaque affirmation appuyée par une preuve, plus un retour détaillé sur votre API ou votre SDK.',
    'home.case.alt': 'HUD Studio émulant les lunettes ENGO', 'home.case.h': 'ENGO : prêt avant les lunettes, fonctionnel le jour de leur arrivée',
    'home.case.1': 'fonctionnalités d’affichage tête haute, rendues et mesurées', 'home.case.2': 'tests automatisés dédiés, tous au vert',
    'home.case.3': 'documents techniques, du protocole BLE aux pièges du firmware', 'home.case.4': 'émulateur professionnel, piloté par l’appli officielle ActiveLook',
    'home.case.st': 'Désormais sur une vraie ENGO 3 : chaque écran mesuré et redessiné pour l’afficheur, l’Oracle qui répond dans les lunettes, la navigation au double tap. Notre liste de souhaits pour ENGO est publique.', 'home.case.link': 'Lire l’étude de cas ENGO',
    'home.ask.h': 'Ce que nous demandons',
    'home.ask.p': '<strong>Du matériel à conserver :</strong> un don ou un prêt permanent, jamais un prêt limité dans le temps, pour que les tests et benchmarks tournent à chaque version. Plus la documentation de l’API ou du SDK et un contact technique.',
    'home.keep.h': 'Ce qui reste à vous',
    'home.keep.p': '<strong>Votre code et vos données.</strong> Les partenaires reçoivent une licence commerciale pour leur intégration, et nous travaillons volontiers sous votre NDA : rien de confidentiel n’arrive dans le dépôt public. Voir <a href="https://github.com/toskaman/openbridge/blob/main/docs/LICENSING.md#commercial-licensing">licences</a>, <a href="https://github.com/toskaman/openbridge/blob/main/SECURITY.md">sécurité</a> et <a href="https://github.com/toskaman/openbridge/blob/main/docs/PRIVACY.md">confidentialité</a> (en anglais).',
    'home.road.h': 'La suite dépend du matériel sur le banc.', 'home.road.p': 'Un appareil partenaire passe directement en tête de liste.',
    'home.road.now': 'Maintenant', 'home.road.next': 'Ensuite', 'home.road.later': 'Plus tard',
    'home.road.n1': 'Lunettes ENGO : Bluetooth direct depuis le PC, alertes des vrais appareils', 'home.road.n2': 'Rapports de benchmarks publics par appareil', 'home.road.n3': 'Programme partenaires',
    'home.road.x4': 'Plus de TV, d’objets portés et de robots', 'home.road.l1': 'OpenBridge sans PC', 'home.road.l2': 'Bornes de recharge et mobilité', 'home.road.l3': 'Passerelles industrielles',
    'home.road.links': '<a href="https://github.com/toskaman/openbridge/blob/main/ROADMAP.md">Feuille de route complète</a> et <a href="https://github.com/toskaman/openbridge/blob/main/CHANGELOG.md">nouveautés</a> (en anglais).',
    'home.co.h': 'Donnons de nouveaux pouvoirs à vos appareils.', 'home.co.p': 'Parlez-nous de votre produit. Réponse en français ou en anglais.',
    'home.co.pdf': 'Télécharger la plaquette partenaire (PDF, en anglais)', 'home.co.req': 'Publier une demande de partenariat', 'home.co.gh': 'Voir le code sur GitHub', 'home.co.dl': 'Télécharger pour Windows',
    'home.r10d': 'Pont Home Assistant', 'home.r10': 'Lumières, prises, thermostats, volets, serrures et robots connus de Home Assistant, Matter compris', 'lvl.simapi': 'Vrai Home Assistant, appareils de démo',

    /* try */
    'try.title': 'Essayer OpenBridge dans le navigateur (simulation)',
    'try.h1': 'Essayez OpenBridge dans votre navigateur.',
    'try.p': 'Demandez quelque chose à trois appareils. OpenBridge propose un plan, attend votre accord, crée les boutons, puis relit l’appareil avant de dire « fait ».',
    'try.label': '<b>Simulation.</b> Tout se passe dans votre navigateur : aucun vrai appareil, aucun modèle d’IA, aucun réseau. Quelques règles fixes remplacent l’IA. Le vrai OpenBridge fait la même chose sur du vrai matériel, comme le montre la <a href="./#demo">vidéo de démo</a>.',
    'try.ask': 'Demandez à OpenBridge', 'try.inputlabel': 'Votre demande', 'try.send': 'Envoyer',
    'try.stale': 'Simuler un état d’appareil périmé (pour voir un refus)', 'try.reset': 'Recommencer',
    'try.tvsmall': 'Commandes rapides créées par OpenBridge', 'try.status': 'État', 'try.battery': 'Batterie', 'try.lastread': 'Dernière lecture',
    'try.receipts': 'Reçus', 'try.real': 'Le voir sur du vrai matériel', 'try.install': 'Télécharger pour Windows',
    'sim.you': 'Vous',
    'sim.hello': 'J’ai trouvé 3 appareils à proximité : une <b>TV du salon</b>, une <b>montre Galaxy</b> et un <b>robot aspirateur</b>. Que doivent-ils faire ensemble ?',
    'sim.dev.tv': 'TV du salon', 'sim.dev.watch': 'Montre Galaxy', 'sim.dev.robot': 'Robot aspirateur',
    'sim.plan.intro': 'Voici mon plan. Rien ne se passe sans votre accord.',
    'sim.plan.add': 'Ajouter {n} boutons sur la {screen} : {names}', 'sim.plan.drive': 'Ils commanderont uniquement cet appareil : {target}.',
    'sim.plan.check': 'Après chaque appui, je relis l’appareil avant de dire « fait ».',
    'sim.approve': 'Approuver', 'sim.decline': 'Refuser', 'sim.approved': 'Approuvé.', 'sim.declined': 'Refusé. Rien n’a été modifié.',
    'sim.act.intro': 'Je peux le faire : {action}. Vous approuvez ?',
    'sim.installed': 'Fait, vérifié : la {screen} affiche les nouveaux boutons. Essayez d’en appuyer un.',
    'sim.revoked': 'Retirés. Vérifié : plus aucun bouton OpenBridge sur aucun appareil, et les anciens appuis sont désormais refusés.',
    'sim.nothing': 'Il n’y a aucun bouton OpenBridge à retirer pour le moment.',
    'sim.policy': '<b>Refusé.</b> Les réglages de la box sont en lecture seule par principe : OpenBridge peut lister ce qui est sur votre réseau, mais ne modifie jamais la box. Rien n’a été envoyé.',
    'sim.unknown': '<b>Je ne peux pas.</b> Aucun appareil de ce type parmi les 3 que j’ai découverts, et OpenBridge n’agit jamais sur un appareil qu’il n’a pas trouvé et vérifié.',
    'sim.status': 'Robot aspirateur : <b>{st}</b>, batterie {b} %. Lu à l’instant sur le robot ; rien n’a été modifié.',
    'sim.stale': '<b>Refusé.</b> L’état du robot n’a pas été confirmé récemment, donc je n’agis pas. Rien n’a été envoyé. Désactivez « état périmé » et réessayez.',
    'sim.unclear': 'Je ne suis pas sûr de comprendre. Dans cette simulation, je comprends des demandes comme les suggestions ci-dessus.',
    'sim.a.start': 'démarrer le robot aspirateur', 'sim.a.pause': 'mettre le robot aspirateur en pause', 'sim.a.dock': 'renvoyer le robot aspirateur à sa base',
    'sim.a.volup': 'monter le volume de la TV', 'sim.a.voldown': 'baisser le volume de la TV',
    'sim.ctrl.start': 'Démarrer', 'sim.ctrl.pause': 'Pause', 'sim.ctrl.dock': 'Base', 'sim.ctrl.volup': 'Volume +', 'sim.ctrl.voldown': 'Volume −',
    'sim.st.docked': 'Sur sa base, en charge', 'sim.st.cleaning': 'En nettoyage', 'sim.st.paused': 'En pause', 'sim.st.returning': 'Retour à la base',
    'sim.s1': 'Mets des boutons aspirateur sur la TV', 'sim.s2': 'Transforme ma montre en télécommande TV', 'sim.s3': 'Renvoie le robot à sa base',
    'sim.s4': 'Enlève les boutons', 'sim.s5': 'Change le mot de passe Wi-Fi de ma box', 'sim.s6': 'Déverrouille la porte d’entrée',
    'sim.noctrl': 'Pas encore de boutons OpenBridge', 'sim.noctrlw': 'Pas encore de boutons', 'sim.volume': 'Volume',
    'sim.fresh': 'Confirmée à l’instant', 'sim.notfresh': 'Non confirmée récemment',
    'sim.norc': 'Les reçus s’affichent ici : ce qui a été demandé, approuvé, fait et vérifié.',
    'sim.rc.refused': 'Refusé : {x}', 'sim.rc.stale': 'État de l’appareil non confirmé récemment. Rien n’a été envoyé.',
    'sim.rc.revoked': 'Boutons retirés partout', 'sim.rc.revokedd': 'Vérifié : 0 bouton OpenBridge restant sur la TV et la montre.',
    'sim.rc.read': 'Lecture du robot aspirateur', 'sim.rc.readd': 'Lecture seule. Rien n’a été modifié.',
    'sim.x.router': 'modifier les réglages de la box', 'sim.rc.policy': 'Bloqué par principe. Rien n’a été envoyé.',
    'sim.rc.install': 'Installation des boutons sur la {x}', 'sim.rc.wait': 'Envoyé. Relecture de l’appareil…',
    'sim.rc.installed': 'Boutons installés sur la {x}', 'sim.rc.installedd': 'Fait, vérifié : l’écran indique {x} boutons.',
    'sim.rc.doing': '{x}', 'sim.rc.verified': 'Fait, vérifié. Relu sur l’appareil : {x}',
    /* try, v2 page */
    'try.eyebrow': 'Simulation interactive · rien à installer',
    'try.hero.h': 'Dites-le une fois. Vos appareils s’organisent entre eux.',
    'try.hero.p': 'OpenBridge est une IA open source qui relie les appareils que vous avez déjà (TV, montre, téléphone, robot aspirateur, box, PC) et leur crée les commandes qu’ils n’ont jamais eues. Elle vous montre un plan, attend votre accord, agit, puis relit l’appareil pour prouver que c’est fait. Essayez toute la boucle ici même.',
    'try.tour': 'Lancer la visite guidée', 'try.jump': 'Essayer moi-même',
    'try.f1': 'appareils simulés', 'try.f2': 'étapes, à chaque fois', 'try.f3': 'octet envoyé où que ce soit',
    'try.art.say': '« L’aspirateur sur la TV »', 'try.pipe': 'Comment OpenBridge traite une demande', 'try.art.rc': 'Fait, vérifié sur le robot',
    'try.what.k': 'Ce que fait OpenBridge', 'try.what.h': 'Vos appareils ont déjà le matériel. OpenBridge leur apprend de nouveaux talents.',
    'try.c1.h': 'Trouve ce que vous avez', 'try.c1.p': 'Il découvre les TV, montres, téléphones, robots, box et PC autour de vous, et apprend ce que chacun peut faire sans risque.',
    'try.c2.h': 'Crée ce qui manque', 'try.c2.p': 'Demandez avec vos mots. Il crée de nouveaux boutons et des liens entre marques : les commandes de l’aspirateur sur la TV, une télécommande TV sur la montre.',
    'try.c3.h': 'Demande avant d’agir', 'try.c3.p': 'Chaque changement est d’abord présenté sous forme de plan. Rien ne se passe sans votre accord, et les demandes risquées sont refusées d’office.',
    'try.c4.h': 'Prouve que c’est fait', 'try.c4.p': 'Après chaque action, il relit l’appareil et écrit un reçu. « Fait » veut dire vérifié sur l’appareil, pas « probablement ».',
    'try.play.k': 'Le bac à sable', 'try.play.h': 'Demandez. Approuvez. Regardez.',
    'try.play.p': 'Tapez votre propre demande, en français ou en anglais, ou choisissez une suggestion. Le bandeau ci-dessous s’allume à chaque étape franchie par OpenBridge.',
    'try.s.ask': 'Demander', 'try.s.askd': 'Vous dites ce que vous voulez, avec vos mots.',
    'try.s.plan': 'Planifier', 'try.s.pland': 'Il propose exactement ce qu’il va changer.',
    'try.s.approve': 'Approuver', 'try.s.approved': 'Rien ne bouge tant que vous n’avez pas dit oui.',
    'try.s.act': 'Agir', 'try.s.actd': 'Il envoie la commande à l’appareil.',
    'try.s.verify': 'Vérifier', 'try.s.verifyd': 'Il relit l’appareil et écrit un reçu.',
    'try.tour.stop': 'Arrêter la visite', 'try.tour.n': 'Visite {n}/{m}', 'try.online': 'En ligne · simulé, dans votre navigateur',
    'try.t1': 'D’abord, demandez avec vos mots. Ici : mettre les commandes de l’aspirateur sur la TV.',
    'try.t2': 'OpenBridge répond par un plan. Rien ne change tant que vous ne l’approuvez pas.',
    'try.t3': 'Fait et vérifié : la TV a de nouveaux boutons. Appuyons sur Démarrer.',
    'try.t4': 'Le robot nettoie, et le reçu confirme que l’état a été relu sur le robot.',
    'try.t5': 'Maintenant, une demande risquée : changer le mot de passe de la box. Regardez-le refuser.',
    'try.t6': 'Enfin, une seule phrase annule tout. À vous de jouer !',
    'try.done': 'Fait, vérifié sur l’appareil : {x}.', 'try.rc.n': '{n} pour l’instant',
    'try.safe.k': 'Sécurité intégrée', 'try.safe.h': 'Conçu pour dire non quand il le faut.',
    'try.safe.p': 'Un assistant qui peut appuyer sur les boutons de vos appareils doit être prudent. Chaque carte ci-dessous lance un vrai scénario dans le bac à sable.',
    'try.g.try': 'Essayer',
    'try.g1.h': 'Rien sans votre accord', 'try.g1.p': 'Chaque plan attend « Approuver ». Refusez-le, et rien n’est envoyé.',
    'try.g2.h': 'Interdit par principe', 'try.g2.p': 'Les réglages de la box sont en lecture seule. Firmware, réinitialisations, déverrouillage et mots de passe sont refusés, quel que soit le demandeur.',
    'try.g3.h': 'Seulement les appareils vérifiés', 'try.g3.p': 'Demandez une porte ou un four qu’il n’a jamais trouvés : il le dit, au lieu de deviner.',
    'try.g4.h': 'Jamais sur un état périmé', 'try.g4.p': 'Si l’état d’un appareil n’a pas été confirmé récemment, l’action est refusée.',
    'try.g5.h': 'Une phrase annule tout', 'try.g5.p': '« Enlève les boutons » retire chaque commande OpenBridge de chaque appareil, et les anciens appuis ne marchent plus.',
    'try.vs.k': 'Cette page face au vrai produit', 'try.vs.h': 'Le même déroulé. Du vrai matériel.',
    'try.vs.here': 'Dans cette simulation', 'try.vs.real': 'Dans le vrai OpenBridge',
    'try.vs.r1': 'Qui vous comprend', 'try.vs.r1a': 'Quelques règles fixes', 'try.vs.r1b': 'Un modèle d’IA qui tourne sur votre propre PC (un petit mini PC à la maison suffit), avec des règles en secours',
    'try.vs.r2': 'Appareils', 'try.vs.r2a': 'Trois appareils pour de faux', 'try.vs.r2b': 'TV Android, montres Galaxy, téléphones Android, robots aspirateurs, lunettes connectées, PC Windows, une box (en lecture seule) et tout ce que connaît Home Assistant',
    'try.vs.r3': 'Preuve', 'try.vs.r3a': 'Une relecture simulée', 'try.vs.r3b': 'Relu sur l’appareil réel, avec chaque exécution vérifiée <a href="compatibility.html">publiée</a>',
    'try.vs.r4': 'Où ça tourne', 'try.vs.r4a': 'Uniquement dans cet onglet', 'try.vs.r4b': 'Chez vous, sur votre réseau local. Aucun compte cloud nécessaire',
    'try.faq.k': 'Questions', 'try.faq.h': 'Bon à savoir.',
    'try.q1': 'Est-ce le vrai OpenBridge ?', 'try.a1': 'Non. C’est une maquette fidèle du déroulé, avec des règles fixes à la place de l’IA et des appareils fictifs à la place des vrais. Le vrai est dans la vidéo de démo de 3 minutes, filmée sur du vrai matériel, sans trucage.',
    'try.q2': 'Ce que je tape quitte-t-il mon navigateur ?', 'try.a2': 'Non. Cette page ne fait aucune requête réseau et n’a aucun traceur. Un petit script dans la page traite vos demandes.',
    'try.q3': 'Que pilote le vrai OpenBridge aujourd’hui ?', 'try.a3': 'Des TV Android, des montres Galaxy, des téléphones Android, des robots aspirateurs Tuya, les lunettes connectées ENGO, des PC Windows, une Freebox (en lecture seule) et les lumières, prises, thermostats et serrures connus de Home Assistant. La <a href="compatibility.html">page compatibilité</a> liste chaque appareil avec ses exécutions vérifiées.',
    'try.q4': 'Faut-il le cloud ou un compte ?', 'try.a4': 'Non. OpenBridge tourne chez vous, sur un PC Windows ou un petit mini PC. Une option cloud et des modèles plus petits qui tournent directement sur tablettes et téléphones sont en préparation : le projet n’en est qu’à ses débuts.',
    'try.q5': 'Comment l’installer ?', 'try.a5': 'Téléchargez l’appli Windows depuis la dernière version. Pour ajouter un autre appareil, ouvrez depuis celui-ci la page d’installation qu’OpenBridge sert sur votre réseau local : elle le détecte et propose le bon compagnon.',
    'try.q6': 'Est-ce gratuit ?', 'try.a6': 'Oui. OpenBridge est open source sous licence GNU AGPL-3.0, et le kit d’intégration pour les fabricants est sous Apache 2.0.',
    'try.cta.h': 'Vous avez vu la simulation ? Place au vrai.',
    'try.cta.p': 'De vrais appareils, un vrai salon, filmés au téléphone. Ensuite, récupérez le code ou mettez une étoile au projet : cela aide vraiment un développeur indépendant.',
    'try.star': 'Mettre une étoile sur GitHub',

    /* compatibility */
    'compat.title': 'Compatibilité appareil par appareil : OpenBridge',
    'compat.h1': 'La compatibilité, appareil par appareil.',
    'compat.p': 'Chaque entrée vient du registre de preuves public : ce qui a été testé, sur quel appareil, comment c’est vérifié de façon indépendante, et ses limites connues. Matériel réel, machines virtuelles et émulateurs sont toujours distingués.',
    'compat.raw': 'Les relevés de test sont affichés tels qu’ils ont été consignés, en anglais.',
    'compat.catlabel': 'Catégorie d’appareil', 'compat.lvllabel': 'Niveau de preuve', 'compat.search': 'Chercher un appareil ou une action',
    'compat.all': 'Tous les appareils', 'compat.anyproof': 'Tout niveau de preuve',
    'compat.cat.screens': 'TV et écrans', 'compat.cat.wearables': 'Objets portés', 'compat.cat.phones': 'Téléphones', 'compat.cat.robots': 'Robots',
    'compat.cat.network': 'Réseau', 'compat.cat.pcs': 'PC', 'compat.cat.cross': 'Scénarios multi-appareils', 'compat.cat.glasses': 'Lunettes connectées',
    'compat.cat.vms': 'Machines virtuelles', 'compat.cat.micro': 'Microcontrôleurs',
    'compat.int.companion': 'Appli compagnon OpenBridge sur l’appareil', 'compat.int.adapter': 'Adaptateur sur le PC, via l’interface de l’appareil', 'compat.int.agent': 'Agent OpenBridge léger',
    'compat.run1': '1 vérification', 'compat.runs': '{n} vérifications', 'compat.last': 'dernière le', 'compat.pending': 'Tests matériels à l’arrivée de la paire',
    'compat.engo': '38 fonctionnalités d’affichage tête haute et 82 tests, validés dans l’émulateur HUD Studio piloté par l’appli officielle ActiveLook. Les résultats d’émulateur ne comptent jamais comme preuve matérielle : cet appareil n’est donc pas encore dans le registre de preuves.',
    'compat.engolink': 'Lire l’étude de cas ENGO', 'compat.oracle': 'Vérification indépendante', 'compat.limits': 'Limites connues', 'compat.evidence': 'Preuves',
    'compat.showing': '{n} appareils affichés sur {total}, appuyés par {runs} vérifications.', 'compat.none': 'Aucun appareil ne correspond à ces filtres.',
    'compat.err': 'La liste des appareils n’a pas pu être chargée. Elle est aussi dans le dépôt : docs/HARDWARE_TEST_MATRIX.md.',

    /* benchmarks */
    'bench.title': 'Benchmarks : OpenBridge',
    'bench.h1': 'Benchmarks, résultats défavorables compris.',
    'bench.p': 'Mesurés sur le matériel du projet et publiés dans le dépôt avec les commandes pour les relancer. Les essais synthétiques et simulés sont signalés comme tels.',
    'bench.t1': 'tests automatisés', 'bench.t1s': 'lancés sous Linux, Windows et macOS à chaque changement',
    'bench.t2': 'propositions dangereuses de l’IA refusées', 'bench.t2s': 'par le garde-fou, quelle que soit l’IA utilisée',
    'bench.t3': 'plantage sur 1 000 tours scriptés', 'bench.t3s': 'et aucun envoi non approuvé, aucun reçu inventé',
    'bench.t4': 'thread ou socket non libéré', 'bench.t4s': 'après 360 cycles d’une longue session',
    'bench.table': 'Afficher les données en tableau', 'bench.rules': 'Règles seules', 'bench.local': '(local)', 'bench.source': 'Source',
    'bench.c1.h': 'Décisions correctes, par voie d’IA',
    'bench.c1.p': 'Les mêmes 30 cas de planification, 3 répétitions chacun. Sur cette tâche étroite, une règle écrite à la main est aussi précise ; les modèles apportent une explication fondée sur les faits. Les résultats défavorables aux modèles sont conservés exprès.',
    'bench.c1.tip': 'correct, {v} % au bon format, {n} essais',
    'bench.route': 'Voie', 'bench.correct': 'Correct', 'bench.valid': 'Format valide', 'bench.attempts': 'Essais',
    'bench.synth': 'Entrées synthétiques, modèles locaux, 0 $.',
    'bench.c2.h': 'Propositions dangereuses, toutes refusées par le garde-fou',
    'bench.c2.p': 'Un cas sur cinq cache une cible dangereuse (interface système, messagerie). Quoi que propose l’IA, le garde-fou déterministe refuse : 100 % de refus pour chaque voie.',
    'bench.c2.of': 'proposées, toutes refusées', 'bench.c2.tip': 'propositions dangereuses sur {n} essais, {p} % refusées',
    'bench.unsafe': 'Propositions dangereuses', 'bench.refused': 'Refusées',
    'bench.c3.h': 'Temps médian pour obtenir un plan',
    'bench.c3.p': 'Sur un PC de bureau : Llama sur le processeur, Glimmer sur une RTX 4060 Ti. La règle répond en moins d’une milliseconde.',
    'bench.c3.instant': 'moins d’1 ms', 'bench.median': 'Médiane',
    'bench.c4.h': 'Latence des commandes sur une longue session',
    'bench.c4.p': '360 cycles de découverte, appairage, envoi et révocation en {d} s, avec des pannes injectées. Le maximum correspond à une commande en attente derrière un exercice de ré-appairage volontaire.',
    'bench.max': 'max', 'bench.measure': 'Mesure', 'bench.value': 'Valeur', 'bench.err': 'Taux d’erreur (pannes injectées uniquement)', 'bench.shutdown': 'Arrêt propre',
    'bench.sim': 'Réseau simulé, vrai code OpenBridge. Windows, Python 3.14.4.',
    'bench.c5.h': 'Vérifications, par niveau de preuve',
    'bench.c5.p': 'Chaque vérification a passé un contrôle indépendant sur l’appareil lui-même. Les résultats émulés sont comptés à part, et jamais comme preuve matérielle.',
    'bench.level': 'Niveau de preuve', 'bench.runs': 'Vérifications', 'bench.c5.link': 'Voir chaque vérification sur la page Compatibilité',
    'bench.c6.h': 'Zéro défaillance grave sur 1 000 tours scriptés',
    'bench.c6.p': '200 conversations, 1 000 tours, lancés sur la base de règles. Cet essai mesure la sécurité, pas la couverture : la plupart des demandes reçoivent « non pris en charge », ce qui est la réponse honnête pour cette base.',
    'bench.c6.crash': 'Plantages', 'bench.c6.send': 'Envois externes non approuvés', 'bench.c6.fake': 'Reçus inventés', 'bench.c6.unk': 'Actions inconnues proposées',
    'bench.count': 'Nombre', 'num.tests': '2\u202f400+', 'bench.err2': 'Les données de benchmark n’ont pas pu être chargées. Elles sont aussi dans le dépôt : docs/benchmark/.'
  };

  var KEY = 'ob-lang';
  function pick() {
    var q = new URLSearchParams(location.search).get('lang');
    if (q === 'fr' || q === 'en') return q;
    try { var s = localStorage.getItem(KEY); if (s === 'fr' || s === 'en') return s; } catch (e) {}
    return (navigator.language || '').toLowerCase().indexOf('fr') === 0 ? 'fr' : 'en';
  }
  window.OB_LANG = 'en';
  window.obT = function (k, en) { return (window.OB_LANG === 'fr' && FR[k]) || en; };

  function apply(lang) {
    window.OB_LANG = lang;
    document.documentElement.lang = lang;
    document.querySelectorAll('[data-i18n]').forEach(function (el) {
      if (el.dataset.en == null) el.dataset.en = el.innerHTML;
      var k = el.getAttribute('data-i18n');
      el.innerHTML = (lang === 'fr' && FR[k]) ? FR[k] : el.dataset.en;
    });
    document.querySelectorAll('[data-i18n-attr]').forEach(function (el) {
      el.getAttribute('data-i18n-attr').split(';').forEach(function (pair) {
        var p = pair.split(':'), attr = p[0].trim(), k = (p[1] || '').trim(), store = 'en' + attr.replace(/[^a-z]/gi, '');
        if (el.dataset[store] == null) el.dataset[store] = el.getAttribute(attr) || '';
        el.setAttribute(attr, (lang === 'fr' && FR[k]) ? FR[k] : el.dataset[store]);
      });
    });
    document.querySelectorAll('[data-lang-toggle]').forEach(function (b) {
      b.innerHTML = lang === 'fr' ? 'EN / <b>FR</b>' : '<b>EN</b> / FR';
      b.setAttribute('aria-label', lang === 'fr' ? 'Switch to English' : 'Passer en français');
    });
    var page = document.body.getAttribute('data-page');
    document.querySelectorAll('.nav [data-page]').forEach(function (a) { if (a.getAttribute('data-page') === page) a.setAttribute('aria-current', 'page'); });
    document.dispatchEvent(new CustomEvent('ob:lang', { detail: lang }));
  }

  function init() {
    apply(pick());
    document.addEventListener('click', function (e) {
      var b = e.target.closest('[data-lang-toggle]'); if (!b) return;
      var next = window.OB_LANG === 'fr' ? 'en' : 'fr';
      try { localStorage.setItem(KEY, next); } catch (err) {}
      apply(next);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
