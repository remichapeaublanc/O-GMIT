# O-GMIT - Configuration Reseau Multi-Interface

**Version:** v13.0.0
**Serveur:** Unraid Orico CF56 Pro
**Date:** 2026-01-07

---

## Vue d'ensemble

Le serveur Unraid dispose de **4 interfaces reseau** permettant differents usages selon le contexte de production.

```
                                    UNRAID
                              ┌─────────────────┐
                              │  Orico CF56 Pro │
                              │                 │
      Mac Principal ────TB1───│  10.10.1.1      │
                              │                 │
      Mac Secondaire ───TB2───│  10.10.2.1      │
                              │                 │
      iPads/PWA ────────WiFi──│  192.168.0.1    │───(Hotspot)
                              │                 │
      Internet ─────────ETH───│  192.168.1.100  │───(Box/Routeur)
                              └─────────────────┘
```

---

## Interfaces Reseau

### Thunderbolt 1 (Mac Principal)

| Propriete | Valeur |
|-----------|--------|
| IP | `10.10.1.1` |
| Subnet | `255.255.255.0` |
| Gateway | - |
| Performance | ~200 Mo/s |
| Usage | Agent macOS, transferts haute vitesse |

**Configuration Mac:**
```
Interface: Thunderbolt Bridge
IP Mac: 10.10.1.2 (automatique ou manuel)
```

### Thunderbolt 2 (Mac Secondaire)

| Propriete | Valeur |
|-----------|--------|
| IP | `10.10.2.1` |
| Subnet | `255.255.255.0` |
| Gateway | - |
| Performance | ~200 Mo/s |
| Usage | Second poste de travail |

### WiFi (Hotspot Plateau)

| Propriete | Valeur |
|-----------|--------|
| IP | `192.168.0.1` |
| Subnet | `255.255.255.0` |
| SSID | O-GMIT-Plateau |
| Performance | ~20-50 Mo/s |
| Usage | iPads, PWA terrain, clients mobiles |

**Clients connectes:**
- iPads avec PWA Notes (B3)
- iPads avec PWA Upload (B1)
- Smartphones pour monitoring

### Ethernet (Internet)

| Propriete | Valeur |
|-----------|--------|
| IP | `192.168.1.100` |
| Subnet | `255.255.255.0` |
| Gateway | `192.168.1.1` |
| Performance | ~100 Mo/s |
| Usage | Acces internet, reverse proxy, VPN |

**Services exposes:**
- Cloudflare Tunnel (domaines publics)
- Tailscale VPN

---

## Ports par Service

Tous les services sont accessibles sur toutes les interfaces.

| Service | Port | URL Exemple (TB1) |
|---------|------|-------------------|
| Dockge | 5001 | http://10.10.1.1:5001 |
| B0 Hub | 8090 | http://10.10.1.1:8090 |
| B1 API | 9001 | http://10.10.1.1:9001 |
| B1 Dashboard | 8501 | http://10.10.1.1:8501 |
| B1 PWA | 8010 | http://10.10.1.1:8010 |
| B2 API | 9002 | http://10.10.1.1:9002 |
| B2 Dashboard | 8502 | http://10.10.1.1:8502 |
| B3 API | 9003 | http://10.10.1.1:9003 |
| B3 PWA | 8030 | http://10.10.1.1:8030 |
| B3 Dashboard | 8503 | http://10.10.1.1:8503 |
| B4 API | 9004 | http://10.10.1.1:9004 |
| B4 Dashboard | 8504 | http://10.10.1.1:8504 |

---

## Configuration CSP (Content Security Policy)

### Principe

Les PWA utilisent CSP pour securiser les connexions. **TOUTES les interfaces doivent etre autorisees** pour que l'application fonctionne quelle que soit la connexion de l'utilisateur.

### Template CSP pour nginx.conf

```nginx
# Variables de domaine
set $csp_public_domain "example.com";

# Construction du CSP
set $csp_policy "default-src 'self'; ";
set $csp_policy "${csp_policy}script-src 'self' 'unsafe-inline'; ";
set $csp_policy "${csp_policy}style-src 'self' 'unsafe-inline'; ";

# CRITIQUE: Toutes les interfaces reseau
set $csp_policy "${csp_policy}connect-src 'self' ";

# Thunderbolt 1 (Mac principal)
set $csp_policy "${csp_policy}http://10.10.1.1:* ";
set $csp_policy "${csp_policy}ws://10.10.1.1:* ";
set $csp_policy "${csp_policy}wss://10.10.1.1:* ";

# Thunderbolt 2 (Mac secondaire)
set $csp_policy "${csp_policy}http://10.10.2.1:* ";
set $csp_policy "${csp_policy}ws://10.10.2.1:* ";

# WiFi Plateau
set $csp_policy "${csp_policy}http://192.168.0.1:* ";
set $csp_policy "${csp_policy}ws://192.168.0.1:* ";
set $csp_policy "${csp_policy}wss://192.168.0.1:* ";

# Ethernet
set $csp_policy "${csp_policy}http://192.168.1.100:* ";
set $csp_policy "${csp_policy}ws://192.168.1.100:* ";

# Domaines publics (Cloudflare)
set $csp_policy "${csp_policy}https://api-backup.${csp_public_domain} ";
set $csp_policy "${csp_policy}https://api-notes.${csp_public_domain} ";
set $csp_policy "${csp_policy}https://*.${csp_public_domain} ";
set $csp_policy "${csp_policy}wss://*.${csp_public_domain}; ";

# Images et fonts
set $csp_policy "${csp_policy}img-src 'self' data: blob:; ";
set $csp_policy "${csp_policy}font-src 'self' data:; ";

# Application du header
add_header Content-Security-Policy $csp_policy always;
```

