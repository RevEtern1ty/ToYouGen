# Отчёт шага 19: локальный Windows release candidate

Дата проверки: 2026-08-01
Ветка: `Development-step-19-release`
Версия: `1.0.0-rc.1`
Схема данных: `1`

## Итог

Сформирован диагностируемый локальный release candidate в модели
`source-checkout-bootstrap`. Приложение запускается обычными PowerShell-
командами, хранит пользовательские данные вне исходников, сохраняет их при
update/uninstall, проверяет совместимость схемы, ведёт редактированные
ротационные логи и собирается в детерминированный ZIP.

Функциональные, security, mock, browser и реальные FFmpeg gates прошли. Один
внешний gate остаётся неполным: sandbox заблокировал загрузку зафиксированных
PyPI-пакетов для совершенно нового `.venv`; повторный сетевой запуск не был
разрешён средой. Установщик корректно завершился с ненулевым кодом и указал
`logs\install.log`. Установка с уже подготовленным окружением и чистым внешним
data root прошла.

## Решение по форме поставки

| Вариант | Решение | Причина |
|---|---|---|
| Source checkout + bootstrap | выбран | прозрачен для диагностики Python, FFmpeg и provider adapters; простое обновление и rollback commit |
| Portable folder | отложен | потребовал бы отдельно поставлять Python/FFmpeg и управлять их лицензиями/обновлениями |
| PyInstaller | отклонён для RC | ухудшает диагностику динамических зависимостей и не решает FFmpeg сам по себе |
| Docker | отклонён для локального Windows RC | добавляет системную зависимость и усложняет доступ к медиа/data root |

## Реализованный runtime layout

По умолчанию runtime находится в `%LOCALAPPDATA%\ToYouGen`. Переменная
`TOYOUGEN_RUNTIME_ROOT` задаётся только дочернему процессу launcher и не
сохраняется глобально.

