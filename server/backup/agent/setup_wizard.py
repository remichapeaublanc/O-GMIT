import os
import sys
import socket
import uuid
import subprocess
import time
import requests
import json

# --- CHARGEMENT CONFIGURATION ---
CONFIG_FILE = "installer_config.json"
# v12.0.0: La configuration réseau est centralisée dans installer_config.json
# Ce fichier est la SOURCE DE VÉRITÉ pour l'agent lors de l'installation.
# NOTE MIGRATION: Mettre à jour installer_config.json lors d'un changement de NAS
DEFAULTS = {
    # Fallbacks volontairement inutilisables pour forcer
    # la configuration correcte via installer_config.json
    "nas_local_name": "localhost",
    "nas_local_ip": "localhost",
    "nas_vpn_name": "localhost",
    "nas_vpn_ip": "localhost",
    "api_port": "9001",
    # Chemin SMB placeholder - DOIT être configuré dans installer_config.json
    "smb_path": "/Volumes/CONFIGURE_VOLUME_NAS"
}


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                return {**DEFAULTS, **json.load(f)}
        except:
            pass
    return DEFAULTS


CONF = load_config()

# Couleurs ANSI
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"
BOLD = "\033[1m"


def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')


def ask_yes_no(question, default="o"):
    suffix = " [O/n]" if default.lower() == "o" else " [o/N]"
    val = input(f"{question}{suffix} : ").strip().lower()
    if val == "": return default.lower() == "o"
    return val == "o" or val == "y" or val == "oui"


def ask_input(prompt, default=None):
    d_text = f" [{default}]" if default else ""
    val = input(f"{prompt}{d_text}: ").strip()
    return val if val else default


def check_server_connection(host):
    url = f"http://{host}:{CONF['api_port']}"
    print(f"   ☕ Test connexion : {url}...")
    try:
        r = requests.get(f"{url}/", timeout=2)
        if r.status_code == 200: return True, url
        return True, url
    except:
        return False, url


def get_volumes():
    try:
        return [v for v in os.listdir("/Volumes") if not v.startswith(".")]
    except:
        return []


def create_desktop_shortcut(agent_dir):
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    shortcut_path = os.path.join(desktop, "LANCER_OGMIT.command")
    content = f"""#!/bin/bash
cd "{agent_dir}"
echo "🚀 Lancement O-GMIT..."
printf '\\e[8;30;100t'
./start_agent.sh
"""
    try:
        with open(shortcut_path, "w") as f:
            f.write(content)
        os.chmod(shortcut_path, 0o755)
        return True
    except:
        return False


