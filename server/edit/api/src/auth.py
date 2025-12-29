"""
Module d'authentification API par tokens
O-GMIT Brique 4 - Editor Assistant
Basé sur le système d'authentification B1/B2/B3 pour cohérence inter-briques.

Ce module partage le même fichier tokens.yaml que B1 pour une gestion
unifiée des accès sur l'ensemble du système O-GMIT.
"""
import os
import yaml
import logging
from typing import Optional, Dict, List
from fastapi import Header, HTTPException, status, Depends

# SEC-04: Import bcrypt pour tokens hashés
try:
    import bcrypt
    BCRYPT_AVAILABLE = True
except ImportError:
    BCRYPT_AVAILABLE = False
    logging.warning("[B4 Auth] bcrypt non installé - seuls les tokens en clair seront supportés")

logger = logging.getLogger(__name__)

# Chemin du fichier tokens (monté dans le conteneur Docker)
TOKENS_FILE = os.environ.get("TOKENS_FILE", "/app/tokens.yaml")

# Cache en mémoire
_tokens_cache: Dict[str, Dict] = {}
_hashed_tokens_cache: List[Dict] = []
_roles_cache: Dict[str, Dict] = {}
_settings_cache: Dict[str, any] = {}

# Permissions par défaut - B4 Edit a des permissions spécifiques
DEFAULT_PERMISSIONS = {
    # Permissions B4 Edit
    "can_generate_xml": False,
    "can_generate_jsx": False,
    "can_view_markers": False,
    "can_access_b1_data": False,
    "can_access_b2_data": False,
    "can_access_b3_data": False,
    "can_delete_files": False,
    "can_index_folders": False,
    # Permissions héritées B1/B2/B3
    "can_access_dashboard": False,
    "can_view_all_jobs": False,
    "can_view_debug": False,
    "can_reload_config": False,
}

# Mapping des rôles B1 vers permissions B4
ROLE_PERMISSIONS_MAP = {
    "admin": {
        "can_generate_xml": True,
        "can_generate_jsx": True,
        "can_view_markers": True,
        "can_access_b1_data": True,
        "can_access_b2_data": True,
        "can_access_b3_data": True,
        "can_delete_files": True,
        "can_index_folders": True,
        "can_access_dashboard": True,
        "can_view_all_jobs": True,
        "can_view_debug": True,
        "can_reload_config": True,
    },
    "team": {
        "can_generate_xml": True,
        "can_generate_jsx": True,
        "can_view_markers": True,
        "can_access_b1_data": True,
        "can_access_b2_data": True,
        "can_access_b3_data": True,
        "can_delete_files": False,
        "can_index_folders": True,
        "can_access_dashboard": True,
        "can_view_all_jobs": True,
        "can_view_debug": False,
        "can_reload_config": False,
    },
    "operator": {
        "can_generate_xml": True,
        "can_generate_jsx": True,
        "can_view_markers": True,
        "can_access_b1_data": True,
        "can_access_b2_data": True,
        "can_access_b3_data": True,
        "can_delete_files": False,
        "can_index_folders": False,
        "can_access_dashboard": True,
        "can_view_all_jobs": False,
        "can_view_debug": False,
        "can_reload_config": False,
    },
    "guest": {
        "can_generate_xml": False,
        "can_generate_jsx": False,
        "can_view_markers": True,
        "can_access_b1_data": False,
        "can_access_b2_data": False,
        "can_access_b3_data": False,
        "can_delete_files": False,
        "can_index_folders": False,
        "can_access_dashboard": False,
        "can_view_all_jobs": False,
        "can_view_debug": False,
        "can_reload_config": False,
    },
}


