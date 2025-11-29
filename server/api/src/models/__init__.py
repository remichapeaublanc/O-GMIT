"""
Modèles Pydantic pour l'API O-GMIT
"""
from .requests import (
    # Agent
    DriveInfo,
    AgentDrivesRequest,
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
    # Metadata
    MetadataUpdateRequest,
    MetadataPreviewRequest,
    # Activity Log
    ActivityLogQuery,
    # Cards
    CardCheckRequest,
    CardRegisterRequest,
)

__all__ = [
    "DriveInfo",
    "AgentDrivesRequest",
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
    "MetadataUpdateRequest",
    "MetadataPreviewRequest",
    "ActivityLogQuery",
    "CardCheckRequest",
    "CardRegisterRequest",
]
