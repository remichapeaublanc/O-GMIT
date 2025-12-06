"""
O-GMIT Control Center - Brique 0
================================
Monitoring unifié de toutes les briques O-GMIT et santé du NAS.

Port: 8000
Version: 0.1.0

Fonctionnalités:
- Vue d'ensemble de toutes les briques
- Statut des containers Docker
- Métriques système (CPU, RAM, Stockage)
- Alertes et notifications
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import httpx
import asyncio
from datetime import datetime
from typing import Optional
import os

app = FastAPI(
    title="O-GMIT Control Center",
    description="Monitoring unifié des briques O-GMIT",
    version="0.1.0"
)

# CORS pour accès depuis navigateur
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration des briques - v12.0.0 Architecture Unifiée
# Les URLs dashboard/pwa sont relatives au NAS (accessibles depuis le navigateur client)
# Utiliser les variables d'environnement ou localhost comme fallback
NAS_HOST = os.getenv("NAS_HOST", "localhost")

BRIQUES = {
    "backup": {
        "name": "Backup",
        "description": "Ingest sécurisé des cartes mémoire",
        "api_url": os.getenv("BACKUP_API_URL", "http://ogmit-backup-api:9001"),
        "dashboard_url": os.getenv("BACKUP_DASH_URL", f"http://{NAS_HOST}:8501"),
        "pwa_url": os.getenv("BACKUP_PWA_URL", f"http://{NAS_HOST}:8010"),
        "icon": "💾",
        "port": 8501
    },
    "prep": {
        "name": "Preparation",
        "description": "Filtrage, organisation et génération de proxies",
        "api_url": os.getenv("PREP_API_URL", "http://ogmit-prep:9002"),
        "dashboard_url": os.getenv("PREP_DASH_URL", f"http://{NAS_HOST}:8502"),
        "icon": "🎬",
        "port": 8502
    },
    "notes": {
        "name": "Notes",
        "description": "Notes terrain et uploads invités (PWA Offline)",
        "api_url": os.getenv("NOTES_API_URL", "http://ogmit-notes:9003"),
        "pwa_url": os.getenv("NOTES_PWA_URL", f"http://{NAS_HOST}:8030"),
        "icon": "📝",
        "port": 8030
    },
    "edit": {
        "name": "Edit",
        "description": "Génération XML FCP7 pour Premiere Pro",
        "api_url": os.getenv("EDIT_API_URL", "http://ogmit-edit:9004"),
        "dashboard_url": os.getenv("EDIT_DASH_URL", f"http://{NAS_HOST}:8504"),
        "icon": "📦",
        "port": 8504
    }
}


async def check_brique_health(brique_id: str, brique_config: dict) -> dict:
    """Vérifie la santé d'une brique via son endpoint /health ou /api/health"""
    # Certaines briques ont dashboard_url, d'autres pwa_url
    ui_url = brique_config.get("dashboard_url") or brique_config.get("pwa_url", "")

    result = {
        "id": brique_id,
        "name": brique_config["name"],
        "description": brique_config["description"],
        "icon": brique_config["icon"],
        "ui_url": ui_url,
        "port": brique_config["port"],
        "status": "unknown",
        "details": None,
        "last_check": datetime.now().isoformat()
    }

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            # Essayer /api/health puis /health
            for endpoint in ["/api/health", "/health"]:
                try:
                    response = await client.get(f"{brique_config['api_url']}{endpoint}")
                    if response.status_code == 200:
                        result["status"] = "online"
                        result["details"] = response.json() if response.headers.get("content-type", "").startswith("application/json") else None
                        return result
                except:
                    continue

            result["status"] = "offline"
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


