import asyncio
import logging
from api_client import get_state_from_api, claim_job, update_job_status
from modules.worker import AsyncRsyncWorker

logger = logging.getLogger(__name__)

# STAB-01: Lock pour proteger les variables partagees contre les race conditions
_workers_lock = asyncio.Lock()
active_workers = {}
active_tasks = {}

# STAB-03: Set pour tracker les jobs en cours de traitement (évite double-claim)
_processing_jobs = set()


async def poll_server(agent_id: str, available_drives: list):
    loop = asyncio.get_running_loop()

    # STAB-03: Acquérir le lock AVANT le fetch pour éviter les race conditions
    # entre deux polls rapides qui verraient le même état
    async with _workers_lock:
        state = await loop.run_in_executor(None, get_state_from_api)

        if not state: return

        for job in state.get("jobs", []):
            job_id = job["id"]

            if job_id in active_workers:
                worker = active_workers[job_id]
                server_status = job["status"]

                if server_status == "PAUSING" and not worker.is_paused:
                    await worker.pause()
                elif server_status == "RESUMING" and worker.is_paused:
                    await worker.resume()
                elif server_status == "RUNNING" and worker.is_paused:
                    await worker.resume()

                elif server_status == "CANCELLING":
                    if not worker.stop_waiting_event.is_set():
                        logger.info(f"🛑 Ordre d'annulation pour {job_id}. Arrêt immédiat (Sans éjection).")
                        await worker.stop()

                        # CORRECTIF v9.1.2 : Pas d'éjection automatique sur annulation !
                        # On force le statut CANCELLED pour confirmer l'arrêt à l'UI.
                        # La carte reste montée pour permettre une nouvelle tentative.
                        worker.stop_waiting_event.set()
                        await loop.run_in_executor(None, lambda: update_job_status(job_id, "CANCELLED",
                                                                                   error="Arrêt manuel utilisateur"))

                elif server_status == "EJECT_REQUESTED":
                    await worker.eject_source_secured(silent=False)

                elif server_status == "VERIFIED_OK":
                    if not worker.stop_waiting_event.is_set():
                        logger.info(f"✅ Job {job_id} validé. Lancement de l'éjection automatique (SILENCIEUSE)...")
                        await worker.eject_source_secured(silent=True)

                elif server_status in ["EJECTED", "FAILED_EJECT", "CANCELLED", "FAILED", "CORRUPTED", "VERIFIED_OK"]:
                    if worker.proc is None and not worker.stop_waiting_event.is_set():
                        pass

                    if worker.stop_waiting_event.is_set():
                        logger.info(f"Nettoyage du worker {job_id} (Cycle terminé).")

        finished_ids = []
        for jid, task in active_tasks.items():
            if task.done():
                finished_ids.append(jid)
                try:
                    task.result()
                except Exception as e:
                    logger.error(f"Erreur tache {jid}: {e}")

        for jid in finished_ids:
            active_tasks.pop(jid, None)
            active_workers.pop(jid, None)
            logger.info(f"Tache {jid} nettoye.")

        drive_map = {d["mountpoint"]: d for d in available_drives}

        for job in state.get("jobs", []):
            job_id = job["id"]

            if job.get("agent_id") != agent_id: continue
            if job.get("status") != "PENDING": continue
            if job_id in active_workers: continue

            if job.get("drive_mountpoint") in drive_map:
                logger.info(f"Nouvelle tache detectee : {job_id}")
                claimed_job = await loop.run_in_executor(None, lambda: claim_job(job_id))
                if claimed_job:
                    worker = AsyncRsyncWorker(claimed_job)
                    active_workers[job_id] = worker
                    task = asyncio.create_task(worker.run())
                    active_tasks[job_id] = task