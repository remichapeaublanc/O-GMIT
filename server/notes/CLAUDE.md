# B3 NOTES - Contexte Claude Code

**Version brique:** v0.1.0
**Version globale:** v12.5.0
**Statut:** PROTOTYPE
**Date:** 2025-12-09

---

## IDENTITÉ

**Brique 3 - Notes** : PWA offline-first pour la prise de notes terrain par les cadreurs.

### Containers Docker

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-notes-api` | 9003 | Backend FastAPI |
| `ogmit-notes-pwa` | 8030 | PWA Offline-First |

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B3 NOTES - OÙ ÉDITER LES FICHIERS                       │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/O-GMIT_Server/notes/                          │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/notes/           │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/O-GMIT_Server/notes/                      │
│  2. Tester : docker restart ogmit-notes-api                             │
│  3. Sync vers Mac : rsync NAS → Mac local                               │
│  4. Git push depuis Mac local                                           │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que cette brique PEUT modifier

```
/Volumes/O-GMIT_Server/notes/
├── api/src/                    # ✅ Backend FastAPI
├── pwa/                        # ✅ PWA HTML/JS/CSS
└── Dockerfile                  # ✅ Build container
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/O-GMIT_Server/backup/         # Brique 1
❌ /Volumes/O-GMIT_Server/prep/           # Brique 2
❌ /Volumes/O-GMIT_Server/edit/           # Brique 4
❌ /Volumes/O-GMIT_Server/hub/            # Brique 0
❌ /Volumes/O-GMIT_Server/shared/         # Config partagée
```

---

## ARCHITECTURE INTERNE

### Structure API (`notes/api/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI (15691 lignes)
├── data/                       # Données runtime
└── mnt_data/                   # Point de montage NAS
```

### Structure PWA (`notes/pwa/`)

```
pwa/
├── index.html                  # Point d'entrée (6852 lignes)
├── manifest.json               # Manifest PWA
├── sw.js                       # Service Worker (offline)
├── nginx.conf                  # Config serveur
├── js/                         # JavaScript
├── css/                        # Styles
└── assets/                     # Images, icônes
```

---

## FONCTIONNALITÉS PRÉVUES

### 1. Prise de notes terrain

Interface simple utilisable :
- Avec des gants
- En plein soleil
- Sans connexion réseau

### 2. Offline-First

- Service Worker pour fonctionnement hors-ligne
- Stockage local (IndexedDB)
- Sync automatique quand réseau disponible

### 3. Matching note → fichier

Lier une note à un rush vidéo via :
- Timecode
- Numéro de clip
- Heure approximative
- IA (futur)

### 4. Multi-cadreurs

Identifier les plans filmés par plusieurs cadreurs (même scène, angles différents).

---

## CAS D'USAGE TYPE

> "J'ai filmé une moto qui doublait une autre moto, devant un magnifique coucher de soleil aujourd'hui vers 19h30 et il y avait aussi Sandro qui a filmé cette scène sous un autre angle"

La note doit :
1. S'enregistrer même sans réseau
2. Se synchroniser quand réseau disponible
3. Être liée aux fichiers vidéo correspondants (REMI + SANDRO)
4. Être accessible dans B4 Edit pour le monteur

---

## COMMUNICATION AVEC AUTRES BRIQUES

### Ce que B3 fournit

| Ressource | Consommateur | Description |
|-----------|--------------|-------------|
| `notes.db` | B4 Edit | Notes pour le monteur |

### Ce que B3 consomme

| Ressource | Source | Description |
|-----------|--------|-------------|
| Liste opérateurs | shared/config/operators.json | Pour sélection cadreur |

---

## COMMANDES DE DEBUG

```bash
# Logs API Notes
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-notes-api --tail 100"

# Logs PWA (Nginx)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-notes-pwa --tail 100"

# Redémarrer
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-notes-api ogmit-notes-pwa"

# Test API
curl -s http://192.168.1.200:9003/api/health | python3 -m json.tool

# Accès PWA
open http://192.168.1.200:8030
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-06 | v0.1.0 | Structure initiale, prototype |

---

## TODO DÉVELOPPEMENT

- [ ] Modèle de données notes
- [ ] Service Worker complet
- [ ] IndexedDB pour offline
- [ ] Sync bidirectionnel
- [ ] Matching note → fichier
- [ ] Interface terrain optimisée

---

## CONTACT

Pour les questions spécifiques à B3 Notes :
- Ce fichier pour le contexte
- `/Volumes/O-GMIT_Server/CLAUDE.md` pour les règles globales
