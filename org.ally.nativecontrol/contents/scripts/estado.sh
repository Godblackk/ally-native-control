#!/bin/bash


# 1. Detectar modelo de consola y soporte RGB
modelo="Ally X Native Control"
soporta_rgb="true"
if [ -r /sys/devices/virtual/dmi/id/product_name ]; then
    read -r prod < /sys/devices/virtual/dmi/id/product_name
    case "$prod" in
        *"Xbox Ally X"*|*"RC73XA"*)
            modelo="Xbox Ally X Native Control"
            soporta_rgb="false"
            ;;
        *"Xbox Ally"*|*"RC73"*)
            modelo="Xbox Ally Native Control"
            soporta_rgb="false"
            ;;
        *"Ally X"*|*"RC72"*)
            modelo="Ally X Native Control"
            ;;
        *"Ally"*|*"RC71"*)
            modelo="Ally Native Control"
            ;;
    esac
fi

soporta_vib="false"
for f_vib in /sys/bus/hid/devices/*0B05*/vibration_intensity; do
    if [ -r "$f_vib" ]; then
        soporta_vib="true"
        break
    fi
done


USAR_RAM=0
LIVE_JSON="/run/ally-native-control/live_state.json"
if [ -r "$LIVE_JSON" ]; then
    eval "$(python3 -c '
import json, os, time
p = "/run/ally-native-control/live_state.json"
try:
    if time.time() - os.path.getmtime(p) <= 6.0:
        with open(p, "r") as f:
            d = json.load(f)
        if "cpu_mhz" in d and "bat_pct" in d:
            print("USAR_RAM=1")
            for k in ("cpu_mhz","gpu_mhz","cpu_uso","gpu_uso","cpu_rpm","gpu_rpm","temp","bat_pct","gpu_min_mhz","gpu_max_mhz"):
                if k in d:
                    print(f"{k}={int(d[k])}")
            for k in ("watts","bat_watts","bat_tiempo"):
                if k in d:
                    v = str(d[k]).replace("\\", "").replace("\"", "").replace("\n", "")
                    print(f"{k}=\"{v}\"")
            if "ac_conectado" in d:
                print("ac_conectado=" + ("true" if d["ac_conectado"] else "false"))
except Exception:
    pass
' 2>/dev/null)"
fi


