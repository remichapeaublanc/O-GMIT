"""
Fonctions de login et vérification de token
"""
import requests
import streamlit as st


def verify_dashboard_token(api_url: str, token: str) -> bool:
    """
    Vérifie si le token est valide en appelant l'API.

    Args:
        api_url: URL de base de l'API
        token: Token à vérifier

    Returns:
        True si le token est valide
    """
    if not token:
        return False
    try:
        resp = requests.get(
            f"{api_url}/api/state",
            headers={"X-API-Token": token},
            timeout=3
        )
        return resp.status_code == 200
    except:
        return False


def show_login_page(api_url: str, verify_func: callable = None):
    """
    Affiche la page de connexion.

    Args:
        api_url: URL de base de l'API
        verify_func: Fonction de vérification (optionnel, utilise verify_dashboard_token par défaut)
    """
    if verify_func is None:
        verify_func = lambda token: verify_dashboard_token(api_url, token)

    st.title("🔐 O-GMIT Dashboard")
    st.markdown("---")

    st.markdown("""
    ### Accès sécurisé
    Entrez votre token API pour accéder au dashboard.
    """)

    with st.form("login_form"):
        token_input = st.text_input(
            "Token API",
            type="password",
            placeholder="beta_votrenom_xxxxxxxxxxxx",
            help="Token fourni par l'administrateur"
        )
        submit = st.form_submit_button("🔓 Se connecter", use_container_width=True)

        if submit:
            if verify_func(token_input):
                st.session_state.auth_token = token_input
                st.session_state.auth_verified = True
                st.rerun()
            else:
                st.error("❌ Token invalide ou serveur inaccessible")

    st.markdown("---")
    st.caption("O-GMIT Orchestrator v10.17 • Accès réservé aux utilisateurs autorisés")


def logout_user():
    """Déconnecte l'utilisateur en effaçant le token de session."""
    st.session_state.auth_verified = False
    st.session_state.auth_token = ""
    st.rerun()
