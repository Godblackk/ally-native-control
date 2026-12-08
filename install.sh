#!/usr/bin/env bash
set -e

# ==============================================================================
# CONFIGURACIÓN DEL REPOSITORIO
# ==============================================================================
REPO_URL="https://github.com/Godblackk/ally-native-control"
TEMP_DIR="/tmp/ally-native-control-installer"
TEMP_PASS="AllyTemp123!"
PASS_CREATED=false

# Detectar idioma del sistema (Español o Inglés por defecto)
if [[ "${LANG,,}" == es* ]]; then
    IS_ES=1
else
    IS_ES=0
fi
msg() { if [ "$IS_ES" -eq 1 ]; then echo -e "$1"; else echo -e "$2"; fi; }

pausar_salida() {
    echo ""
    read -rp "$(msg 'Presiona Enter para cerrar esta ventana...' 'Press Enter to close this window...')" < /dev/tty || true
}

# Función de limpieza garantizada (borra contraseña temporal y archivos de /tmp)
limpiar() {
    if [ "$PASS_CREATED" = true ]; then
        printf '%s\n' "$TEMP_PASS" | sudo -S passwd -d "$USUARIO" >/dev/null 2>&1 || true
    fi
    rm -rf "$TEMP_DIR"
}
trap limpiar EXIT

# Evitar ejecución directa como root
USUARIO=$(whoami)
if [ "$USUARIO" = "root" ]; then
    echo -e "\n❌ $(msg 'Ejecuta el instalador como tu usuario normal (sin sudo).' 'Run the installer as your normal user (without sudo).')"
    pausar_salida
    exit 1
fi
# ==============================================================================
# ÚNICO POPUP: CONFIRMACIÓN INICIAL (Y DETECCIÓN DE CONFLICTOS)
# ==============================================================================
CONFLICTOS=""
if systemctl is-active --quiet "hhd@$USER" 2>/dev/null || pgrep -x "hhd" >/dev/null 2>&1; then
    CONFLICTOS="${CONFLICTOS}\n• Handheld Daemon (hhd)"
fi
if pgrep -x "openrgb" >/dev/null 2>&1 || systemctl is-active --quiet "openrgb" 2>/dev/null; then
    CONFLICTOS="${CONFLICTOS}\n• OpenRGB"
fi
if [ -d "$HOME/homebrew/plugins/SimpleDeckyTDP" ] || [ -d "$HOME/homebrew/plugins/PowerControl" ]; then
    CONFLICTOS="${CONFLICTOS}\n• Decky TDP / PowerControl"
fi

if [ -n "$CONFLICTOS" ]; then
    CONFIRM_TXT=$(msg \
        "¿Deseas instalar Ally Native Control?\n\n⚠️ Se detectaron otros gestores de hardware activos o instalados:${CONFLICTOS}\n\nPara evitar conflictos con el TDP, ventiladores o RGB, se recomienda desactivarlos antes de continuar." \
        "Do you want to install Ally Native Control?\n\n⚠️ Other active or installed hardware managers were detected:${CONFLICTOS}\n\nTo avoid conflicts with TDP, fans, or RGB, it is recommended to disable them before continuing.")
    POPUP_WIDTH=430
else
    CONFIRM_TXT=$(msg "¿Estás seguro de que deseas instalar Ally Native Control?" "Are you sure you want to install Ally Native Control?")
    POPUP_WIDTH=350
fi

if command -v zenity >/dev/null 2>&1 && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
    if ! zenity --question --title="Ally Native Control" --text="$CONFIRM_TXT" --width="$POPUP_WIDTH" 2>/dev/null; then
        exit 0
    fi
else
    echo -e "\n$CONFIRM_TXT"
    printf "[s/N]: "
    read -r RESP < /dev/tty
    case "$RESP" in
        [sSyY]*) ;;
        *) exit 0 ;;
    esac
fi
# ==============================================================================
# GESTIÓN DE CONTRASEÑA SUDO NATIVA (TODO POR CONSOLA)
# ==============================================================================
esta_bloqueado_faillock() {
    command -v faillock >/dev/null 2>&1 && faillock --user "$USUARIO" 2>/dev/null | grep -qE '[[:space:]]V$'
}