if [ "$USAR_RAM" -eq 0 ]; then

    # 2. Detectar cargador AC conectado
    ac_conectado="false"
    for f in /sys/class/power_supply/*; do
        if [ -r "$f/type" ] && [ -r "$f/online" ]; then
            read -r tipo < "$f/type"
            if [ "$tipo" = "Mains" ]; then
                read -r online < "$f/online"
                [ "$online" = "1" ] && ac_conectado="true"
                break
            fi
        fi
    done

    # 3. Buscar carpetas hwmon en un solo recorrido
    cpu_rpm=0
    gpu_rpm=0
    temp=0
    watts="0.0"
    gpu_min_mhz=800
    gpu_max_mhz=2700
    gpu_mhz=0
    gpu_uso=0

    for h in /sys/class/hwmon/hwmon*; do
        [ -r "$h/name" ] || continue
        read -r nombre < "$h/name"
        case "$nombre" in
            asus)
                for n in 1 2; do
                    if [ -r "$h/fan${n}_label" ] && [ -r "$h/fan${n}_input" ]; then
                        read -r lbl < "$h/fan${n}_label"
                        read -r rpm < "$h/fan${n}_input"
                        [ "$lbl" = "cpu_fan" ] && cpu_rpm="$rpm"
                        [ "$lbl" = "gpu_fan" ] && gpu_rpm="$rpm"
                    fi
                done
                ;;
            k10temp)
                if [ "$temp" -eq 0 ] && [ -r "$h/temp1_input" ]; then
                    read -r t_raw < "$h/temp1_input"
                    temp=$((t_raw / 1000))
                fi
                ;;
            amdgpu)
                if [ -r "$h/temp1_input" ]; then
                    read -r t_raw < "$h/temp1_input"
                    temp=$((t_raw / 1000))
                fi
                p_file=""
                if [ -r "$h/power1_input" ]; then
                    read -r uw_test < "$h/power1_input"
                    [ -n "$uw_test" ] && [ "$uw_test" -gt 0 ] 2>/dev/null && p_file="$h/power1_input"
                fi
                [ -z "$p_file" ] && [ -r "$h/power1_average" ] && p_file="$h/power1_average"
                if [ -n "$p_file" ]; then
                    read -r uw < "$p_file"
                    w_ent=$((uw / 1000000))
                    w_dec=$(( (uw % 1000000) / 100000 ))
                    watts="${w_ent}.${w_dec}"
                fi

                # Frecuencia actual de GPU (MHz)
                if [ -r "$h/freq1_input" ]; then
                    read -r g_hz < "$h/freq1_input"
                    gpu_mhz=$(( g_hz / 1000000 ))
                elif [ -r "$h/device/pp_dpm_sclk" ]; then
                    while read -r _ freq_str estado_dpm _; do
                        if [ "$estado_dpm" = "*" ]; then
                            gpu_mhz="${freq_str//[^0-9]/}"
                            break
                        fi
                    done < "$h/device/pp_dpm_sclk"
                    [ -z "$gpu_mhz" ] && gpu_mhz=0
                fi

                # Porcentaje de uso de GPU
                if [ -r "$h/device/gpu_busy_percent" ]; then
                    read -r gpu_uso < "$h/device/gpu_busy_percent"
                    [ -z "$gpu_uso" ] && gpu_uso=0
                fi

                if [ -r "$h/device/pp_od_clk_voltage" ]; then
                    in_od=0
                    while read -r col1 col2 col3 _; do
                        if [ "$col1" = "OD_RANGE:" ]; then
                            in_od=1
                        elif [ "$in_od" -eq 1 ] && [ "$col1" = "SCLK:" ]; then
                            gpu_min_mhz="${col2//[^0-9]/}"
                            gpu_max_mhz="${col3//[^0-9]/}"
                            break
                        fi
                    done < "$h/device/pp_od_clk_voltage"
                    [ -z "$gpu_min_mhz" ] || [ "$gpu_min_mhz" -lt 400 ] 2>/dev/null && gpu_min_mhz=800
                    [ -z "$gpu_max_mhz" ] || [ "$gpu_max_mhz" -le "$gpu_min_mhz" ] 2>/dev/null && gpu_max_mhz=2700

                fi
                ;;
        esac
    done


    cpu_sum=0
    cpu_cnt=0
    # 3b. Frecuencia promedio de CPU en MHz (100% shell puro, 0 subprocesos, sin redondear)
    for f in /sys/devices/system/cpu/cpufreq/policy[0-9]*/scaling_cur_freq; do
        if [ -r "$f" ]; then
            read -r khz < "$f"
            if [ -n "$khz" ] && [ "$khz" -gt 0 ] 2>/dev/null; then
                cpu_sum=$((cpu_sum + khz))
                cpu_cnt=$((cpu_cnt + 1))
            fi
        fi
    done

    if [ "$cpu_cnt" -gt 0 ]; then
        cpu_mhz=$((cpu_sum / cpu_cnt / 1000))
    elif [ -r /proc/cpuinfo ]; then
        # 2. Respaldo desde /proc/cpuinfo en shell puro (sin awk ni subprocesos)
        while IFS=': ' read -r clave valor; do
            case "$clave" in
                "cpu MHz"*)
                    mhz_int=${valor%%.*}
                    cpu_sum=$((cpu_sum + mhz_int))
                    cpu_cnt=$((cpu_cnt + 1))
                    ;;
            esac
        done < /proc/cpuinfo

        if [ "$cpu_cnt" -gt 0 ]; then
            cpu_mhz=$((cpu_sum / cpu_cnt))
        else
            cpu_mhz=0
        fi
    else
        cpu_mhz=0
    fi

    # 3c. Uso de CPU en % (comparando /proc/stat contra la lectura anterior en RAM /dev/shm)
    cpu_uso=0
    if [ -r /proc/stat ]; then
        read -r _ u n s id io irq sirq st _ < /proc/stat
        tot=$((u + n + s + id + io + irq + sirq + st))
        act=$((tot - id - io))
        stat_cache="/dev/shm/ally_cpu_stat_${USER:-$UID}"
        if [ -r "$stat_cache" ]; then
            read -r prev_tot prev_act < "$stat_cache"
            d_tot=$((tot - prev_tot))
            d_act=$((act - prev_act))
            if [ "$d_tot" -gt 0 ] 2>/dev/null; then
                cpu_uso=$(( (d_act * 100) / d_tot ))
                [ "$cpu_uso" -lt 0 ] && cpu_uso=0
                [ "$cpu_uso" -gt 100 ] && cpu_uso=100
            fi
        fi
        printf '%s %s\n' "$tot" "$act" > "$stat_cache" 2>/dev/null
    fi

fi
# 4. Perfil de energía activo (power-profiles-daemon + platform_profile)
perfil_json=""
p_str=""
if [ -r /sys/firmware/acpi/platform_profile ]; then
    read -r p_str < /sys/firmware/acpi/platform_profile
