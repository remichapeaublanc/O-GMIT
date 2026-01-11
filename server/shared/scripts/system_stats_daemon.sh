#!/bin/bash
# O-GMIT System Stats Daemon
# Lance le collecteur en boucle toutes les 5 secondes
# Usage: nohup /mnt/user/appdata/o-gmit/shared/scripts/system_stats_daemon.sh &
# v1.0.0 - 2026-01-10

SCRIPT_DIR="/mnt/user/appdata/o-gmit/shared/scripts"
COLLECTOR="$SCRIPT_DIR/collect_system_stats.sh"
INTERVAL=5

echo "[$(date)] Starting O-GMIT System Stats Daemon (interval: ${INTERVAL}s)"

while true; do
    if [ -x "$COLLECTOR" ]; then
        "$COLLECTOR"
    else
        echo "[$(date)] ERROR: Collector script not found or not executable: $COLLECTOR"
    fi
    sleep $INTERVAL
done
