#!/bin/bash
# O-GMIT System Stats Collector
# Collecte CPU, GPU (Intel), espace disque, températures et réseau
# Écrit les stats dans un fichier JSON lu par l'API B2
# v1.1.1 - 2026-01-14 - Fichiers state migrés vers /mnt/user/TEMP/

OUTPUT_FILE="/mnt/user/appdata/o-gmit/shared/data/system_stats.json"
SHARES_INI="/var/local/emhttp/shares.ini"
# v1.1.1: Dossier temporaire dédié (User Share TEMP)
TEMP_DIR="/mnt/user/TEMP"

# Fonction pour obtenir le CPU usage réel (comme Unraid dashboard)
# Utilise /proc/stat avec calcul de delta entre deux mesures
get_cpu_percent() {
    local state_file="${TEMP_DIR}/ogmit_cpu_stats.state"

    # Lire les valeurs actuelles de /proc/stat (ligne cpu totale)
    local cpu_line=$(head -1 /proc/stat)
    local user=$(echo "$cpu_line" | awk '{print $2}')
    local nice=$(echo "$cpu_line" | awk '{print $3}')
    local system=$(echo "$cpu_line" | awk '{print $4}')
    local idle=$(echo "$cpu_line" | awk '{print $5}')
    local iowait=$(echo "$cpu_line" | awk '{print $6}')
    local irq=$(echo "$cpu_line" | awk '{print $7}')
    local softirq=$(echo "$cpu_line" | awk '{print $8}')

    local total=$((user + nice + system + idle + iowait + irq + softirq))
    local busy=$((user + nice + system + irq + softirq))

    # Lire les valeurs précédentes
    if [ -f "$state_file" ]; then
        local prev_total prev_busy
        read prev_total prev_busy < "$state_file"

        # Calculer le delta
        local delta_total=$((total - prev_total))
        local delta_busy=$((busy - prev_busy))

        if [ "$delta_total" -gt 0 ]; then
            # Calculer le pourcentage avec awk pour avoir des décimales
            local percent=$(awk -v db="$delta_busy" -v dt="$delta_total" 'BEGIN {printf "%.1f", (db / dt) * 100}')
            echo "$total $busy" > "$state_file"
            echo "$percent"
            return
        fi
    fi

    # Première exécution ou erreur - sauvegarder et retourner 0
    echo "$total $busy" > "$state_file"
    echo "0.0"
}

# Fonction pour obtenir le GPU usage (Intel Iris Xe via intel_gpu_top)
get_gpu_percent() {
    local gpu_json=$(timeout 2 intel_gpu_top -J -s 500 2>/dev/null | head -100)

    if [ -n "$gpu_json" ]; then
        local video_busy=$(echo "$gpu_json" | grep -A3 '"Video"' | grep '"busy"' | head -1 | awk -F: '{print $2}' | tr -d ', ')
        if [ -z "$video_busy" ] || [ "$video_busy" = "0.000000" ]; then
            local render_busy=$(echo "$gpu_json" | grep -A3 '"Render/3D"' | grep '"busy"' | head -1 | awk -F: '{print $2}' | tr -d ', ')
            if [ -n "$render_busy" ]; then
                printf "%.1f" "$render_busy"
                return
            fi
        fi
        if [ -n "$video_busy" ]; then
            printf "%.1f" "$video_busy"
            return
        fi
    fi
    echo "0"
}

# Fonction pour obtenir l'espace disque du share DATA
get_disk_stats() {
    if [ -f "$SHARES_INI" ]; then
        local in_data_section=0
        local free_kb=0
        local used_kb=0

        while IFS= read -r line; do
            if [[ "$line" == '["DATA"]' ]]; then
                in_data_section=1
            elif [[ "$line" == '["'* ]] && [ $in_data_section -eq 1 ]; then
                break
            elif [ $in_data_section -eq 1 ]; then
                if [[ "$line" == free=* ]]; then
                    free_kb="${line#free=}"
                    free_kb="${free_kb//\"/}"
                elif [[ "$line" == used=* ]]; then
                    used_kb="${line#used=}"
                    used_kb="${used_kb//\"/}"
                fi
            fi
        done < "$SHARES_INI"

        local free_bytes=$((free_kb * 1024))
        local used_bytes=$((used_kb * 1024))
        local total_bytes=$((free_bytes + used_bytes))

        echo "$used_bytes $total_bytes"
    else
        df -B1 /mnt/user/DATA 2>/dev/null | tail -1 | awk '{print $3, $2}'
    fi
}