if passwd -S "$USUARIO" 2>/dev/null | grep -q "NP"; then
    # El usuario no tiene contraseña -> Crear temporal
    printf '%s\n%s\n' "$TEMP_PASS" "$TEMP_PASS" | passwd "$USUARIO" > /dev/null 2>&1
    printf '%s\n' "$TEMP_PASS" | sudo -S -v > /dev/null 2>&1
    PASS_CREATED=true
else
    if esta_bloqueado_faillock; then
        echo ""
        msg \
            "⚠️  Tu cuenta ($USUARIO) está bloqueada temporalmente por demasiados intentos fallidos.\n⏳ Espera unos 10 minutos o desbloquéala en otra terminal ejecutando:\n    faillock --reset" \
            "⚠️  Your account ($USUARIO) is temporarily locked due to too many failed attempts.\n⏳ Wait about 10 minutes or unlock it in another terminal by running:\n    faillock --reset"
        pausar_salida
        exit 1
    fi

    echo ""
    msg 'Introduce tu contraseña de administrador para instalar Ally Native Control:' 'Enter your administrator password to install Ally Native Control:'
    if ! sudo -v < /dev/tty; then
        echo ""
        if esta_bloqueado_faillock; then
            msg \
                "⚠️  Cuenta bloqueada temporalmente por demasiados intentos fallidos.\n⏳ Espera unos 10 minutos o desbloquéala en otra terminal ejecutando:\n    faillock --reset" \
                "⚠️  Account temporarily locked due to too many failed attempts.\n⏳ Wait about 10 minutes or unlock it in another terminal by running:\n    faillock --reset"
        else
            msg \
                "❌ Contraseña incorrecta o demasiados intentos fallidos. Instalación cancelada." \
                "❌ Incorrect password or too many failed attempts. Installation cancelled."
        fi
        pausar_salida
        exit 1
    fi
fi

# Mantener viva la sesión sudo en segundo plano mientras dura el proceso
( while true; do sudo -n true; sleep 30; kill -0 "$$" || exit; done ) 2>/dev/null &
# ==============================================================================
# PROCESO DE INSTALACIÓN EN CONSOLA
# ==============================================================================
PLASMOID_ID="org.ally.nativecontrol"
PLASMOID_DIR="$HOME/.local/share/plasma/plasmoids/$PLASMOID_ID"
ALLY_SECURE_DIR="/etc/ally-native-control"
ALLY_SCRIPT="$ALLY_SECURE_DIR/ally_native_control.py"
ALLY_CONFIG="/etc/ally-native-control.json"

echo ""
echo "[10%] $(msg 'Descargando archivos desde GitHub...' 'Downloading files from GitHub...')"
rm -rf "$TEMP_DIR"
if ! git clone --depth 1 "$REPO_URL" "$TEMP_DIR" > /dev/null 2>&1; then
    echo -e "\n❌ $(msg 'Fallo al clonar el repositorio desde GitHub. Verifica tu conexión a internet.' 'Failed to clone repository from GitHub. Check your internet connection.')"
    pausar_salida
    exit 1
fi
DIR_SCRIPT="$TEMP_DIR"

echo "[25%] $(msg 'Limpiando versiones anteriores...' 'Cleaning up previous versions...')"
if [ -f /etc/ally-center.json ] && [ ! -f "$ALLY_CONFIG" ]; then
    sudo cp /etc/ally-center.json "$ALLY_CONFIG"
fi
sudo systemctl disable --now ally-center.service 2>/dev/null || true
sudo rm -f /etc/systemd/system/ally-center.service /etc/systemd/system-sleep/ally-center /usr/lib/systemd/system-sleep/ally-center /etc/sudoers.d/ally-center
sudo rm -rf /etc/ally-center /run/ally-center
sudo systemctl daemon-reload

if kpackagetool6 -t Plasma/Applet -l 2>/dev/null | grep -q "org.ally.center"; then
    kpackagetool6 -t Plasma/Applet -r org.ally.center 2>/dev/null || true
