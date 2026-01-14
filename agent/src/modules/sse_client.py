"""
O-GMIT SSE Client v11.3.0
Client Server-Sent Events pour l'agent macOS.

Ce module gère:
1. La connexion SSE au serveur pour recevoir les commandes instantanément
2. La reconnexion automatique en cas de perte de connexion
3. Le dispatch des commandes reçues vers le poller/workers

Architecture:
- Thread séparé pour la connexion SSE
- Queue pour dispatcher les commandes vers le code async principal
- Fallback sur le polling HTTP si SSE indisponible
"""

import asyncio
import json
import logging
import os
import threading
import time
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass
from enum import Enum
import queue

# sseclient-py est nécessaire: pip install sseclient-py
try:
    import sseclient
    SSE_AVAILABLE = True
except ImportError:
    SSE_AVAILABLE = False

import requests

logger = logging.getLogger(__name__)


class CommandType(str, Enum):
    """Types de commandes SSE."""
    CANCEL = "CANCEL"
    CANCELLING = "CANCELLING"
    PAUSE = "PAUSE"
    PAUSING = "PAUSING"
    RESUME = "RESUME"
    RESUMING = "RESUMING"
    EJECT = "EJECT"
    EJECT_REQUESTED = "EJECT_REQUESTED"


@dataclass
class SSECommand:
    """Commande reçue via SSE."""
    command: str
    job_id: str
    timestamp: float
    extra: Dict[str, Any] = None

    def __post_init__(self):
        if self.extra is None:
            self.extra = {}


