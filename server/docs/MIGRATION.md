# Guide de Migration O-GMIT

**Version:** v12.0.0
**Dernière mise à jour:** 2025-12-06

---

## Vue d'ensemble

Ce guide explique comment migrer O-GMIT d'un NAS à un autre (ex: NAS de test → NAS de production).

La configuration est centralisée dans **3 fichiers** principaux :

| Fichier | Composant | Rôle |
|---------|-----------|------|
| `server/.env` | Serveur Docker | Variables réseau, ports, Synology API |
| `server/shared/config/settings.yaml` | API Backend | URLs publiques, CORS, config métier |
| `agent/installer_config.json` | Agent macOS | Config réseau pour l'installateur |

---

## Étape 1 : Préparer le nouveau NAS

### 1.1 Créer les dossiers

```bash
# Se connecter au nouveau NAS
ssh user@nouveau-nas

# Créer la structure
mkdir -p /volume1/O-GMIT_Server/{hub,backup,prep,notes,edit,shared/{config,data}}
mkdir -p /volume1/O-GMIT_Data
```

### 1.2 Copier les fichiers

```bash
# Depuis votre Mac local
rsync -avz --progress /Volumes/O-GMIT_Server/ user@nouveau-nas:/volume1/O-GMIT_Server/
```

---

## Étape 2 : Modifier les fichiers de configuration

### 2.1 `server/.env` (Configuration Docker)

```bash
# Éditer le fichier
nano /volume1/O-GMIT_Server/.env
```

Variables à modifier :

```env
# RÉSEAU - Configuration NAS
NAS_LOCAL_IP=<NOUVELLE_IP>           # Ex: 192.168.1.100
NAS_VPN_NAME=<NOUVEAU_NOM_TAILSCALE> # Ex: nas-prod
NAS_DATA_VOLUME=/volume1/O-GMIT_Data # Vérifier le chemin

# SYNOLOGY DSM API
SYNOLOGY_HOST=<NOUVELLE_IP>
SYNOLOGY_PORT=<PORT_DSM>             # Généralement 5001 ou personnalisé
SYNOLOGY_USER=<UTILISATEUR>
SYNOLOGY_PASS=<MOT_DE_PASSE>
```

### 2.2 `server/shared/config/settings.yaml` (URLs et CORS)

```bash
nano /volume1/O-GMIT_Server/shared/config/settings.yaml
```

Variables à modifier :

```yaml
network:
  nas_local_ip: "<NOUVELLE_IP>"
  nas_local_name: "<NOUVEAU_NOM>.local"
  nas_vpn_name: "<NOUVEAU_NOM_TAILSCALE>"
  api_port: 9001

urls:
  api: "https://<NOUVEAU_DOMAINE_API>"
  pwa: "https://<NOUVEAU_DOMAINE_PWA>"
  dashboard: "https://<NOUVEAU_DOMAINE_DASHBOARD>"

project:
  name: "<NOM_PROJET>"
  location: "<LIEU>"
```

### 2.3 `agent/installer_config.json` (Agent macOS)

```bash
nano /volume1/O-GMIT_Server/backup/agent/installer_config.json
```

Contenu complet :

```json
{
  "nas_local_name": "<NOUVEAU_NOM>.local",
  "nas_local_ip": "<NOUVELLE_IP>",
  "nas_vpn_name": "<NOUVEAU_NOM_TAILSCALE>",
  "nas_vpn_ip": "<NOUVELLE_IP_TAILSCALE>",
  "api_port": "9001",
  "smb_path": "/Volumes/O-GMIT_Data",
  "smb_share_name": "O-GMIT_Data",
  "nas_data_path": "/volume1/O-GMIT_Data"
}
```

---

## Étape 3 : Configurer Tailscale (si utilisé)

1. Installer Tailscale sur le nouveau NAS
2. Se connecter : `tailscale up`
3. Noter la nouvelle IP Tailscale (ex: `100.x.x.x`)
4. Optionnel : Configurer un nom DNS (ex: `nas-prod`)

---

## Étape 4 : Configurer le reverse proxy (si utilisé)

Si vous utilisez Cloudflare Tunnel ou nginx pour les domaines publics :

### Cloudflare Tunnel

```yaml
# cloudflared config
ingress:
  - hostname: api-ingest.example.com
    service: http://localhost:9001
  - hostname: dashboard.example.com
    service: http://localhost:8501
  - hostname: ingest.example.com
    service: http://localhost:8010
```

### nginx

```nginx
# Backup API
server {
    listen 443 ssl;
    server_name api-ingest.example.com;
    location / {
        proxy_pass http://localhost:9001;
    }
}

# Dashboard
server {
    listen 443 ssl;
    server_name dashboard.example.com;
    location / {
        proxy_pass http://localhost:8501;
    }
}
```

---

## Étape 5 : Relancer les services

```bash
# Se connecter au nouveau NAS
ssh user@nouveau-nas

# Aller dans le dossier
cd /volume1/O-GMIT_Server

# Arrêter les anciens containers (si déjà lancés)
docker-compose down

# Reconstruire et relancer
docker-compose up -d --build

# Vérifier le statut
docker ps
```

---

## Étape 6 : Tester

### 6.1 Test API

```bash
curl http://<NOUVELLE_IP>:9001/api/health
# Attendu: {"status":"ok",...}
```

### 6.2 Test Dashboard

Ouvrir dans un navigateur : `http://<NOUVELLE_IP>:8501`

### 6.3 Test PWA

Ouvrir dans un navigateur : `http://<NOUVELLE_IP>:8010`

### 6.4 Test Agent macOS

1. Mettre à jour `installer_config.json` dans le dossier de l'agent
2. Modifier `.env` de l'agent :
   ```
   API_BASE_URL=http://<NOUVELLE_IP>:9001
   ```
3. Relancer l'agent

---

## Étape 7 : Mise à jour des agents existants

Pour chaque Mac avec un agent installé :

1. Modifier le fichier `.env` :
   ```bash
   cd ~/Documents/O-GMIT  # ou le dossier d'installation
   nano .env
   ```

2. Mettre à jour `API_BASE_URL` :
   ```
   API_BASE_URL=http://<NOUVELLE_IP>:9001
   ```

3. Relancer l'agent

---

## Checklist de migration

- [ ] Nouveau NAS préparé (dossiers créés)
- [ ] Fichiers copiés sur le nouveau NAS
- [ ] `server/.env` mis à jour
- [ ] `server/shared/config/settings.yaml` mis à jour
- [ ] `agent/installer_config.json` mis à jour
- [ ] Tailscale configuré (si utilisé)
- [ ] Reverse proxy configuré (si utilisé)
- [ ] Docker containers relancés
- [ ] API testée (`/api/health`)
- [ ] Dashboard accessible
- [ ] PWA accessible
- [ ] Agent macOS testé
- [ ] Anciens agents mis à jour

---

## Rollback

En cas de problème, pour revenir à l'ancien NAS :

1. Arrêter les services sur le nouveau NAS :
   ```bash
   docker-compose down
   ```

2. Remettre les paramètres DNS/Tailscale vers l'ancien NAS

3. Vérifier que l'ancien NAS fonctionne

---

## Support

En cas de problème, vérifier :

1. **Logs Docker** :
   ```bash
   docker logs ogmit-backup-api --tail 100
   ```

2. **Connectivité réseau** :
   ```bash
   ping <NOUVELLE_IP>
   curl http://<NOUVELLE_IP>:9001/api/health
   ```

3. **Montage SMB** (sur Mac) :
   ```bash
   ls /Volumes/O-GMIT_Data
   ```
