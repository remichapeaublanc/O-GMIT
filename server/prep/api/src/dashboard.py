"""
O-GMIT Brique 2 - Dashboard Streamlit
======================================
Interface de monitoring pour la préparation des rushes.

Port: 8502
"""

import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import time
import os

# Configuration
# v12.0.0: URL API configurable via variable d'environnement
# En Docker, localhost pointe vers le container API (même réseau)
# Pour override, définir PREP_API_URL dans docker-compose.yml
API_URL = os.environ.get("PREP_API_URL", "http://localhost:9001")

st.set_page_config(
    page_title="O-GMIT - Rushes Preparation",
    page_icon="🎬",
    layout="wide",
)


def api_get(endpoint: str):
    """Appel GET à l'API"""
    try:
        response = requests.get(f"{API_URL}{endpoint}", timeout=5)
        return response.json()
    except:
        return None


def api_post(endpoint: str, data: dict):
    """Appel POST à l'API"""
    try:
        response = requests.post(f"{API_URL}{endpoint}", json=data, timeout=30)
        return response.json()
    except Exception as e:
        return {"error": str(e)}


# Header
st.title("🎬 O-GMIT - Rushes Preparation")
st.markdown("**Brique 2** : Filtrage, organisation et génération de proxies")

# Sidebar - Statut
with st.sidebar:
    st.header("📊 Statut")

    health = api_get("/health")
    if health:
        st.success(f"✅ Service actif (v{health.get('version', '?')})")

        features = health.get("features", {})
        if features.get("qsv_available"):
            st.info("⚡ Intel QSV disponible")
        else:
            st.warning("⚠️ QSV non disponible (mode CPU)")

        if features.get("proxy_factory_running"):
            st.success("🏭 Proxy Factory actif")
    else:
        st.error("❌ Service non disponible")

    st.divider()

    # Info système
    info = api_get("/api/info")
    if info:
        st.subheader("📂 Chemins")
        st.code(f"NAS: {info['paths']['nas_root']}")
        st.code(f"Proxies: {info['paths']['proxy_output']}")

# Tabs principaux
tab_filter, tab_organize, tab_proxy = st.tabs(["🔍 Filtrage", "📁 Organisation", "🎥 Proxies"])

# ============================================================
# TAB 1: Filtrage
# ============================================================
with tab_filter:
    st.header("🔍 Filtrage Multi-Fabricants")

    col1, col2 = st.columns([2, 1])

    with col1:
        source_path = st.text_input(
            "Chemin du volume/carte",
            placeholder="/app/mnt_data/CARTE_001",
            help="Chemin vers la carte mémoire ou le volume à scanner"
        )

        include_proxies = st.checkbox("Inclure les proxies existants")

        if st.button("🔍 Scanner", type="primary"):
            if source_path:
                with st.spinner("Scan en cours..."):
                    result = api_post("/api/filter/scan", {
                        "path": source_path,
                        "include_proxies": include_proxies
                    })

                if result and "error" not in result:
                    st.success(f"✅ Source identifiée : **{result['source_type']}**")

                    # Stats
                    stats = result.get("stats", {})
                    col_a, col_b, col_c, col_d = st.columns(4)
                    col_a.metric("Masters", stats.get("masters_count", 0))
                    col_b.metric("Symbiotes", stats.get("symbiotes_count", 0))
                    col_c.metric("Proxies", stats.get("proxies_count", 0))
                    col_d.metric("Taille", stats.get("masters_size_formatted", "0 MB"))

                    # Tables
                    files = result.get("files", {})

                    if files.get("masters"):
                        st.subheader("📹 Masters")
                        df_masters = pd.DataFrame(files["masters"])
                        df_masters["size_mb"] = df_masters["size_bytes"] / (1024*1024)
                        st.dataframe(df_masters[["name", "size_mb", "path"]], use_container_width=True)

                    if files.get("symbiotes"):
                        st.subheader("📎 Symbiotes (métadonnées)")
                        df_sym = pd.DataFrame(files["symbiotes"])
                        st.dataframe(df_sym[["name", "path"]], use_container_width=True)

                    if files.get("parasites"):
                        with st.expander(f"🗑️ Parasites ignorés ({len(files['parasites'])})"):
                            df_para = pd.DataFrame(files["parasites"])
                            st.dataframe(df_para[["name"]], use_container_width=True)

                elif result:
                    st.error(f"Erreur: {result.get('error', result.get('detail', 'Erreur inconnue'))}")

    with col2:
        st.subheader("📚 Fabricants supportés")
        info = api_get("/api/info")
        if info:
            manufacturers = info.get("supported_manufacturers", [])
            for m in manufacturers:
                if m != "UNKNOWN":
                    st.markdown(f"- {m}")

