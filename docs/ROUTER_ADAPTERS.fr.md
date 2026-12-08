> **Français** · [English](ROUTER_ADAPTERS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Adaptateurs de routeurs

Libellé de l’interface et du README pour la ligne de passerelle : **ISP Router API (e.g., Freebox OS / UPnP-IGD)**. Il s’agit d’une façade neutre vis-à-vis des fournisseurs ; cela ne signifie pas qu’UPnP-IGD expose ce que Freebox OS expose.

| Adaptateur | Ce qu’il lit | État |
|---|---|---|
| Freebox OS (autorisation officielle de l’application) | identité publique, mDNS, inventaire LAN en lecture seule, état de connexion/FTTH/système/radio Wi-Fi | REAL_HARDWARE_VERIFIED |
| UPnP-IGD générique (`src/adapters/upnp_igd.py`) | état de connexion WAN, disponibilité, dernière erreur, type de connexion, type d’accès, état du lien, débits maximaux ; IPv4 externe signalée uniquement comme *public / private (double NAT) / none* | SIMULATED_VERIFIED avec un faux IGD en CI ; lecture sur une vraie passerelle en attente (voir EVIDENCE_LEDGER) |
| Découverte SSDP / mDNS | annonces de service uniquement ; ni authentification ni interrogation IGD | REAL_HARDWARE_VERIFIED |
| OpenWrt ubus/rpcd, FRITZ!Box TR-064 | — | NOT_IMPLEMENTED |

## Limites d’UPnP-IGD
- Utilisé uniquement pour une passerelle trouvée par la découverte SSDP bornée du propriétaire dont la description annonce `WANIPConnection` ou `WANPPPConnection`. Les URL de description/contrôle doivent être en `http`, dans la portée privée et sur le même hôte que le `LOCATION` SSDP ; aucun proxy, aucune redirection, plafonds de 64 Kio / 16 Kio, déclarations DTD et d’entités refusées.
- Requêtes SOAP autorisées : `GetStatusInfo`, `GetExternalIPAddress` (masquée), `GetConnectionTypeInfo`, `GetCommonLinkProperties`, `GetTotalBytesReceived`, `GetTotalBytesSent`. Tout le reste — `AddPortMapping`, `DeletePortMapping`, `ForceTermination`, `RequestConnection`, liste des redirections de port, tout setter — est refusé avant qu’un octet ne soit envoyé (tests dans `tests/fabric/test_upnp_igd.py`).
- IGD n’est pas une API de diagnostic Wi-Fi : aucune liste de clients, canal, bail DHCP ou SSID n’est lu ou déduit. Les champs non pris en charge sont renvoyés comme `UNSUPPORTED`.
- Lorsque l’autorisation Freebox OS existe pour la même passerelle, l’adaptateur Freebox est utilisé et IGD n’est pas interrogé.

Identifiants : autorisation officielle uniquement ; aucune devinette de mot de passe ni tentative de mot de passe d’usine. Les capacités d’écriture (réglages, Wi-Fi, DHCP, pare-feu, redirections de port) sont BLOCKED par politique tant qu’un chemin de récupération indépendant n’existe pas.