fi
if [ -z "$p_str" ] && [ -r /var/lib/power-profiles-daemon/state.ini ]; then
    while IFS= read -r linea; do
        case "$linea" in
            Profile=*) p_str="${linea#Profile=}"; break ;;
        esac
    done < /var/lib/power-profiles-daemon/state.ini
fi
case "$p_str" in
    low-power|quiet|power-saver) perfil_json=', "perfil": 0' ;;
    balanced) perfil_json=', "perfil": 1' ;;
    performance) perfil_json=', "perfil": 2' ;;
esac


# 5. TDP actual
tdp_json=""
spl_path="/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value"
if [ -r "$spl_path" ]; then
    read -r w_actual < "$spl_path"
    max_w=30
    spl_max_path="/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value"
    if [ -r "$spl_max_path" ]; then
        read -r max_hw < "$spl_max_path"
        [ "$max_hw" -gt 0 ] 2>/dev/null && max_w=$max_hw
    fi
    [ "$w_actual" -lt 7 ] 2>/dev/null && w_actual=7
    [ "$w_actual" -gt "$max_w" ] 2>/dev/null && w_actual=$max_w
    tdp_json=", \"tdp\": $w_actual, \"tdp_max\": $max_w"

fi


# 6. CPU Boost
boost_json=""
if [ -r /sys/devices/system/cpu/cpufreq/boost ]; then
    read -r b_val < /sys/devices/system/cpu/cpufreq/boost
    if [ "$b_val" = "1" ]; then
        boost_json=', "boost": true'
    else
        boost_json=', "boost": false'
    fi
fi


# 7. SMT (Multihilo)
smt_json=', "smt_soporta": false'
if [ -r /sys/devices/system/cpu/smt/control ]; then
    read -r smt_val < /sys/devices/system/cpu/smt/control
    if [ "$smt_val" != "notsupported" ]; then
        if [ "$smt_val" = "on" ]; then
            smt_json=', "smt_soporta": true, "smt": true'
        else
            smt_json=', "smt_soporta": true, "smt": false'
        fi
    fi
fi


# 8. Estado persistente desde /etc/ally-native-control.json (curva, modo_fan, tdp_boost, rgb)
extra_json=""
prot_default=', "proteccion_termica": true'
if [ -r /etc/ally-native-control.json ]; then
    json_raw=$(</etc/ally-native-control.json)
    json_raw="${json_raw//$'\n'/}"
    json_raw="${json_raw//$'\r'/}"
    inner="${json_raw#\{}"
    inner="${inner%\}}"
    if [ -n "$inner" ]; then
        extra_json=", $inner"
        case "$inner" in
            *'"proteccion_termica":'*) prot_default="" ;;
        esac
    fi
fi

# 8b. Estado en vivo de Alerta Térmica (>= 90 °C) desde bandera en /run
alerta_json=', "alerta_termica_activa": false'
[ -e /run/ally-native-control/alerta_termica ] && alerta_json=', "alerta_termica_activa": true'

