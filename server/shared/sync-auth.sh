#!/bin/bash
# Synchronise le module shared/auth vers tous les dashboards
# Usage: ./sync-auth.sh

SHARED_AUTH="/Volumes/appdata/o-gmit/shared/auth"
BRIQUES="backup prep notes edit"

echo "=== Synchronisation shared/auth vers tous les dashboards ==="

for brique in $BRIQUES; do
    dest="/Volumes/appdata/o-gmit/$brique/dash/src/shared/auth"
    echo "-> $brique: $dest"
    mkdir -p "$dest"
    cp "$SHARED_AUTH"/*.ts "$dest/" 2>/dev/null
    cp "$SHARED_AUTH"/*.tsx "$dest/" 2>/dev/null
done

echo "=== Synchronisation terminée ==="
