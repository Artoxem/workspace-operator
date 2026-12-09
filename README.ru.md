<div align="center">

# Workspace Operator

**Глубокая автоматизация Google Workspace через Model Context Protocol**

Drive · Docs · Sheets · Gmail · Calendar · Tasks · Forms · Apps Script — один
локальный MCP-сервер с **38 консолидированными инструментами** (21 в профиле `external` по
умолчанию), многошаговыми записями и профилями на стороне сервера.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-2026--07--28-blueviolet?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io)
[![Tools](https://img.shields.io/badge/tools-38-informational)](#каталог-инструментов)
[![PyPI](https://img.shields.io/badge/PyPI-workspace--operator--mcp-3775A9?logo=pypi&logoColor=white)](https://pypi.org/project/workspace-operator-mcp/)
[![Antigravity](https://img.shields.io/badge/Antigravity-ready-4285F4?logo=google&logoColor=white)](antigravity/README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[English](README.md) · [Русский](README.ru.md)

</div>

---

![Workspace Operator — MCP-сервер для Google Workspace](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/workspace-operator-banner.jpg)

Workspace Operator работает на вашей машине,
обращается к Google через ваш собственный OAuth-клиент и даёт ИИ-агенту операции,
которые превращают «прочитай мою почту» в «сделай работу, и чтобы можно было откатить»:
стейджинг Apps Script, передача файлов, форматирование таблиц, ответы в тред и
работа с вложениями.

**38 инструментов · 3 ресурса · 3 шаблона ресурсов · 7 промптов**, у каждого инструмента
аннотации `readOnlyHint` / `destructiveHint`.

Ничто здесь не привязано к конкретному аккаунту, таблице или документу: каждый
инструмент принимает идентификаторы и диапазоны, а примеры используют синтетические данные.

![Удаление писем: план показывает три письма, оператор нажимает Deny](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow.gif)

*Удаление писем: агент собирает один запрос на три письма, оператор отклоняет его — ничего не меняется, письма остаются в ящике.*

![Перенос файлов: в предпросмотре видны все файлы и папка назначения, оператор подтверждает](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow2.gif)

*Перенос файлов: в предпросмотре видно, что и куда перемещается, оператор нажимает Approve, и задача выполняется.*

**Перейти к:** [Быстрый старт](#быстрый-старт) · [Профили](#профили-инструментов) · [Эксплуатация](#эксплуатация) · [Подтверждение в браузере](#подтверждение-в-браузере) · [Каталог](#каталог-инструментов) · [Безопасность](#безопасность-по-умолчанию) · [Ограничения](#ограничения)

## Сравнение

| | Google Workspace MCP (remote) | **Workspace Operator** |
|---|---|---|
| Транспорт | Streamable HTTP, хостинг Google | **stdio + Streamable HTTP, локально или Docker** |
| Доступность | Developer Preview | **публично, MIT** |
| Путь данных | эндпоинт MCP Google | **ваша машина, ваш OAuth-клиент** |
| Apps Script | — | **создание · чтение · стейджинг · запуск · отмена · откат · вызов функции** |
| Локальные файлы | — | **загрузка, экспорт в pdf/docx/xlsx/csv** |
| Форматирование Sheets | — | **жирный, цвета, форматы чисел, ширины, закрепление** |
| Треды Gmail | отдельные письма | **треды, вложения, ответы в тред** |
| Профили инструментов на сервере | IAM / allow-list админа | **read-only / external / internal + allow-deny** |

Официальные серверы — правильный выбор для «спроси у почты».
Workspace Operator — для «измени рабочее пространство так, чтобы можно было откатить».

## Что внутри

| Группа | Инструментов | Ключевое |
|---|---:|---|
| 🔎 Discovery | 4 | Кросс-поиск, поиск по Drive, дайджест, сравнение таблиц |
| 📦 Массовые операции | 7 | план → подтверждение → запуск → откат для Drive, Gmail, Docs и Sheets |
| 📁 Drive | 4 | поиск, чтение, запись, обратимая корзина, права |
| 📊 Sheets | 6 | значения, форматирование, структура, данные, удаление (confirm) |
| 📄 Docs | 3 | чтение, запись, замена/формат (confirm) |
| 📧 Gmail | 4 | чтение, запись, настройки, обратимая корзина |
| 📅 Calendar | 3 | чтение, запись, удаление |
| ✅ Задачи | 2 | чтение, запись |
| 📝 Формы | 2 | чтение, запись |
| 📮 Postmaster | 1 | домены и статистика доставляемости |
| ⚙️ Apps Script | 3 | чтение, стейджинг, запуск (admin) |

Плюс 3 ресурса, 3 шаблона ресурсов и 7 промптов — см. [каталог](#каталог-инструментов).

## Кому подходит

Workspace Operator — **однопользовательский сервер**: один процесс, один
Google-аккаунт, один профиль инструментов. «Несколько клиентов» не значит
«несколько пользователей».

| Что у вас | Подходит? | Что происходит |
|---|---|---|
| Один человек и несколько MCP-клиентов | **Да** | У каждого клиента может быть свой bearer-токен (`http_tokens`); аккаунт, профиль и данные общие |
| Небольшая команда на одном Google-аккаунте | **Работает, но без изоляции** | Все видят один Drive/Gmail; массовые задачи и аудит общие; для недоверенных людей ставьте профиль `read-only` |
| Несколько Google-аккаунтов | **Один экземпляр на аккаунт** | Отдельные конфиг, OAuth-токен, каталог данных и порт/контейнер на человека |
| Публичный сервис или multi-tenant SaaS | **Нет** | Нет аутентификации пользователей, квот, владельцев задач и разделения данных |

Bearer-токен лишь идентифицирует клиента в аудит-логе; отдельного пользователя
он не создаёт. Любой, у кого есть валидный токен, может вызвать любой
доступный инструмент и отменить любую массовую задачу этого экземпляра. Перед
тем как делить экземпляр с другими людьми, прочитайте
[SECURITY.md](docs/ru/SECURITY.md#модели-развёртывания-и-изоляция).

## Быстрый старт

### 0 — Выберите способ запуска

| Что нужно | Что использовать | Что это значит |
|---|---|---|
| Один настольный клиент (Claude Desktop, Cursor, DSH, Windsurf, Cline) | **stdio** | Клиент сам запускает сервер дочерним процессом. Нет порта и bearer-заголовка; сервер живёт, пока живёт клиент. |
| Один сервер для нескольких клиентов и агентов | **Docker / HTTP** | Постоянный контейнер на `127.0.0.1:8765`. Каждый клиент подключается по URL с bearer-токеном. |
| Хотите менять код | **исходники** | То же stdio, но установка из `requirements.txt`. |

В обоих случаях **один раз нужен Google OAuth**. Для HTTP дополнительно нужен
локальный `MCP_AUTH_TOKEN` — это не Google-учётка и не токен Google.

### 1 — Установка

**stdio (для одного настольного клиента)**

```bash
pip install workspace-operator-mcp
workspace-operator version
```

**Docker / HTTP (для нескольких клиентов)**

```bash
docker pull ghcr.io/artoxem/workspace-operator:latest
```

**Из исходников (разработка)**

```bash
git clone https://github.com/Artoxem/workspace-operator.git
cd workspace-operator
python -m venv .venv && .venv\Scripts\activate    # Windows
pip install -r requirements.txt
```

Нужен Python 3.10+. Пакет ставит команду `workspace-operator`; форма
`python -m workspace_operator` тоже работает из исходников.

### 2 — Google OAuth (один раз)

1. Создайте проект в [Google Cloud Console](https://console.cloud.google.com/).
2. Включите **MCP API**: Gmail, Drive, Docs, Sheets, Slides, Calendar и Tasks
   (именно `*mcp.googleapis.com`; для Tasks нужен **Tasks MCP API**).
   Для Forms, Apps Script, Postmaster и старого REST-режима включите
   соответствующие обычные API.
3. Откройте **Google Auth Platform**:
   - **Internal** — если это организация Google Workspace и только её
     пользователи; тест-юзер не нужен;
   - **External** — для обычного Gmail. Если приложение в **Testing**,
     добавьте свой аккаунт в **Test users**; refresh token в Testing живёт
     около 7 дней.
4. В **Data access** добавьте scopes из `config.yaml` вручную. Полный список
   из 14 scopes — в [AUTH_SETUP](docs/ru/AUTH_SETUP.md#шаг-5--data-access-добавьте-scopes).
5. Создайте **OAuth client ID** типа **Desktop app** и обязательно поставьте
   галочку **Use this client for an AI-powered agent**. Скачайте JSON и
   сохраните как `oauth.keys.json` в `~/.google/`.
6. Авторизуйтесь один раз:

```bash
workspace-operator doctor
```

При первом запуске откроется браузер. Войдите, разрешите доступы — токен
сохранится в `~/.google/token.json`.

**Нет браузера (сервер, SSH, Docker-хост)?** Авторизуйтесь на машине с
браузером, скопируйте `token.json` рядом с `oauth.keys.json` на целевую машину
и смонтируйте каталог в контейнер **на запись**. Сервер обновляет токен на
месте, поэтому read-only монтирование сломает обновление.

**Поменялись OAuth-клиент, scopes или обновились на мажорную версию?**
Сохраните старый `token.json` как `token.old.json`, удалите/переименуйте
`token.json` и снова запустите `workspace-operator doctor`.

> Пошагово, с экранами Google Cloud, условиями тест-юзера и troubleshooting:
> [docs/ru/AUTH_SETUP.md](docs/ru/AUTH_SETUP.md) · [docs/AUTH_SETUP.md](docs/AUTH_SETUP.md)

### 3 — Конфигурация

```bash
cp config.example.yaml config.yaml
```

```yaml
client_secrets_file: "/home/you/.google/oauth.keys.json"
token_file: "/home/you/.google/token.json"
backup_dir: "/home/you/.google/backups"
# mcp_auth_token: лучше переменная окружения MCP_AUTH_TOKEN (см. ниже)
tool_profile: "external"        # read-only | external | internal
google_backend: "mcp"           # mcp для external/read-only; rest только для internal
```

Сервер сам ищет файл конфигурации: `./config.yaml` (или `.yml` / `.json`), затем
`workspace-operator/config.yaml` в каталоге конфигурации ОС
(`%APPDATA%\workspace-operator\config.yaml` в Windows,
`~/.config/workspace-operator/config.yaml` в Linux, `Application Support` в macOS).
`MCP_CONFIG_FILE` или `--config PATH` перекрывают поиск, и указанный там файл
обязан существовать — иначе сервер завершается с понятной ошибкой, а не переходит
на умолчания. `workspace-operator doctor` печатает, какой файл использован.

В Windows используйте прямые слэши (`C:/Users/you/.google/oauth.keys.json`) или
двойные обратные в YAML. Любой ключ можно переопределить переменной окружения —
см. [docs/ru/SECURITY.md](docs/ru/SECURITY.md).

Два разных секрета, не перепутайте:

| Секрет | Что это | Кто создаёт |
|---|---|---|
| `token.json` | Google OAuth токен — подтверждение, что Google выдал доступы | Google после нажатия **Allow** в браузере |
| `mcp_auth_token` | Локальная bearer-строка — ключ активации сервера и заголовок `Authorization` для HTTP | Вы, любая случайная строка |

По stdio `mcp_auth_token` — лишь ключ активации. По HTTP это настоящий bearer на
каждый запрос, поэтому он должен быть случайным: сервер не запустится с заглушкой
вроде `change_me` или токеном короче 24 символов.

**Не храните секреты в `config.yaml`.** Задайте `MCP_AUTH_TOKEN` переменной окружения
(генерация: `python -c "import secrets; print(secrets.token_urlsafe(32))"`);
`workspace-operator doctor` предупредит, если токен лежит в конфиге, если секретные
файлы доступны другим пользователям и если рядом с токеном остались старые учётные
данные (`token.json.bak-*`, `service-account.json`). `token.json` пишется атомарно с
правами только для владельца. Если секрет мог утечь, действуйте по
[docs/ru/SECURITY.md](docs/ru/SECURITY.md#секреты-на-диске).

### 4 — Подключение клиента

**stdio-клиент** — клиент сам запускает установленную команду:

```json
{
  "mcpServers": {
    "workspace-operator": {
      "command": "workspace-operator",
      "args": ["serve"],
      "env": {
        "MCP_CONFIG_FILE": "C:/Users/you/.google/config.yaml",
        "MCP_AUTH_TOKEN": "<вставьте длинную случайную строку>"
      }
    }
  }
}
```

**HTTP-клиент** — контейнер или `workspace-operator serve --http` уже запущены:

```json
{
  "mcpServers": {
    "workspace-operator": {
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer длинная-случайная-строка" }
    }
  }
}
```

Пути для конкретных клиентов: [docs/ru/IDE_SETUP.md](docs/ru/IDE_SETUP.md) ·
[docs/IDE_SETUP.md](docs/IDE_SETUP.md). Для Antigravity отдельная инструкция:
[antigravity/README.md](antigravity/README.md).

Если клиент не может запустить команду, проверьте `workspace-operator version`
в той же оболочке, из которой запускается клиент: у IDE часто другой `PATH`.

## Профили инструментов

Профиль — серверный allow-list: инструменты вне профиля не показываются и не
вызываются. Он дополняет OAuth-скоупы (что разрешает Google) и права клиента
(что агенту можно без спроса).

| Профиль | Инструментов | Для чего |
|---|---:|---|
| `read-only` | 8 | только MCP-safe чтение: разведка, демо, недоверенные агенты |
| `external` | 21 | публичная MCP-поверхность по умолчанию; REST-only tools/actions скрыты; требует `google_backend: mcp` |
| `internal` | 38 | полный legacy: Forms, Postmaster, Script, bulk, REST-actions |

`external` — default новой установки с `google_backend: mcp`. `read-only` и
`external` не запускаются с `rest`. Только `internal` может использовать `rest`;
`full` временно работает как alias для него.

```yaml
tool_profile: "external"
# Необязательно, применяется поверх профиля. Запрет важнее разрешения.
allowed_tools: ["workspace_search", "sheets_read", "read_doc", "gmail_read"]
denied_tools: ["gmail_write", "drive_write"]
```

Переменные окружения: `MCP_TOOL_PROFILE`, `MCP_ALLOWED_TOOLS`, `MCP_DENIED_TOOLS`.
`workspace-operator serve --profile internal` задаёт профиль на один запуск и перекрывает
и файл конфигурации, и `MCP_TOOL_PROFILE`.
Заблокированный вызов возвращает понятное объяснение, а не молчит.

Профиль — второй фильтр. На старте сервер также скрывает инструменты без
нужного Google OAuth-скоупа; см. [Скоупы и инструменты](docs/ru/PROFILES.md#скоупы-и-инструменты).

`external` — профиль для публичного MCP-развёртывания. Он скрывает Forms, Apps Script,
Postmaster, bulk, `drive_permissions` и `gmail_delete`, а также REST-only actions из
`gmail_read`, `drive_write` и `calendar_write`. С `google_backend: rest` сервер с этим
профилем не запускается.

См. [выбор профиля](docs/ru/PROFILES.md) и [переход на 2.0](docs/ru/MIGRATION_2.0.md).

## Эксплуатация

```bash
python -m workspace_operator doctor     # конфиг, токен, скоупы, доступность API
python -m workspace_operator doctor --offline   # то же, но без сети
python -m workspace_operator tools      # каталог (--profile read-only, --json)
python -m workspace_operator serve      # stdio-сервер
```

| Возможность | Как включить | Что делает |
|---|---|---|
| **Dry run** | `MCP_DRY_RUN=1` или `dry_run: true` | Все инструменты, кроме read-only, возвращают превью вместо выполнения — безопасные демо и разведка |
| **Аудит-лог** | `MCP_AUDIT_LOG=~/.google/audit.jsonl` | Одна JSON-строка на вызов: инструмент, профиль, статус, длительность, **имена** аргументов (без значений) |
| **Ретраи** | `MCP_RETRY_ATTEMPTS=3` | Транзиентные ошибки Google (429/5xx) повторяются с экспоненциальной паузой |
| **Doctor** | `python -m workspace_operator doctor` | Проверяет секреты, токен, скоупы и доступность API; код 1 при критичной ошибке |
| **Scope routing** | `MCP_SCOPE_ROUTING=1` (по умолчанию) | Скрывает инструменты без нужного Google-скоупа; `0` отключает скрытие для отладки |
| **Публичный шаринг** | `MCP_ALLOW_PUBLIC_SHARING=0` (по умолчанию) | Публичные ссылки заблокированы, пока не включены явно |
| **Очередь подтверждений** | `workspace-operator approvals list` | Показывает ожидающие destructive-вызовы; `approve <id>` / `deny <id>` разрешает или блокирует конкретный вызов; `link <id>` печатает ссылку на страницу в браузере (в ней секрет, которого агент не видит); `open <id>` открывает эту страницу; `watch` открывает ожидающие и новые запросы в браузере (см. ниже) |
| **Защита загрузки** | `MCP_UPLOAD_ROOTS=/a,/b` | `drive_write(action="upload")` всегда отклоняет секреты OAuth, `.env*`, ключи и `~/.google`/`~/.ssh`; необязательный белый список ограничивает выбранными папками |

В dry-run read-only инструменты продолжают работать, поэтому агент может изучать
данные, пока каждая запись превращается в явное превью.

### Жизненный цикл данных

```bash
workspace-operator data purge          # dry run: показать временные файлы
workspace-operator data purge --apply  # удалить их
```

Удаляются просроченные approvals и staged operations, просроченные bulk-планы,
bulk jobs/results старше `bulk_retention_days` (по умолчанию 7) и backup-файлы
старше `backup_retention_days` (по умолчанию 7). Google-данные не затрагиваются.
Аудит-лог хранит имена аргументов и метаданные, но не значения.

### Подтверждение в браузере

Задайте на сервере `MCP_APPROVAL_BROWSER_WAIT=45` и запустите
`workspace-operator approvals watch` на машине, где должна открываться страница — вне
контейнера, с доступом к той же очереди подтверждений. Он открывает и те запросы,
которые уже ждали к моменту запуска, поэтому помощник, запущенный (или перезапущенный)
после вызова, всё равно покажет страницу. Destructive-вызов ждёт решения только пока
heartbeat помощника свежий; если помощника нет, вызов сразу возвращает `approval_id`,
а ссылка уходит в лог сервера. **Approve** продолжает вызов, **Deny** останавливает
его, а сам открытый экран согласием не является. Ссылку и её секрет агент не получает.
Если Docker опубликовал другой порт, укажите его помощнику
(`--url http://127.0.0.1:18765`); `workspace-operator doctor` показывает и страницу, и
heartbeat помощника. При `MCP_APPROVAL_BROWSER_WAIT=0` (по умолчанию) вызов сразу
возвращает `approval_id`, и решение принимается через `approvals approve` или страницу
из `approvals link` / `approvals open`.

Перенос в Drive, загрузка и удаление файлов или писем идут через
`bulk_plan` → `bulk_run`: одно подтверждение покрывает весь список, а один файл —
это список из одного. Страница предпросмотра группирует объекты по исходным папкам,
даёт ссылки **show all** и **CSV** и печатает короткий отпечаток плана (fingerprint), поэтому
выполняется ровно тот список, который вы проверили. При удалении папки видно,
сколько объектов уйдёт в Корзину вместе с ней. Общие диски включаются
`MCP_BULK_ALLOW_SHARED_DRIVES=1`. См. [перенос, загрузку и удаление](docs/ru/APPROVALS.md).

### HTTP-транспорт (сначала localhost)

```bash
python -m workspace_operator serve --http --port 8765
```

Профили доступны как стабильные пути: `/mcp` (профиль из конфига, по умолчанию
`external`), `/mcp/read` и — при `google_backend: mcp` — `/mcp/external`. Подключайте клиента к нужной
поверхности; список стабилен для соединения.

* по умолчанию слушает `127.0.0.1` — из сети недоступен;
* каждый запрос требует `Authorization: Bearer <mcp_auth_token>`; дополнительные
  токены клиентов задаются в `http_tokens` в `config.yaml`, а аудит-лог пишет имя
  токена в поле `client`;
* включена защита от DNS-rebinding: проходят только ожидаемые `Host`, браузерные
  `Origin` отклоняются;
* `GET /healthz` не требует токена и отдаёт только версию и транспорт;
* привязка к не-loopback адресу требует **одновременно** `--allow-network` и
  `--insecure`; loopback-имена принимают любой порт (контейнеры, прокси),
  для остального нужен явный `--allow-host`, поэтому выход в сеть всегда
  осознанный;
* по HTTP не запускается с токеном-заглушкой или коротким (<24 символов) токеном;
* страница одобрений в браузере требует секрет конкретного одобрения и отклоняет
  кросс-доменные POST (см. [docs/ru/APPROVALS.md](docs/ru/APPROVALS.md)).

### Docker

Контейнер работает по **HTTP** и не может открыть браузер, поэтому сначала
авторизуйте Google **на хосте**:

```bash
pip install workspace-operator-mcp   # или используйте исходники
workspace-operator doctor           # браузер -> ~/.google/token.json
```

Дальше — Compose (рекомендуется) или один `docker run`.

**Compose**

```bash
cp .env.example .env                # задайте MCP_AUTH_TOKEN и GOOGLE_DIR
docker compose up -d
curl http://127.0.0.1:8765/healthz
```

`docker-compose.yml` монтирует `config.docker.yaml`, каталог Google **на запись**
и `./data` для аудит-лога и массовых задач. Сам образ слушает `127.0.0.1`; Compose
добавляет `--allow-network --insecure` и публикует порт только на loopback хоста.
При обычном `docker run` добавьте в конец команды
`--http --host 0.0.0.0 --allow-network --insecure` **и** оставьте проброс
`-p 127.0.0.1:8765:8765` (иначе контейнер окажется в сети без TLS). Загрузка файлов
внутри контейнера ограничена папкой `/home/app/data/upload`. Шаблон
`config.docker.yaml` по умолчанию использует `external` + `google_backend: mcp`;
`MCP_TOOL_PROFILE=internal` нужен только для собственного legacy-развёртывания.

**docker run — Linux/macOS**

```bash
docker run -d --name workspace-operator --restart unless-stopped \
  -p 127.0.0.1:8765:8765 \
  -v "$HOME/.google:/home/app/.google" \
  -v "$PWD/config.docker.yaml:/app/config.yaml:ro" \
  -v "$PWD/data:/home/app/data" \
  -e MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" \
  ghcr.io/artoxem/workspace-operator:latest \
  --http --host 0.0.0.0 --port 8765 --allow-network --insecure
```

**docker run — Windows PowerShell**

```powershell
$token = python -c "import secrets; print(secrets.token_urlsafe(32))"
docker run -d --name workspace-operator --restart unless-stopped `
  -p 127.0.0.1:8765:8765 `
  -v "${env:USERPROFILE}\.google:/home/app/.google" `
  -v "${PWD}\config.docker.yaml:/app/config.yaml:ro" `
  -v "${PWD}\data:/home/app/data" `
  -e MCP_AUTH_TOKEN=$token `
  ghcr.io/artoxem/workspace-operator:latest `
  --http --host 0.0.0.0 --port 8765 --allow-network --insecure
```

Укажите HTTP-клиенту `http://127.0.0.1:8765/mcp` и заголовок
`Authorization: Bearer <token>`. Каталог Google смонтирован на запись намеренно:
сервер обновляет `token.json` на месте.

![Здоровый контейнер и публичный health-эндпоинт](docs/images/docker-health.png)

*`docker compose ps` показывает healthy, `/healthz` возвращает запущенную версию.*

**Клиенты, которые умеют только stdio**, тоже могут использовать образ —
entrypoint принимает те же аргументы, что и CLI:

```bash
docker run -i --rm \
  -v "$HOME/.google:/home/app/.google" \
  --entrypoint python \
  ghcr.io/artoxem/workspace-operator:latest -m workspace_operator serve
```

Что-то не работает? Смотрите [docs/ru/TROUBLESHOOTING.md](docs/ru/TROUBLESHOOTING.md).

## Каталог инструментов

38 consolidated tools. Профиль `external` по умолчанию даёт 21 MCP-совместимый инструмент; `internal` добавляет Forms, Postmaster, Script, bulk и REST-only действия.

Call a consolidated tool with an `action`, for example `drive_read(action="metadata", file_id=...)` or `sheets_write(action="append", spreadsheet_id=..., range=..., values=...)`.

| Tool | Safety | Actions | What it does |
|---|---|---|---|
| `workspace_search` | read | - | Search Drive, Gmail and Calendar in one call. |
| `drive_search` | read | - | Search Drive with full query syntax (replaces find_files and drive_search_advanced). |
| `digest` | read | - | Summarise Gmail, Calendar and Drive for the last N hours. |
| `compare_tables` | read | - | Diff two sheet ranges by a key column. |
| `drive_read` | read | metadata, export, list_permissions | Read Drive metadata, permissions and exported files. |
| `drive_write` | write | create_folder, copy, rename, upload, share, restore | Создание, копирование, переименование, загрузка и доступ. `restore` — только internal REST. Загрузка требует подтверждения; перенос — через `bulk_plan` и `bulk_run`. |
| `drive_permissions` | destructive | remove, revoke_public | Удаление доступа к файлу Drive. В MCP-режиме удаление прав недоступно — используйте Drive UI или internal REST. |
| `read_doc` | read | - | Read the contents of a Google Doc. |
| `docs_write` | write | create, append, insert_image | Create and extend Google Docs. |
| `docs_edit` | destructive | replace, format | Replace or format text in a Google Doc, with a preview. |
| `sheets_read` | read | meta, read, export_csv | Read sheet metadata, values and CSV exports. |
| `sheets_write` | write | create_spreadsheet, add_sheet, update, append, clear, find_replace | Create spreadsheets and write values. |
| `sheets_format` | write | format, borders, conditional, validation, protect | Format ranges, borders, conditional rules, validation and protection. |
| `sheets_structure` | write | insert_rows, insert_columns, merge, sort, named_range, filter_view | Insert, merge, sort and organise sheet ranges. |
| `sheets_delete` | destructive | delete_rows, delete_columns, delete_sheet | Delete rows, columns or a sheet (requires confirm). |
| `sheets_data` | write | chart, pivot | Charts and pivot tables. |
| `gmail_read` | read | profile, list, read, thread, attachment, search, labels, filters | Read Gmail messages, threads, attachments, labels and filters. |
| `gmail_write` | write | send, reply, send_with_attachments, draft_create, draft_update, draft_send, draft_list | Отправка, ответы и черновики. Архивация — через `bulk_plan`. |
| `gmail_settings` | write | label_create, label_apply, filter_create | Manage Gmail labels and filters. |
| `gmail_delete` | destructive | draft | Удаление черновика. Письма — через `bulk_plan` → `bulk_run`. |
| `calendar_read` | read | events, calendars | Read events and calendars. |
| `calendar_write` | write | meeting, update, move, respond, color | Create, update, move, answer and colour events. |
| `calendar_delete` | destructive | - | Delete an event (requires confirm). |
| `tasks_read` | read | lists, list | Read task lists and tasks. |
| `tasks_write` | write | create, complete | Create and complete tasks. |
| `forms_read` | read | get, responses | Read forms and responses. |
| `forms_write` | write | create, add_questions | Create forms and add questions. |
| `postmaster_read` | read | domains, traffic | Read Postmaster domains and traffic statistics. |
| `script_read` | read | content, deployments | Read Apps Script content and deployments. |
| `script_write` | write | create_project, prepare, execute, cancel, restore, create_deployment, update_deployment | Prepare, execute, restore and deploy Apps Script changes. |
| `script_run` | destructive | - | Run an Apps Script API function (arbitrary code; confirm required). |
| `bulk_plan` | read | - | Resolve a selector into a dry-run bulk plan. |
| `bulk_run` | destructive | - | Execute a reviewed bulk plan as a background job. |
| `bulk_status` | read | - | Read progress for a bulk job. |
| `bulk_result` | read | - | Read one page of bulk job results. |
| `bulk_list` | read | - | List recent bulk jobs. |
| `bulk_cancel` | write | - | Request cancellation of a running bulk job. |
| `bulk_undo` | destructive | - | Отменяет массовое переименование или перемещение в корзину. |

### Google MCP backend: текущие ограничения

При `google_backend: mcp` создание, копирование, переименование, доступ, корзина, загрузка и экспорт Drive работают через Google Workspace MCP. Несколько операций не имеют соответствующего Google MCP tool и намеренно недоступны в этом backend: восстановление файла из корзины, удаление/отзыв прав Drive и конвертация загрузки в Google Docs/Sheets. Инструмент вернёт явную ошибку; используйте Drive UI или подходящий internal REST-режим. MCP-загрузка передаётся в base64 и ограничена 20 MiB на файл.

Создание, append, замена, форматирование, изображения и таблицы Docs, а также create/complete Tasks используют Google MCP. Все write-операции Sheets, Gmail profile/list/search, reply-all черновики и drafts/send/reply/labels/filters тоже используют Google MCP. В публичной MCP-поверхности по-прежнему недоступны: перенос событий Calendar, удаление черновика Gmail, скачивание вложений Gmail, Forms, Apps Script, Postmaster и массовые операции. Они доступны только в явном `internal`-развёртывании.

### Ресурсы

| URI | Что отдаёт |
|---|---|
| `gdrive://recent` | 20 последних изменённых файлов Drive |
| `gmail://inbox` | Непрочитанные письма |
| `gcalendar://upcoming` | События на 7 дней |
| `gdrive://file/{file_id}` | Метаданные файла |
| `gsheets://{spreadsheet_id}/{range}` | Диапазон таблицы как таблица |
| `gdocs://{document_id}` | Полный текст документа, включая таблицы |

### Промпты

| Промпт | Что делает |
|---|---|
| `summarize_inbox` | Собирает письма → готово для сводки |
| `analyze_spreadsheet` | Читает диапазон → готово для анализа |
| `plan_week` | Загружает события → готово для планирования |
| `search_drive` | Ищет файлы → готово для разбора |
| `weekly_review` | Почта, файлы и календарь за N дней → недельная сводка |
| `inbox_triage` | Срез Gmail → срочно / ждём / к сведению / в архив |
| `compare_brief` | Два диапазона → отчёт о сверке |


## Безопасность по умолчанию

| Защита | Инструменты |
|---|---|
| `confirm=true` + подтверждение человека | `drive_permissions`, `docs_edit`, `sheets_delete`, `gmail_delete`, `calendar_delete`, `calendar_delete`, `script_run`, `bulk_run`, `bulk_undo` — точный вызов подтверждает человек: в диалоге elicitation, если клиент его поддерживает, иначе в CLI или на странице в браузере. В результате агента нет ни команд, ни ссылки; он повторяет вызов с одноразовым `approval_id`. С `MCP_APPROVAL_BROWSER_WAIT` вызов ждёт клика в браузере, а не отвечает сразу |
| `dry_run` / предпросмотр | `bulk_plan`, `sheets_write.find_replace`, `gmail_settings.label_apply` |
| Черновик по умолчанию | `gmail_write.send`, `gmail_write.reply`, `gmail_write.send_with_attachments` |
| Публичный шаринг | выключен, пока нет `allow_public_sharing=true` **и** `allow_public=true` |
| Без безвозвратного удаления файлов | Drive только в корзину; `drive_empty_trash` и `drive_transfer_ownership` не экспортируются |
| Стейджинг Apps Script | `script_write.prepare` → `script_write.execute` (сначала бэкап) |
| Scope-routing | инструменты без нужного Google-скоупа скрываются на старте |
| Аннотации | у каждого инструмента `readOnlyHint` / `destructiveHint` |
| Профили | `external` (по умолчанию), `read-only`, `internal` + allow/deny |

> ⚠️ Агент получает доступ ко всему, что разрешает ваш OAuth-токен. Для чувствительных
> аккаунтов — read-only скоупы и профиль `read-only`: [docs/ru/SECURITY.md](docs/ru/SECURITY.md).

## Как устроено

```
server.py                    собирает MCP-сервер и регистрирует обработчики запросов
workspace_operator/
├─ toolset/                  типизированный каталог, router, scope/profile surface
│  ├─ models.py              ToolSpec / ActionSpec / Safety / Surface
│  ├─ catalog.py             38 консолидированных инструментов и action → handler
│  ├─ surface.py             фильтрация по профилю и скоупам
│  ├─ routing.py             валидация action и confirm
│  └─ scopes.py              выданные Google-скоупы из token file
├─ definitions/              определения инструментов и промптов как данные: JSON на домен,
│                            order.json (порядок tools/list), prompts.json
├─ tool_router.py            конвейер tools/call: разбор → валидация → dry-run → одобрение → запуск
├─ prompts.py                сообщения промптов из живых данных Gmail/Calendar/Drive/Sheets
├─ resources.py              ресурсы только для чтения (Drive, Gmail, Calendar, Sheets, Docs)
├─ dispatch.py               таблица маршрутов: имя handler → функция + разбор аргументов
├─ profiles.py               read-only / external / internal
├─ config.py                 конфиг + переменные окружения
├─ auth.py                   OAuth 2.0; обновление токена под файловой блокировкой
├─ secure_files.py           атомарная запись с правами владельца, блокировка, защищённые пути
├─ approvals.py              очередь одобрений (секрет на одобрение, одноразовые id)
├─ http_transport.py         Streamable HTTP: bearer, защита от DNS-rebinding, страницы одобрений
├─ bulk/                     движок plan → job: selector, store, run/cancel/undo
├─ text.py                   нормализация текста, таймстампов и ошибок
├─ operations.py             хранилище подготовленных операций Apps Script
├─ security.py               проверки токена и email
├─ runtime.py                ретраи, аудит-лог, dry-run
├─ cli.py                    doctor / tools / approvals / serve
└─ handlers/                 реализации Google API для каталога
tests/                       unit, surface и in-memory MCP тесты
antigravity/                 готовый mcp_config.json
skills/google-workspace/     Agent Skill: какой инструмент когда использовать
```

Правила:

* каталог — единственный источник истины для имён, действий, скоупов и документации;
* каждое действие сопоставлено ровно одному handler и проверяется до вызова;
* схемы инструментов (`definitions/*.json`) и таблица handler'ов (`dispatch.py`) — это
  данные; `tests/test_definitions.py` и `tests/test_handler_dispatch.py` фиксируют, что
  видят клиенты и что получает каждый из 104 handler'ов, включая значения по умолчанию;
* путь вызова, промпты и ресурсы проверены по веткам
  (`tests/test_call_tool_branches.py`, `tests/test_resources_prompts.py`) на снимках,
  снятых до выноса из `server.py`;
* destructive-действия требуют approval человека (`approval_id`) и confirm;
* ни один инструмент не удаляет файл Drive безвозвратно — граница это корзина;
* профили и scope-routing уменьшают видимую поверхность.

## Как добавить инструмент или действие

Handler доступен через четыре места, которые должны быть согласованы; тесты подскажут,
что вы забыли:

1. функция handler в `workspace_operator/handlers/` (добавьте её в `handlers/__init__.py`);
2. её схема в `workspace_operator/definitions/<домен>.json` (`name`, `description`,
   `input_schema`, `safety`: `read` / `write` / `destructive`) и имя в `order.json`;
3. её маршрут в `workspace_operator/dispatch.py` (`P("key", default=...)` на каждый
   аргумент) и импорт в `server.py`;
4. её действие в `workspace_operator/toolset/catalog.py` (скоупы, confirm), затем таблицы
   инструментов в `README.md`, `README.ru.md` и `docs/TOOLS_REFERENCE.md` (en/ru).

Эталонные снимки пересоздавайте только при намеренном изменении:
`UPDATE_GOLDEN=1 python -m pytest tests/test_handler_dispatch.py`. JSON-файлы должны быть
перечислены в `[tool.setuptools.package-data]` (для `definitions/` уже сделано), иначе
wheel уйдёт без них.

## Тестирование

```bash
pip install -e ".[dev]"
python -m pytest                       # 556 unit и in-memory MCP тестов (покрытие через --cov)
python -m ruff check workspace_operator tests
python -m mypy
```

Набор покрывает каталог, роутер действий, профили, scope-фильтрацию, HTTP-
безопасность, одобрения, безопасность файлов и секретов, handlers и синхронизацию
документации. GitHub Actions (`.github/workflows/ci.yml`) запускает pytest на Linux
и Windows (Python 3.10, 3.12, 3.13), ruff, mypy, bandit и аудит зависимостей;
публикации в PyPI и Docker зависят от него. Живые вызовы Google в CI не входят;
для ручного smoke используйте `/mcp/full` и тестовый документ.

## Документация

### 🇷🇺 На русском
| Документ | Описание |
|---|---|
| [AUTH_SETUP.md](docs/ru/AUTH_SETUP.md) | Пошаговая настройка OAuth |
| [TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md) | Справочник инструментов |
| [SECURITY.md](docs/ru/SECURITY.md) | Скоупы, профили, модель безопасности |
| [IDE_SETUP.md](docs/ru/IDE_SETUP.md) | Antigravity, Cursor, Windsurf, VS Code |
| [TROUBLESHOOTING.md](docs/ru/TROUBLESHOOTING.md) | Симптом → причина → решение, включая Docker |
| [PROFILES.md](docs/ru/PROFILES.md) | Выбор read-only/external/internal |
| [MIGRATION_2.0.md](docs/ru/MIGRATION_2.0.md) | Переход с 1.x на 2.0 |
| [APPROVALS.md](docs/ru/APPROVALS.md) | Подтверждение destructive-вызовов |
| [VERSIONS.md](docs/VERSIONS.md) | История версий и сводка релизов |

### 🇬🇧 English
| Document | Description |
|---|---|
| [AUTH_SETUP.md](docs/AUTH_SETUP.md) | Google OAuth setup |
| [TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md) | Full tool reference |
| [SECURITY.md](docs/SECURITY.md) | Scopes, profiles, safety model |
| [IDE_SETUP.md](docs/IDE_SETUP.md) | Antigravity, Cursor, Windsurf, VS Code |
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Symptom → fix, including Docker |
| [PROFILES.md](docs/PROFILES.md) | Choosing read-only/external/internal |
| [MIGRATION_2.0.md](docs/MIGRATION_2.0.md) | 1.x → 2.0 mapping |
| [LEARN.md](LEARN.md) | How this server was built |
| [VERSIONS.md](docs/VERSIONS.md) | Version history and release summary |

## Ограничения

Границы — часть контракта:

- **Drive**: удаление означает «в корзину»; безвозвратного удаления и передачи
  владения нет.
- **Sheets**: листы, строки, колонки, объединения, сортировка, сводные таблицы,
  валидация, защита и границы поддерживаются; диаграммы — базовые типы.
- **Docs**: стилизация работает по совпадениям; шаблонного заполнения нет.
- **Slides и комментарии Drive** удалены в 2.0; см. migration guide.
- **Один аккаунт на сервер**: один OAuth-токен, без multi-tenant.

## План

- [x] Кросс-поиск и профили инструментов
- [x] Файлы, запуск Apps Script
- [x] Форматирование Sheets
- [x] Треды, вложения и ответы в Gmail
- [x] Calendar: обновление, удаление, ответ на приглашения
- [x] `digest` и `compare_tables`
- [x] Опциональный HTTP-транспорт (Streamable HTTP, stateless, localhost-first)
- [x] 2.0: консолидированный surface, scope routing; 2.11: три профиля

## Ответственность

Вы отвечаете за то, что агент делает с вашим аккаунтом. Прочитайте
[docs/ru/SECURITY.md](docs/ru/SECURITY.md), начните с `read-only` и держите бэкапы.

---

<div align="center">

Лицензия MIT · сделано на [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)

</div>
