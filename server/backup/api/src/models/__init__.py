"""
Modèles Pydantic pour l'API O-GMIT
"""
from .requests import (
    # Agent
    DriveInfo,
    AgentDrivesRequest,
    AgentDisconnectRequest,
    CheckRequest,
    JobCreateRequest,
    JobUpdateRequest,
    VerifyRequest,
    # PWA Upload
    FileManifestItem,
    UploadInitRequest,
    FileCompleteRequest,
    ChunkMissingRequest,
    UploadErrorRequest,
    PWAStatusUpdate,
    # Config
    AddEntryRequest,
    GuestEmailRequest,
    # Metadata
    MetadataUpdateRequest,
    MetadataPreviewRequest,
    # Activity Log
    ActivityLogQuery,
    # Cards
    CardCheckRequest,
    CardRegisterRequest,
    # Cards v10.15+ Agent macOS
    CardIdentifyRequest,
    CardRegisterV2Request,
    CardNotifyAvailableRequest,
    CardNotifyRemovedRequest,
)

__all__ = [
    "DriveInfo",
    "AgentDrivesRequest",
    "AgentDisconnectRequest",
    "CheckRequest",
    "JobCreateRequest",
    "JobUpdateRequest",
    "VerifyRequest",
    "FileManifestItem",
    "UploadInitRequest",
    "FileCompleteRequest",
    "ChunkMissingRequest",
    "UploadErrorRequest",
    "PWAStatusUpdate",
    "AddEntryRequest",
    "GuestEmailRequest",
    "MetadataUpdateRequest",
    "MetadataPreviewRequest",
    "ActivityLogQuery",
    "CardCheckRequest",
    "CardRegisterRequest",
    "CardIdentifyRequest",
    "CardRegisterV2Request",
    "CardNotifyAvailableRequest",
    "CardNotifyRemovedRequest",
]