fi
rm -rf "$HOME/.local/share/plasma/plasmoids/org.ally.center" \
       "$HOME/.local/share/icons/hicolor/scalable/apps/ally-center.svg" \
       "$HOME/.config/environment.d/ally-center.conf"

echo "[40%] $(msg 'Instalando widget en KDE Plasma 6...' 'Installing widget in KDE Plasma 6...')"
kpackagetool6 -t Plasma/Applet -r "$PLASMOID_ID" 2>/dev/null || true
rm -rf "$PLASMOID_DIR"

if ! ERR_KPKG=$(kpackagetool6 -t Plasma/Applet -i "$DIR_SCRIPT/$PLASMOID_ID" 2>&1); then
    echo -e "\n❌ $(msg 'Error al instalar el widget en Plasma:' 'Error installing Plasma widget:')"
    echo "$ERR_KPKG"
    pausar_salida
    exit 1
fi

mkdir -p "$HOME/.local/share/icons/hicolor/scalable/apps"
cp "$DIR_SCRIPT/$PLASMOID_ID/contents/icons/ally-center.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/ally-native-control.svg"
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
chmod +x "$PLASMOID_DIR/contents/scripts/"* 2>/dev/null || true
echo "[55%] $(msg 'Configurando demonio sin sudo (grupo allycontrol y Unix Socket)...' 'Configuring sudo-less daemon (allycontrol group & Unix Socket)...')"
sudo mkdir -p "$ALLY_SECURE_DIR"
sudo chown root:root "$ALLY_SECURE_DIR"
sudo chmod 755 "$ALLY_SECURE_DIR"

sudo cp "$PLASMOID_DIR/contents/scripts/ally_native_control.py" "$ALLY_SCRIPT"
sudo chown root:root "$ALLY_SCRIPT"
sudo chmod 755 "$ALLY_SCRIPT"

if [ ! -f "$ALLY_CONFIG" ]; then
    echo "{}" | sudo tee "$ALLY_CONFIG" > /dev/null
fi
sudo chown root:root "$ALLY_CONFIG"
sudo chmod 644 "$ALLY_CONFIG"

sudo groupadd -f allycontrol
sudo usermod -aG allycontrol "$USUARIO"
sudo rm -f /etc/sudoers.d/ally-native-control

echo "[70%] $(msg 'Iniciando demonio de hardware y protección de perfil/ventiladores...' 'Starting hardware daemon and profile/fan protection...')"
printf "[Unit]
Description=Ally Native Control Hardware Daemon
After=multi-user.target power-profiles-daemon.service
Before=shutdown.target reboot.target halt.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 $ALLY_SCRIPT --daemon
Restart=always
RestartSec=1
TimeoutStopSec=3s
KillMode=control-group

[Install]
WantedBy=multi-user.target
" | sudo tee /etc/systemd/system/ally-native-control.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable ally-native-control.service
sudo systemctl restart ally-native-control.service
sudo mkdir -p /etc/systemd/system-sleep
cat << 'EOF' | sudo tee /etc/systemd/system-sleep/ally-native-control > /dev/null
#!/bin/sh
case "$1" in
    pre)
        systemctl stop ally-native-control.service 2>/dev/null || true
        for card in /sys/class/drm/card*/device; do
            if [ -f "$card/pp_od_clk_voltage" ]; then
                printf "r\n" > "$card/pp_od_clk_voltage" 2>/dev/null || true
                printf "c\n" > "$card/pp_od_clk_voltage" 2>/dev/null || true
                echo "auto" > "$card/power_dpm_force_performance_level" 2>/dev/null || true
            fi
        done
        for hw in /sys/class/hwmon/hwmon*; do
            if [ -f "$hw/name" ] && grep -qi "asus" "$hw/name" 2>/dev/null; then
                for pwm in "$hw"/pwm*_enable; do
                    [ -w "$pwm" ] && echo 2 > "$pwm" 2>/dev/null || true
                done
            fi
        done
        ;;
    post)
        i=0
        while [ "$i" -lt 40 ]; do
            gpu_ok=1
            for card in /sys/class/drm/card*/device; do
                if [ -f "$card/power_dpm_force_performance_level" ] && [ ! -w "$card/pp_od_clk_voltage" ]; then
                    gpu_ok=0
                fi
            done
            hwmon_ok=0
            for hw in /sys/class/hwmon/hwmon*; do
                if [ -f "$hw/name" ] && grep -qi "asus" "$hw/name" 2>/dev/null; then
                    hwmon_ok=1
                    break
                fi
            done
            if [ -w "/sys/firmware/acpi/platform_profile" ] && [ "$gpu_ok" -eq 1 ] && [ "$hwmon_ok" -eq 1 ]; then
                break
            fi
            sleep 0.25
            i=$((i + 1))
        done
        systemctl start ally-native-control.service 2>/dev/null || /usr/bin/python3 /etc/ally-native-control/ally_native_control.py boot
        ;;