### Erreurs frequentes

| Erreur | Cause | Solution |
|--------|-------|----------|
| `Refused to connect` | IP manquante dans CSP | Ajouter l'IP dans connect-src |
| `blocked by CSP` | Protocole manquant | Ajouter http:// ET ws:// pour l'IP |
| API publique bloquee | Mauvais alias | Verifier api-backup vs api-ingest |

---

## Configuration settings.yaml

### Source de verite pour URLs

```yaml
# /Volumes/appdata/o-gmit/shared/config/settings.yaml

network:
  # Fallback utilise quand aucune URL n'est detectee
  # WiFi est le meilleur choix car accessible depuis terrain
  api_url_fallback: "http://192.168.0.1:9001"

  # Alias pour construire l'URL publique
  # Utilise par: https://<alias>.example.com
  api_url_alias: "api-backup"
```

### Logique de selection d'URL (PWA)

```javascript
// Ordre de priorite:
// 1. URL detectee depuis window.location (meme origine)
// 2. URL publique si domaine *.example.com
// 3. Fallback depuis settings.yaml

function getApiBaseUrl() {
    const origin = window.location.origin;

    // Si acces via domaine public
    if (origin.includes('example.com')) {
        return `https://api-backup.example.com`;
    }

    // Si acces via IP locale
    const host = window.location.hostname;
    const port = 9001; // Port API
    return `http://${host}:${port}`;
}
```

---

## Montages SMB

### Partages disponibles

| Share | Chemin Unraid | Usage |
|-------|---------------|-------|
| appdata | /mnt/system/appdata | Code serveur (o-gmit/) |
| DATA | /mnt/user/DATA | Donnees rushes |

### Montage depuis Mac

```bash
# Via Thunderbolt (recommande pour travail)
open smb://10.10.1.1/appdata
open smb://10.10.1.1/DATA

# Via WiFi (depuis terrain)
open smb://192.168.0.1/DATA

# Via Ethernet
open smb://192.168.1.100/DATA

# Credentials
# User: ogmit
# Pass: ogmitagent
```

### Points de montage

| Share | Mount Point Mac |
|-------|-----------------|
| appdata | /Volumes/appdata/ |
| DATA | /Volumes/DATA/ |

---

## Tailscale VPN (Acces Distant)

### Configuration

| Propriete | Valeur |
|-----------|--------|
| IP Tailscale | `100.64.0.1` |
| Hostname | `unraid-ogmit` |

### Usage

```bash
# SSH via Tailscale
ssh root@100.64.0.1

# API via Tailscale
curl http://100.64.0.1:9001/api/health

# SMB via Tailscale
open smb://100.64.0.1/DATA
```

### Configuration Agent (mode distant)

```bash
# agent/.env
API_BASE_URL=http://100.64.0.1:9001
```

---

## Diagnostic Reseau

### Verification connectivite

```bash
# Test Thunderbolt
ping 10.10.1.1
curl -s http://10.10.1.1:9001/api/health

# Test WiFi
ping 192.168.0.1
curl -s http://192.168.0.1:9001/api/health

# Test Ethernet
ping 192.168.1.100
curl -s http://192.168.1.100:9001/api/health

# Test VPN
ping 100.64.0.1
curl -s http://100.64.0.1:9001/api/health
```

### Verification services Docker

```bash
# Via SSH
ssh nas-ogmit "docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'"

# Via Dockge
open http://10.10.1.1:5001
```

### Logs en cas de probleme

```bash
# API B1
ssh nas-ogmit "docker logs b1-backup-api --tail 50"

# PWA B1 (nginx)
ssh nas-ogmit "docker logs b1-backup-pwa --tail 50"
```

---

## Troubleshooting

### "Connection refused" sur une IP

1. Verifier que l'interface est active sur Unraid
2. Verifier que le container est lance
3. Verifier le port dans docker-compose.yml

### "API Error" dans PWA

1. Ouvrir DevTools (F12) > Network
2. Verifier l'URL appelee
3. Verifier CSP dans Response Headers
4. Si CSP bloque: ajouter l'IP dans nginx.conf

### SMB ne monte pas

1. Verifier credentials (ogmit/ogmitagent)
2. Verifier que le share existe sur Unraid
3. Essayer une autre interface reseau

### Agent macOS ne se connecte pas

1. Verifier API_BASE_URL dans .env
2. Verifier que l'IP correspond a l'interface utilisee
3. Test: `curl http://<IP>:9001/api/health`

---

## Bonnes Pratiques

1. **Jamais d'IP hardcodee dans le code**
   - Utiliser settings.yaml pour les fallbacks
   - Construire les URLs dynamiquement

2. **CSP doit inclure TOUTES les interfaces**
   - Meme si certaines ne sont pas utilisees actuellement
   - Facilite les tests et le debugging

3. **WiFi (192.168.0.1) comme fallback**
   - Plus universel que Thunderbolt
   - Accessible depuis iPads

4. **Tester sur toutes les interfaces**
   - Avant deploiement en production
   - Apres modification de configuration

---

**Document cree:** 2026-01-07
**Auteur:** Migration automatisee avec Claude Code