async def get_system_metrics() -> dict:
    """Récupère les métriques système du NAS"""
    import psutil

    # CPU
    cpu_percent = psutil.cpu_percent(interval=0.1)

    # Mémoire
    memory = psutil.virtual_memory()

    # Disques - chercher les volumes O-GMIT
    disks = []
    for partition in psutil.disk_partitions():
        try:
            usage = psutil.disk_usage(partition.mountpoint)
            disks.append({
                "mountpoint": partition.mountpoint,
                "device": partition.device,
                "total_gb": round(usage.total / (1024**3), 1),
                "used_gb": round(usage.used / (1024**3), 1),
                "free_gb": round(usage.free / (1024**3), 1),
                "percent": usage.percent
            })
        except:
            pass

    return {
        "cpu": {
            "percent": cpu_percent,
            "cores": psutil.cpu_count()
        },
        "memory": {
            "total_gb": round(memory.total / (1024**3), 1),
            "used_gb": round(memory.used / (1024**3), 1),
            "available_gb": round(memory.available / (1024**3), 1),
            "percent": memory.percent
        },
        "disks": disks,
        "timestamp": datetime.now().isoformat()
    }


# ============================================================
# ENDPOINTS API
# ============================================================

@app.get("/health")
async def health_check():
    """Healthcheck du Control Center"""
    return {"status": "healthy", "service": "control-center", "version": "0.1.0"}


@app.get("/api/briques")
async def get_all_briques():
    """Retourne le statut de toutes les briques"""
    tasks = [check_brique_health(brique_id, config) for brique_id, config in BRIQUES.items()]
    results = await asyncio.gather(*tasks)
    return {"briques": results, "timestamp": datetime.now().isoformat()}


@app.get("/api/briques/{brique_id}")
async def get_brique_status(brique_id: str):
    """Retourne le statut d'une brique spécifique"""
    if brique_id not in BRIQUES:
        raise HTTPException(status_code=404, detail=f"Brique '{brique_id}' non trouvée")

    return await check_brique_health(brique_id, BRIQUES[brique_id])


@app.get("/api/system")
async def get_system_status():
    """Retourne les métriques système du NAS"""
    return await get_system_metrics()


@app.get("/api/overview")
async def get_overview():
    """Vue d'ensemble complète : briques + système"""
    briques_task = asyncio.create_task(get_all_briques())
    system_task = asyncio.create_task(get_system_metrics())

    briques_result, system_result = await asyncio.gather(briques_task, system_task)

    # Compter les briques par statut
    status_counts = {"online": 0, "offline": 0, "error": 0, "unknown": 0}
    for brique in briques_result["briques"]:
        status_counts[brique["status"]] = status_counts.get(brique["status"], 0) + 1

    # Alertes
    alerts = []
    if system_result["cpu"]["percent"] > 80:
        alerts.append({"level": "warning", "message": f"CPU élevé: {system_result['cpu']['percent']}%"})
    if system_result["memory"]["percent"] > 85:
        alerts.append({"level": "warning", "message": f"Mémoire élevée: {system_result['memory']['percent']}%"})
    for disk in system_result["disks"]:
        if disk["percent"] > 90:
            alerts.append({"level": "critical", "message": f"Disque {disk['mountpoint']} plein: {disk['percent']}%"})
    if status_counts["offline"] > 0:
        alerts.append({"level": "error", "message": f"{status_counts['offline']} brique(s) hors ligne"})

    return {
        "briques": briques_result["briques"],
        "briques_summary": status_counts,
        "system": system_result,
        "alerts": alerts,
        "timestamp": datetime.now().isoformat()
    }


# ============================================================
# INTERFACE WEB INTÉGRÉE
# ============================================================

