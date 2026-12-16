# Localization

## Supported locales

The interface supports English (`en`) and Russian (`ru`). A saved choice in
`toyougen.locale` takes precedence. On a first visit, browsers whose language
starts with `ru` open the Russian interface. Other browsers open in English.
Switching languages takes effect without restarting the server.

The two catalogs use the same keys and require a nonempty value for each one.

- `ui/frontend/i18n/en.json`
- `ui/frontend/i18n/ru.json`

## Runtime behavior

`initI18n()` loads English and Russian once at application startup. `setLocale()`
normalizes and persists the selection. `t()` reads the selected value, falls
back to English, interpolates named parameters, and renders a visible bracketed
marker when a key does not exist in either catalog.

Dates use `Intl.DateTimeFormat` with the active locale. Status values are mapped
to human language before display. Normal UI code must not display raw enum names
or use provider errors as button labels.

## Adding copy

1. Add the same key to both JSON catalogs.
2. Use `t("namespace.key")` in JavaScript.
3. Use named placeholders such as `{count}` for dynamic values.
4. Keep identifiers, filenames, MIME types, and API fields outside translation.
5. Run the localization and repository-language tests.

Do not duplicate translated prose in JavaScript or HTML. Static shell labels may
use `data-i18n` attributes; generated views call `t()`.

## Repository language policy

Write documentation, comments, docstrings, identifiers, test descriptions and
commit messages in English. Keep translated interface copy in the appropriate
catalog. The only exception in the repository language allowlist is
`ui/frontend/i18n/ru.json`. Audit reports follow the same rule as other documents.

The scanner flags non-Latin letters, including lookalikes in otherwise Latin
words. It checks tracked text files and file names. Reviewers still need to
check meaning, grammar and examples. Multilingual analysis rules and test
fixtures use Unicode escapes for the languages they exercise.

Pull requests and pushes with an existing base also check each new commit
message and intermediate version of a changed file. This catches a note even
when a later commit removes it. To run that check locally on a feature branch,
use `python scripts/check_repository_language.py --since-commit origin/main`.

## Verification

Run these checks in a Windows checkout with the dependencies installed.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_ui_localization.py tests\test_repository_language_policy.py
.\.venv\Scripts\python.exe scripts\check_repository_language.py
node --check ui\frontend\i18n.js
```

In a manual pass, switch repeatedly between English and Russian and check for
missing-key markers, clipped buttons, untranslated status values, and stale text
inside open dialogs.
