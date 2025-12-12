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
| B0 Hub | ogmit-hub | - | 8000 | - |
| B1 Backup | ogmit-backup-api | ogmit-backup-dash | 9001 | 8501 |
| B2 Prep | ogmit-prep-api | ogmit-prep-dash | 9002 | 8502 |
| B3 Notes | ogmit-notes-api | ogmit-notes-pwa | 9003 | 8030 |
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
ssh nas-ogmit "sudo /usr/local/bin/docker ps | grep ogmit-<brique>"

# 2. Logs récents (50 dernières lignes)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-<brique>-api --tail 50"

# 3. Health check API
curl -s http://192.168.1.200:<PORT>/health | python3 -m json.tool

# 4. Espace disque (si pertinent)
ssh nas-ogmit "df -h /volume1/O-GMIT_Server"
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
- /volume1/O-GMIT_Server : XX% utilisé (XXG libre)

Recommandations :
- [Action suggérée si problème]
- Aucune action requise (si tout OK)
```

---

## ACTIONS DE CORRECTION (SI NÉCESSAIRE)

**NE PAS exécuter sans demander l'accord de l'utilisateur.**

```bash
# Redémarrer un container
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-<brique>-api"

# Voir plus de logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-<brique>-api --tail 200"

# Rebuild si nécessaire
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build <service>"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d <service>"
```

---

## DÉMARRAGE

**Brique à diagnostiquer :** $ARGUMENTS

1. Identifie la brique (B0/B1/B2/B3/B4)
2. Lance les vérifications en parallèle
3. Compile le rapport au format demandé
4. Propose des actions si problème détecté

**Note : Cette commande est en lecture seule. Aucune modification sans accord.**
