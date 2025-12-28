# Code Legacy B2 Prep - Archive v2.x

**Date d'archivage:** 2025-12-28
**Raison:** Code remplace par l'architecture v3

---

## Contenu

Ces fichiers sont les anciennes versions du code B2 Prep, conserves pour reference historique.

| Fichier | Description | Remplace par |
|---------|-------------|--------------|
| `main_v2_backup.py` | API principale v2 (~1800 lignes) | `main.py` + `api_v3.py` |
| `database.py` | Base de donnees monolithique | `db/__init__.py` + modules |
| `orchestrator.py` | Pipeline automatique v2 | `orchestrator_v3.py` |
| `brique1_sync.py` | Sync avec B1 v2 | `brique1_sync_v3.py` |
| `organizer.py` | Organisation fichiers v1 | `organizer_service.py` |
| `filter_rules.py` | Regles de filtrage | `file_categories.yaml` |

---

## Pourquoi archiver plutot que supprimer ?

1. **Reference historique** - Comprendre l'evolution de l'architecture
2. **Patterns utiles** - Certains patterns peuvent etre reutilises
3. **Debugging** - Comparer avec l'ancien comportement si bug

---

## NE PAS UTILISER

Ce code n'est plus maintenu et ne doit PAS etre importe dans le projet actuel.
L'architecture v3 (3 bases SQLite, multi-workers) remplace completement cette version.

---

*Archive creee le 2025-12-28 lors du nettoyage deep analysis*
