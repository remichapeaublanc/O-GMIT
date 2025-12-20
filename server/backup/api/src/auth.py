"""
Module d'authentification API par tokens
O-GMIT v10.3 - Multi-level Access (guest/team/admin)
SEC-04: Support tokens hashés bcrypt
"""
import os
import yaml
import logging
from typing import Optional, Dict, List
from fastapi import Header, HTTPException, status

# SEC-04: Import bcrypt pour tokens hashés
try:
    import bcrypt
    BCRYPT_AVAILABLE = True
except ImportError:
    BCRYPT_AVAILABLE = False
    logging.warning("⚠️ bcrypt non installé - seuls les tokens en clair seront supportés")

logger = logging.getLogger(__name__)

# Chemin du fichier tokens (monté dans le conteneur Docker à /app/tokens.yaml)
TOKENS_FILE = os.path.join(os.path.dirname(__file__), "tokens.yaml")

# Cache en mémoire (rechargé au démarrage)
_tokens_cache: Dict[str, Dict] = {}  # Token clair -> metadata (legacy)
_hashed_tokens_cache: List[Dict] = []  # Liste des tokens hashés (SEC-04)
_roles_cache: Dict[str, Dict] = {}
_settings_cache: Dict[str, any] = {}

# Permissions par défaut si rôle non trouvé (sécurité = tout refuser)
DEFAULT_PERMISSIONS = {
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
    "can_edit_metadata": False  # v10.17 - F01: Modification cadreur/caméra/date après transfert
}


