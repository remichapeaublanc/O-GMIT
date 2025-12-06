#!/bin/bash
#
# O-GMIT v12.0 - Installateur Unifié
# Point d'entrée unique pour toutes les installations
#
# MIGRATION: Les paramètres réseau sont lus depuis installer_config.json
#

cd "$(dirname "$0")"

# Couleurs
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# Configuration
GITHUB_REPO="https://github.com/remichapeaublanc/O-GMIT.git"
AGENT_DIR="."  # Installation Offline : fichiers à la racine
CONFIG_FILE="installer_config.json"
CACHE_FILE="$HOME/.ogmit_installer_cache"
INSTALLER_DIR="$(cd "$(dirname "$0")" && pwd)"

# --- CHARGEMENT CONFIGURATION CENTRALISÉE ---
# Lire les valeurs depuis installer_config.json (source de vérité)
# IMPORTANT: Les fallbacks 'localhost' sont volontairement inutilisables
# pour forcer la configuration correcte via installer_config.json
if [[ -f "$CONFIG_FILE" ]]; then
    NAS_LOCAL_NAME=$(python3 -c "import json; print(json.load(open('$CONFIG_FILE')).get('nas_local_name', 'localhost'))" 2>/dev/null || echo "localhost")
    NAS_LOCAL_IP=$(python3 -c "import json; print(json.load(open('$CONFIG_FILE')).get('nas_local_ip', 'localhost'))" 2>/dev/null || echo "localhost")
    NAS_VPN_NAME=$(python3 -c "import json; print(json.load(open('$CONFIG_FILE')).get('nas_vpn_name', 'localhost'))" 2>/dev/null || echo "localhost")
    API_PORT=$(python3 -c "import json; print(json.load(open('$CONFIG_FILE')).get('api_port', '9001'))" 2>/dev/null || echo "9001")
    SMB_PATH=$(python3 -c "import json; print(json.load(open('$CONFIG_FILE')).get('smb_path', '/Volumes/O-GMIT_Data'))" 2>/dev/null || echo "/Volumes/O-GMIT_Data")
    SMB_SHARE=$(python3 -c "import json; print(json.load(open('$CONFIG_FILE')).get('smb_share_name', 'O-GMIT_Data'))" 2>/dev/null || echo "O-GMIT_Data")
else
    # Valeurs par défaut si le fichier n'existe pas (échec explicite)
    echo -e "${RED}⚠️  ATTENTION: installer_config.json non trouvé!${NC}"
    echo -e "${YELLOW}   Les valeurs réseau par défaut (localhost) ne fonctionneront pas.${NC}"
    echo -e "${YELLOW}   Veuillez créer installer_config.json avec la configuration correcte.${NC}"
    echo ""
    NAS_LOCAL_NAME="localhost"
    NAS_LOCAL_IP="localhost"
    NAS_VPN_NAME="localhost"
    API_PORT="9001"
    SMB_PATH="/Volumes/O-GMIT_Data"
    SMB_SHARE="O-GMIT_Data"
fi

# Variables globales
API_TOKEN=""
AGENT_ID=""
API_BASE_URL=""
NAS_LOCAL_MOUNT="$SMB_PATH"
TRANSFER_MODE="LOCAL"

# Redimensionner fenêtre
printf '\e[8;35;100t'

# ============================================
# FONCTIONS UTILITAIRES
# ============================================

function clear_screen() {
    clear
}

function press_enter() {
    echo ""
    read -p "Appuyez sur Entrée pour continuer..."
}

function ask_yes_no() {
    local question=$1
    local default=${2:-"o"}
    local suffix=" [O/n]"
    [[ $default == "n" ]] && suffix=" [o/N]"

    read -p "$question$suffix : " -r
    [[ -z $REPLY ]] && REPLY=$default
    [[ $REPLY =~ ^[OoYy]$ ]]
}

function ask_input() {
    local prompt=$1
    local default=$2
    local d_text=""
    [[ -n $default ]] && d_text=" [$default]"

    read -p "$prompt$d_text: " -r
    [[ -z $REPLY ]] && REPLY=$default

    # Expanser le tilde ~ en chemin absolu
    REPLY="${REPLY/#\~/$HOME}"

    echo "$REPLY"
}

function check_git_installed() {
    if ! command -v git &> /dev/null; then
        echo -e "${RED}❌ Git n'est pas installé.${NC}"
        echo ""
        echo "Pour installer Git :"
        echo "  brew install git"
        echo ""
        echo "Ou téléchargez-le : https://git-scm.com/download/mac"
        return 1
    fi
    return 0
}

function check_server_connection() {
    local host=$1
    local port=${2:-$API_PORT}
    local url="http://${host}:${port}"

    echo -e "   ${CYAN}☕ Test connexion : $url...${NC}"
    if curl -s --connect-timeout 2 "$url/" > /dev/null 2>&1; then
        echo -e "   ${GREEN}✅ Serveur accessible${NC}"
        return 0
    else
        echo -e "   ${RED}❌ Serveur inaccessible${NC}"
        return 1
    fi
}

function get_volumes() {
    ls /Volumes 2>/dev/null | grep -v "^Macintosh HD" | grep -v "^\." || true
}

