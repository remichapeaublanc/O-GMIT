#!/bin/bash
echo "🛠️  Installation de l'Agent O-GMIT v6.3..."

# 1. Vérification Rsync Homebrew (Critique pour la barre de progression)
if [ -f "/opt/homebrew/bin/rsync" ] || [ -f "/usr/local/bin/rsync" ]; then
    echo "✅ Rsync moderne détecté."
else
    echo "⚠️  ATTENTION : Rsync Homebrew non trouvé."
    echo "   La barre de progression risque de ne pas fonctionner."
    echo "👉 Veuillez installer : brew install rsync"
    read -p "Appuyez sur Entrée pour continuer quand même..."
fi

# 2. Création de l'environnement virtuel Python
if [ -d "venv" ]; then
    echo "📦 L'environnement virtuel existe déjà."
else
    echo "📦 Création de l'environnement virtuel (venv)..."
    python3 -m venv venv
fi

# 3. Installation des dépendances
echo "⬇️  Installation des librairies Python..."
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 4. Lancement de l'Assistant de Configuration
echo ""
echo "🚀 Lancement de l'Assistant de Configuration..."
python3 setup_wizard.py

# Fin
# Note : Le setup_wizard affiche le message de fin.