#!/bin/bash
cd "$(dirname "$0")"

# Couleurs
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Redimensionner fenêtre (Plus joli)
printf '\e[8;30;80t'

clear
echo -e "${GREEN}📦 INSTALLATION O-GMIT AGENT v10.0${NC}"
echo "========================================"

# 1. Venv
if [ ! -d "venv" ]; then
    echo -e "\n🛠️  Création de l'environnement virtuel..."
    python3 -m venv venv
fi
source venv/bin/activate

# 2. Dépendances
echo -e "\n⬇️  Vérification des librairies..."
pip install --upgrade pip --quiet

if [ -d "packages" ]; then
    echo -e "${GREEN}💎 Mode OFFLINE.${NC}"
    pip install --no-index --find-links=packages -r requirements.txt > /dev/null
else
    echo -e "${YELLOW}☁️  Mode ONLINE.${NC}"
    pip install -r requirements.txt > /dev/null
fi

if [ $? -ne 0 ]; then
    echo -e "\n${RED}❌ Erreur d'installation des dépendances.{NC}"
    read -p "Entrée pour quitter..."
    exit 1
fi

# 3. Wizard Python
# On passe la main au script interactif
python3 setup_wizard.py

# 4. FERMETURE PROPRE (Auto-Kill Terminal Window)
echo ""
echo -e "${GREEN}Fermeture automatique dans 3 secondes...${NC}"
sleep 3

# Commande AppleScript pour fermer la fenêtre courante du Terminal
osascript -e 'tell application "Terminal" to close first window' & exit