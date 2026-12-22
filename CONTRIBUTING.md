# Contributing to CWFIS

Thanks for helping. [Development](docs/Development.md) is the map of the code: where things live, how the data
flows, and how the tests work. This page has the rules every change keeps and how a release is made.

## Checking a change

On Python 3.14 (what Home Assistant 2026.11 runs on), from the repository root:

```sh
python -m pip install --require-hashes --only-binary=:all: -r requirements-ci.txt
python -m pip install -r requirements_test.txt
python -m venv .venv-typing && .venv-typing/bin/python -m pip install -r requirements_typing.txt
ruff check && ruff format --check
.venv-typing/bin/python -m mypy
python -m pytest
node --test tests/frontend/*.test.mjs
python scripts/build_package.py
```

The dashboard's JavaScript (`custom_components/cwfis/frontend/`) is tested with Node.js's own test runner: no
`package.json` and no npm packages.

The type check runs in its own environment, against the Home Assistant release CWFIS targets
(`requirements_typing.txt`), because the tests' requirements bring an older one. It's mypy in strict mode
(settings in `pyproject.toml`), which Home Assistant's quality scale asks for at Platinum.

`scripts/install.sh` and `scripts/check.sh` do exactly this, and they're what every workflow runs, so a change that
passes here passes on Gitea and GitHub too. GitHub additionally runs Home Assistant's `hassfest` and the
Marketplace's own checks, which come from GitHub and can only run there. [tests/README.md](tests/README.md) lists
what each test checks.

## Standards for every change

- **Readable over clever.** Write code a newcomer can follow on the first read. Prefer a few plain lines with a named
  variable to a dense one-liner, a nested conditional expression, or a trick that needs a comment to decode.
- **Comment the why.** Every function and class has a docstring. Comments explain why the code does something
  non-obvious (a quirk of the service, a Home Assistant rule, a deliberate trade-off), not what each line does.
- **Keep names consistent.** The same words for the same things, Home Assistant's conventions for entities and
  config entries, `snake_case` for Python names and `camelCase` for JavaScript.
- **Keep the docs in step.** When you change a function, class or behaviour, update its docstring, its comments, the
  pages under `docs/`, the README and `CHANGELOG.md` in the same commit.
- **Keep the tests green.** Every change keeps existing behaviour and passes every test. When you fix a bug, add the
  situation that caused it to the tests so it stays fixed.
- **No new dependencies without approval.** Don't add a third-party library (to `manifest.json`, the test
  requirements or CI) without asking in an issue first. The integration has no requirements of its own.
- **Validate all outside data.** Wrong types, NaN, infinity and impossible values count as missing; one bad record
  never fails the whole update, and each optional source fails on its own. Requests have a timeout, follow no
  redirects, accept only the expected content type and stop at a size limit. Never log a raw response or a request's
  address.
- **Round locations before they leave Home Assistant**, to two decimal places (about 1 km). Keep full precision only
  for what's worked out locally, and keep [Privacy](docs/Privacy.md) in step with every request the code makes.
- **Keep the quality scale.** CWFIS meets Home Assistant's
  [integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) up to
  Platinum; `custom_components/cwfis/quality_scale.yaml` says how each rule is met or why it doesn't apply. A change
  keeps every rule met (fully typed code, translated names, icons and errors, a repair for anything the user must
  fix) and updates that file when a rule's status changes. When Home Assistant adds a rule, a test fails until it's
  listed there.
- **Write down security trade-offs.** When a hardening step is deliberately skipped, say why in
  [Development](docs/Development.md#quality-scale-and-security-trade-offs).

### Test layout

```text
tests/
  conftest.py            fixtures: custom integrations enabled, Home and its sensors, the fake servers
  fakes.py               the fake CWFIS and Open-Meteo servers, test data builders, set-up helpers
  test_init.py           setup, unload, retrying, entity IDs and names
  test_config_flow.py    setup and the Configure form, every error
  test_<platform>.py     one per platform: every entity's state and attributes
  test_diagnostics.py    the diagnostics download, nothing in TO_REDACT survives
  test_<subject>.py      other checks (coordinator requests, helpers, the repository)
  test_release.py        the release scripts and workflows
```

Tests use `pytest-homeassistant-custom-component` (pinned exactly in `requirements_test.txt`): set the integration up
with `MockConfigEntry`, fake the servers with `aioclient_mock` (see `fakes.py`), and read entities through
`hass.states`, never by calling the integration's internals. They must pass offline.

### The Marketplace

`hacs.json` at the root is the Marketplace's file: the name it lists and the oldest Home Assistant the integration
runs on, currently `2026.11.0`. The Marketplace hides a release from older Home Assistant installs. That version must
agree with the README's and [Installation](docs/Installation.md)'s "Needs" lines, the blueprint's `min_version` and
this section; `tests/test_repository.py` fails if they differ. `hacs.json` doesn't set `zip_release`: the
Marketplace installs `custom_components/cwfis/` straight from the tagged source.

### Only the latest Home Assistant

CWFIS targets the current Home Assistant release only. When a new release changes an API, move to the new way and
raise the minimum version (above) to that release, rather than keeping code for older versions. Opt in to new Home
Assistant behaviour straight away (for example `async_entity_id_changed` in `entity.py`). Write for Home Assistant's
current conventions: no `from __future__ import annotations`, `probatio` rather than `voluptuous` for schemas, and
entity names and icons from `translations/en.json` and `icons.json` by translation key. With each Home Assistant
release, also move `homeassistant` in `requirements_typing.txt` to it, so the type check sees its current API.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/): a type, then a short summary in the imperative,
lower case. A release commit ends its subject with `, release <version>`. The body says in a sentence or two what
changed for users and why, then lists the changes.

