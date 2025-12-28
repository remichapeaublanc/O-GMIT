"""
Modèles Pydantic pour les requêtes API
O-GMIT v10.17
"""
from typing import List, Dict, Optional, Any
from pydantic import BaseModel


# ============================================================
# MODÈLES AGENT
# ============================================================

class DriveInfo(BaseModel):
    """Informations sur un disque/volume."""
    name: str
    mountpoint: str
    size_gb: float
    used_gb: float


class AgentDrivesRequest(BaseModel):
    """Requête de mise à jour des disques d'un agent."""
    agent_id: str
    drives: List[DriveInfo]


class CheckRequest(BaseModel):
    """Requête de vérification de doublon."""
    agent_id: str
    drive_mountpoint: str
    signature: str
    job_id: Optional[str] = None


class JobCreateRequest(BaseModel):
    """Requête de création de job (v10.17.4: ajout delta_mode, v10.17.10: prescan_validated)."""
    agent_id: str
    drive_mountpoint: str
    project_name: str
    cadreur: str
    camera: str
    shoot_date: str
    delta_mode: bool = False  # v10.17.4: Mode delta (copier uniquement les nouveaux fichiers)
    prescan_validated: bool = False  # v10.17.10: Si True, le pré-scan a validé NEW - skip re-identification


class JobUpdateRequest(BaseModel):
    """Requête de mise à jour de job."""
    status: str
    error_message: Optional[str] = None
    progress: Optional[int] = None
    speed: Optional[str] = None
    eta: Optional[str] = None
    final_path: Optional[str] = None
    verification_progress: Optional[int] = None
    signature: Optional[str] = None
    # v10.19.7: total_files et total_size pour persistence
    total_files: Optional[int] = None
    total_size: Optional[int] = None


class VerifyRequest(BaseModel):
    """Requête de vérification d'intégrité."""
    files: List[Dict[str, Any]]
    signature: str
    source_mountpoint: str
    method: str
    created_at: str


# ============================================================
# MODÈLES PWA UPLOAD
# ============================================================

class FileManifestItem(BaseModel):
    """Métadonnées d'un fichier dans l'upload."""
    path: str
    size: int
    xxhash64: str


class UploadInitRequest(BaseModel):
    """Requête d'initialisation d'upload PWA."""
    project_name: str
    cadreur: str
    camera: str
    shoot_date: str
    total_files: int
    total_size: int
    client_id: str
    files_manifest: List[FileManifestItem]
    signature: Optional[str] = None  # v11.3.5: Signature carte pour détection RESUMABLE
    # v11.5.3: Identification device PWA
    device_id: Optional[str] = None
    local_ip: Optional[str] = None
    session_id: Optional[str] = None


class FileCompleteRequest(BaseModel):
    """Requête de finalisation d'un fichier."""
    file_path: str
    total_chunks: int
    expected_hash: str
    expected_size: int


class ChunkMissingRequest(BaseModel):
    """Requête pour obtenir les chunks manquants."""
    file_path: str
    total_chunks: int


class UploadErrorRequest(BaseModel):
    """Requête pour signaler une erreur d'upload."""
    error_type: str
    error_message: str
    file_path: Optional[str] = None


class PWAStatusUpdate(BaseModel):
    """Mise à jour de statut depuis la PWA."""
    status: str
    progress: Optional[int] = None
    current_file: Optional[str] = None
    error_message: Optional[str] = None


# ============================================================
# MODÈLES CONFIG
# ============================================================

class AddEntryRequest(BaseModel):
    """Requête pour ajouter un cadreur ou caméra."""
    name: str
    official: bool = False


class GuestEmailRequest(BaseModel):
    """v13.6.0: Requête pour enregistrer l'email d'un invité."""
    email: str
    cadreur_nom: Optional[str] = None
    camera: Optional[str] = None


# ============================================================
# MODÈLES METADATA UPDATE
# ============================================================

class MetadataUpdateRequest(BaseModel):
    """Requête de mise à jour des métadonnées d'une tâche."""
    cadreur: Optional[str] = None
    camera: Optional[str] = None
    shoot_date: Optional[str] = None


class MetadataPreviewRequest(BaseModel):
    """Requête de prévisualisation d'une mise à jour."""
    cadreur: Optional[str] = None
    camera: Optional[str] = None
    shoot_date: Optional[str] = None


# ============================================================
# MODÈLES ACTIVITY LOG
# ============================================================

class ActivityLogQuery(BaseModel):
    """Paramètres de requête pour le log d'activité."""
    limit: int = 100
    offset: int = 0
    action_filter: Optional[str] = None
    source_filter: Optional[str] = None
    since_days: Optional[int] = None


# ============================================================
# MODÈLES CARDS
# ============================================================

class CardCheckRequest(BaseModel):
    """Requête de vérification de carte."""
    signature: str
    project_name: str
    files: List[Dict[str, Any]]


class CardRegisterRequest(BaseModel):
    """Requête d'enregistrement de carte."""
    signature: str
    project_name: str
    job_id: str
    cadreur: str
    camera: str
    shoot_date: str
    status: str = "success"
    files: List[Dict[str, Any]]


# ============================================================
# MODÈLES CARDS v10.15+ POUR AGENT MACOS
# ============================================================

class CardIdentifyRequest(BaseModel):
    """Requête d'identification de carte (v10.15)."""
    files: List[Dict[str, Any]]
    project_name: Optional[str] = None
    signature: Optional[str] = None
    source: str = "agent"


class CardRegisterV2Request(BaseModel):
    """Requête d'enregistrement de carte v2 (v10.15)."""
    card_id: Optional[str] = None
    files: List[Dict[str, Any]]
    project_name: Optional[str] = None
    cadreur: Optional[str] = None
    camera: Optional[str] = None
    shoot_date: Optional[str] = None
    source: str = "agent"


class CardNotifyAvailableRequest(BaseModel):
    """Notification de carte disponible (v10.15.4, v10.17.4)."""
    agent_id: str
    mountpoint: str
    status: str
    signature: Optional[str] = None
    total_files: int = 0
    total_size: int = 0
    failed_job_id: Optional[str] = None
    failed_job_path: Optional[str] = None
    failed_job_progress: int = 0  # v10.17.4: Progression du job FAILED
    new_files_count: int = 0
    existing_files_count: int = 0  # v10.17.4: Fichiers déjà sauvegardés (DELTA)
    previous_card_id: Optional[str] = None  # v10.17.4: ID du job original (DUPLICATE)
    # v10.17.4: Métadonnées du job original (DUPLICATE)
    previous_job_project: Optional[str] = None
    previous_job_cadreur: Optional[str] = None
    previous_job_camera: Optional[str] = None
    previous_job_date: Optional[str] = None
    previous_job_path: Optional[str] = None


class CardNotifyRemovedRequest(BaseModel):
    """Notification de carte retirée (v10.15.4)."""
    agent_id: str
    mountpoint: str


class AgentDisconnectRequest(BaseModel):
    """Notification de déconnexion d'agent (v10.18)."""
    agent_id: str