function save_last_path() {
    local path=$1
    echo "$path" > "$CACHE_FILE"
}

function load_last_path() {
    if [[ -f "$CACHE_FILE" ]]; then
        cat "$CACHE_FILE"
    fi
}

function validate_install_path() {
    local target_path=$1
    local target_abs=$(cd "$target_path" 2>/dev/null && pwd || echo "$target_path")

    # Interdire installation dans le dossier de l'installer
    if [[ "$target_abs" == "$INSTALLER_DIR" ]]; then
        echo -e "${RED}❌ ERREUR : Installation dans le dossier de l'installer interdite !${NC}"
        echo ""
        echo "Le dossier de l'installer est réservé :"
        echo "  $INSTALLER_DIR"
        echo ""
        echo "L'installation doit se faire dans un dossier séparé."
        echo "Suggestions :"
        echo "  • ~/Documents/O-GMIT"
        echo "  • ~/Desktop/O-GMIT"
        echo ""
        return 1
    fi
    return 0
}

function mount_smb_volume() {
    local host=$1
    local volume="O-GMIT_Data"

    echo -e "${CYAN}🔗 Tentative de montage SMB...${NC}"
    echo "  Adresse : smb://$host/$volume"
    echo ""

    # Ouvrir le Finder pour montage
    open "smb://$host/$volume" 2>/dev/null

    echo "Une fenêtre Finder s'est ouverte pour le montage."
    echo "Veuillez entrer les identifiants si demandé :"
    echo "  • Utilisateur : ogmit_agent"
    echo "  • Mot de passe : [demandez au responsable]"
    echo ""

    read -p "Appuyez sur Entrée une fois le volume monté..."

    # Vérifier si le volume est maintenant monté
    if echo "$(get_volumes)" | grep -q "$volume"; then
        echo -e "${GREEN}✅ Volume '$volume' monté avec succès${NC}"
        return 0
    else
        echo -e "${YELLOW}⚠️ Volume toujours non détecté${NC}"
        return 1
    fi
}

function launch_agent() {
    local agent_path=$1

    echo ""
    echo -e "${CYAN}🚀 Lancement de l'agent...${NC}"

    # Trouver le script de lancement
    local launch_script=""
    local agent_dir=""

    if [[ -f "$agent_path/start_agent.sh" ]]; then
        launch_script="$agent_path/start_agent.sh"
        agent_dir="$agent_path"
    elif [[ -f "$agent_path/agent/start_agent.sh" ]]; then
        launch_script="$agent_path/agent/start_agent.sh"
        agent_dir="$agent_path/agent"
    fi

    if [[ -n "$launch_script" ]]; then
        chmod +x "$launch_script"

        # Lancer dans un nouveau Terminal (beta testing)
        osascript -e "tell application \"Terminal\" to do script \"clear && cd '$agent_dir' && ./start_agent.sh; echo; echo '⚠️  Agent arrêté. Fermeture dans 3s...'; sleep 3; exit\""
        osascript -e "tell application \"Terminal\" to activate"

        sleep 1
        echo -e "${GREEN}✅ Agent démarré dans nouveau Terminal${NC}"
        echo ""
        echo "Terminal propre avec titre 'O-GMIT Agent'"
        echo "Pour arrêter : Cmd+Q ou Ctrl+C (fenêtre se ferme auto)"
    else
        echo -e "${YELLOW}⚠️ Script de lancement introuvable${NC}"
        echo "Vous pouvez lancer manuellement depuis le raccourci Bureau."
    fi
}

function create_desktop_shortcut() {
    local target_dir=$1
    local desktop="$HOME/Desktop"
    local shortcut_path="$desktop/LANCER_OGMIT.command"

    cat > "$shortcut_path" <<EOF
#!/bin/bash
cd "$target_dir"
echo "🚀 Lancement O-GMIT..."
printf '\\e[8;30;100t'
./start_agent.sh
EOF

    chmod +x "$shortcut_path"
    echo -e "${GREEN}✅ Raccourci créé sur le Bureau${NC}"
}

# ============================================
# COLLECTE DES INFORMATIONS
# ============================================