def load_tokens() -> Dict[str, Dict]:
    """
    Charge les tokens, rôles et settings depuis tokens.yaml
    Retourne un dictionnaire {token: metadata}

    SEC-04: Supporte deux formats de tokens:
    - Legacy: { token: "beta_xxx_..." } -> comparaison directe
    - Hashé: { token_hash: "$2b$..." } -> comparaison bcrypt
    """
    global _tokens_cache, _hashed_tokens_cache, _roles_cache, _settings_cache

    try:
        if not os.path.exists(TOKENS_FILE):
            logger.warning(f"⚠️ Fichier tokens.yaml introuvable: {TOKENS_FILE}")
            logger.warning("⚠️ L'API fonctionnera SANS authentification!")
            return {}

        with open(TOKENS_FILE, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if not data:
            logger.warning("⚠️ Fichier tokens.yaml vide")
            return {}

        # Charger les settings globaux
        _settings_cache = data.get('settings', {})
        guest_enabled = _settings_cache.get('guest_enabled', False)
        logger.info(f"⚙️ Settings chargés: guest_enabled={guest_enabled}")

        # Charger les rôles et permissions
        _roles_cache = data.get('roles', {})
        logger.info(f"👥 {len(_roles_cache)} rôle(s) défini(s): {list(_roles_cache.keys())}")

        # Charger les tokens
        if 'tokens' not in data:
            logger.warning("⚠️ Fichier tokens.yaml invalide (pas de clé 'tokens')")
            return {}

        tokens_dict = {}
        hashed_tokens = []
        count_plain = 0
        count_hashed = 0

        for token_entry in data['tokens']:
            is_active = token_entry.get('active', True)
            is_guest = token_entry.get('role') == 'guest'

            # Token invité: actif seulement si guest_enabled ET active
            if is_guest and not guest_enabled:
                logger.debug(f"   - {token_entry.get('name')} (guest) - DÉSACTIVÉ (guest_enabled=false)")
                continue

            if not is_active:
                continue

            # SEC-04: Détecter le format du token
            token_value = token_entry.get('token')
            token_hash = token_entry.get('token_hash')

            if token_hash:
                # Format hashé (SEC-04)
                if not BCRYPT_AVAILABLE:
                    logger.warning(f"⚠️ Token hashé ignoré (bcrypt non installé): {token_entry.get('name')}")
                    continue
                hashed_tokens.append({
                    'hash': token_hash.encode('utf-8'),
                    'metadata': token_entry
                })
                count_hashed += 1
            elif token_value:
                # Format legacy (token en clair)
                tokens_dict[token_value] = token_entry
                count_plain += 1

        _tokens_cache = tokens_dict
        _hashed_tokens_cache = hashed_tokens

        total = count_plain + count_hashed
        logger.info(f"✅ {total} token(s) actif(s) chargé(s) ({count_plain} clair, {count_hashed} hashé)")

        if count_plain > 0 and count_hashed == 0:
            logger.warning("⚠️ SEC-04: Tous les tokens sont en clair. Migrez vers token_hash pour plus de sécurité.")

        # Log des tokens chargés (sans afficher les tokens complets pour sécurité)
        for token, meta in tokens_dict.items():
            role = meta.get('role', 'unknown')
            name = meta.get('name', 'Unknown')
            logger.info(f"   - {name} ({role}) [clair]")

        for entry in hashed_tokens:
            meta = entry['metadata']
            role = meta.get('role', 'unknown')
            name = meta.get('name', 'Unknown')
            logger.info(f"   - {name} ({role}) [hashé]")

        return tokens_dict

    except Exception as e:
        logger.error(f"❌ Erreur chargement tokens.yaml: {e}")
        return {}


def reload_tokens():
    """
    Recharge les tokens depuis le fichier (utile pour ajout dynamique)
    """
    logger.info("🔄 Rechargement des tokens...")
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
    """
    if role in _roles_cache:
        # Fusionner avec les permissions par défaut pour s'assurer que toutes les clés existent
        permissions = DEFAULT_PERMISSIONS.copy()
        role_perms = _roles_cache[role]
        # Exclure 'description' des permissions
        for key, value in role_perms.items():
            if key != 'description' and isinstance(value, bool):
                permissions[key] = value
        return permissions

    logger.warning(f"⚠️ Rôle inconnu '{role}', permissions par défaut appliquées")
    return DEFAULT_PERMISSIONS.copy()


def get_token_info(token: str) -> Optional[Dict]:
    """
    Récupère les métadonnées d'un token
    Retourne None si token invalide

    SEC-04: Vérifie d'abord les tokens en clair (legacy), puis les tokens hashés.
    """
    if not token:
        return None

    # 1. Vérifier dans le cache des tokens en clair (O(1))
    if token in _tokens_cache:
        return _tokens_cache[token]

    # 2. SEC-04: Vérifier dans les tokens hashés (O(n) avec bcrypt)
    if BCRYPT_AVAILABLE and _hashed_tokens_cache:
        token_bytes = token.encode('utf-8')
        for entry in _hashed_tokens_cache:
            try:
                if bcrypt.checkpw(token_bytes, entry['hash']):
                    return entry['metadata']
            except Exception as e:
                logger.debug(f"Erreur bcrypt.checkpw: {e}")
                continue

    return None


def verify_token(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Dict:
    """
    Dépendance FastAPI pour vérifier le token dans le header X-API-Token

    Usage:
        @app.get("/protected")
        def protected_route(token_info: Dict = Depends(verify_token)):
            return {"user": token_info['name']}

    Raises:
        HTTPException 401: Si token manquant ou invalide

    Returns:
        Dict avec: name, role, permissions, token (masqué)
    """

    # SEC-04: Refuser de fonctionner sans tokens configures (securite)
    # En production, tokens.yaml doit TOUJOURS contenir au moins un token valide.
    # Le mode "sans auth" etait dangereux car donnait acces admin a tous.
    if not _tokens_cache and not _hashed_tokens_cache:
        logger.error("❌ SECURITE: Aucun token configure dans tokens.yaml!")
        logger.error("❌ L'API refuse de fonctionner sans authentification.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service non configure: tokens.yaml vide ou invalide. Contactez l'administrateur."
        )

    # Vérifier présence du header
    if not x_api_token:
        logger.warning("❌ Requête sans token X-API-Token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token API manquant. Ajoutez le header 'X-API-Token' avec votre token."
        )

    # Vérifier validité du token
    token_info = get_token_info(x_api_token)
    if not token_info:
        # SEC: Ne pas exposer plus de 6 caractères du token dans les logs
        logger.warning(f"❌ Token invalide ou révoqué (préfixe: {x_api_token[:6]}...)")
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

    logger.debug(f"✅ Authentification réussie: {result['name']} ({role})")
    return result


def verify_token_optional(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> Optional[Dict]:
    """
    Version optionnelle de verify_token (ne lève pas d'exception)
    Utile pour endpoints publics avec fonctionnalités bonus si authentifié

    Retourne None si pas de token ou token invalide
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


def require_permission(permission: str):
    """
    Décorateur/dépendance pour vérifier une permission spécifique.

    Usage:
        @app.post("/api/admin/archive")
        def archive_job(
            token_info: Dict = Depends(verify_token),
            _: None = Depends(require_permission("can_archive_jobs"))
        ):
            ...
    """
    def checker(token_info: Dict = Depends(verify_token)):
        permissions = token_info.get('permissions', {})
        if not permissions.get(permission, False):
            logger.warning(f"❌ Permission refusée: {token_info['name']} n'a pas '{permission}'")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission requise: {permission}"
            )
        return None
    return checker


def check_permission(token_info: Dict, permission: str) -> bool:
    """
    Vérifie si un utilisateur a une permission donnée.
    Retourne True/False sans lever d'exception.

    Usage:
        if check_permission(token_info, "can_archive_jobs"):
            # faire l'action
    """
    permissions = token_info.get('permissions', {})
    return permissions.get(permission, False)


# ============================================================
# SEC-04: Fonctions utilitaires pour la migration bcrypt
# ============================================================

def hash_token(token: str) -> str:
    """
    SEC-04: Génère un hash bcrypt pour un token.
    Utilisé pour migrer les tokens en clair vers le format hashé.

    Usage (en Python):
        from auth import hash_token
        print(hash_token("beta_admin_xxx..."))
        # -> "$2b$12$..."
    """
    if not BCRYPT_AVAILABLE:
        raise RuntimeError("bcrypt n'est pas installé. Installez-le avec: pip install bcrypt")

    salt = bcrypt.gensalt(rounds=12)  # 12 rounds = bon compromis sécurité/performance
    hashed = bcrypt.hashpw(token.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def generate_new_token(prefix: str = "beta") -> str:
    """
    SEC-04: Génère un nouveau token aléatoire sécurisé.

    Format: {prefix}_{random_16chars}_{random_8chars}
    Exemple: beta_a7f3b2c1d9e8f4g5_h6i7j8k9

    Usage:
        new_token = generate_new_token("beta")
        new_hash = hash_token(new_token)
        # Stocker new_hash dans tokens.yaml, donner new_token à l'utilisateur
    """
    import secrets
    part1 = secrets.token_hex(8)  # 16 chars
    part2 = secrets.token_hex(4)  # 8 chars
    return f"{prefix}_{part1}_{part2}"


# Charger les tokens au démarrage du module
logger.info("🔐 Initialisation du système d'authentification v10.3 (SEC-04: bcrypt)...")
load_tokens()
