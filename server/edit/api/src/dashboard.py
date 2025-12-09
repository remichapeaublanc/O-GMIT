"""
O-GMIT Brique 4 - Dashboard Streamlit
======================================
Interface pour générer des XML FCP7 pour Premiere Pro.

Port: 8504
"""

import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import os

# Configuration
# v12.0.0: URL API configurable via variable d'environnement
# En Docker, localhost pointe vers le container API (même réseau)
# Pour override, définir EDIT_API_URL dans docker-compose.yml
API_URL = os.environ.get("EDIT_API_URL", "http://localhost:9003")

st.set_page_config(
    page_title="O-GMIT - Editor Assistant",
    page_icon="📦",
    layout="wide",
)


def api_get(endpoint: str):
    """Appel GET à l'API"""
    try:
        response = requests.get(f"{API_URL}{endpoint}", timeout=10)
        return response.json()
    except:
        return None


def api_post(endpoint: str, data: dict):
    """Appel POST à l'API"""
    try:
        response = requests.post(f"{API_URL}{endpoint}", json=data, timeout=60)
        return response.json()
    except Exception as e:
        return {"error": str(e)}


# Header
st.title("📦 O-GMIT - Editor Assistant")
st.markdown("**Brique 4** : Génération XML FCP7 pour Adobe Premiere Pro")

# Sidebar - Statut
with st.sidebar:
    st.header("📊 Statut")

    health = api_get("/health")
    if health:
        st.success(f"✅ Service actif (v{health.get('version', '?')})")
        st.metric("Clips indexés", health.get("indexed_clips", 0))
    else:
        st.error("❌ Service non disponible")

    st.divider()

    # Statistiques
    stats = api_get("/api/index/statistics")
    if stats:
        st.subheader("📈 Statistiques")
        st.metric("Volume total", f"{stats.get('total_size_gb', 0)} Go")
        st.metric("Durée totale", f"{stats.get('total_duration_hours', 0)} h")
        st.metric("Clips 'Good'", stats.get("good_clips", 0))

        if stats.get("cameras"):
            st.write("**Caméras :**", ", ".join(stats["cameras"]))
        if stats.get("days"):
            st.write("**Jours :**", ", ".join(stats["days"]))

# Tabs principaux
tab_index, tab_clips, tab_export, tab_history = st.tabs([
    "📁 Indexation", "🎬 Clips", "📤 Export XML", "📋 Historique"
])

# ============================================================
# TAB 1: Indexation
# ============================================================
with tab_index:
    st.header("📁 Indexation des Médias")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Indexer un dossier")
        folder_path = st.text_input(
            "Chemin du dossier",
            placeholder="/app/mnt_data/RUSHES",
            key="index_folder"
        )

        with st.expander("Options avancées"):
            extensions_str = st.text_input(
                "Extensions (séparées par virgule)",
                value=".mov,.mp4,.mxf,.r3d,.braw",
            )
            default_camera = st.text_input("Caméra par défaut")
            default_day = st.text_input("Jour par défaut (YYYY-MM-DD)")

        if st.button("📁 Indexer le dossier", type="primary"):
            if folder_path:
                extensions = [e.strip() for e in extensions_str.split(",")]
                default_meta = {}
                if default_camera:
                    default_meta["camera"] = default_camera
                if default_day:
                    default_meta["day"] = default_day

                with st.spinner("Indexation en cours..."):
                    result = api_post("/api/index/folder", {
                        "folder_path": folder_path,
                        "extensions": extensions,
                        "default_metadata": default_meta if default_meta else None,
                    })

                if result and "error" not in result and "detail" not in result:
                    st.success(f"✅ {result.get('indexed', 0)} fichier(s) indexé(s)")
                    if result.get("failed", 0) > 0:
                        st.warning(f"⚠️ {result['failed']} échec(s)")
                    if result.get("errors"):
                        with st.expander("Erreurs"):
                            for err in result["errors"]:
                                st.error(err)
                else:
                    st.error(f"Erreur: {result.get('error', result.get('detail', 'Erreur'))}")

    with col2:
        st.subheader("Indexer un fichier")
        file_path = st.text_input(
            "Chemin du fichier",
            placeholder="/app/mnt_data/RUSHES/clip.mov",
            key="index_file"
        )

        if st.button("📄 Indexer le fichier"):
            if file_path:
                result = api_get(f"/api/index/file?file_path={file_path}")
                if result and result.get("success"):
                    st.success(f"✅ Clip indexé (ID: {result['clip_id']})")
                    st.json(result.get("clip", {}))
                else:
                    st.error(f"Erreur: {result.get('error', 'Impossible d\\'indexer')}")

