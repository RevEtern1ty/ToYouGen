# Журнал изменений

Все значимые изменения ToYouGen документируются в этом файле. Версии следуют
Semantic Versioning; формат основан на Keep a Changelog.

## [1.0.0-rc.1] — 2026-08-01

### Добавлено

- Полный локальный browser workspace: проекты, версии текста, quality, audio,
  visuals, FFmpeg render, export, backup и recovery.
- Релизная модель source-checkout bootstrap для Windows с командами
  `install.ps1`, `update.ps1`, `start.ps1`, `stop.ps1`, `doctor.ps1`,
  `backup.ps1`, `restore.ps1` и `uninstall.ps1`.
- Управляемый runtime root `%LOCALAPPDATA%\ToYouGen` с физическим разделением
  конфигурации, секретов, проектов, выходов, экспортов, кэша, логов и backups.
- Версия приложения и схема данных, идемпотентная миграция и отказ открывать
  данные, записанные более новым релизом.
- Ротационные app logs, отдельные job logs, редактирование секретов, просмотр
  последних логов в Doctor и локальный support bundle.
- Детерминированный release ZIP с per-file manifest и SHA-256.

### Безопасность

- Browser API ограничен loopback и same-origin, проверяет Host/Origin и строгие
  JSON-контракты, выставляет CSP и защитные заголовки.
- Backup/restore потоково проверяет размеры, checksum, traversal, symlink,
  junction, reparse points и лимиты распаковки.
- Запуск/остановка проверяют health и не завершают неподтверждённый чужой PID.
- Update не перезаписывает dirty tracked checkout и делает backup до изменений.

### Проверено

- Полный unit/integration/E2E набор, mock production flow и реальный локальный
  FFmpeg render/export.
- Установка, запуск, Doctor, backup/restore, симуляция update и uninstall с
  сохранением данных на Windows-пути с пробелами.
