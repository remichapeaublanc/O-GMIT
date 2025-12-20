"""
O-GMIT SSE Manager v11.3.0
Gestionnaire Server-Sent Events pour communication temps réel.

Ce module gère:
1. Les connexions SSE des clients (Dashboard, Agents, PWA)
2. Le broadcast des événements (job_update, command, agent_status)
3. Le multiplexage des événements par type et filtre

Architecture:
- Un seul endpoint /api/stream pour tous les événements
- Filtrage côté client selon le type d'événement
- Reconnexion automatique gérée par le navigateur/client
"""

import asyncio
import json
import logging
import time
from typing import Dict, Set, Any, Optional, AsyncGenerator
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
import threading

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """Types d'événements SSE."""
    # État des jobs
    JOB_CREATED = "job_created"
    JOB_UPDATED = "job_updated"
    JOB_PROGRESS = "job_progress"
    JOB_DELETED = "job_deleted"

    # Commandes (serveur → agent)
    COMMAND = "command"

    # Agents
    AGENT_CONNECTED = "agent_connected"
    AGENT_DISCONNECTED = "agent_disconnected"
    AGENT_HEARTBEAT = "agent_heartbeat"

    # Cartes
    CARD_DETECTED = "card_detected"
    CARD_REMOVED = "card_removed"

    # Système
    STATE_SYNC = "state_sync"  # Synchronisation complète de l'état
    PING = "ping"  # Keep-alive

    # Admin (BLOC-01: refresh Dashboard après block/unblock)
    ADMIN_EVENT = "admin_event"


@dataclass
class SSEClient:
    """Représente un client SSE connecté."""
    client_id: str
    client_type: str  # "dashboard", "agent", "pwa"
    agent_id: Optional[str] = None  # ID de l'agent si c'est un agent
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=100))
    connected_at: float = field(default_factory=time.time)
    last_event_id: int = 0
    filters: Set[str] = field(default_factory=set)  # Types d'événements à recevoir

    def __hash__(self):
        return hash(self.client_id)


@dataclass
class SSEEvent:
    """Représente un événement SSE à diffuser."""
    event_type: EventType
    data: Dict[str, Any]
    target_agent_id: Optional[str] = None  # Si None, broadcast à tous
    target_job_id: Optional[str] = None  # Pour filtrer par job
    event_id: int = 0
    timestamp: float = field(default_factory=time.time)

    def to_sse_format(self) -> str:
        """Convertit en format SSE standard."""
        lines = []
        if self.event_id:
            lines.append(f"id: {self.event_id}")
        lines.append(f"event: {self.event_type.value}")
        lines.append(f"data: {json.dumps(self.data, ensure_ascii=False)}")
        lines.append("")  # Ligne vide pour terminer l'événement
        return "\n".join(lines) + "\n"