| Категория | Путь внутри data root |
|---|---|
| настройки | `config\settings.json` |
| секреты | `secrets\secrets.json` |
| проекты/registry | `projects\`, `projects\topics.yaml` |
| результаты/jobs | `outputs\` |
| экспорты | `exports\` |
| кэш | `cache\` |
| логи/support | `logs\` |
| backups | `backups\` |
| PID/schema/install metadata | `runtime\` |

Без `TOYOUGEN_RUNTIME_ROOT` сохранён прежний dev layout. Явный
`-DevelopmentMode` разрешает только тестовый overlap с checkout; обычные
release-команды его запрещают.

## Публичные команды

- `install.ps1`: проверка пути, точный lock, первый runtime, выбор legacy
  copy/skip, миграция и Doctor;
- `update.ps1`: backup, safe stop, clean `git pull --ff-only`, зависимости,
  миграция, Doctor, restart и commit rollback при возможности;
- `start.ps1`: loopback, проверка порта/PID/health, скрытый сервер;
- `stop.ps1`: graceful shutdown и защита от завершения неподтверждённого PID;
- `doctor.ps1`: version/schema/dependency/provider/storage диагностика и
  `-ExportSupport`;
- `backup.ps1` и `restore.ps1`: checksum-verified `.tygbackup` без overwrite;
- `uninstall.ps1`: данные сохраняются по умолчанию; удаление требует отдельных
  флагов и точного подтверждения пути;
- `build_release.ps1`: clean-worktree deterministic ZIP и `.sha256`.

## Версия и совместимость

- `core/version.py` и `release.json` задают `1.0.0-rc.1` и schema 1.
- `runtime\schema.json` фиксирует установленную схему и версию мигратора.
- Новый проект получает `schema_version: 1`.
- Legacy metadata без версии мигрируется один раз; повторный запуск не меняет
  проект.
- Runtime или проект со schema выше поддерживаемой блокирует Doctor/start до
  записи новых данных.
- Версия показывается в topbar и `/api/operator/health`.

## Логи и диагностика

- `logs\app.log`: `RotatingFileHandler`, 5 MiB, пять ротаций;
- `outputs\.jobs\logs`: отдельные job logs;
- app/job записи редактируют API key, token, secret и Bearer до сохранения;
- UI Doctor показывает ограниченные хвосты последних логов;
- support ZIP содержит только редактированные хвосты и release manifest, без
  settings, secrets, проектов и медиа;
- server/install/update журналы находятся в data root, а не в checkout.

## Release gates

### Автоматические

| Gate | Результат |
|---|---|
| полный pytest suite | PASS — `563 passed, 5 skipped in 38.94s` |
| compileall | PASS для `core`, `ui`, `cli`, `exceptions`; отсутствующий legacy `utils` выдал только диагностическое сообщение |
| JavaScript syntax | PASS для всех файлов `ui/frontend/*.js` |
| PowerShell AST parse | PASS для 8 lifecycle scripts, common helper и package builder |
| release/runtime/operator/browser target | PASS — `36 passed` |
| package/runtime/docs target | PASS — `11 passed` |
| mock + loopback real-provider + full browser workflow | PASS — `5 passed in 8.02s` |
| реальный FFmpeg/ffprobe integration | PASS — `2 passed in 2.60s` |

Пять пропусков полного suite относятся к opt-in внешним/live средам; реальный
FFmpeg набор затем был запущен явно и прошёл. Платные API не вызывались.

### Не-dev lifecycle на пути с пробелами

Проверочный data root находился вне checkout. Результаты:

1. install/migrate/Doctor — PASS;
2. start → versioned health → settings → project create → stop — PASS;
3. полный mock text pipeline — PASS, `8/8` шагов;
4. project backup — PASS, `44` файла, `checksum_verified: true`;
5. restore под новым ID без overwrite — PASS;
6. update simulation с обязательным pre-backup и Doctor — PASS,
   итоговый Doctor `READY`;
7. uninstall по умолчанию — PASS, проект после команды сохранён.

### Release package

Сборка выполнена дважды из commit
`67effec4b5871eb030fe05ff3a0d3a90a2fb8fdb`; байты и checksum совпали.

```text
dist\ToYouGen-1.0.0-rc.1-windows-source.zip
size: 1,528,822 bytes
files: 414 (включая release-manifest.json)
sha256: 64a69eae96f808cdfabc03e529ce81eacbebb249434981f7815f7ee6db1b295a
```

Manifest содержит точный source revision и SHA-256 каждого tracked-файла.
Архив не содержит `data`, `output`, `secrets`, `.venv` или Git metadata.

### Fresh package bootstrap

ZIP распакован в новый внешний каталог, `install.ps1` создал новый `.venv` и
перешёл к установке точного `requirements-lock.txt`. PyPI fetch был заблокирован
сетевой политикой sandbox (`WinError 10013`), а запрос расширения доступа среда
не разрешила. Поэтому именно online dependency acquisition отмечен
`ENVIRONMENT_BLOCKED`; его нельзя считать PASS. Failure path и exit code
сработали корректно.

## Документация

- `docs/RELEASE_INSTALLATION.md`;
- `docs/RELEASE_UPDATE.md`;
- `docs/RELEASE_BACKUP.md`;
- `docs/RELEASE_TROUBLESHOOTING.md`;
- `CHANGELOG.md`.

## Остаточные риски

- Первый clean install требует доступа к PyPI или доверенному зеркалу; offline
  wheelhouse пока не поставляется.
- FFmpeg не входит в source ZIP и должен быть установлен/указан оператором.
- Live paid text/TTS providers не запускались; проверены их конфигурационные и
  loopback/local contracts без платных запросов.
- Релиз локальный и loopback-only; remote/multi-user deployment намеренно не
  поддерживается.
- Автоматический source rollback переводит checkout в detached state и требует
  ручного возврата на релизную ветку после диагностики.

## Коммиты шага 19

- `8508549 feat(release): separate managed runtime data`
- `5622728 feat(release): add safe Windows lifecycle scripts`
- `6598021 feat(ops): add redacted rotating support logs`
- `f2415b1 build(release): add reproducible source package`
- `4bdd987 docs(release): add Windows operator handoff`
- `67effec build(release): record packaged source revision`

## Вывод

Release candidate готов к финальному read-only аудиту шага 20. Для полного
безусловного Windows release verdict остаётся повторить чистую установку ZIP в
среде, где разрешено скачать точные зависимости (либо добавить проверяемый
offline wheelhouse), и не выполнять при этом платные provider calls.
