# OpenBridge licensing

> 🇫🇷 [Lire en français](LICENSING.fr.md)

Since 30 November 2026, OpenBridge is **open source under the GNU AGPL-3.0**. Companies that cannot follow the AGPL
can get a commercial licence instead. Versions published before that date keep the licence they were published under.

| What | Licence | What you may do |
|---|---|---|
| **The OpenBridge core**: everything in this repository not listed in the next row (runtime, gate, adapters, fabric, apps, UI, AI tooling, docs) | [GNU AGPL-3.0](../LICENSE) (`AGPL-3.0-only`) | Use, study, modify and redistribute it, commercially too. If you distribute it, or let people use a modified version over a network, you share your version's source under the AGPL. |
| **The integration kit**: [`src/partner_kit.py`](../src/partner_kit.py), every file it generates with `openbridge partner new` (they carry `SPDX-License-Identifier: Apache-2.0`), and the integration guide [`INTEGRATE_YOUR_DEVICE.md`](INTEGRATE_YOUR_DEVICE.md) | [Apache License 2.0](../LICENSES/Apache-2.0.txt) | Use, modify and redistribute, commercially too, keeping the notices. |
| **Your own code**: firmware, SDKs, apps, and the code you write in or around the generated files | **Yours** | Your licence: proprietary, MIT, Apache 2.0... OpenBridge claims no rights over it. |
| **A company that does not want the AGPL obligations** | Commercial licence, written agreement ([term sheet](partners/PARTNER_LICENSE.md)) | Ship or run OpenBridge in closed products and services without publishing your changes. |

## What this means in practice

- **At home, in a lab, in research:** use it freely. The AGPL asks nothing of you unless you distribute OpenBridge
  or offer a modified version to other people over a network.
- **A company testing OpenBridge:** you can install, run, modify and test it internally, with your own products, labs
  and CI, for free and with no signature. Internal use is not distribution.
- **Shipping it:** if OpenBridge (modified or not) goes into a product, an app or a hosted service used by others, the
  AGPL applies to that version: its source must be available to those users under the AGPL. If you cannot do that,
  a commercial licence replaces the AGPL for you.

## What this means for a partner

- **You can build and publish your integration freely.** The adapter, emulator, graph entry, tests and checklist
  that `openbridge partner new` generates are Apache 2.0; what you write in them is yours. You can keep them in your
  own repository, under your own licence.
- **The core they import is AGPL-3.0.** A product that ships your integration together with the OpenBridge core is a
  combined work: either it follows the AGPL, or it is covered by the [commercial licence](partners/PARTNER_LICENSE.md).
- **Contributing back:** an integration you send to this repository is accepted under Apache 2.0 for the generated
  parts and requires the [OpenBridge CLA](CLA.md) (`Signed-off-by` + commercial relicensing grant, while you retain copyright) for core contributions so both AGPL-3.0 and commercial licences remain legally clean.

## Other terms and third parties

- Third-party dependencies, SDKs, model weights and services keep their own terms: see the
  [third-party inventory](THIRD_PARTY.md). Model weights are not covered by the AGPL.
- No licence above grants trademark or branding rights in the OpenBridge name, logo or identity.
- “OpenBridge” is a working name, not the final one; the project will be renamed later.

## Plans at a glance

Community (free, AGPL, for everyone), Partner and OEM (commercial licence): what each includes is on one page,
[Plans](partners/PLANS.md).

## Commercial licensing

The AGPL covers everyone who can share their changes. Companies that want to keep their version closed, or want more
than the code, get a separate written licence. The [term sheet](partners/PARTNER_LICENSE.md) lists what it covers:

- **A commercial licence instead of the AGPL.** Use, modify and ship the OpenBridge core in your own products, apps or
  services without the AGPL's obligation to publish your changes.
- **Your code and data stay yours.** OpenBridge claims no rights over a partner's firmware, SDKs, documentation, test
  data or trademarks, and uses them only for that partner's integration.
- **Confidential when you need it.** Work can happen under the partner's NDA. Material shared confidentially stays out
  of the public repository; only what the partner approves is published.
- **Other commercial uses**, such as co-developing a feature, are agreed case by case.

The exact terms are set in a written agreement signed by both parties. This page describes what such an agreement
offers; it is not itself a licence grant. Nothing here is legal advice.

Contact: **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Commercial%20licensing)** ·
[Partner program](partners/README.md) · [Security policy](../.github/SECURITY.md) · [Privacy note](PRIVACY.md)
