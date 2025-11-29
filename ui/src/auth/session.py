"""
Gestion des sessions et cookies
"""
import os
import streamlit as st

# Nom du cookie pour l'authentification
COOKIE_NAME = "ogmit_auth_token"


def get_session_token() -> str:
    """
    Retourne le token stocké en session, ou le token env si configuré.

    Returns:
        Token API ou chaîne vide
    """
    # Priorité 1: Token en session (entré par l'utilisateur)
    if "auth_token" in st.session_state and st.session_state.auth_token:
        return st.session_state.auth_token
    # Priorité 2: Token en variable d'environnement (pour usage local/admin)
    api_token = os.environ.get("API_TOKEN", "")
    if api_token:
        return api_token
    return ""


def inject_cookie_reader():
    """
    Injecte du JavaScript pour lire le cookie et le passer en query param.
    Workaround car Streamlit ne peut pas lire les cookies côté serveur.
    """
    js_code = f"""
    <script>
        (function() {{
            // Vérifier si on a déjà le token en query param
            const urlParams = new URLSearchParams(window.location.search);
            if (urlParams.has('_token')) {{
                return; // Déjà présent, ne rien faire
            }}

            // Lire le cookie
            const cookies = document.cookie.split(';');
            let token = null;
            for (let cookie of cookies) {{
                const [name, value] = cookie.trim().split('=');
                if (name === '{COOKIE_NAME}') {{
                    token = decodeURIComponent(value);
                    break;
                }}
            }}

            // Si cookie trouvé, rediriger avec le token en query param
            if (token && token.length > 0) {{
                const url = new URL(window.location.href);
                url.searchParams.set('_token', token);
                window.location.replace(url.toString());
            }}
        }})();
    </script>
    """
    st.components.v1.html(js_code, height=0)


def clear_token_from_url():
    """Nettoie le token de l'URL après lecture (sécurité)."""
    js_code = """
    <script>
        (function() {
            const url = new URL(window.location.href);
            if (url.searchParams.has('_token')) {
                url.searchParams.delete('_token');
                window.history.replaceState({}, document.title, url.toString());
            }
        })();
    </script>
    """
    st.components.v1.html(js_code, height=0)
