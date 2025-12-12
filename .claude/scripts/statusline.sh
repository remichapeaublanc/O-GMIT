#!/bin/bash
# O-GMIT Statusline pour Claude Code
# Affiche : [Modèle] Brique | Coût | Tokens (%) | Git

# Lire le JSON depuis stdin
input=$(cat)

# Extraire les valeurs
MODEL=$(echo "$input" | jq -r '.model.display_name // "Claude"')
DIR=$(echo "$input" | jq -r '.workspace.current_dir // "."')
COST=$(echo "$input" | jq -r '.cost.total_cost_usd // 0')
INPUT_TOKENS=$(echo "$input" | jq -r '.context_window.total_input_tokens // 0')
OUTPUT_TOKENS=$(echo "$input" | jq -r '.context_window.total_output_tokens // 0')
CONTEXT_SIZE=$(echo "$input" | jq -r '.context_window.context_window_size // 200000')

# Détecter la brique active basée sur le chemin
detect_brique() {
    case "$DIR" in
        */hub/*|*/hub)           echo "B0-Hub" ;;
        */backup/*|*/backup)     echo "B1-Backup" ;;
        */prep/*|*/prep)         echo "B2-Prep" ;;
        */notes/*|*/notes)       echo "B3-Notes" ;;
        */edit/*|*/edit)         echo "B4-Edit" ;;
        */agent/*|*/agent)       echo "Agent" ;;
        */O-GMIT*)               echo "O-GMIT" ;;
        *)                       echo "${DIR##*/}" ;;
    esac
}

BRIQUE=$(detect_brique)

# Branche Git
GIT_BRANCH=""
if git -C "$DIR" rev-parse --git-dir > /dev/null 2>&1; then
    BRANCH=$(git -C "$DIR" branch --show-current 2>/dev/null)
    if [ -n "$BRANCH" ]; then
        GIT_BRANCH=" | $BRANCH"
    fi
fi

# Calculer le pourcentage de contexte utilisé
TOTAL_TOKENS=$((INPUT_TOKENS + OUTPUT_TOKENS))
if [ "$CONTEXT_SIZE" -gt 0 ]; then
    PERCENT_USED=$((TOTAL_TOKENS * 100 / CONTEXT_SIZE))
else
    PERCENT_USED=0
fi

# Indicateur de niveau de contexte
if [ "$PERCENT_USED" -lt 50 ]; then
    CONTEXT_INDICATOR="$PERCENT_USED%"
elif [ "$PERCENT_USED" -lt 75 ]; then
    CONTEXT_INDICATOR="$PERCENT_USED%!"
else
    CONTEXT_INDICATOR="$PERCENT_USED%!!"
fi

# Formater le coût (forcer locale US pour les décimales)
COST_FMT=$(LC_NUMERIC=C awk "BEGIN {printf \"\$%.2f\", $COST}" 2>/dev/null)
[ -z "$COST_FMT" ] && COST_FMT="\$0.00"

# Formater les tokens (K pour milliers)
format_tokens() {
    local tokens=$1
    if [ "$tokens" -ge 1000 ]; then
        echo "$((tokens / 1000))K"
    else
        echo "$tokens"
    fi
}

INPUT_FMT=$(format_tokens "$INPUT_TOKENS")
OUTPUT_FMT=$(format_tokens "$OUTPUT_TOKENS")

# Construire la ligne de statut
# Format: [Modèle] Brique | $Coût | Tokens (%) | Git
echo "[$MODEL] $BRIQUE | $COST_FMT | ${INPUT_FMT}/${OUTPUT_FMT} ($CONTEXT_INDICATOR)$GIT_BRANCH"
