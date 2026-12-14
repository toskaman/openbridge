# Instructions for coding assistants working on OpenBridge

> 🇫🇷 [Lire en français](AGENTS.fr.md)

## "What's new" log: update it on EVERY change, before you finish (non-negotiable)

The README has a "What's new" section just above "See it in action" (between `<!-- whatsnew:start` and `<!-- whatsnew:end -->`).
Every change adds one line there, in the same change and without being asked: a feature, a partner update, a fix people
would notice, a test, CI work, documentation, a translation, or a rules file. No change is too small to get an entry.

1. Format: ``- `YYYY-MM-DD HH:MM` **Short title:** one plain sentence.`` Paris time, newest first.
2. The README block holds 3 items and no more: the new entry plus the 2 newest, one sentence each, all dated. Do not
   add undated lines or history there; older entries and the detail stay in `CHANGELOG.md`. When the block has more
   items, run `python -m dev.check_whats_new --fix`: it cuts both READMEs to the 3 newest dated entries.
3. Add the same entry, translated, to `README.fr.md` (same date and time).
4. Also add the matching `CHANGELOG.md` line under `## Unreleased`.
5. Update affected hardware partner pages/docs (`docs/partners/*.md`, `docs/partners/<partner>/README.md`, `docs/GLASSES.md`, `docs/ANDROID_COMPANION.md`), `docs/api/openapi.json` (if API changed), and run `tests.unit.test_whats_new` + `tests.unit.test_partner_commitments` + `python -m dev.device_registry --check` before pushing/merging to GitHub.
6. `tests/unit/test_whats_new.py` checks the format, the order and that both languages match.
7. CI enforces it: the `whats-new` job (`python -m dev.check_whats_new --base origin/main`) fails any pull request
   that does not add a dated entry to both READMEs and a CHANGELOG line. Dependabot manifest/pin bumps
   (`dependabot[bot]`) are exempt — the job skips them, like the CLA check already does — because they carry
   no user-visible change to log; the full test jobs still run on them, and the rule above still applies to
   every human change.
8. A direct commit to `main` follows the same rule as a pull request. Do not push or merge a change without its entry.
9. Run `python -m dev.check_whats_new --base origin/main` before you push.
10. A local pre-commit hook runs the same check on staged changes (`python -m dev.check_whats_new --staged`).
    Install it once with `sh scripts/git-hooks/install.sh`. `git commit --no-verify` skips it for one commit only.

## Hardware partners: always keep their credits (non-negotiable)

OpenBridge has promised things to its hardware partners (ENGO, Elecrow, ChinaPC, SSK Technology, Sawatell, Kalea Informatique, and any partner added later).
Before changing the README, the docs, the website or anything generated from them:

1. Read [docs/partners/COMMITMENTS.md](docs/partners/COMMITMENTS.md) and [docs/partners/partners.json](docs/partners/partners.json).
2. Keep every partner credit and link listed there. Restyle or move them if needed, never remove them.
3. When a partner asks for something new, record it in `partners.json`, on the partner's page and in
   `COMMITMENTS.md` in the same change, and extend `tests/unit/test_partner_commitments.py` if it can be checked.
4. Never publish partner results that were not measured on the real device. "Planned" stays "planned".
5. Run `python -m unittest tests.unit.test_partner_commitments` before finishing.
6. Always name hardware partners explicitly in logs, CI steps/output, benchmarks, commit messages, and PRs
   (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient, ChinaPC, SSK Technology, Sawatell, Kalea Informatique, and any partner in
   `docs/partners/partners.json`) so partner names always appear visibly in OpenBridge logs and GitHub CI.

## Glasses: what the hardware is missing goes to ENGO (always)

When a glasses feature is blocked or made awkward by the glasses themselves (firmware, fonts, gestures, Bluetooth,
missing docs), add it to `docs/partners/engo/ENGO_FEATURE_REQUESTS.md` in the same PR: what was measured, why it
matters to wearers, the smallest change that would unlock it, and a priority. Update the "Last update" line. When a
firmware or SDK release delivers an item, move it to "Done" with the version. The same applies to other hardware
partners: keep one such file per partner in its folder.

## Documentation language: English default, French user path (non-negotiable)

English is the default and canonical documentation language. Every current user-facing page must have a French
counterpart named `<page>.fr.md`, with a French/English banner and the same heading levels and code fences. French
pages are translations; the English page prevails on any discrepancy. Generated data, historical evidence and
deep partner dossiers stay English and must be described in the [French documentation index](docs/README.fr.md).
Read [docs/LANGUAGE.md](docs/LANGUAGE.md), update [docs/translations.json](docs/translations.json), and run
`python -m dev.check_docs` in the same change.

## Other house rules

- Emulated or simulated results are always labelled as such and never counted as physical proof.
- `docs/HARDWARE_TEST_MATRIX.md` is generated: run `python -m dev.device_registry --render`, do not hand-edit it.
- Install table facts live in `docs/INSTALL_FACTS.json`. After a fact change, run `python scripts/site/install_facts.py --write`, then `--check`; CI checks both README blocks.
- README illustrations (except the hand-made animations `hero.svg` and `interop-demo.svg`) are generated by
  `python scripts/site/build_readme_art.py`.
- Write plainly. Few emojis, no marketing filler, no claim without evidence.

<!-- TOKEN_SHIELD_START -->
## Token Shield & FastNav Protocol (Static)

### 1. File Targeting (MCP First)
- Always pass the **repository root directory** as `root` (never a file path); narrow large repos with `glob` on `repo_map`, `locate`, and `symbol_refs`.
- **Conditional routing**:
  - Broad task / unfamiliar repo: call `repo_map(root, focus_files?, glob?, max_tokens=1024)` + `git_focus(root)` in parallel.
  - Known file or symbol: skip straight to `locate(root, query, mode="auto"|"symbol"|"trigram"|"files"|"regex", glob?, offset?)` or `read_slice(root?, targets)`.
- Batch reads in a single `read_slice(root?, targets)` call (supports `symbol` including `Parent::method`, line ranges, or `skeleton: true` outline on large files; auto-reads <=120 lines).
- Fallback only if MCP unavailable: `rg` / `fd` / `ast-grep` (`sg`). Never dump files >150 lines without a target.

### 2. Token Shield & Precision
- Before any rename or refactor, run `symbol_refs(root, symbol, glob?)` (AST + trigram catches comments, strings, XAML).
- Isolate noisy multi-file exploration, search, or test-log triage in subagents; return compact summaries only.
- Apply surgical edits; for repetitive multi-hunk refactors across files, run a deterministic Python/AST script.
- Wrap verbose bulk CLI checks (`git status/log`, `gh`, `cargo/dotnet build/test`, `pytest`, `ruff`, `mypy`) with `rtk` fail-open; skip `rtk` when raw/structured output is required (`--nocapture`, `--json`, `--format`, targeted diff/show).
- Fail-open invariant: never hide, summarize away, or truncate stderr, compiler errors, stack traces, or exit != 0 output.
- Prose style: concise, zero filler, direct facts; keep code, identifiers, paths, and error text verbatim.

### 3. Project Auto-Optimization
- If a workspace contains source code and lacks `TOKEN_SHIELD_START` in project rules, call `ensure_project_optimized(root, apply=true)` once.
<!-- TOKEN_SHIELD_END -->
