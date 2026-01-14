---
description: Diagnostic rapide d'une brique O-GMIT (logs, API, état)
argument-hint: [B0|B1|B2|B3|B4]
model: haiku
---

# Diagnostic Brique O-GMIT

Commande rapide pour vérifier l'état d'une brique.

---

## CONFIGURATION DES BRIQUES

| Brique | Container API | Container Dash | Port API | Port Dash |
|--------|---------------|----------------|----------|-----------|
| B0 Hub | ogmit-hub | - | 8090 | - |
| B1 Backup | ogmit-backup-api | ogmit-backup-dash | 9001 | 8501 |
| B2 Prep | ogmit-prep-api | ogmit-prep-dash | 9002 | 8502 |
| B3 Notes | ogmit-notes-api | ogmit-notes-dash | 9003 | 8503/8030 |
| B4 Edit | ogmit-edit-api | ogmit-edit-dash | 9004 | 8504 |

---

## WORKFLOW DE DIAGNOSTIC

### Étape 1 : Identifier la brique
Extraire du message : `$ARGUMENTS`
Si non spécifié ou invalide, demander clarification.

### Étape 2 : Exécuter les vérifications

**EN PARALLÈLE**, lancer ces commandes :

```bash
# 1. État des containers Docker
ssh unraid "docker ps | grep ogmit-<brique>"

# 2. Logs récents (50 dernières lignes)
ssh unraid "docker logs ogmit-<brique>-api --tail 50"

# 3. Health check API (WiFi = interface principale)
curl -s http://192.168.0.1:<PORT>/health | python3 -m json.tool

# 4. Espace disque (si pertinent)
ssh unraid "df -h /mnt/user/appdata/o-gmit"
```

### Étape 3 : Analyser et rapporter

---

## FORMAT DE SORTIE OBLIGATOIRE

```
DIAGNOSTIC [Bx] - [Nom de la brique]

État général : OK / WARNING / ERROR

Containers :
- [x] ogmit-<brique>-api : Running (Up 2 hours)
- [x] ogmit-<brique>-dash : Running (Up 2 hours)

API :
- [x] Health check : OK
- [x] Réponse : 200 OK
- [x] Temps de réponse : <100ms

Logs récents :
- Aucune erreur détectée
  OU
- ERREURS DÉTECTÉES :
  - [Ligne du log avec l'erreur]

Espace disque :
- /mnt/user/appdata/o-gmit : XX% utilisé (XXG libre)

Recommandations :
- [Action suggérée si problème]
- Aucune action requise (si tout OK)
```

---

## ACTIONS DE CORRECTION (SI NÉCESSAIRE)

**NE PAS exécuter sans demander l'accord de l'utilisateur.**

```bash
# Redémarrer un container
ssh unraid "docker restart ogmit-<brique>-api"

# Voir plus de logs
ssh unraid "docker logs ogmit-<brique>-api --tail 200"

# Rebuild si nécessaire (via Dockge recommandé: http://192.168.0.1:5001)
ssh unraid "docker build -t ogmit-<brique>-api:latest /mnt/user/appdata/o-gmit/<brique>/api"
ssh unraid "docker stop ogmit-<brique>-api && docker rm ogmit-<brique>-api"
# Puis recréer via Dockge ou docker run avec les bons paramètres
```

---

## DÉMARRAGE

**Brique à diagnostiquer :** $ARGUMENTS

1. Identifie la brique (B0/B1/B2/B3/B4)
2. Lance les vérifications en parallèle
3. Compile le rapport au format demandé
4. Propose des actions si problème détecté

**Note : Cette commande est en lecture seule. Aucune modification sans accord.**
