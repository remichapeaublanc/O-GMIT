#!/bin/bash
# O-GMIT Brique 3 - Start script

# Lancer Nginx pour la PWA (port 8030)
nginx -g 'daemon off;' &

# Lancer l'API (port 9003)
uvicorn main:app --host 0.0.0.0 --port 9003 --reload
