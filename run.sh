#!/usr/bin/env bash
# Единый запуск платформы ForWay: PostgreSQL -> БД -> демо-данные -> фронтенд -> сервер.
#
# Использование:
#   bash run.sh              продакшн-режим: uvicorn отдаёт API + собранный фронт на :8000
#   bash run.sh --dev        режим разработки: uvicorn :8000 + vite dev :5173 (hot reload)
#   bash run.sh --build      принудительная пересборка фронтенда перед запуском
#   bash run.sh --port 9000  другой порт (по умолчанию 8000)
#   PORT=9000 bash run.sh    то же через переменную окружения
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PORT="${PORT:-8000}"
MODE="prod"
FORCE_BUILD=0
SEED=1
while [[ $# -gt 0 ]]; do
    case "$1" in
        --dev)   MODE="dev"; shift ;;
        --build) FORCE_BUILD=1; shift ;;
        --no-seed) SEED=0; shift ;;
        --port)  PORT="$2"; shift 2 ;;
        *) echo "Неизвестный аргумент: $1"; exit 1 ;;
    esac
done

PSQL_BIN="/c/Program Files/PostgreSQL/18/bin/psql.exe"
[ -x "$PSQL_BIN" ] || PSQL_BIN="psql"
PG_ISREADY="/c/Program Files/PostgreSQL/18/bin/pg_isready.exe"
[ -x "$PG_ISREADY" ] || PG_ISREADY="pg_isready"
PSQL=("$PSQL_BIN" -U postgres -h 127.0.0.1 -d forway -X -q -tAc)
PY="$ROOT/backend/.venv/Scripts/python.exe"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# --- 1. PostgreSQL -----------------------------------------------------------
step "Проверка PostgreSQL"
if ! "$PG_ISREADY" -h 127.0.0.1 -p 5432 >/dev/null 2>&1; then
    echo "Сервер PostgreSQL не отвечает, пробую запустить службу..."
    net start postgresql-x64-18 >/dev/null 2>&1 || {
        echo "Не удалось запустить службу postgresql-x64-18 (нужны права администратора)."
        echo "Запустите её вручную: services.msc -> postgresql-x64-18 -> Запустить"
        exit 1
    }
    for _ in $(seq 1 30); do
        "$PG_ISREADY" -h 127.0.0.1 -p 5432 >/dev/null 2>&1 && break
        sleep 1
    done
fi
echo "PostgreSQL готов."

# --- 2. База данных (идемпотентно) -------------------------------------------
step "Проверка базы данных forway"
if ! "$PSQL_BIN" -U postgres -h 127.0.0.1 -d postgres -X -q -tAc "SELECT 1 FROM pg_database WHERE datname='forway'" | grep -q 1; then
    bash "$ROOT/scripts/deploy_db.sh"
else
    echo "База forway на месте."
fi

# --- 3. Демо-данные (контрольный пример ТЗ §4.2) -----------------------------
step "Проверка данных"
USERS_COUNT=$("${PSQL[@]}" "SELECT count(*) FROM forway.users" | tr -d ' \r')
if [[ "$USERS_COUNT" == "0" && "$SEED" == "1" && -f scripts/seed_control_example.py ]]; then
    echo "База пустая, загружаю контрольный пример (см. ТЗ §4.2)..."
    "$PY" "$ROOT/scripts/seed_control_example.py"
elif [[ "$USERS_COUNT" == "0" ]]; then
    echo "База пустая (сид пропущен: --no-seed или скрипт отсутствует)."
else
    echo "Данные на месте (пользователей: $USERS_COUNT)."
fi

# --- 4. Фронтенд --------------------------------------------------------------
if [[ "$MODE" == "prod" ]]; then
    step "Фронтенд"
    if [[ "$FORCE_BUILD" == "1" || ! -d frontend/dist ]]; then
        if [[ ! -d frontend/node_modules ]]; then
            echo "Установка npm-зависимостей..."
            (cd frontend && npm install) || { echo "npm install не удался"; exit 1; }
        fi
        echo "Сборка frontend..."
        (cd frontend && npm run build) || { echo "Сборка frontend не удалась"; exit 1; }
    else
        echo "Сборка есть (frontend/dist). Пересборка: bash run.sh --build"
    fi
fi

# --- 5. Занятость порта -------------------------------------------------------
step "Порт $PORT"
if "$PY" -c "import socket,sys; sys.exit(0 if socket.socket().connect_ex(('127.0.0.1', $PORT)) == 0 else 1)"; then
    echo "Порт $PORT уже занят — остановите предыдущий экземпляр или укажите --port."
    exit 1
fi

# --- 6. Запуск -----------------------------------------------------------------
step "Запуск ForWay"
cleanup() { [[ -n "${VITE_PID:-}" ]] && kill "$VITE_PID" 2>/dev/null; }
trap cleanup INT TERM

if [[ "$MODE" == "dev" ]]; then
    echo "API:        http://127.0.0.1:$PORT (документация: /docs)"
    echo "Фронтенд:   http://localhost:5173"
    (cd frontend && npm run dev) & VITE_PID=$!
    sleep 3
    (cd backend && "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT")
else
    echo "Сайт:       http://localhost:$PORT   (снаружи: http://<IP-сервера>:$PORT)"
    echo "Документация API: http://localhost:$PORT/docs"
    (cd backend && "$PY" -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT")
fi
