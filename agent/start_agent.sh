#!/bin/bash
cd "$(dirname "$0")"
echo "🚀 Lancement de l'Agent O-GMIT..."
source venv/bin/activate
python3 src/main.py