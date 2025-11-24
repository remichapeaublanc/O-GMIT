#!/bin/bash
#
# O-GMIT Agent - Script de Mise à Jour (Git)
# Usage: ./update.sh
#

set -e  # Arrêt si erreur

echo "🔄 O-GMIT Agent - Mise à Jour via Git"
echo "======================================"
echo ""

# Vérifier qu'on est dans un repo Git
if [ ! -d ".git" ] && [ ! -d "../.git" ]; then
    echo "❌ ERREUR: Ce n'est pas un dépôt Git!"
    echo ""
    echo "💡 Si vous avez installé depuis le ZIP:"
    echo "   Suivez MIGRATION_ZIP_TO_GIT.md pour migrer vers Git"
    exit 1
fi

# Si on est dans agent/, remonter au niveau du repo
IN_AGENT_DIR=false
if [ -d "../.git" ] && [ ! -d ".git" ]; then
    echo "📁 Détection: dossier agent/ → remontée au repo racine"
    IN_AGENT_DIR=true
    cd ..
fi

# Sauvegarder le fichier .env (contient le token)
ENV_PATH=".env"
if [ "$IN_AGENT_DIR" = true ]; then
    ENV_PATH="agent/.env"
fi

if [ -f "$ENV_PATH" ]; then
    echo "💾 Sauvegarde de votre configuration (.env)..."
    cp "$ENV_PATH" "${ENV_PATH}.backup"
    echo "   ✅ .env sauvegardé dans ${ENV_PATH}.backup"
fi

# Vérifier les modifications locales
if ! git diff-index --quiet HEAD --; then
    echo "⚠️  Vous avez des modifications locales non commitées"
    echo ""
    echo "Fichiers modifiés:"
    git status --short
    echo ""
    read -p "Voulez-vous les abandonner pour la mise à jour? (o/N) " -n 1 -r
    echo ""
    if [[ ! $REPLY =~ ^[OoYy]$ ]]; then
        echo "❌ Mise à jour annulée"
        exit 1
    fi

    echo "🗑️  Abandon des modifications locales..."
    git reset --hard HEAD
fi

# Récupérer la version actuelle
CURRENT_VERSION=$(git describe --tags --always 2>/dev/null || echo "unknown")
echo "📌 Version actuelle: $CURRENT_VERSION"

# Fetch depuis GitHub
echo ""
echo "📥 Récupération des mises à jour depuis GitHub..."
git fetch origin

# Vérifier s'il y a des mises à jour
UPDATES=$(git rev-list HEAD..origin/main --count 2>/dev/null || echo "0")

if [ "$UPDATES" = "0" ]; then
    echo "✅ Vous êtes déjà à jour!"
    echo ""
    NEW_VERSION=$(git describe --tags --always)
    echo "📌 Version: $NEW_VERSION"
    exit 0
fi

echo "🆕 $UPDATES nouvelle(s) mise(s) à jour disponible(s)"
echo ""

# Afficher les changements
echo "📋 Changements:"
echo "----------------------------------------"
git log --oneline --decorate HEAD..origin/main | head -10
echo "----------------------------------------"
echo ""

read -p "Appliquer ces mises à jour? (O/n) " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Nn]$ ]]; then
    echo "❌ Mise à jour annulée"
    exit 0
fi

# Pull des changements
echo "⬇️  Téléchargement des mises à jour..."
git pull origin main

NEW_VERSION=$(git describe --tags --always)
echo ""
echo "✅ Mise à jour réussie!"
echo "   $CURRENT_VERSION → $NEW_VERSION"
echo ""

# Restaurer le .env
if [ -f "${ENV_PATH}.backup" ]; then
    echo "♻️  Restauration de votre configuration..."
    cp "${ENV_PATH}.backup" "$ENV_PATH"
    rm "${ENV_PATH}.backup"
    echo "   ✅ .env restauré"
fi

# Définir les chemins selon où on est
REQUIREMENTS_PATH="requirements.txt"
VENV_PATH="venv"
if [ "$IN_AGENT_DIR" = true ]; then
    REQUIREMENTS_PATH="agent/requirements.txt"
    VENV_PATH="agent/venv"
fi

# Vérifier si requirements.txt a changé
if git diff HEAD@{1} HEAD --name-only | grep -q "$REQUIREMENTS_PATH"; then
    echo ""
    echo "📦 Les dépendances ont changé!"
    echo "   Mise à jour de l'environnement Python..."

    if [ -d "$VENV_PATH" ]; then
        source "$VENV_PATH/bin/activate"
        pip install -r "$REQUIREMENTS_PATH" --quiet
        echo "   ✅ Dépendances mises à jour"
    else
        echo "   ⚠️  venv introuvable, installez manuellement:"
        echo "      pip install -r $REQUIREMENTS_PATH"
    fi
fi

echo ""
echo "🎉 Mise à jour terminée avec succès!"
echo ""
echo "📝 Notes de version:"
git log -1 --pretty=format:"%B" HEAD
echo ""
echo ""
echo "▶️  Redémarrez l'agent:"
echo "   ./start_agent.sh"
echo ""
