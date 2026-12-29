# SZBOX / ChinaPC W6 — Pack Pilotes Windows 10 x64 (Apollo Lake)

> **Langue :** français. The ChinaPC W6 evaluation is documented in English on the [partner page](../docs/partners/CHINAPC.md).

Pack complet, vérifié par empreinte **SHA-256** et prêt-à-installer pour **ChinaPC / SZBOX W6** (`DESKTOP-MO9NGSS`, SoC Intel Apollo Lake Celeron, Windows 10 x64 1903–22H2), conçu pour un usage **en ligne**, **hors-ligne** (clé USB) et un hébergement propre sur **GitHub**.

---

## Français

### 1. Structure du dépôt (compatible GitHub)

```text
w6_driver_pack/
├── MANIFEST_SHA256.json      # Source de vérité : URLs officielles, SHA-256, filtres INF
├── install_drivers.ps1       # Installateur PowerShell 5.1 (en ligne, hors-ligne, dry-run)
├── README.md                 # Documentation FR / EN
├── official_packages/        # (Cache binaire local — non versionné dans Git > 100 Mo)
└── exported_infs/            # (Non publié : pilotes propriétaires, à exporter depuis votre propre W6)
