<p align="center">
  <a href="https://nit.school">
    <img src="docs/assets/nit-logo.svg" alt="НІТ — Навчання і Технології" width="176" height="120">
  </a>
</p>

# NIT TUI

**Your school diary, in the terminal.**

[![Tests](https://github.com/deltaaa00/nit-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/deltaaa00/nit-cli/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![UI](https://img.shields.io/badge/UI-Textual-343434)](https://textual.textualize.io/)

An English-language terminal app for the student-facing NIT school diary, built
with [Textual](https://textual.textualize.io/) and
[nit-tools](https://github.com/deltaaa00/NIT-Tools) 0.3.x. Browse a week of lessons,
check marks and homework, find class contacts, and export Excel reports without
leaving the keyboard.

This is an independent, unofficial project. It is not affiliated with NIT or the
operators of nit.school.

## Install

Requires **Python 3.11+** and a terminal with Unicode and color support.

### From source

```sh
git clone https://github.com/deltaaa00/nit-cli.git
cd nit-cli
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m playwright install chromium
nit-tui
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in
PowerShell instead of `source .venv/bin/activate`.

### From PyPI

After the first app release has been published:

```sh
python -m pip install nit-tui
python -m playwright install chromium
nit-tui
```

Chromium is required for real sign-in. Demo mode needs no NIT account or browser
installation.

## Sign in

Normal startup always uses the **real-account mode**. Enter your NIT email and
password in **Login**, then select **Sign in**. Authentication runs headlessly;
a progress panel shows the current application stage and elapsed time. If the
school requires an interaction the headless flow cannot complete, the app shows
a sign-in error.

Leave **Remember encrypted credentials and sign in on restart** enabled to
restore your session automatically on later launches. Remembering credentials
requires an unlocked, supported OS credential vault. There is no plaintext
password fallback.

```sh
nit-tui          # Real account; restore a remembered login
nit-tui --login  # Open Login without automatically connecting
nit-tui --demo   # Synthetic data; no saved credentials or NIT API access
```

`python -m nit_tui` accepts the same options. Login failures stay in real mode;
they do not silently substitute demo data.

## Explore

| Section | What you can do |
| --- | --- |
| **Diary** | Pick a day in a Monday–Sunday week. Read lesson topics, homework, marks, attachment names, and submission status. Open a lesson for full details. |
| **Grades** | Browse a subject-by-date journal with a frozen subject column. Multiple marks stay in one cell; each subject has an unweighted average. |
| **Homework** | Browse assignments, including those with attachments but no homework text. |
| **Schedule** | View dated lessons and topics. |
| **My Class / Teachers** | Select a person to see available email, phone, address, school, and class or subjects. A click or Enter loads additional profile contacts when NIT permits it. |
| **Reports** | Export Excel reports for an inclusive period using Detailed, Summary, or Combo layouts and Simple or Styled formatting. |
| **Login** | Connect, load or forget remembered credentials, or explicitly switch to demo mode. |

Diary marks have individual colored badges: **10–12 blue**, **7–9 purple**,
**4–6 yellow**, and **1–3 red**. Non-numeric marks remain neutral. Missing contact
fields display `Not provided`. Teacher subjects returned by NIT may be
school-wide rather than specific to your class.

Reports default to September 1 of the current academic year through today.
The app displays the saved file's path; demo report filenames start with
`demo_`. Grade averages are descriptive, not official semester grades.

## Keyboard

| Key | Action |
| --- | --- |
| Arrow keys | Navigate rows and cells; left/right changes the selected day when Diary is focused |
| `Tab` / `Shift+Tab` | Move focus |
| `Enter` | Select a person or open a focused lesson |
| `/` | Search the current section |
| `Esc` | Clear search or close lesson details |
| `r` | Refresh the current data |
| `e` | Open Reports |
| `1` / `2` / `3` | Open Diary / Grades / Homework |
| `Ctrl+P` | Open the command palette |
| `q` | Quit |

Text inputs keep normal typing behavior. Use the date field and **Today** to
jump to a day, or the header arrows to move by week in Diary and by month in
the other dated views. Report and journal date ranges are independent.

## Cache and local data

The diary sections share a per-date cache; class lists and profiles are cached
separately. Successful results are reused for up to 24 hours within a session,
including empty days. Concurrent requests share work, and errors are not cached.
Every successful sign-in clears the current account's diary disk cache before
loading fresh data. Press `r` to refresh explicitly. **Last updated** in the
bottom bar changes after a successful data load, not a cache-only view switch.

Source/editable installs keep data in the repository root. An installed wheel
uses the OS application-data directory reported by
`platformdirs.user_data_path("nit-tui", appauthor=False)`. Set `NIT_TUI_HOME` to
choose an explicit data directory, for example:

```sh
NIT_TUI_HOME="$HOME/.nit-tui" nit-tui
```

The selected data directory contains:

| Path | Contents |
| --- | --- |
| `.sessions/credentials.enc` | Encrypted email and password, if remembering is enabled |
| `.sessions/preferences.json` | Automatic sign-in preference, without credentials |
| `.nit-auth.json` | NIT access token and session metadata in the library's native JSON format |
| `.nit-cache/` | Identity-scoped diary cache |
| `reports/` | Generated Excel files |

Email and password use authenticated Fernet encryption. The random encryption
key stays in the OS secure vault under the service name `nit-tui`: macOS
Keychain, Windows Credential Locker, or Linux Secret Service. **The NIT session
file and diary cache are not encrypted by this app.** Session files use
owner-only permissions where supported. The app does not log credentials or
raw API errors.

**Forget saved credentials** removes the encrypted credentials and their key,
and disables automatic sign-in. It does not remove the NIT session, cache, or
reports. **Use demo** also disables automatic sign-in. To remove local account
data, quit the app and delete the files and directories listed above. Losing
the vault key requires signing in again. These paths are excluded from Git.

## Development

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
python -m build
python -m twine check dist/*
```

Tests use synthetic data and mocked networking, including headless TUI
navigation, credential encryption, cache behavior, contact selection, and all
six Excel report type/style combinations. They do not require a NIT account or
a downloaded Chromium browser.

The app uses the library's threaded `AsyncNITClient`, so network requests and
exports do not block the interface. Closing may wait for an HTTP request or
browser login already in progress. Automatic change polling and attachment
downloads are not implemented.

## Releases

GitHub Actions runs tests on Python 3.12 on every push and pull request using
the declared package dependencies. Release tests also run on Python 3.12.
The package requires Python 3.11+, but CI currently tests only Python 3.12. Publishing a GitHub Release triggers
the PyPI workflow, which checks the release version, runs tests, builds the
distributions, and publishes through PyPI Trusted Publishing.

Before the first publication:

1. Create the GitHub environment **`pypi`** in this repository.
2. Register a [PyPI Trusted Publisher](https://docs.pypi.org/trusted-publishers/)
   for project **`nit-tui`**, owner **`deltaaa00`**, repository **`nit-cli`**,
   workflow **`publish.yml`**, and environment **`pypi`**. For a new PyPI project,
   create a pending publisher from your account's publishing settings.
3. Update `version` in `pyproject.toml`, commit and push the change, then publish
   a GitHub Release whose tag matches that version, such as **`v0.1.0`**.

No PyPI API token is stored in the repository. A published version cannot be
replaced; use a new version and matching release tag for each publication.

## License

[Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
NIT names and marks belong to their respective owners.
