import asyncio
import logging
from api_client import get_state_from_api, claim_job, update_job_status
from modules.worker import AsyncRsyncWorker

logger = logging.getLogger(__name__)

# STAB-01: Lock pour proteger les variables partagees contre les race conditions
_workers_lock = asyncio.Lock()
active_workers = {}
active_tasks = {}


async def stop_workers_for_mountpoint(mountpoint: str):
    """
    v10.17.2: Arrête immédiatement tous les workers qui utilisent ce mountpoint.
    Appelé quand une carte est retirée pour éviter que le worker continue
    à envoyer des updates de progression pendant ~30s avant de détecter l'erreur.

    v10.17.3: Ne pas mettre en FAILED si le job est déjà terminé (VERIFIED_OK, EJECTED)

    v12.4: CORRECTION A-06 - Éviter deadlock en séparant collecte et arrêt
    On collecte les workers AVEC le lock, puis on les arrête HORS du lock.
    Cela évite un deadlock si worker.stop() attend une opération qui
    nécessite elle-même le lock.
    """
    # Étape 1: Collecter les workers à arrêter AVEC le lock
    async with _workers_lock:
        workers_to_stop = []
        for job_id, worker in list(active_workers.items()):
            if worker.source == mountpoint:
                # v10.17.3: Vérifier si le job est déjà terminé avec succès
                if worker.stop_waiting_event.is_set():
                    logger.info(f"ℹ️ Worker {job_id} déjà terminé, pas de mise en FAILED")
                    continue

                real_progress = getattr(worker, 'last_known_progress', 0)

                # v10.17.3: Si la progression est à 100%, le transfert était probablement terminé
                if real_progress >= 100 or worker.proc is None:
                    logger.info(f"ℹ️ Worker {job_id} semble terminé (progress={real_progress}%, proc={worker.proc}), pas de mise en FAILED")
                    worker.stop_waiting_event.set()
                    continue

                workers_to_stop.append((job_id, worker, real_progress))

    # Étape 2: Arrêter les workers HORS du lock (évite deadlock)
    for job_id, worker, real_progress in workers_to_stop:
        logger.info(f"🛑 Arrêt immédiat du worker {job_id} (carte {mountpoint} retirée, progress={real_progress}%)")

        try:
            # v12.4: Timeout pour éviter blocage si worker ne répond pas
            await asyncio.wait_for(worker.stop(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning(f"⚠️ Timeout arrêt worker {job_id}, forçage stop_waiting_event")

        # Mettre le job en FAILED immédiatement avec la vraie progression
        await asyncio.get_running_loop().run_in_executor(
            None,
            lambda jid=job_id, prog=real_progress: update_job_status(
                jid, "FAILED",
                error="Carte éjectée pendant le transfert",
                progress=prog
            )
        )
        worker.stop_waiting_event.set()


async def poll_server(agent_id: str, available_drives: list):
    """
    v12.7.0: CORRECTION DEADLOCK - Fetch API HORS du lock.

    Le fetch réseau peut prendre plusieurs secondes (timeout, latence).
    Faire cet appel AVEC le lock bloquait toutes les autres opérations
    (pause, cancel, éjection) pendant ce temps.

    Nouvelle architecture:
    1. Fetch état API HORS du lock (peut être lent)
    2. Acquérir le lock uniquement pour les opérations sur active_workers
    3. Libérer le lock rapidement

    Note: Légère race condition possible entre fetch et lock, mais acceptable
    car le pire cas est de traiter un état légèrement obsolète (pas de corruption).
    """
    loop = asyncio.get_running_loop()

    # v12.7.0: Fetch HORS du lock (évite deadlock si réseau lent)
    state = await loop.run_in_executor(None, get_state_from_api)
    if not state:
        return

    # v12.7.0: Lock seulement pour les opérations sur active_workers
    async with _workers_lock:
        for job in state.get("jobs", []):
            job_id = job["id"]

            if job_id in active_workers:
                worker = active_workers[job_id]
                server_status = job["status"]

                if server_status == "PAUSING" and not worker.is_paused:
                    logger.info(f"⏸️  Ordre de PAUSE reçu pour {job_id}")
                    await worker.pause()
                elif server_status == "RESUMING" and worker.is_paused:
                    logger.info(f"▶️  Ordre de REPRISE reçu pour {job_id}")
                    await worker.resume()
                elif server_status == "RUNNING" and worker.is_paused:
                    logger.info(f"▶️  Ordre de REPRISE reçu pour {job_id} (status RUNNING)")
                    await worker.resume()

                elif server_status == "CANCELLING":
                    if not worker.stop_waiting_event.is_set():
                        logger.info(f"🛑 Ordre de CANCEL reçu pour {job_id}. Arrêt immédiat (Sans éjection).")
                        # v11.1.3: Marquer l'arrêt comme volontaire AVANT d'appeler stop()
                        # Cela permet au worker de reporter CANCELLED au lieu de FAILED
                        worker.cancelled_by_user = True
                        await worker.stop()

                        # CORRECTIF v9.1.2 : Pas d'éjection automatique sur annulation !
                        # La carte reste montée pour permettre une nouvelle tentative.
                        worker.stop_waiting_event.set()
                        # v11.1.3: Le worker reportera lui-même CANCELLED grâce au flag
                        # On garde ce fallback au cas où le worker n'a pas eu le temps de reporter
                        await loop.run_in_executor(None, lambda: update_job_status(job_id, "CANCELLED",
                                                                                   error="Annulé par l'utilisateur"))

                elif server_status == "EJECT_REQUESTED":
                    await worker.eject_source_secured(silent=False)

                elif server_status == "VERIFIED_OK":
                    if not worker.stop_waiting_event.is_set():
                        logger.info(f"✅ Job {job_id} validé. Lancement de l'éjection automatique (SILENCIEUSE)...")
                        await worker.eject_source_secured(silent=True)

                elif server_status in ["EJECTED", "FAILED_EJECT", "CANCELLED", "FAILED", "CORRUPTED", "VERIFIED_OK"]:
                    # v12.4: CORRECTION A-09 - Cleanup forcé des workers zombies
                    # Un worker avec proc=None et stop_waiting_event non set est "zombie"
                    # Il attend indéfiniment sans rien faire -> le forcer à terminer
                    if worker.proc is None and not worker.stop_waiting_event.is_set():
                        logger.warning(f"⚠️ Worker zombie détecté pour {job_id} (status={server_status}), cleanup forcé")
                        worker.stop_waiting_event.set()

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

        # v10.18.1: Construire un set des mountpoints déjà utilisés par un worker actif
        # Empêche de lancer deux workers sur la même carte (même si job_id différent)
        active_mountpoints = {w.source for w in active_workers.values()}

        for job in state.get("jobs", []):
            job_id = job["id"]
            job_status = job.get("status")
            job_mountpoint = job.get("drive_mountpoint")

            if job.get("agent_id") != agent_id: continue
            if job_id in active_workers: continue

            # v10.18.1: CORRECTION CRITIQUE - Ne pas lancer un worker si un autre
            # utilise déjà le même mountpoint (évite rsync en double)
            if job_mountpoint in active_mountpoints:
                logger.debug(f"⏳ Job {job_id} ignoré: mountpoint {job_mountpoint} déjà en cours de transfert")
                continue

            # v10.15.4: Gérer les jobs PENDING normaux
            # v10.19.6: PRESCAN_NEW n'existe plus, le flag prescan_validated suffit
            if job_status == "PENDING":
                if job.get("drive_mountpoint") in drive_map:
                    logger.info(f"Nouvelle tache detectee : {job_id} (status: {job_status})")
                    claimed_job = await loop.run_in_executor(None, lambda: claim_job(job_id))
                    if claimed_job:
                        worker = AsyncRsyncWorker(claimed_job)
                        active_workers[job_id] = worker
                        task = asyncio.create_task(worker.run())
                        active_tasks[job_id] = task

            # v10.15.4: Gérer les jobs RESUME (utilisateur a cliqué "Réparer")
            # Quand un job passe de RESUME_AVAILABLE à RESUME, c'est que l'utilisateur
            # a choisi de reprendre le transfert. On démarre un worker pour ce job.
            elif job_status == "RESUME":
                mountpoint = job.get("drive_mountpoint")
                if mountpoint in drive_map:
                    logger.info(f"🔧 Reprise de tâche demandée: {job_id}")
                    # Pas besoin de claim car c'est notre job existant
                    worker = AsyncRsyncWorker(job)
                    active_workers[job_id] = worker
                    task = asyncio.create_task(worker.run())
                    active_tasks[job_id] = task

            # v10.18.2: Gérer les jobs REVERIFY (re-vérification après CORRUPTED)
            # L'utilisateur a cliqué "Réparer" sur un job CORRUPTED
            # On recalcule le manifest et on l'envoie au serveur pour re-vérification
            elif job_status == "REVERIFY":
                mountpoint = job.get("drive_mountpoint")
                if mountpoint in drive_map:
                    logger.info(f"🔄 Re-vérification demandée: {job_id}")
                    worker = AsyncRsyncWorker(job)
                    active_workers[job_id] = worker
                    task = asyncio.create_task(worker.run())
                    active_tasks[job_id] = task

            # v10.18.2: Gérer les jobs REPAIR_NEEDED (fichiers corrompus confirmés)
            # Le serveur a confirmé que certains fichiers sont corrompus
            # On doit recopier uniquement ces fichiers
            elif job_status == "REPAIR_NEEDED":
                mountpoint = job.get("drive_mountpoint")
                if mountpoint in drive_map:
                    logger.info(f"🔧 Réparation fichiers demandée: {job_id}")
                    worker = AsyncRsyncWorker(job)
                    active_workers[job_id] = worker
                    task = asyncio.create_task(worker.run())
                    active_tasks[job_id] = task

            # v10.15.4: Gérer les jobs FORCE_NEW ou DELTA (utilisateur a choisi une action)
            elif job_status in ["FORCE_NEW", "DELTA"]:
                mountpoint = job.get("drive_mountpoint")
                if mountpoint in drive_map:
                    logger.info(f"🆕 Action utilisateur: {job_status} pour {job_id}")
                    worker = AsyncRsyncWorker(job)
                    active_workers[job_id] = worker
                    task = asyncio.create_task(worker.run())
                    active_tasks[job_id] = task

            # v10.18: Reprise automatique des jobs RUNNING orphelins
            # Cas: agent redémarré alors qu'un transfert était en cours
            # Le job est RUNNING sur le serveur mais il n'y a plus de worker local
            #
            # v11.2.2: PROTECTION CONTRE LES REPRISES NON VOULUES
            # Ne PAS reprendre si le job a été volontairement annulé (cancelled_by = "admin")
            # Cela évite le "feu d'artifice" quand on annule plusieurs jobs rapidement
            elif job_status == "RUNNING":
                # v11.2.2: Vérifier si le job a été annulé volontairement
                # Si cancelled_by est défini, c'est une race condition - ignorer
                if job.get("cancelled_by"):
                    logger.debug(f"⏭️ Job {job_id} ignoré: marqué comme annulé (cancelled_by={job.get('cancelled_by')})")
                    continue

                mountpoint = job.get("drive_mountpoint")
                if mountpoint in drive_map:
                    # Carte présente → reprise automatique
                    # rsync reprendra là où il s'était arrêté (--partial)
                    logger.info(f"🔄 Reprise automatique: job {job_id} était RUNNING mais sans worker actif")
                    worker = AsyncRsyncWorker(job)
                    active_workers[job_id] = worker
                    task = asyncio.create_task(worker.run())
                    active_tasks[job_id] = task
                else:
                    # Carte absente → mettre en FAILED pour reprise manuelle ultérieure
                    # (comme RESUME_AVAILABLE quand la carte sera réinsérée)
                    logger.warning(f"⚠️ Job {job_id} était RUNNING mais la carte {mountpoint} n'est plus disponible")
                    progress = job.get("progress", 0)
                    await loop.run_in_executor(
                        None,
                        lambda jid=job_id, prog=progress: update_job_status(
                            jid, "FAILED",
                            error=f"Agent reconnecté mais carte absente (transfert interrompu à {prog}%)",
                            progress=prog
                        )
                    )