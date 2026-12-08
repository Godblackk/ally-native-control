#!/usr/bin/env bash
set -e

TEMP_PASS="AllyTemp123!"
PASS_CREATED=false

# Detectar idioma del sistema (Español o Inglés por defecto)
if [[ "${LANG,,}" == es* ]]; then
    IS_ES=1
else
    IS_ES=0
fi
msg() { if [ "$IS_ES" -eq 1 ]; then echo -e "$1"; else echo -e "$2"; fi; }

# Función de limpieza garantizada (borra contraseña temporal si se creó)
limpiar() {
    if [ "$PASS_CREATED" = true ]; then
        printf '%s\n' "$TEMP_PASS" | sudo -S passwd -d "$USUARIO" >/dev/null 2>&1 || true
    fi
}
trap limpiar EXIT

# Evitar ejecución directa como root
USUARIO=$(whoami)
if [ "$USUARIO" = "root" ]; then
    echo "$(msg 'Ejecuta el desinstalador como tu usuario normal (sin sudo).' 'Run the uninstaller as your normal user (without sudo).')"
    zenity --error --title="Error" --text="$(msg 'Ejecuta el desinstalador como tu usuario normal (sin sudo).' 'Run the uninstaller as your normal user (without sudo).')" --width=360 2>/dev/null || true
    exit 1
fi

# Confirmación antes de desinstalar
CONFIRM_TXT=$(msg "¿Estás seguro de que deseas desinstalar Ally Native Control?" "Are you sure you want to uninstall Ally Native Control?")
if command -v zenity >/dev/null 2>&1; then
    if ! zenity --question --title="Ally Native Control" --text="$CONFIRM_TXT" --width=350 2>/dev/null; then
        exit 0
    fi
else
    printf "%s [s/N]: " "$CONFIRM_TXT"
    read -r RESP < /dev/tty
    case "$RESP" in
        [sSyY]*) ;;
        *) exit 0 ;;
    esac
fi

# ==============================================================================
# GESTIÓN DE CONTRASEÑA SUDO NATIVA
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
        LOCK_MSG=$(msg \
            "⚠️  Tu cuenta ($USUARIO) está bloqueada temporalmente por demasiados intentos fallidos.\n⏳ Espera unos 10 minutos o desbloquéala en otra terminal ejecutando:\n    faillock --reset" \
            "⚠️  Your account ($USUARIO) is temporarily locked due to too many failed attempts.\n⏳ Wait about 10 minutes or unlock it in another terminal by running:\n    faillock --reset")

        echo -e "\n$LOCK_MSG"
        zenity --error --title="Error" --text="$LOCK_MSG" --width=440 2>/dev/null || true
        exit 1
    fi

    # Pedir contraseña directamente en la terminal (soporta todos los caracteres y reintentos)
    echo "$(msg 'Introduce tu contraseña de administrador para desinstalar Ally Native Control:' 'Enter your administrator password to uninstall Ally Native Control:')"
    if ! sudo -v < /dev/tty; then
        if esta_bloqueado_faillock; then
            ERR_MSG=$(msg \
                "⚠️  Cuenta bloqueada temporalmente por demasiados intentos fallidos.\n⏳ Espera unos 10 minutos o desbloquéala en otra terminal ejecutando:\n    faillock --reset" \
                "⚠️  Account temporarily locked due to too many failed attempts.\n⏳ Wait about 10 minutes or unlock it in another terminal by running:\n    faillock --reset")

        else
            ERR_TXT=$(msg \
                "Contraseña incorrecta o demasiados intentos fallidos. Desinstalación cancelada." \
                "Incorrect password or too many failed attempts. Uninstallation cancelled.")
        fi
        echo -e "\n$ERR_TXT"
        zenity --error --title="Error" --text="$ERR_TXT" --width=440 2>/dev/null || true
        exit 1
    fi
fi

# Mantener viva la sesión sudo en segundo plano mientras dura el proceso
( while true; do sudo -n true; sleep 30; kill -0 "$$" || exit; done ) 2>/dev/null &

