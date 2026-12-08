> **Français** · [English](FREEBOX_INTEGRATION.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Intégration Freebox

- Identité publique : GET http://mafreebox.freebox.fr/api_version (REAL_HARDWARE_VERIFIED).
- mDNS `_fbx-api._tcp` fournit api_version, api_domain et le modèle de box (REAL_HARDWARE_VERIFIED).
- Autorisation de l’application (flux officiel Freebox OS) : POST /api/vN/login/authorize/ -> le propriétaire appuie sur ✓ sur l’écran du Freebox Server -> interrogation de /login/authorize/<track_id> -> jeton stocké avec Windows DPAPI (src/fabric/credential_vault.py) -> session challenge/HMAC-SHA1. REAL_HARDWARE_VERIFIED sur une Freebox v7 (r1), API 16.1 ; les permissions accordées n’incluaient pas `settings`.
- Liste d’autorisation en lecture seule (8 chemins GET) : lan/browser/interfaces/, lan/browser/pub/, system/, connection/, connection/ftth/, wifi/config/, wifi/ap/, dhcp/static_lease/. Uniquement GET après connexion. Session expirée renouvelée une fois ; jeton révoqué supprimé et nouvelle autorisation obligatoire.
- Graphe : les hôtes LAN actifs deviennent des liens INVENTORY `freebox -> host` avec des autorisations d’observation seule ; l’historique inactif est compté mais pas dessiné (réel : 127 connus, 12 actifs, 37 adresses MAC aléatoires).
- Politique : router_settings, wifi_settings, dhcp et firewall sont BLOCKED (aucun chemin de récupération indépendant). Aucune devinette d’identifiant ; aucune tentative de mot de passe d’usine.
- Révocation : Freebox OS -> Paramètres -> Gestion des accès -> Applications.
Fichiers : src/adapters/freebox.py, freebox_auth.py, src/fabric/freebox_ingest.py, dev/freebox_authorize.py, tests/fabric/test_freebox_auth.py.