class SSEClient:
    """
    Client SSE pour recevoir les commandes du serveur en temps réel.

    Usage:
        client = SSEClient(
            api_url="http://<NAS_IP>:9001",  # Configuré via .env
            api_token="...",
            agent_id="MacBook-Pro-xxx"
        )

        # Démarrer dans un thread séparé
        client.start()

        # Dans la boucle async principale
        while True:
            cmd = client.get_command()  # Non-blocking
            if cmd:
                handle_command(cmd)
            await asyncio.sleep(0.1)

        # À l'arrêt
        client.stop()
    """

    def __init__(
        self,
        api_url: str,
        api_token: str,
        agent_id: str,
        reconnect_delay: float = 5.0,
        max_reconnect_delay: float = 60.0
    ):
        self.api_url = api_url.rstrip("/")
        self.api_token = api_token
        self.agent_id = agent_id
        self.reconnect_delay = reconnect_delay
        self.max_reconnect_delay = max_reconnect_delay

        # État de connexion
        self._connected = False
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Queue pour les commandes reçues (thread-safe)
        self._command_queue: queue.Queue = queue.Queue(maxsize=100)

        # Stats
        self._stats = {
            "connected_at": None,
            "disconnected_at": None,
            "reconnect_count": 0,
            "commands_received": 0,
            "last_event_at": None,
            "ping_count": 0
        }

        # Callbacks optionnels
        self._on_connect: Optional[Callable] = None
        self._on_disconnect: Optional[Callable] = None

    @property
    def is_connected(self) -> bool:
        """Retourne True si la connexion SSE est active."""
        return self._connected

    @property
    def is_available(self) -> bool:
        """Retourne True si le client SSE peut être utilisé."""
        return SSE_AVAILABLE

    def set_callbacks(
        self,
        on_connect: Optional[Callable] = None,
        on_disconnect: Optional[Callable] = None
    ):
        """Configure les callbacks de connexion/déconnexion."""
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect

    def start(self):
        """Démarre le client SSE dans un thread séparé."""
        if not SSE_AVAILABLE:
            logger.warning("⚠️ sseclient-py non installé, SSE désactivé (pip install sseclient-py)")
            return False

        if self._running:
            logger.warning("SSE client déjà en cours d'exécution")
            return False

        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

        logger.info(f"🔌 SSE Client démarré (agent_id={self.agent_id})")
        return True

    def stop(self):
        """Arrête le client SSE."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        self._connected = False
        logger.info("🔌 SSE Client arrêté")

    def get_command(self, timeout: float = 0) -> Optional[SSECommand]:
        """
        Récupère une commande de la queue (non-blocking par défaut).

        Args:
            timeout: 0 = non-blocking, >0 = attente max en secondes

        Returns:
            SSECommand ou None si pas de commande
        """
        try:
            if timeout <= 0:
                return self._command_queue.get_nowait()
            else:
                return self._command_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques du client."""
        return {
            **self._stats,
            "connected": self._connected,
            "queue_size": self._command_queue.qsize()
        }

    def _run_loop(self):
        """Boucle principale du thread SSE."""
        current_delay = self.reconnect_delay

        while self._running:
            try:
                self._connect_and_listen()
                # Si on sort normalement, c'est une déconnexion propre
                current_delay = self.reconnect_delay
            except Exception as e:
                logger.error(f"❌ Erreur SSE: {e}")
                self._stats["disconnected_at"] = time.time()

            if not self._running:
                break

            # Reconnexion avec backoff exponentiel
            self._connected = False
            if self._on_disconnect:
                try:
                    self._on_disconnect()
                except Exception as e:
                    # v12.7.0: Logger les erreurs de callback au lieu de les ignorer
                    logger.debug(f"Erreur callback on_disconnect: {e}")

            logger.info(f"🔄 Reconnexion SSE dans {current_delay:.0f}s...")
            time.sleep(current_delay)

            # Backoff exponentiel plafonné
            current_delay = min(current_delay * 1.5, self.max_reconnect_delay)
            self._stats["reconnect_count"] += 1

    def _connect_and_listen(self):
        """Se connecte au serveur SSE et écoute les événements."""
        url = f"{self.api_url}/api/stream?client_type=agent&agent_id={self.agent_id}"

        headers = {
            "X-API-Token": self.api_token,
            "Accept": "text/event-stream",
            "Cache-Control": "no-cache"
        }

        logger.info(f"🔌 Connexion SSE: {url}")

        # Connexion avec timeout
        response = requests.get(
            url,
            headers=headers,
            stream=True,
            timeout=(10, None)  # 10s connect timeout, pas de read timeout
        )

        if response.status_code != 200:
            logger.error(f"❌ SSE connexion refusée: {response.status_code}")
            raise ConnectionError(f"SSE status {response.status_code}")

        # Créer le client SSE
        client = sseclient.SSEClient(response)

        self._connected = True
        self._stats["connected_at"] = time.time()

        if self._on_connect:
            try:
                self._on_connect()
            except Exception as e:
                # v12.7.0: Logger les erreurs de callback au lieu de les ignorer
                logger.debug(f"Erreur callback on_connect: {e}")

        logger.info("✅ Connexion SSE établie")

        # Écouter les événements
        for event in client.events():
            if not self._running:
                break

            self._stats["last_event_at"] = time.time()

            # Traiter l'événement
            self._handle_event(event)

    def _handle_event(self, event):
        """Traite un événement SSE reçu."""
        try:
            # Ignorer les pings (log throttled: 1 sur 100)
            if event.event == "ping":
                self._stats["ping_count"] += 1
                if self._stats["ping_count"] % 100 == 0:
                    logger.debug(f"🏓 SSE ping #{self._stats['ping_count']}")
                return

            # Parser les données JSON
            try:
                data = json.loads(event.data)
            except json.JSONDecodeError:
                logger.warning(f"⚠️ SSE data invalide: {event.data[:100]}")
                return

            # Traiter selon le type d'événement
            if event.event == "command":
                self._handle_command(data)
            elif event.event == "job_updated":
                # Pour l'instant on ignore les updates de job via SSE
                # Le poller HTTP continue de les récupérer
                logger.debug(f"📡 SSE job_updated: {data.get('id', '?')}")
            elif event.event == "state_sync":
                logger.debug("📡 SSE state_sync reçu")
            else:
                logger.debug(f"📡 SSE event ignoré: {event.event}")

        except Exception as e:
            logger.error(f"❌ Erreur traitement SSE event: {e}")

    def _handle_command(self, data: Dict[str, Any]):
        """Traite une commande reçue."""
        command = data.get("command", "")
        job_id = data.get("job_id", "")
        timestamp = data.get("timestamp", time.time())

        if not command or not job_id:
            logger.warning(f"⚠️ Commande SSE invalide: {data}")
            return

        logger.info(f"📡 Commande SSE reçue: {command} pour job {job_id}")

        cmd = SSECommand(
            command=command,
            job_id=job_id,
            timestamp=timestamp,
            extra=data
        )

        try:
            self._command_queue.put_nowait(cmd)
            self._stats["commands_received"] += 1
        except queue.Full:
            logger.warning("⚠️ Queue de commandes pleine, commande ignorée")


# Instance globale
_sse_client: Optional[SSEClient] = None


def get_sse_client() -> Optional[SSEClient]:
    """Retourne l'instance globale du client SSE."""
    return _sse_client


def init_sse_client(api_url: str, api_token: str, agent_id: str) -> Optional[SSEClient]:
    """Initialise et démarre le client SSE global."""
    global _sse_client

    if not SSE_AVAILABLE:
        logger.warning("⚠️ SSE non disponible (pip install sseclient-py)")
        return None

    _sse_client = SSEClient(
        api_url=api_url,
        api_token=api_token,
        agent_id=agent_id
    )

    if _sse_client.start():
        return _sse_client
    else:
        _sse_client = None
        return None


def stop_sse_client():
    """Arrête le client SSE global."""
    global _sse_client
    if _sse_client:
        _sse_client.stop()
        _sse_client = None
