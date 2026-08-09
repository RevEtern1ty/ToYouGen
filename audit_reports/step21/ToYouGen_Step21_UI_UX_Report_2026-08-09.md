# ToYouGen — отчёт по UI/UX Step 21

Дата завершения проверки: 10 августа 2026 года

Ветка: `Development-step-21-ux-localization-guided-workflow`

Базовая ревизия: `39f8e2db42d13ad410b121dba8c87340757f3bfb`

Проверенная ревизия продукта: `a8862ca`

Среда: локальный однопользовательский Windows runtime, сервер только на `127.0.0.1`

> Итог: код, автоматические регрессии и фактический браузерный проход при 1280×720 — **PASS**. Полный release sign-off по матрице из шести viewport и keyboard-only маршруту — **MANUAL FOLLOW-UP**: инструмент браузера не поддержал изменение viewport, а программная отправка Tab не дала достоверного результата. На проверенном desktop-маршруте дефектов P0/P1 не обнаружено.

## 1. Что доставлено

Step 21 превратил технический production workspace в понятный двуязычный продукт. Пользователь видит путь из семи этапов — Project, Research, Write, Review, Produce, Render и Deliver — и получает конкретное следующее действие вместо набора внутренних редакторов.

Основные изменения:

- английский и русский интерфейс с сохранением выбора языка;
- автоматические непрозрачные ID проектов и дублирование только по новому заголовку;
- обзор проекта, прогресс, статусы и обучающие empty states;
- Basic/Advanced режимы настроек и prompt-интерфейса;
- Help Center и возобновляемый First Video Guide;
- безопасная очистка только неиспользуемых ревизий;
- понятный Doctor, повторное обнаружение FFmpeg и объяснения приватности;
- открытие только известных папок;
- встроенное воспроизведение финального MP4 и история рендеров;
- локализация production/operator workflow;
- оптимизация чтения большого workspace без ослабления path-containment.

## 2. Архитектура интерфейса

Постоянная оболочка остаётся в `index.html`. `app.js` координирует API, навигацию и действия; `views.js` строит представления; `state.js` хранит состояние; `i18n.js` отвечает за локаль. Help Center, подсказки полей и tutorial вынесены в отдельные реестры.

Разделение ролей сохранено: обычный пользователь работает с этапами производства, расширенные локальные настройки раскрываются по запросу, а backend продолжает принудительно обеспечивать approvals, stale-state, quality gates, безопасные пути, backups и целостность export.

## 3. Локализация EN/RU

Каталоги `en.json` и `ru.json` содержат по **1 489** одинаковых непустых ключей. Английский используется как fallback. Выбор хранится под `toyougen.locale`; даты форматируются активной локалью, а отсутствующий ключ превращается в заметный диагностический маркер.

Автоматический аудит подтвердил parity, разрешение literal-вызовов `t(...)`, сохранение локали и отсутствие недопустимого пользовательского текста в исходниках. Внешняя строка ошибки стороннего provider может остаться на языке provider; UI-действие и recovery copy локализованы.

## 4. Понятность и progressive disclosure

Simple Prompt больше не показывает пользователю сырые шаблоны с `{{ variables }}`. Он объясняет назначение текущего этапа и показывает профиль истории: тон, аудиторию, стиль, требования к фактам и уровень творчества. Полный шаблон, schema, preview и reset доступны только в Advanced.

Basic Settings оставляет язык, стиль, длительность и обычный выбор provider. Advanced раскрывает endpoint, retries, secrets, media tools, storage и лимиты. Центральный реестр подсказок описывает смысл, значение по умолчанию, влияние на приватность и необходимость перезапуска.

Help Center охватывает первый запуск, research, write, approvals, media tools, backups, privacy, cost и troubleshooting. First Video Guide состоит из восьми шагов, сохраняет прогресс под `toyougen.firstVideoGuide.v1`, допускает пропуск и повторный запуск.

## 5. Безопасность данных и история

История показывает понятный номер ревизии, время, источник и статус; сырой ID остаётся в технических деталях. Удаление разрешено только для `SAFE_TO_DELETE`. Preview cleanup сообщает found/protected/unused и оценку места, затем операция требует fingerprint именно этого preview. Backend повторно вычисляет зависимости и прекращает удаление при изменении состояния.

Проекты по умолчанию локальны. Удалённый AI/TTS endpoint требует осознанной конфигурации; secrets не возвращаются в UI. Support bundle исключает secrets, sources, scripts, provider responses и media, а анонимизация путей включена по умолчанию.

## 6. Doctor и финальное видео

Doctor группирует Environment, Storage, AI text, Narration, Video tools и Projects и отличает собственный активный экземпляр ToYouGen от неизвестного конфликта порта. Автоматическое скачивание FFmpeg не выполняется.

Deliver показывает валидированный `final_video.mp4`, встроенный player, имя, длительность, resolution, size и created time. Endpoint отдаёт `video/mp4` и поддерживает HTTP Range 206/416. Сервер открывает только опубликованный media file или известную папку; произвольные пути с frontend не принимаются.

Для реального браузерного воспроизведения использован изолированный CC0 MP4 fixture `flower.mp4`, только чтобы проверить экран Deliver и Range. Это не результат полного production pipeline ToYouGen. Fixture имел SHA-256 `0cd83d944a6ca7822b4a8306cecc60a36e859b041f6702c6a1ad9ead78924451`, длительность 5,055 с и размер 960×540. Загруженная исходная и доступные staging-копии после проверки удалены; защищённый Windows ACL остаток disposable test-project runtime удалить из текущей сессии не позволил. Он не отслеживается Git и не относится к пользовательскому runtime.

