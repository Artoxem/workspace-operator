<div align="center">

# Workspace Operator

**Локальный MCP-сервер для Google Workspace — с подтверждениями, предпросмотром и откатом**

Drive · Docs · Sheets · Gmail · Calendar · Tasks · Forms · Apps Script — **38 инструментов**
(21 в MCP-профиле `external` по умолчанию) со стейджингом операций записи и профилями инструментов на стороне сервера.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![PyPI](https://img.shields.io/pypi/v/workspace-operator-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/workspace-operator-mcp/)
[![CI](https://github.com/Artoxem/workspace-operator/actions/workflows/ci.yml/badge.svg)](https://github.com/Artoxem/workspace-operator/actions/workflows/ci.yml)
[![MCP](https://img.shields.io/badge/MCP-2026--07--28-blueviolet?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io)
[![Tools](https://img.shields.io/badge/tools-38-informational)](#каталог-инструментов)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Downloads](https://static.pepy.tech/badge/workspace-operator-mcp)](https://pepy.tech/projects/workspace-operator-mcp)
[![GitHub stars](https://img.shields.io/github/stars/Artoxem/workspace-operator?style=social)](https://github.com/Artoxem/workspace-operator/stargazers)

[English](README.md) · [Русский](README.ru.md)

<!-- mcp-name: io.github.Artoxem/workspace-operator -->

</div>

**Установка:** `pip install workspace-operator-mcp` · **Текущая версия:** 2.11.0 · **Первый вызов через ~20 минут** → [Быстрый старт](#быстрый-старт)

Workspace Operator работает на вашей машине, обращается к Google через ваш собственный OAuth-клиент и даёт ИИ-агенту операции, которые превращают «прочитай мою почту» в «сделай работу и дай мне её откатить»: стейджинг обновлений Apps Script, передача файлов, форматирование таблиц, ответы в тред и работа с вложениями. Ничто здесь не привязано к конкретному аккаунту, таблице или документу: каждый инструмент принимает идентификаторы и диапазоны, а все примеры используют синтетические данные.

![Массовое удаление писем: план перечисляет три письма, а оператор нажимает Deny](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow.gif)

*Удаление писем: агент собирает один массовый запрос на три письма, оператор отклоняет его, и ничего не меняется — письма остаются в ящике.*

![Массовый перенос файлов: в предпросмотре перечислены все файлы и папка назначения, оператор подтверждает](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow2.gif)

*Перенос файлов: в предпросмотре видно, что и куда перемещается, оператор подтверждает, и задача выполняется в фоне.*

**Перейти к:** [Зачем](#зачем-нужен-workspace-operator) · [Что внутри](#что-внутри) · [Быстрый старт](#быстрый-старт) · [Безопасность](#безопасность-и-подтверждения) · [Каталог инструментов](#каталог-инструментов) · [Документация](#документация) · [Ограничения](#ограничения)

## Зачем нужен Workspace Operator

Официальные серверы Google Workspace MCP — правильный выбор по умолчанию, когда нужно «задать вопрос своей почте». Workspace Operator — для **изменения рабочего пространства с возможностью отката**:

- **Локальность по умолчанию** — сервер и OAuth-токен остаются на вашей машине; ничего не проксируется через сторонний эндпоинт.
- **Подтверждение человеком для destructive-вызовов** — одноразовый `approval_id`, привязанный к точным аргументам: в диалоге elicitation клиента, если он его поддерживает, иначе в CLI или на странице в браузере.
- **Массовая работа сначала проверяется** — `bulk_plan` → `bulk_run` → `bulk_undo` покрывает переносы Drive, загрузки, удаления Drive и корзину Gmail; одно подтверждение покрывает весь список.
- **Профили на стороне сервера** — `read-only` (8 инструментов), `external` (21, по умолчанию) и `internal` (38), плюс allow/deny-списки, поэтому агент не видит даже того, что не может вызвать.
- **Остальной Workspace** — стейджинг Apps Script, форматирование таблиц, ответы в тред Gmail, таблицы Docs, события Calendar, Tasks и Forms.

Датированное сравнение с удалённым MCP-сервером Google — в [docs/ru/COMPARISON.md](docs/ru/COMPARISON.md).

## Что внутри

| Группа | Инструментов | Ключевое |
|---|---:|---|
| 🔎 Discovery | 4 | Кросс-поиск, поиск по Drive, дайджест, сравнение таблиц |
| 📦 Массовые операции | 7 | план → подтверждение → запуск → откат для Drive и Gmail |
| 📁 Drive | 3 | чтение, запись, права (перенос и удаление — через bulk) |
| 📊 Sheets | 6 | значения, форматирование, структура, диаграммы, удаление (confirm) |
| 📄 Docs | 3 | чтение, запись, замена/формат (confirm) |
| 📧 Gmail | 4 | чтение, запись, настройки, обратимая корзина через bulk |
| 📅 Calendar | 3 | чтение, запись, удаление |
| ✅ Задачи | 2 | чтение, запись |
| 📝 Формы | 2 | чтение, запись |
| 📮 Postmaster | 1 | домены и статистика доставляемости |
| ⚙️ Apps Script | 3 | чтение, стейджинг операций записи, запуск (admin) |

`drive_search` учитывается один раз, в группе Discovery: строки в сумме дают **38 инструментов**. Каждый инструмент принимает `action`; полный список действий — в [docs/ru/TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md).

## Требования

- **Python 3.10+** или Docker — контейнеру не нужен Python на хосте.
- **Один Google-аккаунт на экземпляр сервера**: один OAuth-токен, режима multi-tenant нет. См. [docs/ru/SECURITY.md](docs/ru/SECURITY.md#модели-развёртывания-и-изоляция).
- **Проект Google Cloud с OAuth-клиентом типа Desktop app.** Достаточно личного аккаунта Gmail; права администратора Workspace для личного использования не нужны.
- Пока OAuth-приложение находится в статусе **Testing**, ваш аккаунт должен быть указан в списке **Test users**; refresh token тогда живёт около 7 дней. [docs/ru/AUTH_SETUP.md](docs/ru/AUTH_SETUP.md) проводит по каждому экрану.

## Быстрый старт

### 1 — Установка

```bash
pip install workspace-operator-mcp
workspace-operator version
```

С [uv](https://docs.astral.sh/uv/): `uvx --from workspace-operator-mcp workspace-operator serve`.
Из исходников те же команды работают как `python -m workspace_operator doctor` после `pip install -e .`.
Docker: `docker pull ghcr.io/artoxem/workspace-operator:latest` → [docs/ru/DOCKER.md](docs/ru/DOCKER.md).

### 2 — Авторизация Google (один раз)

1. Создайте проект или выберите существующий в [Google Cloud Console](https://console.cloud.google.com/), включите API и добавьте scopes ровно как описано в [docs/ru/AUTH_SETUP.md](docs/ru/AUTH_SETUP.md).
2. Создайте **OAuth client ID** типа **Desktop app**, скачайте JSON и сохраните его как `~/.google/oauth.keys.json`.
3. Авторизуйтесь:

```bash
workspace-operator doctor
```

При первом запуске откроется браузер. Войдите, разрешите scopes, и токен сохранится в `~/.google/token.json`.

- **Нет браузера** (сервер, SSH, Docker-хост)? Авторизуйтесь на машине с браузером, скопируйте `token.json` рядом с `oauth.keys.json` на целевую машину и смонтируйте эту папку на запись: сервер обновляет токен на месте.
- **Сменили OAuth-клиент, scopes или обновились на мажорную версию?** Сохраните старый файл как `token.old.json`, удалите `token.json` и снова запустите `doctor`.

### 3 — Подключение клиента

**stdio** — клиент запускает сервер как дочерний процесс (Claude Desktop, Cursor, Windsurf, VS Code, Cline, …):

```json
{
  "mcpServers": {
    "workspace-operator": {
      "command": "workspace-operator",
      "args": ["serve"],
      "env": { "MCP_AUTH_TOKEN": "<long random string>" }
    }
  }
}
```

**HTTP** — сервер или контейнер уже запущен:

```json
{
  "mcpServers": {
    "workspace-operator": {
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer <long random string>" }
    }
  }
}
```

Пути файлов для конкретных клиентов: [docs/ru/IDE_SETUP.md](docs/ru/IDE_SETUP.md). Для Antigravity отдельная инструкция: [antigravity/README.md](antigravity/README.md). Если клиент не может запустить команду, проверьте `workspace-operator version` в той же оболочке, что и клиент: у IDE часто другой `PATH`.

### 4 — Проверка

```bash
workspace-operator doctor --offline   # конфиг, токен и scopes, без сетевых проверок
workspace-operator tools              # инструменты, доступные в текущем профиле
```

`doctor` печатает, какой файл конфигурации был использован, и завершается с кодом 1, если критичная проверка не прошла. **Файл конфигурации не требуется**: пути по умолчанию — `~/.google`, и сервер также ищет `./config.yaml` (`.yml`/`.json`) или `workspace-operator/config.yaml` в каталоге конфигурации ОС. Чтобы переопределить настройку, скопируйте `config.example.yaml` из исходников или укажите `MCP_CONFIG_FILE`/`--config` на свой файл. Держите секреты вне файла, в переменных окружения: см. раздел «Секреты на диске» в [docs/ru/SECURITY.md](docs/ru/SECURITY.md#секреты-на-диске).

## Запуск через HTTP или Docker

```bash
export MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
workspace-operator serve --http --port 8765     # слушает только 127.0.0.1
```

По HTTP каждый запрос требует `Authorization: Bearer <mcp_auth_token>`; сервер отклоняет токены-заглушки и всё короче 24 символов. Привязка к не-loopback адресу требует **одновременно** `--allow-network` и `--insecure`, так как сервер не поддерживает TLS, поэтому выставляйте его наружу только за TLS-прокси. Docker Compose, `docker run` для Linux/macOS и PowerShell, монтирования и порт approval-помощника — в [docs/ru/DOCKER.md](docs/ru/DOCKER.md); модель безопасности транспорта — в [docs/ru/SECURITY.md](docs/ru/SECURITY.md#http-транспорт-v19).

## Профили инструментов

Профиль — серверный allow-list: инструменты вне него не перечисляются и не вызываются. Он дополняет OAuth scopes (что разрешает Google) и права клиента (что агент может делать без спроса).

| Профиль | Инструментов | Для чего |
|---|---:|---|
| `read-only` | 8 | только MCP-safe чтение: разведка, демо, недоверенные агенты |
| `external` | 21 | публичная MCP-поверхность по умолчанию; REST-only tools/actions скрыты; требует `google_backend: mcp` |
| `internal` | 38 | полная legacy-поверхность: Forms, Postmaster, Script, bulk, REST actions |

`external` — профиль по умолчанию для новой установки с `google_backend: mcp`; `read-only` и `external` отказываются запускаться с `rest`. `full` принимается как временный псевдоним для `internal`.

```yaml
tool_profile: "external"
# Необязательно, применяется поверх профиля. Запрет важнее разрешения.
allowed_tools: ["workspace_search", "sheets_read", "read_doc", "gmail_read"]
denied_tools: ["gmail_write", "drive_write"]
```

Переопределения через переменные окружения: `MCP_TOOL_PROFILE`, `MCP_ALLOWED_TOOLS`, `MCP_DENIED_TOOLS`; `workspace-operator serve --profile internal` важнее и файла, и окружения. Выбор профиля и изменение 2.10 → 2.11 описаны в [docs/ru/PROFILES.md](docs/ru/PROFILES.md) и [docs/ru/MIGRATION_2.0.md](docs/ru/MIGRATION_2.0.md).

## Безопасность и подтверждения

| Защита | Что делает |
|---|---|
| Подтверждение человеком | `drive_permissions`, `docs_edit`, `sheets_delete`, `gmail_delete`, `calendar_delete`, `script_run`, `bulk_run` и `bulk_undo` требуют `confirm=true` и подтверждения человеком точного вызова. В результате, который получает агент, нет ни ссылки, ни команды — только одноразовый `approval_id`. |
| Проверяемая массовая работа | Каждое перемещение, загрузка и удаление в Drive, а также корзина Gmail — это список `bulk_plan`, который вы одобряете; `bulk_run` выполняет его как фоновую задачу, а `bulk_undo` отменяет завершённое. |
| Без безвозвратного удаления | Инструменты Drive только перемещают файлы в корзину; `drive_empty_trash` и передача владения не экспортируются. |
| Стейджинг Apps Script | `script_write.prepare` → `script_write.execute`; перед выполнением создаётся бэкап. |
| Публичный шаринг выключен | Публичные ссылки остаются заблокированными, пока не заданы и `allow_public_sharing`, и `allow_public`. |

Поток подтверждения, браузерный помощник и страница проверки: [docs/ru/APPROVALS.md](docs/ru/APPROVALS.md). Очередь локальная — `workspace-operator approvals list`, `approve <id>`, `deny <id>`, `link <id>`, `open <id>` и `watch`. С `MCP_APPROVAL_BROWSER_WAIT=45` на сервере и `approvals watch` вне контейнера destructive-вызов ждёт клика в браузере, а не сразу возвращает `approval_id`.

Операционные переключатели:

| Возможность | Как использовать |
|---|---|
| Dry run | `MCP_DRY_RUN=1` или `dry_run: true` — все инструменты, кроме read-only, возвращают предпросмотр вместо выполнения |
| Аудит-лог | `MCP_AUDIT_LOG=~/.google/audit.jsonl` — одна JSON-строка на вызов с **именами** аргументов, никогда со значениями |
| Ретраи | `MCP_RETRY_ATTEMPTS=3` для транзиентных ошибок Google API (429/5xx), экспоненциальный backoff |
| Scope routing | `MCP_SCOPE_ROUTING=1` (по умолчанию) скрывает инструменты, для которых нет нужного Google OAuth scope |
| Защита загрузки | `MCP_UPLOAD_ROOTS=/a,/b` ограничивает `drive_write(action="upload")`; OAuth-секреты, `.env*`, ключи и `~/.google`/`~/.ssh` отклоняются всегда |
| Жизненный цикл данных | `workspace-operator data purge [--apply]` удаляет просроченные approvals, подготовленные операции, массовые задачи и бэкапы; данные Google не затрагивает |

> ⚠️ Агент может дотянуться до всего, что может ваш OAuth-токен. Для чувствительных аккаунтов используйте read-only scopes и профиль `read-only` — [docs/ru/SECURITY.md](docs/ru/SECURITY.md).

## Каталог инструментов

38 консолидированных инструментов. У каждого инструмента есть `readOnlyHint`/`destructiveHint`; вызывайте инструмент с `action`, например `sheets_write(action="append", ...)`. Полные списки действий, ресурсы и промпты — в [docs/ru/TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md). Также доступны: 3 ресурса, 3 шаблона ресурсов и 7 промптов (`summarize_inbox`, `analyze_spreadsheet`, `plan_week`, `search_drive`, `weekly_review`, `inbox_triage`, `compare_brief`).

| Инструмент | Безопасность | Что делает |
|---|---|---|
| `workspace_search` | read | Поиск по Drive, Gmail и Calendar одним вызовом. |
| `drive_search` | read | Поиск по Drive с полным синтаксисом запросов. |
| `digest` | read | Сводка Gmail, Calendar и Drive за последние N часов. |
| `compare_tables` | read | Сравнение двух диапазонов таблицы по ключевой колонке. |
| `drive_read` | read | Чтение метаданных Drive, прав и экспортированных файлов. |
| `drive_write` | write | Создание, копирование, переименование, загрузка, общий доступ и восстановление файлов Drive. |
| `drive_permissions` | destructive | Удаление доступа к файлу Drive. |
| `read_doc` | read | Чтение содержимого Google-документа. |
| `docs_write` | write | Создание и расширение Google Docs. |
| `docs_edit` | destructive | Замена или форматирование текста в Google Doc с предпросмотром. |
| `sheets_read` | read | Чтение метаданных таблицы, значений и экспорта в CSV. |
| `sheets_write` | write | Создание таблиц и запись значений. |
| `sheets_format` | write | Форматирование диапазонов, границы, условные правила, валидация и защита. |
| `sheets_structure` | write | Вставка, объединение, сортировка и организация диапазонов таблицы. |
| `sheets_delete` | destructive | Удаление строк, колонок или листа. |
| `sheets_data` | write | Диаграммы и сводные таблицы. |
| `gmail_read` | read | Чтение писем, тредов, вложений, меток и фильтров. |
| `gmail_write` | write | Отправка, ответы и черновики писем Gmail. |
| `gmail_settings` | write | Управление метками и фильтрами Gmail. |
| `gmail_delete` | destructive | Удаление черновика. Письма — через bulk. |
| `calendar_read` | read | Чтение событий и календарей. |
| `calendar_write` | write | Создание, обновление, перенос, ответ и раскраска событий. |
| `calendar_delete` | destructive | Удаление события. |
| `tasks_read` | read | Чтение списков задач и самих задач. |
| `tasks_write` | write | Создание и завершение задач. |
| `forms_read` | read | Чтение форм и ответов. |
| `forms_write` | write | Создание форм и добавление вопросов. |
| `postmaster_read` | read | Чтение доменов Postmaster и статистики трафика. |
| `script_read` | read | Чтение содержимого и развёртываний Apps Script. |
| `script_write` | write | Подготовка, выполнение, восстановление и развёртывание изменений Apps Script. |
| `script_run` | destructive | Запуск функции Apps Script API (произвольный код). |
| `bulk_plan` | read | Разворачивает селектор в dry-run-план массовой операции. |
| `bulk_run` | destructive | Выполняет проверенный план массовой операции как фоновую задачу. |
| `bulk_status` | read | Прогресс массовой задачи. |
| `bulk_result` | read | Одна страница результатов массовой задачи. |
| `bulk_list` | read | Список недавних массовых задач. |
| `bulk_cancel` | write | Запрос отмены выполняющейся массовой задачи. |
| `bulk_undo` | destructive | Откат завершённой массовой задачи переименования или перемещения в корзину. |

С `google_backend: mcp` несколько операций не имеют соответствующего Google MCP-инструмента и намеренно недоступны в публичной поверхности: восстановление файла из корзины, удаление или отзыв прав Drive и конвертация загрузки в Google Docs/Sheets. Перенос событий Calendar, удаление черновика Gmail, скачивание вложений Gmail, Forms, Apps Script, Postmaster и bulk доступны только в явном развёртывании `internal`. MCP-загрузки передаются в base64 и ограничены 20 MiB на файл. Подробности: [docs/ru/TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md#пробелы-mcp-бэкенда).

## Ограничения

- **Drive**: удаление означает «переместить в корзину»; инструмента безвозвратного удаления или передачи владения нет.
- **Один аккаунт на сервер**: один OAuth-токен, без мультипользовательской изоляции и квот.
- **Slides и комментарии Drive** удалены в 2.0; см. [docs/ru/MIGRATION_2.0.md](docs/ru/MIGRATION_2.0.md).
- **Docs**: стилизация текста работает по совпавшему тексту; инструмента заполнения по шаблону нет.
- **Sheets**: диаграммы покрывают базовые типы; форматирование, структура, валидация и защита поддержаны.
- **MCP backend**: несколько операций Drive/Gmail/Calendar остаются REST-only (см. примечание к каталогу инструментов выше).
- **Живые вызовы Google не входят в CI**: тесты выполняются на in-memory и замоканных клиентах.

## Статус проекта

Текущий релиз: **2.11.0** (декабрь 2026) — модель трёх профилей (`read-only`/`external`/`internal`) и Google MCP как бэкенд по умолчанию. Примечания к релизам: [GitHub Releases](https://github.com/Artoxem/workspace-operator/releases); компактная история — в [docs/VERSIONS.md](docs/VERSIONS.md). Запланированная работа ведётся в [issue tracker](https://github.com/Artoxem/workspace-operator/issues); breaking changes проходят через миграционную заметку.

## Участие в разработке и тесты

Отчёты об ошибках и pull requests приветствуются: открывайте [issue](https://github.com/Artoxem/workspace-operator/issues), а [CONTRIBUTING.md](CONTRIBUTING.md) описывает настройку разработки, набор тестов и «четыре места, которые должны совпадать» при добавлении инструмента. Архитектура и конвейер `tools/call` описаны в [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); [LEARN.md](LEARN.md) — история о том, как строился этот сервер.

```bash
pip install -e ".[dev]"
python -m pytest                       # полный набор unit- и in-memory MCP-тестов
python -m ruff check workspace_operator tests
python -m mypy
```

CI запускает pytest на Linux и Windows (Python 3.10, 3.12, 3.13), ruff, mypy, bandit и аудит зависимостей `pip-audit`; от него зависят процессы публикации в PyPI и Docker. Таблицы документации и относительные ссылки закреплены тестами, поэтому новый инструмент нужно добавить в [docs/ru/TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md) и в оба README.

## Документация

| Английский | Русский | О чём |
|---|---|---|
| [AUTH_SETUP.md](docs/AUTH_SETUP.md) | [AUTH_SETUP.md](docs/ru/AUTH_SETUP.md) | Пошаговая настройка Google OAuth |
| [DOCKER.md](docs/DOCKER.md) | [DOCKER.md](docs/ru/DOCKER.md) | Compose, `docker run`, монтирования, порты |
| [TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md) | [TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md) | Каждый инструмент, действие, ресурс и промпт |
| [SECURITY.md](docs/SECURITY.md) | [SECURITY.md](docs/ru/SECURITY.md) | Scopes, профили, защита HTTP, секреты |
| [APPROVALS.md](docs/APPROVALS.md) | [APPROVALS.md](docs/ru/APPROVALS.md) | Поток подтверждения человеком и браузерная страница |
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | [TROUBLESHOOTING.md](docs/ru/TROUBLESHOOTING.md) | Симптом → причина → решение, включая Docker |
| [IDE_SETUP.md](docs/IDE_SETUP.md) | [IDE_SETUP.md](docs/ru/IDE_SETUP.md) | Claude Desktop, Cursor, Windsurf, VS Code, Antigravity |
| [PROFILES.md](docs/PROFILES.md) | [PROFILES.md](docs/ru/PROFILES.md) | Выбор read-only/external/internal |
| [COMPARISON.md](docs/COMPARISON.md) | [COMPARISON.md](docs/ru/COMPARISON.md) | Workspace Operator против удалённого MCP-сервера Google |
| [MIGRATION_2.0.md](docs/MIGRATION_2.0.md) | [MIGRATION_2.0.md](docs/ru/MIGRATION_2.0.md) | Соответствие 1.x → 2.x |
| [VERSIONS.md](docs/VERSIONS.md) | — | История версий |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | — | Карта модулей, путь вызова, правила проектирования |
| [LEARN.md](LEARN.md) | — | Как строился этот сервер |
| [CONTRIBUTING.md](CONTRIBUTING.md) | — | Настройка разработки и тесты |

## Лицензия и ответственность

MIT — см. [LICENSE](LICENSE). Workspace Operator — независимый проект, не связанный с Google и не одобренный Google; Google Workspace — торговая марка Google LLC.

Вы отвечаете за то, что агент делает с вашим аккаунтом. Прочитайте [docs/ru/SECURITY.md](docs/ru/SECURITY.md), начните с профиля `read-only` и держите бэкапы включёнными.

---

<div align="center">

Лицензия MIT · на базе [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)

</div>