function collect_common_info() {
    clear_screen
    echo -e "${BOLD}${BLUE}🔐 Configuration O-GMIT${NC}"
    echo "================================================"
    echo ""

    # 1. TOKEN API
    echo -e "${BOLD}1. Token API${NC}"
    echo -e "${YELLOW}Votre token personnel vous a été fourni par email.${NC}"
    echo -e "${YELLOW}Exemple : beta_testeur1_xxxxxxxxxxxxx${NC}"
    echo ""

    while [[ -z $API_TOKEN ]]; do
        API_TOKEN=$(ask_input "Entrez votre token API")
        if [[ -z $API_TOKEN ]]; then
            echo -e "${RED}❌ Le token ne peut pas être vide.${NC}"
        fi
    done
    echo -e "${GREEN}✅ Token configuré${NC}"
    echo ""

    # 2. MODE CONNEXION
    echo -e "${BOLD}2. Mode de Connexion${NC}"
    echo ""
    echo "  1. 🏢 Studio (Réseau Local)"
    echo "     └─ Vous êtes au studio, même WiFi que le NAS"
    echo ""
    echo "  2. 🌍 Extérieur (VPN Tailscale)"
    echo "     └─ Vous êtes à distance, connexion via Tailscale"
    echo ""

    local mode_choice
    while true; do
        mode_choice=$(ask_input "Votre mode" "1")

        if [[ $mode_choice == "1" ]]; then
            echo ""
            echo -e "${CYAN}🔍 Test connexion locale...${NC}"
            if check_server_connection "$NAS_LOCAL_IP"; then
                API_BASE_URL="http://${NAS_LOCAL_IP}:${API_PORT}"
                break
            elif check_server_connection "$NAS_LOCAL_NAME"; then
                API_BASE_URL="http://${NAS_LOCAL_NAME}:${API_PORT}"
                break
            else
                echo -e "${RED}❌ Serveur local introuvable.${NC}"
                if ask_yes_no "Réessayer ?"; then
                    continue
                else
                    local manual_host=$(ask_input "Entrez l'adresse IP manuellement" "$NAS_LOCAL_IP")
                    API_BASE_URL="http://${manual_host}:${API_PORT}"
                    break
                fi
            fi
        elif [[ $mode_choice == "2" ]]; then
            echo ""
            echo -e "${CYAN}🔍 Test connexion VPN...${NC}"
            if check_server_connection "$NAS_VPN_NAME"; then
                API_BASE_URL="http://${NAS_VPN_NAME}:${API_PORT}"
                break
            else
                echo -e "${RED}❌ Échec connexion VPN.${NC}"
                echo -e "${YELLOW}👉 Avez-vous lancé Tailscale ?${NC}"
                if ask_yes_no "Réessayer ?"; then
                    continue
                else
                    echo -e "${YELLOW}⚠️ Configuration forcée.${NC}"
                    API_BASE_URL="http://${NAS_VPN_NAME}:${API_PORT}"
                    break
                fi
            fi
        else
            echo -e "${RED}Choix invalide.${NC}"
        fi
    done
    echo -e "${GREEN}✅ Mode configuré : $API_BASE_URL${NC}"
    echo ""

    # 3. IDENTIFIANT AGENT
    echo -e "${BOLD}3. Identifiant Agent${NC}"
    local hostname=$(hostname | cut -d'.' -f1)
    local unique_suffix=$(date +%s | tail -c 5)
    local default_id="${hostname}-${unique_suffix}"

    echo -e "${CYAN}Machine détectée : $hostname${NC}"
    if ask_yes_no "Utiliser '$default_id' ?"; then
        AGENT_ID=$default_id
    else
        AGENT_ID=$(ask_input "Nom de cet agent")
    fi
    echo -e "${GREEN}✅ Agent ID : $AGENT_ID${NC}"
    echo ""

    # 4. MONTAGE NAS
    echo -e "${BOLD}4. Volume NAS${NC}"
    local target_volume="O-GMIT_Data"

    if echo "$(get_volumes)" | grep -q "$target_volume"; then
        echo -e "${GREEN}✅ Volume '$target_volume' déjà monté${NC}"
        NAS_LOCAL_MOUNT="/Volumes/$target_volume"
    else
        echo -e "${YELLOW}⚠️ Volume '$target_volume' non trouvé${NC}"
        echo ""

        # Proposer montage automatique
        if ask_yes_no "Voulez-vous monter le volume automatiquement ?"; then
            # Déterminer l'adresse selon le mode de connexion
            local nas_host
            if [[ "$MODE_CONNEXION" == "1" ]]; then
                nas_host="$NAS_LOCAL_NAME"  # Réseau local
            else
                nas_host="$NAS_VPN_NAME"  # VPN Tailscale
            fi

            if mount_smb_volume "$nas_host"; then
                NAS_LOCAL_MOUNT="$SMB_PATH"
            else
                echo ""
                echo "Montage automatique échoué."
                NAS_LOCAL_MOUNT=$(ask_input "Chemin du volume (manuel)" "$SMB_PATH")
            fi
        else
            echo ""
            echo "Montage manuel requis :"
            echo "  1. Finder → Cmd+K"
            echo "  2. Adresse : smb://${NAS_LOCAL_NAME} (LAN) ou smb://${NAS_VPN_NAME} (VPN)"
            echo "  3. Volume : $SMB_SHARE"
            echo ""
            press_enter

            if echo "$(get_volumes)" | grep -q "$target_volume"; then
                NAS_LOCAL_MOUNT="/Volumes/$target_volume"
                echo -e "${GREEN}✅ Volume monté${NC}"
            else
                NAS_LOCAL_MOUNT=$(ask_input "Chemin du volume" "/Volumes/$target_volume")
            fi
        fi
    fi
    echo ""

    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}✅ Configuration collectée avec succès${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    press_enter
}

function write_env_file() {
    local env_path=$1

    cat > "$env_path" <<EOF
# O-GMIT Agent - Configuration
LOG_LEVEL=INFO
API_BASE_URL=$API_BASE_URL
API_TOKEN=$API_TOKEN
API_TIMEOUT=20
AGENT_ID=$AGENT_ID
NAS_LOCAL_MOUNT=$NAS_LOCAL_MOUNT
TRANSFER_MODE=$TRANSFER_MODE
LOG_TO_FILE=TRUE
EOF

    echo -e "${GREEN}✅ Configuration sauvegardée : $env_path${NC}"
}

