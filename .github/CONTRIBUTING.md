# Contributing to OpenBridge

> 🇫🇷 [Lire en français](CONTRIBUTING.fr.md)

Thank you for helping with OpenBridge. Read [AGENTS.md](../AGENTS.md), [docs/README.md](../docs/README.md) and the [documentation language policy](../docs/LANGUAGE.md) before changing code or documentation.

## Before you start

- One independent developer maintains OpenBridge alone. Reviews and replies can take time.
- Open an issue on [GitHub](https://github.com/toskaman/openbridge/issues) first before starting big changes.
- Keep changes focused and test them locally before opening a pull request.

## Filing an issue

Start at the [issue chooser](https://github.com/toskaman/openbridge/issues/new/choose). It opens the [bug report form](https://github.com/toskaman/openbridge/blob/main/.github/ISSUE_TEMPLATE/bug_report.yml) and the [feature request form](https://github.com/toskaman/openbridge/blob/main/.github/ISSUE_TEMPLATE/feature_request.yml). Both forms live in the [issue template directory](https://github.com/toskaman/openbridge/tree/main/.github/ISSUE_TEMPLATE).

- **Bug report:** the form asks for the exact command or action, the version or commit, the environment, the steps, the expected behavior and the actual result. Add:
  - the `openbridge doctor --json` output;
  - the receipt of the failed action;
  - a short log excerpt.

  Remove secrets, tokens, passwords, personal data and personal file paths before you submit.
- **Feature request:** describe the problem first, then the smallest useful solution and its area.
- **Pull request:** fill in the Summary, Linked issue, Type of change, What changed, How I tested and Checklist sections of the [pull request template](https://github.com/toskaman/openbridge/blob/main/.github/PULL_REQUEST_TEMPLATE.md). An empty template is closed.

For support channels and response times, see [docs/SUPPORT.md](../docs/SUPPORT.md).

### Security reports

Do not report a security vulnerability in a public issue or discussion. Follow [SECURITY.md](SECURITY.md) and email `info@lepcpro.fr` with the subject `[SECURITY] OpenBridge`.

## Set up

OpenBridge runs on Python 3.14 (`3.14.4` in CI) using only the Python standard library (no runtime dependencies in [pyproject.toml](../pyproject.toml)). On Linux and macOS, use `python3` where these steps show `python`.

1. Clone the repository and enter the directory:

   ```sh
   git clone https://github.com/toskaman/openbridge.git
   cd openbridge
   ```

2. Run the offline demo without hardware:

   ```sh
   python -m src.cli demo
   ```

   To start the local web interface on `http://127.0.0.1:18765`, run `python -m src.server`.

3. Optional: install it as a command. `python -m pip install -e .` adds `openbridge` and `openbridge-server` to your
   PATH (editable install: the code stays in your clone).

4. Optional extras live in [pyproject.toml](../pyproject.toml) under `[project.optional-dependencies]` (`bleak` for PC
   Bluetooth LE observation, `tinytuya` for local Tuya devices, `pillow` under the `hud` extra for the ENGO / ActiveLook
   HUD emulator):

   ```sh
   python -m pip install -e ".[hud]"
   ```

5. Browser test tools live in [pyproject.toml](../pyproject.toml) under `[dependency-groups].dev` (Playwright, only for the browser checks):

   ```sh
   python -m pip install --group dev
   python -m playwright install --with-deps chromium
   ```

A clone from GitHub runs the **full edition**. The public downloads run the **demo edition** (public models only);
set `OB_EDITION=demo` to try it from source. See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

## Run the tests

Run the repository checks and unit tests before pushing or opening a pull request:

```bash
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments
python -m unittest -v tests.unit.test_docs_bilingual
python -m dev.check_docs
python -m dev.device_registry --check
python -m dev.check_whats_new --base origin/main
```

Run the full dependency-free test suite and bytecode check (same commands as `.github/workflows/verify.yml`):

```bash
python -m unittest -v tests.unit.test_partner_commitments
python -m unittest -v tests.unit.test_cli_read_only_matrix
python -m unittest -v tests.integration.test_nightly_soak_cycle
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

Optional test suites from `.github/workflows/verify.yml`:

- Micro-benchmarks:
  ```bash
  python scripts/verify/bench.py
  ```
- ENGO / ActiveLook HUD emulator tests (requires `pillow` via `python -m pip install -e ".[hud]"` from [pyproject.toml](../pyproject.toml)):
  ```bash
  python -m unittest -v tests.unit.test_activelook tests.unit.test_engo_killer_features tests.unit.test_engo_ai_bridge tests.unit.test_engo_openbridge_neural_integration tests.unit.test_hud_studio
  ```
- Browser smoke tests (requires `--group dev` from [pyproject.toml](../pyproject.toml) and Playwright browsers):
  ```bash
  python -m tests.e2e.run_smokes --list
  python -m tests.e2e.run_smokes --mode hermetic
  python -m tests.e2e.command_center_smoke
  python -m tests.e2e.route_inspector_smoke
  python -m tests.e2e.control_consent_smoke
  python -m tests.e2e.agent_portal_smoke
  python -m tests.e2e.offline_smoke
  python -m tests.e2e.guided_smoke
  python -m tests.e2e.fabric_smoke
  python -m tests.e2e.ui_v2_smoke
  python -m tests.e2e.integrate_page_smoke
  ```

## Rules every pull request must follow

These rules are defined in [AGENTS.md](../AGENTS.md) and checked in CI:

- **Update "What's new" and the changelog on every change, without being asked.** This is the first rule: tests, CI, documentation, translations and rules files count as changes. Add one line in [README.md](../README.md) between `<!-- whatsnew:start` and `<!-- whatsnew:end -->` in the format `` - `YYYY-MM-DD HH:MM` **Short title:** one plain sentence. `` (Paris time, newest first). The block holds 3 items and no more: the new entry plus the 2 newest, one sentence each, all dated, with no undated line or history; older entries and the detail stay in `CHANGELOG.md`. `tests/unit/test_whats_new.py` and `dev.check_whats_new` fail when the block has more than three, and `python -m dev.check_whats_new --fix` cuts both READMEs back to the three newest dated entries. Add the matching translated entry with the same date and time in [README.fr.md](../README.fr.md), and add the matching line under `## Unreleased` in [CHANGELOG.md](../CHANGELOG.md). The `whats-new` CI job runs `python -m dev.check_whats_new --base origin/main` and fails pull requests that miss any of these three updates. A local pre-commit hook blocks a commit that misses them: install it once with `sh scripts/git-hooks/install.sh` (`git commit --no-verify` skips it for one commit).
- **Never remove hardware partner credits.** Read `docs/partners/COMMITMENTS.md` and `docs/partners/partners.json` before editing `README.md`, docs, or the website. You may move or restyle partner credits and links, never delete them. When a partner adds a new commitment, update `docs/partners/partners.json`, the partner page, and `docs/partners/COMMITMENTS.md` in the same pull request, and extend `tests/unit/test_partner_commitments.py` if checkable.
- **Label simulated results.** Emulated or simulated results must always be labelled as such and never counted as physical hardware proof.
- **Never publish unmeasured results.** Do not publish device or partner numbers that were not measured on real hardware. Keep "planned" items marked as planned.
- **Name hardware partners in commits and logs.** Name relevant hardware partners explicitly in commit messages, pull requests, logs, CI steps, and benchmarks (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient, ChinaPC, SSK Technology, Sawatell, Kalea Informatique, and any partner in `docs/partners/partners.json`).
- **Keep generated files in sync.** Do not hand-edit [docs/HARDWARE_TEST_MATRIX.md](../docs/HARDWARE_TEST_MATRIX.md); regenerate it with `python -m dev.device_registry --render`. If a change affects glasses hardware, firmware, fonts, gestures, or Bluetooth, update `docs/partners/engo/ENGO_FEATURE_REQUESTS.md` in the same pull request.
- **Keep the documentation bilingual.** English is the default and canonical language. Every current user-facing page needs a French `<page>.fr.md` counterpart with the same headings and code fences, a French/English banner and a valid local link. Update [docs/translations.json](../docs/translations.json), the [French index](../docs/README.fr.md) for new entries, and run `python -m dev.check_docs`. Generated data, historical evidence and deep partner dossiers stay English and must be described in French in the index. See [docs/LANGUAGE.md](../docs/LANGUAGE.md).

## Adding a device

Follow [docs/INTEGRATE_YOUR_DEVICE.md](../docs/INTEGRATE_YOUR_DEVICE.md) to add a new device integration.

You can scaffold the adapter, emulator, fabric ingest module, tests, and partner checklist with:

```bash
python -m src.cli partner new "Acme Lamp" --category lamp
```

With an editable install (`python -m pip install -e .`), you can also run `openbridge partner new`. Pass `--from-openapi <file.json>` to generate the integration from an OpenAPI 3 description.

## Licence of contributions

OpenBridge is licensed under the [GNU AGPL-3.0](../LICENSE) (the partner integration kit in `src/partner_kit.py` is under [Apache 2.0](../LICENSES/Apache-2.0.txt)). A commercial licence is available for closed products; see [docs/LICENSING.md](../docs/LICENSING.md).

To preserve dual-licensing (open-source AGPL-3.0 and commercial/OEM licences), contributions merged into the OpenBridge core require signing the [OpenBridge CLA](../docs/CLA.md) (`Signed-off-by` DCO trailer + agreement to `docs/CLA.md`). Partner-kit integrations kept in a partner's own repository stay under the partner's chosen licence and do not require signing the CLA.

