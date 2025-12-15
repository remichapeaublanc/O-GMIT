"""
Module d'authentification API par tokens
O-GMIT B2 Prep - Basé sur le système d'authentification B1

Ce module partage le même fichier tokens.yaml que B1 pour une gestion
unifiée des accès sur l'ensemble du système O-GMIT.

Version: 1.0.0
Date: 2025-12-15
"""
import os
import yaml
import logging
from typing import Optional, Dict
from fastapi import Header, HTTPException, status, Depends

logger = logging.getLogger(__name__)

# Chemin du fichier tokens (monté dans le conteneur Docker depuis B1)
# Le même fichier que B1: ./backup/api/tokens.yaml:/app/tokens.yaml:ro
TOKENS_FILE = os.environ.get("TOKENS_FILE", "/app/tokens.yaml")

# Cache en mémoire (rechargé au démarrage)
_tokens_cache: Dict[str, Dict] = {}
_roles_cache: Dict[str, Dict] = {}
_settings_cache: Dict[str, any] = {}

# Permissions par défaut si rôle non trouvé (sécurité = tout refuser)
DEFAULT_PERMISSIONS = {
    # Permissions B1 (héritées pour cohérence)
    "can_upload": False,
    "can_select_operator": False,
    "can_select_camera": False,
    "can_add_custom_operator": False,
    "can_add_custom_camera": False,
    "can_edit_date": False,
    "can_edit_project": False,
    "can_pause_own_upload": False,
    "can_cancel_own_upload": False,
    "can_access_dashboard": False,
    "can_view_all_jobs": False,
    "can_view_own_jobs": False,
    "can_pause_jobs": False,
    "can_cancel_jobs": False,
    "can_archive_jobs": False,
    "can_hide_jobs": False,
    "can_view_debug": False,
    "can_reload_config": False,
    "can_edit_metadata": False,
    # Permissions B2 spécifiques
    "can_access_prep": False,      # Accès au dashboard B2
    "can_create_tasks": False,     # Créer des tâches
    "can_delete_tasks": False,     # Supprimer des tâches
    "can_kill_ffmpeg": False,      # Tuer les processus FFmpeg (admin)
    "can_reset_database": False,   # Reset DB (admin uniquement)
    "can_modify_config": False,    # Modifier la configuration
}