def main():
    clear_screen()
    print(f"{BOLD}🚀 Assistant O-GMIT v10.5 (Production){RESET}")
    print("----------------------------------------")

    # 1. IDENTITÉ
    hostname = socket.gethostname().split('.')[0]
    unique_suffix = str(uuid.uuid4())[:4]
    default_id = f"{hostname}-{unique_suffix}"

    print(f"💻 Machine : {GREEN}{hostname}{RESET}")
    if ask_yes_no(f"Utiliser le nom '{default_id}' ?"):
        agent_id = default_id
    else:
        agent_id = ask_input("Nom de cet Agent")

    # 2. CHOIX DU MODE

    while True:
        # CORRECTIF v10.5 : Menu DANS la boucle pour réaffichage en cas d'erreur
        print("\n🌐 Quel est votre mode de connexion ?")
        print("   1. STUDIO (Réseau Local)")
        print("   2. EXTÉRIEUR (VPN Tailscale)")

        mode = ask_input("Votre choix", "1")

        # --- MODE STUDIO ---
        if mode == "1":
            print(f"\n🔍 Test connexion locale...")
            if check_server_connection(CONF['nas_local_name'])[0]:
                final_api_url = f"http://{CONF['nas_local_name']}:{CONF['api_port']}"
                detected_host = CONF['nas_local_name']
                print(f"{GREEN}✅ Serveur local trouvé !{RESET}")
                break
            elif check_server_connection(CONF['nas_local_ip'])[0]:
                final_api_url = f"http://{CONF['nas_local_ip']}:{CONF['api_port']}"
                detected_host = CONF['nas_local_ip']
                print(f"{GREEN}✅ Serveur trouvé via IP !{RESET}")
                break
            else:
                print(f"{RED}❌ Serveur local introuvable.{RESET}")
                # Si on échoue, on propose de réessayer (boucle) ou de forcer manuel
                if ask_yes_no("Voulez-vous réessayer la détection ?", "o"):
                    continue

                manual_host = ask_input("Saisir Adresse IP ou Nom manuellement")
                final_api_url = f"http://{manual_host}:{CONF['api_port']}"
                detected_host = manual_host
                break

        # --- MODE VPN ---
        elif mode == "2":
            print(f"\n🔍 Test connexion VPN ({CONF['nas_vpn_name']})...")
            success, url = check_server_connection(CONF['nas_vpn_name'])
            if success:
                final_api_url = url
                detected_host = CONF['nas_vpn_name']
                print(f"{GREEN}✅ Serveur VPN trouvé !{RESET}")
                break
            else:
                print(f"{RED}❌ Échec connexion VPN.{RESET}")
                print(f"{YELLOW}👉 Avez-vous lancé et connecté Tailscale ?{RESET}")

                if ask_yes_no("Voulez-vous réessayer le test ?", "o"):
                    continue  # Réaffiche le menu
                else:
                    print(f"{YELLOW}⚠️  Configuration forcée sans validation.{RESET}")
                    final_api_url = f"http://{CONF['nas_vpn_name']}:{CONF['api_port']}"
                    detected_host = CONF['nas_vpn_name']
                    break
        else:
            print("Choix invalide.")

    # 3. STOCKAGE
    print("\n📂 Configuration du Stockage (NAS)")
    volumes = get_volumes()
    target_mount_name = os.path.basename(CONF['smb_path'])

    if target_mount_name in volumes:
        print(f"{GREEN}✅ Volume '{target_mount_name}' déjà monté.{RESET}")
        nas_mount = CONF['smb_path']
    else:
        print(f"{YELLOW}⚠️  Volume '{target_mount_name}' non trouvé.{RESET}")

        if ask_yes_no(f"Tenter le montage automatique sur {detected_host} ?"):
            try:
                smb_url = f"smb://ogmit_agent@{detected_host}/{target_mount_name}"
                print(f"   🚀 Lancement : {smb_url}")
                subprocess.run(["open", smb_url], capture_output=True)

                print("   ⏳ Attente du montage (10s)...")
                for i in range(10):
                    time.sleep(1)
                    if target_mount_name in get_volumes():
                        print(f"{GREEN}✅ Montage réussi !{RESET}")
                        break
                else:
                    print(f"{RED}❌ Le montage semble avoir échoué (Timeout).{RESET}")
            except:
                pass

        if target_mount_name in get_volumes():
            nas_mount = CONF['smb_path']
        else:
            print(f"{YELLOW}👉 Veuillez monter le disque manuellement.{RESET}")
            nas_mount = ask_input("Chemin complet du dossier", CONF['smb_path'])

    # 4. TOKEN API
    print("\n🔐 Configuration du Token API")
    print(f"{YELLOW}Votre token personnel vous a été fourni par l'administrateur.{RESET}")
    print(f"{YELLOW}Exemple : beta_testeurX_xxxxxxxxxxxxx{RESET}")

    api_token = ""
    while not api_token:
        api_token = ask_input("Entrez votre token API").strip()
        if not api_token:
            print(f"{RED}❌ Le token ne peut pas être vide.{RESET}")

    print(f"{GREEN}✅ Token configuré.{RESET}")

    # 5. GÉNÉRATION .ENV
    env_content = f"""LOG_LEVEL=INFO
API_BASE_URL={final_api_url}
API_TOKEN={api_token}
API_TIMEOUT=20
AGENT_ID={agent_id}
NAS_LOCAL_MOUNT={nas_mount}
TRANSFER_MODE=LOCAL
LOG_TO_FILE=TRUE
"""
    try:
        with open(".env", "w") as f:
            f.write(env_content)
        # SEC: Permissions 0600 pour protéger le token API (lecture/écriture propriétaire seulement)
        os.chmod(".env", 0o600)
        print(f"\n{GREEN}📝 Configuration sauvegardée (permissions: 0600).{RESET}")
    except Exception as e:
        print(f"{RED}Erreur écriture : {e}{RESET}")

    # 6. FINALISATION
    create_desktop_shortcut(os.getcwd())
    print(f"\n{GREEN}🎉 TERMINÉ !{RESET}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)