#!/usr/bin/env python3
import contextlib
import fcntl
import glob
import grp
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import struct
import select
import re
import copy
import stat
import collections

CONFIG_SISTEMA = "/etc/ally-native-control.json"
RUN_DIR = "/run/ally-native-control"
CACHE_TRAMO_FILE = f"{RUN_DIR}/ally_temp_tramo"
CACHE_TICK_FILE = f"{RUN_DIR}/ally_rgb_tick_cache"
ALERTA_FLAG_FILE = f"{RUN_DIR}/alerta_termica"
MODO_ACTUAL = "desktop"
JUEGO_ACTIVO_ID = None
MAX_PERFILES_JUEGO = 2000
ULTIMA_ACCION_MANUAL = 0.0
DEMONIO_ACTIVO = True
SOCKET_PATH = "/run/ally-native-control.sock"
LIVE_STATE_RUN = os.path.join(RUN_DIR, "live_state.json")
GRACIA_MANUAL_SEG = 3.0
CMD_LOCK = threading.Lock()
ALERTA_TERMICA_ACTIVA = False
SEGUNDOS_SOBRE_90 = 0
ESPERAR_ENFRIAMIENTO_MANUAL = False
SNAPSHOT_PRE_ALERTA = {}
SLEEP_FIN_MONOTONIC = None
SLEEP_ACCION_FIN = "suspend"
MODO_DESCARGA_ACTIVO = False
DESCARGA_ACCION_FIN = "suspend"
PANTALLA_APAGADA_ACTUAL = False
ULTIMO_VISTAZO_TS = 0.0
BACKLIGHT_PREVIO = {}
INHIBIT_DESCARGA_PROC = None
DESCARGA_CONTEO_VACIO = 0
MODO_VIAJE_ACTIVO = False
_VIAJE_DESCONECTADO_CONTEO = 0
_RGB_LOCK = threading.RLock()
_HIDRAW_RGB_CACHE = None
_PREV_RGB_INO = None
_TACTIL_ID_CACHE = None
_TACTIL_BUSCADO = False
TACTIL_OVERLAY_STEAM = False
_HWMON_CACHE = {}
_VIBRACION_CACHE = None
_NODO_GPU_CACHE = None
_RUTA_CARGADOR_CACHE = None


HW_SALUD = {
    "tdp": "ok",          # "ok" | "alerta" | "reparando" | "error"
    "fan": "ok",
    "rgb": "ok",
}
HW_INTENTOS = {"tdp": 0, "fan": 0, "rgb": 0}
_SALUD_LOCK = threading.Lock()
SUSPENDIENDO_SISTEMA = False

GENERACION_HW = 0
def aplicar_hardware_async():
    global GENERACION_HW
    GENERACION_HW += 1
    gen_objetivo = GENERACION_HW

    def _worker():
        if gen_objetivo != GENERACION_HW:
            return
        with CMD_LOCK:
            if gen_objetivo != GENERACION_HW:
                return
            restaurar_boot()

    threading.Thread(target=_worker, daemon=True).start()

COMANDOS_VALIDOS = {
    "estado", "perfil", "tdp", "boost", "bateria", "viaje", "smt", "gpu",
    "guardar_curva", "auto", "ambos", "cpu_fan", "gpu_fan",
    "rgb", "rgb_live", "rgb_tick", "sync_modos", "auto_ac_bat", "aplicar_modo",
    "boot", "vibracion", "tactil", "ayuda", "set_juego_activo", "toggle_perfil_juego",
    "borrar_perfil_juego", "limpiar_huerfanos", "sonido_ui", "proteccion_termica",
    "sleep_timer", "forzar_cierre_juego", "modo_descarga", "reparar_hw",
    "exportar_backup", "importar_backup", "doctor", "logs"
}


CLAVES_PERFIL = (
    "tdp_manual", "tdp", "tdp_boost", "perfil", "boost",
    "bateria_80", "smt", "gpu_manual", "gpu_max",
    "rgb_modo", "rgb", "rgb_brillo", "rgb_vel", "rgb_activo",
    "modo_fan", "fan_pct", "vincular_fans", "cpu_pct", "gpu_pct", "curva",
    "vib_pct", "vib_activa"
)

CLAVES_JUEGO = (
    "tdp_manual", "tdp", "tdp_boost", "perfil", "boost",
    "smt", "gpu_manual", "gpu_max",
    "modo_fan", "fan_pct", "vincular_fans", "cpu_pct", "gpu_pct", "curva",
    "vib_pct", "vib_activa", "tactil"
)



def detectar_hardware():
    try:
        with open("/sys/devices/virtual/dmi/id/product_name", "r") as f:
            prod = f.read().strip()
    except Exception:
        prod = ""

    if "Xbox Ally X" in prod or "RC73XA" in prod:
        return {"modelo": "Xbox Ally X Native Control", "soporta_rgb": False}
    elif "Xbox Ally" in prod or "RC73" in prod:
        return {"modelo": "Xbox Ally Native Control", "soporta_rgb": False}
    elif "Ally X" in prod or "RC72" in prod:
        return {"modelo": "Ally X Native Control", "soporta_rgb": True}
    elif "Ally" in prod or "RC71" in prod:
        return {"modelo": "Ally Native Control", "soporta_rgb": True}
    return {"modelo": "Ally X Native Control", "soporta_rgb": True}


HW_INFO = detectar_hardware()


def detectar_modelo():
    return HW_INFO["modelo"]


def soporta_rgb():
    return HW_INFO["soporta_rgb"]


TACTIL_RAM_FILE = "/run/ally-native-control/tactil_juego_ram"

def _leer_tactil_ram():
    try:
        if os.path.exists(TACTIL_RAM_FILE):
            v = open(TACTIL_RAM_FILE, "r").read().strip()
            if v in ("0", "1"):
                return v == "1"
    except Exception:
        pass
    return None

def _escribir_tactil_ram(val):
    try:
        if val is None:
            if os.path.exists(TACTIL_RAM_FILE):
                os.remove(TACTIL_RAM_FILE)
        else:
            os.makedirs(os.path.dirname(TACTIL_RAM_FILE), exist_ok=True)
            with open(TACTIL_RAM_FILE, "w") as f:
                f.write("1" if val else "0")
    except Exception:
        pass


def soporta_vibracion():
    global _VIBRACION_CACHE
    if _VIBRACION_CACHE is not None:
        return _VIBRACION_CACHE
    for inp in glob.glob("/sys/class/input/event*"):
        uevent = leer_texto(os.path.join(inp, "device", "uevent")).upper()
        if "00000B05" in uevent:
            _VIBRACION_CACHE = True
            return True
    _VIBRACION_CACHE = False
    return False

def detectar_dispositivo_tactil():
    global _TACTIL_ID_CACHE, _TACTIL_BUSCADO
    if _TACTIL_BUSCADO:
        return _TACTIL_ID_CACHE
    _TACTIL_BUSCADO = True
    drv_dir = "/sys/bus/i2c/drivers/i2c_hid_acpi"
    if not os.path.isdir(drv_dir):
        return None
    for entry in sorted(os.listdir(drv_dir)):
        if not entry.startswith("i2c-"):
            continue
        dev_path = os.path.join(drv_dir, entry)
        if not os.path.isdir(dev_path):
            continue
        # Verificar que tenga un nodo input con capacidades multitouch (ABS_MT_POSITION_X -> bit 0x35)
        for inp in glob.glob(os.path.join(dev_path, "*", "input", "input*")):
            abs_cap = leer_texto(os.path.join(inp, "capabilities", "abs"))
            nombre = leer_texto(os.path.join(inp, "name")).lower()
            if abs_cap and ("touch" in nombre or "elan" in nombre or "nvtk" in nombre or "goodix" in nombre):
                _TACTIL_ID_CACHE = entry
                return entry
    return None

def soporta_tactil():
    return detectar_dispositivo_tactil() is not None

def tactil_hardware_activo():
    dev_id = detectar_dispositivo_tactil()
    if not dev_id:
        return True
    return os.path.exists(os.path.join("/sys/bus/i2c/drivers/i2c_hid_acpi", dev_id))

def _aplicar_tactil_hw(habilitar):
    dev_id = detectar_dispositivo_tactil()
    if not dev_id:
        return
    drv_dir = "/sys/bus/i2c/drivers/i2c_hid_acpi"
    enlazado = os.path.exists(os.path.join(drv_dir, dev_id))
    if habilitar and not enlazado:
        try:
            with open(os.path.join(drv_dir, "bind"), "w") as f:
                f.write(dev_id)
        except Exception:
            pass
    elif not habilitar and enlazado:
        try:
            with open(os.path.join(drv_dir, "unbind"), "w") as f:
                f.write(dev_id)
        except Exception:
            pass


def sincronizar_tactil_efectivo(est=None):
    if not soporta_tactil():
        return
    # Reglas de seguridad: SIEMPRE activo en desktop, suspension, sin juego o con overlay Steam abierto
    if MODO_ACTUAL != "game" or SUSPENDIENDO_SISTEMA or not JUEGO_ACTIVO_ID or TACTIL_OVERLAY_STEAM:
        _aplicar_tactil_hw(True)
        return
    st = resolver_config_efectiva(est)
    _aplicar_tactil_hw(bool(st.get("tactil", True)))


def ajustar_tactil(valor):
    habilitar = str(valor).strip() == "1"
    if not habilitar and (MODO_ACTUAL != "game" or not JUEGO_ACTIVO_ID):
        habilitar = True
    est = cargar_estado_sistema()
    pj = obtener_perfil_juego_activo(est)
    if pj is not None and JUEGO_ACTIVO_ID:
        pj["tactil"] = habilitar
        pj["ultimo_uso"] = int(time.time())
        escribir_json_atomico(CONFIG_SISTEMA, est)
        _escribir_tactil_ram(None)
    elif JUEGO_ACTIVO_ID:
        _escribir_tactil_ram(habilitar)
    else:
        _escribir_tactil_ram(None)
    sincronizar_tactil_efectivo(est)
    volcar_estado_vivo_ram()


