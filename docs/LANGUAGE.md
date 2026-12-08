# Documentation language policy

> 🇫🇷 [Lire en français](LANGUAGE.fr.md)

**English is the default and canonical language for the repository.** It is the language of the source code, the
CLI, the API, the tests, the issue tracker, the commit messages and the English documentation. A reader who does
not choose a language gets English.

French is a first-class reading language for the user-facing documentation. Every current non-generated
top-level guide has a French counterpart named `<page>.fr.md`, with a banner that links back to the English page. The French
[documentation index](README.fr.md) is the entry point for French readers. In case of any discrepancy, the English
page is authoritative.

## What is translated

The French versions cover the path a user, partner or contributor needs most:

- installation, quickstart, platforms, troubleshooting and CLI reference;
- architecture, device integration and the main device guides;
- privacy, permissions, threat model, licensing and support;
- all tutorials, partner landing pages and generated integration READMEs.

A page is considered translated only when it has a `.fr.md` sibling in the same directory, the same heading levels,
the same number of code fences, a French/English banner, and no broken local links. The
[translation manifest](translations.json) is the machine-readable list; `python -m dev.check_docs` verifies it.

## What stays English

Some material is deliberately kept in English:

- **Generated data:** [HARDWARE_TEST_MATRIX.md](HARDWARE_TEST_MATRIX.md) is generated from the evidence registry;
  translating it by hand would break its provenance. Its role is explained in French in the [documentation index](README.fr.md) and in a
  [French reading guide](HARDWARE_TEST_MATRIX_GUIDE.fr.md).
- **Release history:** `CHANGELOG.md` is a chronological record kept in English; `CHANGELOG.fr.md` gives a French summary of recent changes. The full journal remains the source of truth.
- **Historical and evidence material:** archives, audits, benchmark receipts and evidence ledgers keep their
  original bytes and references. They are provenance records, not current instructions.
- **Machine-readable contracts:** OpenAPI, JSON Schemas and protocol identifiers stay in English.
- **Third-party and partner technical dossiers:** the partner index is translated; deep technical dossiers keep
  their original language and links.

These pages remain reachable from the French index with a French description. If a page becomes current
user-facing documentation, it must gain a French counterpart in the same change.

## Rules for a new or changed page

1. Write the English page first; it is the source of truth.
2. Add or update the `.fr.md` sibling and keep the same heading levels and code fences.
3. Put this banner at the top of the French page:

   ```text
   > **Français** · [English](PAGE.md)
   > Version française. En cas d’écart, la version anglaise fait foi.
   ```

4. Add the French page to [translations.json](translations.json) and to the French index when it is a new entry.
5. Run:

   ```sh
   python -m dev.check_docs
   python -m unittest -v tests.unit.test_docs_bilingual
   ```

6. Do not translate commands, flags, API field names, code identifiers, product names or URLs. Translate the
   explanation around them.

## Legal texts

French translations of [CLA](CLA.fr.md), [GDPR](GDPR.fr.md) and [LICENSING](LICENSING.fr.md) are provided for
understanding. The English text remains the binding version; a translation never creates a different legal right
or obligation.

## Why English stays the default

English keeps one canonical source for code review, issue reports, releases and external contributors. French
readers get a complete entry point and translations of the guides they use, without forking the technical truth
into two competing versions. This is a deliberate choice, not a claim that French is secondary for users.
