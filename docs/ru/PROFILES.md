# Выбор профиля

Workspace Operator предоставляет 38 консолидированных инструментов. Профиль —
серверный allow-list: инструменты вне профиля не показываются и не вызываются.
Он применяется до scope-routing и до прав клиента.

Профилей ровно три.

| Профиль | Инструментов | Backend | Для чего |
|---|---:|---|---|
| `read-only` | 8 | только `mcp` | разведка, демо, общие машины, недоверенные агенты |
| `external` | 21 | только `mcp` | публичная MCP-поверхность; **default для новых установок** |
| `internal` | 38 | `mcp` или `rest` | своя организация, legacy REST, Forms, Postmaster, Script, bulk |

## Backend — отдельная настройка

`google_backend` определяет, как сервер обращается к Google:

| Backend | Что означает |
|---|---|
| `mcp` | переведённые операции идут через Google Workspace MCP; скрытого REST fallback нет |
| `rest` | internal legacy вызовы Google API |

Default новой установки: `tool_profile: external` + `google_backend: mcp`.
`external` и `read-only` не запускаются с `google_backend: rest`. Только
`internal` может использовать `rest` (или `mcp` для переведённых tools, а
оставшиеся legacy actions — через REST).

## Что входит в профили

`read-only` — подмножество external только для чтения: `drive_search`,
`drive_read`, `compare_tables`, `read_doc`, `sheets_read`, `gmail_read`,
`calendar_read`, `tasks_read`. Скачивание вложений Gmail скрыто: Google MCP
отдаёт только metadata.

`external` — публичная MCP-поверхность. Скрывает Forms, Apps Script,
Postmaster, bulk, `drive_permissions`, `gmail_delete` и REST-only actions из
`gmail_read`, `drive_write`, `calendar_write`. Работает только через Google
MCP; по HTTP доступен на `/mcp/external`.

`internal` — полная поверхность из 38 tools: bulk, Forms, Apps Script,
Postmaster, изменение прав и все legacy REST actions. Только для собственного
развёртывания; отдельного HTTP endpoint у него нет.

## Настройка

```yaml
# Публичный / внешний режим
tool_profile: "external"
google_backend: "mcp"
```

```yaml
# Клиент только для чтения
tool_profile: "read-only"
google_backend: "mcp"
```

```yaml
# Своя организация / legacy
tool_profile: "internal"
google_backend: "rest"
```

Профиль можно выбрать на один запуск:
`workspace-operator serve --profile external` или через `MCP_TOOL_PROFILE`.
Профиль запуска важнее файла и переменной окружения.

Allow/deny списки применяются поверх профиля; запрет важнее разрешения:

```yaml
tool_profile: "external"
allowed_tools: ["drive_read", "drive_search", "gmail_read", "calendar_read"]
denied_tools: ["gmail_write", "drive_write"]
```

## HTTP endpoints

| URL | Профиль |
|---|---|
| `/mcp` | профиль из конфига (по умолчанию `external`) |
| `/mcp/read` | `read-only` |
| `/mcp/external` | `external`, только при `google_backend: mcp` |

Все endpoints используют один bearer-токен и аудит-лог.

## Скоупы и инструменты

После профиля scope-routing скрывает tools без нужного Google OAuth scope.
`MCP_SCOPE_ROUTING=0` — только для отладки. Отсутствие scope не обходит
разрешения: Google всё равно отклонит вызов.

## Переход с 2.10 и старше

`core`, `read-write` и `full` больше не описывают продукт:

- `full` временно работает как alias для `internal`;
- `core` и `read-write` дают ошибку конфигурации;

выберите `external` для публичной поверхности, `read-only` для чтения или
`internal` для legacy.