# ============================================================
# TAB 2: Clips
# ============================================================
with tab_clips:
    st.header("🎬 Clips Indexés")

    # Filtres
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        filter_name = st.text_input("Nom contient", key="filter_name")
    with col2:
        filter_camera = st.text_input("Caméra", key="filter_camera")
    with col3:
        filter_day = st.text_input("Jour", key="filter_day")
    with col4:
        filter_good = st.checkbox("Good uniquement", key="filter_good")

    if st.button("🔍 Rechercher"):
        result = api_post("/api/index/search", {
            "name": filter_name or None,
            "camera": filter_camera or None,
            "day": filter_day or None,
            "good_only": filter_good,
            "limit": 200,
        })

        if result and "clips" in result:
            st.info(f"{result['count']} clip(s) trouvé(s)")
            st.session_state["clips_result"] = result["clips"]

    # Afficher les résultats
    if "clips_result" not in st.session_state:
        # Charger les clips par défaut
        result = api_get("/api/index/clips?limit=100")
        if result and "clips" in result:
            st.session_state["clips_result"] = result["clips"]

    clips = st.session_state.get("clips_result", [])

    if clips:
        # Convertir en DataFrame
        df = pd.DataFrame(clips)

        # Sélection des colonnes à afficher
        display_cols = ["id", "name", "camera", "day", "scene", "good", "duration_seconds"]
        display_cols = [c for c in display_cols if c in df.columns]

        # Sélection multiple pour export
        selected_ids = st.multiselect(
            "Sélectionner des clips pour export",
            options=df["id"].tolist(),
            format_func=lambda x: df[df["id"] == x]["name"].values[0] if len(df[df["id"] == x]) > 0 else str(x)
        )

        st.session_state["selected_clip_ids"] = selected_ids

        st.dataframe(df[display_cols], use_container_width=True)

        # Édition d'un clip
        st.divider()
        st.subheader("✏️ Éditer un clip")

        edit_id = st.selectbox("Clip à éditer", options=df["id"].tolist(),
                               format_func=lambda x: df[df["id"] == x]["name"].values[0])

        if edit_id:
            clip_data = df[df["id"] == edit_id].iloc[0].to_dict()

            col1, col2, col3 = st.columns(3)
            with col1:
                new_scene = st.text_input("Scène", value=clip_data.get("scene") or "")
                new_camera = st.text_input("Caméra", value=clip_data.get("camera") or "")
            with col2:
                new_shot = st.text_input("Plan", value=clip_data.get("shot") or "")
                new_day = st.text_input("Jour", value=clip_data.get("day") or "")
            with col3:
                new_note = st.text_area("Note", value=clip_data.get("note") or "")
                new_good = st.checkbox("Good", value=clip_data.get("good") or False)

            if st.button("💾 Sauvegarder"):
                update_data = {
                    "scene": new_scene or None,
                    "shot": new_shot or None,
                    "camera": new_camera or None,
                    "day": new_day or None,
                    "note": new_note or None,
                    "good": new_good,
                }

                result = requests.put(
                    f"{API_URL}/api/index/clips/{edit_id}",
                    json=update_data
                ).json()

                if result.get("success"):
                    st.success("✅ Clip mis à jour")
                    # Rafraîchir
                    del st.session_state["clips_result"]
                    st.rerun()
                else:
                    st.error(f"Erreur: {result.get('detail', 'Erreur')}")

    else:
        st.info("Aucun clip indexé. Utilisez l'onglet 'Indexation' pour commencer.")

