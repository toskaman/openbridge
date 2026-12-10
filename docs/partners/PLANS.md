# Plans: how a company works with OpenBridge

> 🇫🇷 [Lire en français](PLANS.fr.md)

Three ways to use OpenBridge: free and open source under the AGPL, or with a commercial licence. [Version française](#version-française).

> **Public price list and purchase dossier.** Standard prices are fixed in the [partner dossier](sellable/README.md): **Pilot €7,500 excl. VAT**, **Partner €14,900 excl. VAT/year**, **OEM €39,900 excl. VAT/year** up to 25,000 units, then **€0.40 excl. VAT/unit**. “Per agreement” pricing is reserved for out-of-scope work and co-development.

| | **Community (AGPL)** | **Partner** | **OEM / Embedded** |
|---|---|---|---|
| **For** | everyone: individuals, research, nonprofits, companies | device makers integrating their products | companies shipping OpenBridge in their products or apps |
| **Price** | free | €14,900 excl. VAT/year (standard scope) | €39,900 excl. VAT/year up to 25,000 units; €0.40 excl. VAT/unit beyond |
| **Paperwork** | none ([AGPL-3.0](../../LICENSE)) | written agreement ([term sheet](PARTNER_LICENSE.md)) | written agreement |
| Run the core | any use, commercial too | commercially, internally, QA and CI | commercially, in your products |
| Test with your products, labs, CI | ✅ | ✅ | ✅ |
| Modify the core | ✅ (share your changes if you ship them) | for interoperability, sent back | as agreed |
| Demos to your customers | ✅ | ✅ | ✅ |
| Distribute in your products or apps | under the AGPL (your version stays open) | option | ✅ |
| Integration kit (Apache 2.0) | ✅ | ✅ | ✅ |
| Integration built and maintained for your products | — | ✅ | ✅ |
| Emulator of your device | — | ✅ | ✅ |
| Test suite and benchmarks in CI, every release | — | ✅ | ✅ |
| Public compatibility report with evidence | — | ✅ | ✅ |
| [Verified by OpenBridge](VERIFIED.md) label | — | when the criteria are met | when the criteria are met |
| [Skill pack](../SKILL_PACKS.md) showcasing your device | — | 1 included | as agreed |
| [Quality reports](../QUALITY_REPORTS.md) per firmware | — | monthly, from opted-in installs | monthly |
| Support | community (GitHub) | agreed response times | agreed response times, long-term-support branch |
| Security fixes | latest release | latest release + your agreed versions | your shipped versions, for the agreed period |
| Confidentiality (NDA) | — | ✅ | ✅ |

## Services, on their own or added to a plan

| Service | What you get |
|---|---|
| **[API and SDK audit](AUDIT.md)** | A written integrator's report: protocol quirks, documentation gaps, firmware pitfalls, reproducible test cases. The ENGO dossier (19 documents) is an example. |
| **[Voice model for your product](../PARTNER_VOICE_MODEL.md)** | OpenBridge's command model trained on your product names, commands and languages; runs offline; scored on requests nobody trained on. |
| **[Skill pack](../SKILL_PACKS.md)** | Ready-made features showing your device working with other brands, installable in one command, reviewed and pinned by checksum. |
| **[Neutral benchmark run](BENCHMARK.md)** | Your device measured with the public method (latency, reliability, exact Undo, refusals). Results are published as measured. |
| **[Co-marketing](CO_MARKETING.md)** | An animation and a demo video with your device, a case study, a joint demo at a trade show. |
| **Try it in 5 minutes** | [Bring your device, leave with an integration](https://toskaman.github.io/openbridge/integrate.html): an adapter, an emulator and passing tests generated in your browser from your API description ([how it works](../INTEGRATE_YOUR_DEVICE.md#from-an-api-description)). |

Standard prices are fixed in the [purchase dossier](sellable/README.md). Out-of-scope work is quoted per agreement: **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Plans)**.

---

## Version française

| | **Communauté (AGPL)** | **Partenaire** | **OEM / intégré** |
|---|---|---|---|
| **Pour qui** | tout le monde : particuliers, recherche, associations, entreprises | fabricants qui intègrent leurs produits | entreprises qui livrent OpenBridge dans leurs produits ou applis |
| **Prix** | gratuit | 14 900 € HT/an (périmètre standard) | 39 900 € HT/an jusqu’à 25 000 unités ; 0,40 € HT/unité au-delà |
| **Papiers** | aucun ([AGPL-3.0](../../LICENSE)) | accord écrit ([term sheet](PARTNER_LICENSE.md)) | accord écrit |
| **Usage** | tout usage, commercial compris (vos modifications restent ouvertes si vous les diffusez) | commercial en interne, QA, CI, démos clients | commercial, dans vos produits |
| **Ce qui est fait pour vous** | — | intégration maintenue, émulateur, tests et benchmarks à chaque version, rapport de compatibilité, 1 pack de skills, rapports qualité mensuels | idem, plus branche maintenue sur la durée convenue |

Services à la carte : audit d'API et de SDK, modèle vocal pour votre produit, pack de skills, benchmark neutre,
co-marketing. Devis : **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Formules)**.