```text
feat: show what fires and smoke mean for each zone, release 2026.12.3
fix: keep the last value when the service is briefly unreachable
refactor: split the coordinator's update into steps
docs: explain the safety settings
test: cover a reply with a missing field
ci: update the pinned actions
```

A breaking change (entity IDs, state values, removed options) adds `!` after the type and a `BREAKING CHANGE:`
paragraph, and opens its changelog entry with a bold **Breaking:** bullet. No AI attribution trailers; the only
trailer is `Co-authored-by:` for a contributor whose work is applied.

## Releasing

Gitea is the main copy of this repository. It push-mirrors to GitHub, the public copy: the Marketplace installs from
GitHub's releases, so every link in the docs and release notes points there.

**Versions are dates**: `YYYY.M.D` without leading zeros (`2026.11.29`), in US Eastern time. A second release on the
same day adds a fourth number from 2 (`2026.11.29.2`, then `.3`). That's Home Assistant's own format, and it sorts
correctly in the Marketplace, where a suffix such as `-R2` would be read as a pre-release and sort below the plain
date. There are no pre-releases. The tag is `v<version>`, and the release title `V<version>`.

To cut a release:

1. Bump `version` in `custom_components/cwfis/manifest.json`. It's the only version number in the project.
2. Add `## <version>` at the top of [CHANGELOG.md](CHANGELOG.md), moving anything under `## Unreleased` into it:
   user-facing bullets first, then `### Repository` for what users never see.
3. Run the checks above.
4. Commit on `main`, and tag it: `git tag -a v2026.11.29 -m "CWFIS 2026.11.29"`.
5. Push both to Gitea together: `git push origin main v2026.11.29`.

Then, without anything else to do:

- **Gitea's Release workflow** (`.gitea/workflows/release.yml`) checks the tag is a date version that matches the
  manifest and the changelog (`scripts/release_notes.py`), runs every check, builds `cwfis.zip`, and publishes the
  Gitea release with the zip and notes: install steps, then that version's changelog. If anything fails, nothing is
  published. **Actions → Release → Run workflow** with the version does the same, creating the tag.
- **The push mirror** sends the commits and tag to GitHub, at once if "sync when commits are pushed" is on, and at
  least every 8 hours.
- **GitHub's Release workflow** (`.github/workflows/release.yml`) runs on every push from the mirror and publishes
  each version tag that has no GitHub release yet, oldest first: the same checks, then the same files (the builds
  are repeatable, byte for byte), title and notes. The Marketplace picks it up from there.

A change that touches only documentation (the README, `docs/`, this page and the other root `.md` files) isn't a
release: commit it on `main` as `docs: ...` with no version bump and no tag. Add a bullet under `## Unreleased` →
`### Repository` in the changelog only if readers should notice it; the next release takes it in.

**Pinning.** Everything CI uses from outside the repository is pinned, so an upstream change can't slip into a run
that publishes a release: GitHub actions by commit SHA (the tag or branch in a comment), the Gitea image by digest,
ruff by version and hash in `requirements-ci.txt`, and the test requirements exactly. To update one, look up the new
SHA, digest or version, check what changed (and whether it adds telemetry), replace every occurrence (`grep -rn` the
old value), and ship it as a release.

**No telemetry, ever.** Nothing in the integration, the tests or CI may send analytics or usage data. Every workflow
sets `GH_TELEMETRY: "false"` and `DO_NOT_TRACK: "1"` at the top (`tests/test_release.py` checks it); keep them in a
new workflow, and turn off any telemetry a new tool has. Workflows that run on pull requests fetch the code with plain
`git`, because `actions/checkout` sends GitHub a report there that can't be turned off.

**Gitea's runner.** The Gitea workflows use no actions, run their steps with bash, and call the same scripts as
GitHub's. When the runner's jobs can't reach Gitea at its public address, set an Actions variable
`GITEA_INTERNAL_URL` to the address they can reach (`http://gitea-server:3000`). If your Gitea ignores workflow
`permissions:`, set the repository's default Actions token to read-only and add a `RELEASE_TOKEN` secret that can
only create releases.

**Keep every tag on Gitea.** The push mirror makes GitHub's tags match Gitea's, so a tag deleted on Gitea is deleted
on GitHub too, and its GitHub release turns into a draft. Never move or delete a pushed tag; fix forward with a new
release. Don't make tags or releases on GitHub either: GitHub follows Gitea.

**A release doesn't appear on GitHub?** Check that the mirror has synced (Gitea: **Settings → Repository → Mirror
settings → Synchronize now**), then look at GitHub's Release workflow run. When more than three tags arrive in one
push, GitHub starts no tag workflow at all, which is why the workflow also runs on every push to `main` and publishes
every missing release. **Actions → Release → Run workflow** on GitHub retries straight away.

## Reporting bugs

[Open an issue](https://github.com/soullink9/HA-Marketplace-CWFIS/issues/new/choose) with your Home Assistant
version, the integration's version, what you did and what you expected. The log helps (**Settings → System → Logs**,
search for `cwfis`), and so does the diagnostics download, which hides your location.

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).
