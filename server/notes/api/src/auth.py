"""
O-GMIT B3 Notes - Module d'authentification
============================================
Authentification par token API, partagée avec B1 Backup et B2 Prep.

Le fichier tokens.yaml est monté depuis B1 (source de vérité unique).
"""

import os
import logging
from typing import Dict, Optional
from fastapi import Header, HTTPException, Depends
import yaml

logger = logging.getLogger(__name__)

# Chemin vers le fichier tokens (monté depuis B1)
TOKENS_FILE = os.environ.get("TOKENS_FILE", "/app/tokens.yaml")

# Cache des tokens en mémoire
_tokens_cache: Optional[Dict] = None


def load_tokens() -> Dict:
    """
    Charge les tokens depuis le fichier YAML.
    Convertit la liste de tokens en dictionnaire {token_value: token_info}.
    Utilise un cache en mémoire pour éviter les lectures répétées.
    """
    global _tokens_cache

    if _tokens_cache is not None:
        return _tokens_cache

    if not os.path.exists(TOKENS_FILE):
        logger.warning(f"Fichier tokens non trouvé: {TOKENS_FILE}")
        return {}

    try:
        with open(TOKENS_FILE, 'r') as f:
            data = yaml.safe_load(f) or {}

        # Récupérer les settings pour vérifier guest_enabled
        settings = data.get('settings', {})
        guest_enabled = settings.get('guest_enabled', False)

        # Convertir la liste de tokens en dictionnaire {token: info}
        tokens_list = data.get('tokens', [])
        tokens_dict = {}

        for token_entry in tokens_list:
            token_value = token_entry.get('token')
            if not token_value:
                continue

            is_active = token_entry.get('active', True)
            is_guest = token_entry.get('role') == 'guest'

            # Token invité: actif seulement si guest_enabled ET active
            if is_guest and not guest_enabled:
                continue

            if is_active:
                tokens_dict[token_value] = token_entry

        _tokens_cache = tokens_dict
        logger.info(f"Tokens chargés: {len(tokens_dict)} token(s) actif(s)")
        return _tokens_cache

    except Exception as e:
        logger.error(f"Erreur lecture tokens: {e}")
        return {}


def reload_tokens() -> None:
    """Force le rechargement des tokens depuis le fichier."""
    global _tokens_cache
    _tokens_cache = None
    load_tokens()
    logger.info("Tokens rechargés")


def get_token_info(token: str) -> Optional[Dict]:
    """
    Récupère les informations d'un token.

    Returns:
        Dict avec name, role, permissions si token valide, None sinon
    """
    tokens = load_tokens()
    return tokens.get(token)


async def verify_token(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Dict:
    """
    Dépendance FastAPI pour vérifier le token API.

    Raises:
        HTTPException 401 si token manquant ou invalide
        HTTPException 503 si système d'auth non configuré
    """
    if not os.path.exists(TOKENS_FILE):
        raise HTTPException(
            status_code=503,
            detail="Système d'authentification non configuré (tokens.yaml manquant)"
        )

    if not x_api_token:
        raise HTTPException(
            status_code=401,
            detail="Token API manquant. Header 'X-API-Token' requis."
        )

    token_info = get_token_info(x_api_token)
    if not token_info:
        raise HTTPException(
            status_code=401,
            detail="Token API invalide ou expiré"
        )

    return token_info


async def verify_token_optional(
    x_api_token: Optional[str] = Header(None, alias="X-API-Token")
) -> Optional[Dict]:
    """
    Dépendance FastAPI pour vérification optionnelle du token.
    Utilisé pour les routes qui acceptent les requêtes non authentifiées.

    Returns:
        Dict avec infos token si présent et valide, None sinon
    """
    if not x_api_token:
        return None

    return get_token_info(x_api_token)


def require_admin():
    """
    Dépendance FastAPI pour exiger le rôle admin.
    À utiliser après verify_token.

    Usage:
        @router.delete("/notes/{id}")
        async def delete_note(
            id: str,
            token_info: Dict = Depends(verify_token),
            _: None = Depends(require_admin())
        ):
    """
    async def check_admin(token_info: Dict = Depends(verify_token)) -> None:
        if token_info.get("role") != "admin":
            raise HTTPException(
                status_code=403,
                detail="Cette action nécessite les droits administrateur"
            )
    return check_admin
