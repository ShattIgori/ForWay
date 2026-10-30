#!/usr/bin/env bash
# Развёртывание базы данных ForWay (порядок скриптов — ТЗ §4.1.3).
# Идемпотентен: если схема forway уже существует, ничего не делает.
# При trust-аутентификации локальных подключений пароль не требуется;
# иначе задайте PGPASSWORD — пароль суперпользователя postgres:
#   PGPASSWORD='...' bash scripts/deploy_db.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PSQL_BIN="/c/Program Files/PostgreSQL/18/bin/psql.exe"
[ -x "$PSQL_BIN" ] || PSQL_BIN="psql"
PSQL=("$PSQL_BIN" -U postgres -h 127.0.0.1 -v ON_ERROR_STOP=1 -X -q)

if "${PSQL[@]}" -d forway -tAc "SELECT 1 FROM information_schema.schemata WHERE schema_name='forway'" 2>/dev/null | grep -q 1; then
    echo "==> Схема forway уже развёрнута — пропуск (для пересоздания удалите базу forway)"
    exit 0
fi

echo "==> Создание базы forway"
"${PSQL[@]}" -c "CREATE DATABASE forway"

for script in db/01_schema.sql db/02_logic.sql db/03_security.sql db/04_reference.sql; do
    echo "==> $script"
    "${PSQL[@]}" -d forway -f "$script"
done

echo "==> Проверка"
"${PSQL[@]}" -d forway -c "SELECT count(*) AS tables FROM pg_tables WHERE schemaname='forway'"
"${PSQL[@]}" -d forway -c "SELECT count(*) AS rls_policies FROM pg_policies WHERE schemaname='forway'"
"${PSQL[@]}" -d forway -c "SELECT role_code FROM forway.roles ORDER BY rank DESC"
echo "Готово."
