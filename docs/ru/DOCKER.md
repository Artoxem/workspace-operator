# Docker

Контейнер работает по **HTTP** и не может открыть браузер, поэтому авторизация
Google выполняется **на хосте**, а в контейнер монтируется только каталог с
учётными данными. Клиенты подключаются к `http://127.0.0.1:8765/mcp` с
bearer-токеном.

## Сначала авторизуйте Google на хосте

На машине с браузером:

```bash
pip install workspace-operator-mcp   # или используйте исходники
workspace-operator doctor           # браузер -> ~/.google/token.json
```

При первом запуске открывается браузер; после разрешения скоупов токен
сохраняется в `~/.google/token.json` рядом с `oauth.keys.json`. Сервер обновляет
`token.json` на месте, когда токен истекает, поэтому каталог нужно монтировать
**на запись** — при `:ro` обновление после истечения токена ломается.

Нет браузера на Docker-хосте (сервер, SSH-сессия)? Авторизуйтесь на машине с
браузером, скопируйте `token.json` рядом с `oauth.keys.json` и смонтируйте этот
каталог на запись.

## Compose (рекомендуется)

```bash
cp .env.example .env                # задайте MCP_AUTH_TOKEN и GOOGLE_DIR
docker compose up -d
curl http://127.0.0.1:8765/healthz
```

`MCP_AUTH_TOKEN` обязателен — без него Compose не запустится — и не является
учётными данными Google: локальный bearer-токен генерируется так:
`python -c "import secrets; print(secrets.token_urlsafe(32))"`. Сервер отказывается
запускаться по HTTP с токеном-заглушкой или токеном короче 24 символов.
`GOOGLE_DIR` — каталог на хосте с `oauth.keys.json` и `token.json` (на Windows
`C:/Users/you/.google`). Шаблон `config.docker.yaml` по умолчанию использует
`external` + `google_backend: mcp`; `MCP_TOOL_PROFILE=internal` в `.env` нужен
только для собственного legacy-развёртывания.

Compose монтирует `config.docker.yaml`, каталог Google на запись и `./data`,
добавляет `--allow-network --insecure` и публикует порт только на loopback хоста
(`127.0.0.1:8765`).

Ожидаемый результат:

```text
$ curl http://127.0.0.1:8765/healthz
{"status":"ok","server":"Workspace Operator","version":"2.11.0","transport":"streamable-http","stateless":true}
```

`docker compose ps` показывает `Up (healthy)` — в образе есть встроенный
healthcheck на `/healthz`. Укажите клиенту `http://127.0.0.1:8765/mcp` и заголовок
`Authorization: Bearer <token>`.

## docker run — Linux/macOS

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

Завершающие флаги обязательны: без них образ продолжает слушать `127.0.0.1`
внутри контейнера, и опубликованный порт ничего не отдаёт. Оставьте префикс
`127.0.0.1:` в `-p` — у эндпоинта нет TLS.

## docker run — Windows PowerShell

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

## Монтирование и секреты

| Что монтируется | Содержимое | Доступ и зачем |
|---|---|---|
| `$GOOGLE_DIR` → `/home/app/.google` (по умолчанию `~/.google`) | `oauth.keys.json`, `token.json`, очередь `approvals/` | на запись: сервер обновляет OAuth-токен и записывает его обратно; `approvals watch` на хосте читает ту же очередь |
| `config.docker.yaml` → `/app/config.yaml` | конфиг контейнера с путями `/home/app/...` | только чтение: он заменяет конфиг, вшитый в образ; после правки перезапустите контейнер |
| `./data` → `/home/app/data` | аудит-лог, лог сервера, бэкапы, подготовленные операции, массовые задачи, загрузки | на запись: состояние должно переживать пересоздание контейнера |

`MCP_AUTH_TOKEN` храните в `.env` или `-e`, но не в смонтированном конфиге:
bearer-токен ваш, `token.json` принадлежит Google.

## stdio-клиенты внутри Docker

Клиенты, которые умеют только stdio, тоже могут использовать образ — entrypoint
принимает те же аргументы, что и CLI:

```bash
docker run -i --rm \
  -v "$HOME/.google:/home/app/.google" \
  --entrypoint python \
  ghcr.io/artoxem/workspace-operator:latest -m workspace_operator serve
```

Порт и bearer-токен здесь не нужны: stdio их не использует.

## Порты и помощник подтверждений

- Контейнер отдаёт HTTP на `8765`; проброс публикует его только на
  `127.0.0.1:8765`. `/mcp` — MCP-эндпоинт, `/healthz` сообщает версию.
- `MCP_APPROVAL_URL` — базовый URL страницы подтверждений **как его видит браузер
  на хосте**, поэтому он должен совпадать с опубликованным портом:
  `http://127.0.0.1:8765` по умолчанию.
- Если Windows занял 8765 (диапазон winnat/Hyper-V), `docker-compose.override.yml`
  публикует `127.0.0.1:18765:8765` и задаёт
  `MCP_APPROVAL_URL: http://127.0.0.1:18765`; это локальный dev-override, он ещё
  и фиксирует образ `workspace-operator:local`. При обычном `docker run`
  используйте `-p 127.0.0.1:18765:8765 -e MCP_APPROVAL_URL=http://127.0.0.1:18765`.
- Помощник подтверждений запускается **на хосте, вне контейнера**:
  `workspace-operator approvals watch`. Очередь лежит в смонтированном каталоге
  Google (`~/.google/approvals`), поэтому помощник читает её же. Задайте
  `MCP_APPROVAL_BROWSER_WAIT=45` в `.env`; в Docker-конфиге heartbeat помощника
  включён, поэтому без свежего heartbeat вызов сразу возвращает `approval_id`, а
  не блокируется. Если страница переехала, передайте помощнику
  `--url http://127.0.0.1:<опубликованный порт>`.

См. [APPROVALS.md](APPROVALS.md).

## Загрузка файлов

`drive_write(action="upload")` читает только из `upload_roots`
(`MCP_UPLOAD_ROOTS`); в контейнере это `/home/app/data/upload` согласно
`config.docker.yaml`. Положите файл с хоста в `./data/upload` — этот каталог
смонтирован в `/home/app/data`, и файл окажется по разрешённому пути. Секреты
(`token.json`, `.env`, ключи, `~/.google`, `~/.ssh`) отклоняются всегда.

Лимит на файл: 100 MB на legacy REST-пути; backend `mcp` (используется по
умолчанию) передаёт загрузки в base64 и ограничивает их 20 MiB на файл. Каждая
загрузка проходит то же подтверждение человеком, что и остальные
destructive-действия — см. [APPROVALS.md](APPROVALS.md).

## Если что-то не работает

Начните с `docker compose ps` и `docker logs workspace-operator`. Таблица Docker в
[TROUBLESHOOTING.md](TROUBLESHOOTING.md) закрывает обычные причины:
`Permission denied` на `~/.google` (uid 10001), каталог учётных данных только для
чтения, контейнер `(unhealthy)` и опубликованный порт, который не отвечает.
