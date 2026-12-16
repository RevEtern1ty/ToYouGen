# Localization

## Supported locales

The product interface supports English (`en`) and Russian (`ru`). English is the
fallback locale. The selected locale is saved in browser local storage under
`toyougen.locale` and is applied without restarting the server.

Locale catalogs live in:

- `ui/frontend/i18n/en.json`
- `ui/frontend/i18n/ru.json`

Both catalogs must contain the same non-empty keys. Step 21 ships 1,483 keys per
locale.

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

Permanent repository prose, code, tests, comments, identifiers, and commit
messages remain English. Russian product copy is intentionally limited to the RU
catalog. Russian owner-facing audit reports are separately allowlisted.

The language scanner validates text files and allows non-English text only in
explicit localization or report resources. Python source remains ASCII-only.

## Verification

The required checks are:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_ui_localization.py tests\test_repository_language_policy.py
.\.venv\Scripts\python.exe scripts\check_repository_language.py
node --check ui\frontend\i18n.js
```

In a manual pass, switch repeatedly between English and Russian and check for
missing-key markers, clipped buttons, untranslated status values, and stale text
inside open dialogs.
