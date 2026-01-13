# AUDIT GLOBAL O-GMIT - Valeurs Hardcodees Post-Migration Unraid

**Date:** 2026-01-07
**Version:** v13.0.0
**Auteur:** Audit automatise Claude Code
**Statut:** COMPLET

---

## Resume Executif

Audit complet des 5 briques O-GMIT + configuration partagee pour identifier les valeurs hardcodees incompatibles avec l'architecture multi-interface Unraid.

### Scores par Brique

| Brique | Score | Problemes Critiques | Statut |
|--------|-------|---------------------|--------|
| B0 Hub | 7/10 | CORS hardcodees, IP 192.168.1.200 | A CORRIGER |
| B1 Backup | 6/10 | Tokens en clair, GUEST_TOKEN config.js | A CORRIGER |
| B2 Prep | 8/10 | CORS hardcodees (IP NAS) | A AMELIORER |
| B3 Notes | 8/10 | IPs frontend hardcodees | A AMELIORER |
| B4 Edit | 8.5/10 | IP CORS hardcodee | A AMELIORER |
| Shared Config | 8.7/10 | Incoherence network.yaml vs settings.yaml | A HARMONISER |

**Score Global: 7.7/10** - Bon mais corrections necessaires

---

## Problemes Critiques (P0)

### 1. Tokens en clair - B1 Backup

**Fichier:** `/Volumes/appdata/o-gmit/backup/api/src/tokens.yaml`

```yaml
# CRITIQUE: 20 tokens en clair!
tokens:
  - name: "Admin"
    token: demo_admin_xxx_xxx    # EN CLAIR - SECURITE!
```

**Impact:** Tokens visibles si acces aux fichiers
**Action:** Migrer vers `token_hash` (bcrypt)

### 2. GUEST_TOKEN hardcode - B1 Backup PWA

**Fichier:** `/Volumes/appdata/o-gmit/backup/pwa/js/config.js:25`

```javascript
const GUEST_TOKEN = 'demo_guest_xxxxxxxxxxxxxxxx';
```

**Impact:** Token visible dans sources navigateur (F12)
**Action:** Charger depuis `/api/config/guest-token`

### 3. Incoherence Configuration Reseau

**Fichiers:** `network.yaml` vs `settings.yaml`

| Parametre | network.yaml | settings.yaml |
|-----------|--------------|---------------|
| NAS IP | 192.168.1.200 | 192.168.0.1 |
| Hostname | nas-wwp | unraid-ogmit.local |

**Impact:** Confusion sur la configuration reelle
**Action:** Harmoniser vers nouvelle config Unraid (10.10.1.1, etc.)

---

## Problemes Hauts (P1)

### 4. CORS Hardcodees - Toutes Briques

| Brique | Fichier | IP Hardcodee |
|--------|---------|--------------|
| B0 Hub | main.py:49-55 | 192.168.1.200:8000 |
| B2 Prep | main.py:135-141 | 192.168.1.200:8502 |
| B3 Notes | - | Fallback OK |
| B4 Edit | config.py:271 | 192.168.1.200 |

**Action:** Externaliser vers `network.yaml`

### 5. IPs Frontend Hardcodees - B3 Notes

**Fichier:** `/Volumes/appdata/o-gmit/notes/pwa/js/sync.js:22-23`

```javascript
const SERVER_CONFIG = {
    defaultUrl: 'http://192.168.1.200:8030',
    fallbackUrl: 'http://192.168.1.1:8030',
};
```

**Action:** Utiliser detection dynamique ou config injectable

### 6. Vite Proxy Hardcode - B2/B3/B4

| Brique | Fichier | URL Hardcodee |
|--------|---------|---------------|
| B2 Prep | vite.config.ts:10 | http://192.168.1.200:9002 |
| B3 Notes | vite.config.ts:10 | http://192.168.1.200:9003 |
| B4 Edit | vite.config.ts:11 | http://ogmit-edit-api:9004 |

**Note:** B4 utilise DNS Docker (correct), B2/B3 utilisent IP hardcodee

---

## Problemes Moyens (P2)

### 7. installer_config.json - Agent

**Fichier:** `/Volumes/appdata/o-gmit/backup/agent/installer_config.json`

```json
{
  "nas_local_ip": "192.168.1.200",
  "nas_vpn_ip": "100.64.0.1"
}
```

**Note:** DEJA CORRIGE dans migration Unraid (10.10.1.1)
**Verification:** Confirmer que agent sur Mac local utilise la bonne config

### 8. CSP nginx - B1 Backup PWA

**Fichier:** `/Volumes/appdata/o-gmit/backup/pwa/nginx.conf`

**Interfaces presentes:**
- 10.10.1.1 (Thunderbolt 1)
- 10.10.2.1 (Thunderbolt 2)
- 192.168.0.1 (WiFi)
- 192.168.1.100 (Ethernet)

**Note:** DEJA CORRIGE - Toutes interfaces Unraid presentes

---

## Problemes Bas (P3)

### 9. Chemins Docker Standards