# 9. Telemetría en vivo de batería (consumo total W y tiempo restante)
if [ "$USAR_RAM" -eq 0 ]; then

    bat_pct=100
    bat_watts="0.0"
    bat_tiempo="AC"
    BAT_DIR=""
    for b in /sys/class/power_supply/*; do
        if [ -r "$b/type" ]; then
            read -r btype < "$b/type"
            if [ "$btype" = "Battery" ]; then
                BAT_DIR="$b"
                break
            fi
        fi
    done

    if [ -n "$BAT_DIR" ]; then
        [ -r "$BAT_DIR/capacity" ] && read -r bat_pct < "$BAT_DIR/capacity"
        b_stat=""
        [ -r "$BAT_DIR/status" ] && read -r b_stat < "$BAT_DIR/status"
        e_now=0
        e_full=0
        p_now=0
        [ -r "$BAT_DIR/energy_now" ] && read -r e_now < "$BAT_DIR/energy_now"
        [ -r "$BAT_DIR/energy_full" ] && read -r e_full < "$BAT_DIR/energy_full"
        [ -r "$BAT_DIR/power_now" ] && read -r p_now < "$BAT_DIR/power_now"

        if [ "$p_now" -gt 100000 ] 2>/dev/null; then
            bw_ent=$(( p_now / 1000000 ))
            bw_dec=$(( (p_now % 1000000) / 100000 ))
            bat_watts="${bw_ent}.${bw_dec}"
            if [ "$b_stat" = "Discharging" ] && [ "$e_now" -gt 0 ] 2>/dev/null; then
                mins=$(( (e_now * 60) / p_now ))
                hrs=$(( mins / 60 ))
                rem=$(( mins % 60 ))
                bat_tiempo="${hrs}h ${rem}m"
            elif [ "$b_stat" = "Charging" ]; then
                bat_tiempo=""
            fi
        else
            [ "$b_stat" = "Charging" ] && bat_tiempo=""
        fi
    fi
fi

# 9. Verificar estado del servicio y permisos del socket
daemon_ok="false"
socket_ok="false"
if [ -S /run/ally-native-control.sock ]; then
    daemon_ok="true"
    if [ -r /run/ally-native-control.sock ] && [ -w /run/ally-native-control.sock ]; then
        socket_ok="true"
    fi
fi


# 10. Salida JSON completa (hardware en vivo + configuración guardada)
raw_daemon=$(</run/ally-native-control/live_state.json) 2>/dev/null || raw_daemon="{}"

# 11. Cuidado de Bateria (80%)
bat_json=""
[ -z "$BAT_DIR" ] && for b in /sys/class/power_supply/BAT*; do [ -d "$b" ] && BAT_DIR="$b" && break; done
bat_path="${BAT_DIR}/charge_control_end_threshold"
if [ -n "$BAT_DIR" ] && [ -r "$bat_path" ]; then
    read -r bat_val < "$bat_path"
    if [ "$bat_val" -le 85 ] 2>/dev/null || [[ "$raw_daemon" =~ \"modo_viaje\":[[:space:]]*true ]]; then
        bat_json=', "bateria_80": true'
    else
        bat_json=', "bateria_80": false'
    fi
fi


slp_act="false"
[[ "$raw_daemon" == *'"sleep_activo": true'* ]] && slp_act="true"

slp_seg="0"
if [[ "$raw_daemon" =~ \"sleep_restante_seg\":[[:space:]]*([0-9]+) ]]; then
    slp_seg="${BASH_REMATCH[1]}"
fi

dl_act="false"
[[ "$raw_daemon" == *'"modo_descarga": true'* ]] && dl_act="true"

vj_act="false"
[[ "$raw_daemon" == *'"modo_viaje": true'* ]] && vj_act="true"

dl_acc="suspend"
if [[ "$raw_daemon" =~ \"descarga_accion_fin\":[[:space:]]*\"([^\"]+)\" ]]; then
    dl_acc="${BASH_REMATCH[1]}"
fi

hw_tdp="ok"
if [[ "$raw_daemon" =~ \"tdp\":[[:space:]]*\"([^\"]+)\" ]]; then
    hw_tdp="${BASH_REMATCH[1]}"
fi

hw_fan="ok"
if [[ "$raw_daemon" =~ \"fan\":[[:space:]]*\"([^\"]+)\" ]]; then
    hw_fan="${BASH_REMATCH[1]}"
fi

hw_rgb="ok"
if [[ "$raw_daemon" =~ \"rgb\":[[:space:]]*\"([^\"]+)\" ]]; then
    hw_rgb="${BASH_REMATCH[1]}"
fi

hw_incomp="false"
[[ "$raw_daemon" == *'"hw_incompatible": true'* ]] && hw_incomp="true"

sleep_dl_json=", \"sleep_activo\": $slp_act, \"sleep_restante_seg\": $slp_seg, \"modo_descarga\": $dl_act, \"modo_viaje\": $vj_act, \"descarga_accion_fin\": \"$dl_acc\", \"hw_tdp\": \"$hw_tdp\", \"hw_fan\": \"$hw_fan\", \"hw_rgb\": \"$hw_rgb\", \"hw_incompatible\": $hw_incomp"

printf '{"modelo": "%s", "soporta_rgb": %s, "soporta_vib": %s, "cpu_mhz": %d, "gpu_mhz": %d, "cpu_uso": %d, "gpu_uso": %d, "cpu_rpm": %d, "gpu_rpm": %d, "temp": %d, "watts": "%s", "ac_conectado": %s, "bat_pct": %d, "bat_watts": "%s", "bat_tiempo": "%s", "gpu_min_mhz": %d, "gpu_max_mhz": %d%s%s%s%s%s%s%s%s%s, "daemon_ok": %s, "socket_ok": %s}\n' \
  "$modelo" "$soporta_rgb" "$soporta_vib" "$cpu_mhz" "$gpu_mhz" "$cpu_uso" "$gpu_uso" "$cpu_rpm" "$gpu_rpm" "$temp" "$watts" "$ac_conectado" "$bat_pct" "$bat_watts" "$bat_tiempo" "$gpu_min_mhz" "$gpu_max_mhz" \
  "$extra_json" "$prot_default" "$alerta_json" "$perfil_json" "$tdp_json" "$boost_json" "$bat_json" "$smt_json" "$sleep_dl_json" "$daemon_ok" "$socket_ok"



