> **Français** · [English](DEVICE_SCOPE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Périmètre des appareils

La couverture actuelle des appareils, avec ses preuves, se trouve dans la [matrice de test matériel](HARDWARE_TEST_MATRIX.md) et les [limites connues](KNOWN_LIMITATIONS.fr.md). Les tableaux ci-dessous correspondent au périmètre du 27 oct. 2026, conservé pour l’historique ([état de version de l’époque](archive/RELEASE_STATUS.md)) ; plusieurs lignes ont été vérifiées davantage depuis (écritures Android TV, contrôles du téléphone en Wi-Fi, lunettes ENGO 3 via le relais Companion). Les sections initiales sur les adaptateurs et le vérificateur sont historiques : l’inventaire Freebox authentifié, le changement d’application facultative conditionné au consentement du navigateur et l’annulation physique exacte ont été vérifiés plus tard (voir le [registre des preuves](evidence/EVIDENCE_LEDGER.md)). L’écriture refusée sur le délai d’extinction reste un échec réel, et non une preuve contre le résultat ultérieur sur l’application facultative. La preuve physique TV/Forge n’établit ni les écritures TV ni l’annulation.

## Périmètre initial historique

| Adaptateur | Découverte | Inspection | Écriture | Annulation |
|---|---|---|---|---|
| Appareil Android SIMULATED | Disponible | Faits synthétiques | Bloquée | Indisponible |
| Android physique / ADB | Inventaire USB avec opt-in | Lecture seule, un téléphone vérifié | Un état d’application facultative autorisé via un vérificateur isolé (vérifié une fois) | Restauration exacte vérifiée une fois |
| Découverte publique Freebox | Point de terminaison local avec opt-in | Inspection d’identité vérifiée | Bloquée | Indisponible |

L’appareil de test est synthétique ; ses faits ne sont pas des mesures. L’inspection est déterministe, non générée par un modèle. L’inspection d’un Android physique exige une autorisation de débogage USB Android déjà accordée. L’application n’accepte jamais la permission sur le téléphone à votre place. Aucun scan réseau n’est effectué.

L’identité de la passerelle Freebox a été lue localement via son point de terminaison non authentifié de version d’API. L’application expose désormais cette identité publique via un adaptateur avec opt-in. Aucun adaptateur de routeur authentifié ni aucune modification de routeur ne sont implémentés.

## Bac à sable de récupération

Un réglage SIMULATED persistant et isolé permet un changement borné et une annulation exacte. Il s’agit d’un bac à sable synthétique distinct, et non d’une capacité d’un adaptateur physique. Son journal persiste avant les changements, détecte les états conflictuels et prend en charge la récupération après redémarrage. Android et Freebox restent en lecture seule.

## Vérificateur physique isolé

Un adaptateur CLI séparé, avec opt-in, est limité au réglage screen_off_timeout sur exactement un téléphone USB autorisé. Le téléphone testé a refusé cette écriture ; son délai d’origine a été confirmé indépendamment comme inchangé. Aucune modification physique ni réussite d’annulation physique n’est étayée par les preuves. Le navigateur n’expose aucun outil d’écriture physique. L’autorisation Android protégée n’est jamais contournée.

## Revue Meta locale

Avec `--local-meta`, les faits numériques autorisés d’un téléphone Android inspecté peuvent être examinés par un modèle Llama 3.2 3B local épinglé sur ce PC. Les conseils sont uniquement destinés à l’inspection ; aucun chemin d’écriture n’existe. Les données Freebox ne sont jamais envoyées à un modèle.

## Périmètre du Device Fabric (27 oct. 2026)

| Appareil / protocole | Découverte | Lecture | Écriture | Annulation | Statut |
|---|---|---|---|---|---|
| Appareils LAN via mDNS | oui | services annoncés uniquement | non | — | REAL_HARDWARE_VERIFIED |
| Freebox (application autorisée) | oui | inventaire LAN, identité | bloquée par la politique | — | REAL_HARDWARE_VERIFIED |
| Téléphone Android (USB / Wi-Fi ADB) | oui | 12 faits | un état d’application facultative autorisé | exacte | REAL (USB) / Wi-Fi via TV |
| Android TV (ADB Wi-Fi) | oui | 11 faits | même liste d’autorisation | exacte | REAL_HARDWARE_VERIFIED (inspection) |
| BLE via relais Companion | via téléphone/TV | annonce uniquement | non | — | REAL_HARDWARE_VERIFIED |
| BLE sur le PC | nécessite un adaptateur | annonce uniquement | non | — | NOT_SUPPORTED sur le PC de test |