Tous les chemins `/app/*` sont acceptables:
- `/app/config/` - Montage config
- `/app/mnt_data/` - Montage donnees
- `/app/tokens.yaml` - Fichier tokens

### 10. Fallbacks Localhost

Les fallbacks `localhost` et `127.0.0.1` sont acceptes pour dev local.

---

## Configuration Recommandee

### network.yaml (Source de Verite Reseau)

```yaml
network:
  # IPs Unraid multi-interface
  thunderbolt_1: "10.10.1.1"
  thunderbolt_2: "10.10.2.1"
  wifi_plateau: "192.168.0.1"
  ethernet: "192.168.1.100"

  # Fallback pour applications
  nas_ip_fallback: "192.168.0.1"  # WiFi comme fallback universel

  # Hostname
  nas_hostname: "unraid-ogmit.local"

ports:
  hub: 8090
  backup:
    api: 9001
    dash: 8501
    pwa: 8010
  # ...
```

### settings.yaml (Configuration Metier)

```yaml
network:
  api_url_fallback: "http://192.168.0.1:9001"
  api_url_alias: "api-backup"  # Pour domaine public
```

---

## Plan de Remediation

### Phase 1 - Securite (Immediat)

| Action | Fichier | Effort | Priorite |
|--------|---------|--------|----------|
| Migrer tokens vers hash bcrypt | tokens.yaml | 2h | P0 |
| Charger GUEST_TOKEN depuis API | config.js | 1h | P0 |

### Phase 2 - Configuration (Court terme)

| Action | Fichier | Effort | Priorite |
|--------|---------|--------|----------|
| Harmoniser network.yaml | shared/config/ | 30min | P1 |
| Externaliser CORS B0 Hub | hub/main.py | 1h | P1 |
| Externaliser CORS B2 Prep | prep/main.py | 1h | P1 |

### Phase 3 - Frontend (Moyen terme)

| Action | Fichier | Effort | Priorite |
|--------|---------|--------|----------|
| Config injectable B3 Notes | notes/pwa/sync.js | 2h | P2 |
| Vite env vars B2/B3 | vite.config.ts | 30min | P2 |

---

## Interfaces Reseau Unraid

Pour reference, voici les interfaces configurees sur Unraid:

| Interface | IP | Subnet | Usage |
|-----------|-----|--------|-------|
| Thunderbolt 1 | 10.10.1.1 | 255.255.255.0 | Mac principal |
| Thunderbolt 2 | 10.10.2.1 | 255.255.255.0 | Mac secondaire |
| WiFi Hotspot | 192.168.0.1 | 255.255.255.0 | iPads, terrain |
| Ethernet | 192.168.1.100 | 255.255.255.0 | Internet |
| Tailscale | 100.64.0.1 | - | VPN distant |

**Recommandation:** Utiliser `192.168.0.1` comme fallback universel car accessible depuis le plus de clients.

---

## Fichiers Audites

### B0 Hub
- /Volumes/appdata/o-gmit/hub/src/main.py
- /Volumes/appdata/o-gmit/hub/src/network_config.py
- /Volumes/appdata/o-gmit/hub/src/auth.py

### B1 Backup
- /Volumes/appdata/o-gmit/backup/api/src/main.py
- /Volumes/appdata/o-gmit/backup/api/src/tokens.yaml
- /Volumes/appdata/o-gmit/backup/pwa/nginx.conf
- /Volumes/appdata/o-gmit/backup/pwa/js/config.js
- /Volumes/appdata/o-gmit/backup/agent/installer_config.json

### B2 Prep
- /Volumes/appdata/o-gmit/prep/api/src/main.py
- /Volumes/appdata/o-gmit/prep/api/src/config.py
- /Volumes/appdata/o-gmit/prep/dash/vite.config.ts

### B3 Notes
- /Volumes/appdata/o-gmit/notes/api/src/main.py
- /Volumes/appdata/o-gmit/notes/pwa/js/sync.js
- /Volumes/appdata/o-gmit/notes/dash/vite.config.ts
- /Volumes/appdata/o-gmit/notes/pwa/nginx.conf

### B4 Edit
- /Volumes/appdata/o-gmit/edit/api/src/main.py
- /Volumes/appdata/o-gmit/edit/api/src/config.py
- /Volumes/appdata/o-gmit/edit/dash/vite.config.ts

### Shared Config
- /Volumes/appdata/o-gmit/shared/config/network.yaml
- /Volumes/appdata/o-gmit/shared/config/settings.yaml
- /Volumes/appdata/o-gmit/shared/config/constants.yaml

---

## Conclusion

L'audit revele que **l'architecture O-GMIT est globalement bien configuree** avec une centralisation effective dans `shared/config/`. Les problemes principaux sont:

1. **Securite tokens** - A corriger en priorite
2. **CORS hardcodees** - A externaliser vers network.yaml
3. **Configuration incoherente** - A harmoniser pour Unraid

Apres correction de ces points, le score global passera de 7.7/10 a environ 9/10.

---

**Document genere:** 2026-01-07
**Prochaine revision:** Apres corrections P0/P1