# ============================================
# OPTION 1 : INSTALLATION OFFLINE
# ============================================

function install_offline() {
    clear_screen
    echo -e "${BOLD}${BLUE}📦 Installation Offline${NC}"
    echo "================================================"
    echo ""
    echo "Cette installation utilise les packages inclus dans ce ZIP."
    echo "Fonctionne sans connexion internet."
    echo ""
    press_enter

    # Collecter les infos
    collect_common_info

    clear_screen
    echo -e "${BOLD}${BLUE}📦 Installation en cours...${NC}"
    echo "================================================"
    echo ""

    # Vérifier que les fichiers nécessaires existent dans le dossier installer
    if [[ ! -f "$INSTALLER_DIR/requirements.txt" ]] || [[ ! -d "$INSTALLER_DIR/src" ]]; then
        echo -e "${RED}❌ Fichiers O-GMIT introuvables dans le dossier installer !${NC}"
        press_enter
        return 1
    fi

    # Demander où installer (avec cache)
    local cached_path=$(load_last_path)
    local default_path="${cached_path:-$HOME/Documents/O-GMIT}"

    echo -e "${CYAN}Dossier d'installation ZIP : $default_path${NC}"
    local install_base
    if ! ask_yes_no "Utiliser ce dossier ?"; then
        install_base=$(ask_input "Chemin d'installation" "$default_path")
    else
        install_base=$default_path
    fi

    # Valider le chemin (pas dans installer)
    if ! validate_install_path "$install_base"; then
        press_enter
        return 1
    fi

    # Vérifier si existe déjà
    if [[ -d "$install_base" ]]; then
        echo -e "${YELLOW}⚠️ Le dossier existe déjà : $install_base${NC}"
        if ! ask_yes_no "Supprimer et réinstaller ?"; then
            press_enter
            return 1
        fi
        rm -rf "$install_base"
    fi

    # Créer dossier et sous-dossier agent/
    echo ""
    echo -e "${CYAN}📁 Création structure...${NC}"
    mkdir -p "$install_base/agent"

    # Copier fichiers depuis installer vers installation
    echo -e "${CYAN}📋 Copie des fichiers...${NC}"
    cp -r "$INSTALLER_DIR/src" "$install_base/agent/"
    cp "$INSTALLER_DIR/requirements.txt" "$install_base/agent/"
    cp "$INSTALLER_DIR/setup_wizard.py" "$install_base/agent/"
    cp "$INSTALLER_DIR/start_agent.sh" "$install_base/agent/"
    [[ -f "$INSTALLER_DIR/.env.template" ]] && cp "$INSTALLER_DIR/.env.template" "$install_base/agent/"

    # Aller dans le dossier d'installation
    cd "$install_base/agent"

    # 1. Créer venv
    echo -e "${CYAN}🛠️  Création environnement Python...${NC}"
    python3 -m venv venv
    source venv/bin/activate

    # 2. Installer dépendances
    echo -e "${CYAN}📦 Installation dépendances...${NC}"
    pip install --upgrade pip --quiet

    # Utiliser packages/ du dossier installer
    if [[ -d "$INSTALLER_DIR/packages" ]]; then
        echo -e "${GREEN}💎 Mode OFFLINE - packages inclus${NC}"
        pip install --no-index --find-links="$INSTALLER_DIR/packages" -r requirements.txt --quiet
    else
        echo -e "${YELLOW}☁️  Mode ONLINE - téléchargement depuis PyPI${NC}"
        pip install -r requirements.txt --quiet
    fi

    if [[ $? -ne 0 ]]; then
        echo -e "${RED}❌ Erreur installation dépendances${NC}"
        press_enter
        return 1
    fi

    # 3. Écrire .env
    echo -e "${CYAN}📝 Création configuration...${NC}"
    write_env_file ".env"

    # 4. Créer raccourci
    echo -e "${CYAN}🔗 Création raccourci Bureau...${NC}"
    create_desktop_shortcut "$(pwd)"

    # Sauvegarder le chemin d'installation
    save_last_path "$install_base"

    echo ""
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}🎉 Installation Offline terminée !${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo "Installation : $install_base/agent"
    echo ""

    # Lancer l'agent automatiquement
    launch_agent "$install_base"

    echo ""
    echo "Raccourci Bureau : LANCER_OGMIT.command"
    echo ""
    press_enter
}

# ============================================
# OPTION 2 : INSTALLATION GIT
# ============================================