Фактическое нажатие «Воспроизвести» перевело media element в `paused: false`, `readyState: 4`, без ошибки, а `currentTime` увеличился. Запрос `Range: bytes=0-99` вернул `206 Partial Content`, `Content-Type: video/mp4`, `Content-Length: 100`, `Accept-Ranges: bytes` и `Content-Range: bytes 0-99/1128375`.

## 7. Дефекты, найденные браузерным проходом

До финальной фиксации браузер выявил шесть несогласованностей; все исправлены и покрыты тестами:

1. отсутствовал перевод `status.healthy`;
2. Simple Prompt показывал технический шаблон и переменные;
3. аудитория при создании проекта ошибочно записывалась как niche;
4. после сохранения Settings эффективная спецификация проекта обновлялась не сразу;
5. Deliver показывал «Не начато» при уже валидированном видео без export package;
6. новый раздел иногда открывался со scroll position предыдущего экрана.

После исправлений чистый runtime подтвердил корректное сохранение аудитории «Новые авторы документальных видео», локализованный Simple Prompt и согласованный статус Deliver «В работе».

## 8. Автоматическая проверка

Финальная команда:

```text
.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp-step21-browser-final
```

Результат:

```text
771 passed, 3 skipped in 57.62s
```

Подтверждены локализация, автоматические и legacy-compatible project IDs, title-only duplication, безопасная очистка, защита secrets, support-bundle redaction, known-root folder opening, media containment/MIME/Range, render history, 100-scene/1 000-revision performance budgets, JavaScript syntax и Python compilation. Paid provider вызовы не выполнялись.

## 9. Фактическая браузерная проверка

Два изолированных runtime работали только на `127.0.0.1`, порты 8873 и 8874: первый содержал подготовленные состояния workflow, второй использовался для clean-project flow. Проверенный viewport инструмента: **1280×720**, DPR 1.

На этом viewport:

- сохранено и визуально проверено 16 screenshot-файлов;
- отсутствуют диагностические маркеры `missing.key`;
- `documentElement.scrollWidth` равен 1280, горизонтального overflow нет;
- видимых элементов, выходящих за границы страницы, не найдено;
- console warnings/errors в обоих runtime отсутствуют;
- 11 видимых primary/stage/help controls имеют высоту не менее 44 px;
- native dialog находится в `:modal`, связывает 7 labels с 10 controls;
- на кнопке закрытия dialog подтверждён видимый focus outline 3 px;
- финальный MP4 реально запускается и читается через Range.

Встроенная опция `fullPage` инструмента искажала страницу до 320-пиксельной мобильной композиции, помещённой на полотно 1280 px. Поэтому финальный набор снят обычным viewport screenshot; отладочные искажённые кадры исключены.

## 10. Набор скриншотов

Скриншоты находятся в `audit_reports/step21/screenshots/final`:

1. `01-empty-projects-ru.png` — пустой список проектов, RU;
2. `02-empty-projects-en.png` — пустой список проектов, EN;
3. `03-new-project-en.png` — создание проекта, EN;
4. `04-new-project-ru.png` — создание проекта, RU;
5. `05-project-overview-ru.png` — обзор чистого проекта и путь 1/7;
6. `06-settings-basic-ru.png` — базовые настройки;
7. `07-settings-advanced-ru.png` — расширенные настройки;
8. `08-help-center-ru.png` — Help Center;
9. `09-first-video-guide-ru.png` — First Video Guide;
10. `10-research-empty-ru.png` — обучающий empty state Research;
11. `11-write-empty-ru.png` — экран Write;
12. `12a-prompt-simple-ru.png` — Simple Prompt без сырых шаблонов;
13. `12-prompt-advanced-ru.png` — Advanced Prompt;
14. `13-history-ru.png` — история ревизий;
15. `14-render-blocked-ru.png` — объяснение заблокированного Render;
16. `15-deliver-video-ru.png` — Deliver с воспроизводимым MP4.

## 11. Responsive и accessibility: граница доказательств

CSS и HTML реализуют stacking, wrapping actions, ограничение ширины чтения, 44×44 primary controls, видимый focus, подписанные dialogs, ARIA labels и текстовое дублирование status. Автоматические тесты покрывают responsive-контракты.

Запланированная матрица: 390×844, 768×1024, 1280×720, 1366×768, 1920×1080 и 2560×1440. Инструмент браузера не предоставляет изменение viewport, поэтому фактически утверждён только 1280×720. Попытки программной отправки Tab не меняли фокус предсказуемо, поэтому полный keyboard-only маршрут также не заявлен как PASS. Для окончательного release sign-off остаётся ручной проход пяти дополнительных viewport и keyboard-only навигации.

## 12. Оставшиеся ограничения

- внешний provider error может содержать английский текст;
- публикация на YouTube остаётся ручной и не входит в Step 21;
- визуальный baseline до Step 21 находится в `audit_reports/quality-build`, но этот аудит фиксирует итоговые состояния, а не pixel-diff;
- проверка не изменяла реальный пользовательский runtime и не отправляла данные внешним provider.
- защищённые ACL остатки disposable test runtime остаются вне коммита и требуют отдельной административной очистки ОС.

## 13. Решение

- Код, API, безопасность данных, локализация и regression suite: **PASS**.
- Фактический desktop browser pass 1280×720: **PASS**.
- Воспроизведение и HTTP Range: **PASS**.
- Полная responsive/accessibility release matrix: **MANUAL FOLLOW-UP**.

Рекомендация: Step 21 готов к review как локальная ветка. Перед release/merge ответственный человек должен просмотреть пять неподдержанных viewport и выполнить keyboard-only маршрут. Push, merge и tag в рамках работы не выполнялись.