# ============================================================
# TAB 2: Organisation
# ============================================================
with tab_organize:
    st.header("📁 Organisation des Rushes")

    st.markdown("""
    Structure cible :
    ```
    YYYY-MM-DD/
    └── Cadreur/
        └── Camera/
            ├── Masters/
            └── Symbiotes/
    ```
    """)

    col1, col2 = st.columns(2)

    with col1:
        org_source = st.text_input("Chemin source", key="org_source")
        org_cadreur = st.text_input("Nom du cadreur", placeholder="Pierre")
        org_camera = st.text_input("ID Caméra", placeholder="CAM_A")

    with col2:
        org_date = st.date_input("Date (optionnel)", value=None)
        org_symlinks = st.checkbox("Utiliser des liens symboliques", value=True,
                                   help="Recommandé : économise l'espace disque")

    if st.button("📁 Organiser", type="primary"):
        if org_source and org_cadreur and org_camera:
            with st.spinner("Organisation en cours..."):
                data = {
                    "source_path": org_source,
                    "cadreur": org_cadreur,
                    "camera": org_camera,
                    "use_symlinks": org_symlinks,
                }
                if org_date:
                    data["date_override"] = org_date.strftime("%Y-%m-%d")

                result = api_post("/api/organize", data)

            if result and "error" not in result and "detail" not in result:
                st.success(f"✅ Organisation terminée !")
                st.info(f"📂 Destination: {result.get('destination_path', 'N/A')}")

                stats = result.get("stats", {})
                col_a, col_b = st.columns(2)
                col_a.metric("Masters organisés", stats.get("masters_organized", 0))
                col_b.metric("Symbiotes organisés", stats.get("symbiotes_organized", 0))

                if result.get("errors"):
                    st.warning(f"⚠️ {len(result['errors'])} erreur(s)")
                    for err in result["errors"]:
                        st.error(f"{err['file']}: {err['error']}")
            else:
                st.error(f"Erreur: {result.get('error', result.get('detail', 'Erreur'))}")
        else:
            st.warning("Veuillez remplir tous les champs requis")

    # Manifeste
    st.divider()
    st.subheader("📋 Manifeste des rushes organisés")

    if st.button("📋 Générer manifeste"):
        manifest = api_get("/api/organize/manifest")
        if manifest and "error" not in manifest and "detail" not in manifest:
            st.json(manifest)
        else:
            st.info("Aucun rush organisé trouvé")

# ============================================================
# TAB 3: Proxies
# ============================================================
with tab_proxy:
    st.header("🎥 Proxy Factory")

    # Statut de la queue
    status = api_get("/api/proxy/status")
    if status:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("En queue", status.get("queue_size", 0))
        col2.metric("Workers", status.get("workers", 0))

        counts = status.get("status_counts", {})
        col3.metric("Complétés", counts.get("completed", 0))
        col4.metric("Échoués", counts.get("failed", 0))

    st.divider()

    # Ajouter un fichier
    col1, col2 = st.columns([3, 1])
    with col1:
        proxy_input = st.text_input("Fichier à transcoder", placeholder="/app/mnt_data/RUSHES/video.mxf")
    with col2:
        if st.button("➕ Ajouter", type="primary"):
            if proxy_input:
                result = api_post("/api/proxy/create", {"input_path": proxy_input})
                if result and "job_id" in result:
                    st.success(f"✅ Job créé: {result['job_id']}")
                else:
                    st.error(f"Erreur: {result.get('error', result.get('detail', 'Erreur'))}")

    st.divider()

    # Liste des jobs
    st.subheader("📊 Jobs de transcodage")

    # Auto-refresh
    auto_refresh = st.checkbox("🔄 Rafraîchissement automatique (5s)")

    jobs_data = api_get("/api/proxy/jobs")
    if jobs_data and "jobs" in jobs_data:
        jobs = jobs_data["jobs"]

        if jobs:
            for job in jobs:
                status_icon = {
                    "pending": "⏳",
                    "running": "🔄",
                    "completed": "✅",
                    "failed": "❌",
                    "cancelled": "🚫",
                }.get(job["status"], "❓")

                with st.expander(f"{status_icon} {job['id']} - {job['status'].upper()}"):
                    col_a, col_b = st.columns(2)
                    col_a.text(f"Input: {job['input_path']}")
                    col_b.text(f"Output: {job['output_path']}")

                    if job["status"] == "running":
                        st.progress(job["progress_percent"] / 100)
                        col_c, col_d = st.columns(2)
                        col_c.metric("Progression", f"{job['progress_percent']:.1f}%")
                        col_d.metric("FPS", f"{job['fps']:.1f}")

                        if job.get("eta_seconds"):
                            st.info(f"⏱️ ETA: {job['eta_seconds']}s")

                    if job.get("error_message"):
                        st.error(job["error_message"])

        else:
            st.info("Aucun job de proxy")

    if auto_refresh:
        time.sleep(5)
        st.rerun()

# Footer
st.divider()
st.markdown(
    "<div style='text-align: center; color: #666;'>"
    "O-GMIT Brique 2 - Rushes Preparation v0.1.0"
    "</div>",
    unsafe_allow_html=True
)
