# async-httpbin-gateway

Асинхронний HTTP-шлюз до httpbin: FastAPI + httpx, Python 3.12, повністю async —
жодного блокуючого виклику в event loop. Залежностями керує
[uv](https://docs.astral.sh/uv/): точні версії — у `pyproject.toml`, хеші Wheel-ів —
у `uv.lock`;

## Ендпоінти

| Метод | Шлях | Що робить |
|---|---|---|
| `GET` | `/get?foo=bar` | Проксує `{UPSTREAM}/get` з тими ж query-параметрами; відповідь доповнюється полем `"patched": true` |
| `POST` | `/post` | Пересилає довільне JSON-тіло на `{UPSTREAM}/post`; повертає `form` (те, що надіслали) та `origin` |
| `GET` | `/html` | `{UPSTREAM}/html`, де кожне слово `so` замінено на `#so#` (теги, атрибути, script/style не чіпаються) |
| `GET` | `/stream/{n}` | Потоково проксує `{UPSTREAM}/stream-bytes/{n}` (0 ≤ n ≤ 102400); клієнт отримує байти до завершення відповіді upstream |
| `GET` | `/healthz` | Liveness-проба сервісу (upstream не опитується) |

Помилки upstream ніколи не повертають 500: недоступний — `503`, таймаут — `504`,
погана відповідь — `502` з JSON-тілом `{"error": {"code": ..., "message": ...}}`.

## Запуск (docker compose — одна команда)

```bash
docker compose up --build
```

Піднімає шлюз на `http://localhost:8000` і локальний httpbin як upstream.
Додаткових налаштувань не потрібно. Образ збирається теж через uv
(`uv sync --frozen` зі `uv.lock`), тож у контейнері — ті самі версії залежностей,
що й локально.

## Приклади curl

```bash
# 1. JSON / GET
curl -s "http://localhost:8000/get?foo=bar"
# {"args":{"foo":"bar"},"headers":{...},"origin":"...","url":"...","patched":true}

# 2. JSON / POST (довільне JSON-тіло)
curl -s -X POST "http://localhost:8000/post" \
  -H "Content-Type: application/json" \
  -d '{"a": 1, "nested": {"list": [1, 2]}}'
# {"form":{"a":1,"nested":{"list":[1,2]}},"origin":"..."}

# 3. HTML (text/html, "so" -> "#so#")
curl -s "http://localhost:8000/html"

# 4. Стрімінг байтів: -N вимикає буферизацію на боці клієнта
curl -sN "http://localhost:8000/stream/1024" -o out.bin
ls -l out.bin    # рівно 1024 байти
```

## Локальний запуск (без Docker)

Потрібні Python 3.12 і [uv](https://docs.astral.sh/uv/)
([інсталяція](https://docs.astral.sh/uv/getting-started/installation/):
`curl -LsSf https://astral.sh/uv/install.sh | sh` або `brew install uv`).

```bash
uv sync                 # створює .venv і ставить точно те, що зафіксовано в uv.lock
uv run uvicorn src.main:create_app --factory --reload --port 8000
```

Upstream за замовчуванням — `http://httpbin` (сервіс із docker-compose). Локально
без compose задайте його через env:

```bash
UPSTREAM_URL=https://httpbin.org uv run uvicorn src.main:create_app --factory --port 8000
```

Або просто `make local-run` (те саме через uv; `make install-dev-deps` = `uv sync`).

## Тести

```bash
uv run pytest -v
```

Тести працюють проти замоканого upstream (`httpx.MockTransport`): недоступний
upstream, помилки транспорту, помилкові статуси й payload upstream, ретраї, валідація
вхідних даних. Додатково — два e2e-тести на реальних сокетах (uvicorn у самому тесті),
які доводять: перший байт стріму приходить клієнту **до** завершення відповіді upstream,
і розрив клієнтом з'єднання в середині стріму коректно закриває upstream-відповідь.

## Лінт / типи

```bash
uv run ruff check src tests    # без помилок
uv run ruff format src tests   # форматування
uv run mypy src                # без помилок
```

## Оновлення залежностей

```bash
uv lock --upgrade                  # усі пакети — до найсвіжіших
uv lock --upgrade-package fastapi  # один пакет
uv sync                             # застосувати до .venv
```

Оновлений `uv.lock` комітиться у репозиторій — оточення відтворюється детерміновано
(хеші Wheel-ів перевіряються при кожному `uv sync --frozen`).

## Конфігурація (змінні середовища)

| Змінна | Default | Опис |
|---|---|---|
| `UPSTREAM_URL` | `http://httpbin` | базова адреса upstream |
| `CONNECT_TIMEOUT` | `2.0` | с; таймаут на встановлення з'єднання |
| `READ_TIMEOUT` | `5.0` | с; таймаут читання; для стріму — idle між чанками |
| `WRITE_TIMEOUT` | `5.0` | с; таймаут запису тіла в upstream |
| `POOL_TIMEOUT` | `1.0` | с; очікування вільного з'єднання з пулу |
| `MAX_CONNECTIONS` | `100` | ліміт з'єднань до upstream |
| `MAX_KEEPALIVE_CONNECTIONS` | `20` | keep-alive з'єднання |
| `RETRY_ATTEMPTS` | `3` | спроби для ідемпотентних GET |
| `RETRY_BACKOFF` | `0.1` | с; база експоненційного backoff |
| `LOG_LEVEL` | `INFO` | рівень логування |

## Структура проєкту

```
src/
├── core/                 # конфігурація, спільний httpx-клієнт, обгортка upstream
│   ├── config.py         # Settings (pydantic-settings, env)
│   ├── dependencies.py   # build_client(): пул + таймаути по стадіях
│   └── upstream.py       # HttpbinClient (ретраї) + UpstreamStream (стрім)
├── gateway/
│   ├── application/      # FastAPI-ендпоінти, Pydantic-схеми, обробник помилок
│   ├── domain/           # доменні помилки та правила ретраїв
│   └── service/          # бізнес-логіка: проксі GET/POST, заміна "so", стрім
└── main.py               # create_app() / app
tests/                    # pytest: моки upstream + e2e на реальних сокетах
pyproject.toml + uv.lock  # точні піни версій + хеші (uv sync --frozen)
Dockerfile, docker-compose.yml, Makefile
```

Ключові рішення — у [DECISIONS.md](DECISIONS.md).
