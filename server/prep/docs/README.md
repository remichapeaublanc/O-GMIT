# Module Prep (Brique 2) - Documentation

**Version** : 1.0
**Date** : 8 decembre 2025

## Vue d'ensemble

Le Module Prep transforme les rushes bruts sauvegardes par la Brique 1 en un ensemble organise, indexe et pret pour le montage.

### Les 3 questions fondamentales

1. **Qu'est-ce qui est un rush ?** -> Filtrage intelligent (Rush Detector)
2. **Que contient ce rush ?** -> Extraction metadonnees (Metadata Extractor)
3. **Comment le rendre utilisable ?** -> Organisation + Proxies (Files Organizer + Proxy Factory)

---

## Structure des documents

| Document | Contenu |
|----------|---------|
| `01_ARCHITECTURE_GLOBALE.md` | Principes, flux de donnees, diagrammes |
| `02_RUSH_DETECTOR.md` | Module de classification des fichiers |
| `03_METADATA_EXTRACTOR.md` | Extraction FFprobe, sidecars, conflits |
| `04_FILES_ORGANIZER.md` | Symlinks, templates monteur |
| `05_PROXY_FACTORY.md` | Generation proxies HEVC, FFmpeg QSV |
| `06_DATABASE.md` | Schema SQLite media_index.db |
| `07_INTERFACE_DASHBOARD.md` | API endpoints, Dashboard React |
| `QUESTIONS_ARCHITECTURE.md` | Choix utilisateur (Q&A) |

---

## Points critiques

**Avant toute implementation, consulter** :

| Document | Contenu |
|----------|---------|
| `../specs/SPECS_PROXY_PREMIERE_PRO.md` | Contraintes proxies Premiere Pro |
| `../specs/SPECS_FFPROBE_METADATA.md` | Extraction metadonnees par fabricant |
| `../specs/SPECS_FILTRAGE_RUSHES.md` | Filtrage rushes vs fichiers parasites |

**Regles obligatoires proxies** :
- Audio : `-map 0:a -c:a copy` (JAMAIS `-c:a aac`)
- Conteneur : MOV (pas MP4) avec suffixe `_Proxy`
- Tag video : `-tag:v hvc1`

---

## Principe d'independance

**Chaque brique est autonome** :
- Brique 1 crash -> Brique 2 continue sur fichiers existants
- Brique 2 crash -> Brique 1 continue les sauvegardes
- Communication : evenementielle et asynchrone

---

## Architecture modulaire

```
BRIQUE 2 : RUSHES PREPARATION

  RUSH DETECTOR --> METADATA EXTRACTOR --> FILES ORGANIZER
       |                   |                     |
       +-------------------+---------------------+
                           |
                    MEDIA INDEX DB (SQLite)
                           |
                    PROXY FACTORY (FFmpeg QSV)
```

---

## Flux de donnees

1. Evenement `backup_completed` (depuis Brique 1)
2. Rush Detector : classification fichiers
3. Metadata Extractor : FFprobe + sidecars
4. Media Index DB : stockage SQLite
5. Files Organizer : symlinks monteur
6. Proxy Factory : generation HEVC 10-bit
7. Evenement `preparation_completed` (vers Brique 3)

---

## Statuts des taches

| Statut | Description |
|--------|-------------|
| `PENDING` | Tache creee, en attente |
| `SCANNING` | Scan des fichiers en cours |
| `EXTRACTING` | Extraction metadonnees |
| `ORGANIZING` | Creation symlinks |
| `PROXY_QUEUED` | Dans la queue proxy |
| `PROXY_RUNNING` | Generation proxy en cours |
| `COMPLETED` | Tout termine |
| `FAILED` | Erreur |

---

## Fichiers de donnees

| Fichier | Description |
|---------|-------------|
| `prep_index.db` | Base SQLite des taches et fichiers |
| `proxy_queue.json` | Queue des proxies a generer |

---

*Document genere le 2025-12-08*
