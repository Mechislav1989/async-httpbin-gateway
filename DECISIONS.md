# DECISIONS

**Витрачений час:** ≈ 6 години чистого часу (код + тести + докеризація).

## Ключові рішення

- **Архітектура**: application -> service -> core -> domain (domain незалежний); core/upstream.py мапить помилки httpx у доменні, exception_handler.py — у HTTP-статуси.
- **Помилки**: клієнту — код і загальне повідомлення, деталі — в лог; ValidationError -> 502. Connect/DNS -> 503 upstream_unavailable; таймаути -> 504 upstream_timeout; пул вичерпано -> 503 gateway_overloaded + Retry-After: 1; 4xx/5xx/обрив/невалідний JSON -> 502 upstream_bad_response.
- **Один спільний `httpx.AsyncClient` у `lifespan`** (інакше кожен запит платить за TCP/TLS handshake). Таймаути по стадіях: connect 2 с, read 5 с, write 5 с, pool 1 с; для стріму `read` — таймаут простою між чанками, а не дедлайн на все тіло. Пул обмежений: при вичерпанні запит чекає не довше `pool_timeout` і отримує 503, а не чергується без меж. Окремий `Semaphore` не додавав — його роль уже виконує `Limits` + `pool_timeout`.
- **Retry лише там, де безпечно**: ідемпотентні GET (`/get`, `/html`, відкриття `/stream` до першого байта) і лише connect-помилки або upstream 502/503/504; backoff експоненційний з jitter. Не ретраїться: POST (не ідемпотентний), таймаути (повтор множить затримку для клієнта), 4xx.
- **Стрімінг**: send(stream=True) до StreamingResponse, async-генератор без черги, обрив посеред тіла не маскується, закриття через finally + BackgroundTask; розрив клієнта перевірено e2e на uvicorn.
- **Нюанси контракту**: form береться з json відповіді httpbin з fallback на form; query — через multi_items(); заміна «so» — цілим словом, case-sensitive, без торкання розмітки/скриптів; /stream/{n} — 0..100 КіБ; args приймає str і list[str].


## Свідомо не зроблено / спрощено

- Без request-id, JSON-логів, метрик, трейсингу, rate limit, ліміту тіла POST та auth (зона reverse proxy).
- Circuit breaker: retry і таймаути вже обмежують час очікування; breaker — логічний наступний крок.
- Заміну «so» не винесено з event loop: сторінка ~4 КБ, накладні витрати більші за виграш; якби сторінки зросли — `asyncio.to_thread`.

## Що змінив би для продакшену

- Структуроване JSON-логування з request-id (прокидається в upstream і клієнту), метрики латентності/помилок per-endpoint, alerting на 5xx.
- Загальний дедлайн на запит (бюджет часу на всю обробку, а не лише per-stage таймаути) і circuit breaker на upstream.
- Горизонтальне масштабування кількома репліками за load balancer, readiness-проба, pin базового образу по digest.