function install_git() {
    clear_screen
    echo -e "${BOLD}${BLUE}🔧 Installation Git${NC}"
    echo "================================================"
    echo ""
    echo "Cette installation clone le repo GitHub."
    echo "Avantage : Mises à jour ultra-rapides (./update.sh)"
    echo ""

    # Vérifier Git
    if ! check_git_installed; then
        press_enter
        return 1
    fi

    press_enter

    # Collecter les infos
    collect_common_info

    clear_screen
    echo -e "${BOLD}${BLUE}🔧 Installation Git en cours...${NC}"
    echo "================================================"
    echo ""

    # Demander où installer (cache seulement si contient -GitHub)
    local cached_path=$(load_last_path)
    local default_path="$HOME/Documents/O-GMIT-GitHub"

    # Utiliser cache seulement s'il contient déjà -GitHub (sinon c'est un chemin ZIP)
    if [[ -n "$cached_path" ]] && [[ "$cached_path" == *"-GitHub"* ]]; then
        default_path="$cached_path"
    fi

    echo -e "${CYAN}Dossier d'installation Git : $default_path${NC}"
    local install_base
    if ! ask_yes_no "Utiliser ce dossier ?"; then
        install_base=$(ask_input "Chemin d'installation" "$default_path")
    else
        install_base=$default_path
    fi

    # Valider le chemin (pas dans installer)
    if ! validate_install_path "$install_base"; then
        press_enter
        return 1
    fi

    # Vérifier si existe déjà
    if [[ -d "$install_base" ]]; then
        echo -e "${YELLOW}⚠️ Le dossier existe déjà : $install_base${NC}"
        if ! ask_yes_no "Supprimer et réinstaller ?"; then
            press_enter
            return 1
        fi
        rm -rf "$install_base"
    fi

    # Aller dans un dossier sûr avant de cloner (évite "Operation not permitted")
    cd "$HOME"

    # Cloner
    echo ""
    echo -e "${CYAN}📥 Clone depuis GitHub...${NC}"
    echo "URL : $GITHUB_REPO"
    echo ""

    git clone "$GITHUB_REPO" "$install_base"

    if [[ $? -ne 0 ]]; then
        echo -e "${RED}❌ Erreur lors du clone${NC}"
        echo ""
        echo "Possibles causes :"
        echo "  - Pas d'accès internet"
        echo "  - Pas d'accès au repo privé (invitation GitHub requise)"
        echo ""
        press_enter
        return 1
    fi

    cd "$install_base/agent"

    # Créer venv
    echo ""
    echo -e "${CYAN}🛠️  Création environnement Python...${NC}"
    python3 -m venv venv
    source venv/bin/activate

    # Installer dépendances
    echo -e "${CYAN}📦 Installation dépendances...${NC}"
    pip install --upgrade pip --quiet
    pip install -r requirements.txt --quiet

    if [[ $? -ne 0 ]]; then
        echo -e "${RED}❌ Erreur installation dépendances${NC}"
        press_enter
        return 1
    fi

    # Écrire .env
    echo -e "${CYAN}📝 Création configuration...${NC}"
    write_env_file ".env"

    # Créer raccourci
    echo -e "${CYAN}🔗 Création raccourci Bureau...${NC}"
    create_desktop_shortcut "$(pwd)"

    # Sauvegarder le chemin d'installation
    save_last_path "$install_base"

    echo ""
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}🎉 Installation Git terminée !${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo "Installation : $install_base/agent"
    echo ""

    # Lancer l'agent automatiquement
    launch_agent "$install_base"

    echo ""
    echo "Raccourci Bureau : LANCER_OGMIT.command"
    echo ""
    echo "Pour les mises à jour futures :"
    echo "  cd $install_base/agent"
    echo "  ./update.sh"
    echo ""
    press_enter
}

# ============================================
# OPTION 3 : MISE À JOUR / MIGRATION
# ============================================

function update_git() {
    clear_screen
    echo -e "${BOLD}${BLUE}🔄 Mise à Jour / Migration${NC}"
    echo "================================================"
    echo ""

    # Trouver l'installation
    local install_dir=""

    # Chercher dans les endroits communs
    if [[ -d "$HOME/Documents/O-GMIT" ]]; then
        install_dir="$HOME/Documents/O-GMIT"
    fi

    if [[ -z $install_dir ]]; then
        echo -e "${YELLOW}⚠️ Installation O-GMIT introuvable${NC}"
        echo ""
        local user_path
        user_path=$(ask_input "Chemin de votre installation O-GMIT" "$HOME/Documents/O-GMIT")

        if [[ ! -d "$user_path" ]]; then
            echo -e "${RED}❌ Dossier introuvable : $user_path${NC}"
            press_enter
            return 1
        fi
        install_dir="$user_path"
    fi

    echo -e "${GREEN}✅ Installation trouvée : $install_dir${NC}"
    echo ""

    # Détecter le type d'installation
    cd "$install_dir"

    if [[ -d ".git" ]]; then
        # Installation Git
        echo -e "${CYAN}📌 Type : Installation Git${NC}"
        echo ""

        if [[ ! -f "agent/update.sh" ]]; then
            echo -e "${RED}❌ Script update.sh introuvable dans agent/${NC}"
            echo ""
            echo "Installation Git incomplète. Réinstallez via Option 2."
            press_enter
            return 1
        fi

        cd agent
        chmod +x update.sh
        ./update.sh

        # Sauvegarder chemin et lancer agent
        save_last_path "$install_dir"
        echo ""
        launch_agent "$install_dir"

        press_enter
    else
        # Installation ZIP
        echo -e "${YELLOW}📌 Type : Installation Offline (ZIP)${NC}"
        echo ""
        echo "Cette installation ne supporte pas les mises à jour automatiques."
        echo ""
        echo -e "${BOLD}Options disponibles :${NC}"
        echo "  1. Rester en ZIP (mettre à jour manuellement)"
        echo "  2. Migrer vers Git (mises à jour automatiques)"
        echo ""

        local choice
        choice=$(ask_input "Votre choix [1-2]" "2")

        if [[ $choice == "2" ]]; then
            migrate_zip_to_git "$install_dir"
        else
            echo ""
            echo -e "${CYAN}Pour mettre à jour manuellement :${NC}"
            echo "  1. Téléchargez le nouveau ZIP"
            echo "  2. Sauvegardez : cp .env ~/.env.backup"
            echo "  3. Décompressez le nouveau ZIP"
            echo "  4. Restaurez : cp ~/.env.backup .env"
            press_enter
        fi
    fi
}