@app.get("/", response_class=HTMLResponse)
async def root():
    """Page d'accueil du Control Center"""
    return """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>O-GMIT Control Center</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            min-height: 100vh;
            color: #e8e8e8;
        }
        .container { max-width: 1400px; margin: 0 auto; padding: 20px; }

        /* Header */
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 20px 0;
            border-bottom: 1px solid #333;
            margin-bottom: 30px;
        }
        .header h1 { font-size: 1.8em; color: #fff; }
        .header h1 span { color: #4facfe; }
        .status-badge {
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 0.9em;
            font-weight: 500;
        }
        .status-healthy { background: #00c853; color: #fff; }
        .status-warning { background: #ffab00; color: #000; }
        .status-error { background: #ff1744; color: #fff; }

        /* System Metrics */
        .metrics-bar {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 30px;
        }
        .metric-card {
            background: rgba(255,255,255,0.05);
            border-radius: 12px;
            padding: 15px 20px;
            border: 1px solid rgba(255,255,255,0.1);
        }
        .metric-card h3 { font-size: 0.85em; color: #888; margin-bottom: 8px; }
        .metric-value { font-size: 1.8em; font-weight: 600; }
        .metric-bar {
            height: 6px;
            background: #333;
            border-radius: 3px;
            margin-top: 10px;
            overflow: hidden;
        }
        .metric-bar-fill {
            height: 100%;
            border-radius: 3px;
            transition: width 0.5s ease;
        }
        .fill-ok { background: linear-gradient(90deg, #00c853, #69f0ae); }
        .fill-warning { background: linear-gradient(90deg, #ffab00, #ffd600); }
        .fill-critical { background: linear-gradient(90deg, #ff1744, #ff5252); }

        /* Alerts */
        .alerts-container { margin-bottom: 30px; }
        .alert {
            padding: 12px 20px;
            border-radius: 8px;
            margin-bottom: 10px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .alert-warning { background: rgba(255, 171, 0, 0.2); border-left: 4px solid #ffab00; }
        .alert-error { background: rgba(255, 23, 68, 0.2); border-left: 4px solid #ff1744; }
        .alert-critical { background: rgba(255, 23, 68, 0.3); border-left: 4px solid #ff1744; }

        /* Briques Grid */
        .briques-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
        }
        .brique-card {
            background: rgba(255,255,255,0.05);
            border-radius: 16px;
            padding: 25px;
            border: 1px solid rgba(255,255,255,0.1);
            transition: transform 0.2s, box-shadow 0.2s;
            position: relative;
            overflow: hidden;
        }
        .brique-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 10px 30px rgba(0,0,0,0.3);
        }
        .brique-card.online { border-color: #00c853; }
        .brique-card.offline { border-color: #ff1744; opacity: 0.7; }

        .brique-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 15px;
        }
        .brique-icon { font-size: 2.5em; }
        .brique-status {
            width: 12px;
            height: 12px;
            border-radius: 50%;
            animation: pulse 2s infinite;
        }
        .brique-status.online { background: #00c853; }
        .brique-status.offline { background: #ff1744; animation: none; }
        .brique-status.unknown { background: #888; animation: none; }

        @keyframes pulse {
            0%, 100% { opacity: 1; transform: scale(1); }
            50% { opacity: 0.7; transform: scale(1.1); }
        }

        .brique-name { font-size: 1.3em; font-weight: 600; margin-bottom: 5px; }
        .brique-desc { color: #888; font-size: 0.9em; margin-bottom: 20px; }

        .brique-stats {
            display: flex;
            gap: 20px;
            margin-bottom: 20px;
            padding: 15px;
            background: rgba(0,0,0,0.2);
            border-radius: 8px;
        }
        .brique-stat { text-align: center; }
        .brique-stat-value { font-size: 1.5em; font-weight: 600; color: #4facfe; }
        .brique-stat-label { font-size: 0.75em; color: #888; }

        .brique-btn {
            display: block;
            width: 100%;
            padding: 12px;
            background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
            color: #000;
            text-decoration: none;
            text-align: center;
            border-radius: 8px;
            font-weight: 600;
            transition: opacity 0.2s;
        }
        .brique-btn:hover { opacity: 0.9; }
        .brique-btn.disabled {
            background: #444;
            color: #888;
            pointer-events: none;
        }

        /* Footer */
        .footer {
            text-align: center;
            padding: 30px 0;
            color: #666;
            font-size: 0.85em;
        }

        /* Loading */
        .loading {
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 200px;
        }
        .spinner {
            width: 40px;
            height: 40px;
            border: 3px solid #333;
            border-top-color: #4facfe;
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }
        @keyframes spin { to { transform: rotate(360deg); } }
    </style>
</head>
<body>
    <div class="container">
        <header class="header">
            <h1>O-GMIT <span>Control Center</span></h1>
            <div id="global-status" class="status-badge">Chargement...</div>
        </header>

        <section class="metrics-bar" id="metrics">
            <div class="loading"><div class="spinner"></div></div>
        </section>

        <section class="alerts-container" id="alerts"></section>

        <section class="briques-grid" id="briques">
            <div class="loading"><div class="spinner"></div></div>
        </section>

        <footer class="footer">
            O-GMIT Control Center v0.1.0 | Rafraîchissement automatique toutes les 10s
        </footer>
    </div>

    <script>
        async function fetchOverview() {
            try {
                const response = await fetch('/api/overview');
                const data = await response.json();
                updateUI(data);
            } catch (error) {
                console.error('Erreur:', error);
                document.getElementById('global-status').className = 'status-badge status-error';
                document.getElementById('global-status').textContent = 'Erreur connexion';
            }
        }

        function updateUI(data) {
            // Global status
            const statusEl = document.getElementById('global-status');
            const onlineCount = data.briques_summary.online || 0;
            const totalCount = data.briques.length;

            if (data.alerts.some(a => a.level === 'critical' || a.level === 'error')) {
                statusEl.className = 'status-badge status-error';
                statusEl.textContent = `⚠️ ${data.alerts.length} alerte(s)`;
            } else if (onlineCount === totalCount) {
                statusEl.className = 'status-badge status-healthy';
                statusEl.textContent = `✓ ${onlineCount}/${totalCount} briques en ligne`;
            } else {
                statusEl.className = 'status-badge status-warning';
                statusEl.textContent = `${onlineCount}/${totalCount} briques en ligne`;
            }

            // Metrics
            const metricsHtml = `
                <div class="metric-card">
                    <h3>CPU</h3>
                    <div class="metric-value">${data.system.cpu.percent}%</div>
                    <div class="metric-bar">
                        <div class="metric-bar-fill ${getBarClass(data.system.cpu.percent)}"
                             style="width: ${data.system.cpu.percent}%"></div>
                    </div>
                </div>
                <div class="metric-card">
                    <h3>MÉMOIRE</h3>
                    <div class="metric-value">${data.system.memory.percent}%</div>
                    <div class="metric-bar">
                        <div class="metric-bar-fill ${getBarClass(data.system.memory.percent)}"
                             style="width: ${data.system.memory.percent}%"></div>
                    </div>
                </div>
                ${data.system.disks.slice(0, 3).map(disk => `
                    <div class="metric-card">
                        <h3>STOCKAGE ${disk.mountpoint}</h3>
                        <div class="metric-value">${disk.percent}%</div>
                        <div class="metric-bar">
                            <div class="metric-bar-fill ${getBarClass(disk.percent)}"
                                 style="width: ${disk.percent}%"></div>
                        </div>
                    </div>
                `).join('')}
            `;
            document.getElementById('metrics').innerHTML = metricsHtml;

            // Alerts
            const alertsHtml = data.alerts.map(alert => `
                <div class="alert alert-${alert.level}">
                    ${alert.level === 'critical' ? '🔴' : alert.level === 'error' ? '🟠' : '🟡'}
                    ${alert.message}
                </div>
            `).join('');
            document.getElementById('alerts').innerHTML = alertsHtml;

            // Briques
            const briquesHtml = data.briques.map(brique => `
                <div class="brique-card ${brique.status}">
                    <div class="brique-header">
                        <span class="brique-icon">${brique.icon}</span>
                        <span class="brique-status ${brique.status}"></span>
                    </div>
                    <div class="brique-name">${brique.name}</div>
                    <div class="brique-desc">${brique.description}</div>
                    <div class="brique-stats">
                        <div class="brique-stat">
                            <div class="brique-stat-value">${brique.status === 'online' ? '✓' : '✗'}</div>
                            <div class="brique-stat-label">Statut</div>
                        </div>
                        <div class="brique-stat">
                            <div class="brique-stat-value">${brique.port}</div>
                            <div class="brique-stat-label">Port</div>
                        </div>
                    </div>
                    <a href="${brique.dashboard_url}" target="_blank"
                       class="brique-btn ${brique.status !== 'online' ? 'disabled' : ''}">
                        Ouvrir Dashboard →
                    </a>
                </div>
            `).join('');
            document.getElementById('briques').innerHTML = briquesHtml;
        }

        function getBarClass(percent) {
            if (percent >= 90) return 'fill-critical';
            if (percent >= 70) return 'fill-warning';
            return 'fill-ok';
        }

        // Initial fetch
        fetchOverview();

        // Auto-refresh every 10 seconds
        setInterval(fetchOverview, 10000);
    </script>
</body>
</html>
"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