# ============================================================
# TAB 3: Export XML
# ============================================================
with tab_export:
    st.header("📤 Générer XML FCP7")

    st.markdown("""
    Génère un fichier XML compatible **Adobe Premiere Pro** (format xmeml v5).

    > **Note** : Le fichier sera créé dans le dossier `XML_Exports` sur le NAS.
    """)

    col1, col2 = st.columns(2)

    with col1:
        project_name = st.text_input(
            "Nom du projet",
            placeholder="Mon_Projet_2024",
            help="Sera utilisé comme nom du projet dans Premiere"
        )

        bin_structure = st.selectbox(
            "Structure des bins",
            options=["flat", "by_day", "by_camera"],
            format_func=lambda x: {
                "flat": "📁 Plat (tous les clips dans RUSHES)",
                "by_day": "📅 Par jour",
                "by_camera": "🎥 Par caméra",
            }.get(x, x)
        )

    with col2:
        use_selection = st.checkbox("Exporter uniquement les clips sélectionnés")
        selected_ids = st.session_state.get("selected_clip_ids", [])

        if use_selection and selected_ids:
            st.info(f"📌 {len(selected_ids)} clip(s) sélectionné(s)")
        elif use_selection:
            st.warning("⚠️ Aucun clip sélectionné (onglet Clips)")

    st.divider()

    col_a, col_b = st.columns(2)

    with col_a:
        if st.button("📤 Générer XML", type="primary", disabled=not project_name):
            with st.spinner("Génération en cours..."):
                data = {
                    "project_name": project_name,
                    "bin_structure": bin_structure,
                }
                if use_selection and selected_ids:
                    data["clip_ids"] = selected_ids

                result = api_post("/api/xml/generate", data)

            if result and result.get("success"):
                st.success(f"✅ XML généré avec {result['clips_count']} clip(s)")
                st.code(result["output_path"])
                st.download_button(
                    "⬇️ Télécharger le fichier",
                    data=requests.get(f"{API_URL}/api/xml/download/{result['filename']}").content,
                    file_name=result["filename"],
                    mime="application/xml"
                )
            else:
                st.error(f"Erreur: {result.get('error', result.get('detail', 'Erreur'))}")

    with col_b:
        st.subheader("⚡ Export Rapide")
        quick_folder = st.text_input("Dossier source", key="quick_folder")
        quick_name = st.text_input("Nom du projet", key="quick_name")

        if st.button("⚡ Export rapide"):
            if quick_folder and quick_name:
                with st.spinner("Export en cours..."):
                    result = api_post("/api/xml/quick-export", {
                        "folder_path": quick_folder,
                        "project_name": quick_name,
                    })

                if result and result.get("success"):
                    report = result.get("report", {})
                    st.success(f"✅ {report.get('clips_added', 0)} clip(s) exporté(s)")
                    st.download_button(
                        "⬇️ Télécharger",
                        data=requests.get(f"{API_URL}/api/xml/download/{result['filename']}").content,
                        file_name=result["filename"],
                        mime="application/xml"
                    )
                else:
                    st.error(f"Erreur: {result.get('error', result.get('detail', 'Erreur'))}")

# ============================================================
# TAB 4: Historique
# ============================================================
with tab_history:
    st.header("📋 Historique des Exports")

    history = api_get("/api/xml/history?limit=30")

    if history and "exports" in history:
        exports = history["exports"]

        if exports:
            df = pd.DataFrame(exports)
            df["created_at"] = pd.to_datetime(df["created_at"])

            st.dataframe(
                df[["project_name", "clips_count", "created_at", "output_path"]],
                use_container_width=True
            )
        else:
            st.info("Aucun export réalisé")
    else:
        st.info("Historique non disponible")

# Footer
st.divider()
st.markdown(
    "<div style='text-align: center; color: #666;'>"
    "O-GMIT Brique 4 - Editor Assistant v0.1.0"
    "</div>",
    unsafe_allow_html=True
)