# Fonction de migration ZIP → Git
function migrate_zip_to_git() {
    local old_dir=$1

    clear_screen
    echo -e "${BOLD}${BLUE}🔀 Migration ZIP → Git${NC}"
    echo "================================================"
    echo ""

    # Vérifier Git
    if ! check_git_installed; then
        press_enter
        return 1
    fi

    echo "Cette migration va :"
    echo "  ✅ Sauvegarder votre configuration (.env)"
    echo "  ✅ Cloner le repo GitHub dans un nouveau dossier"
    echo "  ✅ Restaurer votre configuration"
    echo "  ✅ (Optionnel) Supprimer l'ancien dossier"
    echo ""

    if ! ask_yes_no "Continuer la migration ?"; then
        press_enter
        return 0
    fi

    # Sauvegarder .env (chercher dans plusieurs emplacements)
    local env_backup=""
    if [[ -f "$old_dir/agent/.env" ]]; then
        env_backup=$(mktemp)
        cp "$old_dir/agent/.env" "$env_backup"
        echo -e "${GREEN}✅ Configuration sauvegardée (agent/.env)${NC}"
    elif [[ -f "$old_dir/.env" ]]; then
        env_backup=$(mktemp)
        cp "$old_dir/.env" "$env_backup"
        echo -e "${GREEN}✅ Configuration sauvegardée (.env)${NC}"
    else
        echo -e "${YELLOW}⚠️ Aucune configuration .env trouvée${NC}"
        echo "  (Recherché dans : $old_dir/agent/.env et $old_dir/.env)"
    fi

    # Nouveau dossier - proposer old_dir + suffixe "-GitHub"
    echo ""
    local default_new_dir="${old_dir}-GitHub"
    echo -e "${CYAN}Nouveau dossier Git : $default_new_dir${NC}"
    local new_dir
    if ! ask_yes_no "Utiliser ce dossier ?"; then
        new_dir=$(ask_input "Chemin du nouveau dossier" "$default_new_dir")
    else
        new_dir=$default_new_dir
    fi

    # Vérifier que ce n'est pas le même dossier
    if [[ "$old_dir" == "$new_dir" ]]; then
        echo ""
        echo -e "${RED}❌ ERREUR : Impossible de migrer vers le même dossier !${NC}"
        echo ""
        echo "La migration nécessite un nouveau dossier distinct."
        echo "L'ancien (ZIP) : $old_dir"
        echo "Le nouveau (Git) doit être différent."
        echo ""
        echo "Suggestions :"
        echo "  • ${old_dir}-GitHub"
        echo "  • $HOME/Documents/O-GMIT-GitHub"
        echo ""
        press_enter
        return 1
    fi

    # Valider le chemin (pas dans installer)
    if ! validate_install_path "$new_dir"; then
        press_enter
        return 1
    fi

    # Vérifier si le nouveau dossier existe
    local need_cleanup=false
    if [[ -d "$new_dir" ]]; then
        echo -e "${YELLOW}⚠️ Le dossier existe déjà : $new_dir${NC}"
        if ! ask_yes_no "Supprimer et réinstaller ?"; then
            press_enter
            return 1
        fi
        need_cleanup=true
    fi

    # Cloner dans un dossier temporaire d'abord (sécurité)
    echo ""
    echo -e "${CYAN}📥 Clone depuis GitHub (dossier temporaire)...${NC}"

    # Aller dans un dossier sûr avant de cloner
    cd "$HOME"

    local temp_dir=$(mktemp -d)
    git clone "$GITHUB_REPO" "$temp_dir"

    if [[ $? -ne 0 ]]; then
        echo -e "${RED}❌ Erreur lors du clone${NC}"
        echo ""
        echo "L'ancien dossier est intact (rien n'a été supprimé)."
        rm -rf "$temp_dir"
        press_enter
        return 1
    fi

    # Clone réussi, maintenant on peut nettoyer et déplacer
    if [[ $need_cleanup == true ]]; then
        rm -rf "$new_dir"
    fi

    echo -e "${CYAN}📦 Déplacement vers destination finale...${NC}"
    mv "$temp_dir" "$new_dir"

    # Installer dépendances
    cd "$new_dir/agent"

    echo ""
    echo -e "${CYAN}🛠️  Installation dépendances...${NC}"
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip --quiet
    pip install -r requirements.txt --quiet

    # Restaurer .env
    if [[ -n $env_backup ]] && [[ -f $env_backup ]]; then
        cp "$env_backup" ".env"
        rm "$env_backup"
        echo -e "${GREEN}✅ Configuration restaurée${NC}"
    fi

    # Créer raccourci
    create_desktop_shortcut "$(pwd)"

    # Sauvegarder le chemin d'installation
    save_last_path "$new_dir"

    echo ""
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}✅ Migration ZIP → Git terminée !${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo "Nouvelle installation : $new_dir/agent"
    echo ""

    # Proposer supprimer ancien
    if ask_yes_no "Supprimer l'ancien dossier ZIP ($old_dir) ?"; then
        rm -rf "$old_dir"
        echo -e "${GREEN}✅ Ancien dossier supprimé${NC}"
    else
        echo -e "${YELLOW}ℹ️  Ancien dossier conservé${NC}"
    fi

    # Lancer l'agent automatiquement
    echo ""
    launch_agent "$new_dir"

    echo ""
    echo -e "${BOLD}Pour les mises à jour futures :${NC}"
    echo "  cd $new_dir/agent"
    echo "  ./update.sh"
    echo ""

    press_enter
}