class SSEBroadcastManager:
    """
    Gestionnaire centralisé des connexions SSE et broadcast des événements.

    Thread-safe et asyncio-compatible.
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        """Singleton pattern pour avoir une seule instance."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._clients: Dict[str, SSEClient] = {}
        self._clients_by_type: Dict[str, Set[str]] = defaultdict(set)
        self._clients_by_agent: Dict[str, str] = {}  # agent_id -> client_id
        self._event_counter = 0
        self._lock = asyncio.Lock()
        self._sync_lock = threading.Lock()

        # File d'attente pour les événements (thread-safe)
        self._event_queue: asyncio.Queue = None
        self._broadcast_task: asyncio.Task = None

        # Stats
        self._stats = {
            "total_connections": 0,
            "total_events_sent": 0,
            "total_events_dropped": 0,
        }

        self._initialized = True
        logger.info("🔌 SSE Broadcast Manager initialisé")

    async def _ensure_event_loop(self):
        """S'assure que la queue et la tâche de broadcast existent."""
        if self._event_queue is None:
            self._event_queue = asyncio.Queue(maxsize=1000)

        if self._broadcast_task is None or self._broadcast_task.done():
            self._broadcast_task = asyncio.create_task(self._broadcast_loop())

    async def _broadcast_loop(self):
        """Boucle de broadcast des événements."""
        logger.info("🔄 SSE Broadcast loop démarrée")
        while True:
            try:
                event = await self._event_queue.get()
                await self._dispatch_event(event)
            except asyncio.CancelledError:
                logger.info("🛑 SSE Broadcast loop arrêtée")
                break
            except Exception as e:
                logger.error(f"❌ Erreur broadcast SSE: {e}")

    async def _dispatch_event(self, event: SSEEvent):
        """Dispatch un événement aux clients concernés."""
        async with self._lock:
            clients_to_notify = []

            # Déterminer les clients à notifier
            if event.target_agent_id:
                # Événement ciblé pour un agent spécifique
                client_id = self._clients_by_agent.get(event.target_agent_id)
                if client_id and client_id in self._clients:
                    clients_to_notify.append(self._clients[client_id])
            else:
                # Broadcast à tous les clients
                clients_to_notify = list(self._clients.values())

            # Filtrer par type si le client a des filtres
            sse_data = event.to_sse_format()

            for client in clients_to_notify:
                # Vérifier les filtres du client
                if client.filters and event.event_type.value not in client.filters:
                    continue

                try:
                    # Non-blocking put avec timeout
                    client.queue.put_nowait(sse_data)
                    self._stats["total_events_sent"] += 1
                except asyncio.QueueFull:
                    self._stats["total_events_dropped"] += 1
                    logger.warning(f"⚠️ Queue pleine pour client {client.client_id}, événement dropé")

    async def register_client(
        self,
        client_id: str,
        client_type: str,
        agent_id: Optional[str] = None,
        filters: Optional[Set[str]] = None
    ) -> SSEClient:
        """
        Enregistre un nouveau client SSE.

        Args:
            client_id: ID unique du client
            client_type: "dashboard", "agent", "pwa"
            agent_id: ID de l'agent (si client_type == "agent")
            filters: Types d'événements à recevoir (None = tous)

        Returns:
            SSEClient enregistré
        """
        await self._ensure_event_loop()

        async with self._lock:
            client = SSEClient(
                client_id=client_id,
                client_type=client_type,
                agent_id=agent_id,
                filters=filters or set()
            )

            self._clients[client_id] = client
            self._clients_by_type[client_type].add(client_id)

            if agent_id:
                self._clients_by_agent[agent_id] = client_id

            self._stats["total_connections"] += 1

            logger.info(f"🔌 Client SSE connecté: {client_id} (type={client_type}, agent={agent_id})")

            # Notifier les autres clients de la connexion
            if client_type == "agent":
                await self._event_queue.put(SSEEvent(
                    event_type=EventType.AGENT_CONNECTED,
                    data={"agent_id": agent_id, "client_id": client_id}
                ))

            return client

    async def unregister_client(self, client_id: str):
        """Désenregistre un client SSE."""
        async with self._lock:
            if client_id not in self._clients:
                return

            client = self._clients[client_id]

            # Nettoyer les références
            del self._clients[client_id]
            self._clients_by_type[client.client_type].discard(client_id)

            if client.agent_id and self._clients_by_agent.get(client.agent_id) == client_id:
                del self._clients_by_agent[client.agent_id]

            logger.info(f"🔌 Client SSE déconnecté: {client_id}")

            # Notifier les autres clients
            if client.client_type == "agent" and client.agent_id:
                try:
                    await self._event_queue.put(SSEEvent(
                        event_type=EventType.AGENT_DISCONNECTED,
                        data={"agent_id": client.agent_id, "client_id": client_id}
                    ))
                except:
                    pass

    async def broadcast(
        self,
        event_type: EventType,
        data: Dict[str, Any],
        target_agent_id: Optional[str] = None,
        target_job_id: Optional[str] = None
    ):
        """
        Broadcast un événement à tous les clients (ou ciblé).

        Args:
            event_type: Type d'événement
            data: Données de l'événement
            target_agent_id: Si défini, envoie uniquement à cet agent
            target_job_id: Inclus dans les données pour filtrage côté client
        """
        await self._ensure_event_loop()

        self._event_counter += 1

        if target_job_id:
            data["job_id"] = target_job_id

        event = SSEEvent(
            event_type=event_type,
            data=data,
            target_agent_id=target_agent_id,
            target_job_id=target_job_id,
            event_id=self._event_counter
        )

        try:
            await self._event_queue.put(event)
        except asyncio.QueueFull:
            logger.error("❌ Queue d'événements SSE pleine!")
            self._stats["total_events_dropped"] += 1

    def broadcast_sync(
        self,
        event_type: EventType,
        data: Dict[str, Any],
        target_agent_id: Optional[str] = None,
        target_job_id: Optional[str] = None
    ):
        """
        Version synchrone de broadcast (pour appels depuis code non-async).

        Utilise un thread pour envoyer l'événement de manière non-bloquante.
        """
        try:
            loop = asyncio.get_running_loop()
            asyncio.create_task(self.broadcast(event_type, data, target_agent_id, target_job_id))
        except RuntimeError:
            # Pas de loop en cours, créer un thread
            import threading
            def _send():
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    loop.run_until_complete(self.broadcast(event_type, data, target_agent_id, target_job_id))
                    loop.close()
                except Exception as e:
                    logger.error(f"❌ Erreur broadcast_sync: {e}")

            threading.Thread(target=_send, daemon=True).start()

    async def send_command(
        self,
        agent_id: str,
        command: str,
        job_id: str,
        **kwargs
    ):
        """
        Envoie une commande à un agent spécifique.

        Args:
            agent_id: ID de l'agent cible
            command: Commande (CANCEL, PAUSE, RESUME, etc.)
            job_id: ID du job concerné
            **kwargs: Paramètres additionnels
        """
        await self.broadcast(
            event_type=EventType.COMMAND,
            data={
                "command": command,
                "job_id": job_id,
                "timestamp": time.time(),
                **kwargs
            },
            target_agent_id=agent_id
        )
        logger.info(f"📡 Commande SSE envoyée: {command} -> {agent_id} (job={job_id})")

    async def broadcast_job_update(self, job: Dict[str, Any]):
        """Broadcast une mise à jour de job."""
        await self.broadcast(
            event_type=EventType.JOB_UPDATED,
            data=job,
            target_job_id=job.get("id")
        )

    async def broadcast_job_progress(
        self,
        job_id: str,
        progress: int,
        speed: Optional[float] = None,
        eta: Optional[str] = None,
        status: Optional[str] = None
    ):
        """Broadcast une mise à jour de progression."""
        data = {
            "job_id": job_id,
            "progress": progress,
            "timestamp": time.time()
        }
        if speed is not None:
            data["speed"] = speed
        if eta is not None:
            data["eta"] = eta
        if status is not None:
            data["status"] = status

        await self.broadcast(
            event_type=EventType.JOB_PROGRESS,
            data=data,
            target_job_id=job_id
        )

    async def broadcast_state_sync(self, state: Dict[str, Any]):
        """Broadcast une synchronisation complète de l'état."""
        await self.broadcast(
            event_type=EventType.STATE_SYNC,
            data=state
        )

    async def client_event_generator(self, client: SSEClient) -> AsyncGenerator[str, None]:
        """
        Générateur d'événements pour un client SSE.

        Utilisé par le endpoint FastAPI pour streamer les événements.
        """
        try:
            # Envoyer un ping initial
            yield SSEEvent(
                event_type=EventType.PING,
                data={"connected": True, "client_id": client.client_id}
            ).to_sse_format()

            while True:
                try:
                    # Attendre un événement avec timeout (pour les keep-alive)
                    event_data = await asyncio.wait_for(
                        client.queue.get(),
                        timeout=30.0
                    )
                    yield event_data
                except asyncio.TimeoutError:
                    # Envoyer un ping keep-alive
                    yield SSEEvent(
                        event_type=EventType.PING,
                        data={"keepalive": True, "timestamp": time.time()}
                    ).to_sse_format()
        except asyncio.CancelledError:
            logger.debug(f"🔌 Client {client.client_id} stream cancelled")
            raise
        except Exception as e:
            logger.error(f"❌ Erreur stream client {client.client_id}: {e}")
            raise

    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques du manager."""
        return {
            **self._stats,
            "active_connections": len(self._clients),
            "connections_by_type": {
                t: len(clients) for t, clients in self._clients_by_type.items()
            },
            "event_counter": self._event_counter
        }

    def get_connected_agents(self) -> Dict[str, str]:
        """Retourne les agents connectés via SSE."""
        return dict(self._clients_by_agent)


# Instance singleton
_manager: Optional[SSEBroadcastManager] = None


def get_sse_manager() -> SSEBroadcastManager:
    """Retourne l'instance singleton du SSE Manager."""
    global _manager
    if _manager is None:
        _manager = SSEBroadcastManager()
    return _manager