esac
EOF
sudo chmod +x /etc/systemd/system-sleep/ally-native-control

echo "[85%] $(msg 'Configurando puente de Modo Juego (Steam CEF)...' 'Configuring Game Mode bridge (Steam CEF)...')"
mkdir -p "$HOME/.local/share/Steam"
touch "$HOME/.local/share/Steam/.cef-enable-remote-debugging"
[ -d "$HOME/.steam/steam" ] && touch "$HOME/.steam/steam/.cef-enable-remote-debugging"
[ -d "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam" ] && touch "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam/.cef-enable-remote-debugging"

mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/ally-steam-bridge.service" << EOF
[Unit]
Description=Ally Native Control - Puente Modo Juego (Steam CEF)
After=plasma-powerdevil.service graphical-session.target
Wants=plasma-powerdevil.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 $PLASMOID_DIR/contents/scripts/ally_steam_bridge.py
Restart=always
RestartSec=3
TimeoutStopSec=2s
KillMode=control-group

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable ally-steam-bridge.service
systemctl --user restart ally-steam-bridge.service

mkdir -p "$HOME/.config/environment.d"
echo "SDL_JOYSTICK_HIDAPI=0" > "$HOME/.config/environment.d/ally-native-control.conf"
command -v flatpak >/dev/null 2>&1 && flatpak override --user --env=SDL_JOYSTICK_HIDAPI=0 2>/dev/null || true

echo "[95%] $(msg 'Reiniciando Plasma...' 'Restarting Plasma...')"
systemctl --user restart plasma-plasmashell 2>/dev/null || true

echo ""
if [ ! -f "$ALLY_SCRIPT" ] || [ ! -d "$PLASMOID_DIR" ]; then
    echo "❌ $(msg 'Error durante la instalación: No se encontraron los archivos instalados.' 'Installation error: Installed files were not found.')"
    pausar_salida
    exit 1
fi

for dir in "$HOME/Desktop" "$HOME/Escritorio" "$HOME/Downloads" "$HOME/Descargas"; do
    if [ -f "$dir/install_ally_native_control.desktop" ]; then
        sed -i 's/^Icon=.*/Icon=ally-native-control/' "$dir/install_ally_native_control.desktop" 2>/dev/null || true
        touch "$dir/install_ally_native_control.desktop"
    fi
done

echo "✅ $(msg '¡Instalación completada! Demonio activo con protección de TDP/ventiladores y respuesta instantánea.' 'Installation complete! Daemon active with TDP/fan protection and instant response.')"
echo "👉 $(msg 'Haz clic derecho en tu barra de tareas -> Añadir o gestionar widgets -> Ally Native Control.' 'Right-click your taskbar -> Add or Manage Widgets -> Ally Native Control.')"

if ! id -nG "$USUARIO" | grep -qw "allycontrol"; then
    echo ""
    echo "⚠️  $(msg "Nota: Cierra sesión o reinicia tu equipo una vez para activar los permisos del grupo 'allycontrol'." "Note: Log out or restart your device once to activate the 'allycontrol' group permissions.")"
fi

pausar_salida