# ============================================
# OPTION 4 : RECONFIGURER
# ============================================

function reconfigure() {
    clear_screen
    echo -e "${BOLD}${BLUE}⚙️  Reconfiguration${NC}"
    echo "================================================"
    echo ""

    # Trouver l'installation (avec cache)
    local cached_path=$(load_last_path)
    local agent_dir=""

    # Chercher dans les endroits communs
    if [[ -n "$cached_path" ]] && [[ -d "$cached_path/agent" ]]; then
        agent_dir="$cached_path/agent"
    elif [[ -d "$HOME/Documents/O-GMIT/agent" ]]; then
        agent_dir="$HOME/Documents/O-GMIT/agent"
    elif [[ -d "$(pwd)/agent" ]]; then
        agent_dir="$(pwd)/agent"
    fi

    if [[ -z $agent_dir ]] || [[ ! -d $agent_dir ]]; then
        echo -e "${YELLOW}⚠️ Installation introuvable${NC}"
        agent_dir=$(ask_input "Chemin du dossier agent/" "$HOME/Documents/O-GMIT/agent")

        if [[ ! -d $agent_dir ]]; then
            echo -e "${RED}❌ Dossier introuvable : $agent_dir${NC}"
            press_enter
            return 1
        fi
    fi

    echo -e "${GREEN}✅ Installation trouvée : $agent_dir${NC}"
    echo ""

    # Lire configuration actuelle si elle existe
    local current_api_url=""
    local current_token=""
    local current_agent_id=""
    local current_nas_mount=""
    local current_transfer_mode=""

    if [[ -f "$agent_dir/.env" ]]; then
        echo -e "${CYAN}📖 Lecture configuration actuelle...${NC}"
        source "$agent_dir/.env" 2>/dev/null
        current_api_url="$API_BASE_URL"
        current_token="$API_TOKEN"
        current_agent_id="$AGENT_ID"
        current_nas_mount="$NAS_LOCAL_MOUNT"
        current_transfer_mode="$TRANSFER_MODE"

        # Sauvegarder
        cp "$agent_dir/.env" "$agent_dir/.env.backup"
        echo -e "${GREEN}💾 Sauvegarde créée : .env.backup${NC}"
        echo ""
    fi

    # Configuration item par item
    clear_screen
    echo -e "${BOLD}${BLUE}⚙️  Modification de la Configuration${NC}"
    echo "================================================"
    echo ""
    echo "Pour chaque élément, vous pouvez conserver la valeur actuelle"
    echo "ou entrer une nouvelle valeur."
    echo ""
    press_enter

    # 1. API_BASE_URL
    clear_screen
    echo -e "${BOLD}1. Adresse du Serveur API${NC}"
    if [[ -n "$current_api_url" ]]; then
        echo -e "${CYAN}Actuel : $current_api_url${NC}"
        if ask_yes_no "Conserver cette valeur ?"; then
            API_BASE_URL="$current_api_url"
        else
            local mode=$(ask_input "Mode connexion [1=Local, 2=VPN]" "1")
            if [[ $mode == "1" ]]; then
                local nas_host=$(ask_input "Adresse NAS" "$NAS_LOCAL_NAME")
                API_BASE_URL="http://${nas_host}:${API_PORT}"
            else
                API_BASE_URL="http://${NAS_VPN_NAME}:${API_PORT}"
            fi
        fi
    else
        # Pas de valeur actuelle
        local mode=$(ask_input "Mode connexion [1=Local, 2=VPN]" "1")
        if [[ $mode == "1" ]]; then
            local nas_host=$(ask_input "Adresse NAS" "$NAS_LOCAL_NAME")
            API_BASE_URL="http://${nas_host}:${API_PORT}"
        else
            API_BASE_URL="http://${NAS_VPN_NAME}:${API_PORT}"
        fi
    fi
    echo -e "${GREEN}✅ API URL : $API_BASE_URL${NC}"
    echo ""

    # 2. API_TOKEN
    echo -e "${BOLD}2. Token API${NC}"
    if [[ -n "$current_token" ]]; then
        local masked_token="${current_token:0:8}...${current_token: -4}"
        echo -e "${CYAN}Actuel : $masked_token${NC}"
        if ask_yes_no "Conserver ce token ?"; then
            API_TOKEN="$current_token"
        else
            API_TOKEN=$(ask_input "Nouveau token API")
        fi
    else
        API_TOKEN=$(ask_input "Token API")
    fi
    echo -e "${GREEN}✅ Token configuré${NC}"
    echo ""

    # 3. AGENT_ID
    echo -e "${BOLD}3. Nom de l'Agent${NC}"
    if [[ -n "$current_agent_id" ]]; then
        echo -e "${CYAN}Actuel : $current_agent_id${NC}"
        if ask_yes_no "Conserver ce nom ?"; then
            AGENT_ID="$current_agent_id"
        else
            AGENT_ID=$(ask_input "Nouveau nom d'agent")
        fi
    else
        local hostname=$(hostname | cut -d'.' -f1)
        local unique_suffix=$(date +%s | tail -c 5)
        AGENT_ID=$(ask_input "Nom de l'agent" "${hostname}-${unique_suffix}")
    fi
    echo -e "${GREEN}✅ Agent ID : $AGENT_ID${NC}"
    echo ""

    # 4. NAS_LOCAL_MOUNT
    echo -e "${BOLD}4. Chemin Volume NAS${NC}"
    if [[ -n "$current_nas_mount" ]]; then
        echo -e "${CYAN}Actuel : $current_nas_mount${NC}"
        if ask_yes_no "Conserver ce chemin ?"; then
            NAS_LOCAL_MOUNT="$current_nas_mount"
        else
            NAS_LOCAL_MOUNT=$(ask_input "Chemin du volume NAS" "/Volumes/O-GMIT_Data")
        fi
    else
        NAS_LOCAL_MOUNT=$(ask_input "Chemin du volume NAS" "/Volumes/O-GMIT_Data")
    fi
    echo -e "${GREEN}✅ NAS Mount : $NAS_LOCAL_MOUNT${NC}"
    echo ""

    # 5. TRANSFER_MODE
    echo -e "${BOLD}5. Mode de Transfert${NC}"
    if [[ -n "$current_transfer_mode" ]]; then
        echo -e "${CYAN}Actuel : $current_transfer_mode${NC}"
        if ask_yes_no "Conserver ce mode ?"; then
            TRANSFER_MODE="$current_transfer_mode"
        else
            TRANSFER_MODE=$(ask_input "Mode [LOCAL/REMOTE]" "LOCAL")
        fi
    else
        TRANSFER_MODE=$(ask_input "Mode [LOCAL/REMOTE]" "LOCAL")
    fi
    echo -e "${GREEN}✅ Transfer Mode : $TRANSFER_MODE${NC}"
    echo ""

    # Écrire nouveau .env
    clear_screen
    echo -e "${CYAN}📝 Écriture nouvelle configuration...${NC}"
    write_env_file "$agent_dir/.env"

    echo ""
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}✅ Reconfiguration terminée !${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo "Ancienne configuration : .env.backup"
    echo ""

    # Lancer l'agent automatiquement
    local install_base=$(dirname "$agent_dir")
    launch_agent "$install_base"

    echo ""
    press_enter
}

