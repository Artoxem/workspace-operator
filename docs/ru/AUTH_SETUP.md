# Настройка Google OAuth

Workspace Operator использует **installed application** flow: вы один раз
нажимаете **Allow** в браузере, токен сохраняется локально, а сервер дальше
обновляет его сам. Сервисный аккаунт и общий сервер не нужны.

Займёт около 10–15 минут. Согласие выдаётся **одному Google-аккаунту**: для
нескольких аккаунтов запускайте отдельный экземпляр на каждый (см.
[SECURITY.md](SECURITY.md#модели-развёртывания-и-изоляция)). Повторять нужно
при смене OAuth-клиента, scopes или переезде на новую машину.

## Что понадобится

- Аккаунт Google.
- Проект в Google Cloud (бесплатного уровня достаточно).
- Python 3.10+ с установленным пакетом или Docker-образ.
- Браузер для первой авторизации.

## Два секрета, не перепутайте

| Секрет | Что это | Откуда берётся |
|---|---|---|
| `oauth.keys.json` | Учётные данные OAuth **клиента** (client id + secret) | Google Cloud Console, скачиваются один раз |
| `token.json` | OAuth **токен** с выданными scopes | Создаётся при согласии в браузере |
| `mcp_auth_token` | Локальная bearer-строка MCP, не Google-учётка | Вы придумываете длинную случайную строку |

`token.json` даёт серверу доступ к вашему Google-аккаунту. `mcp_auth_token`
защищает только сам MCP-сервер и используется как `Authorization: Bearer` в
HTTP. Смена `mcp_auth_token` не требует переавторизации в Google, а удаление
`token.json` не меняет `mcp_auth_token`.

## Шаг 1 — Создайте или выберите проект

1. Откройте [Google Cloud Console](https://console.cloud.google.com/).
2. Выберите проект в верхней панели или нажмите **New Project**.
3. Назовите его, например `workspace-operator-1`, и создайте.

## Шаг 2 — Включите API

Включить API и выдать OAuth scope — **два разных действия**. API включается в
проекте, scope пользователь одобряет на экране согласия. Нужны оба.

### Для MCP-режима (основной путь)

**APIs & Services → Library**, включите:

| API | Для чего |
|---|---|
| Gmail MCP API (`gmailmcp.googleapis.com`) | Gmail через MCP |
| Drive MCP API (`drivemcp.googleapis.com`) | Drive через MCP |
| Docs MCP API (`docsmcp.googleapis.com`) | Docs через MCP |
| Sheets MCP API (`sheetsmcp.googleapis.com`) | Sheets через MCP |
| Slides MCP API (`slidesmcp.googleapis.com`) | инструментов Slides в 2.x нет; scope `presentations` всё ещё входит в список из 14 |
| Calendar MCP API (`calendarmcp.googleapis.com`) | Calendar через MCP |
| Tasks MCP API (`tasksmcp.googleapis.com`) | Tasks через MCP |

Для Google Tasks нужен именно **Tasks MCP API**, а не обычный Google Tasks API. Инструменты Slides удалены в 2.0, но scope `presentations` всё ещё входит в список из 14 в шаге 5, поэтому Slides MCP API остаётся включённым, если вы используете этот список.

### Для REST legacy-режима (Forms, Apps Script, Postmaster, старые операции)

Если оставляете внутренний REST-режим, дополнительно включите:

| API | Для чего |
|---|---|
| Google Drive API | файлы, папки, права |
| Google Docs API | документы |
| Google Sheets API | таблицы |
| Gmail API | почта, метки, фильтры |
| Google Calendar API | события |
| Google Apps Script API | проекты и деплои скриптов |
| Google Tasks API | Tasks через REST |
| Google Forms API | формы и ответы |
| Gmail Postmaster Tools API | доставляемость домена (необязательно) |

Postmaster необязателен и отдаёт данные только для доменов, подтверждённых в
Search Console и добавленных в Postmaster Tools.

## Шаг 3 — Настройте Google Auth Platform

Откройте **Google Auth Platform**. В старом интерфейсе это может называться
**APIs & Services → OAuth consent screen**.

Заполните **Project configuration / Branding**:

| Поле | Что ввести |
|---|---|
| App name | `Workspace Operator` |
| User support email | ваш Google-адрес |
| Audience / User type | см. шаг 4 |
| Contact information / Developer contact email | ваш Google-адрес |
| App logo | можно оставить пустым |
| Authorized domains | для Desktop app не нужны |
| Application type | `Desktop app` |

## Шаг 4 — Audience и тест-юзер

| Режим | Когда подходит | Нужен ли тест-юзер |
|---|---|---|
| **Internal** | Google Workspace организация, только её пользователи | **Нет** |
| **External + Testing** | обычный Gmail или внешние пользователи; приложение ещё не опубликовано | **Да**, для каждого аккаунта, который будет входить |
| **External + Production** | приложение опубликовано | **Нет**, но для restricted scopes может потребоваться проверка Google |

### Internal

Доступно только для Google Workspace организации. Пользователи организации
смогут входить без списка тестовых пользователей. Обычно не требуется
публикация и проверка приложения. Администратор организации всё равно может
ограничивать доступ.

### External + Testing

Подходит для обычного Gmail и для первых локальных проверок.

1. В **Audience** выберите **External**.
2. В **Test users** добавьте **тот же Google-адрес**, под которым работает
   Workspace Operator. Если аккаунтов несколько — добавьте каждый.
3. Пока приложение в Testing, refresh token живёт около **7 дней**. После
   истечения нужно снова пройти авторизацию.
4. Если аккаунта нет в Test users, Google вернёт `Access blocked`.

### External + Production

1. В **Audience** нажмите **Publish app**.
2. Тестовые пользователи больше не нужны.
3. Для restricted scopes Google может потребовать verification/security
   assessment. Для личного использования можно остаться в Testing и
   переавторизовываться раз в неделю.

### Когда именно нужен тест-юзер

- **Нужен:** External, статус Testing, вход выполняется под вашим аккаунтом.
- **Не нужен:** Internal.
- **Не нужен:** External, статус Production.
- Тест-юзер — это не отдельный пользователь сервера. Это разрешение конкретному
  Google-аккаунту пройти consent screen, пока приложение не опубликовано.

## Шаг 5 — Data access: добавьте scopes

Откройте **Google Auth Platform → Data access → Add or remove scopes**.
Добавьте вручную:

```text
https://www.googleapis.com/auth/spreadsheets
https://www.googleapis.com/auth/drive
https://www.googleapis.com/auth/documents
https://www.googleapis.com/auth/presentations
https://www.googleapis.com/auth/tasks
https://www.googleapis.com/auth/forms.body
https://www.googleapis.com/auth/forms.responses.readonly
https://www.googleapis.com/auth/postmaster.domain
https://www.googleapis.com/auth/postmaster.traffic.readonly
https://www.googleapis.com/auth/gmail.modify
https://www.googleapis.com/auth/gmail.settings.basic
https://www.googleapis.com/auth/calendar
https://www.googleapis.com/auth/script.projects
https://www.googleapis.com/auth/script.deployments
```

Это 14 scopes: Drive, Docs, Sheets, Slides, Tasks, Forms, Postmaster, Gmail,
Calendar и Apps Script.

Обратите внимание:

- `gmail.modify`, `gmail.settings.basic` и `drive` — restricted scopes;
- остальные перечисленные — sensitive scopes;
- Google может показать предупреждение «приложение не проверено»;
- не добавляйте scopes для сервисов, которые не используете.

Сервер запрашивает scopes из `config.yaml`. Если scope нет в конфиге, он не
будет запрошен, даже если добавлен в Cloud Console.

## Шаг 6 — Создайте OAuth-клиент

1. **Google Auth Platform → Clients → Create client**.
2. **Application type:** `Desktop app`.
3. **Name:** например, `Workspace Operator Local`.
4. Поставьте галочку **Use this client for an AI-powered agent**.
5. Нажмите **Create**, затем **Download JSON**.

Галочка agentic обязательна для Google Workspace MCP. Если клиент уже создан
без неё, откройте его и включите; если изменить нельзя — создайте новый клиент.
Не используйте один и тот же клиент для AI-агента и обычных не-agent функций.

## Шаг 7 — Разложите файлы

Создайте приватный каталог и сохраните скачанный JSON как `oauth.keys.json`:

- Linux/macOS: `~/.google/oauth.keys.json`
- Windows: `C:\Users\<вы>\.google\oauth.keys.json`

Старый файл можно переименовать в `oauth.keys.old.json` на время проверки.
`token.json` появится после первой авторизации. Оба файла нельзя коммитить;
они в `.gitignore`.

Пропишите пути в `config.yaml`:

```yaml
client_secrets_file: "/home/you/.google/oauth.keys.json"
token_file: "/home/you/.google/token.json"
backup_dir: "/home/you/.google/backups"
```

Windows:

```yaml
client_secrets_file: "C:/Users/you/.google/oauth.keys.json"
token_file: "C:/Users/you/.google/token.json"
```

Работают переменные `GOOGLE_CLIENT_SECRETS_FILE`, `GOOGLE_TOKEN_FILE`,
`GOOGLE_BACKUP_DIR`; `MCP_CONFIG_FILE` указывает на YAML.

## Шаг 8 — Авторизуйтесь один раз

### stdio или локальный сервер

```bash
workspace-operator doctor
```

При первом запуске откроется браузер. Войдите, проверьте scopes, нажмите
**Allow**. Токен запишется в `token_file`. Затем `doctor` проверит токен,
выданные scopes и несколько живых API.

Можно запустить сервер — тот же сценарий сработает при первом вызове, которому
нужен Google:

```bash
workspace-operator serve
```

### Docker или машина без браузера

Контейнер не может открыть браузер. Авторизуйтесь на машине с браузером:

1. Запустите `workspace-operator doctor` на настольной машине и пройдите согласие.
2. Скопируйте `token.json` рядом с `oauth.keys.json` на сервере.
3. Смонтируйте каталог в контейнер **на запись**, например
   `-v "$HOME/.google:/home/app/.google"`.

Монтирование на запись важно: сервер обновляет токен на месте. Read-only
монтирование сломается, как только истечёт access token.

### Экран «приложение не проверено»

Это ожидаемо для личного приложения в Testing. Нажмите
**Advanced → Go to Workspace Operator (unsafe)**, только если этот OAuth-клиент
создали вы сами.

## Шаг 9 — Проверка и переавторизация

```bash
workspace-operator version
workspace-operator doctor
```

Здоровая конфигурация показывает токен, совпадающие scopes и доступные API.
Если проверка API падает с `403 insufficientPermissions`, токену не хватает
scope.

Переавторизация нужна, если вы:

- сменили OAuth-клиент или проект;
- добавили/убрали scopes;
- переехали на другую машину или аккаунт Google;
- получили `invalid_grant`.

Процедура:

1. Сохраните старый `token.json` как `token.old.json`, если хотите откатиться.
2. Удалите или переименуйте `token.json`.
3. Запустите `workspace-operator doctor`.
4. Пройдите consent screen.
5. После успешной проверки удалите `token.old.json`.

### Смена и отзыв доступа

1. Отзовите доступ приложения на <https://myaccount.google.com/permissions>.
2. Удалите `token.json`, его бэкапы и неиспользуемые `credentials.json` /
   `service-account.json`.
3. Сгенерируйте новый `MCP_AUTH_TOKEN`:
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Запустите `workspace-operator doctor` и подтвердите доступ заново.

## Если что-то не работает

| Симптом | Что делать |
|---|---|
| `FileNotFoundError: Client secrets file not found` | Проверьте `client_secrets_file`; путь абсолютный, в Windows — прямые слэши |
| Браузер не открылся, напечатан URL | Откройте URL вручную; на SSH используйте сценарий с настольной машиной |
| `Access blocked: This app's request is invalid` | Не настроен consent screen, неверный тип клиента или аккаунт не добавлен в Test users |
| `403 insufficientPermissions` | Токену не хватает scope; удалите `token.json` и переавторизуйтесь |
| `invalid_grant` / токен истёк | Удалите `token.json` и авторизуйтесь заново |
| Docker работал, через час перестал | Каталог Google смонтирован read-only; перемонтируйте на запись |
| Tasks MCP отдаёт 403 | Включён не тот API: нужен **Tasks MCP API**, не Google Tasks API |
| После недели снова просит вход | Приложение в External/Testing; это ожидаемо. Опубликуйте приложение или переавторизуйтесь |
| Postmaster отдаёт пустой список | Нет подтверждённого домена; добавьте его в Search Console и Postmaster Tools |

Другие случаи: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## Безопасность

- Никогда не коммитьте `oauth.keys.json` и `token.json`.
- Токен может всё, что разрешено выданными scopes. Для чтения используйте
  профиль `read-only` и read-only scopes.
- `mcp_auth_token` держите случайным и вне git и `config.yaml`.
- Не храните копии `token.json` (`*.bak`, `*.old`): бэкап остаётся рабочим
  ключом, пока его не отозвали.
- Не используйте один OAuth-клиент для AI-агента и обычных не-agent функций.
- Аудит-лог пишет имена инструментов и аргументов, но не значения.
