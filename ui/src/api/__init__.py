"""
Module API Client pour le Dashboard O-GMIT
"""
from .client import (
    get_auth_headers,
    fetch_state,
    send_action,
    send_archive,
    send_create,
    send_clean,
    send_backup,
    send_clean_agents,
    send_unarchive,
    fetch_blocked_devices,
    clear_all_blocked_devices,
    add_official_entry,
)
from .system import fetch_system_stats, format_bytes_speed
from .metadata import preview_metadata_update, execute_metadata_update, fetch_activity_log

__all__ = [
    # client.py
    "get_auth_headers",
    "fetch_state",
    "send_action",
    "send_archive",
    "send_create",
    "send_clean",
    "send_backup",
    "send_clean_agents",
    "send_unarchive",
    "fetch_blocked_devices",
    "clear_all_blocked_devices",
    "add_official_entry",
    # system.py
    "fetch_system_stats",
    "format_bytes_speed",
    # metadata.py
    "preview_metadata_update",
    "execute_metadata_update",
    "fetch_activity_log",
]
