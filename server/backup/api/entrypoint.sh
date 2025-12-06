#!/bin/bash
# Entrypoint script pour O-GMIT API
# Crée les dossiers nécessaires s'ils n'existent pas

set -e

# Créer le dossier data s'il n'existe pas
mkdir -p /app/data
mkdir -p /app/config

echo "✅ Dossiers vérifiés: /app/data, /app/config"

# Lancer la commande passée en argument (uvicorn)
exec "$@"
