# Module Prep (Brique 2) - Documentation

**Version:** 3.3.0
**Date:** 31 décembre 2025
**Statut:** Production (robuste)

## Vue d'ensemble

Le Module Prep transforme les rushes bruts sauvegardés par la Brique 1 en un ensemble organisé, indexé et prêt pour le montage.

### Architecture v3

- **3 bases de données SQLite** : `prep_tasks.db`, `prep_queues.db`, `prep_files.db`
- **Multi-workers** : 1 à 3 workers proxy en parallèle
- **Pipeline 3 modes** : MANUAL, SEMI_AUTO (défaut), FULL_AUTO
- **Authentification** : Tokens partagés avec B1

---

## Structure des documents

### Documents actifs

| Document | Description | Statut |
|----------|-------------|--------|
| `../CLAUDE.md` | **Contexte principal Claude Code** | ✅ À jour |
| `AUDIT_B2_FINAL_2025-12-15.md` | Audit de référence (décembre) | ✅ Historique |
| `audits/AUDIT_B2_CORRECTIONS_2025-12-31.md` | **Corrections robustesse v3.3.0** | ✅ Actuel |
| `SPEC_WORKERS_ARCHITECTURE_v1.md` | Architecture multi-workers | ✅ Production v1.1.0 |
| `TODO_FUTURES_AMELIORATIONS.md` | Améliorations futures | ✅ Actuel |

### Spécifications techniques

| Document | Description | Statut |
|----------|-------------|--------|
| `SPECS_PROXY_PREMIERE_PRO.md` | Contraintes proxies Premiere Pro | ✅ Valide |
| `SPECS_FFPROBE_METADATA.md` | Extraction métadonnées par fabricant | ✅ Valide |
| `SPECS_FILTRAGE_RUSHES.md` | Filtrage rushes vs fichiers parasites | ✅ Valide |
| `SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md` | Filtrage exhaustif multicam | ✅ Valide |
| `FFMPEG_QSV_BONNES_PRATIQUES.md` | Guide FFmpeg QSV | ✅ Valide |
| `OPTIMISATION_DES_PROXIES_POUR_NAS.md` | Optimisation NAS | ✅ Valide |

### Modules (architecture conceptuelle)

| Document | Description | Statut |
|----------|-------------|--------|
| `01_ARCHITECTURE_GLOBALE.md` | Architecture conceptuelle | ⚠️ v1 (à réviser) |
| `02_RUSH_DETECTOR.md` | Classification fichiers | ✅ Implémenté |
| `03_METADATA_EXTRACTOR.md` | Extraction FFprobe | ✅ Implémenté |
| `04_FILES_ORGANIZER.md` | Symlinks monteur | ❌ Non implémenté |
| `05_PROXY_FACTORY.md` | Génération proxies | ✅ Implémenté |
| `06_DATABASE.md` | Schéma base de données | ⚠️ v1 (obsolète) |
| `07_INTERFACE_DEPLOIEMENT.md` | API et Dashboard | ⚠️ v2 (obsolète) |

### Archives

Les anciens audits et documents de migration sont dans `archives/`.

---

## Flux de données (v3)

```
1. Sync B1 → Tâches créées (READY)
2. Scan → Classification + FFprobe (SCANNING → SCANNED)
3. Queue → Files d'attente (QUEUED)
4. Workers → Génération proxies (PROXYING)
5. Terminé → (DONE)
```

---

## Statuts des tâches (v3)

| Statut | Description |
|--------|-------------|
| `READY` | Prête pour scan |
| `SCANNING` | Scan en cours |
| `SCANNED` | Scan terminé |
| `QUEUED` | En queue proxy |
| `PROXYING` | Génération en cours |
| `DONE` | Terminé |
| `ERROR` | Erreur |

---

## Règles obligatoires proxies

- **Audio** : `-map 0:a -c:a copy` (JAMAIS `-c:a aac`)
- **Conteneur** : MOV (pas MP4) avec suffixe `_Proxy`
- **Tag vidéo** : `-tag:v hvc1`

---

*Document mis à jour le 31 décembre 2025*