def load_tokens() -> Dict[str, Dict]:
    """
    Charge les tokens depuis tokens.yaml (partagé avec B1).
    Supporte tokens en clair et tokens hashés (SEC-04).
    """
    global _tokens_cache, _hashed_tokens_cache, _roles_cache, _settings_cache

    try:
        if not os.path.exists(TOKENS_FILE):
            logger.warning(f"[B4 Auth] Fichier tokens.yaml introuvable: {TOKENS_FILE}")
            logger.warning("[B4 Auth] L'API fonctionnera SANS authentification!")
            return {}

        with open(TOKENS_FILE, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if not data:
            logger.warning("[B4 Auth] Fichier tokens.yaml vide")
            return {}

        # Charger les settings globaux
        _settings_cache = data.get('settings', {})
        guest_enabled = _settings_cache.get('guest_enabled', False)
        logger.info(f"[B4 Auth] Settings: guest_enabled={guest_enabled}")

        # Charger les rôles
        _roles_cache = data.get('roles', {})
        logger.info(f"[B4 Auth] {len(_roles_cache)} rôle(s) défini(s)")

        # Charger les tokens
        if 'tokens' not in data:
            logger.warning("[B4 Auth] Fichier tokens.yaml invalide (pas de clé 'tokens')")
            return {}

        tokens_dict = {}
        hashed_tokens = []
        count_plain = 0
        count_hashed = 0

        for token_entry in data['tokens']:
            is_active = token_entry.get('active', True)
            is_guest = token_entry.get('role') == 'guest'

            # Token invité: actif seulement si guest_enabled
            if is_guest and not guest_enabled:
                continue

            if not is_active:
                continue

            # Détecter format du token
            token_value = token_entry.get('token')
            token_hash = token_entry.get('token_hash')

            if token_hash:
                if not BCRYPT_AVAILABLE:
                    logger.warning(f"[B4 Auth] Token hashé ignoré (bcrypt non installé): {token_entry.get('name')}")
                    continue
                hashed_tokens.append({
                    'hash': token_hash.encode('utf-8'),
                    'metadata': token_entry
                })
                count_hashed += 1
            elif token_value:
                tokens_dict[token_value] = token_entry
                count_plain += 1

        _tokens_cache = tokens_dict
        _hashed_tokens_cache = hashed_tokens

        total = count_plain + count_hashed
        logger.info(f"[B4 Auth] {total} token(s) actif(s) chargé(s)")

        return tokens_dict

    except Exception as e:
        logger.error(f"[B4 Auth] Erreur chargement tokens.yaml: {e}")
        return {}


def reload_tokens():
    """Recharge les tokens depuis le fichier."""
    logger.info("[B4 Auth] Rechargement des tokens...")
    load_tokens()


def get_token_info(token: str) -> Optional[Dict]:
    """
    Récupère les métadonnées d'un token.
    Vérifie d'abord tokens en clair, puis tokens hashés.
    """
    if not token:
        return None

    # 1. Tokens en clair (O(1))
    if token in _tokens_cache:
        return _tokens_cache[token]

    # 2. Tokens hashés (SEC-04)
    if BCRYPT_AVAILABLE and _hashed_tokens_cache:
        token_bytes = token.encode('utf-8')
        for entry in _hashed_tokens_cache:
            try:
                if bcrypt.checkpw(token_bytes, entry['hash']):
                    return entry['metadata']
            except Exception:
                continue

    return None


def get_role_permissions(role: str) -> Dict[str, bool]:
    """Retourne les permissions B4 pour un rôle donné."""
    if role in ROLE_PERMISSIONS_MAP:
        return ROLE_PERMISSIONS_MAP[role].copy()
    return DEFAULT_PERMISSIONS.copy()


def verify_token(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Dict:
    """
    Dépendance FastAPI pour vérifier le token X-API-Token.

    Usage:
        @app.get("/protected")
        def route(token_info: Dict = Depends(verify_token)):
            return {"user": token_info['name']}

    Raises:
        HTTPException 401: Token manquant ou invalide
        HTTPException 503: Authentification non configurée

    Returns:
        Dict avec: name, role, permissions, token (masqué)
    """
    # Refuser de fonctionner sans tokens configurés
    if not _tokens_cache and not _hashed_tokens_cache:
        logger.error("[B4 Auth] SECURITE: Aucun token configuré!")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service non configuré: tokens.yaml manquant ou vide."
        )

    # Vérifier présence du header
    if not x_api_token:
        logger.warning("[B4 Auth] Requête sans token X-API-Token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token API manquant. Ajoutez le header 'X-API-Token'."
        )

    # Vérifier validité du token
    token_info = get_token_info(x_api_token)
    if not token_info:
        logger.warning(f"[B4 Auth] Token invalide (préfixe: {x_api_token[:6]}...)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token API invalide ou révoqué."
        )

    # Enrichir avec les permissions
    role = token_info.get('role', 'guest')
    permissions = get_role_permissions(role)

    result = {
        "name": token_info.get('name', 'Unknown'),
        "role": role,
        "permissions": permissions,
        "token": x_api_token[:10] + "..."
    }

    logger.debug(f"[B4 Auth] Authentification réussie: {result['name']} ({role})")
    return result


def verify_token_optional(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Optional[Dict]:
    """
    Version optionnelle de verify_token (ne lève pas d'exception).
    Utile pour endpoints publics avec fonctionnalités bonus si authentifié.
    """
    if not x_api_token or (not _tokens_cache and not _hashed_tokens_cache):
        return None

    token_info = get_token_info(x_api_token)
    if not token_info:
        return None

    role = token_info.get('role', 'guest')
    return {
        "name": token_info.get('name', 'Unknown'),
        "role": role,
        "permissions": get_role_permissions(role),
        "token": x_api_token[:10] + "..."
    }


def require_admin():
    """
    Dépendance FastAPI pour exiger le rôle admin.

    Usage:
        @app.delete("/api/files/{filename}")
        def delete_file(
            token_info: Dict = Depends(verify_token),
            _: None = Depends(require_admin())
        ):
    """
    async def check_admin(token_info: Dict = Depends(verify_token)) -> None:
        if token_info.get("role") != "admin":
            logger.warning(f"[B4 Auth] Permission admin refusée: {token_info['name']}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cette action nécessite les droits administrateur."
            )
    return check_admin


def require_permission(permission: str):
    """
    Dépendance pour vérifier une permission spécifique.

    Usage:
        @app.post("/api/xml/generate")
        def generate(
            token_info: Dict = Depends(verify_token),
            _: None = Depends(require_permission("can_generate_xml"))
        ):
    """
    def checker(token_info: Dict = Depends(verify_token)):
        permissions = token_info.get('permissions', {})
        if not permissions.get(permission, False):
            logger.warning(f"[B4 Auth] Permission refusée: {token_info['name']} n'a pas '{permission}'")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission requise: {permission}"
            )
        return None
    return checker


def check_permission(token_info: Dict, permission: str) -> bool:
    """Vérifie si un utilisateur a une permission donnée."""
    permissions = token_info.get('permissions', {})
    return permissions.get(permission, False)


# Charger les tokens au démarrage du module
logger.info("[B4 Auth] Initialisation du système d'authentification...")
load_tokens()
