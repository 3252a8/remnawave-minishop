# Переменные окружения

`.env` нужен прежде всего для bootstrap: доступ к базе, публичные URL и стабильные секреты; токен бота нужен только при включённом Telegram. После первого входа большая часть продуктовых настроек меняется в Web App админке и сохраняется в БД как переопределения поверх `.env`.

Рекомендуемый порядок:

1. Заполнить минимальный `.env` по `.env.example`.
2. Запустить стек и войти с подтверждённой привязкой, заданной в `BOOTSTRAP_OWNER_TELEGRAM_ID` или `BOOTSTRAP_OWNER_EMAIL`. Если оба поля пусты, зарегистрировать аккаунт и назначить первого владельца [серверной командой по Minishop ID](../features/telegram-optional.md#первый-владелец).
3. Настроить Remnawave, платежи, внешний вид, поддержку, уведомления и тарифы через админку.

## Навигация по справочнику

| Категория | Разделы |
| --- | --- |
| Запуск и инфраструктура | [Минимальный bootstrap](#минимальный-bootstrap) · [Инфраструктура и Compose](#инфраструктура-и-compose) · [Разработка и проверка качества](#разработка-и-проверка-качества) · [Кеши, rate limits и worker](#кеши-rate-limits-и-worker) |
| Продукт | [Общие настройки](#общие-настройки) · [Remnawave](#remnawave) · [Веб-приложение и внешний вид](#веб-приложение-внешний-вид-и-telegram-login) · [SMTP и вход по email](#smtp-и-вход-по-email) |
| Продажи | [Платежи](#платежи) · [Тарифы и legacy-цены](#тарифы-и-legacy-цены) · [Промокоды](#промокоды) · [Пробный период, рефералы и уведомления](#пробный-период-рефералы-и-уведомления) |
| Эксплуатация | [Поддержка](#поддержка) · [Логирование](#логирование) · [Чеки, ссылки подключения и inline](#чеки-ссылки-подключения-и-inline) |

Инструкции по отдельным провайдерам находятся в разделе
[Платежи → Платёжные провайдеры](../features/payments.md#платёжные-провайдеры).

## Минимальный bootstrap

| Переменная | Где менять | Назначение |
| --- | --- | --- |
| `TELEGRAM_ENABLED` | Только `.env` | Включает Telegram-адаптер. Для браузерного режима задайте `False`; по умолчанию `True` для совместимости старых установок. |
| `DISPLAY_TIMEZONE` | Только `.env` | Часовой пояс IANA для дат подписки в сообщениях, по умолчанию `Europe/Moscow`. Пример для Москвы и порядок применения приведены в [руководстве по уведомлениям](../features/notifications.md#часовой-пояс). |
| `BOT_TOKEN` | Только `.env` | Токен Telegram-бота, обязателен только при `TELEGRAM_ENABLED=True`. |
| `TELEGRAM_BOT_PROXY_URL` | Только `.env` | Необязательный SOCKS5 proxy для исходящих запросов Telegram Bot API из `backend` и `worker`; может также использоваться server-side частью OAuth. |
| `TELEGRAM_BOT_API_BASE_URL` | Только `.env` | Необязательный HTTP(S) endpoint собственного Local Bot API для `backend` и `worker`. |
| `TELEGRAM_OAUTH_USE_BOT_PROXY` | Только `.env` | Разрешает server-side запросам Telegram OAuth использовать `TELEGRAM_BOT_PROXY_URL`. По умолчанию `True`; без URL сохраняется прямой маршрут. |
| `ADMIN_IDS` | Только `.env` | Необязательный разовый импорт старых администраторов по сохранённой Telegram identity. Права затем хранятся как роли аккаунтов. |
| `BOOTSTRAP_OWNER_TELEGRAM_ID` | Только `.env` | Необязательный Telegram User ID первого владельца; первый совпавший подтверждённый аккаунт получает роль `owner`. Не внутренний ID аккаунта. |
| `BOOTSTRAP_OWNER_EMAIL` | Только `.env` | Необязательный подтверждённый email первого владельца, без учёта регистра. Вместе с Telegram ID назначает только одного первого владельца; существующие роли не заменяются. Без обоих полей используйте [ручную команду](../features/telegram-optional.md#первый-владелец). |
| `WEBHOOK_BASE_URL` | `.env` | Публичный URL backend/webhook-домена. Используется для URL вебхуков Telegram, платежных провайдеров и Remnawave. |
| `POSTGRES_USER` | `.env` / Compose | Пользователь PostgreSQL. |
| `POSTGRES_PASSWORD` | `.env` / Compose | Пароль PostgreSQL. |
| `POSTGRES_DB` | `.env` / Compose | Имя базы PostgreSQL. |
| `WEBAPP_ENABLED` | `.env` / админка | Включает Web App и админку. Держите `True` для первого запуска; если выключить, вернуть доступ можно только через `.env` и рестарт. |
| `WEBAPP_SESSION_SECRET` | `.env` | Стабильный HMAC-секрет сессий Web App. Если пустой, генерируется на процесс, но сессии сбросятся после рестарта. |
| `EMAIL_AUTH_SECRET` | `.env` | Независимый стабильный ключ email-кодов и magic links. При отсутствии используется `WEBAPP_SESSION_SECRET`. |
| `PUBLIC_APP_URL` | `.env` | Публичный адрес браузерного кабинета для почтовых ссылок и возврата после оплаты. |
| `WEBHOOK_SECRET_TOKEN` | `.env` | Секрет вебхука Telegram. Если пустой, генерируется на процесс. |

### SOCKS5 proxy для Telegram Bot API

Без proxy Telegram Bot API и server-side часть Telegram OAuth вызываются напрямую. Чтобы
направить исходящие запросы `aiogram.Bot` из `backend` и `worker` через один SOCKS5 endpoint,
задайте:

```dotenv
TELEGRAM_BOT_PROXY_URL=socks5://proxy.example.com:1080
```

С авторизацией:

```dotenv
TELEGRAM_BOT_PROXY_URL=socks5://username:password@proxy.example.com:1080
```

Логин и пароль задаются только парой. Специальные символы в credentials нужно кодировать через
percent-encoding: например, `user@example.com` становится `user%40example.com`, а `p:a/ss` —
`p%3Aa%2Fss`. Обязательны hostname и порт `1..65535`; IPv6 указывается в квадратных скобках:
`socks5://[2001:db8::10]:1080`.

Поддерживается только `socks5://`. Схемы `socks5h://`, SOCKS4, HTTP/HTTPS proxy, цепочки proxy и
алиасы `PROXY_URL`, `ALL_PROXY`, `HTTPS_PROXY` не поддерживаются. Пустое или отсутствующее значение
сохраняет прямой маршрут.

Проксируются все исходящие Bot API методы, включая `get_me`, `get_webhook_info`, `set_webhook`,
сообщения, файлы и worker-уведомления. По умолчанию тот же маршрут автоматически используют два
server-side запроса Telegram OAuth: token exchange и загрузка JWKS. Чтобы оставить только OAuth
на прямом маршруте, задайте явный opt-out:

```dotenv
TELEGRAM_OAUTH_USE_BOT_PROXY=False
```

При стандартном `True` `backend` отправляет через SOCKS5
`POST https://oauth.telegram.org/token` и загрузку
`https://oauth.telegram.org/.well-known/jwks.json`. TLS остается end-to-end до Telegram, а
DNS-имена разрешаются на стороне SOCKS5 proxy. Если URL не задан, значение `True` безопасно
сохраняет прямой маршрут.

Не проксируются:

- входящая доставка Telegram webhook на `WEBHOOK_BASE_URL`;
- открытие `https://oauth.telegram.org/auth` в браузере пользователя: сервер не управляет сетевым
  маршрутом браузера;
- Remnawave Panel, платежные провайдеры, SMTP и другие HTTP-клиенты.

Webhook-режим по-прежнему требует публичного HTTPS endpoint, доступного Telegram. SOCKS5 меняет
только исходящие маршруты Bot API и, если не задан opt-out, server-side OAuth.

Proxy должен быть достижим из обоих контейнеров — `backend` и `worker`. Адрес `127.0.0.1` внутри
контейнера указывает на сам контейнер, а не на Docker host. Для proxy-контейнера используйте его
Compose service name и общую сеть; для внешнего proxy — доступный из контейнеров DNS/IP.

После изменения пересоздайте оба процесса:

```bash
docker compose up -d --force-recreate backend worker
docker compose logs --tail=100 backend worker
```

Startup-лог показывает только замаскированный endpoint. Не публикуйте `.env` и полный proxy URL
при диагностике. Если менялся только `TELEGRAM_OAUTH_USE_BOT_PROXY`, достаточно пересоздать
`backend`. Если менялся URL или маршрут Bot API, пересоздайте `backend` и `worker`. Для полного
rollback OAuth установите `TELEGRAM_OAUTH_USE_BOT_PROXY=False` и пересоздайте `backend`. Для
полного возврата всех Telegram-запросов на прямой маршрут удалите или очистите
`TELEGRAM_BOT_PROXY_URL` и пересоздайте `backend` и `worker`.

### Локальный сервер Telegram Bot API

Для отправки больших файлов через собственный сервер Telegram Bot API задайте его базовый URL:

```dotenv
TELEGRAM_BOT_API_BASE_URL=http://telegram-bot-api:8081
```

Minishop включает локальный режим aiogram для всех Bot API вызовов из `backend` и `worker`.
Сервер должен быть запущен и авторизован отдельно, а URL — быть доступен из обоих контейнеров.
Query-параметры, fragment и credentials в URL не поддерживаются; для Compose-сервиса используйте
его DNS-имя вместо `127.0.0.1`. Удаление переменной возвращает официальный Telegram Bot API.

После изменения пересоздайте оба процесса:

```bash
docker compose up -d --force-recreate backend worker
```

## Инфраструктура и Compose

| Переменная | Где менять | Назначение |
| --- | --- | --- |
| `DEPLOYMENT_PROFILE` | install wizard | Информационный маркер выбранного профиля (`caddy`, `angie`, `nginx`, `newt`, `no-proxy`, `egames`). Для `egames` последующие migration-only запуски понимают, что нужно переиспользовать существующий `eGamesAPI/remnawave-reverse-proxy` Nginx. |
| `APP_ENV_FILE` | CLI/Compose | Путь к env-файлу вместо `.env`. |
| `IMAGE_TAG` | CLI/Compose | Тег Docker-образов. |
| `FRONTEND_PORT` | `.env` / Compose | Хостовый порт frontend nginx. По умолчанию `8082`. |
| `WEB_SERVER_HOST` | `.env` | Внутренний хост backend-сервера вебхуков. Обычно `0.0.0.0`. |
| `WEB_SERVER_PORT` | `.env` / Compose | Хостовый порт backend-сервера вебхуков. По умолчанию `8080`. |
| `WEB_SERVER_INTERNAL_PORT` | `.env` / container | Внутренний порт listener-а backend. Compose фиксирует `8080`; при прямом запуске без значения используется `WEB_SERVER_PORT`. |
| `WEBAPP_SERVER_HOST` | `.env` | Внутренний хост Web App API-сервера. Обычно `0.0.0.0`. |
| `WEBAPP_SERVER_PORT` | `.env` | Внутренний порт Web App API-сервера. По умолчанию `8081`. |
| `WEBAPP_API_BASE_URL` | `.env` / frontend | Browser-visible API base для Mini App frontend. Оставляйте `/api`; split frontend/backend настраивается через server-side `WEBAPP_BACKEND_UPSTREAM`. |
| `WEBAPP_BACKEND_UPSTREAM` | frontend env | Куда frontend nginx проксирует `/api`, `/auth`, `/open-app` и Web App assets. По умолчанию `http://backend:8081`; для split можно указать protected backend upstream, private IP/VPN или `http://rathole-server:18081`. |
| `WEBAPP_BACKEND_UPSTREAM_HOST` | frontend env | Host/SNI override для upstream, например `bot.example.com` при `WEBAPP_BACKEND_UPSTREAM=https://bot.example.com`. |
| `MINISHOP_EDGE_TOKEN` | backend/frontend proxy env | Необязательный server-side token для protected WebApp API plane `8081`. Его добавляет frontend nginx/API edge, браузер его не получает. |
| `MINISHOP_EDGE_TOKEN_HEADER` | backend/frontend proxy env | Имя header для edge token. По умолчанию `X-Minishop-Edge-Token`. |
| `FRONTEND_BACKEND_MODE` | install wizard | Информационный режим связи frontend/backend: `same-origin`, `protected-upstream` или `rathole`. |
| `INSTALL_NODE_ROLE` | install wizard | Роль текущего сервера: `full-stack`, `backend-node` или `frontend-node`. |
| `WEBAPP_SERVER_BIND` | split backend node | Host bind для WebApp API plane `8081`, если нужен loopback/private host upstream. Не публикуйте его на `0.0.0.0` без firewall/token. |
| `RATHOLE_IMAGE` | Rathole compose | Образ Rathole, по умолчанию `rapiz1/rathole:v0.5.0`; можно переопределить для другой архитектуры. |
| `RATHOLE_CONTROL_BIND` | Rathole frontend node | Публикуемый control port Rathole server, например `0.0.0.0:2333`. |
| `RATHOLE_CONTROL_REMOTE` | Rathole backend node | Адрес frontend Rathole control port для backend client. |
| `RATHOLE_SERVICE_TOKEN` | Rathole обе стороны | Обязательный token сервиса WebApp API tunnel, одинаковый на frontend и backend servers. |
| `RATHOLE_SERVICE_PORT` | Rathole frontend node | Внутренний service port Rathole server для frontend nginx, по умолчанию `18081`. |
| `POSTGRES_HOST` | Compose | Host PostgreSQL. В штатном Compose задается как `postgres`. |
| `POSTGRES_PORT` | `.env` | Порт PostgreSQL. |
| `DB_POOL_SIZE` | `.env` | Размер async SQLAlchemy pool. |
| `DB_MAX_OVERFLOW` | `.env` | Дополнительные transient DB-соединения сверх pool. |
| `DB_POOL_TIMEOUT_SECONDS` | `.env` | Таймаут ожидания соединения из pool. |
| `DB_POOL_RECYCLE_SECONDS` | `.env` | Период recycling DB-соединений. |
| `REDIS_URL` | Compose | Redis для FSM, кеша, rate-limit, очередей и locks. В Compose задается автоматически. |
| `REDIS_KEY_PREFIX` | `.env` | Префикс Redis-ключей. |
| `TRUSTED_PROXIES` | `.env` | IP/CIDR или `host:имя-сервиса` доверенных обратных прокси. По умолчанию loopback и сервисы frontend, Caddy, Nginx, Angie, Newt, `newt-2`; отсутствующие сервисы игнорируются. Для дополнительного прокси добавьте его адрес или имя к стандартному списку из [настроек безопасности](security.md). |
| `HTTP_BIND` / `HTTPS_BIND` | Caddy/Angie Compose | Адреса публикации Caddy- и Angie-вариантов. |
| `NEWT_ID` / `NEWT_SECRET` | Dev Compose | Доступы Newt в dev-compose. |
| `DEV_POSTGRES_PORT` | Dev Compose | Хостовый порт PostgreSQL единого dev stand для full-stack QA. По умолчанию `6768`. |

## Разработка и проверка качества

Эти переменные предназначены для локального dev stand и CI full-stack QA. Не
включайте их в production `.env`.

| Переменная | Назначение |
| --- | --- |
| `QA_AUTH_ENABLED` | В `APP_RUNTIME_MODE=development|test` возвращает одноразовый email-код в ответе `/api/auth/email/request`, чтобы QA могла пройти обычную верификацию без SMTP. |
| `QA_PAYMENT_ENABLED` | Включает локальный provider `qa` для Mini App платежей в dev/test runtime. |
| `QA_PAYMENT_ADMIN_ONLY_ENABLED` | Делает provider `qa` доступным только администраторам. Обычно `False` в dev stand. |
| `QA_PAYMENT_SECRET` | HMAC-секрет для `/webhook/qa-payment`; тесты подписывают payload через `X-QA-Payment-Signature`. |

`TRUSTED_PROXIES` нужен не только для логов: платежные webhook-обработчики с IP-фильтром
сравнивают allowlist провайдера с client IP после обработки `X-Forwarded-For`. Если внешний
proxy не передает этот заголовок или его IP не входит в `TRUSTED_PROXIES`, backend увидит IP
proxy/Docker gateway и может отклонить валидный webhook. Для Caddy/Angie/Nginx/Newt из
`deploy/examples` дефолта достаточно; в кастомной инфраструктуре добавьте CIDR своего proxy
или сузьте значение до конкретных proxy IP. Если webhook-домен проксируется через Cloudflare,
backend безопасно использует `CF-Connecting-IP`, когда ближайший недоверенный hop принадлежит
официальной сети Cloudflare; добавлять сети Cloudflare в `TRUSTED_PROXIES` не нужно.
Trust-all вариант записывается как
`0.0.0.0/0,::/0`, но он безопасен только если backend не доступен напрямую, а внешний proxy
очищает входящий `X-Forwarded-For`.

## Кеши, rate limits и worker

Обычно эти значения не требуют правки.

Настройки `BACKUP_*` управляют автоматическими бэкапами и восстановлением. Практический сценарий, mount compose-папки и проверки архивов описаны в [разделе про бэкапы](../features/backups.md).

| Переменная | Назначение |
| --- | --- |
| `WEBAPP_ME_CACHE_TTL_SECONDS` | TTL кеша `/api/me`. |
| `WEBAPP_DEVICES_CACHE_TTL_SECONDS` | TTL кеша устройств Web App. |
| `PANEL_USER_CACHE_TTL_SECONDS` | TTL кеша Remnawave `/users/{uuid}`. |
| `PANEL_DEVICES_CACHE_TTL_SECONDS` | TTL кеша устройств пользователя Remnawave. |
| `PANEL_ALL_USERS_CACHE_TTL_SECONDS` | TTL кеша полных сканов пользователей Remnawave. |
| `PANEL_ALL_USERS_PAGE_SIZE` | Размер страницы Remnawave `/users`. |
| `PANEL_ALL_USERS_PAGE_DELAY_SECONDS` | Пауза между страницами при полном скане `/users` (по умолчанию `0.1`). На крупных панелях (100k+ пользователей) это десятки секунд ожидания за синк; можно снизить или выставить `0`, если панель выдерживает более частые запросы. |
| `PANEL_API_TOTAL_TIMEOUT_SECONDS` | Общий timeout запроса к Remnawave API. |
| `PANEL_API_CONNECT_TIMEOUT_SECONDS` | Timeout получения соединения с Remnawave API. |
| `PANEL_API_SOCK_CONNECT_TIMEOUT_SECONDS` | Timeout TCP/TLS-подключения к Remnawave API. |
| `PANEL_API_SOCK_READ_TIMEOUT_SECONDS` | Timeout ожидания данных ответа Remnawave API. |
| `ADMIN_PANEL_STATS_CACHE_TTL_SECONDS` | TTL статистики Remnawave в админке. |
| `ADMIN_DB_STATS_CACHE_TTL_SECONDS` | TTL дорогих DB-агрегатов админки. |
| `ADMIN_USERS_LIST_CACHE_TTL_SECONDS` | TTL списка пользователей админки. |
| `ADMIN_BROADCAST_AUDIENCE_COUNTS_CACHE_TTL_SECONDS` | TTL счетчиков целевых групп рассылки в админке. |
| `PROFILE_SYNC_CACHE_TTL_SECONDS` | Минимальная пауза между sync Telegram-профиля пользователя. |
| `PANEL_SYNC_LIFETIME_TRAFFIC_MIN_INTERVAL_SECONDS` | Минимальная пауза записи lifetime-трафика. |
| `PANEL_SYNC_LIFETIME_TRAFFIC_MIN_DELTA_BYTES` | Дельта lifetime-трафика для более ранней записи. |
| `WEBAPP_RATE_LIMIT_TTL_SECONDS` | Окно Web App rate limit. |
| `WEBAPP_RATE_LIMIT_MAX_REQUESTS` | Количество запросов в окне rate limit. |

Квота операции действует независимо по пользователю и IP (IP: четырёхкратная квота).
Все `/api/` дополнительно имеют общий предел: четырёхкратная квота пользователя и
восьмикратная квота IP. Проверка кодов делит одну квоту между проверкой, применением,
расчётом и созданием платежа, включая подарки. Смена тарифа и опрос платежей имеют
отдельные квоты до обращения к БД. Файлы плагинов и JavaScript темы
(`/api/extensions/assets/…`, `/api/theme-effects/assets/…`) у вошедшего пользователя
считаются отдельно от остальных `/api/`: шестнадцатикратная квота пользователя и
тридцатидвукратная квота IP. Ограничение возвращает `429` и `Retry-After`.
Настроенный, но недоступный Redis возвращает `503` с `Retry-After`; запросы не переходят
незаметно на независимые счётчики процессов. Без `REDIS_URL` доступен ограниченный
по памяти локальный режим для одного процесса; несколько процессов требуют Redis.
| `TELEGRAM_DROP_NON_PRIVATE_UPDATES` | Отбрасывать group/channel Telegram-апдейты до DB-backed middleware. По умолчанию `True`. |
| `TELEGRAM_ANTIFLOOD_ENABLED` | Включает мягкие per-user/per-chat лимиты для экстремального Telegram-флуда. По умолчанию `True`. |
| `TELEGRAM_ANTIFLOOD_WINDOW_SECONDS` | Окно лимитов Telegram антифлуда. По умолчанию `60`. |
| `TELEGRAM_ANTIFLOOD_MAX_UPDATES_PER_WINDOW` | Глобальный лимит Telegram-апдейтов на источник за окно. По умолчанию `180`; `0` отключает лимит. |
| `TELEGRAM_ANTIFLOOD_MESSAGE_MAX_PER_WINDOW` | Лимит Telegram messages на источник за окно. По умолчанию `120`; `0` отключает лимит. |
| `TELEGRAM_ANTIFLOOD_CALLBACK_MAX_PER_WINDOW` | Лимит callback query на источник за окно. По умолчанию `240`; `0` отключает лимит. |
| `TELEGRAM_ANTIFLOOD_INLINE_MAX_PER_WINDOW` | Лимит inline query на источник за окно. По умолчанию `60`; `0` отключает лимит. |
| `TELEGRAM_ANTIFLOOD_START_MAX_PER_WINDOW` | Лимит `/start` на источник за окно. По умолчанию `30`; `0` отключает лимит. |
| `TELEGRAM_ANTIFLOOD_EXPENSIVE_CALLBACK_MAX_PER_WINDOW` | Лимит платежных, trial, promo и account-changing callback за окно. По умолчанию `60`; `0` отключает лимит. |
| `TELEGRAM_ACTION_COOLDOWN_ENABLED` | Дедуплицирует точные повторы платежных и trial callback от того же пользователя. По умолчанию `True`. |
| `TELEGRAM_PAYMENT_CALLBACK_COOLDOWN_SECONDS` | Cooldown точного повтора платежного callback. По умолчанию `20`; `0` отключает cooldown. |
| `TELEGRAM_TRIAL_CALLBACK_COOLDOWN_SECONDS` | Cooldown точного повтора trial callback. По умолчанию `30`; `0` отключает cooldown. |
| `WEBHOOK_QUEUE_NAME` | Redis queue для тяжелой обработки webhook. |
| `WEBHOOK_QUEUE_CONCURRENCY` | Количество worker consumers для webhook queue. |
| `WEBHOOK_QUEUE_MAX_ATTEMPTS` | Максимальное число попыток обработки webhook до переноса в dead-letter queue. По умолчанию `5`. |
| `WEBHOOK_QUEUE_RETRY_BASE_SECONDS` | Начальная задержка экспоненциального retry webhook. По умолчанию `1`. |
| `WEBHOOK_QUEUE_RETRY_MAX_SECONDS` | Максимальная задержка между retry webhook. По умолчанию `30`. |
| `WORKER_PANEL_SYNC_INTERVAL_SECONDS` | Интервал фоновой синхронизации с панелью. |
| `TARIFF_WORKER_LOCK_TTL_SECONDS` | TTL Redis lock для tariff worker. |
| `TARIFF_WORKER_TICK_SECONDS` | Интервал tariff worker. |
| `TARIFF_WORKER_BULK_PANEL_FETCH_THRESHOLD` | Минимум подписок для запроса списка пользователей при полной проверке. По умолчанию `50`. При быстрой проверке премиум-лимита порог равен меньшему из этого значения и `30`. Список запрашивается только для небольшой панели с известным числом пользователей. Значение `0` отключает запрос списка для обеих проверок. |
| `TARIFF_PREMIUM_FAST_TICK_SECONDS` | Интервал быстрой проверки premium-лимита между полными тиками tariff worker. По умолчанию `60`; `0` или значение не меньше `TARIFF_WORKER_TICK_SECONDS` отключает быструю проверку. |
| `TARIFF_PREMIUM_FAST_WATCH_PERCENT` | Процент израсходованного premium-трафика, с которого подписка попадает в быструю проверку. По умолчанию `80`. |
| `TARIFF_PREMIUM_FAST_BATCH_LIMIT` | Максимум подписок в одном быстром тике. По умолчанию `200`, `0` снимает ограничение. |
| `TARIFF_PREMIUM_DROP_CONNECTIONS` | Разрывать живые сессии на premium-нодах после исчерпания premium-лимита. Core выбирает совместимый маршрут автоматически: `POST /api/ip-control/drop-connections` на Remnawave 2.8.1 или `POST /api/connections/drop` на 3.x. По умолчанию `True`. Требует `CAP_NET_ADMIN` у нод Remnawave. |
| `TARIFF_PREMIUM_DROP_CONNECTIONS_COOLDOWN_SECONDS` | Минимальный интервал между разрывами сессий одной подписки. По умолчанию `300`. |
| `BACKUP_ENABLED` | Включает периодические бэкапы в worker-контейнере. По умолчанию `False`. |
| `BACKUP_INTERVAL_SECONDS` | Интервал между бэкапами. По умолчанию `3600`; запуск выравнивается на границу часа: 12:00, 13:00 и т.д. |
| `BACKUP_CHAT_ID` | Telegram chat ID для архивов. Если пусто, используется `LOG_CHAT_ID`. |
| `BACKUP_THREAD_ID` | Topic/thread ID для архивов. Если пусто, используется `LOG_THREAD_ID`. |
| `BACKUP_DIR` | Локальная папка архивов внутри контейнера. По умолчанию `data/backups` в volume `shop-data`. |
| `BACKUP_LOCAL_RETENTION` | Сколько локальных ZIP-архивов хранить после отправки. По умолчанию `100`. |
| `BACKUP_POSTGRES_DUMP_ENABLED` | Добавлять в архив `pg_dump` базы PostgreSQL. |
| `BACKUP_PG_DUMP_PATH` | Путь к `pg_dump` внутри worker-контейнера. |
| `BACKUP_PG_DUMP_TIMEOUT_SECONDS` | Таймаут выполнения `pg_dump`. |
| `BACKUP_PG_RESTORE_PATH` | Путь к `pg_restore` внутри backend-контейнера для восстановления из админки. |
| `BACKUP_PG_RESTORE_TIMEOUT_SECONDS` | Таймаут выполнения `pg_restore`. |
| `BACKUP_COMPOSE_ENABLED` | Добавлять snapshot compose-каталога в архив. Если mount отсутствует, бэкап БД не падает. |
| `BACKUP_COMPOSE_SOURCE_DIR` | Путь внутри контейнера к compose-каталогу. В стандартном compose это `/app/compose-source`. |
| `BACKUP_COMPOSE_RESTORE_DIR` | Куда восстанавливать compose-файлы. Если пусто, используется `BACKUP_COMPOSE_SOURCE_DIR`. |
| `BACKUP_COMPOSE_EXCLUDE_DIRS` | Имена директорий, которые не попадают в compose snapshot. |
| `COMPOSE_BACKUP_SOURCE` | Host-путь, который Docker Compose монтирует как `/app/compose-source`. По умолчанию текущая папка compose-файла. |
| `COMPOSE_RESTORE_MODE` | Режим mount для backend: `rw` позволяет восстанавливать compose-папку из админки, `ro` оставляет только чтение. |

## Общие настройки

Эти поля доступны в админке: **Система -> Настройки**.

| Переменная | Назначение |
| --- | --- |
| `DEFAULT_LANGUAGE` | Язык по умолчанию: `ru` или `en`. |
| `MAINTENANCE_MODE_ENABLED` | По умолчанию `False`. Ручной [режим обслуживания](../troubleshooting/maintenance.md#режим-обслуживания-пользователей) для Telegram-бота и Mini App; переключается в общих настройках админки без перезапуска. Администраторы сохраняют доступ. |
| `DEFAULT_CURRENCY_SYMBOL` | Символ/код валюты в интерфейсе. |
| `SUPPORT_LINK` | Внешняя HTTP(S)-ссылка поддержки; Telegram-формы `@username` и `t.me/username` автоматически приводятся к `https://t.me/username`. |
| `SERVER_STATUS_URL` | Внешняя страница статуса для источника `url`. |
| `PRIVACY_POLICY_URL` | Резервная внешняя ссылка на политику конфиденциальности. Используется, пока в разделе **Система → Настройки → Документы** нет непустого документа с ролью `privacy_policy`. В общих настройках админки не показывается. |
| `USER_AGREEMENT_URL` | Резервная внешняя ссылка на пользовательское соглашение. Используется, пока в разделе **Система → Настройки → Документы** нет непустого документа с ролью `user_agreement`. В общих настройках админки не показывается. |
| `MENU_BUTTONS_JSON` | JSON-массив локализованных пользовательских кнопок. Для Markdown-страницы используйте `kind: "page"` и абсолютный `target`; управляемые документы имеют URL `/<slug>` или `/docs/<slug>` для занятых системных корней. Описание хранения и маршрутов — в [Web App](../features/web-app.md#документы-и-markdown-страницы). |
| `REQUIRED_CHANNEL_ID` | ID обязательного Telegram-канала. Используется для проверки подписки и автоматического получения ссылки кнопки, если бот видит канал. |
| `REQUIRED_CHANNEL_RECHECK_ENABLED` | Повторная проверка членства после первого подтверждения. По умолчанию выключена. Включается в админке: **Настройки → Меню и кнопки → Telegram-бот → Обязательный канал**. |
| `REQUIRED_CHANNEL_VERIFICATION_TTL_SECONDS` | Срок доверия результату проверки в секундах, от 5 до 86400, по умолчанию 900. При повторной проверке истёкший результат обновляется при обращении к боту. |
| `REQUIRED_CHANNEL_LINK` | Необязательная запасная ссылка на обязательный канал (`@username` или invite-link), если ссылку нельзя получить по ID. |
| `START_COMMAND_DESCRIPTION` | Описание `/start` для меню Telegram. |
| `DISABLE_WELCOME_MESSAGE` | Отключить приветствие на `/start`. |
| `REGISTRATION_INVITE_ONLY_ENABLED` | По умолчанию `False`. Если включено, новые публичные регистрации разрешены только по валидной реферальной ссылке; существующие пользователи продолжают входить через Telegram, Web App, email-код, magic-link или пароль. |

### Статус серверов

Функция выключена по умолчанию. Выбирается ровно один источник данных; значение `both` не
поддерживается. Настройка Uptime Kuma, xray-checker, кэша и диагностики описана в
[отдельном руководстве](../features/server-status.md).

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `SERVER_STATUS_ENABLED` | `False` | Включает раздел статуса серверов в Web App. |
| `SERVER_STATUS_SHOW_ON_HOME` | `False` | Дополнительно показывает карточку статуса на главном экране; пункт в настройках доступен независимо от этого флага. |
| `SERVER_STATUS_PROVIDER` | `url` | Источник данных: `url`, `uptime-kuma` или `xray-checker`. |
| `SERVER_STATUS_URL` | пусто | Внешняя страница для источника `url`; встроенные источники её не используют. |
| `SERVER_STATUS_KUMA_URL` | пусто | Полный URL опубликованной страницы Uptime Kuma, например `https://status.example.com/status/default`. Допустим префикс reverse-proxy перед `/status/`, например `/kuma/status/default`; query, fragment и учётные данные запрещены. |
| `SERVER_STATUS_XRAY_CHECKER_URL` | пусто | Базовый URL xray-checker без пути API: для `https://checker.example.com/api/v1/public/proxies` это `https://checker.example.com`. |
| `SERVER_STATUS_CACHE_TTL_SECONDS` | `30` | Срок хранения успешного ответа встроенного источника. |
| `SERVER_STATUS_STALE_TTL_SECONDS` | `300` | Максимальное время выдачи последнего успешного ответа при ошибке источника. |
| `SERVER_STATUS_TIMEOUT_SECONDS` | `5` | Предельное время ожидания внешнего HTTP-запроса в секундах. |

## Remnawave

Эти поля стоит держать в `.env` как базовую конфигурацию интеграции с панелью. Они также доступны в админке, чтобы можно было быстро поправить доступы или временно переопределить их без ручного редактирования файла и перезапуска.

| Переменная | Назначение |
| --- | --- |
| `PANEL_API_URL` | URL API для запросов backend и worker, например `http://remnawave:3000/api` в общей Docker-сети или `https://panel.example.com/api`. |
| `PANEL_PUBLIC_URL` | Адрес панели для браузера администратора, например `https://panel.example.com`. Используется в ссылке на карточку пользователя Remnawave 3.x; допускаются префикс пути и окончание `/api`. Если пусто, ссылка строится из `PANEL_API_URL` для совместимости с существующими установками. |
| `PANEL_API_KEY` | API-ключ панели. |
| `PANEL_API_COOKIE` | Необязательное содержимое Cookie header (`name=value`) для панелей, защищённых `eGamesAPI/remnawave-reverse-proxy`. Install wizard также принимает строку `Cookie:`/`Set-Cookie:` или полный eGames access URL с одной query-парой и сохраняет каноническое значение. Cookie не заменяет `PANEL_API_KEY`. |
| `APP_RUNTIME_MODE` | Профиль запуска: `production`, `development`, `staging`, `test`. |
| `PANEL_WRITE_MODE` | `auto`, `live` или `dry_run`. В `dry_run` приложение читает живую Remnawave Panel, но мутации пользователей только валидируются и логируются. `auto` включает dry-run для `development`/`test`, а в production остается live. |
| `PANEL_DRY_RUN_VALIDATE_REMOTE` | При dry-run проверять ссылки на panel users/internal squads через live `GET`. |
| `PANEL_DRY_RUN_SYNTHETIC_CREATE` | При dry-run возвращать синтетического panel user на попытку `POST /users`, чтобы dev-цепочки могли завершиться в локальной БД. |
| `PANEL_WEBHOOK_SECRET` | Секрет проверки Remnawave webhook. Задайте его в Remnawave Panel и вставьте то же значение сюда или в админку. |
| `USER_SQUAD_UUIDS` | Internal Squads по умолчанию для legacy-режима без JSON-каталога. |
| `USER_EXTERNAL_SQUAD_UUID` | Необязательный External Squad. |
| `USER_TRAFFIC_LIMIT_GB` | Legacy-лимит трафика пользователя. |
| `USER_TRAFFIC_STRATEGY` | Legacy-стратегия лимита трафика. |
| `USER_HWID_DEVICE_LIMIT` | Legacy-лимит HWID-устройств по умолчанию. |

Для панели в общей Docker-сети можно задать `PANEL_API_URL=http://remnawave:3000/api`
и `PANEL_PUBLIC_URL=https://panel.example.com`. При выборе общей сети в
[мастере установки](../getting-started/deployment.md#что-спрашивает-install-wizard)
`PANEL_DOCKER_NETWORK` хранит имя внешней сети для `docker-compose.panel-network.yml`.
Контейнеры backend и worker должны иметь
доступ к внутреннему адресу. Публичный URL не меняет API-ключи, Cookie, вебхуки или
адрес подписки, полученный от панели; параметры доступа eGames остаются в `PANEL_API_COOKIE`.

Install wizard предлагает оба адреса отдельно: внутренний API берётся из текущего `.env`,
Remnashop/Bedolaga или конфигурации Remnawave, а адрес браузера — из `FRONT_END_DOMAIN` /
`REMNAWAVE_PANEL_URL` панели либо публичного адреса API старого бота. Имена Docker-сервисов
и частные адреса API автоматически не подставляются как публичный URL. Уже заданный
`PANEL_PUBLIC_URL` сохраняется при повторной настройке и переносе Bedolaga.
| `HWID_DEVICE_TRAFFIC_BONUS_GB` | Устаревший fallback для активных HWID-докупок, созданных до появления снимка бонуса пакета. Новые бонусы настраиваются полем `traffic_bonus_gb` в `tariffs[].hwid_device_packages`; в админке глобальное поле скрыто. |

В Remnawave Panel поле `WEBHOOK_URL` должно указывать на публичный Minishop webhook: `WEBHOOK_BASE_URL` + `/webhook/panel`. Если публичный домен приложения `https://app.example.com`, итоговый адрес будет `https://app.example.com/webhook/panel`.

### Каналы пользовательских уведомлений

В **Система -> Настройки -> Уведомления -> Клиентам** находится матрица
автоматических уведомлений. Для каждой категории отдельно выбираются Telegram и email. Когда
выключены оба канала категории, уведомления этой категории не отправляются.

Если включён `USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED`, выбранный канал можно заменить
единственным другим доступным каналом пользователя: например, email-only пользователь получит
письмо, когда в категории выбран только Telegram. Если выбранный канал доступен, сообщение не
дублируется в выключенный канал. Временная ошибка отправки не считается недоступностью и не
запускает fallback.

| Переменная | Назначение |
| --- | --- |
| `USER_NOTIFICATION_PREFERENCES_ENABLED` | Разрешает пользователям управлять каналами уведомлений в ЛК и по ссылке из писем. По умолчанию `True`. |
| `USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED` | Использовать единственный другой привязанный канал, когда выбранный канал пользователю недоступен. По умолчанию `True`. |
| `USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED`, `USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED` | Каналы уведомлений об успешных и неуспешных платежах. |
| `SUBSCRIPTION_NOTIFICATIONS_ENABLED`, `SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED` | Telegram и email для уведомлений жизненного цикла подписки. |
| `USER_NOTIFICATION_TRAFFIC_TELEGRAM_ENABLED`, `USER_NOTIFICATION_TRAFFIC_EMAIL_ENABLED` | Каналы предупреждений, исчерпания и сброса трафика. |
| `USER_NOTIFICATION_DEVICES_TELEGRAM_ENABLED`, `USER_NOTIFICATION_DEVICES_EMAIL_ENABLED` | Каналы уведомлений о покупках и продлении HWID-устройств. |
| `USER_NOTIFICATION_DEVICE_ACTIVITY_TELEGRAM_ENABLED`, `USER_NOTIFICATION_DEVICE_ACTIVITY_EMAIL_ENABLED` | Каналы уведомлений о новом HWID-устройстве из webhook `user_hwid_devices.added`. |
| `USER_NOTIFICATION_DEVICE_LIMIT_TELEGRAM_ENABLED`, `USER_NOTIFICATION_DEVICE_LIMIT_EMAIL_ENABLED` | Каналы уведомлений о занятом последнем месте для HWID-устройства. |
| `TORRENT_BLOCKER_TELEGRAM_NOTIFICATIONS_ENABLED`, `TORRENT_BLOCKER_EMAIL_NOTIFICATIONS_ENABLED` | Каналы уведомлений об ограничениях Torrent Blocker. Общий opt-in остаётся отдельным. |
| `USER_NOTIFICATION_SUPPORT_TELEGRAM_ENABLED`, `USER_NOTIFICATION_SUPPORT_EMAIL_ENABLED` | Каналы ответов и изменения статуса обращений пользователя. |
| `USER_NOTIFICATION_REFERRALS_TELEGRAM_ENABLED`, `USER_NOTIFICATION_REFERRALS_EMAIL_ENABLED` | Каналы уведомлений о реферальных бонусах. |

### Уведомления Torrent Blocker

Для Remnawave Panel 2.7+ Minishop принимает событие `torrent_blocker.report` через тот же
подписанный `/webhook/panel`. Функция по умолчанию выключена и настраивается в админке:
**Система -> Настройки -> Уведомления -> Клиентам -> Торренты**.

Само событие появится только при полностью настроенном Node Plugin: Remnawave Panel и Node 2.7+,
Xray-Core 26.3.27+, `NET_ADMIN`, nftables, корректный sniffing и включённый Torrent Blocker.
Также проверьте, что webhook-канал `torrent_blocker.report` не отключён в конфигурации уведомлений
панели. Подробный список проверок: [уведомления](../features/notifications.md#блокировка-торрентов-torrent-blocker).

| Переменная | Назначение |
| --- | --- |
| `TORRENT_BLOCKER_NOTIFICATIONS_ENABLED` | Общий переключатель пользовательских уведомлений. По умолчанию `False`. |
| `TORRENT_BLOCKER_TELEGRAM_NOTIFICATIONS_ENABLED` | Отправлять уведомления на привязанный Telegram. По умолчанию `True`. |
| `TORRENT_BLOCKER_EMAIL_NOTIFICATIONS_ENABLED` | Дублировать уведомления на привязанный email при настроенном SMTP. По умолчанию `False`. |
| `TORRENT_BLOCKER_NOTIFICATION_COOLDOWN_SECONDS` | Пауза между повторными уведомлениями одному пользователю в одном канале. По умолчанию `3600`; `0` отключает cooldown; максимум — `31536000` секунд. |
| `TORRENT_BLOCKER_NOTIFICATION_INCLUDE_IP` | Показывать проверенный заблокированный IP в тексте уведомления. По умолчанию `False`. |

## Веб-приложение, внешний вид и Telegram Login

Часть внешнего вида (`WEBAPP_PRIMARY_COLOR`, `WEBAPP_LOGO_*`, `WEBAPP_FAVICON_*`) сохранена для совместимости, но env-значения этих полей игнорируются при загрузке. Настраивайте их в **Админка -> Настройки -> Внешний вид**.

Практическая настройка Mini App вынесена в [веб-приложение](../features/web-app.md), а все
варианты авторизации — в раздел [«Способы входа»](../features/login-methods.md).

| Переменная | Где менять | Назначение |
| --- | --- | --- |
| `WEBAPP_ENABLED` | `.env` / админка | Включает Web App. Если `False`, пользовательский Web App и админка недоступны до включения через `.env` и рестарта. |
| `SUBSCRIPTION_MINI_APP_URL` | `.env` / админка | Публичный HTTPS URL Mini App/frontend, например `https://app.domain.com/`. Используется в Telegram-кнопках, реферальных ссылках, входе по email и настройках BotFather Mini App. Не указывайте здесь `/api` или webhook-пути. |
| `WEBAPP_API_BASE_URL` | `.env` | Browser-visible API base для `/bootstrap`, `/me`, платежей и админки. Оставьте `/api`; полный backend URL в браузер не передается. |
| `WEBAPP_BACKEND_UPSTREAM` | frontend env | Server-side upstream frontend nginx для `/api`, `/auth`, `/open-app` и Web App assets. |
| `WEBAPP_BACKEND_UPSTREAM_HOST` | frontend env | Host/SNI override для HTTPS upstream. |
| `MINISHOP_EDGE_TOKEN` | `.env` / frontend env | Server-side shared secret для protected upstream. Backend требует header только на WebApp API plane `8081`; frontend nginx добавляет header к upstream-запросам. |
| `MINISHOP_EDGE_TOKEN_HEADER` | `.env` / frontend env | Header edge-token, по умолчанию `X-Minishop-Edge-Token`. |
| `SUBSCRIPTION_GUIDES_ENABLED` | `.env` / админка | Включает встроенные инструкции установки в Web App. По умолчанию `True`; если конфиг недоступен или невалиден, кнопка подключения открывает обычную финальную ссылку подписки. |
| `SUBSCRIPTION_GATEWAY_ENABLED` | `.env` / админка | Разрешает приложениям получать и обновлять подписку через публичную ссылку `/s/<token>`. По умолчанию `True`; переключатель находится в разделе «Инструкции подключения». Если выключить, страница инструкции продолжит работать, но приложение не получит профиль. |
| `SUBSCRIPTION_LINK_MODE` | `.env` / админка | Выбирает выдаваемую ссылку: `panel` (по умолчанию) или `minishop` для `/s/<token>`. В разделе «Инструкции подключения» переключатель «Использовать встроенную в Minishop ссылку подписки» включает режим `minishop` для бота и инструкций по установке. Для работы ссылки шлюз `SUBSCRIPTION_GATEWAY_ENABLED` должен быть включён. |
| `SUBSCRIPTION_GUIDES_BOT_MENU_ENABLED` | `.env` / админка | Включает открытие Mini App `/install` из кнопок бота и показ публичной ссылки инструкции `/s/<token>`. По умолчанию `True`; если выключить, бот ведет на финальную Remnawave Subscription Page. |
| `SUBSCRIPTION_PAGE_CONFIG_PANEL_ENABLED` | `.env` / админка | Читать Remnawave Subscription Page config из панели для встроенных инструкций. По умолчанию `True`; для активной подписки сначала используется resolved config по `shortUuid`, включая настройки External Squad, затем default config панели. |
| `SUBSCRIPTION_PAGE_CONFIG_JSON_OVERRIDE_ENABLED` | `.env` / админка | Включает использование JSON из поля `SUBSCRIPTION_PAGE_CONFIG_JSON` вместо конфига панели. По умолчанию `False`. |
| `SUBSCRIPTION_PAGE_CONFIG_PATH` | `.env` / админка | Резервный путь к локальному JSON-конфигу Remnawave Subscription Page v1, если конфиг панели выключен или недоступен. По умолчанию `data/subpage-config/multiapp.json`; файл не создается автоматически. |
| `SUBSCRIPTION_PAGE_CONFIG_JSON` | Админка | Опциональное JSON-переопределение Remnawave Subscription Page v1. Применяется только при включенном `SUBSCRIPTION_PAGE_CONFIG_JSON_OVERRIDE_ENABLED`; backend валидирует JSON при сохранении. |
| `WEBAPP_TITLE` | Админка | Заголовок Web App. |
| `WEBAPP_ADMIN_ON_START` | `.env` / админка → Основное | Открывать админ-панель при обычном запуске Web App аккаунтом с ролью `owner` или `admin`. По умолчанию `True`. |
| `WEBAPP_THEMES_DIR` | `.env` | Папка с темами, обычно `data/themes`. [Что в ней лежит](../features/webapp-themes.md#хранение-и-резервные-копии). |
| `WEBAPP_DEFAULT_THEME` | `.env` / админка | Ключ активной темы. Действует, пока тему не выбрали в админке: этот выбор сильнее `.env`. |
| `WEBAPP_SESSION_TTL_SECONDS` | `.env` / админка → Основное | Время жизни Web App-сессии в секундах. По умолчанию 2592000 (30 дней). |
| `WEBAPP_AUTH_MAX_AGE_SECONDS` | `.env` | Максимальный возраст Telegram Mini Apps `initData`. |
| `WEBAPP_LOGIN_TOKEN_TTL_SECONDS` | `.env` | TTL ссылки внешнего логина. |
| `WEBAPP_COMPACT_LOGIN_ENABLED` | `.env` / админка → Вход и регистрация | Показывать способы входа компактными значками, если доступно более одного способа. По умолчанию `True`. |
| `TELEGRAM_OAUTH_CLIENT_ID` | `.env` | Идентификатор клиента Telegram OAuth / OpenID Connect. Если пусто, берется bot ID из `BOT_TOKEN`. |
| `TELEGRAM_OAUTH_CLIENT_SECRET` | `.env` | Секрет клиента Telegram OAuth / OpenID Connect. |
| `TELEGRAM_OAUTH_REQUEST_ACCESS` | `.env` | Дополнительные разрешения, например `write`. |
| `TELEGRAM_OAUTH_USE_BOT_PROXY` | `.env` | Разрешить server-side OAuth token/JWKS запросам автоматически использовать настроенный `TELEGRAM_BOT_PROXY_URL`. По умолчанию `True`; браузерный redirect не проксируется. |
| `TELEGRAM_LOGIN_ENABLED` | Админка | Показывать вход через Telegram. |
| `TELEGRAM_LOGIN_RECOMMENDED` | `.env` / админка | Показывать индикатор внимания, пока пользователь не привяжет Telegram. По умолчанию `True`. |
| `TELEGRAM_LOGIN_WIDE_BUTTON` | `.env` / админка | Оставлять широкую кнопку Telegram при компактном входе. По умолчанию `False`. |
| `EMAIL_LOGIN_ENABLED` | Админка | Показывать вход по email при настроенном SMTP. |
| `EMAIL_LOGIN_RECOMMENDED` | `.env` / админка | Показывать индикатор внимания, пока пользователь не привяжет email. По умолчанию `True`. |
| `EMAIL_LOGIN_WIDE_BUTTON` | `.env` / админка | Сразу показывать форму email при компактном входе. По умолчанию `True`. |
| `EMAIL_ADDRESS_CHANGE_ENABLED` | Админка | Разрешить пользователям менять основной email после подтверждения текущего и нового адресов. По умолчанию включено. |
| `GOOGLE_OIDC_ENABLED` | Админка | Включить Google OIDC. Требует client ID и client secret. |
| `GOOGLE_LOGIN_RECOMMENDED` | `.env` / админка | Показывать индикатор внимания, пока пользователь не привяжет Google. По умолчанию `True`. |
| `GOOGLE_LOGIN_WIDE_BUTTON` | `.env` / админка | Оставлять широкую кнопку Google при компактном входе. По умолчанию `False`. |
| `GOOGLE_OIDC_CLIENT_ID` | Админка | Client ID OAuth 2.0 Web application из Google Cloud. |
| `GOOGLE_OIDC_CLIENT_SECRET` | Админка | Секрет Google OAuth-клиента. |
| `YANDEX_OIDC_ENABLED` | Админка | Включить вход через Yandex ID. Требует client ID и client secret. |
| `YANDEX_LOGIN_RECOMMENDED` | `.env` / админка | Показывать индикатор внимания, пока пользователь не привяжет Yandex ID. По умолчанию `True`. |
| `YANDEX_LOGIN_WIDE_BUTTON` | `.env` / админка | Оставлять широкую кнопку Яндекса при компактном входе. По умолчанию `False`. |
| `YANDEX_OIDC_CLIENT_ID` | Админка | ID приложения для авторизации пользователей в Yandex OAuth. |
| `YANDEX_OIDC_CLIENT_SECRET` | Админка | Секрет приложения Yandex OAuth. |
| `DISCORD_OIDC_ENABLED` | Админка | Включить вход через Discord. Требует client ID и client secret. |
| `DISCORD_LOGIN_RECOMMENDED` | `.env` / админка | Показывать индикатор внимания, пока пользователь не привяжет Discord. По умолчанию `True`. |
| `DISCORD_LOGIN_WIDE_BUTTON` | `.env` / админка | Оставлять широкую кнопку Discord при компактном входе. По умолчанию `False`. |
| `DISCORD_OIDC_CLIENT_ID` | Админка | Application ID из Discord Developer Portal. |
| `DISCORD_OIDC_CLIENT_SECRET` | Админка | Client secret приложения Discord. |
| `PASSKEY_LOGIN_ENABLED` | Админка | Включить регистрацию и вход с passkey/WebAuthn. |
| `PASSKEY_LOGIN_RECOMMENDED` | `.env` / админка | Показывать индикатор внимания, пока пользователь не добавит passkey. По умолчанию `True`. |
| `PASSKEY_LOGIN_WIDE_BUTTON` | `.env` / админка | Оставлять широкую кнопку passkey при компактном входе. По умолчанию `False`. |
| `QR_LOGIN_ENABLED` | `.env` / админка | Вход по QR-коду: браузер показывает QR-код, а устройство, где пользователь уже вошёл, сканирует его и подтверждает вход числом с экрана. Новому устройству не нужен доступ к Telegram. По умолчанию `False`. |
| `QR_LOGIN_WIDE_BUTTON` | `.env` / админка | Оставлять широкую кнопку входа по QR-коду при компактном входе. По умолчанию `False`. |
| `PASSKEY_RP_ID` | Админка | Домен Relying Party без схемы, порта и пути. По умолчанию берётся из публичного Web App URL. |
| `PASSKEY_RP_NAME` | Админка | Имя сервиса, показываемое при создании ключа доступа. |
| `PASSKEY_ORIGINS` | Админка | Разрешённые HTTPS origins через запятую. |
| `PASSKEY_CHALLENGE_TTL_SECONDS` | Админка | Время жизни одноразового WebAuthn challenge. |
| `WEBAPP_PRIMARY_COLOR` | Админка | Устаревшее env-поле, игнорируется. |
| `WEBAPP_LOGO_URL` | Админка | Устаревшее env-поле, игнорируется. |
| `WEBAPP_FAVICON_USE_CUSTOM` | Админка | Устаревшее env-поле, игнорируется. |
| `WEBAPP_FAVICON_URL` | Админка | Устаревшее env-поле, игнорируется. |
| `WEBAPP_LOGO_FAVICON_URL` | Админка | Устаревшее env-поле, игнорируется. |

Инструкции установки совместимы с Remnawave Subscription Page v1 config: `version`, `locales`, `brandingSettings`, `uiConfig`, `baseSettings`, `baseTranslations`, `svgLibrary` и `platforms`. Текстовые поля рендерятся как текст, а SVG из `svgLibrary` проходит санитарную проверку перед отдачей в Web App.

Callback URL, настройка Google/Yandex, требования passkey, правила объединения аккаунтов и связь
основного email с полем пользователя в Remnawave Panel описаны в
[разделе «Способы входа»](../features/login-methods.md).

## SMTP и вход по email

Вход по email появляется только если заполнены `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` и `SMTP_FROM_EMAIL`.

Практический сценарий настройки SMTP, magic link и парольного входа описан в разделе
[«Способы входа»](../features/login-methods.md#общая-настройка-email).

| Переменная | Назначение |
| --- | --- |
| `SMTP_HOST` | SMTP host. |
| `SMTP_PORT` | Основной SMTP port. |
| `SMTP_FALLBACK_PORTS` | Резервные порты через запятую. |
| `SMTP_TIMEOUT_SECONDS` | Таймаут SMTP-попытки. |
| `SMTP_USERNAME` | SMTP login. |
| `SMTP_PASSWORD` | SMTP-пароль или API-ключ. |
| `SMTP_FROM_EMAIL` | Подтвержденный адрес отправителя. |
| `SMTP_FROM_NAME` | Имя отправителя. |
| `SMTP_STARTTLS` | Использовать STARTTLS. |
| `SMTP_USE_SSL` | Использовать SSL-wrapper. |
| `EMAIL_CODE_TTL_SECONDS` | TTL email-кода. |
| `EMAIL_CODE_RESEND_SECONDS` | Пауза перед повторной отправкой. |
| `EMAIL_CODE_MAX_ATTEMPTS` | Максимум попыток ввода кода. |
| `BRUTE_FORCE_MAX_FAILURES` | Количество ошибок до временной блокировки. |
| `BRUTE_FORCE_WINDOW_SECONDS` | Окно учета ошибок. |
| `BRUTE_FORCE_LOCK_SECONDS` | Длительность блокировки. |

## Платежи

Все включатели, секреты и настройки отображения провайдеров доступны в админке: **Система -> Настройки -> Приём оплаты**.

| Переменная | Назначение |
| --- | --- |
| `PAYMENT_METHODS_ORDER` | Порядок способов оплаты в выпадающем списке или отдельных кнопках. Для Platega доступны `platega_sbp`, `platega_card`, `platega_crypto`, `platega_international`, `platega_all_methods`, `platega_subscription`; legacy-значение `platega` разворачивается во все варианты. Для RollyPay: `rollypay`, `rollypay_sbp`, `rollypay_card`, `rollypay_international`, `rollypay_crypto`, `rollypay_subscription`. |
| `PAYMENT_METHODS_DISPLAY_MODE` | Представление способов оплаты в Mini App: компактный `dropdown` (по умолчанию) или отдельные `buttons`. Действует в «Классическом» оформлении; в остальных шаблонах вид задаёт блок «Способ оплаты». В админке: **Настройки → Внешний вид → Оформление покупки**. |
| `WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT` | Сразу раскрывать ползунки докупок в «Классическом» оформлении. По умолчанию `false`. |
| `WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED` | Плавно менять цифры в «Классическом» оформлении. По умолчанию `true`. В других [шаблонах](../features/checkout-layouts.md#настройки-классического) оба параметра задаются отдельно. |
| `SUBSCRIPTION_DAYS_DEVICES_ENABLED` | Докупка устройств за дни оплаченной подписки. По умолчанию `False`; в админке: **Платежи → Оплата днями подписки**. |
| `SUBSCRIPTION_DAYS_TRAFFIC_ENABLED` | Докупка обычного и премиум-трафика за дни оплаченной подписки. По умолчанию `False`. |
| `SUBSCRIPTION_DAYS_MIN_REMAINING` | Минимальный остаток срока после докупки: от 1 до 3650 дней, по умолчанию `1`. См. [правила оплаты днями](../features/payments.md#оплата-докупок-днями-подписки). |
| `SUBSCRIPTION_PURCHASE_DESCRIPTION_ENABLED` | Показывать описание подписки при покупке и продлении в Mini App и боте. Место в Mini App задаёт [шаблон оформления](../features/checkout-layouts.md). В админке: **Настройки → Внешний вид → Оформление покупки**. |
| `SUBSCRIPTION_PURCHASE_DESCRIPTION_RU` / `SUBSCRIPTION_PURCHASE_DESCRIPTION_EN` | Локализованное описание подписки. |
| `PAYMENT_REQUEST_TIMEOUT_SECONDS` | Таймаут одного запроса сервера к платёжному провайдеру в секундах. По умолчанию `20`. При создании платежа Mini App ждёт ответа сервера до 45 секунд, включая проверку предыдущего счёта. Увеличение этой настройки не продлевает ожидание в Mini App. |
| `PAYMENT_FAILURE_NOTIFICATION_GRACE_SECONDS` | Задержка уведомления о неуспешной оплате. По умолчанию `300`: успешная повторная оплата за это время подавляет устаревшие ошибки; `0` отключает задержку. |
| `USER_BALANCE_ENABLED` | Включает пользовательский баланс, его пополнение и оплату покупок. Настраивается в **Общие → Баланс пользователя**. |
| `USER_BALANCE_RECURRING_ENABLED` | Разрешает автопродление с доступного личного или партнёрского баланса. Для `trial` и `admin` автоматически планирует самый короткий платный период, если его покрывает личный кошелёк и пользователь не отключал продление. По умолчанию `True`. |
| `USER_BALANCE_CURRENCY` | Валюта обычного и конвертируемого партнёрского баланса; пустое значение наследует `DEFAULT_CURRENCY_SYMBOL`. |
| `USER_BALANCE_TOPUP_MIN_AMOUNT` / `USER_BALANCE_TOPUP_MAX_AMOUNT` | Допустимый диапазон одного пополнения. Максимум не может быть меньше минимума. |
| `USER_BALANCE_TOPUP_PRESETS` | JSON-массив быстрых сумм пополнения, например `[500, 1000, 2000, 5000]`. |
| `PAYMENT_<METHOD>_WEBAPP_LABEL_RU` / `PAYMENT_<METHOD>_WEBAPP_LABEL_EN` | Текст кнопки провайдера в Web App. |
| `PAYMENT_<METHOD>_WEBAPP_ICON` | Lucide-иконка кнопки в Web App, `provider-logo` (логотип Stripe или YooKassa) или картинка медиатеки: `/api/checkout-layouts/assets/<sha256>.<png\|jpg\|webp\|svg>`. |
| `PAYMENT_<METHOD>_TELEGRAM_LABEL_RU` / `PAYMENT_<METHOD>_TELEGRAM_LABEL_EN` | Текст кнопки в Telegram. |
| `PAYMENT_<METHOD>_TELEGRAM_EMOJI` | Emoji кнопки в Telegram. |
| `STARS_ENABLED` | Включает Telegram Stars. |
| `STARS_RUB_PER_STAR` | Рублей за одну звезду. Положительное значение включает расчёт цен из RUB с округлением вверх, `0` по умолчанию сохраняет ручные цены Stars. |
| `YOOKASSA_ENABLED` | Включает YooKassa. |
| `FREEKASSA_ENABLED` | Включает FreeKassa. |
| `PLATEGA_ENABLED` | Включает Platega. |
| `PLATEGA_SBP_ENABLED` / `PLATEGA_CARD_ENABLED` / `PLATEGA_CRYPTO_ENABLED` | Отдельные кнопки СБП/карты/крипто Platega. |
| `PLATEGA_INTERNATIONAL_ENABLED` | Кнопка международных карт (`paymentMethod: 12` по умолчанию). |
| `PLATEGA_ALL_METHODS_ENABLED` | Единая ссылка Platega, где плательщик сам выбирает способ оплаты. |
| `PLATEGA_SUBSCRIPTION_ENABLED` | Кнопка рекуррентной СБП-подписки Platega. |
| `ROLLYPAY_ENABLED` | Включает общий сервис RollyPay. |
| `ROLLYPAY_ALL_METHODS_ENABLED` / `ROLLYPAY_SBP_ENABLED` / `ROLLYPAY_CARD_ENABLED` | Hosted-выбор метода и отдельные кнопки СБП/карты RollyPay. |
| `ROLLYPAY_INTERNATIONAL_ENABLED` / `ROLLYPAY_CRYPTO_ENABLED` | Кнопки зарубежной карты и криптовалюты RollyPay. |
| `ROLLYPAY_SUBSCRIPTION_ENABLED` | Регулярная СБП-подписка RollyPay для периодов 1, 3 и 12 месяцев. |
| `SEVERPAY_ENABLED` | Включает SeverPay. |
| `WATA_ENABLED` | Включает Wata. |
| `CRYPTOPAY_ENABLED` | Включает CryptoPay. |
| `HELEKET_ENABLED` | Включает Heleket. |
| `OXAPAY_ENABLED` | Включает OxaPay Generate Invoice. |
| `PAYKILLA_ENABLED` | Включает PayKilla. |
| `LAVA_ENABLED` | Включает LAVA. |
| `PALLY_ENABLED` | Включает Pally / PayPalych. |
| `CLOUDPAYMENTS_ENABLED` | Включает CloudPayments. |
| `OVERPAY_ENABLED` | Включает Overpay. |
| `TRIBUTE_ENABLED` | Включает платежи Tribute через Shop API и/или Creator fallback. |

Конкретные ключи отображения:

```text
PAYMENT_YOOKASSA_WEBAPP_LABEL_RU
PAYMENT_YOOKASSA_WEBAPP_LABEL_EN
PAYMENT_YOOKASSA_WEBAPP_ICON
PAYMENT_YOOKASSA_TELEGRAM_LABEL_RU
PAYMENT_YOOKASSA_TELEGRAM_LABEL_EN
PAYMENT_YOOKASSA_TELEGRAM_EMOJI
PAYMENT_FREEKASSA_WEBAPP_LABEL_RU
PAYMENT_FREEKASSA_WEBAPP_LABEL_EN
PAYMENT_FREEKASSA_WEBAPP_ICON
PAYMENT_FREEKASSA_TELEGRAM_LABEL_RU
PAYMENT_FREEKASSA_TELEGRAM_LABEL_EN
PAYMENT_FREEKASSA_TELEGRAM_EMOJI
PAYMENT_PLATEGA_SBP_WEBAPP_LABEL_RU
PAYMENT_PLATEGA_SBP_WEBAPP_LABEL_EN
PAYMENT_PLATEGA_SBP_WEBAPP_ICON
PAYMENT_PLATEGA_SBP_TELEGRAM_LABEL_RU
PAYMENT_PLATEGA_SBP_TELEGRAM_LABEL_EN
PAYMENT_PLATEGA_SBP_TELEGRAM_EMOJI
PAYMENT_PLATEGA_CARD_WEBAPP_LABEL_RU
PAYMENT_PLATEGA_CARD_WEBAPP_LABEL_EN
PAYMENT_PLATEGA_CARD_WEBAPP_ICON
PAYMENT_PLATEGA_CARD_TELEGRAM_LABEL_RU
PAYMENT_PLATEGA_CARD_TELEGRAM_LABEL_EN
PAYMENT_PLATEGA_CARD_TELEGRAM_EMOJI
PAYMENT_PLATEGA_CRYPTO_WEBAPP_LABEL_RU
PAYMENT_PLATEGA_CRYPTO_WEBAPP_LABEL_EN
PAYMENT_PLATEGA_CRYPTO_WEBAPP_ICON
PAYMENT_PLATEGA_CRYPTO_TELEGRAM_LABEL_RU
PAYMENT_PLATEGA_CRYPTO_TELEGRAM_LABEL_EN
PAYMENT_PLATEGA_CRYPTO_TELEGRAM_EMOJI
PAYMENT_PLATEGA_INTERNATIONAL_WEBAPP_LABEL_RU
PAYMENT_PLATEGA_INTERNATIONAL_WEBAPP_LABEL_EN
PAYMENT_PLATEGA_INTERNATIONAL_WEBAPP_ICON
PAYMENT_PLATEGA_INTERNATIONAL_TELEGRAM_LABEL_RU
PAYMENT_PLATEGA_INTERNATIONAL_TELEGRAM_LABEL_EN
PAYMENT_PLATEGA_INTERNATIONAL_TELEGRAM_EMOJI
PAYMENT_PLATEGA_ALL_METHODS_WEBAPP_LABEL_RU
PAYMENT_PLATEGA_ALL_METHODS_WEBAPP_LABEL_EN
PAYMENT_PLATEGA_ALL_METHODS_WEBAPP_ICON
PAYMENT_PLATEGA_ALL_METHODS_TELEGRAM_LABEL_RU
PAYMENT_PLATEGA_ALL_METHODS_TELEGRAM_LABEL_EN
PAYMENT_PLATEGA_ALL_METHODS_TELEGRAM_EMOJI
PAYMENT_PLATEGA_SUBSCRIPTION_WEBAPP_LABEL_RU
PAYMENT_PLATEGA_SUBSCRIPTION_WEBAPP_LABEL_EN
PAYMENT_PLATEGA_SUBSCRIPTION_WEBAPP_ICON
PAYMENT_PLATEGA_SUBSCRIPTION_TELEGRAM_LABEL_RU
PAYMENT_PLATEGA_SUBSCRIPTION_TELEGRAM_LABEL_EN
PAYMENT_PLATEGA_SUBSCRIPTION_TELEGRAM_EMOJI
PAYMENT_SEVERPAY_WEBAPP_LABEL_RU
PAYMENT_SEVERPAY_WEBAPP_LABEL_EN
PAYMENT_SEVERPAY_WEBAPP_ICON
PAYMENT_SEVERPAY_TELEGRAM_LABEL_RU
PAYMENT_SEVERPAY_TELEGRAM_LABEL_EN
PAYMENT_SEVERPAY_TELEGRAM_EMOJI
PAYMENT_WATA_WEBAPP_LABEL_RU
PAYMENT_WATA_WEBAPP_LABEL_EN
PAYMENT_WATA_WEBAPP_ICON
PAYMENT_WATA_TELEGRAM_LABEL_RU
PAYMENT_WATA_TELEGRAM_LABEL_EN
PAYMENT_WATA_TELEGRAM_EMOJI
PAYMENT_STARS_WEBAPP_LABEL_RU
PAYMENT_STARS_WEBAPP_LABEL_EN
PAYMENT_STARS_WEBAPP_ICON
PAYMENT_STARS_TELEGRAM_LABEL_RU
PAYMENT_STARS_TELEGRAM_LABEL_EN
PAYMENT_STARS_TELEGRAM_EMOJI
PAYMENT_CRYPTOPAY_WEBAPP_LABEL_RU
PAYMENT_CRYPTOPAY_WEBAPP_LABEL_EN
PAYMENT_CRYPTOPAY_WEBAPP_ICON
PAYMENT_CRYPTOPAY_TELEGRAM_LABEL_RU
PAYMENT_CRYPTOPAY_TELEGRAM_LABEL_EN
PAYMENT_CRYPTOPAY_TELEGRAM_EMOJI
PAYMENT_HELEKET_WEBAPP_LABEL_RU
PAYMENT_HELEKET_WEBAPP_LABEL_EN
PAYMENT_HELEKET_WEBAPP_ICON
PAYMENT_HELEKET_TELEGRAM_LABEL_RU
PAYMENT_HELEKET_TELEGRAM_LABEL_EN
PAYMENT_HELEKET_TELEGRAM_EMOJI
PAYMENT_OXAPAY_WEBAPP_LABEL_RU
PAYMENT_OXAPAY_WEBAPP_LABEL_EN
PAYMENT_OXAPAY_WEBAPP_ICON
PAYMENT_OXAPAY_TELEGRAM_LABEL_RU
PAYMENT_OXAPAY_TELEGRAM_LABEL_EN
PAYMENT_OXAPAY_TELEGRAM_EMOJI
PAYMENT_PAYKILLA_WEBAPP_LABEL_RU
PAYMENT_PAYKILLA_WEBAPP_LABEL_EN
PAYMENT_PAYKILLA_WEBAPP_ICON
PAYMENT_PAYKILLA_TELEGRAM_LABEL_RU
PAYMENT_PAYKILLA_TELEGRAM_LABEL_EN
PAYMENT_PAYKILLA_TELEGRAM_EMOJI
PAYMENT_LAVA_WEBAPP_LABEL_RU
PAYMENT_LAVA_WEBAPP_LABEL_EN
PAYMENT_LAVA_WEBAPP_ICON
PAYMENT_LAVA_TELEGRAM_LABEL_RU
PAYMENT_LAVA_TELEGRAM_LABEL_EN
PAYMENT_LAVA_TELEGRAM_EMOJI
PAYMENT_PALLY_WEBAPP_LABEL_RU
PAYMENT_PALLY_WEBAPP_LABEL_EN
PAYMENT_PALLY_WEBAPP_ICON
PAYMENT_PALLY_TELEGRAM_LABEL_RU
PAYMENT_PALLY_TELEGRAM_LABEL_EN
PAYMENT_PALLY_TELEGRAM_EMOJI
PAYMENT_CLOUDPAYMENTS_WEBAPP_LABEL_RU
PAYMENT_CLOUDPAYMENTS_WEBAPP_LABEL_EN
PAYMENT_CLOUDPAYMENTS_WEBAPP_ICON
PAYMENT_CLOUDPAYMENTS_TELEGRAM_LABEL_RU
PAYMENT_CLOUDPAYMENTS_TELEGRAM_LABEL_EN
PAYMENT_CLOUDPAYMENTS_TELEGRAM_EMOJI
PAYMENT_OVERPAY_WEBAPP_LABEL_RU
PAYMENT_OVERPAY_WEBAPP_LABEL_EN
PAYMENT_OVERPAY_WEBAPP_ICON
PAYMENT_OVERPAY_TELEGRAM_LABEL_RU
PAYMENT_OVERPAY_TELEGRAM_LABEL_EN
PAYMENT_OVERPAY_TELEGRAM_EMOJI
PAYMENT_STRIPE_WEBAPP_LABEL_RU
PAYMENT_STRIPE_WEBAPP_LABEL_EN
PAYMENT_STRIPE_WEBAPP_ICON
PAYMENT_STRIPE_TELEGRAM_LABEL_RU
PAYMENT_STRIPE_TELEGRAM_LABEL_EN
PAYMENT_STRIPE_TELEGRAM_EMOJI
PAYMENT_TRIBUTE_WEBAPP_LABEL_RU
PAYMENT_TRIBUTE_WEBAPP_LABEL_EN
PAYMENT_TRIBUTE_WEBAPP_ICON
PAYMENT_TRIBUTE_TELEGRAM_LABEL_RU
PAYMENT_TRIBUTE_TELEGRAM_LABEL_EN
PAYMENT_TRIBUTE_TELEGRAM_EMOJI
```

### YooKassa

| Переменная | Назначение |
| --- | --- |
| `YOOKASSA_SHOP_ID` | ID магазина. |
| `YOOKASSA_SECRET_KEY` | Секретный ключ. |
| `YOOKASSA_RETURN_URL` | URL возврата после оплаты. |
| `YOOKASSA_DEFAULT_RECEIPT_EMAIL` | Email для чеков по умолчанию. |
| `YOOKASSA_VAT_CODE` | Код НДС. |
| `YOOKASSA_AUTOPAYMENTS_ENABLED` | Автопродление через сохраненные способы оплаты. |
| `YOOKASSA_AUTOPAYMENTS_REQUIRE_CARD_BINDING` | Требовать привязку карты. |
| `AUTO_RENEW_RETRY_ENABLED` | Включить устойчивую очередь безопасных повторов YooKassa. По умолчанию выключена. |
| `AUTO_RENEW_RETRY_DRY_RUN` | Не выполнять списание, а только проверять и логировать готовые повторы. По умолчанию включен. |
| `AUTO_RENEW_MAX_FINANCIAL_ATTEMPTS` | Максимум финансовых попыток на цикл с учетом первой; верхняя граница — `2`. |
| `AUTO_RENEW_MAX_TRANSPORT_REPLAYS` | Максимум технических повторов того же запроса и `Idempotence-Key`. |
| `AUTO_RENEW_WORKER_TICK_SECONDS` | Период опроса очереди повторов. |
| `AUTO_RENEW_WORKER_BATCH_SIZE` | Максимальное число циклов за один проход воркера. |
| `AUTO_RENEW_RETRY_GRACE_HOURS` | Дополнительное окно после окончания подписки, в котором разрешен финансовый повтор. |
| `AUTO_RENEW_SCHEDULER_ENABLED` | Включить резервный поиск подписок к продлению через внешних провайдеров без вебхука панели. По умолчанию выключен. |
| `AUTO_RENEW_SCHEDULER_LEAD_HOURS` | За сколько часов резервный планировщик начинает рассматривать подписку. |

### FreeKassa

| Переменная | Назначение |
| --- | --- |
| `FREEKASSA_MERCHANT_ID` | ID магазина. |
| `FREEKASSA_API_KEY` | API-ключ. |
| `FREEKASSA_SECOND_SECRET` | Секрет уведомлений. |
| `FREEKASSA_PAYMENT_IP` | Стабильный публичный исходящий IPv4 `backend`, передаваемый как резервный IP плательщика при создании заказа. |
| `FREEKASSA_PAYMENT_METHOD_ID` | ID метода оплаты. |
| `FREEKASSA_TRUSTED_IPS` | Список доверенных IP webhook-источников. |

FreeKassa требует поле `ip` в API создания заказа, но Telegram не сообщает боту IP пользователя. Поэтому текущая интеграция использует исходящий адрес `backend`. Получите его из работающего контейнера:

```bash
docker compose exec backend sh -lc 'curl -4fsS https://api.ipify.org; echo'
```

Не подставляйте внутренний Docker/Kubernetes IP, адрес reverse proxy или значения из `FREEKASSA_TRUSTED_IPS`. Если трафик выходит через NAT, VPN либо отдельный шлюз, нужен адрес, который показывает команда выше. Подробная последовательность настройки приведена в разделе [Платежи → FreeKassa](../features/payments.md#freekassa).

### Platega

| Переменная | Назначение |
| --- | --- |
| `PLATEGA_BASE_URL` | Базовый URL API. |
| `PLATEGA_MERCHANT_ID` | ID мерчанта. |
| `PLATEGA_SECRET` | Секрет API. |
| `PLATEGA_PAYMENT_METHOD` | Устаревший/резервный ID метода оплаты. |
| `PLATEGA_SBP_METHOD` | ID метода оплаты для СБП. |
| `PLATEGA_CARD_METHOD` | ID метода оплаты картой (по умолчанию `11`). |
| `PLATEGA_CRYPTO_METHOD` | ID метода оплаты для крипто. |
| `PLATEGA_INTERNATIONAL_METHOD` | ID метода оплаты международными картами (по умолчанию `12`). |
| `PLATEGA_SUBSCRIPTION_METHOD` | ID метода оплаты для рекуррентной СБП-подписки (по умолчанию `6`). |
| `PLATEGA_SUPPORTED_CURRENCIES` | Валюты, включённые для мерчанта и выбранных методов, через запятую. |
| `PLATEGA_RETURN_URL` | URL успешного возврата. |
| `PLATEGA_FAILED_URL` | URL неуспешного возврата. |

### RollyPay

| Переменная | Назначение |
| --- | --- |
| `ROLLYPAY_ENABLED` | Общий включатель сервиса. |
| `ROLLYPAY_BASE_URL` | Базовый API URL; по умолчанию `https://rollypay.io/api/v1`. |
| `ROLLYPAY_API_KEY` | API key мерчанта для `X-API-Key`. |
| `ROLLYPAY_SIGNING_SECRET` | Секрет HMAC-SHA256 webhook терминала. |
| `ROLLYPAY_TERMINAL_ID` | Терминал для платежей и обязательный terminal id для subscription plans. |
| `ROLLYPAY_ALL_METHODS_ENABLED` | Hosted-страница без фиксированного способа оплаты. |
| `ROLLYPAY_SBP_ENABLED` / `ROLLYPAY_CARD_ENABLED` | Отдельные методы `sbp` и `card`. |
| `ROLLYPAY_INTERNATIONAL_ENABLED` | Метод `intl_card`; единственная RollyPay-кнопка с поддержкой `EUR`. |
| `ROLLYPAY_CRYPTO_ENABLED` | Метод `crypto`. |
| `ROLLYPAY_SUBSCRIPTION_ENABLED` | Провайдерская регулярная СБП-подписка; требует `ROLLYPAY_TERMINAL_ID`. |
| `ROLLYPAY_<METHOD>_ADMIN_ONLY_ENABLED` | Показывает конкретную кнопку только аккаунтам с ролью администратора. Вместо `<METHOD>`: `ALL_METHODS`, `SBP`, `CARD`, `INTERNATIONAL`, `CRYPTO`, `SUBSCRIPTION`. |
| `ROLLYPAY_TEST_MODE` | Передаёт `test: true`; разовые методы становятся admin-only, recurring отключается. |
| `ROLLYPAY_SUCCESS_URL` / `ROLLYPAY_FAIL_URL` | Явные URL возврата; без них используется стандартная ссылка бота. |
| `ROLLYPAY_WEBHOOK_TOLERANCE_SECONDS` | Допустимый возраст `X-Timestamp`, по умолчанию `300`. |
| `ROLLYPAY_WEBHOOK_LOOKUP_TIMEOUT_SECONDS` | Лимит обязательной проверки платежа через API, `1..9`, по умолчанию `8`. |
| `ROLLYPAY_PLAN_CACHE_SECONDS` | TTL кэша subscription plans, по умолчанию `300`. |
| `ROLLYPAY_RECONCILE_INTERVAL_SECONDS` | Период сверки состояний мандатов, по умолчанию `300`. |
| `ROLLYPAY_RECONCILE_BATCH_SIZE` | Максимум мандатов за одну сверку, по умолчанию `100`. |

### PayHot

| Переменная | Назначение |
| --- | --- |
| `PAYHOT_ENABLED` | Показывает PayHot при выборе оплаты. По умолчанию `false`. |
| `PAYHOT_ADMIN_ONLY_ENABLED` | Показывает PayHot администраторам при выключенном публичном способе. По умолчанию `false`. |
| `PAYHOT_API_KEY` | Рабочий API-ключ проекта с правами создания и чтения платежей. |
| `PAYHOT_WEBHOOK_SECRET` | Полный секрет подписи вебхука из кабинета PayHot. |
| `PAYHOT_PAYMENT_METHOD` | Способ оплаты в кассе. По умолчанию `card`. Допустимы `card`, `sbp`, `sberpay`, `applepay`, `googlepay`, `crypto`. |

В PayHot укажите `<WEBHOOK_BASE_URL>/webhook/payhot` и выберите событие
`payment.succeeded`. [Инструкция по настройке](../features/payments.md#payhot)

### SeverPay

| Переменная | Назначение |
| --- | --- |
| `SEVERPAY_BASE_URL` | Базовый URL API. |
| `SEVERPAY_MID` | Merchant MID. |
| `SEVERPAY_TOKEN` | API-токен или секрет. |
| `SEVERPAY_RETURN_URL` | URL возврата. |
| `SEVERPAY_LIFETIME_MINUTES` | Время жизни платежной ссылки. |

### RivaraPay

Оба способа выставляют рублёвые счета. Включите нужный способ в Minishop после
его подключения в кабинете RivaraPay.

| Параметр | Назначение |
| --- | --- |
| `RIVARAPAY_API_KEY` | Рабочий ключ `live_…` с правами `payments:write` и `payments:read`. |
| `RIVARAPAY_WEBHOOK_SECRET` | Секрет адреса `/webhook/rivarapay` из кабинета RivaraPay. |
| `RIVARAPAY_SBP_ENABLED` / `RIVARAPAY_CRYPTO_ENABLED` | Включить СБП или криптовалюту. По умолчанию оба способа выключены. |
| `RIVARAPAY_SBP_ADMIN_ONLY_ENABLED` / `RIVARAPAY_CRYPTO_ADMIN_ONLY_ENABLED` | Открыть соответствующий способ только администраторам, пока общий переключатель способа выключен. |
| `RIVARAPAY_RETURN_URL` | Куда вернуть покупателя со страницы оплаты. По умолчанию используется ссылка на бота. |
| `RIVARAPAY_SBP_REPORTING_FEE_PERCENT` / `RIVARAPAY_CRYPTO_REPORTING_FEE_PERCENT` | Необязательная ставка комиссии для внутренней отчётности по выбранному способу. |

### Wata

| Переменная | Назначение |
| --- | --- |
| `WATA_ENABLED` | Включить обычные разовые платежи Wata. |
| `WATA_ADMIN_ONLY_ENABLED` | Показывать обычные платежи Wata только администраторам. |
| `WATA_BASE_URL` | Базовый URL API. |
| `WATA_API_TOKEN` | Bearer-токен. |
| `WATA_RETURN_URL` | URL успешного возврата. |
| `WATA_FAILED_URL` | URL неуспешного возврата. |
| `WATA_LINK_TTL_MINUTES` | TTL платежной ссылки в минутах (по умолчанию 15, минимум 15, максимум 43200). |
| `WATA_WEBHOOK_VERIFY_SIGNATURE` | Проверять RSA-подпись `X-Signature`; включено по умолчанию. Не отключайте при пустом списке IP. |
| `WATA_PUBLIC_KEY` | Закешированный публичный ключ; если пусто, загружается из API. |
| `WATA_TRUSTED_IPS` | Дополнительный список разрешённых IP webhook-источников. По умолчанию пуст: IP-фильтрация отключена, подлинность проверяется по `X-Signature`. |
| `WATA_SUBSCRIPTION_ENABLED` | Включить отдельный способ оплаты с расписанием на стороне Wata. На терминале должны быть подключены подписки. |
| `WATA_SUBSCRIPTION_ADMIN_ONLY_ENABLED` | Показывать рекуррентный способ Wata только администраторам. |
| `WATA_SUBSCRIPTION_MAX_PERIODS` | Максимальное число периодов новой подписки Wata (по умолчанию `120`). |
| `PAYMENT_WATA_SUBSCRIPTION_WEBAPP_LABEL_RU` | Текст кнопки рекуррентного способа Wata на русском. |
| `PAYMENT_WATA_SUBSCRIPTION_WEBAPP_LABEL_EN` | Текст кнопки рекуррентного способа Wata на английском. |
| `PAYMENT_WATA_SUBSCRIPTION_WEBAPP_ICON` | Lucide-иконка рекуррентного способа Wata. |

### CryptoPay

| Переменная | Назначение |
| --- | --- |
| `CRYPTOPAY_TOKEN` | API-токен CryptoPay. |
| `CRYPTOPAY_NETWORK` | `mainnet` или `testnet`. |
| `CRYPTOPAY_CURRENCY_TYPE` | `fiat` или `crypto`. |
| `CRYPTOPAY_ASSET` | Актив, например `RUB`, `USDT`, `BTC`. |

### Tribute

| Переменная | Назначение |
| --- | --- |
| `TRIBUTE_ENABLED` | Включить провайдера Tribute и обработку его webhook. |
| `TRIBUTE_API_KEY` | API key Tribute для Shop/Creator API; тем же секретом проверяется HMAC-SHA256 в `trbt-signature`. |
| `TRIBUTE_SHOP_ENABLED` | Использовать Shop API как основной режим: создавать динамические заказы на точную локальную сумму. Работает только вместе с `TRIBUTE_SHOP_ID`: без него флаг игнорируется и остаются только Creator-подписки. |
| `TRIBUTE_SHOP_ID` | Положительный числовой ID конкретного Shop. Нужен, чтобы Shop-режим действительно заработал; передаётся при создании заказа и проверяется в каждом Shop webhook. Пока ID не задан, включённый `TRIBUTE_SHOP_ENABLED` только пишет предупреждение в лог — запуск не ломается, продаются настроенные Creator-подписки. |

При `TRIBUTE_SHOP_ENABLED=true` рекуррентные Shop Orders доступны только для локальных
сроков 1/3/6/12 месяцев; одноразовые заказы используются для трафика, premium-трафика,
отдельных HWID-устройств и доплаты за смену тарифа. Сумма берётся из локального расчёта
Minishop. Shop API принимает от `100` до `300000` минимальных денежных единиц
(копеек/центов); Minishop отклоняет заказ вне этого диапазона до сетевого запроса.

Ссылки и ID не являются глобальными env-настройками. Они задают фиксированный Creator
fallback в редакторе тарифа: `tribute.link`, `tribute.subscription_id` и `period_ids`
для подписок, а также `traffic_products`/`premium_traffic_products` с `product_id` и
ссылкой для Digital Products. Цены fallback настраиваются в Tribute и локально в API
Tribute не отправляются.

Shop-заказы в Stars, Token Charging/`paymentToken`, предоплаченный баланс и Creator
donations интеграцией Minishop не поддерживаются. Подробнее о сценариях и lifecycle —
в [настройке Tribute](../features/payments.md#tribute).

### Heleket

| Переменная | Назначение |
| --- | --- |
| `HELEKET_BASE_URL` | Базовый URL API. По умолчанию `https://api.heleket.hk`. При сохранённом `https://api.heleket.com` запросы отправляются на `https://api.heleket.hk`. |
| `HELEKET_MERCHANT_ID` | UUID мерчанта. |
| `HELEKET_API_KEY` | Ключ платежного API. |
| `HELEKET_CURRENCY` | Валюта инвойса. |
| `HELEKET_TO_CURRENCY` | Целевая криптовалюта для конвертации. |
| `HELEKET_NETWORK` | Сеть, например `tron`, `bsc`, `eth`. |
| `HELEKET_RETURN_URL` | URL после отмены/истечения. |
| `HELEKET_SUCCESS_URL` | URL после успешной оплаты. |
| `HELEKET_LIFETIME_SECONDS` | TTL инвойса: 300..43200. |
| `HELEKET_VERIFY_WEBHOOK_SIGNATURE` | Проверять подпись webhook. |
| `HELEKET_TRUSTED_IPS` | Список доверенных IP webhook-источников. |

### OxaPay

| Переменная | Назначение |
| --- | --- |
| `OXAPAY_MERCHANT_API_KEY` | Merchant API key для Generate Invoice, Payment Information и проверки HMAC-SHA512 webhook. |
| `OXAPAY_BASE_URL` | Базовый URL API, по умолчанию `https://api.oxapay.com/v1`. |
| `OXAPAY_RETURN_URL` | URL успешного возврата; если пусто, используется ссылка Telegram-бота. |
| `OXAPAY_LIFETIME_MINUTES` | Время жизни invoice от `15` до `2880` минут; по умолчанию `60`. |
| `OXAPAY_FEE_PAID_BY_PAYER` | Кто платит комиссию invoice; пустое значение сохраняет настройку Merchant Service. |
| `OXAPAY_UNDER_PAID_COVERAGE` | Допустимая недоплата в процентах от `0` до `60`; пустое значение сохраняет настройку Merchant Service. |
| `OXAPAY_TO_CURRENCY` | Необязательная автоматическая конвертация поступления; поддерживается `USDT`. |
| `OXAPAY_AUTO_WITHDRAWAL` | Автоматически выводить поступление на адрес из OxaPay Address List; пустое значение сохраняет настройку Merchant Service. |
| `OXAPAY_MIXED_PAYMENT` | Разрешить доплату другой валютой; пустое значение сохраняет настройку Merchant Service. |
| `OXAPAY_SANDBOX` | Создавать тестовые invoice; по умолчанию выключено. |
| `OXAPAY_TRUSTED_IPS` | Необязательный список IP webhook-источников через запятую. Получите актуальный список у поддержки OxaPay. |

Callback URL передаётся в каждый invoice автоматически как `WEBHOOK_BASE_URL` +
`/webhook/oxapay`. Заголовок `HMAC` проверяется всегда по точным сырым байтам запроса;
отключаемого bypass-параметра нет. Подробности — в разделе
[Платежи → OxaPay](../features/payments.md#oxapay).

### PayKilla

Для приема оплат нужен API key типа **HMAC** с правом **INVOICE**. Право **WITHDRAWAL** для оплаты подписок не требуется; включайте его только для отдельной интеграции выплат.

Webhook настраивается в PayKilla Dashboard: **Settings -> Webhooks**. Укажите `WEBHOOK_BASE_URL` + `/webhook/paykilla`, например `https://bot.example.com/webhook/paykilla`. Включите события `INVOICE_PAID` и `INVOICE_EXPIRED` как минимум. Рекомендуемый набор галочек: `INVOICE_PAID`, `PAYMENT_COMPLETED`, `PAYMENT_FAILED`, `PAYMENT_OVERPAID`, `PAYMENT_UNDERPAID`, `PAYMENT_PARTIAL`, `INVOICE_EXPIRED`, `COMPLIANCE_FAILED`. Если хотите видеть промежуточные статусы в логах PayKilla, дополнительно включите `INVOICE_CREATED`, `PAYMENT_PENDING`, `TRANSACTION_CONFIRMED` и `TRANSACTION_FINAL`.

| Переменная | Назначение |
| --- | --- |
| `PAYKILLA_BASE_URL` | Базовый URL API, по умолчанию `https://account-api.paykilla.com`. |
| `PAYKILLA_WIDGET_URL` | URL hosted checkout, по умолчанию `https://gopay.paykilla.com`. |
| `PAYKILLA_API_KEY` / `PAYKILLA_V2_API_KEY` | Public HMAC key с правом `INVOICE`. |
| `PAYKILLA_SECRET_KEY` / `PAYKILLA_V2_SECRET_KEY` | Secret HMAC key для подписи API-запросов и проверки webhook. |
| `PAYKILLA_CURRENCY` | Резервная валюта инвойса PayKilla для платежей, чья валюта тарифа не входит в `PAYKILLA_INVOICE_CURRENCIES`. По умолчанию `USD`. |
| `PAYKILLA_INVOICE_CURRENCIES` | Валюты, которые PayKilla принимает в поле `currency` при создании invoice. По умолчанию `USD,EUR`. Если тариф в `RUB`, Minishop конвертирует сумму в `PAYKILLA_CURRENCY`. |
| `PAYKILLA_PAYMENT_CURRENCIES` | Crypto tickers для оплаты. По умолчанию `USDTTRC,BTC,ETH,USDTBSC,USDTTON`; оставляйте в списке только тикеры, доступные в PayKilla Dashboard для merchant account. |
| `PAYKILLA_SUPPORTED_CURRENCIES` | Валюты тарифов/платежей, которым разрешено использовать PayKilla в этом магазине. |
| `PAYKILLA_INVOICE_TYPE` | Необязательный override: `FIAT_BASED`, `FIXED_AMOUNT` или `OPEN_AMOUNT`. |
| `PAYKILLA_LIFETIME_SECONDS` | TTL инвойса, отправляется как `expiredAt`. |
| `PAYKILLA_RECV_WINDOW_MS` | `recvWindow` для подписанных API-запросов. |
| `PAYKILLA_USER_PAYS_SERVICE_FEE` | `true`, если пользователь оплачивает service fee. |
| `PAYKILLA_USER_PAYS_NETWORK_FEE` | `true`, если пользователь оплачивает network fee. |
| `PAYKILLA_EXCHANGE_RATE_URL` | Бесплатный no-key endpoint курса для конвертации валюты тарифа в валюту инвойса. По умолчанию `https://open.er-api.com/v6/latest/{source}`. Поддерживает placeholders `{source}` и `{target}`. |
| `PAYKILLA_EXCHANGE_RATE_CACHE_SECONDS` | Кэш курса и PayKilla currency limits в секундах. По умолчанию `3600`. |
| `PAYKILLA_MIN_PAYMENT_AMOUNT` | Минимальная сумма платежа через PayKilla. По умолчанию `10`. |
| `PAYKILLA_MIN_PAYMENT_CURRENCY` | Валюта для `PAYKILLA_MIN_PAYMENT_AMOUNT`. По умолчанию `USD`; для рублевых тарифов порог конвертируется по `PAYKILLA_EXCHANGE_RATE_URL`. |
| `PAYKILLA_VERIFY_WEBHOOK_SIGNATURE` | Проверять `X-API-SIGN` по raw body webhook. |
| `PAYKILLA_WEBHOOK_URL` | Точный публичный webhook URL для проверки подписи, если он отличается от `WEBHOOK_BASE_URL` + `/webhook/paykilla`. |
| `PAYKILLA_TRUSTED_IPS` | Необязательный список доверенных IP webhook-источников. |

### LAVA

Счета LAVA Business выставляются только в рублях. Исходящие запросы подписываются HMAC-SHA256 от raw body (заголовок `Signature`), webhook проверяется по заголовку `Authorization`.

| Переменная | Назначение |
| --- | --- |
| `LAVA_BASE_URL` | Базовый URL API, по умолчанию `https://api.lava.ru`. |
| `LAVA_SHOP_ID` | ID магазина в LAVA Business. |
| `LAVA_SECRET_KEY` | Секретный ключ магазина для подписи исходящих API-запросов. |
| `LAVA_WEBHOOK_SECRET` | Дополнительный ключ магазина для проверки подписи webhook; если пусто, используется `LAVA_SECRET_KEY`. |
| `LAVA_RETURN_URL` | URL возврата после оплаты (`successUrl`/`failUrl`). |
| `LAVA_LIFETIME_MINUTES` | Время жизни счета в минутах: 1..7200. |
| `LAVA_INCLUDE_SERVICES` | Способы оплаты на странице счета через запятую, например `card,sbp`. |

### Pally

Pally / PayPalych создает счета через `POST /api/v1/bill/create`. Запросы авторизуются Bearer-токеном, postback приходит как `application/x-www-form-urlencoded` и проверяется по `SignatureValue = strtoupper(md5(OutSum:InvId:token))`.

| Переменная | Назначение |
| --- | --- |
| `PALLY_BASE_URL` | Базовый URL API, по умолчанию `https://pally.info/api/v1`. Старый домен `https://pal24.pro/api/v1` можно указать вручную, если он используется в кабинете. |
| `PALLY_API_TOKEN` | Bearer-токен из раздела API-интеграций Pally. |
| `PALLY_SIGNATURE_TOKEN` | Токен для проверки подписи postback; если пусто, используется `PALLY_API_TOKEN`. |
| `PALLY_SHOP_ID` | ID магазина Pally. Без него Result URL, Success URL и Fail URL у счета не работают. |
| `PALLY_RETURN_URL` | URL ссылки "Вернуться в магазин" на платежной странице. |
| `PALLY_SUCCESS_URL` | URL успешного возврата после оплаты. |
| `PALLY_FAIL_URL` | URL возврата после неуспешной оплаты. |
| `PALLY_TTL_SECONDS` | Время жизни счета в секундах. |
| `PALLY_MIN_PAYMENT_AMOUNT_RUB` | Минимальная внешняя сумма счета в рублях. По умолчанию `30`; при оплате с партнерского баланса Minishop оставляет эту сумму провайдеру. `0` отключает ограничение. |
| `PALLY_MIN_PAYMENT_AMOUNT_USD` | Минимальная внешняя сумма счета в долларах. По умолчанию `0`. |
| `PALLY_MIN_PAYMENT_AMOUNT_EUR` | Минимальная внешняя сумма счета в евро. По умолчанию `0`. |
| `PALLY_PAYER_PAYS_COMMISSION` | Передает `payer_pays_commission=1`, если комиссию должен платить покупатель. |
| `PALLY_PAYMENT_METHOD` | Необязательный предвыбор способа оплаты: `BANK_CARD` или `SBP`. |
| `PALLY_LOCALE` | Локаль платежной формы: `ru` или `en`; если пусто, бот пробует передать язык пользователя. |
| `PALLY_NAME` | Название ссылки на платежной форме. |

### CloudPayments

CloudPayments принимает оплату картами через Orders API. Исходящие запросы авторизуются HTTP Basic auth (`CLOUDPAYMENTS_PUBLIC_ID`/`CLOUDPAYMENTS_API_SECRET`); уведомления Pay/Fail подписываются HMAC-SHA256 (base64) в заголовке `Content-HMAC`.

| Переменная | Назначение |
| --- | --- |
| `CLOUDPAYMENTS_BASE_URL` | Базовый URL API, по умолчанию `https://api.cloudpayments.ru`. |
| `CLOUDPAYMENTS_PUBLIC_ID` | Public ID из кабинета CloudPayments (логин HTTP Basic auth). |
| `CLOUDPAYMENTS_API_SECRET` | API Secret из кабинета CloudPayments (пароль HTTP Basic auth и ключ проверки подписи). |
| `CLOUDPAYMENTS_RETURN_URL` | URL успешного возврата после оплаты. |
| `CLOUDPAYMENTS_FAILED_URL` | URL возврата при ошибке оплаты; если пусто, используется `CLOUDPAYMENTS_RETURN_URL`. |
| `CLOUDPAYMENTS_RECURRING_ENABLED` | Включает списания по сохранённому CloudPayments `Token` для автопродления подписок. |
| `CLOUDPAYMENTS_VERIFY_WEBHOOK_SIGNATURE` | Проверять заголовок `Content-HMAC` у уведомлений. |
| `CLOUDPAYMENTS_TRUSTED_IPS` | Необязательный список доверенных IP webhook-источников. |

### Overpay

Overpay построен на платформе BeGateway: бот создаёт hosted-checkout (payment token) и перенаправляет пользователя на `redirect_url`. Исходящие запросы авторизуются HTTP Basic auth (`OVERPAY_SHOP_ID`/`OVERPAY_SECRET_KEY`); уведомления приходят JSON POST'ом с теми же HTTP Basic-кредами. Автопродление списывает сохранённый `credit_card.token` через gateway API. Настройте notification URL: `WEBHOOK_BASE_URL` + `/webhook/overpay`.

| Переменная | Назначение |
| --- | --- |
| `OVERPAY_SHOP_ID` | Shop ID из кабинета Overpay (логин HTTP Basic auth). |
| `OVERPAY_SECRET_KEY` | Secret Key из кабинета Overpay (пароль HTTP Basic auth и проверка входящих webhook'ов). |
| `OVERPAY_CHECKOUT_URL` | Базовый URL checkout API, по умолчанию `https://checkout.overpay.io`. |
| `OVERPAY_GATEWAY_URL` | Базовый URL gateway API для списаний по токену, по умолчанию `https://gateway.overpay.io`. |
| `OVERPAY_RETURN_URL` | URL "Вернуться в магазин" на платёжной странице. |
| `OVERPAY_SUCCESS_URL` | URL успешного возврата после оплаты. |
| `OVERPAY_DECLINE_URL` | URL возврата при отклонении оплаты. |
| `OVERPAY_FAIL_URL` | URL возврата при ошибке оплаты. |
| `OVERPAY_LANGUAGE` | Язык платёжной формы (например `ru`, `en`); если пусто, бот пробует передать язык пользователя. |
| `OVERPAY_TEST_MODE` | Отправлять транзакции в песочницу Overpay. |
| `OVERPAY_RECURRING_ENABLED` | Запрашивать токен карты на checkout и списывать его для автопродления подписок. |
| `OVERPAY_VERIFY_WEBHOOK_SIGNATURE` | Требовать HTTP Basic auth (Shop ID / Secret Key) у входящих webhook'ов. |
| `OVERPAY_TRUSTED_IPS` | Необязательный список доверенных IP webhook-источников. |

### Stripe

Stripe создает hosted Checkout Sessions и подтверждает автопродление, управляемое приложением, через off-session PaymentIntents. Настройте webhook-эндпоинт: `WEBHOOK_BASE_URL` + `/webhook/stripe`.

Рекомендуемые события Stripe: `checkout.session.completed`, `checkout.session.expired`, `payment_intent.succeeded`, `payment_intent.payment_failed`, `payment_intent.canceled`.

| Переменная | Назначение |
| --- | --- |
| `STRIPE_ENABLED` | Включает Stripe. |
| `STRIPE_SECRET_KEY` | Secret API key из Stripe Dashboard. |
| `STRIPE_WEBHOOK_SECRET` | Signing secret эндпоинта (`whsec_...`) для проверки `Stripe-Signature`. |
| `STRIPE_BASE_URL` | Базовый URL API Stripe, по умолчанию `https://api.stripe.com`. |
| `STRIPE_RETURN_URL` | URL успешного возврата после Checkout; если пусто, используется ссылка на бота. |
| `STRIPE_CANCEL_URL` | URL возврата при отмене Checkout; если пусто, используется `STRIPE_RETURN_URL`. |
| `STRIPE_PAYMENT_METHOD_TYPES` | Типы способов оплаты Checkout через запятую, по умолчанию `card`. |
| `STRIPE_SUPPORTED_CURRENCIES` | Необязательный список валют отображения через запятую, разрешенных в UI. Пусто — без локального фильтра. |
| `STRIPE_RECURRING_ENABLED` | Сохраняет способы оплаты из Checkout для off-session автопродления. |
| `STRIPE_VERIFY_WEBHOOK_SIGNATURE` | Проверять `Stripe-Signature` с помощью `STRIPE_WEBHOOK_SECRET`. |
| `STRIPE_WEBHOOK_TOLERANCE_SECONDS` | Допустимое расхождение часов для подписей webhook, по умолчанию `300`. |

## Тарифы и legacy-цены

Рекомендуемый способ настройки тарифов - раздел **Управление -> Тарифы** в админке. Он сохраняет JSON в `TARIFFS_CONFIG_PATH`.

Если JSON-каталог существует и проходит валидацию, цены, периоды и реферальные бонусы period-тарифов берутся из JSON. Legacy-переменные ниже используются только без JSON-каталога.

| Переменная | Назначение |
| --- | --- |
| `TARIFFS_CONFIG_PATH` | Путь к JSON-каталогу тарифов. |
| `TARIFF_TRAFFIC_WARNING_LEVELS` | Уровни предупреждений по трафику в процентах. |
| `1_MONTH_ENABLED` | Legacy-доступность периода 1 месяц без JSON-каталога. |
| `3_MONTHS_ENABLED` | Legacy-доступность периода 3 месяца без JSON-каталога. |
| `6_MONTHS_ENABLED` | Legacy-доступность периода 6 месяцев без JSON-каталога. |
| `12_MONTHS_ENABLED` | Legacy-доступность периода 12 месяцев без JSON-каталога. |
| `RUB_PRICE_1_MONTH`, `RUB_PRICE_3_MONTHS`, `RUB_PRICE_6_MONTHS`, `RUB_PRICE_12_MONTHS` | Legacy-цены RUB. Дефолты: `200`, `600`, `1200`, `2400`. |
| `STARS_PRICE_1_MONTH`, `STARS_PRICE_3_MONTHS`, `STARS_PRICE_6_MONTHS`, `STARS_PRICE_12_MONTHS` | Legacy-цены Stars. |
| `TRAFFIC_PACKAGES` | Legacy-пакеты трафика RUB, формат `10:199,50:799`. |
| `STARS_TRAFFIC_PACKAGES` | Legacy-пакеты трафика Stars. |

## Промокоды

Подробный сценарий описан в разделе [промокоды](../features/promocodes.md).

| Переменная | Назначение |
| --- | --- |
| `PROMO_DURATION_MULTIPLIER_MAX` | Максимальный множитель срока подписки для промокодов. По умолчанию `12.0`. |
| `PROMO_TRAFFIC_MULTIPLIER_MAX` | Максимальный множитель выдаваемого трафика для промокодов. По умолчанию `12.0`. |
| `MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED` | Режим совместимости импортированных Remnashop-кодов: сначала поиск в исходном регистре, затем обычная нормализация в верхний регистр. |

## Пробный период, рефералы и уведомления

Эти настройки доступны в админке.

| Переменная | Назначение |
| --- | --- |
| `TRIAL_ENABLED` | Включает пробный период. |
| `TRIAL_PAYMENT_ENABLED` | Требует успешную оплату перед активацией пробного периода. По умолчанию `False`. |
| `TRIAL_PAYMENT_PRICE` | Цена активации пробного периода в валюте оплаты по умолчанию. По умолчанию `100`. |
| `TRIAL_PAYMENT_STARS_PRICE` | Цена активации пробного периода в Telegram Stars. `0` скрывает Stars для этой оплаты. По умолчанию `100`. |
| `TRIAL_DURATION_DAYS` | Длительность пробного периода. |
| `TRIAL_<METHOD>_DURATION_DAYS` | Срок для привязанного способа входа, от 1 до 36 500 дней. Например, `TRIAL_EMAIL_DURATION_DAYS=2` и `TRIAL_TELEGRAM_DURATION_DAYS=5`. |
| `TRIAL_<METHOD>_TRAFFIC_LIMIT_GB` | Обычный трафик, от 0 до 1 000 000 ГБ. |
| `TRIAL_<METHOD>_PREMIUM_TRAFFIC_LIMIT_GB` | Премиум-трафик при настроенных премиум-сквадах, от 0 до 1 000 000 ГБ. |
| `TRIAL_<METHOD>_HWID_DEVICE_LIMIT` | Число устройств, от 0 до 2 147 483 647. Вместо `<METHOD>` во всех четырёх ключах укажите `EMAIL`, `TELEGRAM`, `GOOGLE`, `YANDEX`, `DISCORD` или `PASSKEY`. По умолчанию поля пусты. Для каждого поля выбирается максимум среди привязок, при отсутствии значений действует общая настройка. Нулевой лимит означает безлимит. [Примеры расчёта](../features/tariffs.md#условия-по-способам-входа). |
| `TRIAL_TRAFFIC_LIMIT_GB` | Лимит трафика пробного периода. |
| `TRIAL_PREMIUM_TRAFFIC_LIMIT_GB` | Отдельный лимит premium-трафика пробного периода. `0` отключает отдельное ограничение. |
| `TRIAL_PREMIUM_TITLE` | Название premium-раздела пробной подписки на главном экране. Если пусто, используется название по умолчанию на языке пользователя. Настраивается также в «Управление → Тарифы → Пробный период». |
| `TRIAL_HWID_DEVICE_LIMIT` | Лимит HWID-устройств пробного периода. Пустое значение сохраняет лимит панели/по умолчанию, `0` означает безлимит. |
| `TRIAL_DAYS_STRATEGY` | Правило покупки тарифа во время активного trial: `add_remaining` добавляет оставшиеся дни триала к оплаченному сроку, `start_from_payment` начинает оплаченный срок с даты платежа. Выбор задаёт администратор; пользователь не может изменить его при оплате. |
| `TRIAL_TRAFFIC_STRATEGY` | Стратегия лимита пробного периода. |
| `TRIAL_WITHOUT_OAUTH_ENABLED` | Разрешает активацию trial без привязанного OAuth-провайдера. По умолчанию включён. Если выключен, нужен Telegram либо любая внешняя OAuth-идентичность; disposable email домены всё равно требуют Telegram. Старое имя `TRIAL_WITHOUT_TELEGRAM_ENABLED` поддерживается как deprecated env-алиас. |
| `TRIAL_SQUAD_UUIDS` | Internal Squads для trial через запятую. Если пусто, используется `USER_SQUAD_UUIDS`. |
| `TRIAL_PREMIUM_SQUAD_UUIDS` | Premium Internal Squads для trial через запятую. Если пусто, premium-доступ в trial не выдаётся. |
| `GIFTS_ENABLED` | Включает новые покупки [подарочных подписок](../features/gifts.md) в «Бонусах». По умолчанию `True`. В админке откройте «Настройки → Основное → Подписка в подарок». История, доставка и активация оплаченных подарков доступны после выключения. |
| `FAMILY_ACCESS_ENABLED` | Разрешает покупателям [делиться подпиской с близкими](../features/shared-access.md). По умолчанию `False`. В админке: «Настройки → Подписка → Близкие». Число людей задаётся в тарифе. |
| `FAMILY_ACCESS_ADMIN_ONLY` | Показывает раздел «Близкие» только администраторам. По умолчанию `False`. |
| `FAMILY_ACCESS_INVITE_DAYS` | Сколько дней действует приглашение, от 1 до 30. По умолчанию `3`. |
| `FAMILY_ACCESS_CHOICE_DAYS` | Сколько дней есть у владельца, чтобы убрать людей или отдать меньше устройств, если не хватает мест или устройств, от 1 до 30. Потом доступ закроется у приглашённых последними. По умолчанию `7`. |
| `REFERRAL_PROGRAM_ENABLED` | Глобально включает обычные реферальные ссылки, атрибуцию, приветственные и платёжные бонусы. По умолчанию `True`. При выключении в разделе «Бонусы» остаются ввод промокода и доступные подарки; партнёрская программа работает независимо. |
| `REFERRAL_ONE_BONUS_PER_REFEREE` | Если включено, начисление периода обоим участникам ограничено первым событием: личной успешной покупкой либо активацией подарка, учитываемой через `REFERRAL_GIFT_ACTIVATION_ENABLED`. |
| `REFERRAL_GIFT_ACTIVATION_ENABLED` | По умолчанию `true`. Учитывать успешную активацию подарка по существующей реферальной связи получателя. Явное `false` отключает учёт. Покупка подарка и открытие ссылки не учитываются; старые активации не пересчитываются. |
| `REFERRAL_WELCOME_BONUS_DAYS` | Приветственный бонус пришедшему по реферальной ссылке. Бонус не заменяет пробный период: после его окончания приглашённый может активировать триал. |
| `REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL` | Добавляет дни приветственного бонуса к бесплатному пробному периоду: при регистрации по приглашению отдельная бонусная подписка не создаётся, а триал приглашённого длиннее на эти дни. Работает, пока бесплатный триал включён. По умолчанию `False`. |
| `REFERRAL_WELCOME_BONUS_WITHOUT_TELEGRAM_ENABLED` | Разрешает начислять реферальный приветственный бонус пользователям без привязанного Telegram. Disposable email домены всё равно требуют Telegram. |
| `REFERRAL_WEBAPP_LINK_ENABLED` | Показывать реферальную ссылку на сайт в разделе бонусов Web App. Хотя бы один из двух флагов показа ссылок должен быть включён. |
| `INVITE_LINK_PREFIX` | Общий параметр Web App и префикс Telegram для обычных и партнёрских приглашений. По умолчанию `discount`: `?discount=r_<code>` / `?discount=p_<code>`. Допустимы 1–16 строчных латинских букв и цифр, начиная с буквы; служебные имена запрещены. Пустое значение возвращает прежнюю генерацию. Старые `ref` / `partner` продолжают работать. Настройка доступна в блоке ссылок реферальной программы. |
| `REFERRAL_TELEGRAM_LINK_ENABLED` | Показывать реферальную ссылку на Telegram-бота в разделе бонусов Web App. Хотя бы один из двух флагов показа ссылок должен быть включён. |
| `LEGACY_REFS` | Разрешить старые ссылки вида `/start ref_<telegram_id>`, где payload содержит Telegram/user ID пригласившего. |
| `DISPOSABLE_EMAIL_DOMAINS` | Домены одноразовой почты через запятую или по одному на строку. По умолчанию используется встроенный проверяемый snapshot; для таких email trial и реферальный welcome bonus доступны только после привязки Telegram. |
| `REFERRAL_BONUS_DAYS_1_MONTH`, `REFERRAL_BONUS_DAYS_3_MONTHS`, `REFERRAL_BONUS_DAYS_6_MONTHS`, `REFERRAL_BONUS_DAYS_12_MONTHS` | Legacy-бонусы пригласившему без JSON-каталога. В JSON-тарифах используйте `referral_bonus_days_inviter`. |

| `REFEREE_BONUS_DAYS_1_MONTH`, `REFEREE_BONUS_DAYS_3_MONTHS`, `REFEREE_BONUS_DAYS_6_MONTHS`, `REFEREE_BONUS_DAYS_12_MONTHS` | Legacy-бонусы приглашенному без JSON-каталога. В JSON-тарифах используйте `referral_bonus_days_referee`. |
| `SUBSCRIPTION_NOTIFICATIONS_ENABLED` | Включает Telegram-канал напоминаний о подписке. |
| `SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED` | Включает email-канал уведомлений жизненного цикла подписки, если SMTP настроен и у пользователя есть email. |
| `SUBSCRIPTION_NOTIFY_ON_EXPIRE` | Уведомлять в день окончания. |
| `SUBSCRIPTION_NOTIFY_AFTER_EXPIRE` | Уведомлять после окончания. |
| `SUBSCRIPTION_NOTIFY_DAYS_BEFORE` | За сколько дней предупреждать. |
| `SUBSCRIPTION_NOTIFY_HOURS_BEFORE` | За сколько часов предупреждать дополнительно. |
| `SUBSCRIPTION_NOTIFICATION_WORKER_TICK_SECONDS` | Период локальной проверки уведомлений. |

### Партнёрская программа

Партнёрская программа по умолчанию выключена. Обычные параметры меняются в Web App админке:
**Настройки → Рефералы и партнёры → Партнёры**. Секрет шифрования реквизитов
задаётся только через окружение и не возвращается admin API. Настройки из админки применяются к
работающему backend сразу; при переключении `PARTNER_PROGRAM_ENABLED` текущая админская сессия
перечитывает публичные данные Mini App без перезапуска и полной перезагрузки страницы.

| Переменная | Назначение |
| --- | --- |
| `PARTNER_PROGRAM_ENABLED` | Включает новые заявки, атрибуцию и начисления. По умолчанию `False`. История и обработка уже созданных обязательств остаются доступны после выключения. |
| `PARTNER_AUTO_ENROLLMENT_ENABLED` | По умолчанию `False`. При применении через админку вместе с включённой партнёрской программой создаёт active-профили всем существующим неблокированным пользователям без заявок. При конфигурации из окружения, а также для новых пользователей, профиль создаётся в первом bot/Web App flow. Существующие paused/closed-профили, индивидуальные ставки и финансовая история не меняются. Выключение останавливает только последующие автоматические подключения и не удаляет созданные профили. |
| `PARTNER_REFERRAL_PROGRAM_DISABLED` | По умолчанию `False`. При включённой партнёрской программе блокирует обычные реферальные действия только у пользователей с партнёрским профилем. Их старые реферальные ссылки active-партнёра создают партнёрскую first-touch атрибуцию; ссылки paused/closed партнёра не создают атрибуцию. Остальные пользователи продолжают пользоваться обычной реферальной программой. Переключение не меняет существующие связи и бонусы задним числом. |
| `PARTNER_WITHDRAWALS_ENABLED` | Разрешает активным партнёрам создавать новые заявки на вывод; по умолчанию `True`. Обработка уже созданных заявок остаётся доступной после выключения. |
| `PARTNER_BALANCE_PAYMENT_ENABLED` | Разрешает active-партнёру полностью или частично оплачивать покупки партнёрским балансом. При частичной оплате остаток передаётся выбранному внешнему провайдеру с учётом его минимальной суммы; по умолчанию `True`. |
| `PARTNER_CLIENT_WELCOME_BONUS_ENABLED` | Разрешает один приветственный бонус новым клиентам, зарегистрированным по active партнёрской ссылке. Использует размер и тариф обычного реферального welcome-бонуса; по умолчанию `False`. |
| `PARTNER_CLIENT_PAYMENT_BONUS_ENABLED` | Начисляет клиенту партнёра дни из колонки бонуса приглашённому в матрице его тарифа; по умолчанию `False`. Старые платежи не обрабатываются задним числом. |
| `PARTNER_ONE_BONUS_PER_CLIENT` | Если включено, бонусные дни по тарифной матрице начисляются только за первый успешный платёж пользователя во всей истории, даже если он был до атрибуции или включения бонуса. Не влияет на обычную реферальную программу; по умолчанию `True`. |
| `PARTNER_DEFAULT_COMMISSION_BPS` | Ставка по умолчанию в базисных пунктах: `3000` означает 30%. Допустимо `0..10000`; индивидуальная ставка сохраняется в профиле партнёра и снимке начисления. |
| `PARTNER_COMMISSION_HOLD_DAYS` | Сколько дней начисление остаётся pending до перехода в доступный баланс: `0..365`, по умолчанию `0`. |
| `PARTNER_ELIGIBLE_CURRENCIES` | JSON-массив валют, например `["RUB","USD"]`; по умолчанию `["RUB"]`. Список не может быть пустым, балансы разных валют никогда не складываются. |
| `PARTNER_EXCLUDED_SALE_MODES` | JSON-массив внутренних sale mode, за которые комиссия не начисляется; по умолчанию `[]`. |
| `PARTNER_WITHDRAWAL_METHODS_JSON` | JSON-массив методов ручной выплаты; по умолчанию `[]`. Рекомендуется редактировать специализированной формой в админке. |
| `PARTNER_TELEGRAM_LINK_ENABLED`, `PARTNER_WEBAPP_LINK_ENABLED` | Включают независимые Telegram/Web App партнёрские ссылки; оба по умолчанию `True`, хотя бы один канал должен оставаться включённым. |
| `PARTNER_APPLICATION_MESSAGE_MAX_LENGTH` | Максимальная длина текста заявки: `10..10000`, по умолчанию `2000` символов. Минимальная длина самой заявки — 10 символов. |
| `PARTNER_MAX_ACTIVE_WITHDRAWALS` | Максимум одновременно активных заявок на вывод у партнёра: `1..50`, по умолчанию `3`. |
| `PARTNER_REAPPLICATION_ENABLED`, `PARTNER_REAPPLICATION_COOLDOWN_DAYS` | Разрешают повторную заявку после отказа и задают задержку `0..3650` дней. По умолчанию повторная подача выключена, задержка — `0`. Явное повторное открытие администратором учитывается отдельно. |
| `PARTNER_LIST_PAGE_LIMIT` | Верхняя граница размера страницы пользовательских и административных списков: `10..200`, по умолчанию `50`. |
| `PARTNER_APPLICATION_RATE_LIMIT_HOURS`, `PARTNER_WITHDRAWAL_RATE_LIMIT_SECONDS` | Серверные per-user ограничения частоты заявок: `1..8760` часов (по умолчанию `24`) и `1..3600` секунд (по умолчанию `10`) соответственно. |
| `PARTNER_AUDIT_RETENTION_DAYS`, `PARTNER_REQUISITES_RETENTION_DAYS` | Срок хранения партнёрского аудита (`0..3650`, `0` и значение по умолчанию означают бессрочное хранение) и ciphertext реквизитов завершённых выплат (`1..3650`, по умолчанию `90` дней). Маска и финансовая история сохраняются. |
| `PARTNER_REQUISITES_ENCRYPTION_KEY` | Только `.env`: urlsafe-base64 ключ AES длиной 16/24/32 байта. Для production используйте 32 байта. Без валидного ключа создание и раскрытие реквизитов fail-safe отключены. |
| `PARTNER_REQUISITES_KEY_ID` | Несекретная версия текущего ключа длиной до 32 символов, по умолчанию `v1`. Меняется только после атомарной ротации данных. |

Сгенерировать 32-байтовый ключ:

```bash
openssl rand -base64 32 | tr '+/' '-_'
```

Полная настройка, обработка выплат, отчёт сверки, ротация ключа и rollback описаны в
[руководстве по партнёрской программе](../features/partner-program.md).

## Поддержка

Подробный сценарий описан в разделе [поддержка пользователей / тикеты](../features/support.md).

| Переменная | Назначение |
| --- | --- |
| `SUPPORT_TICKETS_ENABLED` | Включает тикеты в Mini App. |
| `SUPPORT_ADMIN_TELEGRAM_NOTIFICATIONS_ENABLED` | Telegram/log уведомления администраторам о новых тикетах и ответах пользователей. |
| `SUPPORT_ADMIN_EMAIL_NOTIFICATIONS_ENABLED` | Email-уведомления администраторам. |
| `SUPPORT_TICKET_MAX_BODY_LENGTH` | Максимальная длина сообщения. |
| `SUPPORT_TICKET_MAX_SUBJECT_LENGTH` | Максимальная длина темы. |
| `SUPPORT_TICKET_RATE_LIMIT_PER_HOUR` | Лимит новых тикетов в час. |
| `SUPPORT_MESSAGE_RATE_LIMIT_PER_MINUTE` | Лимит сообщений пользователя в тикетах за минуту. |
| `SUPPORT_IMAGE_RATE_LIMIT_PER_DAY` | Суточный лимит изображений пользователя в тикетах. |
| `SUPPORT_ADMIN_NOTIFICATION_COOLDOWN_SECONDS` | Пауза между Telegram/log уведомлениями. |
| `SUPPORT_ADMIN_EMAIL_COOLDOWN_SECONDS` | Пауза между email-уведомлениями. |

## Логирование

Часть настроек доступна в админке.

| Переменная | Назначение |
| --- | --- |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. |
| `LOGS_PAGE_SIZE` | Размер страницы логов в админке. |
| `LOG_CHAT_ID` | Telegram chat/group ID для служебных уведомлений. |
| `LOG_THREAD_ID` | Topic/thread ID общего лог-чата. |
| `LOG_SUPPORT_THREAD_ID` | Topic/thread ID поддержки. |
| `LOG_NEW_USERS_THREAD_ID` | Отдельная тема. Регистрации и изменения аккаунтов. |
| `LOG_PAYMENTS_THREAD_ID` | Отдельная тема. Платежи. |
| `LOG_PROMO_ACTIVATIONS_THREAD_ID` | Отдельная тема. Активации кодов. |
| `LOG_TRIAL_ACTIVATIONS_THREAD_ID` | Отдельная тема. Активации пробного периода. |
| `LOG_SUSPICIOUS_ACTIVITY_THREAD_ID` | Отдельная тема. Подозрительная активность. |
| `LOG_PARTNER_THREAD_ID` | Отдельная тема. Партнёрская программа. |
| `LOG_PANEL_SYNC_THREAD_ID` | Отдельная тема. Синхронизация панели. |
| `LOG_DEBUG_THREAD_ID` | Отдельная тема. Отладочные логи сообщений. |
| `LOG_NEW_USERS` | Логировать регистрации, привязки способов входа, [начисления за первую привязку](../features/login-methods.md#награда-за-первую-привязку) и объединения аккаунтов. |
| `LOG_PAYMENT_FAILURES` | Отправлять в лог-чат сводку ошибок платежей по провайдеру за 10 минут и отдельную копию [уведомления о платеже без подтверждения выдачи](../features/payments.md#оплата-без-подтверждения-выдачи). По умолчанию выключено. Используется тема `LOG_PAYMENTS_THREAD_ID`. |
| `LOG_PAYMENTS` | Логировать платежи. |
| `LOG_SUPPORT` | Логировать тикеты поддержки. |
| `LOG_PROMO_ACTIVATIONS` | Логировать активации промокодов. |
| `LOG_TRIAL_ACTIVATIONS` | Логировать активации trial. |
| `LOG_SUSPICIOUS_ACTIVITY` | Логировать подозрительную активность. |
| `LOG_ADMIN_ACTIONS` | Логировать действия администраторов. |

Уведомления идут в один `LOG_CHAT_ID`. Если тема категории не задана,
используется `LOG_THREAD_ID`, а при его отсутствии — общая тема чата.

## Чеки, ссылки подключения и inline

| Переменная | Назначение |
| --- | --- |
| `NALOGO_INN` | ИНН самозанятого для LKNPD. |
| `NALOGO_PASSWORD` | Пароль LKNPD / «Мой налог». |
| `NALOGO_API_URL` | Базовый URL LKNPD API. |
| `NALOGO_RECEIPT_NAME_SUBSCRIPTION` | Название позиции чека подписки. |
| `NALOGO_RECEIPT_NAME_TRAFFIC` | Название позиции чека пакета трафика. |
| `CRYPT4_ENABLED` | Включает happ crypt4 для ссылок подключения. |
| `CRYPT4_REDIRECT_URL` | URL-обертка для кнопки подключения. |
| `CRYPT4_LINK_CACHE_TTL_SECONDS` | TTL кеша crypt4-ссылок. |
| `MY_DEVICES_SECTION_ENABLED` | Показывать раздел «Мои устройства». |
| `INLINE_REFERRAL_THUMBNAIL_URL` | Превью inline-результата рефералов. |
| `INLINE_USER_STATS_THUMBNAIL_URL` | Превью inline-результата пользовательской статистики. |
| `INLINE_FINANCIAL_STATS_THUMBNAIL_URL` | Превью inline-результата финансовой статистики. |
| `INLINE_SYSTEM_STATS_THUMBNAIL_URL` | Превью inline-результата системной статистики. |

Когда заданы `NALOGO_INN` и `NALOGO_PASSWORD`, Minishop регистрирует доход в «Мой налог» по
каждой успешной оплате YooKassa: подписки, трафика, устройств, пополнения баланса, подарка и
платного пробного периода. Чек отправляется после сохранения оплаты. Платёж хранит отметку об
отправке и номер чека, поэтому повторное уведомление YooKassa не регистрирует доход ещё раз. Если
«Мой налог» не подтвердил чек, оплата остаётся в силе, а backend пишет ошибку в журнал: проверьте
такой чек в «Мой налог» и при необходимости оформите его вручную.

Для оплаченного тарифа индивидуальная настройка внешнего сквада пользователя имеет приоритет над сквадом тарифа. При отсутствии обоих значений используется `USER_EXTERNAL_SQUAD_UUID`.

При включённом `MY_DEVICES_SECTION_ENABLED` пользователь может включить [очистку неактивных устройств](../features/web-app.md#очистка-неактивных-устройств) в настройках безопасности. Глобальное отключение раздела останавливает обработку для всех аккаунтов.

### Приветственный трафик
При положительном `REFERRAL_WELCOME_PREMIUM_GB` приглашённый получает указанный объём премиум-трафика вместо приветственных дней. По умолчанию значение равно нулю и сохраняется настройка `REFERRAL_WELCOME_BONUS_DAYS`. Минимальный объём — 0,001 ГБ. Если приветственная награда привязана к пробному периоду, магазин резервирует её при активации пробного периода. При наличии пробных премиум-сквадов трафик добавляется к пробному периоду. В остальных случаях начисление ожидает активации подписки с премиум-сквадами.

### Награда за первую привязку

В настройках «Способы входа» у Telegram, email, Google, Яндекса, Discord и passkey есть отдельный переключатель и три поля награды. Настройки окружения используют префикс LINK_REWARD_<МЕТОД>_ с полями ENABLED, DAYS, REGULAR_GB, PREMIUM_GB. По умолчанию выдача выключена. Дни и оба вида трафика суммируются, трафик ждёт подходящей подписки. Первая явная привязка учитывается даже при выключенной награде. Регистрация, автоматический вход и перенос при объединении сохраняют историю и не создают награду. Каждый OAuth-провайдер считается отдельно, все ключи доступа считаются одним способом. При обновлении существующие привязки учитываются как использованные.

`SUBSCRIPTION_GRACE_ENABLED` включает льготный период. `SUBSCRIPTION_GRACE_DAYS` задаёт его длительность от 1 до 30 дней. На новой установке льгота выключена, для включения предложено 3 дня. При выключении выбранная длительность сохраняется. Для работы нужен внутренний сквад `SUBSCRIPTION_GRACE_INTERNAL_UUID`. Внешний профиль `SUBSCRIPTION_GRACE_EXTERNAL_UUID` необязателен. Выключение завершает действующие льготы на следующем проходе воркера.

При обновлении старой установки с одной настройкой длительности положительное значение сохраняет льготу включённой. Значение 0 сохраняет льготу выключенной и задаёт 3 дня для следующего включения. Явно указанный `SUBSCRIPTION_GRACE_ENABLED` имеет приоритет над прежней длительностью в окружении.