# Fonction pour obtenir les températures via sensors
# Utilise les mêmes capteurs que le plugin Dynamix System Temperature
get_temperatures() {
    local sensors_output=$(sensors 2>/dev/null)

    # CPU Temperature (coretemp) - format: "CPU Temp:     +49.0 C  (high = +100.0 C, crit = +100.0 C)"
    local cpu_temp=$(echo "$sensors_output" | grep -A2 "coretemp-isa" | grep "CPU Temp:" | head -1 | awk '{print $3}' | tr -d '+C')
    [ -z "$cpu_temp" ] && cpu_temp="null"

    # Motherboard Temperature (it8613 chipset) - format: "MB Temp:      +46.0 C  (low..."
    # C'est le capteur utilisé par le plugin Dynamix System Temperature
    local mb_temp=$(echo "$sensors_output" | grep -A20 "it8613-isa" | grep "MB Temp:" | head -1 | awk '{print $3}' | tr -d '+C')
    [ -z "$mb_temp" ] && mb_temp="null"

    # NVMe max temperature (prendre le max des composites) - format: "Composite:    +51.9 C  (low..."
    local nvme_temps=$(echo "$sensors_output" | grep "Composite:" | awk '{print $2}' | tr -d '+C' | sort -rn | head -1)
    [ -z "$nvme_temps" ] && nvme_temps="null"

    echo "$cpu_temp $mb_temp $nvme_temps"
}

# Fonction pour obtenir le débit réseau instantané (bytes/s)
# Calcule le delta entre deux mesures successives via awk (bc non dispo sur Unraid)
get_network_stats() {
    local net_dev="/proc/net/dev"
    local state_file="${TEMP_DIR}/ogmit_net_stats.state"
    local total_rx=0
    local total_tx=0

    # Interfaces physiques : eth0, eth1, thunderbolt0, thunderbolt1 (pas les bridges br0/br1)
    for iface in eth0 eth1 thunderbolt0 thunderbolt1; do
        local line=$(grep "^[[:space:]]*${iface}:" "$net_dev" 2>/dev/null)
        if [ -n "$line" ]; then
            local rx=$(echo "$line" | awk '{print $2}')
            local tx=$(echo "$line" | awk '{print $10}')
            total_rx=$((total_rx + rx))
            total_tx=$((total_tx + tx))
        fi
    done

    # Timestamp actuel en secondes
    local now=$(date +%s)

    # Lire les valeurs précédentes si le fichier existe
    local rx_speed=0
    local tx_speed=0

    if [ -f "$state_file" ]; then
        local prev_rx prev_tx prev_time
        read prev_rx prev_tx prev_time < "$state_file"

        # Calculer le delta avec awk
        local result=$(awk -v rx="$total_rx" -v tx="$total_tx" -v now="$now" \
                          -v prx="$prev_rx" -v ptx="$prev_tx" -v pt="$prev_time" '
            BEGIN {
                dt = now - pt
                if (dt > 0 && rx >= prx && tx >= ptx) {
                    rx_s = int((rx - prx) / dt)
                    tx_s = int((tx - ptx) / dt)
                } else {
                    rx_s = 0
                    tx_s = 0
                }
                print rx_s, tx_s
            }')
        rx_speed=$(echo "$result" | awk '{print $1}')
        tx_speed=$(echo "$result" | awk '{print $2}')
    fi

    # Sauvegarder les valeurs actuelles pour la prochaine itération
    echo "$total_rx $total_tx $now" > "$state_file"

    # Retourner : bytes cumulés + débit instantané en bytes/s
    echo "$total_rx $total_tx $rx_speed $tx_speed"
}

# Collecter toutes les stats
cpu_percent=$(get_cpu_percent)
gpu_percent=$(get_gpu_percent)
disk_stats=$(get_disk_stats)
disk_used=$(echo "$disk_stats" | awk '{print $1}')
disk_total=$(echo "$disk_stats" | awk '{print $2}')

# Températures
temp_stats=$(get_temperatures)
temp_cpu=$(echo "$temp_stats" | awk '{print $1}')
temp_mb=$(echo "$temp_stats" | awk '{print $2}')
temp_nvme=$(echo "$temp_stats" | awk '{print $3}')

# Réseau (bytes cumulés + débit instantané en bytes/s)
net_stats=$(get_network_stats)
net_rx=$(echo "$net_stats" | awk '{print $1}')
net_tx=$(echo "$net_stats" | awk '{print $2}')
net_rx_speed=$(echo "$net_stats" | awk '{print $3}')
net_tx_speed=$(echo "$net_stats" | awk '{print $4}')

# Valeurs par défaut si vides
[ -z "$net_rx_speed" ] && net_rx_speed=0
[ -z "$net_tx_speed" ] && net_tx_speed=0

timestamp=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Écrire le JSON
cat > "$OUTPUT_FILE.tmp" << EOF
{
    "cpu_percent": $cpu_percent,
    "gpu_percent": $gpu_percent,
    "disk_used_bytes": $disk_used,
    "disk_total_bytes": $disk_total,
    "temp_cpu": $temp_cpu,
    "temp_mb": $temp_mb,
    "temp_nvme": $temp_nvme,
    "net_rx_bytes": $net_rx,
    "net_tx_bytes": $net_tx,
    "net_rx_speed": $net_rx_speed,
    "net_tx_speed": $net_tx_speed,
    "timestamp": "$timestamp"
}
EOF

# Déplacer atomiquement pour éviter les lectures partielles
mv "$OUTPUT_FILE.tmp" "$OUTPUT_FILE"