def leer_texto(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""

def leer_entero(ruta, defecto=0):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except Exception:
        return defecto




_FF_LOCK = threading.Lock()
_FF_ACTIVOS = []
_FF_TIMER = None

def _detener_y_cerrar_ff():
    global _FF_ACTIVOS
    lista, _FF_ACTIVOS = _FF_ACTIVOS, []
    for f_dev, e_id in lista:
        try:
            f_dev.write(struct.pack("@llHHi", 0, 0, 0x15, e_id, 0))
            fcntl.ioctl(f_dev, 0x40044581, e_id)
        except Exception:
            pass
        finally:
            try:
                f_dev.close()
            except Exception:
                pass

def emitir_pulso_vibracion(pct=100):
    global _FF_ACTIVOS, _FF_TIMER
    es_daemon = "--daemon" in sys.argv
    with _FF_LOCK:
        if _FF_TIMER is not None:
            _FF_TIMER.cancel()
            _FF_TIMER = None
        _detener_y_cerrar_ff()

        EVIOCGBIT_FF = 0x80104535
        fuerza = max(0x1800, min(0xFFFF, int(0xFFFF * int(pct) / 100)))
        nuevos = []

        for ev in sorted(glob.glob("/dev/input/event*")):
            try:
                fd = open(ev, "rb+", buffering=0)
                try:
                    buf = bytearray(16)
                    fcntl.ioctl(fd, EVIOCGBIT_FF, buf)
                    if any(buf):
                        buf_eff = bytearray(struct.pack("@HhHHHHHHH28x", 0x50, -1, 0, 0, 0, 160, 0, fuerza, fuerza))
                        fcntl.ioctl(fd, 0x40304580, buf_eff)
                        eff_id = struct.unpack("@Hh", buf_eff[:4])[1]
                        fd.write(struct.pack("@llHHi", 0, 0, 0x15, eff_id, 1))
                        nuevos.append((fd, eff_id))
                    else:
                        fd.close()
                except Exception:
                    try:
                        fd.close()
                    except Exception:
                        pass
            except Exception:
                pass

        _FF_ACTIVOS = nuevos
        if _FF_ACTIVOS:
            if es_daemon:
                def _auto_apagar():
                    with _FF_LOCK:
                        _detener_y_cerrar_ff()
                _FF_TIMER = threading.Timer(0.18, _auto_apagar)
                _FF_TIMER.daemon = True
                _FF_TIMER.start()
            else:
                time.sleep(0.18)
                _detener_y_cerrar_ff()


def ajustar_vibracion(pct, activa=True, probar="", guardar=True):
    pct = max(10, min(100, int(pct)))
    activa = bool(activa)

    if guardar:
        guardar_estado_sistema("vib_pct", pct)
        guardar_estado_sistema("vib_activa", activa)

    hw_val = 0 if not activa else round(pct * 64 / 100)

    for ruta_vib in glob.glob("/sys/bus/hid/devices/*0B05*/vibration_intensity"):
        dir_hid = os.path.dirname(ruta_vib)
        ruta_apply = os.path.join(dir_hid, "apply_all")
        try:
            objetivo_vib = f"{hw_val} {hw_val}"
            if leer_texto(ruta_vib) != objetivo_vib:
                with open(ruta_vib, "w") as f:
                    f.write(f"{objetivo_vib}\n")
                if os.path.exists(ruta_apply):
                    with open(ruta_apply, "w") as fa:
                        fa.write("1\n")
        except Exception:
            pass

    if activa and probar:
        threading.Thread(target=emitir_pulso_vibracion, args=(pct,), daemon=True).start()




def buscar_hwmon(nombre_objetivo):
    ruta_cache = _HWMON_CACHE.get(nombre_objetivo)
    if ruta_cache and os.path.isdir(ruta_cache):
        return ruta_cache
    for ruta in glob.glob("/sys/class/hwmon/hwmon*"):
        if leer_texto(os.path.join(ruta, "name")) == nombre_objetivo:
            _HWMON_CACHE[nombre_objetivo] = ruta
            return ruta
    return None

def buscar_nodo_gpu():
    global _NODO_GPU_CACHE
    if _NODO_GPU_CACHE and os.path.isdir(_NODO_GPU_CACHE):
        return _NODO_GPU_CACHE
    for d in sorted(glob.glob("/sys/class/drm/card*/device")):
        if os.path.exists(os.path.join(d, "pp_od_clk_voltage")) or os.path.exists(os.path.join(d, "power_dpm_force_performance_level")):
            _NODO_GPU_CACHE = d
            return d
    return None

def cargador_conectado():
    global _RUTA_CARGADOR_CACHE
    if _RUTA_CARGADOR_CACHE and os.path.exists(_RUTA_CARGADOR_CACHE):
        return leer_entero(_RUTA_CARGADOR_CACHE, 0) == 1
    for ps in glob.glob("/sys/class/power_supply/*"):
        if leer_texto(os.path.join(ps, "type")) == "Mains":
            ruta_online = os.path.join(ps, "online")
            if os.path.exists(ruta_online):
                _RUTA_CARGADOR_CACHE = ruta_online
                return leer_entero(ruta_online, 0) == 1
    return False



def leer_temp_apu():
    for sensor in ("amdgpu", "k10temp"):
        carpeta = buscar_hwmon(sensor)
        if carpeta:
            try:
                with open(os.path.join(carpeta, "temp1_input"), "r") as f:
                    val = int(int(f.read().strip()) / 1000)
                    if val > 0:
                        return val
            except Exception:
                pass
    return 0



def leer_estado():
    datos = {
        "modelo": detectar_modelo(),
        "soporta_rgb": soporta_rgb(),
        "cpu_rpm": 0,
        "gpu_rpm": 0,
        "temp": 0,
        "watts": "0.0",
        "ac_conectado": cargador_conectado()
    }
    carpeta_asus = buscar_hwmon("asus")
    if carpeta_asus:
        for num in ("1", "2"):
            try:
                with open(os.path.join(carpeta_asus, f"fan{num}_label"), "r") as f:
                    label = f.read().strip()
                with open(os.path.join(carpeta_asus, f"fan{num}_input"), "r") as f:
                    rpm = int(f.read().strip())
                if label == "cpu_fan":
                    datos["cpu_rpm"] = rpm
                elif label == "gpu_fan":
                    datos["gpu_rpm"] = rpm
            except Exception:
                pass

    datos["temp"] = leer_temp_apu()

    carpeta_gpu = buscar_hwmon("amdgpu")
    if carpeta_gpu:
        try:
            with open(os.path.join(carpeta_gpu, "power1_average"), "r") as f:
                uw = int(f.read().strip())
                datos["watts"] = f"{uw / 1000000.0:.1f}"
        except Exception:
            pass

    try:
        with open("/sys/firmware/acpi/platform_profile", "r") as f:
            perfil_str = f.read().strip()
        mapa_perfiles = {"low-power": 0, "quiet": 0, "balanced": 1, "performance": 2}
        if perfil_str in mapa_perfiles:
            datos["perfil"] = mapa_perfiles[perfil_str]
    except Exception:
        pass

    datos["ac_conectado"] = cargador_conectado()
    try:
        with open("/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value", "r") as f:
            w_actual = int(f.read().strip())
            max_w = 30
            try:
                with open("/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value", "r") as fm:
                    max_hw = int(fm.read().strip())
                    if max_hw > 0:
                        max_w = max_hw
            except Exception:
                pass
            datos["tdp"] = max(7, min(max_w, w_actual))
    except Exception:
        pass

    try:
        with open("/sys/devices/system/cpu/cpufreq/boost", "r") as f:
            datos["boost"] = (f.read().strip() == "1")
    except Exception:
        pass

    try:
        with open(_ruta_umbral_bateria(), "r") as f:
            datos["bateria_80"] = (int(f.read().strip()) <= 85)
    except Exception:
        pass


    try:
        with open("/sys/devices/system/cpu/smt/control", "r") as f:
            smt_val = f.read().strip()
            datos["smt_soporta"] = (smt_val != "notsupported")
            datos["smt"] = (smt_val == "on")
    except Exception:
        datos["smt_soporta"] = False

    min_g, max_g = leer_rango_gpu()
    datos["gpu_min_mhz"] = min_g
    datos["gpu_max_mhz"] = max_g


    if os.path.exists(CONFIG_SISTEMA):
        try:
            cfg = cargar_estado_sistema()
            sync = cfg.get("sync_modos", True)
            datos["sync_modos"] = sync
            datos["proteccion_termica"] = bool(cfg.get("proteccion_termica", True))
            datos["alerta_termica_activa"] = bool(ALERTA_TERMICA_ACTIVA)
            rem_sleep = max(0, int(SLEEP_FIN_MONOTONIC - time.monotonic())) if SLEEP_FIN_MONOTONIC is not None else 0
            datos["sleep_activo"] = (SLEEP_FIN_MONOTONIC is not None and rem_sleep > 0)
            datos["sleep_restante_seg"] = rem_sleep
            datos["sleep_accion"] = SLEEP_ACCION_FIN if datos["sleep_activo"] else "suspend"
            datos["modo_descarga"] = bool(MODO_DESCARGA_ACTIVO)
            datos["modo_viaje"] = bool(MODO_VIAJE_ACTIVO)
            datos["descarga_accion_fin"] = str(DESCARGA_ACCION_FIN)
            datos["juego_activo_id"] = JUEGO_ACTIVO_ID or ""
            pj = cfg.get("perfiles_juego", {}).get(JUEGO_ACTIVO_ID) if JUEGO_ACTIVO_ID else None
            datos["juego_tiene_perfil"] = isinstance(pj, dict)
            datos["juego_perfil_activo"] = bool(pj.get("activo", False)) if isinstance(pj, dict) else False

            fuente = resolver_config_efectiva(cfg)
            for k in CLAVES_PERFIL:
                if k in fuente:
                    datos[k] = fuente[k]
            if "tdp" in datos:
                tdp_max_hw = datos.get("tdp_max", 30)
                max_w_ui = tdp_max_hw if (datos["ac_conectado"] or tdp_max_hw > 30) else 25
                datos["tdp"] = max(7, min(max_w_ui, int(datos["tdp"])))
        except Exception:
            pass


    print(json.dumps(datos))


def cambiar_modo(carpeta, modo):
    valor = "1" if modo == "manual" else "2"
    for pwm in ("pwm1_enable", "pwm2_enable"):
        ruta = os.path.join(carpeta, pwm)
        if os.path.exists(ruta):
            with open(ruta, "w") as f:
                f.write(valor)


def _escribir_puntos_canal(carpeta, canal, lista_porcentajes):
    temps_validas = range(30, 105, 10)
    for idx, temp in enumerate(temps_validas, start=1):
        ruta_temp = os.path.join(carpeta, f"{canal}_auto_point{idx}_temp")
        if os.path.exists(ruta_temp):
            with open(ruta_temp, "w") as f:
                f.write(str(temp))
    for idx, pct in enumerate(lista_porcentajes, start=1):
        valor_pwm = str(int(max(0, min(100, int(pct))) * 2.55))
        ruta_punto = os.path.join(carpeta, f"{canal}_auto_point{idx}_pwm")
        if os.path.exists(ruta_punto):
            with open(ruta_punto, "w") as f:
                f.write(valor_pwm)


def aplicar_puntos(carpeta, canales, lista_porcentajes):
    for canal in canales:
        _escribir_puntos_canal(carpeta, canal, lista_porcentajes)
    for canal in canales:
        ruta_enable = os.path.join(carpeta, f"{canal}_enable")
        if os.path.exists(ruta_enable):
            with open(ruta_enable, "w") as f:
                f.write("1")


def aplicar_puntos_separados(carpeta, puntos_cpu, puntos_gpu):
    # Escribir primero los 8 puntos de pwm1 y los 8 puntos de pwm2, luego activar ambos juntos
    _escribir_puntos_canal(carpeta, "pwm1", puntos_cpu)
    _escribir_puntos_canal(carpeta, "pwm2", puntos_gpu)
    for canal in ("pwm1", "pwm2"):
        ruta_enable = os.path.join(carpeta, f"{canal}_enable")
        if os.path.exists(ruta_enable):
            with open(ruta_enable, "w") as f:
                f.write("1")


def ajustar_tdp(watts, boost_pico=None):
    max_hw = 30
    try:
        with open("/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value", "r") as fx:
            val_hw = int(fx.read().strip())
            if val_hw > 0:
                max_hw = val_hw
    except Exception:
        pass
    w_configurado = max(7, min(max_hw, int(watts)))
    max_w = max_hw if (cargador_conectado() or max_hw > 30) else 25
    w = min(max_w, w_configurado)
    if boost_pico is None and os.path.exists(CONFIG_SISTEMA):
        try:
            with open(CONFIG_SISTEMA, "r") as f:
                boost_pico = bool(json.load(f).get("tdp_boost", False))
        except Exception:
            boost_pico = False
    usar_pico = bool(boost_pico) and (w >= 25)
    aplicar_perfil_energia("performance")
    base = "/sys/class/firmware-attributes/asus-armoury/attributes"
    for attr in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"):
        dir_attr = os.path.join(base, attr)
        ruta = os.path.join(dir_attr, "current_value")
        if os.path.exists(ruta):
            try:
                with open(os.path.join(dir_attr, "min_value"), "r") as fm:
                    min_hw = int(fm.read().strip())
                with open(os.path.join(dir_attr, "max_value"), "r") as fx:
                    max_hw = int(fx.read().strip())
                if attr != "ppt_pl1_spl" and usar_pico:
                    val_escribir = max_hw
                else:
                    val_escribir = max(min_hw, min(max_hw, w))
                with open(ruta, "w") as f:
                    f.write(str(val_escribir))
                time.sleep(0.015)
            except Exception:
                pass
    guardar_estado_sistema("tdp", w_configurado)
    guardar_estado_sistema("tdp_manual", True)
    guardar_estado_sistema("tdp_boost", bool(boost_pico) and (w_configurado >= 25))
    guardar_estado_sistema("perfil", 2)



def aplicar_perfil_energia(perfil_kernel):
    equivalencia_demon = {
        "low-power": "power-saver",
        "balanced": "balanced",
        "performance": "performance",
    }
    perfil_demon = equivalencia_demon.get(perfil_kernel)
    if perfil_demon and shutil.which("powerprofilesctl"):
        try:
            subprocess.run(["powerprofilesctl", "set", perfil_demon],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5)
        except Exception:
            pass
    ruta_perfil = "/sys/firmware/acpi/platform_profile"
    if os.path.exists(ruta_perfil):
        try:
            with open(ruta_perfil, "w") as archivo:
                archivo.write(perfil_kernel)
        except Exception:
            pass


def ajustar_boost(activo):
    ruta = "/sys/devices/system/cpu/cpufreq/boost"
    if os.path.exists(ruta):
        try:
            with open(ruta, "w") as f:
                f.write("1" if activo == "1" else "0")
        except Exception:
            pass
    guardar_estado_sistema("boost", activo == "1")


def _ruta_umbral_bateria():
    rutas = sorted(glob.glob("/sys/class/power_supply/BAT*/charge_control_end_threshold"))
    return rutas[0] if rutas else "/sys/class/power_supply/BAT0/charge_control_end_threshold"

def ajustar_bateria(limite_80):
    global MODO_VIAJE_ACTIVO, _VIAJE_DESCONECTADO_CONTEO
    MODO_VIAJE_ACTIVO = False
    _VIAJE_DESCONECTADO_CONTEO = 0
    ruta = _ruta_umbral_bateria()
    objetivo_bat = "80" if limite_80 == "1" else "100"
    if os.path.exists(ruta):
        try:
            if leer_texto(ruta) != objetivo_bat:
                with open(ruta, "w") as f:
                    f.write(objetivo_bat)
        except Exception:
            pass
    guardar_estado_sistema("bateria_80", limite_80 == "1")
    volcar_estado_vivo_ram()

def ajustar_modo_viaje(activo):
    global MODO_VIAJE_ACTIVO, _VIAJE_DESCONECTADO_CONTEO
    est = cargar_estado_sistema()
    if not est.get("bateria_80", True) or (activo == "1" and not cargador_conectado()):
        MODO_VIAJE_ACTIVO = False
        _VIAJE_DESCONECTADO_CONTEO = 0
        volcar_estado_vivo_ram()
        return
    activar = activo == "1"
    ruta = _ruta_umbral_bateria()
    if activar:
        MODO_VIAJE_ACTIVO = True
        _VIAJE_DESCONECTADO_CONTEO = 0
        if os.path.exists(ruta):
            try:
                with open(ruta, "w") as f:
                    f.write("100")
            except Exception:
                pass
    else:
        MODO_VIAJE_ACTIVO = False
        _VIAJE_DESCONECTADO_CONTEO = 0
        if os.path.exists(ruta):
            try:
                with open(ruta, "w") as f:
                    f.write("80")
            except Exception:
                pass
    volcar_estado_vivo_ram()



def leer_rango_gpu():
    nodo = buscar_nodo_gpu()
    if not nodo:
        return 800, 2700
    ruta_od = os.path.join(nodo, "pp_od_clk_voltage")
    min_mhz, max_mhz = 800, 2700
    try:
        with open(ruta_od, "r") as f:
            en_rango = False
            for linea in f:
                s = linea.strip()
                if s.startswith("OD_RANGE:"):
                    en_rango = True
                elif en_rango and s.startswith("SCLK:"):
                    partes = s.replace("MHz", "").split()
                    min_mhz = int(partes[1])
                    max_mhz = int(partes[2])
                    break
    except Exception:
        pass
    return min_mhz, max_mhz


def ajustar_smt(activo):
    ruta = "/sys/devices/system/cpu/smt/control"
    if os.path.exists(ruta):
        try:
            with open(ruta, "r") as f:
                if f.read().strip() == "notsupported":
                    return
            with open(ruta, "w") as f:
                f.write("on" if activo == "1" else "off")
        except Exception:
            pass
    guardar_estado_sistema("smt", activo == "1")


def ajustar_gpu(manual, mhz=None):
    nodo = buscar_nodo_gpu()
    min_g, max_g = leer_rango_gpu()
    mhz_limpio = max(min_g, min(max_g, int(mhz))) if mhz is not None else max_g
    if nodo:
        ruta_dpm = os.path.join(nodo, "power_dpm_force_performance_level")
        ruta_od = os.path.join(nodo, "pp_od_clk_voltage")
        try:
            if not manual:
                if os.path.exists(ruta_od):
                    with open(ruta_od, "w") as f:
                        f.write("r\n")
                    with open(ruta_od, "w") as f:
                        f.write("c\n")
                if os.path.exists(ruta_dpm):
                    with open(ruta_dpm, "w") as f:
                        f.write("auto")
            else:
                if os.path.exists(ruta_dpm):
                    with open(ruta_dpm, "w") as f:
                        f.write("manual")
                if os.path.exists(ruta_od):
                    with open(ruta_od, "w") as f:
                        f.write(f"s 1 {mhz_limpio}\n")
                    with open(ruta_od, "w") as f:
                        f.write("c\n")
        except Exception:
            pass
    guardar_estado_sistema("gpu_manual", bool(manual))
    if mhz is not None:
        guardar_estado_sistema("gpu_max", mhz_limpio)



def ajustar_perfil(indice):
    idx = int(indice) if 0 <= int(indice) <= 2 else 1
    nombres = ("low-power", "balanced", "performance")
    en_ac = cargador_conectado()
    base = "/sys/class/firmware-attributes/asus-armoury/attributes"
    max_spl = 30
    try:
        with open(os.path.join(base, "ppt_pl1_spl/max_value"), "r") as fm:
            v_max = int(fm.read().strip())
            if v_max > 0:
                max_spl = max(30, min(65, v_max))
    except Exception:
        pass
    turbo_ac = (max_spl, min(65, max_spl + 5), min(65, max_spl + 15))
    # Valores oficiales ASUS ROG Ally / Ally X: (SPL, SPPT, FPPT)
    limites_asus = (
        (13, 17, 20),                                 # 0: Ahorro (Silent)
        (17, 20, 25),                                 # 1: Equilibrado (Performance)
        turbo_ac if en_ac else (25, 30, 35)           # 2: Rendimiento (Turbo 30W/35W AC / 25W Bat)
    )

    aplicar_perfil_energia(nombres[idx])
    spl, sppt, fppt = limites_asus[idx]
    for attr, val in (("ppt_pl1_spl", spl), ("ppt_pl2_sppt", sppt), ("ppt_pl3_fppt", fppt)):
        ruta_w = os.path.join(base, attr, "current_value")
        if os.path.exists(ruta_w):
            try:
                with open(ruta_w, "w") as f:
                    f.write(str(val))
                time.sleep(0.015)
            except Exception:
                pass
    guardar_estado_sistema("perfil", idx)
    guardar_estado_sistema("tdp_manual", False)
    guardar_estado_sistema("tdp", spl)



def obtener_perfil_juego_activo(estado):
    if MODO_ACTUAL != "game" or not JUEGO_ACTIVO_ID:
        return None
    pj = estado.get("perfiles_juego", {}).get(JUEGO_ACTIVO_ID)
    if isinstance(pj, dict) and pj.get("activo", False):
        return pj
    return None

_CFG_CACHE = None
_CFG_MTIME_NS = -1
_ULTIMO_LIVE_STATE = None

def cargar_estado_sistema():
    global _CFG_CACHE, _CFG_MTIME_NS
    datos = {}
    try:
        mtime = os.stat(CONFIG_SISTEMA).st_mtime_ns
        if _CFG_CACHE is not None and mtime == _CFG_MTIME_NS:
            datos = copy.deepcopy(_CFG_CACHE)
        else:
            with open(CONFIG_SISTEMA, "r", encoding="utf-8") as f:
                leido = json.load(f)
                if isinstance(leido, dict):
                    _CFG_CACHE = copy.deepcopy(leido)
                    _CFG_MTIME_NS = mtime
                    datos = copy.deepcopy(leido)
    except Exception:
        datos = {}

    if not isinstance(datos.get("perfiles_modo"), dict):
        datos["perfiles_modo"] = {}
    if not isinstance(datos["perfiles_modo"].get("desktop"), dict):
        datos["perfiles_modo"]["desktop"] = {}
    if not isinstance(datos["perfiles_modo"].get("game"), dict):
        datos["perfiles_modo"]["game"] = {}
    if not isinstance(datos.get("perfiles_juego"), dict):
        datos["perfiles_juego"] = {}
    if not isinstance(datos.get("auto_ac_bat"), bool):
        datos["auto_ac_bat"] = False

    if not isinstance(datos.get("perfiles_energia_idle"), dict):
        datos["perfiles_energia_idle"] = {}
    for m_key in ("desktop", "game"):
        if not isinstance(datos["perfiles_energia_idle"].get(m_key), dict):
            datos["perfiles_energia_idle"][m_key] = {}
        base_m = {k: copy.deepcopy(datos["perfiles_modo"][m_key][k]) for k in CLAVES_PERFIL if k in datos["perfiles_modo"][m_key]}
        if not base_m:
            base_m = {k: copy.deepcopy(datos[k]) for k in CLAVES_PERFIL if k in datos}
        if not isinstance(datos["perfiles_energia_idle"][m_key].get("ac"), dict) or not datos["perfiles_energia_idle"][m_key]["ac"]:
            datos["perfiles_energia_idle"][m_key]["ac"] = copy.deepcopy(base_m)
        if not isinstance(datos["perfiles_energia_idle"][m_key].get("bateria"), dict) or not datos["perfiles_energia_idle"][m_key]["bateria"]:
            bat_def = copy.deepcopy(base_m)
            if bat_def:
                bat_def["tdp"] = 12
                bat_def["tdp_manual"] = True
                bat_def["tdp_boost"] = False
                bat_def["perfil"] = 0
                bat_def["boost"] = False
            datos["perfiles_energia_idle"][m_key]["bateria"] = bat_def

    return datos



_DIRS_CREADOS = set()

def escribir_json_atomico(ruta, datos, modo=0o644, compacto=False):
    global _CFG_CACHE, _CFG_MTIME_NS

    directorio = os.path.dirname(ruta)
    if directorio and directorio not in _DIRS_CREADOS:
        os.makedirs(directorio, exist_ok=True)
        _DIRS_CREADOS.add(directorio)

    tmp = f"{ruta}.tmp.{os.getpid()}"

    # Crea el archivo con los permisos exactos desde el inicio (evita os.chmod)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        if compacto:
            json.dump(datos, f, separators=(",", ":"))
        else:
            json.dump(datos, f, indent=2)

    os.replace(tmp, ruta)

    if ruta == CONFIG_SISTEMA and isinstance(datos, dict):
        _CFG_CACHE = dict(datos)
        try:
            _CFG_MTIME_NS = os.stat(CONFIG_SISTEMA).st_mtime_ns
        except Exception:
            pass



_CACHE_RUTAS_HW = {}
_CACHE_GPU_LIMITES = None
_PREV_CPU_STAT = None

def leer_telemetrias_vivo_ram():
    global _PREV_CPU_STAT, _CACHE_GPU_LIMITES
    res = {
        "cpu_mhz": 0, "gpu_mhz": 0, "cpu_uso": 0, "gpu_uso": 0,
        "cpu_rpm": 0, "gpu_rpm": 0, "temp": 0, "watts": "0.0",
        "ac_conectado": cargador_conectado(),
        "bat_pct": 100, "bat_watts": "0.0", "bat_tiempo": "AC",
        "gpu_min_mhz": 800, "gpu_max_mhz": 2700,
    }
    try:
        # 1. Descubrir rutas hwmon y BAT una sola vez
        if not _CACHE_RUTAS_HW:
            for h in glob.glob("/sys/class/hwmon/hwmon*"):
                n_file = os.path.join(h, "name")
                if not os.path.exists(n_file):
                    continue
                with open(n_file, "r") as f:
                    nom = f.read().strip()
                if nom == "asus":
                    _CACHE_RUTAS_HW["asus"] = h
                elif nom == "k10temp":
                    _CACHE_RUTAS_HW["k10temp"] = h
                elif nom == "amdgpu":
                    _CACHE_RUTAS_HW["amdgpu"] = h
            for b in glob.glob("/sys/class/power_supply/*"):
                t_file = os.path.join(b, "type")
                if os.path.exists(t_file):
                    with open(t_file, "r") as f:
                        if f.read().strip() == "Battery":
                            _CACHE_RUTAS_HW["bat"] = b
                            break

        # 2. Ventiladores ASUS
        h_asus = _CACHE_RUTAS_HW.get("asus")
        if h_asus:
            for n in (1, 2):
                lbl_f = os.path.join(h_asus, f"fan{n}_label")
                inp_f = os.path.join(h_asus, f"fan{n}_input")
                if os.path.exists(lbl_f) and os.path.exists(inp_f):
                    with open(lbl_f, "r") as f:
                        lbl = f.read().strip()
                    with open(inp_f, "r") as f:
                        rpm = int(f.read().strip() or 0)
                    if lbl == "cpu_fan":
                        res["cpu_rpm"] = rpm
                    elif lbl == "gpu_fan":
                        res["gpu_rpm"] = rpm

        # 3. Temperatura, Vatios y GPU (amdgpu / k10temp)
        h_gpu = _CACHE_RUTAS_HW.get("amdgpu")
        if h_gpu:
            t_f = os.path.join(h_gpu, "temp1_input")
            if os.path.exists(t_f):
                with open(t_f, "r") as f:
                    res["temp"] = int(f.read().strip()) // 1000
            for p_nom in ("power1_input", "power1_average"):
                p_f = os.path.join(h_gpu, p_nom)
                if os.path.exists(p_f):
                    with open(p_f, "r") as f:
                        uw = int(f.read().strip() or 0)
                    if uw > 0:
                        res["watts"] = f"{uw // 1000000}.{(uw % 1000000) // 100000}"
                        break
            f_in = os.path.join(h_gpu, "freq1_input")
            if os.path.exists(f_in):
                with open(f_in, "r") as f:
                    res["gpu_mhz"] = int(f.read().strip() or 0) // 1000000
            busy_f = os.path.join(h_gpu, "device", "gpu_busy_percent")
            if os.path.exists(busy_f):
                with open(busy_f, "r") as f:
                    res["gpu_uso"] = int(f.read().strip() or 0)

            # Límites dinámicos de GPU (800-2700 en Ally/Ally X, 800-2900 en Xbox Ally X, etc.)
            if _CACHE_GPU_LIMITES is None:
                pp_dpm = os.path.join(h_gpu, "device", "pp_dpm_sclk")
                if os.path.exists(pp_dpm):
                    with open(pp_dpm, "r") as f:
                        mhz_vals = []
                        for linea in f:
                            for tok in linea.split():
                                if tok.endswith("Mhz") or tok.endswith("MHz"):
                                    mhz_vals.append(int(tok[:-3]))
                        if mhz_vals:
                            _CACHE_GPU_LIMITES = (min(mhz_vals), max(mhz_vals))
            if _CACHE_GPU_LIMITES:
                res["gpu_min_mhz"], res["gpu_max_mhz"] = _CACHE_GPU_LIMITES

        if res["temp"] == 0 and _CACHE_RUTAS_HW.get("k10temp"):
            t_f = os.path.join(_CACHE_RUTAS_HW["k10temp"], "temp1_input")
            if os.path.exists(t_f):
                with open(t_f, "r") as f:
                    res["temp"] = int(f.read().strip()) // 1000

        # 4. CPU MHz y Uso %
        global _CACHE_CPU_FREQ_PATHS
        if "_CACHE_CPU_FREQ_PATHS" not in globals() or not _CACHE_CPU_FREQ_PATHS:
            _CACHE_CPU_FREQ_PATHS = glob.glob("/sys/devices/system/cpu/cpufreq/policy[0-9]*/scaling_cur_freq")

        freqs = []
        for cf in _CACHE_CPU_FREQ_PATHS:
            try:
                with open(cf, "r") as f:
                    freqs.append(int(f.read().strip()))
            except Exception:
                pass

        if freqs:
            res["cpu_mhz"] = (sum(freqs) // len(freqs)) // 1000

        with open("/proc/stat", "r") as f:
            partes = [int(x) for x in f.readline().split()[1:9]]
        tot = sum(partes)
        act = tot - partes[3] - partes[4]
        if _PREV_CPU_STAT is not None:
            d_tot = tot - _PREV_CPU_STAT[0]
            d_act = act - _PREV_CPU_STAT[1]
            if d_tot > 0:
                res["cpu_uso"] = max(0, min(100, (d_act * 100) // d_tot))
        _PREV_CPU_STAT = (tot, act)

        # 5. Batería
        b_dir = _CACHE_RUTAS_HW.get("bat")
        if b_dir:
            with open(os.path.join(b_dir, "capacity"), "r") as f:
                res["bat_pct"] = int(f.read().strip())
            b_stat = ""
            if os.path.exists(os.path.join(b_dir, "status")):
                with open(os.path.join(b_dir, "status"), "r") as f:
                    b_stat = f.read().strip()
            p_now, e_now = 0, 0
            if os.path.exists(os.path.join(b_dir, "power_now")):
                with open(os.path.join(b_dir, "power_now"), "r") as f:
                    p_now = int(f.read().strip() or 0)
            if os.path.exists(os.path.join(b_dir, "energy_now")):
                with open(os.path.join(b_dir, "energy_now"), "r") as f:
                    e_now = int(f.read().strip() or 0)
            if p_now > 100000:
                res["bat_watts"] = f"{p_now // 1000000}.{(p_now % 1000000) // 100000}"
                if b_stat == "Discharging" and e_now > 0:
                    mins = (e_now * 60) // p_now
                    res["bat_tiempo"] = f"{mins // 60}h {mins % 60}m"
                elif b_stat == "Charging":
                    res["bat_tiempo"] = ""
            elif b_stat == "Charging":
                res["bat_tiempo"] = ""
    except Exception:
        pass
    return res




_OSD_TIMER = None
_OSD_EVENTO_PENDIENTE = None
_OSD_LOCK = threading.Lock()
_OSD_SEQ = 0
_OSD_PAYLOAD_ACTUAL = None

def encolar_osd_perfil(tipo_evento, delay_seg=0.8):
    """
    Cola de 1 espacio (último gana). Evita spam si se pulsan varios botones seguidos
    o si el cargador PD renegocia. tipo_evento: 'cable' | 'juego' | 'modo'
    """
    global _OSD_TIMER, _OSD_EVENTO_PENDIENTE
    with _OSD_LOCK:
        if _OSD_EVENTO_PENDIENTE is None or tipo_evento in ("cable", "juego"):
            _OSD_EVENTO_PENDIENTE = tipo_evento
        if _OSD_TIMER is not None:
            _OSD_TIMER.cancel()
        _OSD_TIMER = threading.Timer(delay_seg, _despachar_osd_perfil)
        _OSD_TIMER.daemon = True
        _OSD_TIMER.start()

def _despachar_osd_perfil():
    global _OSD_TIMER, _OSD_EVENTO_PENDIENTE, _OSD_SEQ, _OSD_PAYLOAD_ACTUAL
    with _OSD_LOCK:
        evento = _OSD_EVENTO_PENDIENTE
        _OSD_EVENTO_PENDIENTE = None
        _OSD_TIMER = None
    if not evento:
        return
    try:
        est = cargar_estado_sistema()
        with _OSD_LOCK:
            _OSD_SEQ += 1
            seq = _OSD_SEQ
            _OSD_PAYLOAD_ACTUAL = {
                "seq": seq,
                "evento": evento,  # "cable" | "juego" | "modo"
                "en_ac": bool(cargador_conectado()),
                "juego_activo": bool(obtener_perfil_juego_activo(est) is not None),
                "modo_sync": bool(est.get("sync_modos", True)),
                "auto_ac_bat": bool(est.get("auto_ac_bat", False)),
            }
        volcar_estado_vivo_ram()
    except Exception:
        pass




_RAM_LOCK = threading.Lock()
def volcar_estado_vivo_ram():
    global _ULTIMO_LIVE_STATE
    with _RAM_LOCK:
        try:
            st_global = cargar_estado_sistema()
            cfg = resolver_config_efectiva()
            restante = max(0, int(round(SLEEP_FIN_MONOTONIC - time.monotonic()))) if SLEEP_FIN_MONOTONIC is not None else 0
            b_dir = _CACHE_RUTAS_HW.get("bat")
            bat_80 = False
            if b_dir:
                th_f = os.path.join(b_dir, "charge_control_end_threshold")
                if os.path.exists(th_f):
                    with open(th_f, "r") as fb:
                        bat_80 = (fb.read().strip() == "80")
            max_tdp_hw = 30
            p_max_f = "/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value"
            if os.path.exists(p_max_f):
                with open(p_max_f, "r") as fm:
                    vm = int(fm.read().strip())
                    if vm > 0:
                        max_tdp_hw = max(30, min(65, vm))

            datos = {
                "auto_ac_bat": bool(st_global.get("auto_ac_bat", False)),
                "juego_perfil_activo": bool(obtener_perfil_juego_activo(st_global) is not None),
                "sleep_activo": bool(SLEEP_FIN_MONOTONIC is not None and restante > 0),
                "sleep_restante_seg": restante,
                "sleep_accion": SLEEP_ACCION_FIN if (SLEEP_FIN_MONOTONIC is not None and restante > 0) else "suspend",
                "modo_descarga": bool(MODO_DESCARGA_ACTIVO),
                "descarga_accion_fin": DESCARGA_ACCION_FIN,
                "pantalla_apagada": bool(PANTALLA_APAGADA_ACTUAL),
                "hw_salud": dict(HW_SALUD),
                "hw_incompatible": all(v != "ok" for v in HW_SALUD.values()),
                "modo_viaje": bool(MODO_VIAJE_ACTIVO),
                "soporta_tactil": bool(soporta_tactil()),
                "tactil": bool(cfg.get("tactil", True)),
                "tactil_hw": bool(tactil_hardware_activo()),
                "modo_actual": str(MODO_ACTUAL or "desktop"),
                "juego_activo_id": str(JUEGO_ACTIVO_ID or ""),
                "tdp": int(cfg.get("tdp", 17) or 17),
                "tdp_max": max_tdp_hw,
                "tdp_manual": bool(cfg.get("tdp_manual", False)),
                "perfil": int(cfg.get("perfil", 1) if cfg.get("perfil") is not None else 1),
                "modo_fan": str(cfg.get("modo_fan", "auto") or "auto"),
                "fan_pct": int(cfg.get("fan_pct", 50) if cfg.get("fan_pct") is not None else 50),
                "cpu_pct": int(cfg.get("cpu_pct", 50) if cfg.get("cpu_pct") is not None else 50),
                "gpu_pct": int(cfg.get("gpu_pct", 50) if cfg.get("gpu_pct") is not None else 50),
                "vincular_fans": bool(cfg.get("vincular_fans", True)),
                "gpu_max": int(cfg.get("gpu_max", 2700) or 2700),
                "bateria_80": bat_80,
                "rgb_modo": str(cfg.get("rgb_modo", "static") or "static"),
                "rgb": list(cfg.get("rgb", [255, 0, 0]) or [255, 0, 0]),
                "rgb_brillo": int(cfg.get("rgb_brillo", 100) if cfg.get("rgb_brillo") is not None else 100),
                "rgb_vel": int(cfg.get("rgb_vel", 1) if cfg.get("rgb_vel") is not None else 1),
                "vib_pct": int(cfg.get("vib_pct", 100) if cfg.get("vib_pct") is not None else 100),
                "vib_activa": bool(cfg.get("vib_activa", True)),
                "tdp_boost": bool(cfg.get("tdp_boost", False)),
                "boost": bool(cfg.get("boost", True)),
                "curva": list(cfg.get("curva", [30, 35, 45, 55, 65, 75, 85, 95]) or [30, 35, 45, 55, 65, 75, 85, 95]),
                "sync_modos": bool(st_global.get("sync_modos", True)),
                "perfiles_modo": st_global.get("perfiles_modo", {}),
                "smt": bool(cfg.get("smt", True)),
                "gpu_manual": bool(cfg.get("gpu_manual", False)),
                "daemon_ok": True,
                "socket_ok": os.path.exists(SOCKET_PATH),
                "smt_soporta": os.path.exists("/sys/devices/system/cpu/smt/control"),
                "soporta_rgb": HW_INFO["soporta_rgb"],
                "soporta_vib": True,
                "hw_tdp": str(HW_SALUD.get("tdp", "ok")),
                "hw_fan": str(HW_SALUD.get("fan", "ok")),
                "hw_rgb": str(HW_SALUD.get("rgb", "ok")),
                "modelo": HW_INFO["modelo"],
                "soporta_rgb": HW_INFO["soporta_rgb"],
                "rgb_activo": bool(cfg.get("rgb_activo", True)),
                "alerta_termica_activa": bool(ALERTA_TERMICA_ACTIVA),
                "proteccion_termica": bool(st_global.get("proteccion_termica", True)),
                "sonido_ui": bool(st_global.get("sonido_ui", True)),
                "perfiles_juego": st_global.get("perfiles_juego", {}),
                "osd_perfil": dict(_OSD_PAYLOAD_ACTUAL) if _OSD_PAYLOAD_ACTUAL else None,
                **leer_telemetrias_vivo_ram(),
            }
            if datos == _ULTIMO_LIVE_STATE:
                return
            escribir_json_atomico(LIVE_STATE_RUN, datos, 0o644, compacto=True)
            _ULTIMO_LIVE_STATE = datos
        except Exception:
            pass




def verificar_salud_hardware(actualizar_ram=True):
    global _HIDRAW_RGB_CACHE, _VIBRACION_CACHE
    if SUSPENDIENDO_SISTEMA:
        return dict(HW_SALUD)

    # 1. TDP (asus-armoury)
    tdp_ok = os.path.exists("/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value")

    # 2. Ventiladores (hwmon asus_custom_fan_curve)
    fan_ok = buscar_hwmon("asus_custom_fan_curve") is not None

    # 3. RGB + Vibración
    with _RGB_LOCK:
        _HIDRAW_RGB_CACHE = None
        rgb_ok = (not soporta_rgb()) or (_obtener_hidraw_rgb() is not None)
    _VIBRACION_CACHE = None
    vib_ok = soporta_vibracion() or (len(glob.glob("/sys/bus/hid/devices/*0B05*/vibration_intensity")) > 0)
    rgb_vib_ok = rgb_ok if soporta_rgb() else vib_ok

    resultados = {"tdp": tdp_ok, "fan": fan_ok, "rgb": rgb_vib_ok}

    with _SALUD_LOCK:
        for sub, ok in resultados.items():
            if ok:
                HW_SALUD[sub] = "ok"
                HW_INTENTOS[sub] = 0
            elif HW_SALUD[sub] != "reparando":
                HW_SALUD[sub] = "error" if HW_INTENTOS[sub] >= 2 else "alerta"
    if actualizar_ram:
        volcar_estado_vivo_ram()
    return dict(HW_SALUD)


def _hilo_reparar_subsistema(sub):
    global _HIDRAW_RGB_CACHE, _VIBRACION_CACHE, _PREV_RGB_INO
    t_inicio = time.monotonic()

    try:
        if sub == "rgb":
            with _RGB_LOCK:
                _HIDRAW_RGB_CACHE = None
                _PREV_RGB_INO = None
            _VIBRACION_CACHE = None
            # Si sigue sin aparecer el hidraw, recargar hid_asus de forma segura
            if soporta_rgb() and _obtener_hidraw_rgb() is None:
                subprocess.run(["modprobe", "-r", "hid_asus"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.0, check=False)
                time.sleep(0.35)
                subprocess.run(["modprobe", "hid_asus"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.0, check=False)
                for _ in range(15):
                    if _obtener_hidraw_rgb() is not None:
                        break
                    time.sleep(0.2)
            with CMD_LOCK:
                est = cargar_estado_sistema()
                st = resolver_config_efectiva(est)
                if soporta_rgb():
                    rgb_vals = st.get("rgb", [0, 210, 255])
                    ajustar_rgb(
                        st.get("rgb_modo", "temp"),
                        rgb_vals[0], rgb_vals[1], rgb_vals[2],
                        st.get("rgb_brillo", 80),
                        st.get("rgb_activo", True),
                        st.get("rgb_vel", 2),
                    )
                ajustar_vibracion(st.get("vib_pct", 100), st.get("vib_activa", True), probar=False)

        elif sub == "fan":
            _HWMON_CACHE.pop("asus_custom_fan_curve", None)
            with CMD_LOCK:
                restaurar_boot()

        elif sub == "tdp":
            with CMD_LOCK:
                est = cargar_estado_sistema()
                st = resolver_config_efectiva(est)
                if st.get("tdp_manual", False):
                    ajustar_tdp(st.get("tdp", 17), st.get("tdp_boost", False))
                else:
                    ajustar_perfil(st.get("perfil", 1))
    except Exception:
        pass

    # Garantizar al menos 1.0s de giro mínimo visual
    transcurrido = time.monotonic() - t_inicio
    if transcurrido < 1.0:
        time.sleep(1.0 - transcurrido)

    with _SALUD_LOCK:
        HW_SALUD[sub] = "alerta"
    verificar_salud_hardware(actualizar_ram=True)


def guardar_estado_sistema(clave, valor):
    estado = cargar_estado_sistema()
    pj_activo = obtener_perfil_juego_activo(estado)

    # Prioridad 1: Perfil de juego activo en modo game
    if pj_activo is not None and clave in CLAVES_JUEGO:
        pj_activo[clave] = valor
        pj_activo["ultimo_uso"] = int(time.time())
        escribir_json_atomico(CONFIG_SISTEMA, estado)
        volcar_estado_vivo_ram()
        return

    # Prioridad 2: Auto AC/Batería activo (sin perfil de juego aplicado)
    if estado.get("auto_ac_bat", False) and clave in CLAVES_PERFIL:
        rama = "ac" if cargador_conectado() else "bateria"
        idle = estado["perfiles_energia_idle"]
        estado[clave] = valor
        if estado.get("sync_modos", False):
            idle["desktop"][rama][clave] = valor
            idle["game"][rama][clave] = valor
        else:
            t = "game" if MODO_ACTUAL == "game" else "desktop"
            idle[t][rama][clave] = valor
        escribir_json_atomico(CONFIG_SISTEMA, estado)
        volcar_estado_vivo_ram()
        return

    # Prioridad 3: Perfiles por modo tradicionales (Auto AC/Bat desactivado)
    perfiles = estado["perfiles_modo"]
    if estado.get("sync_modos", True):
        estado[clave] = valor
        if clave in CLAVES_PERFIL:
            perfiles["desktop"][clave] = valor
            perfiles["game"][clave] = valor
    else:
        t = "game" if MODO_ACTUAL == "game" else "desktop"
        if clave in CLAVES_PERFIL:
            perfiles[t][clave] = valor
        else:
            estado[clave] = valor

    escribir_json_atomico(CONFIG_SISTEMA, estado)
    volcar_estado_vivo_ram()


MODOS_HW_AURA = {
    "fijo": 0x00,
    "temp": 0x00,
    "bateria": 0x00,
    "hora": 0x00,
    "respiracion": 0x01,
    "ciclo": 0x02,
    "arcoiris": 0x03,
}

VELOCIDADES_AURA = {
    1: 0xE1,  # Lenta
    2: 0xEB,  # Media
    3: 0xF5,  # Rápida
}


def calibrar_color_mcu(r, g, b):
    r = max(0, min(255, int(r)))
    g = max(0, min(255, int(g)))
    b = max(0, min(255, int(b)))
    # Compensa la mayor luminancia de los LEDs verde y azul en el difusor de la ROG Ally
    g_cal = int(round(255.0 * ((g / 255.0) ** 1.35)))
    b_cal = int(round(255.0 * ((b / 255.0) ** 1.45)))
    if r > 180 and g < 60 and b < 60:
        g_cal = int(g_cal * 0.4)
        b_cal = 0
    return r, g_cal, b_cal


def _obtener_hidraw_rgb():
    global _HIDRAW_RGB_CACHE
    if _HIDRAW_RGB_CACHE and os.path.exists(_HIDRAW_RGB_CACHE):
        return _HIDRAW_RGB_CACHE
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(h, "device", "uevent"), "r") as f:
                uev = f.read()
            if "0003:00000B05:00001B4C" in uev or "0003:00000B05:00001ABE" in uev:
                # Filtrar SOLO la interfaz de control Aura (:1.2 / input2), nunca la del gamepad
                if "/input2" in uev or ":1.2" in uev:
                    dev = "/dev/" + os.path.basename(h)
                    if os.path.exists(dev):
                        _HIDRAW_RGB_CACHE = dev
                        return dev
        except Exception:
            pass
    return None


def _enviar_trama_hid(dev, pkt_init, pkt_color, pkt_apply, pkt_save, actualizar_energia):
    fd = os.open(dev, os.O_RDWR | os.O_NONBLOCK)
    try:
        if actualizar_energia:
            os.write(fd, pkt_init)
            time.sleep(0.015)
        os.write(fd, pkt_color)
        os.write(fd, pkt_apply)
        if actualizar_energia:
            time.sleep(0.010)
            os.write(fd, pkt_save)
    finally:
        os.close(fd)



def escribir_led_rgb(r, g, b, brillo_pct, modo_hw=0x00, vel=2, actualizar_energia=True):
    global _HIDRAW_RGB_CACHE
    if not soporta_rgb():
        return False
    pct = max(0, min(100, int(brillo_pct)))
    if MODO_DESCARGA_ACTIVO and pct > 0:
        return False

    with _RGB_LOCK:
        dev = _obtener_hidraw_rgb()
        if not dev:
            return False
        factor = pct / 100.0
        r_c, g_c, b_c = calibrar_color_mcu(r, g, b)
        r_out = int(round(r_c * factor))
        g_out = int(round(g_c * factor))
        b_out = int(round(b_c * factor))
        modo_efectivo = 0x00 if pct == 0 else modo_hw
        vel_byte = VELOCIDADES_AURA.get(int(vel), 0xE0)

        pkt_init = bytearray(64)
        pkt_init[:15] = b"\x5AASUS Tech.Inc."

        pkt_color = bytearray(64)
        pkt_color[:12] = bytes([0x5A, 0xB3, 0x00, modo_efectivo, r_out, g_out, b_out, vel_byte, 0x00, 0x00, 0x00, 0x00])

        pkt_apply = bytearray(64)
        pkt_apply[:2] = bytes([0x5A, 0xB5])

        pkt_save = bytearray(64)
        pkt_save[:2] = bytes([0x5A, 0xB4])

        try:
            _enviar_trama_hid(dev, pkt_init, pkt_color, pkt_apply, pkt_save, actualizar_energia)
            return True
        except Exception:
            _HIDRAW_RGB_CACHE = None
            time.sleep(0.1)
            dev_nuevo = _obtener_hidraw_rgb()
            if dev_nuevo:
                try:
                    _enviar_trama_hid(dev_nuevo, pkt_init, pkt_color, pkt_apply, pkt_save, True)
                    return True
                except Exception:
                    _HIDRAW_RGB_CACHE = None
        return False


def ajustar_rgb(modo, r, g, b, brillo_pct, activo=True, vel=2):
    if not soporta_rgb():
        return
    modo_valido = modo if modo in MODOS_HW_AURA else "fijo"
    rgb_list = [max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b)))]
    brillo = max(0, min(100, int(brillo_pct)))
    vel_int = max(1, min(3, int(vel)))
    activo_bool = bool(int(activo)) if str(activo).isdigit() else (str(activo).lower() not in ("false", "0", "off"))
    guardar_estado_sistema("rgb_modo", modo_valido)
    guardar_estado_sistema("rgb", rgb_list)
    guardar_estado_sistema("rgb_brillo", brillo)
    guardar_estado_sistema("rgb_activo", activo_bool)
    guardar_estado_sistema("rgb_vel", vel_int)
    if os.path.exists(CACHE_TRAMO_FILE):
        os.remove(CACHE_TRAMO_FILE)
    rc, gc, bc = calcular_color_dinamico(modo_valido, *rgb_list)
    modo_hw, vel_final = resolver_modo_vel(modo_valido, vel_int) if activo_bool else (0, vel_int)
    escribir_led_rgb(rc, gc, bc, brillo if activo_bool else 0, modo_hw=modo_hw, vel=vel_final)




def resolver_modo_vel(modo, vel):
    if modo == "temp":
        cfg_actual = resolver_config_efectiva() or {}
        solo_visual = (MODO_ACTUAL != "game") or (not cfg_actual.get("proteccion_termica", True))
        if solo_visual and os.path.exists(CACHE_TRAMO_FILE):
            try:
                if int(open(CACHE_TRAMO_FILE).read().strip()) == 5:
                    return MODOS_HW_AURA.get("respiracion", 0x01), 3
            except Exception:
                pass
    return MODOS_HW_AURA.get(modo, 0x00), vel


def calcular_color_dinamico(modo, r_base=0, g_base=210, b_base=255):
    if modo == "temp":
        temp = leer_temp_apu() or 50
        tramo_file = CACHE_TRAMO_FILE
        prev_tramo = -1
        if os.path.exists(tramo_file):
            try:
                prev_tramo = int(open(tramo_file).read().strip())
            except Exception:
                pass
        # Alerta visual informativa (>= 90 °C activa, <= 88 °C apaga) en KDE o en Modo Juego si la protección está OFF
        cfg_actual = resolver_config_efectiva() or {}
        solo_visual = (MODO_ACTUAL != "game") or (not cfg_actual.get("proteccion_termica", True))
        if (solo_visual and temp >= 90) or (prev_tramo == 5 and temp > 88 and solo_visual):
            tramo = 5  # Rojo respiración (>= 90 °C informativo)
        elif temp > 85 or (prev_tramo >= 4 and temp > 83):
            tramo = 4  # Rojo fijo (>= 86 °C)
        elif temp > 75 or (prev_tramo == 3 and temp > 73):
            tramo = 3   # Naranja (76 - 85 °C)
        elif temp > 65 or (prev_tramo == 2 and temp > 63):
            tramo = 2   # Amarillo (66 - 75 °C)
        elif temp > 48 or (prev_tramo == 1 and temp > 46):
            tramo = 1   # Verde (49 - 65 °C)
        else:
            tramo = 0   # Cian / Azul (<= 48 °C)

        try:
            with open(tramo_file, "w") as tf:
                tf.write(str(tramo))
        except Exception:
            pass

        colores_temp = (
            (0, 210, 255),  # 0: Cian / Azul
            (0, 255, 0),    # 1: Verde
            (255, 220, 0),  # 2: Amarillo
            (255, 65, 0),   # 3: Naranja
            (255, 0, 0),    # 4: Rojo fijo
            (255, 0, 0),    # 5: Rojo respiración (>= 90 °C en KDE)
        )
        return colores_temp[tramo]


    elif modo == "bateria":
        if cargador_conectado():
            return (0, 255, 0)        # Verde si el cargador está conectado
        cap = 80
        for bat_name in ("BAT0", "BATT"):
            bat_path = f"/sys/class/power_supply/{bat_name}/capacity"
            if os.path.exists(bat_path):
                try:
                    with open(bat_path, "r") as f:
                        cap = int(f.read().strip())
                    break
                except Exception:
                    pass
        if cap > 60:
            return (0, 255, 0)        # Verde (> 60%)
        elif cap >= 25:
            return (255, 165, 0)      # Amarillo dorado (25% - 60%)
        elif cap > 10:
            return (255, 110, 0)      # Naranja (11% - 24%)
        return (255, 0, 0)            # Rojo crítica (<= 10%)

    elif modo == "hora":
        h = time.localtime().tm_hour
        if 7 <= h < 13:
            return (255, 255, 255)    # Mañana: blanco puro calibrado
        elif 13 <= h < 20:
            return (0, 210, 255)      # Tarde: cian vibrante calibrado
        return (255, 0, 0)            # Noche: rojo calibrado anti-deslumbramiento

    return (int(r_base), int(g_base), int(b_base))


def restaurar_boot(forzar=True):
    if MODO_DESCARGA_ACTIVO:
        return
    if not os.path.exists(CONFIG_SISTEMA):
        return
    estado = resolver_config_efectiva()
    if not estado:
        return

    prev = {}
    if not forzar and os.path.exists(LIVE_STATE_RUN):
        try:
            with open(LIVE_STATE_RUN, "r", encoding="utf-8") as f:
                data_prev = json.load(f)
                if isinstance(data_prev, dict):
                    prev = data_prev
        except Exception:
            prev = {}
    aplicar_todo = forzar or (len(prev) == 0)

    with _SALUD_LOCK:
        _est_tdp = HW_SALUD.get("tdp")
        _est_fan = HW_SALUD.get("fan")
        _est_rgb = HW_SALUD.get("rgb")

    if MODO_VIAJE_ACTIVO:
        if aplicar_todo or not prev.get("modo_viaje", False):
            ajustar_modo_viaje("1")
    elif "bateria_80" in estado:
        bat_obj = bool(estado["bateria_80"])
        if aplicar_todo or prev.get("modo_viaje", False) or bool(prev.get("bateria_80")) != bat_obj:
            ajustar_bateria("1" if bat_obj else "0")

    if _est_tdp != "error":
        tdp_man = bool(estado.get("tdp_manual", False))
        if tdp_man and "tdp" in estado:
            tdp_val = int(estado["tdp"])
            tdp_bst = bool(estado.get("tdp_boost", False))
            if aplicar_todo or not bool(prev.get("tdp_manual", False)) or int(prev.get("tdp", -1)) != tdp_val or bool(prev.get("tdp_boost", False)) != tdp_bst:
                ajustar_tdp(tdp_val, tdp_bst)
                time.sleep(0.5)
        elif "perfil" in estado:
            perf_val = int(estado["perfil"])
            if aplicar_todo or bool(prev.get("tdp_manual", False)) or int(prev.get("perfil", -1)) != perf_val:
                ajustar_perfil(perf_val)
                time.sleep(0.5)

        if "boost" in estado:
            bst_val = bool(estado["boost"])
            if aplicar_todo or bool(prev.get("boost")) != bst_val:
                ajustar_boost("1" if bst_val else "0")
        if "smt" in estado:
            smt_val = bool(estado["smt"])
            if aplicar_todo or bool(prev.get("smt", True)) != smt_val:
                ajustar_smt("1" if smt_val else "0")
        gpu_man = bool(estado.get("gpu_manual", False))
        gpu_max = estado.get("gpu_max")
        if aplicar_todo or bool(prev.get("gpu_manual", False)) != gpu_man or (gpu_man and prev.get("gpu_max") != gpu_max):
            ajustar_gpu(gpu_man, gpu_max)

    if _est_fan != "error":
        carpeta_curva = buscar_hwmon("asus_custom_fan_curve")
        if carpeta_curva:
            modo_fan = estado.get("modo_fan", "auto")
            cambio_fan = (
                aplicar_todo
                or prev.get("modo_fan") != modo_fan
                or prev.get("vincular_fans") != estado.get("vincular_fans")
                or prev.get("fan_pct") != estado.get("fan_pct")
                or prev.get("cpu_pct") != estado.get("cpu_pct")
                or prev.get("gpu_pct") != estado.get("gpu_pct")
                or prev.get("curva") != estado.get("curva")
            )
            if cambio_fan:
                if modo_fan == "auto":
                    cambiar_modo(carpeta_curva, "auto")
                elif modo_fan == "manual":
                    if estado.get("vincular_fans", True):
                        pct = max(0, min(100, int(estado.get("fan_pct", 50))))
                        aplicar_puntos_separados(carpeta_curva, [pct] * 8, [pct] * 8)
                    else:
                        cpu_pct = max(0, min(100, int(estado.get("cpu_pct", estado.get("fan_pct", 50)))))
                        gpu_pct = max(0, min(100, int(estado.get("gpu_pct", estado.get("fan_pct", 50)))))
                        aplicar_puntos_separados(carpeta_curva, [cpu_pct] * 8, [gpu_pct] * 8)
                elif modo_fan == "curva" and "curva" in estado:
                    puntos = estado["curva"]
                    if len(puntos) == 8:
                        aplicar_puntos(carpeta_curva, ("pwm1", "pwm2"), puntos)

    if _est_rgb != "error" and soporta_rgb():
        modo_rgb = estado.get("rgb_modo", "fijo")
        rgb_vals = estado.get("rgb", [255, 0, 0])
        brillo_rgb = estado.get("rgb_brillo", 80)
        activo_rgb = estado.get("rgb_activo", True)
        vel_rgb = estado.get("rgb_vel", 2)
        cambio_rgb = (
            aplicar_todo
            or not os.path.exists(CACHE_TICK_FILE)
            or prev.get("rgb_modo") != modo_rgb
            or prev.get("rgb") != rgb_vals
            or prev.get("rgb_brillo") != brillo_rgb
            or prev.get("rgb_activo") != activo_rgb
            or prev.get("rgb_vel") != vel_rgb
        )
        if cambio_rgb:
            rc, gc, bc = calcular_color_dinamico(modo_rgb, *rgb_vals)
            m_hw, v_hw = resolver_modo_vel(modo_rgb, vel_rgb)
            escribir_led_rgb(rc, gc, bc, brillo_rgb if activo_rgb else 0, modo_hw=m_hw if activo_rgb else 0, vel=v_hw)

    vib_pct = estado.get("vib_pct", estado.get("vib_izq", 100))
    vib_act = bool(estado.get("vib_activa", True))
    if aplicar_todo or bool(prev.get("vib_activa", True)) != vib_act or int(prev.get("vib_pct", 100)) != int(vib_pct):
        ajustar_vibracion(vib_pct, vib_act, guardar=False)

    sincronizar_tactil_efectivo(estado)



def registrar_actividad_manual():
    global ULTIMA_ACCION_MANUAL
    ULTIMA_ACCION_MANUAL = time.monotonic()

def validar_argumentos_cli(argv):
    i = 0
    cmd_encontrado = None
    while i < len(argv):
        if argv[i] == "--modo":
            if i + 1 >= len(argv) or argv[i + 1] not in ("desktop", "game"):
                return False, "Modo invalido"
            i += 2
            continue
        if cmd_encontrado is None:
            cmd_encontrado = argv[i]
            if cmd_encontrado not in COMANDOS_VALIDOS:
                return False, f"Comando no permitido: {cmd_encontrado}"
        i += 1
    if not cmd_encontrado:
        return False, "Falta comando"
    return True, ""


def resolver_config_efectiva(est=None):

    if est is None:
        est = cargar_estado_sistema()
    t = "game" if MODO_ACTUAL == "game" else "desktop"
    if est.get("auto_ac_bat", False):
        rama = "ac" if cargador_conectado() else "bateria"
        fuente_base = est.get("perfiles_energia_idle", {}).get(t, {}).get(rama, {})
        base = dict(fuente_base if fuente_base else est)
    else:
        base = dict(est if est.get("sync_modos", True) else est["perfiles_modo"].get(t, est))
    base["tactil"] = True
    for k in CLAVES_PERFIL:
        if k not in base and k in est:
            base[k] = est[k]
    pj = obtener_perfil_juego_activo(est)
    if pj is not None:
        for k in CLAVES_JUEGO:
            if k in pj:
                base[k] = pj[k]
    elif JUEGO_ACTIVO_ID and _leer_tactil_ram() is not None:
        base["tactil"] = bool(_leer_tactil_ram())

    return base




def _pulso_doble_alerta():
    emitir_pulso_vibracion(100)
    time.sleep(0.14)
    emitir_pulso_vibracion(100)


def activar_alerta_termica(st):
    global ALERTA_TERMICA_ACTIVA, SNAPSHOT_PRE_ALERTA
    ALERTA_TERMICA_ACTIVA = True
    CURVA_TURBO_ALERTA = [30, 45, 60, 75, 90, 95, 100, 100]

    try:
        os.makedirs(RUN_DIR, exist_ok=True)
        open(ALERTA_FLAG_FILE, "w").close()
    except Exception:
        pass

    SNAPSHOT_PRE_ALERTA = {
        "boost": bool(st.get("boost", True)),
        "modo_fan": st.get("modo_fan", "auto"),
        "vincular_fans": bool(st.get("vincular_fans", True)),
        "fan_pct": int(st.get("fan_pct", 50)),
        "cpu_pct": int(st.get("cpu_pct", 50)),
        "gpu_pct": int(st.get("gpu_pct", 50)),
        "curva": list(st.get("curva", [30, 40, 50, 60, 70, 80, 90, 100])),
        "rgb_modo": st.get("rgb_modo", "fijo"),
        "rgb": list(st.get("rgb", [0, 210, 255])),
        "rgb_brillo": int(st.get("rgb_brillo", 80)),
        "rgb_activo": bool(st.get("rgb_activo", True)),
        "rgb_vel": int(st.get("rgb_vel", 2)),
    }

    # 1. Dos toques cortos de vibración
    if soporta_vibracion():
        threading.Thread(target=_pulso_doble_alerta, daemon=True).start()

      # 2. Desactivar CPU Boost y aplicar Curva Turbo de forma permanente en el perfil activo
    ruta_boost = "/sys/devices/system/cpu/cpufreq/boost"
    if os.path.exists(ruta_boost):
        try:
            with open(ruta_boost, "w") as f:
                f.write("0")
        except Exception:
            pass

    guardar_estado_sistema("boost", False)
    guardar_estado_sistema("modo_fan", "curva")
    guardar_estado_sistema("vincular_fans", True)
    guardar_estado_sistema("curva", list(CURVA_TURBO_ALERTA))

    carpeta_curva = buscar_hwmon("asus_custom_fan_curve")
    if carpeta_curva:
        try:
            aplicar_puntos(carpeta_curva, ("pwm1", "pwm2"), list(CURVA_TURBO_ALERTA))
        except Exception:
            pass

    # 4. RGB respiración roja intensa SOLO si las luces estaban encendidas
    if soporta_rgb():
        br = SNAPSHOT_PRE_ALERTA["rgb_brillo"]
        if SNAPSHOT_PRE_ALERTA["rgb_activo"] and br > 0:
            escribir_led_rgb(255, 0, 0, br, modo_hw=MODOS_HW_AURA["respiracion"], vel=3)
            try:
                with open(CACHE_TICK_FILE, "w") as cf:
                    cf.write("ALERTA_TERMICA")
            except Exception:
                pass


def cancelar_alerta_termica(restaurar=True, esperar_enfriamiento=False):
    global ALERTA_TERMICA_ACTIVA, SEGUNDOS_SOBRE_90, ESPERAR_ENFRIAMIENTO_MANUAL, SNAPSHOT_PRE_ALERTA
    SEGUNDOS_SOBRE_90 = 0
    if esperar_enfriamiento:
        ESPERAR_ENFRIAMIENTO_MANUAL = True

    if not ALERTA_TERMICA_ACTIVA:
        return

    snap = dict(SNAPSHOT_PRE_ALERTA)
    ALERTA_TERMICA_ACTIVA = False
    if os.path.exists(ALERTA_FLAG_FILE):
        try:
            os.remove(ALERTA_FLAG_FILE)
        except Exception:
            pass

    SNAPSHOT_PRE_ALERTA = {}

    if os.path.exists(CACHE_TICK_FILE):
        try:
            os.remove(CACHE_TICK_FILE)
        except Exception:
            pass

    if not restaurar or not snap:
        return

    # Restaurar RGB anterior
    if soporta_rgb():
        try:
            m_rgb = snap.get("rgb_modo", "fijo")
            rgb_v = snap.get("rgb", [0, 210, 255])
            br_v = snap.get("rgb_brillo", 80)
            act_v = snap.get("rgb_activo", True)
            vel_v = snap.get("rgb_vel", 2)
            rc, gc, bc = calcular_color_dinamico(m_rgb, *rgb_v)
            m_hw, v_hw = resolver_modo_vel(m_rgb, vel_v)
            escribir_led_rgb(rc, gc, bc, br_v if act_v else 0, modo_hw=m_hw if act_v else 0, vel=v_hw)
        except Exception:
            pass

def forzar_cierre_juego_root(appid):
    global JUEGO_ACTIVO_ID
    aid = str(appid or JUEGO_ACTIVO_ID or "").strip()
    if not aid or aid == "none":
        return

    protegidos = {
        "gamescope", "steam", "steamwebhelper", "mangoapp",
        "pipewire", "wireplumber", "systemd", "kwin_wayland", "plasmashell"
    }
    pids_objetivo = set()
    ppids_padre = set()

    # 1. Buscar procesos directos por SteamAppId / SteamGameId o reaper
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        pid = int(p)
        try:
            comm = open(f"/proc/{pid}/comm").read().strip()
            if comm in protegidos:
                continue
            env = open(f"/proc/{pid}/environ", "rb").read().decode("utf-8", "ignore")
            cmd = open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "ignore")
            if f"SteamAppId={aid}" in env or f"SteamGameId={aid}" in env or f"AppId={aid}" in cmd:
                pids_objetivo.add(pid)
                if comm in ("reaper", "steam-launch-wrapper"):
                    ppids_padre.add(pid)
        except Exception:
            pass

    # 2. Incluir hijos directos de reaper/wrapper (procesos Wine/.exe sin environ)
    if ppids_padre:
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            pid = int(p)
            try:
                comm = open(f"/proc/{pid}/comm").read().strip()
                if comm in protegidos:
                    continue
                stat = open(f"/proc/{pid}/stat").read()
                ppid = int(stat.rsplit(")", 1)[1].split()[1])
                if ppid in ppids_padre:
                    pids_objetivo.add(pid)
            except Exception:
                pass

    for pid in pids_objetivo:
        try:
            os.kill(pid, signal.SIGKILL)
        except Exception:
            pass

    JUEGO_ACTIVO_ID = ""
    _escribir_tactil_ram(None)
    restaurar_boot()



def leer_bateria_vivo():
    cache_sh = "/dev/shm/ally_estado_cache.json"
    try:
        if os.path.exists(cache_sh) and (time.time() - os.path.getmtime(cache_sh)) < 5.0:
            with open(cache_sh, "r") as f:
                data = json.load(f)
            return int(data.get("bat_pct", 100)), bool(data.get("cargando", False))
    except Exception:
        pass

    pct = 100
    conectada = cargador_conectado()
    try:
        for bat in glob.glob("/sys/class/power_supply/BAT*"):
            ruta_cap = os.path.join(bat, "capacity")
            if os.path.exists(ruta_cap):
                with open(ruta_cap, "r") as f:
                    pct = int(f.read().strip())
                break
    except Exception:
        pass
    return pct, conectada


def controlar_backlight_pantalla(apagar):
    global PANTALLA_APAGADA_ACTUAL, BACKLIGHT_PREVIO
    for bl in glob.glob("/sys/class/backlight/*"):
        r_br = os.path.join(bl, "brightness")
        r_max = os.path.join(bl, "max_brightness")
        r_pwr = os.path.join(bl, "bl_power")
        try:
            if apagar:
                if os.path.exists(r_br):
                    with open(r_br, "r") as f:
                        val_act = int(f.read().strip())
                    if val_act > 0:
                        BACKLIGHT_PREVIO[bl] = val_act
                    with open(r_br, "w") as f:
                        f.write("0")
                if os.path.exists(r_pwr):
                    with open(r_pwr, "w") as f:
                        f.write("4")
            else:
                if os.path.exists(r_pwr):
                    with open(r_pwr, "w") as f:
                        f.write("0")
                if os.path.exists(r_br):
                    val_rest = BACKLIGHT_PREVIO.get(bl, 0)
                    if val_rest <= 0 and os.path.exists(r_max):
                        with open(r_max, "r") as f:
                            val_rest = max(20, int(int(f.read().strip()) * 0.5))
                    with open(r_br, "w") as f:
                        f.write(str(max(10, val_rest)))
        except Exception:
            pass
    PANTALLA_APAGADA_ACTUAL = bool(apagar)


def atenuar_backlight_aviso_25():
    global PANTALLA_APAGADA_ACTUAL, BACKLIGHT_PREVIO
    for bl in glob.glob("/sys/class/backlight/*"):
        r_br = os.path.join(bl, "brightness")
        r_max = os.path.join(bl, "max_brightness")
        r_pwr = os.path.join(bl, "bl_power")
        try:
            if os.path.exists(r_br):
                with open(r_br, "r") as f:
                    val_act = int(f.read().strip())
                if val_act > 0 and bl not in BACKLIGHT_PREVIO:
                    BACKLIGHT_PREVIO[bl] = val_act
            if os.path.exists(r_pwr):
                with open(r_pwr, "w") as f:
                    f.write("0")
            if os.path.exists(r_br) and os.path.exists(r_max):
                with open(r_max, "r") as f:
                    max_b = int(f.read().strip())
                br_25 = max(10, int(round(max_b * 0.25)))
                with open(r_br, "w") as f:
                    f.write(str(br_25))
        except Exception:
            pass
    PANTALLA_APAGADA_ACTUAL = False


def gestionar_inhibit_descarga(activar):
    global INHIBIT_DESCARGA_PROC
    if activar:
        if INHIBIT_DESCARGA_PROC is None or INHIBIT_DESCARGA_PROC.poll() is not None:
            try:
                INHIBIT_DESCARGA_PROC = subprocess.Popen(
                    [
                        "systemd-inhibit",
                        "--what=sleep:idle",
                        "--who=AllyNativeControl",
                        "--why=ModoDescargaActivo",
                        "--mode=block",
                        "sleep",
                        "infinity",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                INHIBIT_DESCARGA_PROC = None
    else:
        if INHIBIT_DESCARGA_PROC is not None:
            try:
                INHIBIT_DESCARGA_PROC.terminate()
                INHIBIT_DESCARGA_PROC.wait(timeout=1.5)
            except Exception:
                try:
                    INHIBIT_DESCARGA_PROC.kill()
                except Exception:
                    pass
            INHIBIT_DESCARGA_PROC = None


def aplicar_hardware_descarga(incluir_rgb=True):
    # 1. Perfil ACPI Silencioso (sin escribir en CONFIG_SISTEMA) + TDP fijo 10/15/15W
    try:
        ruta_acpi = "/sys/firmware/acpi/platform_profile"
        if os.path.exists(ruta_acpi):
            with open(ruta_acpi, "r") as f:
                actual_acpi = f.read().strip()
            if actual_acpi != "low-power":
                with open(ruta_acpi, "w") as f:
                    f.write("low-power")

        hw = buscar_hwmon("asus_custom_fan_curve")
        if hw:
            aplicar_puntos(hw, ("pwm1", "pwm2"), [0, 0, 0, 0, 0, 40, 70, 90])

        base_asus = "/sys/class/firmware-attributes/asus-armoury/attributes"
        valores_tdp = {
            "ppt_pl1_spl": "8",
            "ppt_pl2_sppt": "15",
            "ppt_pl3_fppt": "15",
        }
        for attr, val in valores_tdp.items():
            ruta = os.path.join(base_asus, attr, "current_value")
            if os.path.exists(ruta):
                with open(ruta, "w") as f:
                    f.write(val)
    except Exception:
        pass

    # 2. Apagar RGB y Sticks (solo al activar, nunca en reaplicaciones dinámicas)
    if incluir_rgb:
        try:
            if soporta_rgb():
                escribir_led_rgb(0, 0, 0, 0, modo_hw=0x00, vel=2)
                with open(CACHE_TICK_FILE, "w") as cf:
                    cf.write("0,0,0,0,0")
        except Exception:
            pass


def desactivar_modo_descarga(restaurar=True):
    global MODO_DESCARGA_ACTIVO, DESCARGA_CONTEO_VACIO, BACKLIGHT_PREVIO
    MODO_DESCARGA_ACTIVO = False
    DESCARGA_CONTEO_VACIO = 0
    gestionar_inhibit_descarga(False)
    controlar_backlight_pantalla(False)
    BACKLIGHT_PREVIO.clear()
    if restaurar:
        est = cargar_estado_sistema()
        if not est.get("sync_modos", True):
            p = est["perfiles_modo"].get(MODO_ACTUAL, {})
            for k in CLAVES_PERFIL:
                if k in p:
                    est[k] = p[k]
            escribir_json_atomico(CONFIG_SISTEMA, est)
        restaurar_boot()
    volcar_estado_vivo_ram()



def activar_modo_descarga():
    global MODO_DESCARGA_ACTIVO, SLEEP_FIN_MONOTONIC, SLEEP_ACCION_FIN, DESCARGA_FIN_MONOTONIC, DESCARGA_ACCION_FIN, DESCARGA_SIN_RED_DESDE, DESCARGA_MEMORIA_INICIAL, ULTIMO_VISTAZO_TS, DESCARGA_CONTEO_VACIO
    SLEEP_FIN_MONOTONIC = None
    SLEEP_ACCION_FIN = "suspend"
    MODO_DESCARGA_ACTIVO = True
    DESCARGA_CONTEO_VACIO = 0
    ULTIMO_VISTAZO_TS = time.monotonic()
    gestionar_inhibit_descarga(True)
    aplicar_hardware_descarga()
    atenuar_backlight_aviso_25()
    volcar_estado_vivo_ram()


def vigilar_input_descarga():
    global ULTIMO_VISTAZO_TS
    fds_abiertos = {}
    palabras_validas = ("touch", "goodix", "elan", "fts", "wacom", "xbox", "asus", "steam", "gamepad", "controller", "rog", "dualsense", "dualshock")
    palabras_ignorar = ("imu", "bmi", "gyro", "accel", "sensor", "thermal", "hda", "hdmi", "power button", "sleep button")

    def es_dispositivo_valido(dev_path):
        ev_name = os.path.basename(dev_path)
        sys_name = f"/sys/class/input/{ev_name}/device/name"
        try:
            if os.path.exists(sys_name):
                with open(sys_name, "r", encoding="utf-8", errors="ignore") as f:
                    nombre = f.read().strip().lower()
                if any(bad in nombre for bad in palabras_ignorar):
                    return False
                return any(ok in nombre for ok in palabras_validas)
        except Exception:
            pass
        return False

    def cerrar_fds():
        for fd in list(fds_abiertos.keys()):
            try:
                os.close(fd)
            except Exception:
                pass
        fds_abiertos.clear()

    def abrir_dispositivos():
        for dev in glob.glob("/dev/input/event*"):
            if dev in fds_abiertos.values():
                continue
            if not es_dispositivo_valido(dev):
                continue
            try:
                fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
                fds_abiertos[fd] = dev
            except Exception:
                pass

    ultimo_escaneo = 0.0
    while DEMONIO_ACTIVO:
        if not MODO_DESCARGA_ACTIVO:
            if fds_abiertos:
                cerrar_fds()
            time.sleep(0.5)
            continue

        ahora = time.monotonic()
        if not fds_abiertos or (ahora - ultimo_escaneo) > 5.0:
            abrir_dispositivos()
            ultimo_escaneo = ahora

        if not fds_abiertos:
            time.sleep(0.3)
            continue

        try:
            listos, _, _ = select.select(list(fds_abiertos.keys()), [], [], 0.4)
            hubo_actividad = False
            for fd in listos:
                try:
                    data = os.read(fd, 512)
                    if data:
                        hubo_actividad = True
                except BlockingIOError:
                    pass
                except Exception:
                    try:
                        os.close(fd)
                    except Exception:
                        pass
                    fds_abiertos.pop(fd, None)

            if hubo_actividad and MODO_DESCARGA_ACTIVO:
                ULTIMO_VISTAZO_TS = time.monotonic()
                if PANTALLA_APAGADA_ACTUAL:
                    atenuar_backlight_aviso_25()
        except Exception:
            time.sleep(0.3)

    cerrar_fds()


_ULTIMO_CHECK_DESCARGAS_TS = 0.0
_ULTIMO_RESULTADO_DESCARGAS = False

def _escanear_descargas_steam():
    rutas_steamapps = []
    for home_dir in glob.glob("/home/*"):
        rutas_steamapps.append(os.path.join(home_dir, ".local/share/Steam/steamapps"))
        rutas_steamapps.append(os.path.join(home_dir, ".steam/steam/steamapps"))
        rutas_steamapps.append(os.path.join(home_dir, ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"))
    for base in ("/run/media", "/media"):
        if os.path.isdir(base):
            for entry in glob.glob(os.path.join(base, "*", "steamapps")):
                rutas_steamapps.append(entry)
            for entry in glob.glob(os.path.join(base, "*", "*", "steamapps")):
                rutas_steamapps.append(entry)

    vistos = set()
    ahora = time.time()
    for sa in rutas_steamapps:
        real_sa = os.path.realpath(sa)
        if real_sa in vistos or not os.path.isdir(real_sa):
            continue
        vistos.add(real_sa)
        # 1. Revisar carpeta downloading/ (si hay archivos/carpetas modificados recientemente)
        dl_dir = os.path.join(real_sa, "downloading")
        if os.path.isdir(dl_dir):
            try:
                for item in os.listdir(dl_dir):
                    ruta_item = os.path.join(dl_dir, item)
                    if (ahora - os.path.getmtime(ruta_item)) < 25:
                        return True
            except Exception:
                pass
        # 2. Revisar StateFlags en appmanifest_*.acf (bit 1024 = UpdateRunning)
        for acf in glob.glob(os.path.join(real_sa, "appmanifest_*.acf")):
            try:
                with open(acf, "r", encoding="utf-8", errors="ignore") as f:
                    contenido = f.read()
                m = re.search(r'"StateFlags"\s+"(\d+)"', contenido)
                if m and (int(m.group(1)) & 1024):
                    return True
            except Exception:
                pass
    return False

def hay_descargas_steam_activas():
    global _ULTIMO_CHECK_DESCARGAS_TS, _ULTIMO_RESULTADO_DESCARGAS
    ahora = time.monotonic()
    if (ahora - _ULTIMO_CHECK_DESCARGAS_TS) < 3.0:
        return _ULTIMO_RESULTADO_DESCARGAS
    _ULTIMO_CHECK_DESCARGAS_TS = ahora
    _ULTIMO_RESULTADO_DESCARGAS = _escanear_descargas_steam()
    return _ULTIMO_RESULTADO_DESCARGAS


def preparar_hardware_suspension():
    global SUSPENDIENDO_SISTEMA
    SUSPENDIENDO_SISTEMA = True
    _aplicar_tactil_hw(True)

    # Reactivar SMT y todos los nucleos CPU antes de s2idle (evita cuelgues del kernel)
    try:
        if os.path.exists("/sys/devices/system/cpu/smt/control"):
            with open("/sys/devices/system/cpu/smt/control", "w") as f:
                f.write("on")
        for cpu_on in sorted(glob.glob("/sys/devices/system/cpu/cpu[0-9]*/online")):
            with open(cpu_on, "w") as f:
                f.write("1")
    except Exception:
        pass
    # Restaurar hardware a automático al apagar o suspender (evita bloqueos ACPI/EC)
    try:
        hw_fan = buscar_hwmon("asus_custom_fan_curve")
        if hw_fan:
            for n in (1, 2):
                p = os.path.join(hw_fan, f"pwm{n}_enable")
                if os.path.exists(p):
                    with open(p, "w") as f:
                        f.write("2")
        for card in glob.glob("/sys/class/drm/card*/device/pp_od_clk_voltage"):
            with open(card, "w") as f:
                f.write("r")
            with open(card, "w") as f:
                f.write("c")
        for dpm in glob.glob("/sys/class/drm/card*/device/power_dpm_force_performance_level"):
            with open(dpm, "w") as f:
                f.write("auto")
    except Exception:
        pass

    # Silenciar giroscopios Bosch/TDK (familia ROG Ally) para evitar bloqueos I2C al mover la consola
    try:
        subprocess.run(
            ["modprobe", "-r", "bmi323_i2c", "bmi260_i2c", "inv_icm42600_i2c"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            check=False,
        )
    except Exception:
        pass


def _hilo_restaurar_rgb_wake():
    global _HIDRAW_RGB_CACHE, _prev_firma_mem, _PREV_RGB_INO, SUSPENDIENDO_SISTEMA
    for _k in ("tdp", "fan", "rgb"):
        if HW_SALUD.get(_k) == "reparando":
            HW_SALUD[_k] = "alerta"
    # 0. Recargar giroscopios Bosch/TDK (familia ROG Ally) verificando creación del sensor
    modulos_imu = ("bmi323_i2c", "bmi260_i2c", "inv_icm42600_i2c")
    for _ in range(15):
        for mod_imu in modulos_imu:
            try:
                subprocess.run(
                    ["modprobe", mod_imu],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    check=False,
                )
            except Exception:
                pass
        time.sleep(0.2)
        if glob.glob("/sys/bus/iio/devices/iio:device*"):
            break
        for mod_imu in modulos_imu:
            try:
                subprocess.run(
                    ["modprobe", "-r", mod_imu],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    check=False,
                )
            except Exception:
                pass
        time.sleep(0.2)

    SUSPENDIENDO_SISTEMA = False
    _CACHE_RUTAS_HW.clear()
    try:
        volcar_estado_vivo_ram()
    except Exception:
        pass

    try:
        time.sleep(0.25)
        restaurar_boot()
    except Exception:
        pass
    if not soporta_rgb():
        return

    t_inicio_wake = time.monotonic()

    # 1. Esperar hasta 15s a que el controlador USB del MCU re-enumere su hidraw
    hidraw_listo = False
    for _ in range(75):
        if not DEMONIO_ACTIVO or MODO_DESCARGA_ACTIVO or ALERTA_TERMICA_ACTIVA:
            return
        if ULTIMA_ACCION_MANUAL > t_inicio_wake:
            return
        with _RGB_LOCK:
            _HIDRAW_RGB_CACHE = None
            if _obtener_hidraw_rgb():
                hidraw_listo = True
                break
        time.sleep(0.2)

    if not hidraw_listo:
        verificar_salud_hardware(actualizar_ram=True)
        return

    # 2. Disparos escalonados hasta ~8.0s para cubrir despertares rápidos y resets lentos
    for margen in (0.5, 1.5, 2.5, 3.5):
        time.sleep(margen)
        if not DEMONIO_ACTIVO or MODO_DESCARGA_ACTIVO or ALERTA_TERMICA_ACTIVA:
            return
        if ULTIMA_ACCION_MANUAL > t_inicio_wake:
            return
        if not CMD_LOCK.acquire(timeout=1.5):
            continue
        try:
            with _RGB_LOCK:
                _HIDRAW_RGB_CACHE = None
                est = cargar_estado_sistema()
                st = resolver_config_efectiva(est)
                if not st:
                    continue
                modo_rgb = st.get("rgb_modo", "fijo")
                rgb_vals = st.get("rgb", [255, 0, 0])
                brillo_rgb = int(st.get("rgb_brillo", 80))
                activo_rgb = bool(st.get("rgb_activo", True))
                vel_rgb = int(st.get("rgb_vel", 2))
                rc, gc, bc = calcular_color_dinamico(modo_rgb, *rgb_vals)
                m_hw, v_hw = resolver_modo_vel(modo_rgb, vel_rgb)
                br_ef = brillo_rgb if activo_rgb else 0
                modo_ef = m_hw if activo_rgb else 0
                ok = escribir_led_rgb(
                    rc,
                    gc,
                    bc,
                    br_ef,
                    modo_hw=modo_ef,
                    vel=v_hw,
                    actualizar_energia=True,
                )
                if ok:
                    firma = f"{rc},{gc},{bc},{br_ef},{modo_ef},{v_hw}"
                    _prev_firma_mem = firma
                    try:
                        _PREV_RGB_INO = os.stat("/sys/class/leds/ally:rgb:joystick_rings").st_ino
                    except Exception:
                        pass
                    with open(CACHE_TICK_FILE, "w") as cf:
                        cf.write(firma)
        except Exception:
            pass
        finally:
            CMD_LOCK.release()
    try:
        restaurar_boot()
    except Exception:
        pass
    verificar_salud_hardware(actualizar_ram=True)



def vigilar_hardware():
    global ALERTA_TERMICA_ACTIVA, SLEEP_FIN_MONOTONIC, SLEEP_ACCION_FIN, SEGUNDOS_SOBRE_90, ESPERAR_ENFRIAMIENTO_MANUAL
    global MODO_DESCARGA_ACTIVO, DESCARGA_CONTEO_VACIO, ULTIMO_VISTAZO_TS, _PREV_RGB_INO, MODO_VIAJE_ACTIVO, _VIAJE_DESCONECTADO_CONTEO

    _cache_cfg_mtime = -1.0
    _cache_cfg_data = None
    _hw_fan_cache = None
    _prev_firma_mem = ""
    _prev_live_tuple = None
    _prev_ac_vigilancia = None
    _ac_candidato = None
    _ac_debounce_seg = 0.0
    _ultimo_cambio_ac_mono = 0.0


    while DEMONIO_ACTIVO:
        t_wall_antes = time.time()
        rgb_dinamico = (
            _cache_cfg_data is not None
            and _cache_cfg_data.get("rgb_activo", True)
            and _cache_cfg_data.get("rgb_modo") in ("bateria", "temp", "hora")
            and int(_cache_cfg_data.get("rgb_brillo", 80)) > 0
        )
        en_juego_prot = (
            MODO_ACTUAL == "game"
            and (_cache_cfg_data is None or bool(_cache_cfg_data.get("proteccion_termica", True)))
        )
        if MODO_DESCARGA_ACTIVO or SLEEP_FIN_MONOTONIC is not None or ALERTA_TERMICA_ACTIVA or en_juego_prot:
            intervalo_tick = 1.0
        elif rgb_dinamico or MODO_VIAJE_ACTIVO:
            intervalo_tick = 2.0
        else:
            intervalo_tick = 1.5
        time.sleep(intervalo_tick)
        if time.time() - t_wall_antes > 6.0:
            SLEEP_FIN_MONOTONIC = None
            _prev_firma_mem = ""
            threading.Thread(target=_hilo_restaurar_rgb_wake, daemon=True).start()
            if MODO_DESCARGA_ACTIVO:
                if CMD_LOCK.acquire(timeout=1.5):
                    try:
                        desactivar_modo_descarga(restaurar=True)
                    finally:
                        CMD_LOCK.release()
            continue

        if time.monotonic() - ULTIMA_ACCION_MANUAL < GRACIA_MANUAL_SEG:
            continue
        if not CMD_LOCK.acquire(blocking=False):
            continue

        try:
            # 1. Sleep timer normal
            if SLEEP_FIN_MONOTONIC is not None and time.monotonic() >= SLEEP_FIN_MONOTONIC:
                accion = SLEEP_ACCION_FIN
                SLEEP_FIN_MONOTONIC = None
                SLEEP_ACCION_FIN = "suspend"
                preparar_hardware_suspension()
                volcar_estado_vivo_ram()
                try:
                    if accion == "poweroff":
                        subprocess.Popen(["systemctl", "poweroff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    pass

            # 2. Ciclo de Modo Descarga activo
            if MODO_DESCARGA_ACTIVO:
                # 2a. Apagar pantalla tras 15s sin actividad
                if not PANTALLA_APAGADA_ACTUAL and (time.monotonic() - ULTIMO_VISTAZO_TS) >= 15.0:
                    controlar_backlight_pantalla(True)

                # 2b. Protección de batería <= 15% sin cargador
                bat_pct, cargando = leer_bateria_vivo()
                if not cargando and bat_pct <= 15:
                    MODO_DESCARGA_ACTIVO = False
                    controlar_backlight_pantalla(True)
                    gestionar_inhibit_descarga(False)
                    volcar_estado_vivo_ram()
                    time.sleep(0.4)
                    subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    continue

                # 2c. Verificar si terminó la descarga (60s de confirmación)
                if hay_descargas_steam_activas():
                    DESCARGA_CONTEO_VACIO = 0
                else:
                    DESCARGA_CONTEO_VACIO += 1
                    if DESCARGA_CONTEO_VACIO >= 60:
                        accion = DESCARGA_ACCION_FIN
                        if accion == "poweroff":
                            MODO_DESCARGA_ACTIVO = False
                            gestionar_inhibit_descarga(False)
                            volcar_estado_vivo_ram()
                            subprocess.Popen(["systemctl", "poweroff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                            continue
                        elif accion == "suspend":
                            MODO_DESCARGA_ACTIVO = False
                            controlar_backlight_pantalla(True)
                            gestionar_inhibit_descarga(False)
                            volcar_estado_vivo_ram()
                            time.sleep(0.4)
                            subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                            continue
                        else:
                            desactivar_modo_descarga(restaurar=True)
                            continue

                # 2d. Vigilancia dinámica: si el sistema cambia SPL o ventilador tras enchufar/desenchufar, reaplicar ahorro
                try:
                    reaplicar_dl = False
                    ruta_spl = "/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value"
                    if os.path.exists(ruta_spl):
                        with open(ruta_spl, "r") as f:
                            if int(f.read().strip()) != 8:
                                reaplicar_dl = True
                    if _hw_fan_cache is None or not os.path.exists(_hw_fan_cache):
                        _hw_fan_cache = buscar_hwmon("asus_custom_fan_curve")
                    if _hw_fan_cache and os.path.exists(os.path.join(_hw_fan_cache, "pwm1_enable")):
                        with open(os.path.join(_hw_fan_cache, "pwm1_enable"), "r") as f:
                            if f.read().strip() != "1":
                                reaplicar_dl = True
                        p1_dl = os.path.join(_hw_fan_cache, "pwm1_auto_point1_pwm")
                        if not reaplicar_dl and os.path.exists(p1_dl):
                            with open(p1_dl, "r") as fp:
                                if fp.read().strip() != "0":
                                    reaplicar_dl = True
                    if reaplicar_dl:
                        aplicar_hardware_descarga(incluir_rgb=False)
                except Exception:
                    pass
                continue
            # 3. Ciclo normal (cuando Modo Descarga NO está activo)
            try:
                mtime_actual = os.path.getmtime(CONFIG_SISTEMA)
            except Exception:
                mtime_actual = 0.0

            if _cache_cfg_data is None or mtime_actual != _cache_cfg_mtime:
                est = cargar_estado_sistema()
                _cache_cfg_data = est
                _cache_cfg_mtime = mtime_actual
            else:
                est = _cache_cfg_data

            ac_actual = cargador_conectado()
            if _prev_ac_vigilancia is None:
                _prev_ac_vigilancia = ac_actual
                _ac_candidato = ac_actual
                _ac_debounce_seg = 0.0
            elif ac_actual != _prev_ac_vigilancia:
                if est.get("auto_ac_bat", False) and obtener_perfil_juego_activo(est) is None:
                    if ac_actual != _ac_candidato:
                        _ac_candidato = ac_actual
                        _ac_debounce_seg = intervalo_tick
                    else:
                        _ac_debounce_seg += intervalo_tick
                    if _ac_debounce_seg < 4.0 or (time.monotonic() - _ultimo_cambio_ac_mono) < 8.0:
                        ac_actual = _prev_ac_vigilancia
                    else:
                        _ac_debounce_seg = 0.0
                        _ultimo_cambio_ac_mono = time.monotonic()
                else:
                    _ac_candidato = ac_actual
                    _ac_debounce_seg = 0.0
            else:
                _ac_candidato = ac_actual
                _ac_debounce_seg = 0.0

            st = resolver_config_efectiva(est)

            if MODO_VIAJE_ACTIVO:
                if ac_actual:
                    _VIAJE_DESCONECTADO_CONTEO = 0
                else:
                    _VIAJE_DESCONECTADO_CONTEO += 1
                    if _VIAJE_DESCONECTADO_CONTEO >= 2:
                        ajustar_modo_viaje("0")
            prot_activa = bool(est.get("proteccion_termica", True))

            if MODO_ACTUAL != "game" or not prot_activa:
                if ALERTA_TERMICA_ACTIVA:
                    cancelar_alerta_termica(restaurar=(MODO_ACTUAL == "game"))
                SEGUNDOS_SOBRE_90 = 0
                ESPERAR_ENFRIAMIENTO_MANUAL = False
            else:
                temp_actual = leer_temp_apu()
                if ESPERAR_ENFRIAMIENTO_MANUAL and temp_actual < 90:
                    ESPERAR_ENFRIAMIENTO_MANUAL = False

                if ALERTA_TERMICA_ACTIVA:
                    if 0 < temp_actual <= 83:
                        cancelar_alerta_termica(restaurar=True)
                elif not ESPERAR_ENFRIAMIENTO_MANUAL:
                    if temp_actual >= 90:
                        SEGUNDOS_SOBRE_90 += intervalo_tick
                        if SEGUNDOS_SOBRE_90 >= 3:
                            activar_alerta_termica(st)
                    else:
                        SEGUNDOS_SOBRE_90 = 0

            with _SALUD_LOCK:
                _est_tdp = HW_SALUD.get("tdp")
                _est_fan = HW_SALUD.get("fan")
                _est_rgb = HW_SALUD.get("rgb")

            # Detector dinámico de re-enumeración USB del MCU RGB (cubre resets lentos de 3s-15s)
            if _est_rgb != "error" and not ALERTA_TERMICA_ACTIVA and not MODO_DESCARGA_ACTIVO and soporta_rgb():
                ruta_led_sys = "/sys/class/leds/ally:rgb:joystick_rings"
                try:
                    ino_actual = os.stat(ruta_led_sys).st_ino
                except Exception:
                    ino_actual = None

                if ino_actual is not None and ino_actual != _PREV_RGB_INO:
                    if _PREV_RGB_INO is not None:
                        time.sleep(0.8)
                        with _RGB_LOCK:
                            _HIDRAW_RGB_CACHE = None
                            m_rst = st.get("rgb_modo", "fijo")
                            rgb_rst = st.get("rgb", [0, 210, 255])
                            br_rst = int(st.get("rgb_brillo", 80))
                            act_rst = bool(st.get("rgb_activo", True))
                            vel_rst = int(st.get("rgb_vel", 2))
                            rc, gc, bc = calcular_color_dinamico(m_rst, *rgb_rst)
                            m_hw, v_hw = resolver_modo_vel(m_rst, vel_rst)
                            br_ef = br_rst if act_rst else 0
                            modo_ef = m_hw if act_rst else 0
                            if escribir_led_rgb(rc, gc, bc, br_ef, modo_hw=modo_ef, vel=v_hw, actualizar_energia=True):
                                _PREV_RGB_INO = ino_actual
                                firma = f"{rc},{gc},{bc},{br_ef},{modo_ef},{v_hw}"
                                _prev_firma_mem = firma
                                with open(CACHE_TICK_FILE, "w") as cf:
                                    cf.write(firma)
                    else:
                        _PREV_RGB_INO = ino_actual
                elif ino_actual is None:
                    _PREV_RGB_INO = None

                # Actualización periódica de modos dinámicos por sensor (bateria, temp, hora)
                m = st.get("rgb_modo", "fijo")
                br = int(st.get("rgb_brillo", 80))
                if _est_rgb != "error" and st.get("rgb_activo", True) and m in ("bateria", "temp", "hora") and br > 0:
                    rgb_b = st.get("rgb", [0, 210, 255])
                    rc, gc, bc = calcular_color_dinamico(m, rgb_b[0], rgb_b[1], rgb_b[2])
                    m_hw, v_hw = resolver_modo_vel(m, st.get("rgb_vel", 2))
                    firma = f"{rc},{gc},{bc},{br},{m_hw},{v_hw}"
                    with _RGB_LOCK:
                        if not os.path.exists(CACHE_TICK_FILE):
                            _prev_firma_mem = ""
                        if firma != _prev_firma_mem:
                            if escribir_led_rgb(rc, gc, bc, br, modo_hw=m_hw, vel=v_hw):
                                _prev_firma_mem = firma
                                with open(CACHE_TICK_FILE, "w") as cf:
                                    cf.write(firma)


            necesita_restaurar = False

            if _est_tdp != "error":
                ruta_spl = "/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value"
                ruta_acpi = "/sys/firmware/acpi/platform_profile"
                mapa_acpi = {0: "low-power", 1: "balanced", 2: "performance"}


                if st.get("tdp_manual") and os.path.exists(ruta_spl):
                    w_cfg = int(st.get("tdp", 15))
                    ruta_max = "/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value"
                    max_hw = 30
                    try:
                        with open(ruta_max, "r") as f:
                            val_hw = int(f.read().strip())
                            if val_hw > 0:
                                max_hw = val_hw
                    except Exception:
                        pass
                    max_ef = max_hw if (ac_actual or max_hw > 30) else 25
                    w_esp = max(7, min(max_ef, w_cfg))
                    with open(ruta_spl, "r") as f:
                        if int(f.read().strip()) != w_esp:
                            necesita_restaurar = True
                elif not st.get("tdp_manual") and os.path.exists(ruta_acpi):
                    idx_p = int(st.get("perfil", 1))
                    p_esp = mapa_acpi.get(idx_p, "balanced")
                    with open(ruta_acpi, "r") as f:
                        if f.read().strip() != p_esp:
                            necesita_restaurar = True
                    if not necesita_restaurar and os.path.exists(ruta_spl):
                        w_perfil = 13 if idx_p == 0 else (17 if idx_p == 1 else (30 if ac_actual else 25))
                        with open(ruta_spl, "r") as f:
                            if int(f.read().strip()) != w_perfil:
                                    necesita_restaurar = True

            if _prev_ac_vigilancia is not None and ac_actual != _prev_ac_vigilancia:
                necesita_restaurar = True
                encolar_osd_perfil("cable", delay_seg=0.1)  # Ya pasó la gracia PD de 3.0s arriba
            _prev_ac_vigilancia = ac_actual


            if _est_fan != "error":
                if _hw_fan_cache is None or not os.path.exists(_hw_fan_cache):
                    _hw_fan_cache = buscar_hwmon("asus_custom_fan_curve")
                if not ALERTA_TERMICA_ACTIVA and _hw_fan_cache and os.path.exists(os.path.join(_hw_fan_cache, "pwm1_enable")):
                    mf = st.get("modo_fan", "auto")
                    with open(os.path.join(_hw_fan_cache, "pwm1_enable"), "r") as f:
                        en1 = f.read().strip()
                    if (mf == "auto" and en1 != "2") or (mf in ("manual", "curva") and en1 != "1"):
                        necesita_restaurar = True
                    elif mf == "manual" and int(st.get("fan_pct", 50)) == 0:
                        p1_path = os.path.join(_hw_fan_cache, "pwm1_auto_point1_pwm")
                        if os.path.exists(p1_path):
                            with open(p1_path, "r") as fp:
                                if fp.read().strip() != "0":
                                    necesita_restaurar = True

            if necesita_restaurar and (time.monotonic() - ULTIMA_ACCION_MANUAL >= GRACIA_MANUAL_SEG):
                restaurar_boot()
                volcar_estado_vivo_ram()

        except Exception:
            pass
        finally:
            CMD_LOCK.release()





def obtener_gid_socket():
    try:
        return grp.getgrnam("allycontrol").gr_gid
    except KeyError:
        subprocess.run(["groupadd", "-f", "allycontrol"], check=False)
        try:
            return grp.getgrnam("allycontrol").gr_gid
        except KeyError:
            return 0


def validar_credenciales_peer(conn):
    try:
        raw_cred = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid, uid, gid = struct.unpack("3i", raw_cred)
        if pid <= 0:
            return False, "PID invalido"
        if uid == 0:
            return True, f"root (pid={pid})"
        gid_ally = obtener_gid_socket()
        autorizado_grupo = (gid_ally == 0) or (gid == gid_ally)
        if not autorizado_grupo:
            try:
                with open(f"/proc/{pid}/status", "r", encoding="utf-8", errors="ignore") as f:
                    for linea in f:
                        if linea.startswith("Groups:"):
                            grps = {int(x) for x in linea.split()[1:] if x.isdigit()}
                            if gid_ally in grps:
                                autorizado_grupo = True
                            break
            except Exception:
                pass
        if not autorizado_grupo:
            return False, f"UID/GID no autorizado (pid={pid}, uid={uid}, gid={gid})"

        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmdline = f.read().replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
        if not cmdline:
            return False, f"cmdline vacio (pid={pid})"

        permitidos = ("ally_native_control.py", "ally_steam_bridge.py", "plasmashell")
        if not any(p in cmdline for p in permitidos):
            return False, f"Proceso no autorizado (pid={pid}, cmd={cmdline[:80]})"
        return True, f"ok (pid={pid}, uid={uid})"
    except Exception as e:
        return False, f"Error SO_PEERCRED: {e}"


_CONTEXTO_PEER = threading.local()

def _extraer_uid_peer(conn):
    try:
        raw_cred = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", raw_cred)
        return uid
    except Exception:
        return None


_DAEMON_LOGS = collections.deque(maxlen=100) if "collections" in globals() else __import__("collections").deque(maxlen=100)

def registrar_log_demonio(nivel, msg, detalle=""):
    nivel_up = str(nivel).upper()
    _DAEMON_LOGS.append({
        "ts": time.time(),
        "hora": time.strftime("%H:%M:%S"),
        "servicio": "daemon-root",
        "nivel": nivel_up,
        "msg": str(msg),
        "detalle": str(detalle),
    })
    if nivel_up in ("OK", "INFO", "WARN", "ERROR"):
        extra = f" | {detalle}" if detalle else ""
        print(f"[{nivel_up}] {msg}{extra}", flush=True)


def _leer_doctor_bridge_peer():
    uid_p = getattr(_CONTEXTO_PEER, "uid", None)
    candidatos = []
    if uid_p is not None and uid_p != 0:
        candidatos.append(f"/run/user/{uid_p}/ally_steam_bridge_doctor.json")
    candidatos.extend(sorted(glob.glob("/run/user/*/ally_steam_bridge_doctor.json")))
    for ruta in candidatos:
        try:
            if os.path.exists(ruta):
                with open(ruta, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
    return None

def ejecutar_doctor_sistema():
    print("===================================================")
    print(f"{detectar_modelo().upper()} - DIAGNOSTICO (DOCTOR)")
    print("===================================================")

    # 1. Demonio Root y Socket
    sock_ok = os.path.exists(SOCKET_PATH)
    live_ok = os.path.exists(LIVE_STATE_RUN)
    hist_ok = os.path.exists(HISTORY_60S_RUN)
    cfg_ok = os.path.exists(CONFIG_SISTEMA)
    print(f"\n[1] DEMONIO ROOT (PID {os.getpid()})")
    print(f"  [{'OK' if sock_ok else 'ERROR'}] Socket Unix: {SOCKET_PATH}")
    print(f"  [{'OK' if live_ok else 'ALERTA'}] Telemetria en vivo: {LIVE_STATE_RUN}")
    print(f"  [{'OK' if hist_ok else 'ALERTA'}] Historial 60s: {HISTORY_60S_RUN}")
    print(f"  [{'OK' if cfg_ok else 'ERROR'}] Configuracion: {CONFIG_SISTEMA}")
    print(f"  [INFO] Modo: {MODO_ACTUAL} | Juego ID: {JUEGO_ACTIVO_ID or 'ninguno'} | Temp: {_ULTIMO_LIVE_STATE.get('temp', 0)} C")

    # 2. Salud de Subsistemas Hardware
    with _SALUD_LOCK:
        s_tdp = HW_SALUD.get("tdp", "desconocido")
        s_fan = HW_SALUD.get("fan", "desconocido")
        s_rgb = HW_SALUD.get("rgb", "desconocido")
    print("\n[2] HARDWARE / SYSFS")
    print(f"  [{'OK' if s_tdp == 'ok' else 'ERROR'}] Control TDP / Perfil: {s_tdp}")
    print(f"  [{'OK' if s_fan == 'ok' else 'ERROR'}] Curva Ventiladores: {s_fan}")
    if soporta_rgb():
        print(f"  [{'OK' if s_rgb == 'ok' else 'ALERTA'}] Iluminacion RGB: {s_rgb}")
    else:
        print("  [INFO] Iluminacion RGB: no soportado en este modelo")
    print(f"  [{'ALERTA' if ALERTA_TERMICA_ACTIVA else 'OK'}] Proteccion termica: {'ACTIVA (>90C)' if ALERTA_TERMICA_ACTIVA else 'normal'}")

    # 3. Puente Steam (ally-steam-bridge)
    br = _leer_doctor_bridge_peer()
    print("\n[3] PUENTE STEAM (ally-steam-bridge)")
    if not br:
        print("  [ALERTA] Sin datos recientes de ally-steam-bridge (servicio detenido o sin cambios aun)")
    else:
        age = max(0.0, time.time() - float(br.get("actualizado_ts", 0)))
        t_act = br.get("cef_targets_activos", 0)
        t_iny = br.get("targets_inyectados", 0)
        ws_loc = br.get("clientes_ws_local", 0)
        print(f"  [OK] PID Puente: {br.get('pid')} (actualizado hace {age:.1f}s)")
        print(f"  [{'OK' if t_act > 0 else 'ALERTA'}] Targets CEF Steam: {t_act} activos | {t_iny} inyectados")
        print(f"  [{'OK' if ws_loc > 0 else 'INFO'}] Clientes WebSocket QAM conectados: {ws_loc}")
        print(f"  [INFO] Entorno puente: {br.get('entorno_actual')} | Gamescope: {br.get('gamescope_activo')}")

    # 4. Widget KDE Plasma
    plasmoid_dir = os.path.expanduser("~/.local/share/plasma/plasmoids/org.ally.nativecontrol")
    if getattr(_CONTEXTO_PEER, "uid", None):
        try:
            import pwd
            plasmoid_dir = os.path.join(pwd.getpwuid(_CONTEXTO_PEER.uid).pw_dir, ".local/share/plasma/plasmoids/org.ally.nativecontrol")
        except Exception:
            pass
    print("\n[4] WIDGET KDE PLASMA")
    print(f"  [{'OK' if os.path.isdir(plasmoid_dir) else 'ALERTA'}] Plasmoid instalado: {plasmoid_dir}")
    print("==================================================")

def ejecutar_logs_sistema(args_extra):
    filtro = args_extra[0].lower() if args_extra else ""
    eventos = list(_DAEMON_LOGS)
    br = _leer_doctor_bridge_peer()
    if br and isinstance(br.get("logs"), list):
        eventos.extend(br["logs"])
    eventos.sort(key=lambda x: float(x.get("ts", 0)))
    if filtro in ("daemon", "root"):
        eventos = [e for e in eventos if "daemon" in e.get("servicio", "")]
    elif filtro in ("bridge", "steam"):
        eventos = [e for e in eventos if "bridge" in e.get("servicio", "")]
    elif filtro in ("error", "alerta"):
        eventos = [e for e in eventos if e.get("nivel", "").lower() in ("error", "alerta")]

    print(f"=== LOGS RECIENTES ALLY X ({len(eventos)} eventos) ===")
    if not eventos:
        print("  (Sin eventos registrados en memoria aun)")
        return
    for ev in eventos[-40:]:
        print(f"[{ev.get('hora', '--:--:--')}] [{ev.get('servicio', '?')}] [{ev.get('nivel', 'INFO')}] {ev.get('msg', '')} {('-> ' + ev['detalle']) if ev.get('detalle') else ''}")


def _validar_bloque_perfil_estricto(raw_dict, claves_permitidas, max_tdp_hw):
    if not isinstance(raw_dict, dict):
        return None
    limpio = {}
    modos_rgb_validos = set(MODOS_HW_AURA.keys()) | {
        "pulso", "static", "breath", "cycle", "rainbow", "off", "0", "1", "2", "3"
    }
    for k, v in raw_dict.items():
        if k not in claves_permitidas:
            continue
        if k in ("tdp_manual", "tdp_boost", "boost", "bateria_80", "smt", "gpu_manual", "rgb_activo", "vincular_fans", "vib_activa", "tactil"):
            if not isinstance(v, bool):
                return None
            limpio[k] = v
        elif k == "tdp":
            if not (isinstance(v, int) and not isinstance(v, bool) and 7 <= v <= max_tdp_hw):
                return None
            limpio[k] = v
        elif k == "perfil":
            if not (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 2):
                return None
            limpio[k] = v
        elif k == "gpu_max":
            _, max_gpu_hw = leer_rango_gpu()
            if not (isinstance(v, int) and not isinstance(v, bool) and 800 <= v <= max_gpu_hw):
                return None
            limpio[k] = v
        elif k == "rgb_brillo":
            if not (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100):
                return None
            limpio[k] = v
        elif k == "rgb_vel":
            if not (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 3):
                return None
            limpio[k] = v
        elif k in ("fan_pct", "cpu_pct", "gpu_pct", "vib_pct"):
            if not (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100):
                return None
            limpio[k] = v
        elif k == "rgb_modo":
            if not (isinstance(v, str) and v in modos_rgb_validos):
                return None
            limpio[k] = v
        elif k == "rgb":
            if not (isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in v)):
                return None
            limpio[k] = list(v)
        elif k == "modo_fan":
            if not (isinstance(v, str) and v in ("auto", "manual", "curva")):
                return None
            limpio[k] = v
        elif k == "curva":
            if not (isinstance(v, (list, tuple)) and len(v) == 8 and all(isinstance(p, int) and not isinstance(p, bool) and 0 <= p <= 100 for p in v)):
                return None
            limpio[k] = list(v)
    return limpio


def sanitizar_respaldo(raw_data, max_tdp_hw=30):
    if not isinstance(raw_data, dict):
        return None
    claves_raiz_conocidas = set(CLAVES_PERFIL) | {"sync_modos", "auto_ac_bat", "perfiles_modo", "perfiles_energia_idle", "perfiles_juego", "proteccion_termica", "sonido_ui", "mangohud_nivel"}
    if not any(k in claves_raiz_conocidas for k in raw_data.keys()):
        return None
    limpio = _validar_bloque_perfil_estricto(raw_data, CLAVES_PERFIL, max_tdp_hw)
    if limpio is None:
        return None
    for k_bool in ("sync_modos", "auto_ac_bat", "proteccion_termica", "sonido_ui"):
        if k_bool in raw_data:
            if not isinstance(raw_data[k_bool], bool):
                return None
            limpio[k_bool] = raw_data[k_bool]
    if "mangohud_nivel" in raw_data:
        v_mh = raw_data["mangohud_nivel"]
        if not (isinstance(v_mh, int) and not isinstance(v_mh, bool) and 0 <= v_mh <= 2):
            return None
        limpio["mangohud_nivel"] = v_mh
    pm = raw_data.get("perfiles_modo")
    if pm is not None:
        if not isinstance(pm, dict):
            return None
        pm_desk = _validar_bloque_perfil_estricto(pm.get("desktop", {}), CLAVES_PERFIL, max_tdp_hw)
        pm_game = _validar_bloque_perfil_estricto(pm.get("game", {}), CLAVES_PERFIL, max_tdp_hw)
        if pm_desk is None or pm_game is None:
            return None
        limpio["perfiles_modo"] = {"desktop": pm_desk, "game": pm_game}
    else:
        limpio["perfiles_modo"] = {"desktop": {}, "game": {}}

    pei = raw_data.get("perfiles_energia_idle")
    if pei is not None:
        if not isinstance(pei, dict):
            return None
        pei_limpio = {}
        for m_key in ("desktop", "game"):
            sub_m = pei.get(m_key, {})
            if not isinstance(sub_m, dict):
                return None
            b_ac = _validar_bloque_perfil_estricto(sub_m.get("ac", {}), CLAVES_PERFIL, max_tdp_hw)
            b_bat = _validar_bloque_perfil_estricto(sub_m.get("bateria", {}), CLAVES_PERFIL, max_tdp_hw)
            if b_ac is None or b_bat is None:
                return None
            pei_limpio[m_key] = {"ac": b_ac, "bateria": b_bat}
        limpio["perfiles_energia_idle"] = pei_limpio

    pj_raw = raw_data.get("perfiles_juego")
    pj_limpio = {}
    if pj_raw is not None:
        if not isinstance(pj_raw, dict) or len(pj_raw) > 500:
            return None
        for app_id, cfg_j in pj_raw.items():
            if not (isinstance(app_id, str) and app_id.isdigit() and 1 <= len(app_id) <= 12 and isinstance(cfg_j, dict)):
                return None
            bloque_j = _validar_bloque_perfil_estricto(cfg_j, CLAVES_JUEGO, max_tdp_hw)
            if bloque_j is None:
                return None
            if "nombre" in cfg_j:
                if not isinstance(cfg_j["nombre"], str):
                    return None
                bloque_j["nombre"] = cfg_j["nombre"][:120]
            if "es_steam" in cfg_j:
                if not isinstance(cfg_j["es_steam"], bool):
                    return None
                bloque_j["es_steam"] = cfg_j["es_steam"]
            if "activo" in cfg_j:
                if not isinstance(cfg_j["activo"], bool):
                    return None
                bloque_j["activo"] = cfg_j["activo"]
            if "ultimo_uso" in cfg_j:
                if not (isinstance(cfg_j["ultimo_uso"], int) and not isinstance(cfg_j["ultimo_uso"], bool) and cfg_j["ultimo_uso"] >= 0):
                    return None
                bloque_j["ultimo_uso"] = cfg_j["ultimo_uso"]
            pj_limpio[app_id] = bloque_j
    limpio["perfiles_juego"] = pj_limpio
    return limpio


def _validar_ruta_usuario(ruta_str, uid_peer):
    if not ruta_str or uid_peer is None:
        return None
    ruta_abs = os.path.abspath(ruta_str)
    if ruta_abs.startswith(("/etc/", "/usr/", "/bin/", "/sbin/", "/boot/", "/sys/", "/proc/", "/dev/", "/root/")):
        return None
    if os.path.islink(ruta_abs):
        return None
    padre = os.path.dirname(ruta_abs)
    try:
        st_dir = os.lstat(padre)
        if not stat.S_ISDIR(st_dir.st_mode) or (uid_peer != 0 and st_dir.st_uid != uid_peer):
            return None
        if os.path.exists(ruta_abs):
            st_f = os.lstat(ruta_abs)
            if not stat.S_ISREG(st_f.st_mode) or (uid_peer != 0 and st_f.st_uid != uid_peer):
                return None
    except Exception:
        return None
    return ruta_abs


def atender_cliente(conn):
    try:
        conn.settimeout(2.0)
        ok_peer, detalle_peer = validar_credenciales_peer(conn)
        if not ok_peer:
            print(f"SEGURIDAD_SOCKET_RECHAZADO: {detalle_peer}", flush=True)
            return
        _CONTEXTO_PEER.uid = _extraer_uid_peer(conn)
        data = b""
        while b"\n" not in data and len(data) < 4096:
            chunk = conn.recv(1024)
            if not chunk:
                break
            data += chunk
        req = json.loads(data.decode("utf-8").strip())
        argv = req.get("args", [])
        valido, err_msg = validar_argumentos_cli(argv)
        if not valido:
            resp = {"rc": 1, "out": f"ERROR: {err_msg}\n"}
        else:
            buf = io.StringIO()
            rc = 0
            with CMD_LOCK, contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                old_argv = sys.argv
                try:
                    sys.argv = [old_argv[0]] + argv
                    ejecutar_cli()
                except SystemExit as se:
                    rc = int(se.code) if isinstance(se.code, int) else 0
                finally:
                    sys.argv = old_argv
            resp = {"rc": rc, "out": buf.getvalue()}
        conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
    except Exception as e:
        try:
            conn.sendall((json.dumps({"rc": 1, "out": f"ERROR: {e}\n"}) + "\n").encode("utf-8"))
        except Exception:
            pass

        volcar_estado_vivo_ram()

    finally:
        conn.close()

def esperar_hardware_listo(timeout=10.0):
    inicio = time.monotonic()
    while time.monotonic() - inicio < timeout:
        acpi_ok = os.path.exists("/sys/firmware/acpi/platform_profile")
        drm_ok = os.path.exists("/dev/dri/renderD128")
        hwmon_ok = False
        try:
            for h in os.listdir("/sys/class/hwmon"):
                name_p = f"/sys/class/hwmon/{h}/name"
                if os.path.exists(name_p):
                    with open(name_p, "r") as f:
                        if "asus" in f.read().lower():
                            hwmon_ok = True
                            break
        except Exception:
            pass
        if acpi_ok and drm_ok and hwmon_ok:
            time.sleep(0.5)
            return True
        time.sleep(0.25)
    return False


HISTORY_60S_RUN = os.path.join(RUN_DIR, "history_60s.json")
_HIST_60S = {
    "temp": collections.deque(maxlen=60),
    "watts": collections.deque(maxlen=60),
    "bat_watts": collections.deque(maxlen=60),
    "cpu_uso": collections.deque(maxlen=60),
    "gpu_uso": collections.deque(maxlen=60),
    "ram_gb": collections.deque(maxlen=60),
    "vram_gb": collections.deque(maxlen=60),
}

def _leer_ram_vram_gb():
    ram_usada, ram_tot, vram_usada, vram_tot = 0.0, 0.0, 0.0, 0.0
    try:
        m_tot = m_avail = 0
        with open("/proc/meminfo", "r") as fm:
            for linea in fm:
                if linea.startswith("MemTotal:"):
                    m_tot = int(linea.split()[1])
                elif linea.startswith("MemAvailable:"):
                    m_avail = int(linea.split()[1])
                if m_tot and m_avail:
                    break
        if m_tot > 0:
            ram_tot = round(m_tot / 1048576.0, 1)
            ram_usada = round(max(0, m_tot - m_avail) / 1048576.0, 1)
    except Exception:
        pass
    try:
        gpu_dir = _CACHE_RUTAS_HW.get("amdgpu")
        if gpu_dir:
            dev_dir = os.path.join(gpu_dir, "device")
            vu_p = os.path.join(dev_dir, "mem_info_vram_used")
            vt_p = os.path.join(dev_dir, "mem_info_vram_total")
            if os.path.exists(vu_p) and os.path.exists(vt_p):
                with open(vu_p, "r") as f1, open(vt_p, "r") as f2:
                    vram_usada = round(int(f1.read().strip()) / 1073741824.0, 1)
                    vram_tot = round(int(f2.read().strip()) / 1073741824.0, 1)
    except Exception:
        pass
    return ram_usada, ram_tot, vram_usada, vram_tot

def bucle_telemetria_ram():
    ultimo_hist_ts = 0.0
    while DEMONIO_ACTIVO:
        if not SUSPENDIENDO_SISTEMA:
            volcar_estado_vivo_ram()
            ahora = time.monotonic()
            if (ahora - ultimo_hist_ts) >= 1.0 and isinstance(_ULTIMO_LIVE_STATE, dict):
                ultimo_hist_ts = ahora
                try:
                    _HIST_60S["temp"].append(int(_ULTIMO_LIVE_STATE.get("temp", 0) or 0))
                    _HIST_60S["watts"].append(round(float(_ULTIMO_LIVE_STATE.get("watts", 0.0) or 0.0), 1))
                    bw = round(float(_ULTIMO_LIVE_STATE.get("bat_watts", 0.0) or 0.0), 1)
                    _HIST_60S["bat_watts"].append(bw)
                    _HIST_60S["cpu_uso"].append(int(_ULTIMO_LIVE_STATE.get("cpu_uso", 0) or 0))
                    _HIST_60S["gpu_uso"].append(int(_ULTIMO_LIVE_STATE.get("gpu_uso", 0) or 0))
                    r_u, r_t, v_u, v_t = _leer_ram_vram_gb()
                    _HIST_60S["ram_gb"].append(r_u)
                    _HIST_60S["vram_gb"].append(v_u)
                    payload = {k: list(v) for k, v in _HIST_60S.items()}
                    payload["ram_total_gb"] = r_t
                    payload["vram_total_gb"] = v_t
                    escribir_json_atomico(HISTORY_60S_RUN, payload, 0o644, compacto=True)
                except Exception:
                    pass
        time.sleep(1.0)



def iniciar_demonio():
    global DEMONIO_ACTIVO, MODO_DESCARGA_ACTIVO, MODO_ACTUAL
    if os.geteuid() != 0:
        sys.exit("ERROR: --daemon requiere root")
    os.makedirs(RUN_DIR, mode=0o755, exist_ok=True)
    if os.path.exists(SOCKET_PATH):
        os.unlink(SOCKET_PATH)
    if os.path.exists(ALERTA_FLAG_FILE):
        try:
            os.unlink(ALERTA_FLAG_FILE)
        except Exception:
            pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCKET_PATH)
    os.chown(SOCKET_PATH, 0, obtener_gid_socket())
    os.chmod(SOCKET_PATH, 0o660)
    srv.listen(16)
    registrar_log_demonio("OK", "Demonio root iniciado y escuchando en socket Unix")
    srv.settimeout(1.0)
    signal.signal(signal.SIGTERM, lambda s, f: globals().update(DEMONIO_ACTIVO=False))
    signal.signal(signal.SIGINT, lambda s, f: globals().update(DEMONIO_ACTIVO=False))
    if os.path.exists(CACHE_TICK_FILE):
        try:
            os.remove(CACHE_TICK_FILE)
        except Exception:
            pass
    esperar_hardware_listo(10.0)
    if soporta_rgb():
        for _ in range(12):
            if any(n.startswith("hidraw") for n in os.listdir("/dev")):
                break
            time.sleep(0.5)

        try:
            if subprocess.run(["pgrep", "-x", "gamescope"], stdout=subprocess.DEVNULL).returncode == 0:
                MODO_ACTUAL = "game"
        except Exception:
            pass

        with CMD_LOCK:
            old_a = sys.argv
            sys.argv = [old_a[0], "boot"]
            try:
                ejecutar_cli()
            except SystemExit:
                pass
            finally:
                sys.argv = old_a

    if soporta_rgb():
        def _reaplicar_rgb_arranque():
            time.sleep(4.0)
            with CMD_LOCK:
                restaurar_boot()
        threading.Thread(target=_reaplicar_rgb_arranque, daemon=True).start()
    threading.Thread(target=vigilar_hardware, daemon=True).start()
    threading.Thread(target=bucle_telemetria_ram, daemon=True).start()
    threading.Thread(target=vigilar_input_descarga, daemon=True).start()


    try:
        verificar_salud_hardware(actualizar_ram=False)
        volcar_estado_vivo_ram()
        while DEMONIO_ACTIVO:
            try:
                conn, _ = srv.accept()
                threading.Thread(target=atender_cliente, args=(conn,), daemon=True).start()
            except socket.timeout:
                continue
    finally:
        srv.close()
        if os.path.exists(SOCKET_PATH):
            try:
                os.unlink(SOCKET_PATH)
            except Exception as e:
                registrar_log_demonio("WARN", f"No se pudo borrar socket al salir: {e}")
        if MODO_DESCARGA_ACTIVO:
            try:
                desactivar_modo_descarga(restaurar=False)
            except Exception as e:
                registrar_log_demonio("ERROR", f"Fallo al desactivar modo descarga al salir: {e}")
        try:
            estado = subprocess.run(
                ["systemctl", "is-system-running"],
                capture_output=True,
                text=True,
                timeout=1.0
            ).stdout.strip()
            if estado != "stopping":
                if CMD_LOCK.acquire(timeout=1.5):
                    try:
                        preparar_hardware_suspension()
                    finally:
                        CMD_LOCK.release()
                else:
                    registrar_log_demonio("WARN", "Timeout esperando CMD_LOCK al cerrar demonio")
            else:
                registrar_log_demonio("INFO", "Apagado/reinicio del sistema detectado; omitiendo reset de hardware")
        except Exception as e:
            registrar_log_demonio("ERROR", f"Error en limpieza final del demonio: {e}")


def cliente_socket(argv):
    if not os.path.exists(SOCKET_PATH):
        print("ERROR: Servicio ally-native-control no activo", file=sys.stderr)
        sys.exit(1)
    cli = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    cli.settimeout(3.0)
    cli.connect(SOCKET_PATH)
    cli.sendall((json.dumps({"args": argv}) + "\n").encode("utf-8"))
    raw = b""
    while b"\n" not in raw:
        ch = cli.recv(4096)
        if not ch:
            break
        raw += ch
    cli.close()
    res = json.loads(raw.decode("utf-8").strip())
    if res.get("out"):
        print(res["out"], end="")
    sys.exit(int(res.get("rc", 0)))


def ejecutar_cli():
    global SLEEP_FIN_MONOTONIC, MODO_ACTUAL, JUEGO_ACTIVO_ID, MODO_DESCARGA_ACTIVO, DESCARGA_ACCION_FIN, ULTIMO_VISTAZO_TS
    args = list(sys.argv)
    args.pop(0)
    if "--modo" in args:
        idx = args.index("--modo")
        if idx + 1 < len(args) and args[idx + 1] in ("desktop", "game"):
            MODO_ACTUAL = args[idx + 1]
        args.pop(idx)
        if idx < len(args):
            args.pop(idx)
    if not args:
        sys.exit(1)

    comando = args.pop(0)

    with _SALUD_LOCK:
        _est_tdp = HW_SALUD.get("tdp")
        _est_fan = HW_SALUD.get("fan")
        _est_rgb = HW_SALUD.get("rgb")

    if comando in ("tdp", "perfil", "boost", "smt", "gpu") and _est_tdp == "error":
        sys.exit(0)
    if comando in ("guardar_curva", "auto", "ambos", "cpu_fan", "gpu_fan") and _est_fan == "error":
        sys.exit(0)
    if comando in ("rgb", "rgb_live", "rgb_tick", "vibracion") and _est_rgb == "error":
        sys.exit(0)

    if comando not in ("estado", "rgb_tick", "boot", "ayuda"):
        registrar_actividad_manual()

    if comando in ("tdp", "perfil", "boost", "bateria", "viaje", "smt", "gpu", "guardar_curva", "auto", "ambos", "cpu_fan", "gpu_fan", "vibracion"):
        global GENERACION_HW
        GENERACION_HW += 1

    if comando == "proteccion_termica" and args:
        act_pt = (args.pop(0) == "1")
        est = cargar_estado_sistema()
        est["proteccion_termica"] = act_pt
        escribir_json_atomico(CONFIG_SISTEMA, est)
        if not act_pt and ALERTA_TERMICA_ACTIVA:
            cancelar_alerta_termica(restaurar=True)
        sys.exit(0)

    if ALERTA_TERMICA_ACTIVA:
        if comando in ("sync_modos", "auto_ac_bat"):
            cancelar_alerta_termica(restaurar=True)
        elif comando in ("aplicar_modo", "set_juego_activo", "toggle_perfil_juego", "borrar_perfil_juego"):
            cancelar_alerta_termica(restaurar=False)
        elif comando in ("tdp", "perfil", "boost", "guardar_curva", "auto", "ambos", "cpu_fan", "gpu_fan", "rgb", "rgb_live", "vibracion", "smt", "bateria", "viaje"):
            cancelar_alerta_termica(restaurar=False, esperar_enfriamiento=True)

    if MODO_DESCARGA_ACTIVO:
        if comando in ("sync_modos", "auto_ac_bat"):
            sys.exit(0)
        elif comando in ("tdp", "perfil", "boost", "gpu", "guardar_curva", "auto", "ambos", "cpu_fan", "gpu_fan", "rgb", "rgb_live", "smt", "bateria", "viaje"):
            desactivar_modo_descarga(restaurar=True)

    if comando == "estado":
        leer_estado()
        sys.exit(0)

    elif comando == "sleep_timer" and args:
        global SLEEP_FIN_MONOTONIC, SLEEP_ACCION_FIN
        sub = args[0]
        if sub == "cancel":
            SLEEP_FIN_MONOTONIC = None
            SLEEP_ACCION_FIN = "suspend"
            volcar_estado_vivo_ram()
        elif sub == "set" and len(args) > 1:
            try:
                mins = max(1, int(args[1]))
                accion = args[2] if (len(args) > 2 and args[2] in ("suspend", "poweroff")) else "suspend"
                if MODO_DESCARGA_ACTIVO:
                    desactivar_modo_descarga()
                SLEEP_ACCION_FIN = accion
                SLEEP_FIN_MONOTONIC = time.monotonic() + (mins * 60)
                volcar_estado_vivo_ram()
            except Exception:
                pass

    elif comando == "forzar_cierre_juego":
        aid = args[0] if args else ""
        forzar_cierre_juego_root(aid)
        sys.exit(0)

    elif comando == "modo_descarga" and args:
        sub = args[0]
        if sub == "on":
            if len(args) > 1 and args[1] in ("none", "suspend", "poweroff"):
                DESCARGA_ACCION_FIN = args[1]
            activar_modo_descarga()
        elif sub == "off":
            desactivar_modo_descarga(restaurar=True)
        elif sub == "accion" and len(args) > 1:
            if args[1] in ("none", "suspend", "poweroff"):
                DESCARGA_ACCION_FIN = args[1]
                volcar_estado_vivo_ram()
        elif sub == "vistazo" and MODO_DESCARGA_ACTIVO:
            ULTIMO_VISTAZO_TS = time.monotonic()
            if PANTALLA_APAGADA_ACTUAL:
                atenuar_backlight_aviso_25()
            volcar_estado_vivo_ram()
        sys.exit(0)

    elif comando == "sync_modos" and args:
        activo = args.pop(0) == "1"
        est = cargar_estado_sistema()
        pj = est.get("perfiles_juego", {}).get(JUEGO_ACTIVO_ID) if (MODO_ACTUAL == "game" and JUEGO_ACTIVO_ID) else None
        if isinstance(pj, dict) and pj.get("activo", False):
            sys.exit(0)
        est["sync_modos"] = activo
        if activo:
            origen = MODO_ACTUAL
            destino = "desktop" if origen == "game" else "game"
            maestro = dict(est["perfiles_modo"].get(origen, {}))
            if not maestro:
                maestro = {k: est[k] for k in CLAVES_PERFIL if k in est}
            est["perfiles_modo"][origen] = dict(maestro)
            est["perfiles_modo"][destino] = dict(maestro)
            est.update(maestro)
            if isinstance(est.get("perfiles_energia_idle"), dict) and origen in est["perfiles_energia_idle"]:
                est["perfiles_energia_idle"][destino] = copy.deepcopy(est["perfiles_energia_idle"][origen])
                if est.get("auto_ac_bat", False):
                    rama_act = "ac" if cargador_conectado() else "bateria"
                    est.update(est["perfiles_energia_idle"][origen].get(rama_act, {}))
        escribir_json_atomico(CONFIG_SISTEMA, est)
        if activo:
            restaurar_boot(forzar=False)
        volcar_estado_vivo_ram()
        encolar_osd_perfil("modo", delay_seg=0.8)
        sys.exit(0)


    elif comando == "auto_ac_bat" and args:
        activo = args.pop(0) == "1"
        est = cargar_estado_sistema()
        pj = obtener_perfil_juego_activo(est)
        if pj is not None:
            sys.exit(0)
        est["auto_ac_bat"] = activo
        origen = "game" if MODO_ACTUAL == "game" else "desktop"
        destino = "desktop" if origen == "game" else "game"
        if activo:
            if est.get("sync_modos", False):
                est["perfiles_energia_idle"][destino] = copy.deepcopy(est["perfiles_energia_idle"][origen])
            rama_act = "ac" if cargador_conectado() else "bateria"
            p_idle = (est.get("perfiles_energia_idle") or {}).get(origen, {}).get(rama_act, {})
            if p_idle:
                est.update(p_idle)
        else:
            p_modo = (est.get("perfiles_modo") or {}).get(origen, {})
            if p_modo:
                est.update(p_modo)
        escribir_json_atomico(CONFIG_SISTEMA, est)
        restaurar_boot(forzar=False)
        volcar_estado_vivo_ram()
        encolar_osd_perfil("modo", delay_seg=0.8)
        sys.exit(0)


    elif comando == "sonido_ui" and args:
        est = cargar_estado_sistema()
        est["sonido_ui"] = (args.pop(0) == "1")
        escribir_json_atomico(CONFIG_SISTEMA, est)
        sys.exit(0)

    elif comando == "aplicar_modo" and args:
        objetivo = "game" if args.pop(0) == "game" else "desktop"
        MODO_ACTUAL = objetivo
        if objetivo == "desktop":
            SLEEP_FIN_MONOTONIC = None
            if MODO_DESCARGA_ACTIVO:
                desactivar_modo_descarga(restaurar=False)
        est = cargar_estado_sistema()
        if est.get("auto_ac_bat", False):
            rama_act = "ac" if cargador_conectado() else "bateria"
            p = est.get("perfiles_energia_idle", {}).get(objetivo, {}).get(rama_act, {})
            if p:
                est.update(p)
                escribir_json_atomico(CONFIG_SISTEMA, est)
        elif not est.get("sync_modos", True):
            p = est["perfiles_modo"].get(objetivo, {})
            if p:
                est.update(p)
                escribir_json_atomico(CONFIG_SISTEMA, est)
        restaurar_boot(forzar=False)
        volcar_estado_vivo_ram()
        sys.exit(0)



    elif comando == "perfil" and args:
        ajustar_perfil(args.pop(0))
        sys.exit(0)
    elif comando == "tdp" and args:
        w_arg = args.pop(0)
        b_arg = (args.pop(0) == "1") if args else None
        ajustar_tdp(w_arg, b_arg)
        sys.exit(0)
    elif comando == "boost" and args:
        ajustar_boost(args.pop(0))
        sys.exit(0)
    elif comando == "bateria" and args:
        ajustar_bateria(args.pop(0))
        sys.exit(0)
    elif comando == "viaje" and args:
        ajustar_modo_viaje(args.pop(0))
        sys.exit(0)
    elif comando == "smt" and args:
        ajustar_smt(args.pop(0))
        sys.exit(0)
    elif comando == "gpu" and args:
        modo_g = args.pop(0)
        if modo_g == "auto":
            ajustar_gpu(False)
        elif args:
            ajustar_gpu(True, args.pop(0))
        sys.exit(0)
    elif comando == "boot":
        restaurar_boot()
        sys.exit(0)
    elif comando == "rgb" and len(args) >= 5:
        activo_arg = args[5] if len(args) >= 6 else True
        vel_arg = args[6] if len(args) >= 7 else 2
        ajustar_rgb(args[0], args[1], args[2], args[3], args[4], activo_arg, vel_arg)
        sys.exit(0)
    elif comando == "rgb_live" and len(args) >= 5:
        if soporta_rgb():
            m_rgb, r_s, g_s, b_s, br_s = args[:5]
            vel_live = int(args[5]) if len(args) >= 6 else 2
            rc, gc, bc = calcular_color_dinamico(m_rgb, int(r_s), int(g_s), int(b_s))
            m_hw, v_hw = resolver_modo_vel(m_rgb, vel_live)
            escribir_led_rgb(rc, gc, bc, int(br_s), modo_hw=m_hw, vel=v_hw, actualizar_energia=False)
        sys.exit(0)
    elif comando == "vibracion" and len(args) >= 2:
        pct_v = int(args[0])
        act_v = str(args[1]).lower() in ("1", "true", "si")
        probar_v = args[2] if len(args) >= 3 else ""
        ajustar_vibracion(pct_v, act_v, probar_v)
        sys.exit(0)

    elif comando == "tactil" and args:
        global TACTIL_OVERLAY_STEAM
        sub_t = str(args.pop(0)).strip()
        if sub_t == "overlay_on":
            TACTIL_OVERLAY_STEAM = True
            sincronizar_tactil_efectivo()
            volcar_estado_vivo_ram()
        elif sub_t == "overlay_off":
            TACTIL_OVERLAY_STEAM = False
            sincronizar_tactil_efectivo()
            volcar_estado_vivo_ram()
        else:
            ajustar_tactil(sub_t)
        sys.exit(0)



    elif comando == "rgb_tick":
        if soporta_rgb() and not MODO_DESCARGA_ACTIVO:
            est = cargar_estado_sistema()
            st = resolver_config_efectiva(est)
            m = st.get("rgb_modo", "fijo")
            br = int(st.get("rgb_brillo", 80))
            if m in ("bateria", "temp", "hora") and br > 0:
                rgb_base = st.get("rgb", [0, 210, 255])
                rc, gc, bc = calcular_color_dinamico(m, int(rgb_base[0]), int(rgb_base[1]), int(rgb_base[2]))
                m_hw, v_hw = resolver_modo_vel(m, st.get("rgb_vel", 2))
                cache_file = CACHE_TICK_FILE
                firma = f"{rc},{gc},{bc},{br},{m_hw}"
                prev = open(cache_file).read().strip() if os.path.exists(cache_file) else ""
                if firma != prev:
                    escribir_led_rgb(rc, gc, bc, br, modo_hw=m_hw, vel=v_hw)
                    with open(cache_file, "w") as cf:
                        cf.write(firma)
        sys.exit(0)
    elif comando == "guardar_curva" and args:
        puntos = [int(x) for x in args.pop(0).split(",")]
        if len(puntos) == 8:
            guardar_estado_sistema("modo_fan", "curva")
            guardar_estado_sistema("curva", puntos)
            carpeta_curva = buscar_hwmon("asus_custom_fan_curve")
            if carpeta_curva:
                aplicar_puntos(carpeta_curva, ("pwm1", "pwm2"), puntos)
        sys.exit(0)

    carpeta_curva = buscar_hwmon("asus_custom_fan_curve")
    if not carpeta_curva:
        sys.exit(1)

    if comando == "auto":
        cambiar_modo(carpeta_curva, "auto")
        guardar_estado_sistema("modo_fan", "auto")
    elif comando in ("ambos", "cpu_fan", "gpu_fan") and args:
        pct = int(args.pop(0))
        guardar_estado_sistema("modo_fan", "manual")
        if comando == "ambos":
            guardar_estado_sistema("vincular_fans", True)
            guardar_estado_sistema("fan_pct", pct)
            guardar_estado_sistema("cpu_pct", pct)
            guardar_estado_sistema("gpu_pct", pct)
            aplicar_puntos(carpeta_curva, ("pwm1", "pwm2"), [pct] * 8)
        else:
            guardar_estado_sistema("vincular_fans", False)
            if comando == "cpu_fan":
                guardar_estado_sistema("cpu_pct", pct)
            else:
                guardar_estado_sistema("gpu_pct", pct)
            est_actual = cargar_estado_sistema()
            st = resolver_config_efectiva(est_actual)
            c_pct = pct if comando == "cpu_fan" else int(st.get("cpu_pct", 50))
            g_pct = pct if comando == "gpu_fan" else int(st.get("gpu_pct", 50))
            aplicar_puntos_separados(carpeta_curva, [c_pct] * 8, [g_pct] * 8)

    elif comando == "set_juego_activo" and args:
        tenia_pj = (obtener_perfil_juego_activo(cargar_estado_sistema()) is not None)
        raw_id = str(args.pop(0)).strip()
        _escribir_tactil_ram(None)

        if raw_id == "none" or not raw_id.isdigit() or len(raw_id) > 20:
            JUEGO_ACTIVO_ID = None
        else:
            JUEGO_ACTIVO_ID = raw_id
        restaurar_boot(forzar=False)
        volcar_estado_vivo_ram()
        if (obtener_perfil_juego_activo(cargar_estado_sistema()) is not None) != tenia_pj:
            encolar_osd_perfil("juego", delay_seg=0.6)
        sys.exit(0)


    elif comando == "toggle_perfil_juego" and len(args) >= 2:
        app_id = str(args[0]).strip()
        activar = str(args[1]).strip() == "1"
        es_steam = (str(args[2]).strip() == "1") if len(args) >= 3 else (len(app_id) <= 9)
        if app_id.isdigit() and len(app_id) <= 20:
            est = cargar_estado_sistema()
            tenia_pj = (obtener_perfil_juego_activo(est) is not None)
            perfiles_j = est.setdefault("perfiles_juego", {})
            if activar:
                if app_id not in perfiles_j:
                    if len(perfiles_j) >= MAX_PERFILES_JUEGO:
                        sys.exit(1)
                    base_actual = resolver_config_efectiva(est)
                    nuevo_p = {k: base_actual[k] for k in CLAVES_JUEGO if k in base_actual}
                    nuevo_p["activo"] = True
                    nuevo_p["es_steam"] = es_steam
                    nuevo_p["ultimo_uso"] = int(time.time())
                    perfiles_j[app_id] = nuevo_p
                else:
                    perfiles_j[app_id]["activo"] = True
                    perfiles_j[app_id]["ultimo_uso"] = int(time.time())
                JUEGO_ACTIVO_ID = app_id
            else:
                if app_id in perfiles_j:
                    perfiles_j[app_id]["activo"] = False
                _escribir_tactil_ram(None)
            escribir_json_atomico(CONFIG_SISTEMA, est)
            restaurar_boot(forzar=False)
            sincronizar_tactil_efectivo(est)
            volcar_estado_vivo_ram()
            if (obtener_perfil_juego_activo(est) is not None) != tenia_pj:
                encolar_osd_perfil("juego", delay_seg=0.6)
        sys.exit(0)


    elif comando == "borrar_perfil_juego" and args:
        app_id = str(args[0]).strip()
        if app_id.isdigit() and len(app_id) <= 20:
            est = cargar_estado_sistema()
            tenia_pj = (obtener_perfil_juego_activo(est) is not None)
            if app_id in est.setdefault("perfiles_juego", {}):
                est["perfiles_juego"].pop(app_id, None)
                escribir_json_atomico(CONFIG_SISTEMA, est)
                if JUEGO_ACTIVO_ID == app_id:
                    JUEGO_ACTIVO_ID = None
                restaurar_boot(forzar=False)
                volcar_estado_vivo_ram()
                if (obtener_perfil_juego_activo(est) is not None) != tenia_pj:
                    encolar_osd_perfil("juego", delay_seg=0.6)
        sys.exit(0)



    elif comando == "limpiar_huerfanos" and args:
        ids_instalados = {x.strip() for x in args[0].split(",") if x.strip().isdigit()}
        # Regla de seguridad: nunca limpiar si llega lista vacía (posible disco/SD desmontado)
        if ids_instalados:
            est = cargar_estado_sistema()
            perfiles_j = est.setdefault("perfiles_juego", {})
            a_borrar = [
                aid for aid, data in perfiles_j.items()
                if isinstance(data, dict) and data.get("es_steam", True) and aid not in ids_instalados
            ]
            if a_borrar:
                for aid in a_borrar:
                    perfiles_j.pop(aid, None)
                escribir_json_atomico(CONFIG_SISTEMA, est)
            sys.exit(0)

    elif comando == "reparar_hw" and args:
        sub = args[0].strip()
        if sub in ("tdp", "fan", "rgb"):
            with _SALUD_LOCK:
                if HW_INTENTOS[sub] < 2 and HW_SALUD[sub] != "reparando":
                    HW_INTENTOS[sub] += 1
                    HW_SALUD[sub] = "reparando"
                    volcar_estado_vivo_ram()
                    threading.Thread(target=_hilo_reparar_subsistema, args=(sub,), daemon=True).start()
        sys.exit(0)

    elif comando == "exportar_backup" and args:
        uid_peer = getattr(_CONTEXTO_PEER, "uid", os.geteuid())
        ruta_ok = _validar_ruta_usuario(args[0], uid_peer)
        if not ruta_ok:
            print("BACKUP_ERR")
            sys.exit(0)
        try:
            est = cargar_estado_sistema()
            tmp_out = f"{ruta_ok}.tmp.{os.getpid()}"
            with open(tmp_out, "w", encoding="utf-8") as f:
                json.dump(est, f, indent=2, ensure_ascii=False)
            if uid_peer and uid_peer != 0:
                os.chown(tmp_out, uid_peer, -1)
            os.chmod(tmp_out, 0o600)
            os.replace(tmp_out, ruta_ok)
            print("BACKUP_EXPORT_OK")
        except Exception:
            print("BACKUP_ERR")
            sys.exit(0)
        sys.exit(0)

    elif comando == "importar_backup" and args:
        uid_peer = getattr(_CONTEXTO_PEER, "uid", os.geteuid())
        ruta_ok = _validar_ruta_usuario(args[0], uid_peer)
        if not ruta_ok or not os.path.exists(ruta_ok):
            print("BACKUP_ERR")
            sys.exit(0)
        try:
            if os.lstat(ruta_ok).st_size > 512 * 1024:
                print("BACKUP_ERR")
                sys.exit(0)
            with open(ruta_ok, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
            max_tdp_hw = 30
            try:
                p_max = "/sys/devices/platform/asus-nb-wmi/ppt_pl1_spl/max_value"
                if not os.path.exists(p_max):
                    import glob as _g
                    cands = _g.glob("/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value")
                    p_max = cands[0] if cands else ""
                if p_max and os.path.exists(p_max):
                    with open(p_max, "r") as fm:
                        max_tdp_hw = max(30, min(45, int(fm.read().strip())))
            except Exception:
                pass
            est_limpio = sanitizar_respaldo(raw_data, max_tdp_hw=max_tdp_hw)
            if est_limpio is None:
                print("BACKUP_ERR")
                sys.exit(0)

            est_base = cargar_estado_sistema()
            for k_def, v_def in est_base.items():
                if k_def not in est_limpio:
                    est_limpio[k_def] = v_def
            for m_key in ("desktop", "game"):
                pm_base = est_base.get("perfiles_modo", {}).get(m_key, {})
                pm_imp = est_limpio["perfiles_modo"].get(m_key, {})
                for k_def, v_def in pm_base.items():
                    if k_def not in pm_imp:
                        pm_imp[k_def] = v_def
            escribir_json_atomico(CONFIG_SISTEMA, est_limpio)
            restaurar_boot()
            volcar_estado_vivo_ram()
            print("BACKUP_IMPORT_OK")

        except Exception:
            print("BACKUP_ERR")
            sys.exit(0)
        sys.exit(0)

    elif comando == "doctor":
        ejecutar_doctor_sistema()
        sys.exit(0)

    elif comando == "logs":
        ejecutar_logs_sistema(args)
        sys.exit(0)

    else:
        print("Uso: ally_native_control.py [--modo desktop|game] <comando> [args]")
        print("Comandos:", ", ".join(sorted(COMANDOS_VALIDOS)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--daemon":
        iniciar_demonio()
    elif os.geteuid() != 0 and (len(sys.argv) <= 1 or sys.argv[1] not in ("ayuda", "help", "--help", "-h")):
        cliente_socket(sys.argv[1:])
    else:
        with CMD_LOCK:
            ejecutar_cli()
