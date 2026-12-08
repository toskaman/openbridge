# OpenBridge Contributor License Agreement (CLA)

> 🇫🇷 [Lire en français](CLA.fr.md)

To preserve OpenBridge's dual-licensing model ([GNU AGPL-3.0](../LICENSE) for open-source distribution and [commercial / OEM licences](LICENSING.md) for hardware partners who cannot ship AGPL software), every external contribution merged into the OpenBridge core requires this Contributor License Agreement.

Note: integrations generated with `openbridge partner new` (`src/partner_kit.py`, Apache 2.0) kept in a partner's own repository do **not** require signing this CLA.

## 1. Definitions

- **"You"** means the individual or legal entity submitting a Contribution to OpenBridge.
- **"Maintainer"** means the OpenBridge project owner (Jordy Cuvelier, `info@lepcpro.fr`, and any successor entity or assignee of the OpenBridge project).
- **"Contribution"** means any source code, documentation, hardware adapter, emulator, schema, test, or other work of authorship intentionally submitted by You for inclusion in the OpenBridge repository (via pull request, patch, or commit).

## 2. Grant of Copyright and Relicensing Rights

Subject to the terms of this Agreement:

1. **You retain ownership** of the copyright in Your Contribution.
2. You grant to the Maintainer a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable copyright license to reproduce, prepare derivative works of, publicly display, publicly perform, sublicense, and distribute Your Contribution and such derivative works under:
   - the **GNU Affero General Public License v3.0 (`AGPL-3.0-only`)**,
   - the **Apache License 2.0** (where applicable to `partner_kit` components), **and**
   - **commercial or proprietary licences** offered by the Maintainer to partners, OEMs, and enterprise licensees (including the right to transfer or assign these licensing rights to an acquirer or successor entity of OpenBridge).

## 3. Grant of Patent License

Subject to the terms of this Agreement, You grant to the Maintainer and to recipients of software distributed by the Maintainer a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable patent license under Your Essential Claims (patent claims necessarily infringed by Your Contribution alone or in combination with the OpenBridge project) to make, have made, use, offer to sell, sell, import, and otherwise transfer Your Contribution. This patent license terminates with respect to any entity that institutes patent litigation alleging that OpenBridge or Your Contribution constitutes direct or contributory patent infringement.

## 4. Representations (Developer Certificate of Origin)

You represent that:

1. Your Contribution is Your original creation, or You have sufficient rights and authority to grant the licenses above (and if submitted on behalf of an employer, You are authorized to do so).
2. You are not aware of any third-party license restriction (such as unapproved GPL/AGPL-incompatible or proprietary code) that conflicts with these grants.
3. Every commit includes a `Signed-off-by: Name <email>` line confirming agreement with this CLA and the [Developer Certificate of Origin (DCO 1.1)](https://developercertificate.org/).

## 5. No Warranty

Unless required by applicable law or agreed to in writing, You provide Your Contribution on an **"AS IS"** basis, without warranties or conditions of any kind.

## 6. How to Sign

Add your `Signed-off-by: Full Name <email>` trailer to each commit (`git commit -s`, with the same email as the commit author) and write `I agree to the OpenBridge CLA (docs/CLA.md)` in the description of each pull request. The `cla` CI job ([dev/check_cla.py](../dev/check_cla.py)) checks both; pull requests from the maintainer and from bots are exempt.

*This text is a standard open-core CLA draft for engineering and governance readiness; have qualified legal counsel validate entity details before commercial closing.*