# ============================================
# MENU PRINCIPAL
# ============================================

function show_menu() {
    clear_screen
    echo -e "${BOLD}${BLUE}🚀 O-GMIT v9.0 Beta - Installation Simplifiée${NC}"
    echo "================================================"
    echo ""
    echo -e "${BOLD}Choisissez votre mode d'installation :${NC}"
    echo ""
    echo -e "  ${GREEN}1.${NC} 📦 ${BOLD}Installation Offline${NC} (Simple)"
    echo "     └─ Utilise ce ZIP, fonctionne sans internet"
    echo ""
    echo -e "  ${CYAN}2.${NC} 🔧 ${BOLD}Installation Git${NC} (Avancé)"
    echo "     └─ Mises à jour automatiques via GitHub"
    echo ""
    echo -e "  ${YELLOW}3.${NC} 🔄 ${BOLD}Mettre à Jour / Migrer${NC}"
    echo "     └─ Mise à jour Git OU Migration ZIP → Git"
    echo ""
    echo -e "  ${BLUE}4.${NC} ⚙️  ${BOLD}Reconfigurer${NC} (changer token, mode, etc.)"
    echo "     └─ Modifier la configuration existante"
    echo ""
    echo -e "  ${RED}5.${NC} ❌ ${BOLD}Quitter${NC}"
    echo ""
    echo "================================================"
    echo ""

    local choice
    choice=$(ask_input "Votre choix [1-5]" "1")

    case $choice in
        1) install_offline ;;
        2) install_git ;;
        3) update_git ;;
        4) reconfigure ;;
        5)
            clear_screen
            echo "👋 À bientôt !"
            echo "Fermeture dans 2 secondes..."
            sleep 2
            # Fermer la fenêtre Terminal
            osascript -e 'tell application "Terminal" to close (every window whose name contains "INSTALLER.command")' 2>/dev/null || exit 0
            exit 0
            ;;
        *)
            echo -e "${RED}Choix invalide.${NC}"
            sleep 1
            show_menu
            ;;
    esac

    # Retour au menu
    show_menu
}

# ============================================
# POINT D'ENTRÉE
# ============================================

# Trap Ctrl+C
trap 'echo ""; echo "👋 Installation annulée."; exit 0' INT

# Lancer le menu
show_menu