# ==============================================================================
# PROCESO DE DESINSTALACIÓN CON BARRA DE PROGRESO
# ==============================================================================
(
echo "20" ; echo "# $(msg 'Deteniendo servicio de Modo Juego...' 'Stopping Game Mode service...')"
systemctl --user disable --now ally-steam-bridge.service 2>/dev/null || true
rm -f "$HOME/.config/systemd/user/ally-steam-bridge.service"
systemctl --user daemon-reload

echo "45" ; echo "# $(msg 'Eliminando servicio de sistema y backend...' 'Removing system service and backend...')"
sudo python3 /etc/ally-native-control/ally_native_control.py perfil 1 2>/dev/null || true
sudo python3 /etc/ally-native-control/ally_native_control.py auto 2>/dev/null || true
sudo python3 /etc/ally-native-control/ally_native_control.py bateria 0 2>/dev/null || true
sudo systemctl disable --now ally-native-control.service 2>/dev/null || true
sudo rm -f /etc/systemd/system/ally-native-control.service
sudo rm -f /etc/systemd/system-sleep/ally-native-control
sudo rm -f /usr/lib/systemd/system-sleep/ally-center 2>/dev/null || true
sudo rm -rf /etc/ally-native-control
sudo systemctl daemon-reload

echo "70" ; echo "# $(msg 'Limpiando permisos y configuraciones...' 'Cleaning up permissions and configurations...')"
sudo rm -f /etc/sudoers.d/ally-native-control
sudo rm -f /etc/ally-native-control.json
sudo rm -rf /run/ally-native-control
sudo rm -f /run/ally-native-control.sock
sudo gpasswd -d "$USUARIO" allycontrol 2>/dev/null || true
sudo groupdel allycontrol 2>/dev/null || true
rm -f "$HOME/.config/environment.d/ally-native-control.conf"
rm -f /tmp/ally_fast_cmd.sh
command -v flatpak >/dev/null 2>&1 && flatpak override --user --unset-env=SDL_JOYSTICK_HIDAPI 2>/dev/null || true

echo "85" ; echo "# $(msg 'Eliminando widget de KDE Plasma 6...' 'Removing KDE Plasma 6 widget...')"
kpackagetool6 -t Plasma/Applet -r org.ally.nativecontrol 2>/dev/null || true
rm -rf "$HOME/.local/share/plasma/plasmoids/org.ally.nativecontrol"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/ally-native-control.svg"
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
kbuildsycoca6 2>/dev/null || true

echo "95" ; echo "# $(msg 'Reiniciando Plasma...' 'Restarting Plasma...')"
systemctl --user restart plasma-plasmashell 2>/dev/null || true

echo "100" ; echo "# $(msg '¡Desinstalación completa!' 'Uninstallation complete!')"
sleep 1
) | if command -v zenity >/dev/null 2>&1; then
    zenity --progress \
      --title="Ally Native Control" \
      --text="$(msg 'Desinstalando Ally Native Control...' 'Uninstalling Ally Native Control...')" \
      --percentage=0 \
      --auto-close \
      --width=400 || true
else
    cat
fi

# ==============================================================================
# VERIFICACIÓN FINAL DE LIMPIEZA
# ==============================================================================
if [ -d "/etc/ally-native-control" ] || [ -d "$HOME/.local/share/plasma/plasmoids/org.ally.nativecontrol" ]; then
    ERR_CLEAN=$(msg "Algunos archivos no pudieron eliminarse. Ejecuta el script desde la terminal." "Some files could not be removed. Run the script from the terminal.")
    echo "$ERR_CLEAN"
    zenity --error --title="Ally Native Control" --text="$ERR_CLEAN" --width=400 2>/dev/null || true
    exit 1
fi

DONE_MSG=$(msg "¡Desinstalación completa! Ally Native Control ha sido eliminado." "Uninstallation complete! Ally Native Control has been removed.")
echo "$DONE_MSG"
zenity --info --title="Ally Native Control" --text="$DONE_MSG" --width=360 2>/dev/null || true