def load_tokens() -> Dict[str, Dict]:
    """
    Charge les tokens, rôles et settings depuis tokens.yaml.
    Ce fichier est partagé avec B1 (même source de vérité).

    Retourne un dictionnaire {token: metadata}
    """
    global _tokens_cache, _roles_cache, _settings_cache

    try:
        if not os.path.exists(TOKENS_FILE):
            logger.warning(f"⚠️ Fichier tokens.yaml introuvable: {TOKENS_FILE}")
            logger.warning("⚠️ L'API B2 fonctionnera SANS authentification!")
            return {}

        with open(TOKENS_FILE, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if not data:
            logger.warning("⚠️ Fichier tokens.yaml vide")
            return {}

        # Charger les settings globaux
        _settings_cache = data.get('settings', {})
        guest_enabled = _settings_cache.get('guest_enabled', False)
        logger.info(f"⚙️ [B2 Auth] Settings chargés: guest_enabled={guest_enabled}")

        # Charger les rôles et permissions
        _roles_cache = data.get('roles', {})
        logger.info(f"👥 [B2 Auth] {len(_roles_cache)} rôle(s) défini(s): {list(_roles_cache.keys())}")

        # Charger les tokens
        if 'tokens' not in data:
            logger.warning("⚠️ Fichier tokens.yaml invalide (pas de clé 'tokens')")
            return {}

        tokens_dict = {}
        for token_entry in data['tokens']:
            token_value = token_entry.get('token')
            if not token_value:
                continue

            is_active = token_entry.get('active', True)
            is_guest = token_entry.get('role') == 'guest'

            # Token invité: actif seulement si guest_enabled ET active
            if is_guest and not guest_enabled:
                logger.debug(f"   - {token_entry.get('name')} (guest) - DÉSACTIVÉ (guest_enabled=false)")
                continue

            if is_active:
                tokens_dict[token_value] = token_entry

        _tokens_cache = tokens_dict
        logger.info(f"✅ [B2 Auth] {len(tokens_dict)} token(s) actif(s) chargé(s)")

        # Log des tokens chargés (sans afficher les tokens complets pour sécurité)
        for token, meta in tokens_dict.items():
            role = meta.get('role', 'unknown')
            name = meta.get('name', 'Unknown')
            logger.info(f"   - {name} ({role})")

        return tokens_dict

    except Exception as e:
        logger.error(f"❌ [B2 Auth] Erreur chargement tokens.yaml: {e}")
        return {}


def reload_tokens():
    """
    Recharge les tokens depuis le fichier (utile pour ajout dynamique).
    """
    logger.info("🔄 [B2 Auth] Rechargement des tokens...")
    load_tokens()


def get_settings() -> Dict:
    """Retourne les settings globaux."""
    return _settings_cache.copy()


def get_roles() -> Dict[str, Dict]:
    """Retourne la définition de tous les rôles."""
    return _roles_cache.copy()


def get_role_permissions(role: str) -> Dict[str, bool]:
    """
    Retourne les permissions pour un rôle donné.
    Si le rôle n'existe pas, retourne les permissions par défaut (tout refusé).

    Pour B2, on considère que:
    - admin: toutes les permissions
    - team/operator: permissions de base (lecture, création, pause)
    - guest: permissions très limitées
    """
    if role in _roles_cache:
        # Fusionner avec les permissions par défaut
        permissions = DEFAULT_PERMISSIONS.copy()
        role_perms = _roles_cache[role]

        # Exclure 'description' des permissions
        for key, value in role_perms.items():
            if key != 'description' and isinstance(value, bool):
                permissions[key] = value

        # Permissions B2 implicites basées sur le rôle B1
        if role == 'admin':
            # Admin a toutes les permissions B2
            permissions['can_access_prep'] = True
            permissions['can_create_tasks'] = True
            permissions['can_delete_tasks'] = True
            permissions['can_kill_ffmpeg'] = True
            permissions['can_reset_database'] = True
            permissions['can_modify_config'] = True
        elif role in ('team', 'operator'):
            # Team/Operator: accès dashboard et actions de base
            permissions['can_access_prep'] = True
            permissions['can_create_tasks'] = True
            permissions['can_delete_tasks'] = False  # Pas de suppression
            permissions['can_kill_ffmpeg'] = False   # Pas de kill
            permissions['can_reset_database'] = False
            permissions['can_modify_config'] = False
        # guest: tout reste à False par défaut

        return permissions

    logger.warning(f"⚠️ [B2 Auth] Rôle inconnu '{role}', permissions par défaut appliquées")
    return DEFAULT_PERMISSIONS.copy()


def get_token_info(token: str) -> Optional[Dict]:
    """
    Récupère les métadonnées d'un token.
    Retourne None si token invalide.
    """
    return _tokens_cache.get(token)


def verify_token(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Dict:
    """
    Dépendance FastAPI pour vérifier le token dans le header X-API-Token.

    Usage:
        @router.get("/protected")
        async def protected_route(token_info: Dict = Depends(verify_token)):
            return {"user": token_info['name']}

    Raises:
        HTTPException 401: Si token manquant ou invalide
        HTTPException 503: Si aucun token configuré

    Returns:
        Dict avec: name, role, permissions, token (masqué)
    """
    # Sécurité: Refuser de fonctionner sans tokens configurés
    if not _tokens_cache:
        logger.error("❌ [B2 Auth] SECURITE: Aucun token configuré dans tokens.yaml!")
        logger.error("❌ [B2 Auth] L'API refuse de fonctionner sans authentification.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service non configuré: tokens.yaml vide ou invalide. Contactez l'administrateur."
        )

    # Vérifier présence du header
    if not x_api_token:
        logger.warning("❌ [B2 Auth] Requête sans token X-API-Token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token API manquant. Ajoutez le header 'X-API-Token' avec votre token."
        )

    # Vérifier validité du token
    token_info = get_token_info(x_api_token)
    if not token_info:
        # SEC: Ne pas exposer plus de 6 caractères du token dans les logs
        logger.warning(f"❌ [B2 Auth] Token invalide ou révoqué (préfixe: {x_api_token[:6]}...)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token API invalide ou révoqué."
        )

    # Enrichir avec les permissions du rôle
    role = token_info.get('role', 'guest')
    permissions = get_role_permissions(role)

    result = {
        "name": token_info.get('name', 'Unknown'),
        "role": role,
        "permissions": permissions,
        "token": x_api_token[:10] + "..."  # Token masqué pour les logs
    }

    logger.debug(f"✅ [B2 Auth] Authentification réussie: {result['name']} ({role})")
    return result


def verify_token_optional(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Optional[Dict]:
    """
    Version optionnelle de verify_token (ne lève pas d'exception).
    Utile pour endpoints publics avec fonctionnalités bonus si authentifié.

    Retourne None si pas de token ou token invalide.
    """
    if not x_api_token or not _tokens_cache:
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


def require_permission(permission: str):
    """
    Décorateur/dépendance pour vérifier une permission spécifique.

    Usage:
        @router.post("/api/debug/reset")
        async def reset_database(
            token_info: Dict = Depends(verify_token),
            _: None = Depends(require_permission("can_reset_database"))
        ):
            ...
    """
    def checker(token_info: Dict = Depends(verify_token)):
        permissions = token_info.get('permissions', {})
        if not permissions.get(permission, False):
            logger.warning(f"❌ [B2 Auth] Permission refusée: {token_info['name']} n'a pas '{permission}'")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission requise: {permission}"
            )
        return None
    return checker


def require_admin():
    """
    Dépendance pour vérifier que l'utilisateur est admin.
    Plus simple que require_permission pour les actions critiques.

    Usage:
        @router.post("/api/debug/reset")
        async def reset_database(
            token_info: Dict = Depends(verify_token),
            _: None = Depends(require_admin())
        ):
            ...
    """
    def checker(token_info: Dict = Depends(verify_token)):
        if token_info.get('role') != 'admin':
            logger.warning(f"❌ [B2 Auth] Accès admin refusé: {token_info['name']} ({token_info.get('role')})")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cette action nécessite les droits administrateur."
            )
        return None
    return checker


def check_permission(token_info: Dict, permission: str) -> bool:
    """
    Vérifie si un utilisateur a une permission donnée.
    Retourne True/False sans lever d'exception.

    Usage:
        if check_permission(token_info, "can_delete_tasks"):
            # faire l'action
    """
    permissions = token_info.get('permissions', {})
    return permissions.get(permission, False)


def is_admin(token_info: Dict) -> bool:
    """
    Vérifie si l'utilisateur est admin.

    Usage:
        if is_admin(token_info):
            # action admin
    """
    return token_info.get('role') == 'admin'


# Charger les tokens au démarrage du module
logger.info("🔐 [B2 Auth] Initialisation du système d'authentification...")
load_tokens()
