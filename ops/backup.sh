#!/usr/bin/env bash
# Резервное копирование БД ForWay (ТЗ §1.4.2, §4.1.5).
# Ежедневный логический дамп pg_dump формата custom от роли forway_backup (только чтение),
# хранение 14 ежедневных и 8 еженедельных копий. Доступ к копиям — у администраторов.
#
# Ручной запуск:  bash ops/backup.sh
# Планировщик (cron, Linux):  0 2 * * * /путь/ops/backup.sh
# Планировщик (Windows):      ops\backup.bat через «Планировщик заданий» (ежедневно 02:00)
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-$(dirname "$0")/../backups}"
mkdir -p "$BACKUP_DIR"

DUMP="/c/Program Files/PostgreSQL/18/bin/pg_dump.exe"
[ -x "$DUMP" ] || DUMP="pg_dump"

DATE=$(date +%F)
FILE="$BACKUP_DIR/forway_$DATE.dump"

# Роль forway_backup имеет только право чтения (pg_read_all_data, BYPASSRLS — ТЗ §3.3)
PGPASSWORD="${PGPASSWORD:-bk_Pa55-change-me}" "$DUMP" -U forway_backup -h 127.0.0.1 \
    -d forway -n forway -Fc -f "$FILE"

# Еженедельная копия (по воскресеньям), ротация: 8 недель
if [ "$(date +%u)" = "7" ]; then
    WEEK_FILE="$BACKUP_DIR/forway_week_$(date +%Y%W).dump"
    cp "$FILE" "$WEEK_FILE"
    find "$BACKUP_DIR" -name 'forway_week_*.dump' -mtime +56 -delete
fi

# Ротация ежедневных копий: 14 дней
find "$BACKUP_DIR" -name 'forway_2*.dump' -mtime +14 -delete

echo "Резервная копия создана: $FILE"

# Восстановление (ТЗ §4.1.5) — в новую БД со сверкой количества записей:
#   createdb forway_restore
#   pg_restore -U postgres -h 127.0.0.1 -d forway_restore --no-owner "$FILE"
