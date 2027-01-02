#!/usr/bin/env python3
import asyncio
import json
import os
import subprocess
import time
import http.client
import websockets
import shutil
import base64
import glob
import re
import struct
import socket
import threading
import ctypes
import locale
import zlib
import secrets
import select
from collections import deque


SCRIPT_ALLY = "/etc/ally-native-control/ally_native_control.py"
SCRIPT_ESTADO = os.path.expanduser("~/.local/share/plasma/plasmoids/org.ally.nativecontrol/contents/scripts/estado.sh")
CONFIG_SISTEMA = "/etc/ally-native-control.json"
BRIDGE_DOCTOR_RUN = f"/run/user/{os.getuid()}/ally_steam_bridge_doctor.json"

ULTIMO_CMD_TS = 0.0

_BRIDGE_LOGS = deque(maxlen=100)
_BRIDGE_DOC_CACHE = {}

def registrar_log_bridge(nivel, msg, detalle=""):
    ts_str = time.strftime("%H:%M:%S")
    entrada = {
        "ts": time.time(),
        "hora": ts_str,
        "servicio": "steam-bridge",
        "nivel": str(nivel).upper(),
        "msg": str(msg),
        "detalle": str(detalle),
    }
    _BRIDGE_LOGS.append(entrada)

def actualizar_doctor_bridge(forzar=False, **campos):
    global _BRIDGE_DOC_CACHE
    nuevo = dict(_BRIDGE_DOC_CACHE)
    nuevo.update(campos)
    if not forzar and nuevo == _BRIDGE_DOC_CACHE:
        return
    _BRIDGE_DOC_CACHE = nuevo
    payload = dict(nuevo)
    payload["pid"] = os.getpid()
    payload["actualizado_ts"] = time.time()
    payload["logs"] = list(_BRIDGE_LOGS)
    try:
        os.makedirs(os.path.dirname(BRIDGE_DOCTOR_RUN), exist_ok=True)
        tmp = f"{BRIDGE_DOCTOR_RUN}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
        os.replace(tmp, BRIDGE_DOCTOR_RUN)
    except Exception:
        try:
            os.unlink(tmp)
        except Exception:
            pass


HUD_NIVEL_2_ALLY = (
    "legacy_layout=0\n"
    "horizontal\n"
    "hud_no_margin\n"
    "table_columns=20\n"
    "fps\n"
    "fps_text=FPS\n"
    "frame_timing=1\n"
    "frametime=0\n"
    "cpu_stats\n"
    "cpu_temp\n"
    "cpu_power\n"
    "gpu_stats\n"
    "gpu_temp\n"
    "gpu_power\n"
    "ram\n"
    "vram\n"
    "battery\n"
    "battery_watt\n"
    "battery_time\n"
    "time\n"
    "time_format=%H:%M\n"
    "# Ally Native Control HUD v2\n"
)

PRESETS_ALLY_COMPLETO = (
    "[preset 1]\n"
    "legacy_layout=0\n"
    "fps_only\n"
    "hud_no_margin\n\n"
    "[preset 2]\n"
    + HUD_NIVEL_2_ALLY + "\n"
    "[preset 3]\n"
    "legacy_layout=0\n"
    "battery\n"
    "battery_time\n"
    "gpu_stats\n"
    "gpu_temp\n"
    "cpu_stats\n"
    "cpu_temp\n"
    "ram\n"
    "vram\n"
    "fps\n"
    "frame_timing=1\n"
    "frametime=1\n\n"
    "[preset 4]\n"
    "legacy_layout=0\n"
    "fps\n"
    "frametime\n"
    "frame_timing=1\n"
    "cpu_stats\n"
    "cpu_temp\n"
    "cpu_power\n"
    "cpu_mhz\n"
    "core_load\n"
    "gpu_stats\n"
    "gpu_temp\n"
    "gpu_power\n"
    "gpu_core_clock\n"
    "gpu_mem_clock\n"
    "ram\n"
    "vram\n"
    "battery\n"
    "battery_watt\n"
    "battery_time\n"
    "fsr\n"
    "hdr\n"
    "refresh_rate\n"
    "resolution\n"
    "engine_version\n"
    "arch\n"
    "wine\n"
    "# Ally Native Control HUD v2\n"
)

_ULTIMOS_MANGO_MTIME = {}

def _detectar_rutas_mangohud_sesion():
    rutas = set()
    uid = os.getuid()
    for pat in (
        f"/run/user/{uid}/gamescope.*/mangohud.config",
        f"/run/user/{uid}/mangohud*",
        "/tmp/mangohud*",
    ):
        for r in glob.glob(pat):
            if os.path.isfile(r):
                rutas.add(r)

    try:
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                with open(f"/proc/{p}/comm", "r") as fc:
                    comm = fc.read().strip()
                if comm not in ("mangoapp", "gamescope", "gamescope-wl"):
                    continue
                with open(f"/proc/{p}/environ", "rb") as fe:
                    env_txt = fe.read().decode("utf-8", errors="ignore")
                for m in re.finditer(r"MANGOHUD_(?:CONFIG|PRESETS)FILE=([^\x00]+)", env_txt):
                    ruta_env = m.group(1).strip()
                    if ruta_env and os.path.isfile(ruta_env):
                        rutas.add(ruta_env)
            except Exception:
                continue
    except Exception:
        pass
    return rutas

_ULTIMO_MANGO_CHECK = 0.0

def sincronizar_mangohud_n2():
    global _ULTIMO_MANGO_CHECK
    ahora = time.monotonic()
    if ahora - _ULTIMO_MANGO_CHECK < 5.0:
        return
    _ULTIMO_MANGO_CHECK = ahora
    if os.path.isdir(os.path.expanduser("~/homebrew/plugins/MangoPeel")):
        return


    rutas_mango = _detectar_rutas_mangohud_sesion()
    if not rutas_mango:
        return

    for cfg_path in rutas_mango:
        try:
            mtime = os.path.getmtime(cfg_path)
            if _ULTIMOS_MANGO_MTIME.get(cfg_path) == mtime:
                continue
            with open(cfg_path, "r+", encoding="utf-8", errors="ignore") as f:
                contenido = f.read()
                if "horizontal" in contenido and "# Ally Native Control HUD v2" not in contenido:
                    f.seek(0)
                    f.write(HUD_NIVEL_2_ALLY)
                    f.truncate()
                    f.flush()
            _ULTIMOS_MANGO_MTIME[cfg_path] = os.path.getmtime(cfg_path)
        except Exception:
            pass

    # 2. Presets completos (incluyendo [preset 1] fps_only para no perder los FPS blancos)
    for p_conf in (
        os.path.expanduser("~/.config/MangoHud/presets.conf"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.config/MangoHud/presets.conf"),
    ):
        try:
            carpeta = os.path.dirname(p_conf)
            if ".var/app/" in p_conf and not os.path.isdir(os.path.dirname(carpeta)):
                continue
            os.makedirs(carpeta, exist_ok=True)
            if os.path.isfile(p_conf):
                with open(p_conf, "r", encoding="utf-8", errors="ignore") as f:
                    if "[preset 1]" in f.read() and "# Ally Native Control HUD" in f.read():
                        continue
            with open(p_conf, "w", encoding="utf-8") as f:
                f.write(PRESETS_ALLY_COMPLETO)
        except Exception:
            pass



_cef_http_conn = None

def obtener_targets():
    global _cef_http_conn
    for _ in range(2):
        try:
            if _cef_http_conn is None:
                _cef_http_conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=1.0)
            _cef_http_conn.request("GET", "/json")
            resp = _cef_http_conn.getresponse()
            data = resp.read()
            if resp.status == 200:
                return json.loads(data)
        except Exception:
            try:
                if _cef_http_conn is not None:
                    _cef_http_conn.close()
            except Exception:
                pass
            _cef_http_conn = None
    return []



def ejecutar_ally(args, modo="game"):
    sock_path = "/run/ally-native-control.sock"
    if os.path.exists(sock_path):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cli:
                cli.settimeout(2.0)
                cli.connect(sock_path)
                cli.sendall((json.dumps({"args": ["--modo", modo] + args}) + "\n").encode("utf-8"))
                cli.recv(4096)
            return
        except Exception:
            pass
    subprocess.run(["/usr/bin/python3", SCRIPT_ALLY, "--modo", modo] + args, capture_output=True, text=True)



async def ejecutar_ally_async(args, modo="game"):
    global ULTIMO_CMD_TS
    ULTIMO_CMD_TS = time.monotonic()
    await asyncio.to_thread(ejecutar_ally, args, modo)
    ULTIMO_CMD_TS = time.monotonic()
    invalidar_cache_estado_sh()


JUEGO_ACTUAL_ID = ""
GRAFICAS_QAM_ABIERTAS = False
JUEGO_ICONO_B64 = ""
_CACHE_BASE_SH = None
_CACHE_BASE_SH_TS = 0.0

def invalidar_cache_estado_sh():
    global _CACHE_BASE_SH_TS
    _CACHE_BASE_SH_TS = 0.0

def leer_estado_str():
    global _CACHE_BASE_SH, _CACHE_BASE_SH_TS
    live_st = _leer_live_state()
    if isinstance(live_st, dict) and live_st:
        datos = dict(live_st)
        jid = JUEGO_ACTUAL_ID or datos.get("juego_activo_id", "")
        datos["juego_activo_id"] = jid
        datos["juego_icono_b64"] = JUEGO_ICONO_B64 if jid else ""
        pj = datos.get("perfiles_juego", {}).get(jid) if jid else None
        datos["juego_tiene_perfil"] = isinstance(pj, dict)
        datos["juego_perfil_activo"] = bool(pj.get("activo", False)) if isinstance(pj, dict) else False
        return json.dumps(datos)

    ahora = time.monotonic()
    if _CACHE_BASE_SH is None or (ahora - _CACHE_BASE_SH_TS) > 15.0:
        res_sh = subprocess.run(["/bin/bash", SCRIPT_ESTADO], capture_output=True, text=True)
        _CACHE_BASE_SH = json.loads(res_sh.stdout.strip() or "{}")
        _CACHE_BASE_SH_TS = ahora
    return json.dumps(_CACHE_BASE_SH)


def _dimensiones_imagen(ruta):
    try:
        with open(ruta, "rb") as f:
            cab = f.read(32)
            if cab.startswith(b"\x89PNG\r\n\x1a\n") and len(cab) >= 24:
                w, h = struct.unpack(">LL", cab[16:24])
                return w, h
            if cab.startswith(b"\xff\xd8"):
                f.seek(2)
                while True:
                    b = f.read(1)
                    if not b:
                        break
                    while b == b"\xff":
                        b = f.read(1)
                    if not b:
                        break
                    marker = b[0]
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                        f.read(3)
                        h, w = struct.unpack(">HH", f.read(4))
                        return w, h
                    if marker in (0xD8, 0xD9):
                        continue
                    seg_len = struct.unpack(">H", f.read(2))[0]
                    f.seek(seg_len - 2, 1)
    except Exception:
        pass
    return 0, 0


_CACHE_ICONOS_JUEGO = {}

def obtener_icono_juego_b64(app_id):
    if not app_id or not str(app_id).isdigit():
        return ""
    aid = str(app_id)
    if aid in _CACHE_ICONOS_JUEGO:
        return _CACHE_ICONOS_JUEGO[aid]
    bases = [
        os.path.expanduser("~/.local/share/Steam/appcache/librarycache"),
        os.path.expanduser("~/.steam/steam/appcache/librarycache"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.local/share/Steam/appcache/librarycache"),
    ]
    candidatos = []
    for base in bases:
        if not os.path.isdir(base):
            continue
        for pat in (
            os.path.join(base, f"{aid}_icon.*"),
            os.path.join(base, aid, "*icon*"),
            os.path.join(base, aid, "*", "*icon*"),
            os.path.join(base, aid, "*.jpg"),
            os.path.join(base, aid, "*.png"),
            os.path.join(base, aid, "*", "*.jpg"),
            os.path.join(base, aid, "*", "*.png"),
        ):
            candidatos.extend(glob.glob(pat))

    for grid_dir in glob.glob(os.path.expanduser("~/.local/share/Steam/userdata/*/config/grid")):
        candidatos.extend(glob.glob(os.path.join(grid_dir, f"{aid}*")))

    mejor_ruta = ""
    mejor_puntaje = -1
    vistos = set()

    for ruta in candidatos:
        if ruta in vistos or not os.path.isfile(ruta):
            continue
        vistos.add(ruta)
        tam = os.path.getsize(ruta)
        if tam < 300 or tam > 400_000:
            continue
        w, h = _dimensiones_imagen(ruta)
        if w <= 0 or h <= 0:
            continue
        ratio = w / float(h)
        es_cuadrado = 0.85 <= ratio <= 1.18
        es_raiz_appid = os.path.basename(os.path.dirname(ruta)) == aid
        puntaje = 0
        if "icon" in os.path.basename(ruta).lower():
            puntaje += 500
        if es_raiz_appid and es_cuadrado:
            puntaje += 3000 + w
        elif es_cuadrado:
            puntaje += 1000 + min(w, 512)
        else:
            puntaje += min(w, 300)
        if puntaje > mejor_puntaje:
            mejor_puntaje = puntaje
            mejor_ruta = ruta

    if mejor_ruta:
        try:
            mime = "image/png" if mejor_ruta.lower().endswith(".png") else "image/jpeg"
            with open(mejor_ruta, "rb") as img_f:
                b64 = base64.b64encode(img_f.read()).decode("ascii")
            _CACHE_ICONOS_JUEGO[aid] = f"data:{mime};base64,{b64}"
            return f"data:{mime};base64,{b64}"
        except Exception:
            pass
    return ""


def obtener_juegos_steam_instalados():
    steam_dirs = [
        os.path.expanduser("~/.local/share/Steam"),
        os.path.expanduser("~/.steam/steam"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.local/share/Steam"),
    ]
    steam_root = next((d for d in steam_dirs if os.path.isdir(os.path.join(d, "steamapps"))), None)
    if not steam_root:
        return set()

    bibliotecas = [os.path.join(steam_root, "steamapps")]
    vdf_path = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
    if os.path.isfile(vdf_path):
        try:
            with open(vdf_path, "r", encoding="utf-8", errors="ignore") as f:
                contenido = f.read()
            for ruta_lib in re.findall(r'"path"\s+"([^"]+)"', contenido):
                sa_dir = os.path.join(ruta_lib.replace("\\\\", "\\"), "steamapps")
                # Seguridad: si alguna biblioteca (ej. microSD) no está montada, abortamos limpieza
                if not os.path.isdir(sa_dir):
                    return set()
                if sa_dir not in bibliotecas:
                    bibliotecas.append(sa_dir)
        except Exception:
            return set()

    instalados = set()
    for lib in bibliotecas:
        for acf in glob.glob(os.path.join(lib, "appmanifest_*.acf")):
            nombre = os.path.basename(acf)
            aid = nombre.replace("appmanifest_", "").replace(".acf", "")
            if aid.isdigit():
                instalados.add(aid)
    return instalados




_ULTIMO_PID_JUEGO = ""
_ULTIMO_PID_GAMESCOPE = None


def _leer_appid_pid(pid):
    for archivo, pat in (("cmdline", r'(?:AppId|SteamAppId)=(\d+)'), ("environ", r'(?:SteamAppId|SteamGameId)=(\d+)')):
        try:
            with open(f"/proc/{pid}/{archivo}", "rb") as f:
                txt = f.read().decode("utf-8", errors="ignore")
            m = re.search(pat, txt)
            if m and m.group(1) != "0":
                return m.group(1)
        except Exception:
            pass
    return ""


_ULTIMO_SCAN_PROC_JUEGO = 0.0

def detectar_appid_en_proc():
    global _ULTIMO_PID_JUEGO, _ULTIMO_SCAN_PROC_JUEGO
    if _ULTIMO_PID_JUEGO:
        aid = _leer_appid_pid(_ULTIMO_PID_JUEGO)
        if aid:
            return aid
        _ULTIMO_PID_JUEGO = ""
    ahora = time.monotonic()
    if ahora - _ULTIMO_SCAN_PROC_JUEGO < 1.0:
        return ""
    _ULTIMO_SCAN_PROC_JUEGO = ahora
    try:
        for p in os.listdir("/proc"):
            if p.isdigit():
                aid = _leer_appid_pid(p)
                if aid:
                    _ULTIMO_PID_JUEGO = p
                    return aid
    except Exception:
        pass
    return ""



def cargar_bloque_i18n():
    """Lee ui/i18n.js una única vez al arrancar y devuelve el bloque JS STRINGS y el idioma activo."""
    ruta_i18n = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "ui", "i18n.js"))
    try:
        with open(ruta_i18n, "r", encoding="utf-8") as f:
            contenido = f.read()
        inicio = contenido.index("var STRINGS = ")
        fin = contenido.index("function detectarIdioma")
        bloque_strings = contenido[inicio:fin].strip()
    except Exception:
        bloque_strings = "var STRINGS = { en: {} };"

    # 1. Intentar leer el idioma configurado en Steam
    mapa_steam = {
        "spanish": "es", "latam": "es", "english": "en",
        "portuguese": "pt", "brazilian": "pt", "french": "fr",
        "german": "de", "japanese": "ja", "schinese": "zh", "tchinese": "zh"
    }
    lang = ""
    try:
        reg_path = os.path.expanduser("~/.steam/registry.vdf")
        if os.path.exists(reg_path):
            with open(reg_path, "r", encoding="utf-8", errors="ignore") as f:
                m = re.search(r'"Language"\s+"([^"]+)"', f.read(), re.IGNORECASE)
                if m:
                    lang = mapa_steam.get(m.group(1).lower(), "")
    except Exception:
        pass

    # 2. Fallback al locale del sistema (o 'en' si no es válido)
    if not lang:
        locale_sys = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "en"
        cand = locale_sys.lower()[:2]
        lang = cand if cand.isalpha() and cand != "c." else "en"

    return lang, bloque_strings

LANG_UI, JS_STRINGS_I18N = cargar_bloque_i18n()


ICONO_ALLY_PNG = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "icons", "logo-ally.png"))
ICONO_ALLY_DATA_URI = ""
try:
    with open(ICONO_ALLY_PNG, "rb") as f:
        ICONO_ALLY_DATA_URI = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
except Exception:
    pass


def _cargar_icono_x11_bgra(ruta_png, dst_w=48, dst_h=48, bg_rgb=(26, 32, 41)):
    try:
        if not os.path.isfile(ruta_png):
            return None
        with open(ruta_png, "rb") as f:
            data = f.read()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            return None

        pos = 8
        w = h = bit_depth = color_type = 0
        idat = bytearray()
        paleta = []

        while pos < len(data):
            length = struct.unpack(">I", data[pos:pos + 4])[0]
            chunk_type = data[pos + 4:pos + 8]
            chunk_data = data[pos + 8:pos + 8 + length]
            pos += 12 + length
            if chunk_type == b"IHDR":
                w, h, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", chunk_data)
            elif chunk_type == b"PLTE":
                paleta = [chunk_data[i:i + 3] for i in range(0, len(chunk_data), 3)]
            elif chunk_type == b"IDAT":
                idat.extend(chunk_data)
            elif chunk_type == b"IEND":
                break

        if bit_depth != 8 or w == 0 or h == 0:
            return None

        bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
        if not bpp:
            return None

        raw = zlib.decompress(bytes(idat))
        stride = w * bpp
        recon = bytearray(h * stride)
        idx = 0

        for y in range(h):
            ftype = raw[idx]
            idx += 1
            row = bytearray(raw[idx:idx + stride])
            idx += stride
            prev = recon[(y - 1) * stride:y * stride] if y > 0 else bytes(stride)

            if ftype == 1:
                for i in range(bpp, stride):
                    row[i] = (row[i] + row[i - bpp]) & 0xFF
            elif ftype == 2:
                for i in range(stride):
                    row[i] = (row[i] + prev[i]) & 0xFF
            elif ftype == 3:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
            elif ftype == 4:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    b = prev[i]
                    c = prev[i - bpp] if i >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    row[i] = (row[i] + pr) & 0xFF

            recon[y * stride:(y + 1) * stride] = row

        bg_r, bg_g, bg_b = bg_rgb
        out = bytearray(dst_w * dst_h * 4)

        for dy in range(dst_h):
            sy = min(h - 1, int(dy * h / dst_h))
            for dx in range(dst_w):
                sx = min(w - 1, int(dx * w / dst_w))
                off = sy * stride + sx * bpp
                if color_type == 6:
                    r, g, b, a = recon[off], recon[off + 1], recon[off + 2], recon[off + 3]
                elif color_type == 2:
                    r, g, b, a = recon[off], recon[off + 1], recon[off + 2], 255
                elif color_type == 4:
                    r = g = b = recon[off]
                    a = recon[off + 1]
                elif color_type == 0:
                    r = g = b = recon[off]
                    a = 255
                elif color_type == 3:
                    p_idx = recon[off]
                    r, g, b = paleta[p_idx] if p_idx < len(paleta) else (0, 0, 0)
                    a = 255

                alpha = a / 255.0
                inv = 1.0 - alpha
                fr = int(r * alpha + bg_r * inv)
                fg = int(g * alpha + bg_g * inv)
                fb = int(b * alpha + bg_b * inv)

                doff = (dy * dst_w + dx) * 4
                out[doff] = fb
                out[doff + 1] = fg
                out[doff + 2] = fr
                out[doff + 3] = 255

        return bytes(out)
    except Exception:
        return None

ICONO_X11_BGRA_48 = _cargar_icono_x11_bgra(ICONO_ALLY_PNG, 48, 48)


def _obtener_textos_alertas():
    claves_osd = (
        "osd_ac_detected", "osd_bat_detected",
        "osd_badge_sync", "osd_badge_per_mode",
        "osd_badge_auto_power", "osd_badge_sync_power", "osd_badge_game",
        "osd_body_game_on", "osd_body_game_cable",
        "osd_body_sync_auto", "osd_body_permode_auto",
        "osd_body_sync_syncpower", "osd_body_permode_syncpower",
    )
    for cod in (LANG_UI, "en"):
        m_lang = re.search(rf'["\']?{cod}["\']?\s*:\s*\{{', JS_STRINGS_I18N)
        if m_lang:
            sub = JS_STRINGS_I18N[m_lang.end():]
            def _clave(k):
                m = re.search(rf'["\']?{k}["\']?\s*:\s*["\']([^"\']+)["\']', sub)
                return m.group(1) if m else k
            res = {
                "thermal_title": _clave("toast_thermal_title"),
                "thermal_body": _clave("toast_thermal_body"),
                "sleep_title": _clave("toast_sleep_title"),
                "sleep_body": _clave("toast_sleep_body"),
                "poweroff_title": _clave("toast_poweroff_title"),
                "poweroff_body": _clave("toast_poweroff_body"),
            }
            for k_osd in claves_osd:
                res[k_osd] = _clave(k_osd)
            return res
    res_fb = {
        "thermal_title": "toast_thermal_title",
        "thermal_body": "toast_thermal_body",
        "sleep_title": "toast_sleep_title",
        "sleep_body": "toast_sleep_body",
        "poweroff_title": "toast_poweroff_title",
        "poweroff_body": "toast_poweroff_body",
    }
    for k_osd in claves_osd:
        res_fb[k_osd] = k_osd
    return res_fb

TEXTOS_ALERTAS = _obtener_textos_alertas()



SFX_WAV_MEMORIA = {}

def _cargar_sfx_b64():
    global SFX_WAV_MEMORIA
    rutas_base = [
        os.path.expanduser("~/.local/share/Steam/steamui/sounds"),
        os.path.expanduser("~/.steam/steam/steamui/sounds"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamui/sounds"),
    ]
    carpeta = next((r for r in rutas_base if os.path.isdir(r)), None)
    if not carpeta:
        return "{}"
    mapa = {
        "nav": "deck_ui_navigation.wav",
        "limite": "deck_ui_bumper_end_02.wav",
        "ok": "deck_ui_into_game_detail.wav",
        "back": "deck_ui_out_of_game_detail.wav",
        "tab": "deck_ui_tab_transition_01.wav",
        "on": "deck_ui_switch_toggle_on.wav",
        "off": "deck_ui_switch_toggle_off.wav",
        "slider_up": "deck_ui_slider_up.wav",
        "slider_down": "deck_ui_slider_down.wav",
        "toast": "deck_ui_toast.wav",
    }
    res = {}
    wavs = {}
    for k, fn in mapa.items():
        ruta = os.path.join(carpeta, fn)
        if os.path.isfile(ruta):
            try:
                with open(ruta, "rb") as f:
                    raw = f.read()
                    wavs[k] = raw
                    res[k] = base64.b64encode(raw).decode("ascii")
            except Exception:
                pass
    SFX_WAV_MEMORIA = wavs
    return json.dumps(res)


SFX_B64_JSON = _cargar_sfx_b64()
SFX_AVAILABLE = "true" if SFX_B64_JSON != "{}" else "false"



JS_INJECT = """
(() => {
try {
    document.getElementById("ally-center-qam-section")?.remove();
    if (window.__allyObs) window.__allyObs.disconnect();

    __JS_STRINGS_I18N__
    const ALLY_DICT = STRINGS["__LANG_UI__"] || STRINGS["en"] || {};
    const ALLY_FALLBACK = STRINGS["en"] || {};
    const t = (k) => ALLY_DICT[k] || ALLY_FALLBACK[k] || k;
    const TEMPS = Array.of(30, 40, 50, 60, 70, 80, 90, 100);
    const CURVA_DEF = Array.of(15, 25, 40, 55, 70, 85, 95, 100);

    let aplicandoPerfilJuego = false;
    let timerAplicandoJuego = null;
    let tsInicioAplicando = 0;
    let perfilJuegoEsperado = null;
    let perfilJuegoConfirmando = false;
    let cerrandoJuegoActivo = false;
    let cerrandoJuegoTimer = null;
    let ultimoToqueIconoJuego = 0;
    let sleepBlink5Hecho = false;
    let sleepBlink1Hecho = false;
    let sleepAplicando = false;
    let sleepEsperado = null;
    let sleepConfirmadoTs = 0;
    let sleepMaxTimer = null;
    let autoAcAplicando = false;
    let autoAcEsperado = null;
    let autoAcConfirmadoTs = 0;
    let autoAcMaxTimer = null;



    function iniciarTransicionSleep(esperado) {
        sleepAplicando = true;
        sleepEsperado = esperado;
        sleepConfirmadoTs = 0;
        if (sleepMaxTimer) clearTimeout(sleepMaxTimer);
        sleepMaxTimer = setTimeout(() => {
            sleepAplicando = false;
            sleepEsperado = null;
            sleepConfirmadoTs = 0;
            actualizarUI();
        }, 8000);
        actualizarUI();
    }

    function iniciarTransicionAutoAc(esperado) {
        autoAcAplicando = true;
        autoAcEsperado = esperado;
        autoAcConfirmadoTs = 0;
        if (autoAcMaxTimer) clearTimeout(autoAcMaxTimer);
        autoAcMaxTimer = setTimeout(() => {
            autoAcAplicando = false;
            autoAcEsperado = null;
            autoAcConfirmadoTs = 0;
            actualizarUI();
        }, 8000);
        actualizarUI();
    }

    let desactivandoDescargaActivo = false;
    let desactivandoDescargaTimer = null;

    function iniciarBloqueoDesactivandoDescarga() {
        desactivandoDescargaActivo = true;
        estado.modo_descarga = false;
        if (desactivandoDescargaTimer) clearTimeout(desactivandoDescargaTimer);
        desactivandoDescargaTimer = setTimeout(() => {
            desactivandoDescargaActivo = false;
            actualizarUI();
        }, 1500);
        actualizarUI();
    }

    let dlAplicando = false;
    let dlEsperado = null;
    let dlAccionEsperada = null;
    let dlConfirmadoTs = 0;
    let dlMaxTimer = null;

    function iniciarTransicionDl(esperado, accionEsperada) {
        dlAplicando = true;
        dlEsperado = esperado;
        dlAccionEsperada = accionEsperada || null;
        dlConfirmadoTs = 0;
        if (esperado !== null) estado.modo_descarga = esperado;
        if (accionEsperada) estado.descarga_accion_fin = accionEsperada;
        if (dlMaxTimer) clearTimeout(dlMaxTimer);
        dlMaxTimer = setTimeout(() => {
            dlAplicando = false;
            dlEsperado = null;
            dlAccionEsperada = null;
            actualizarUI();
        }, 6000);
        actualizarUI();
    }


    function iniciarBloqueoAplicando(esperado = null) {
        aplicandoPerfilJuego = true;
        tsInicioAplicando = Date.now();
        perfilJuegoEsperado = esperado;
        perfilJuegoConfirmando = false;
        if (timerAplicandoJuego) clearTimeout(timerAplicandoJuego);
        timerAplicandoJuego = setTimeout(() => {
            aplicandoPerfilJuego = false;
            perfilJuegoEsperado = null;
            perfilJuegoConfirmando = false;
            actualizarUI();
        }, 4000);
    }
    function finalizarBloqueoAplicando(nuevoEstado = null) {
        if (!aplicandoPerfilJuego || perfilJuegoConfirmando) return;
        if (nuevoEstado && perfilJuegoEsperado !== null && Boolean(nuevoEstado.juego_perfil_activo) !== Boolean(perfilJuegoEsperado)) {
            return;
        }
        perfilJuegoConfirmando = true;
        if (timerAplicandoJuego) clearTimeout(timerAplicandoJuego);
        timerAplicandoJuego = setTimeout(() => {
            aplicandoPerfilJuego = false;
            perfilJuegoEsperado = null;
            perfilJuegoConfirmando = false;
            actualizarUI();
        }, 1000);
    }

    let estado = {
        modelo: "Ally X Native Control",
        soporta_rgb: true,
        soporta_vib: true,
        vib_activa: true,
        vib_pct: 100,
        sync_modos: true,
        auto_ac_bat: false,
        sonido_ui: true,
        proteccion_termica: true,
        alerta_termica_activa: false,
        perfil: 2,
        tdp_manual: false,
        tdp: 30,
        tdp_max: 30,
        tdp_boost: false,
        boost: false,
        bateria_80: true,
        ac_conectado: true,
        bat_pct: 100,
        bat_watts: "0.0",
        bat_tiempo: "AC",
        temp: "--",
        watts: "--",
        cpuMhz: 0,
        gpuMhz: 0,
        cpu_rpm: 0,
        gpu_rpm: 0,
        curva: CURVA_DEF.slice(),
        modo_fan: "auto",
        fan_pct: 50,
        vincular_fans: true,
        cpu_pct: 50,
        gpu_pct: 50,
        rgb_modo: "fijo",
        rgb: Array.of(0, 210, 255),
        rgb_brillo: 80,
        rgb_brillo_previo: 80,
        smt_soporta: true,
        smt: true,
        gpu_manual: false,
        gpu_max: 1800,
        gpu_min_mhz: 800,
        gpu_max_mhz: 2700,
        juego_activo_id: "",
        juego_tiene_perfil: false,
        juego_perfil_activo: false,
        modo_descarga: false,
        descarga_accion_fin: "suspend",
        pantalla_apagada: false,
        juego_icono_b64: "",
        daemon_ok: true,
        socket_ok: true,
        hw_tdp: "ok",
        hw_fan: "ok",
        hw_rgb: "ok",
        hw_incompatible: false

    };

    let tabActiva = "tdp";
    let menuPerfilAbierto = false;
    let hwMenuAbierto = false;
    let hwSubSeleccionado = "";
    let hwTimeoutLocal = { tdp: false, fan: false, rgb: false };
    let hwIntentosLocal = { tdp: 0, fan: 0, rgb: 0 };
    let hwInicioGiro = { tdp: 0, fan: 0, rgb: 0 };
    let hwTimerTimeout = null;

    function estadoSubHw(sub) {
        const raw = sub === "tdp" ? estado.hw_tdp : (sub === "fan" ? estado.hw_fan : estado.hw_rgb);
        if (raw === "ok") return "ok";
        if (raw === "error" || hwTimeoutLocal[sub]) return "error";
        return raw || "ok";
    }

    function hwTieneFalloParcial() {
        return estado.socket_ok !== false && !estado.hw_incompatible &&
               (estadoSubHw("tdp") !== "ok" || estadoSubHw("fan") !== "ok" || estadoSubHw("rgb") !== "ok");
    }

    function hwTieneErrorCritico() {
        return estadoSubHw("tdp") === "error" || estadoSubHw("fan") === "error" || estadoSubHw("rgb") === "error";
    }

    function hwHayReparacionEnCurso() {
        return estado.hw_tdp === "reparando" || estado.hw_fan === "reparando" || estado.hw_rgb === "reparando";
    }

    function iniciarReparacionHw(sub) {
        if (estadoSubHw(sub) !== "alerta") return;
        hwTimeoutLocal[sub] = false;
        hwIntentosLocal[sub] = (hwIntentosLocal[sub] || 0) + 1;
        hwInicioGiro[sub] = Date.now();
        if (sub === "tdp") estado.hw_tdp = "reparando";
        else if (sub === "fan") estado.hw_fan = "reparando";
        else if (sub === "rgb") estado.hw_rgb = "reparando";
        enviarComando({ cmd: "reparar_hw", sub });
        actualizarUI();
        if (hwTimerTimeout) clearTimeout(hwTimerTimeout);
        hwTimerTimeout = setTimeout(() => {
            if (estadoSubHw(sub) === "reparando") {
                if (hwIntentosLocal[sub] >= 2) {
                    hwTimeoutLocal[sub] = true;
                    hwSubSeleccionado = "";
                    reproducirSfx("limite");
                } else {
                    if (sub === "tdp") estado.hw_tdp = "alerta";
                    else if (sub === "fan") estado.hw_fan = "alerta";
                    else if (sub === "rgb") estado.hw_rgb = "alerta";
                }
                actualizarUI();
            }
        }, 8000);
    }


    const ALLY_WS_PORT = "__ALLY_WS_PORT__";
    const ALLY_WS_TOKEN = __ALLY_WS_TOKEN__;
    let __allyColaPendiente = [];

    function __allyConectarWsLocal() {
      if (!ALLY_WS_PORT || ALLY_WS_PORT === "0") return;
      if (window.__allyWsLocal) {
        try { window.__allyWsLocal.close(); } catch (e) {}
      }
      try {
        const ws = new WebSocket("ws://127.0.0.1:" + ALLY_WS_PORT);
        window.__allyWsLocal = ws;
        ws.onopen = () => {
            ws.send(JSON.stringify({ token: ALLY_WS_TOKEN }));
            ws.send(JSON.stringify({ cmd: "visibilidad_overlay", target: document.title || "overlay", visible: !document.hidden }));
            ws.send(JSON.stringify({ cmd: "estado" }));
            const pendientes = __allyColaPendiente.splice(0, __allyColaPendiente.length);
            for (const item of pendientes) {
                try { ws.send(item); } catch (e) {}
            }
        };
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data);
            if (msg && msg.tipo === "estado" && msg.data && typeof window.__allyActualizarEstado === "function") {
              window.__allyActualizarEstado(msg.data);
            }
            if (msg && msg.tipo === "hist_60s" && msg.data && typeof window.__allyRenderGraficas60s === "function") {
                window.__allyRenderGraficas60s(msg.data);
            }
            if (msg && msg.tipo === "cortina") {
                let c = document.getElementById("ally-cortina-global");
                if (!msg.mostrar) {
                if (c) c.style.display = "none";
                return;
                }
                if (!c) {
                c = document.createElement("div");
                c.id = "ally-cortina-global";
                c.style.cssText = "position:fixed;inset:0;width:100vw;height:100vh;background:#000000;z-index:2147483647;cursor:none;";
                const despertar = (e) => {
                    if (e && e.preventDefault) e.preventDefault();
                    if (e && e.stopPropagation) e.stopPropagation();
                    if (c.style.display !== "none") {
                    c.style.display = "none";
                    enviarComando({ cmd: "modo_descarga", val: "vistazo" });
                    }
                };
                c.addEventListener("pointerdown", despertar, true);
                c.addEventListener("touchstart", despertar, true);
                c.addEventListener("mousedown", despertar, true);
                c.addEventListener("click", despertar, true);
                if (window.SteamClient && SteamClient.Input && SteamClient.Input.RegisterForControllerInputMessages) {
                    SteamClient.Input.RegisterForControllerInputMessages((n, s, p) => {
                    if (p && c.style.display !== "none") despertar();
                    });
                }
                document.body.appendChild(c);
                }
                c.style.display = "block";
            }
          } catch (e) {}
        };
        ws.onclose = () => {
          if (window.__allyWsLocal === ws) {
            setTimeout(__allyConectarWsLocal, 150);
          }
        };
        ws.onerror = () => {
          try { ws.close(); } catch (e) {}
        };
      } catch (e) {}
    }
    __allyConectarWsLocal();



    function enviarComando(obj) {
        if (estado.socket_ok === false && obj && obj.cmd !== "estado" && obj.cmd !== "sfx") return;
        if (estado.alerta_termica_activa && obj && obj.cmd && obj.cmd !== "sfx" && obj.cmd !== "estado") {
            estado.alerta_termica_activa = false;
            actualizarUI();
        }
        const cmdsPermitidosEnDescarga = new Set([
            "estado", "sfx", "js_err", "modo_descarga",
            "bateria", "proteccion_termica", "sync_modos", "auto_ac_bat", "sonido_ui",
            "vibracion", "viaje", "tactil"
        ]);

        if (obj && obj.cmd && estado.modo_descarga && !cmdsPermitidosEnDescarga.has(obj.cmd)) {
            iniciarBloqueoDesactivandoDescarga();
        }
        if (obj.cmd !== "estado") {
            window.__allyUltimaEdicion = Date.now();
        }
        const payloadStr = JSON.stringify(obj);
        if (window.__allyWsLocal && window.__allyWsLocal.readyState === 1) {
            window.__allyWsLocal.send(payloadStr);
        } else if (window.__allyWsLocal && window.__allyWsLocal.readyState === 0) {
            if (__allyColaPendiente.length < 25) __allyColaPendiente.push(payloadStr);
        } else if (typeof window.allyBridgeSend === "function") {
            window.allyBridgeSend(payloadStr);
        }
    }

    const SFX_DISPONIBLE = __SFX_AVAILABLE__;
    const SFX_B64_DATA = __SFX_B64_JSON__;
    let sfxMute = localStorage.getItem("ally_sfx_mute") === "1";
    const SVG_ALTAVOZ_ON = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>';
    const SVG_ALTAVOZ_OFF = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>';

    function actualizarIconoSfx() {
        const b = document.getElementById("ally-btn-sfx-mute");
        if (!b) return;
        b.innerHTML = sfxMute ? SVG_ALTAVOZ_OFF : SVG_ALTAVOZ_ON;
        b.style.color = sfxMute ? "#8b929a" : "#66c0f4";
        b.style.borderColor = sfxMute ? "rgba(255,255,255,0.16)" : "#66c0f4";
        b.style.background = sfxMute ? "rgba(27, 40, 56, 0.7)" : "rgba(102, 192, 244, 0.18)";
    }

    let __allyAudioCtx = window.__ALLY_SFX_CTX || null;
    const __allyAudioBuffers = window.__ALLY_SFX_BUFFERS || {};
    window.__ALLY_SFX_BUFFERS = __allyAudioBuffers;
    let __allyAudioSourceActual = null;
    let __allyUltimoSfxTs = 0;

    async function __allyInitAudio() {
        if (typeof SFX_B64_DATA !== "object") return;
        if (!__allyAudioCtx) {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (!Ctx) return;
            __allyAudioCtx = new Ctx();
            window.__ALLY_SFX_CTX = __allyAudioCtx;
        }
        if (Object.keys(__allyAudioBuffers).length > 0) return;

        for (const [tipo, b64] of Object.entries(SFX_B64_DATA)) {
            try {
                const bin = atob(b64);
                const bytes = new Uint8Array(bin.length);
                for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                __allyAudioBuffers[tipo] = await __allyAudioCtx.decodeAudioData(bytes.buffer);
            } catch (e) {}
        }
    }


    function reproducirSfx(tipo) {
      if (!SFX_DISPONIBLE || sfxMute || !tipo) return;
      const ahora = Date.now();
      const esSlider = (tipo === "slider_up" || tipo === "slider_down");
      if (esSlider && (ahora - __allyUltimoSfxTs) < 95) return;
      __allyUltimoSfxTs = ahora;

      if (!__allyAudioCtx) {
        __allyInitAudio().then(() => reproducirSfx(tipo));
        return;
      }
      const buf = __allyAudioBuffers[tipo];
      if (!buf) return;

      const disparar = () => {
        try {
          if (esSlider && __allyAudioSourceActual) {
            try { __allyAudioSourceActual.stop(); } catch (e) {}
          }
          const src = __allyAudioCtx.createBufferSource();
          src.buffer = buf;
          src.connect(__allyAudioCtx.destination);
          src.start(0);
          if (esSlider) __allyAudioSourceActual = src;
        } catch (e) {}
      };

      if (__allyAudioCtx.state === "suspended") {
        __allyAudioCtx.resume().then(disparar).catch(() => {});
      } else {
        disparar();
      }
    }


    function tdpPorPerfil(perfil, ac) {
        if (perfil === 0) return 13;
        if (perfil === 1) return 17;
        return ac ? 30 : 25;
    }

    function crearSeccionAlly() {
        const box = document.createElement("div");
        box.id = "ally-center-qam-section";
        box.style.cssText = "background: rgba(14, 20, 27, 0.94); border: 1px solid rgba(102, 192, 244, 0.28); border-radius: 10px; padding: 12px; width: 100%; box-sizing: border-box; font-family: Motiva Sans, Arial, sans-serif; user-select: none; contain: layout style; transform: translateZ(0);";
        box.innerHTML = `

            <style>
                #ally-center-qam-section input[type="range"] {
                    -webkit-appearance: none;
                    width: 100%;
                    height: 6px !important;
                    background: #3b5b78;
                    border-radius: 4px;
                    outline: none;
                }
                #ally-center-qam-section input[type="range"]::-webkit-slider-thumb {
                    -webkit-appearance: none;
                    appearance: none;
                    width: 18px !important;
                    height: 18px !important;
                    border-radius: 50%;
                    background: #66c0f4;
                    border: 2px solid #0e141b;
                    cursor: pointer;
                }
                #ally-center-qam-section .ally-subtab:focus:not(.ally-gp-focus),
                #ally-center-qam-section .ally-subtab:focus-visible:not(.ally-gp-focus) {
                    outline: none !important;
                    box-shadow: none !important;
                }

                #ally-center-qam-section .ally-gp-focus:not(.ally-rgb-swatch):not(#ally-game-rgb button):not(#ally-btn-game-toggle):not(#ally-btn-game-del):not(input[type="range"]):not(#ally-row-smt):not(#ally-row-boost):not(#ally-row-tactil):not(#ally-row-descarga):not(#ally-row-bat80):not(#ally-row-viaje):not(#ally-row-dl-susp):not(.ally-g60-tab):not(#ally-tel-card):not(.ally-subtab):not(.ally-rgb-cat-btn):not(.ally-rgb-modo-btn)
{
                    background-color: rgba(255, 255, 255, 0.14) !important;
                    outline: 1.5px solid rgba(255, 255, 255, 0.75) !important;
                    box-shadow: none !important;
                    border-radius: 6px;
                    transition: background-color 0.08s ease;
                }
                #ally-center-qam-section #ally-wrap-game-toggle.ally-gp-focus {
                    outline: 2.5px solid #ffffff !important;
                    box-shadow: 0 0 10px rgba(255, 255, 255, 0.75) !important;
                }
                #ally-center-qam-section #ally-row-fan-modo,
                #ally-center-qam-section #ally-perfil-wrapper,
                #ally-center-qam-section #ally-row-manual,
                #ally-center-qam-section #ally-row-tdp-boost,
                #ally-center-qam-section #ally-row-gpu-manual,
                #ally-center-qam-section #ally-row-vincular,
                #ally-center-qam-section #ally-row-rgb-activo,
                #ally-center-qam-section #ally-row-vib-activo {
                    padding: 4px 8px !important;
                    margin-left: -8px !important;
                    margin-right: -8px !important;
                    border-radius: 6px;
                }
                #ally-center-qam-section #ally-tdp-slider {
                    margin-top: 4px !important;
                    margin-bottom: 14px !important;
                }
                #ally-center-qam-section #ally-gpu-slider {
                    margin-top: 4px !important;
                    margin-bottom: 2px !important;
                }
                #ally-center-qam-section input[type="range"].ally-gp-focus {
                    outline: none !important;
                    box-shadow: 0 2px 0 11px #263442, 0 2px 0 12.5px rgba(255, 255, 255, 0.72) !important;
                    border-radius: 6px !important;
                }
                #ally-center-qam-section input[type="range"].ally-pt.ally-gp-focus {
                    box-shadow: 0 0 0 8px #263442, 0 0 0 9.5px rgba(255, 255, 255, 0.72) !important;
                }

                #ally-center-qam-section .ally-rgb-swatch.ally-gp-focus {
                    outline: 2.5px solid #66c0f4 !important;
                    outline-offset: 2px !important;
                    box-shadow: none !important;
                }
                #ally-center-qam-section #ally-pane-rgb button.ally-gp-focus {
                    outline: 2px solid #66c0f4 !important;
                    outline-offset: 1px !important;
                    box-shadow: none !important;
                }
                #ally-center-qam-section #ally-btn-sync-modos.ally-gp-focus,
                #ally-center-qam-section #ally-tel-ac.ally-gp-focus {
                    background: #c0392b !important;
                    color: #ffffff !important;
                    border-color: #ff6b6b !important;
                    outline: 2px solid #ffffff !important;
                    box-shadow: 0 0 12px rgba(231, 76, 60, 0.75) !important;
                    transform: scale(1.06);
                }
                #ally-center-qam-section #ally-rgb-sec-efectos .ally-subcard,
                #ally-center-qam-section #ally-rgb-sec-sensores {
                    width: 88% !important;
                    margin-left: auto !important;
                    margin-right: auto !important;
                }
                #ally-center-qam-section .ally-rgb-modo-btn {
                    padding: 3px 4px !important;
                    min-height: 0 !important;
                    height: 22px !important;
                    line-height: 1 !important;
                    font-size: 10.5px !important;
                    border-radius: 4px !important;
                }
                #ally-center-qam-section .ally-subcard {
                    background: transparent !important;
                    border: none !important;
                    border-radius: 6px;
                    padding: 4px 6px;
                    margin: -4px -6px;
                }
                #ally-center-qam-section #ally-game-bar.ally-gp-focus .ally-subcard.ally-gp-focus {
                    background-color: rgba(255, 255, 255, 0.10) !important;
                    outline: 1.5px solid rgba(255, 255, 255, 0.75) !important;
                }
                #ally-center-qam-section #ally-row-curva-vista.ally-gp-focus #ally-curva-vista-badge,
                #ally-center-qam-section #ally-btn-curva-reset.ally-gp-focus {
                    background: #2a475e !important;
                    border-color: #66c0f4 !important;
                    outline: 1.5px solid #ffffff !important;
                }
                #ally-tdp-slider {
                    height: 6px !important;
                }
                #ally-center-qam-section .ally-bumper-hint {
                    display: inline-flex;
                    align-items: center;
                    justify-content: center;
                    padding: 0 5px;
                    height: 24px;
                    flex-shrink: 0;
                    border-radius: 4px;
                    font-size: 9px;
                    font-weight: 800;
                    background: rgba(255, 255, 255, 0.08);
                    color: #8b929a;
                    opacity: 0.45;
                    transition: opacity 0.15s ease, color 0.15s ease, background 0.15s ease;
                    user-select: none;
                }
                #ally-center-qam-section.ally-gp-active .ally-bumper-hint {
                    opacity: 1;
                    color: #dcdedf;
                    background: rgba(255, 255, 255, 0.16);
                }
                #ally-center-qam-section #ally-pane-tdp input[type="range"].ally-gp-focus::-webkit-slider-thumb,
                #ally-center-qam-section #ally-pane-fan input[type="range"].ally-gp-focus::-webkit-slider-thumb,
                #ally-center-qam-section #ally-pane-rgb input[type="range"].ally-gp-focus::-webkit-slider-thumb {
                    background: #ffffff !important;
                    border: 3px solid #66c0f4 !important;
                    box-shadow: 0 0 10px rgba(102, 192, 244, 0.95) !important;
                    width: 20px !important;
                    height: 20px !important;
                }
                @keyframes allySpin { to { transform: rotate(360deg); } }
                @keyframes allyPulseBorder {
                    0%, 100% { border-color: rgba(26, 159, 255, 0.45); box-shadow: 0 0 0 rgba(26, 159, 255, 0); }
                    50% { border-color: rgba(26, 159, 255, 0.95); box-shadow: 0 0 10px rgba(26, 159, 255, 0.28); }
                }
                .ally-spinner {
                    display: inline-block; width: 11px; height: 11px;
                    border: 2px solid rgba(255,255,255,0.28); border-top-color: #ffffff;
                    border-radius: 50%; animation: allySpin 0.7s linear infinite;
                    vertical-align: -1px; margin-right: 5px;
                }
                @keyframes ally-alerta-pulso {
                    0%, 100% {
                        background: rgba(239, 68, 68, 0.25);
                        border-color: #ef4444;
                        color: #ff6b6b;
                        box-shadow: 0 0 8px rgba(239, 68, 68, 0.7);
                    }
                    50% {
                        background: rgba(239, 68, 68, 0.85);
                        border-color: #fca5a5;
                        color: #ffffff;
                        box-shadow: 0 0 14px rgba(239, 68, 68, 1);
                    }
                }
                .ally-prot-alerta {
                    animation: ally-alerta-pulso 0.85s infinite ease-in-out !important;
                }
                @keyframes ally-sleep-blink-1 {
                    0%, 100% { opacity: 1; }
                    50% { opacity: 0.15; background: rgba(230, 126, 34, 0.35); color: #fff; }
                }
                @keyframes ally-sleep-blink-2 {
                    0%, 50%, 100% { opacity: 1; }
                    25%, 75% { opacity: 0.15; background: rgba(230, 126, 34, 0.35); color: #fff; }
                }
                @keyframes ally-sleep-blink-urgent {
                    0%, 100% { opacity: 1; }
                    50% { opacity: 0.15; background: rgba(239, 68, 68, 0.35); color: #fff; }
                }
                .ally-sleep-blink-1 { animation: ally-sleep-blink-1 0.85s ease-in-out 1; }
                .ally-sleep-blink-2 { animation: ally-sleep-blink-2 1.2s ease-in-out 1; }
                .ally-sleep-blink-urgent { animation: ally-sleep-blink-urgent 0.95s linear infinite; }
                #ally-sleep-popover {
                    display: none;
                    position: absolute;
                    top: 32px;
                    left: 30px;
                    z-index: 3000;
                    background: #172230;
                    border: 1px solid #66c0f4;
                    border-radius: 6px;
                    padding: 4px;
                    gap: 4px;
                    box-shadow: 0 6px 18px rgba(0,0,0,0.75);
                }
                @keyframes ally-hourglass-spin {
                    0% { transform: rotate(0deg); }
                    50% { transform: rotate(180deg); }
                    100% { transform: rotate(360deg); }
                }
                .ally-spin-hourglass {
                    display: inline-block;
                    animation: ally-hourglass-spin 1.1s ease-in-out infinite;
                }
                #ally-center-qam-section #ally-btn-sleep.ally-sleep-running.ally-gp-focus,
                #ally-center-qam-section #ally-btn-sleep.ally-sleep-running:hover {
                    background: rgba(239, 68, 68, 0.32) !important;
                    border-color: #ef4444 !important;
                    color: #ffffff !important;
                    outline: 2px solid #ef4444 !important;
                }
                #ally-center-qam-section #ally-grid-power.ally-gp-focus {
                    outline: 2px solid #ffffff !important;
                    outline-offset: 2px;
                    border-radius: 8px;
                }
                #ally-center-qam-section #ally-grid-power .ally-gp-focus {
                    outline: 2px solid #ffffff !important;
                    outline-offset: 1px;
                    filter: brightness(1.1);
                    box-shadow: 0 0 8px rgba(255, 255, 255, 0.65) !important;
                }
                #ally-center-qam-section #ally-game-icon-wrap.ally-gp-focus {
                    outline: 2px solid #ef4444 !important;
                    box-shadow: 0 0 8px rgba(239, 68, 68, 0.75) !important;
                }
                #ally-center-qam-section #ally-btn-hw-alerta.ally-gp-focus,
                #ally-center-qam-section #ally-btn-hw-alerta:focus {
                    border-color: #66c0f4 !important;
                    box-shadow: 0 0 0 2.5px #66c0f4, 0 0 10px rgba(102, 192, 244, 0.85) !important;
                    transform: scale(1.12);
                }
                #ally-center-qam-section #ally-hw-popover .ally-hw-sub-btn.ally-gp-focus,
                #ally-center-qam-section #ally-hw-popover .ally-hw-sub-btn:focus,
                #ally-center-qam-section #ally-hw-popover .ally-hw-sub-btn:hover {
                    background: #5e4c14 !important;
                    border-color: #66c0f4 !important;
                    box-shadow: 0 0 0 2px #66c0f4, 0 0 8px rgba(102, 192, 244, 0.85) !important;
                }
                #ally-center-qam-section #ally-tel-card {
                    cursor: pointer;
                    border: 1px solid transparent;
                    transition: border-color 0.15s, background 0.15s;
                }
                #ally-center-qam-section #ally-tel-card:hover,
                #ally-center-qam-section #ally-tel-card.ally-gp-focus,
                #ally-center-qam-section #ally-tel-card:focus {
                    border-color: #38bdf8 !important;
                    background: #182838 !important;
                    box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.25) !important;
                    outline: none !important;
                }
                #ally-center-qam-section #ally-graf60-popover .ally-g60-tab.ally-gp-focus,
                #ally-center-qam-section #ally-graf60-popover .ally-g60-tab:focus,
                #ally-center-qam-section #ally-graf60-popover #ally-g60-close.ally-gp-focus,
                #ally-center-qam-section #ally-graf60-popover #ally-g60-close:focus {
                    outline: 2px solid #ffffff !important;
                    border-color: #38bdf8 !important;
                }
                #ally-center-qam-section #ally-pane-tdp.ally-pane-locked > div:not(.ally-pane-lock-banner),
                #ally-center-qam-section #ally-pane-fan.ally-pane-locked > div:not(.ally-pane-lock-banner),
                #ally-center-qam-section #ally-pane-rgb.ally-pane-locked > div:not(.ally-pane-lock-banner),
                #ally-center-qam-section #ally-pane-tdp.ally-pane-locked > div:not(.ally-pane-lock-banner) *,
                #ally-center-qam-section #ally-pane-fan.ally-pane-locked > div:not(.ally-pane-lock-banner) *,
                #ally-center-qam-section #ally-pane-rgb.ally-pane-locked > div:not(.ally-pane-lock-banner) * {
                    pointer-events: none !important;
                }
                #ally-center-qam-section #ally-pane-tdp.ally-pane-locked > div:not(.ally-pane-lock-banner),
                #ally-center-qam-section #ally-pane-fan.ally-pane-locked > div:not(.ally-pane-lock-banner),
                #ally-center-qam-section #ally-pane-rgb.ally-pane-locked > div:not(.ally-pane-lock-banner) {
                    opacity: 0.32 !important;
                    filter: grayscale(0.75) !important;
                }
                #ally-center-qam-section .ally-pane-lock-banner {
                    display: none;
                    background: rgba(239, 68, 68, 0.14);
                    border: 1px solid #ef4444;
                    border-radius: 6px;
                    padding: 8px;
                    margin-bottom: 8px;
                    text-align: center;
                }
                #ally-center-qam-section .ally-pane-lock-banner-title {
                    font-size: 11.5px;
                    font-weight: 700;
                    color: #fca5a5;
                    margin-bottom: 3px;
                }
                #ally-center-qam-section .ally-pane-lock-banner-desc {
                    font-size: 10.5px;
                    color: #e2e8f0;
                    line-height: 1.3;
                }

            </style>
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 8px; position: relative;">
                <div id="ally-grp-quick" data-subcard="1" style="display: inline-flex; align-items: center; gap: 3px; background: rgba(27, 40, 56, 0.9); border: 1px solid #3d5a73; border-radius: 6px; padding: 2px;">
                    <button id="ally-btn-sfx-mute" title="UI Sounds" style="display: ${SFX_DISPONIBLE ? "inline-flex" : "none"}; align-items: center; justify-content: center; width: 24px; height: 20px; border-radius: 4px; cursor: pointer; border: 1px solid transparent; background: transparent; color: #66c0f4; padding: 0;"></button>
                    <button id="ally-btn-prot" title="Protección Térmica (≥90°C)" style="display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 20px; border-radius: 4px; cursor: pointer; border: 1px solid #66c0f4; background: rgba(102, 192, 244, 0.18); color: #66c0f4; padding: 0; transition: all 0.15s;">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
                            <path d="M12 16c1.7 0 3-1.2 3-2.8 0-1.7-1.4-2.8-2.3-4.2-.2 1-.9 1.6-1.4 1.8-.5-.5-.6-1.3-.4-2-.9.8-1.6 2-1.6 3.4 0 2 1.2 3.8 2.7 3.8z" fill="currentColor" stroke="none"/>
                        </svg>
                    </button>
                    <button id="ally-btn-sleep" title="${t('sleep_timer')}" style="display: inline-flex; align-items: center; justify-content: center; height: 20px; width: 24px; min-width: 24px; padding: 0 4px; box-sizing: border-box; border-radius: 4px; cursor: pointer; border: 1px solid rgba(255,255,255,0.15); background: transparent; color: #8b929a; font-size: 11px; font-weight: 700; transition: all 0.15s;">
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
                    </button>
                    <div id="ally-sleep-popover">
                        <div id="ally-sleep-step-mins" style="display:flex; gap:4px; width:100%;">
                            <button class="ally-sleep-opt" data-min="30" style="flex:1; background:#233447; border:1px solid rgba(255,255,255,0.15); color:#fff; border-radius:4px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">30m</button>
                            <button class="ally-sleep-opt" data-min="60" style="flex:1; background:#233447; border:1px solid rgba(255,255,255,0.15); color:#fff; border-radius:4px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">60m</button>
                            <button class="ally-sleep-opt" data-min="90" style="flex:1; background:#233447; border:1px solid rgba(255,255,255,0.15); color:#fff; border-radius:4px; padding:4px 8px; font-size:11px; font-weight:700; cursor:pointer;">90m</button>
                        </div>
                        <div id="ally-sleep-step-act" style="display:none; gap:4px; width:100%;">
                            <button class="ally-sleep-act" data-act="suspend" title="Suspender" style="flex:1; display:flex; align-items:center; justify-content:center; background:rgba(102,192,244,0.20); border:1px solid #66c0f4; color:#66c0f4; border-radius:4px; padding:4px 8px; height:24px; cursor:pointer;">
                                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
                            </button>
                            <button class="ally-sleep-act" data-act="poweroff" title="Apagar" style="flex:1; display:flex; align-items:center; justify-content:center; background:rgba(239,68,68,0.18); border:1px solid rgba(239,68,68,0.55); color:#f87171; border-radius:4px; padding:4px 8px; height:24px; cursor:pointer;">
                                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/></svg>
                            </button>
                        </div>
                    </div>
                </div>
                <div style="display: flex; align-items: center; gap: 6px;">
                    <button id="ally-btn-sync-modos" style="display: inline-flex; align-items: center; justify-content: center; gap: 4px; flex: 0 1 auto; min-width: 0; max-width: 135px; height: 26px; padding: 3px 8px; box-sizing: border-box; border-radius: 6px; border: 1px solid #f5b041; background: rgba(245, 176, 65, 0.14); color: #f5b041; font-size: 10.5px; font-weight: 700; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">🔗 ${t("sync_on")}</button>
                    <button id="ally-tel-ac" style="display: inline-flex; align-items: center; justify-content: center; gap: 3px; flex-shrink: 0; width: 76px; min-width: 68px; height: 26px; padding: 3px 6px; box-sizing: border-box; border-radius: 6px; border: 1px solid #66c0f4; background: rgba(102, 192, 244, 0.16); color: #58d68d; font-size: 10.5px; font-weight: 700; cursor: pointer; white-space: nowrap;">🔌 80%</button>

                </div>
            </div>
            <div style="background: #1b2838; border-radius: 6px; padding: 6px 10px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; position: relative;">
                <span id="ally-tel-modelo" style="font-weight: 700; font-size: 13px; color: #66c0f4;">⚡ ${estado.modelo}</span>
                <button id="ally-btn-hw-alerta" style="display: none; width: 16px; height: 16px; border-radius: 50%; background: #facc15; border: 1.5px solid #ffffff; padding: 0; cursor: pointer; flex-shrink: 0;"></button>
                <div id="ally-hw-popover" style="display: none; position: absolute; right: 6px; top: 32px; z-index: 9999; background: rgba(18, 25, 34, 0.97); border: 1.5px solid #facc15; border-radius: 7px; padding: 4px 6px; box-shadow: 0 6px 18px rgba(0,0,0,0.85); align-items: center; gap: 5px;">
                    <div id="ally-hw-icons-row" style="display: flex; align-items: center; gap: 5px;">
                        <button class="ally-hw-sub-btn" data-sub="tdp" style="width: 24px; height: 22px; border-radius: 5px; border: 1px solid #22c55e; background: #163322; color: #22c55e; display: inline-flex; align-items: center; justify-content: center; padding: 0; cursor: pointer;"></button>
                        <button class="ally-hw-sub-btn" data-sub="fan" style="width: 24px; height: 22px; border-radius: 5px; border: 1px solid #22c55e; background: #163322; color: #22c55e; display: inline-flex; align-items: center; justify-content: center; padding: 0; cursor: pointer;"></button>
                        <button class="ally-hw-sub-btn" data-sub="rgb" style="width: 24px; height: 22px; border-radius: 5px; border: 1px solid #22c55e; background: #163322; color: #22c55e; display: inline-flex; align-items: center; justify-content: center; padding: 0; cursor: pointer;"></button>
                    </div>
                    <div id="ally-hw-reboot-row" style="display: none; align-items: center; gap: 5px; color: #ef4444; font-size: 11px; font-weight: 700; white-space: nowrap; padding: 1px 4px;">
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M21 2v6h-6"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M3 22v-6h6"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>
                        <span>${t("hw_reboot_needed")}</span>
                    </div>
                </div>
            </div>
            <div style="position: relative; margin-bottom: 10px;">
                <div id="ally-tel-card" style="background: #1b2838; border-radius: 6px; padding: 7px 6px;">
                    <div style="display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 2px; text-align: center; align-items: start;">
                        <div style="display: flex; flex-direction: column; align-items: center;">
                            <div style="font-size: 9.5px; color: #8b929a;">CPU</div>
                            <strong id="ally-tel-cpu-uso" style="font-size: 10.5px; color: #d6eaf8; line-height: 1.15;">0%</strong>
                            <div id="ally-tel-cpu" style="font-size: 8.5px; color: #8b929a; line-height: 1.1;">0.0 GHz</div>
                        </div>
                        <div style="display: flex; flex-direction: column; align-items: center;">
                            <div style="font-size: 9.5px; color: #8b929a;">GPU</div>
                            <strong id="ally-tel-gpu-uso" style="font-size: 10.5px; color: #d6eaf8; line-height: 1.15;">0%</strong>
                            <div id="ally-tel-gpu" style="font-size: 8.5px; color: #8b929a; line-height: 1.1;">0.0 GHz</div>
                        </div>
                        <div style="display: flex; flex-direction: column; align-items: center;">
                            <div style="font-size: 9.5px; color: #8b929a;">APU</div>
                            <strong id="ally-tel-temp" style="font-size: 13px; color: #f5b041;">-- °C</strong>
                        </div>
                        <div style="display: flex; flex-direction: column; align-items: center;">
                            <div style="font-size: 9.5px; color: #8b929a;">Chip</div>
                            <strong id="ally-tel-watts" style="font-size: 13px; color: #58d68d;">-- W</strong>
                        </div>
                        <div style="display: flex; flex-direction: column; align-items: center;">
                            <div style="font-size: 9.5px; color: #8b929a;">Fans</div>
                            <div id="ally-tel-fan-cpu" style="font-size: 8.5px; font-weight: 700; color: #d6eaf8; line-height: 1.25;">C: 0</div>
                            <div id="ally-tel-fan-gpu" style="font-size: 8.5px; font-weight: 700; color: #d6eaf8; line-height: 1.25;">G: 0</div>
                        </div>
                    </div>
                    <div style="display: flex; justify-content: space-between; align-items: center; border-top: 1px solid rgba(255,255,255,0.07); margin-top: 6px; padding-top: 5px; font-size: 11px;">
                        <span style="color: #8b929a;"><span id="ally-tel-bat-lbl">🔋 ${t("consumption")}:</span> <strong id="ally-tel-bat-watts" style="color: #dcdedf;">0.0 W</strong></span>
                        <span style="color: #8b929a;"><span id="ally-tel-tiempo-lbl">${t("remaining")}:</span> <strong id="ally-tel-bat-tiempo" style="color: #66c0f4;">AC</strong></span>
                    </div>
                </div>

                <div id="ally-graf60-popover" style="display: none; position: absolute; top: calc(100% + 2px); left: 0; right: 0; z-index: 950; background: rgba(18, 22, 28, 0.98); border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 10px; padding: 10px; box-shadow: 0 10px 26px rgba(0,0,0,0.85);">
                    <div style="display: flex; align-items: center; gap: 4px; margin-bottom: 8px;">
                        <span style="display: inline-flex; align-items: center; justify-content: center; height: 22px; padding: 0 5px; border-radius: 4px; background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.22); color: #cbd5e1; font-size: 9px; font-weight: 800; flex-shrink: 0;">LB</span>
                        <button type="button" class="ally-g60-tab" data-gvista="0" style="flex: 1; height: 24px; padding: 0 3px; white-space: nowrap; border-radius: 5px; border: 1px solid #38bdf8; background: rgba(56,189,248,0.22); color: #38bdf8; font-size: 9px; font-weight: 700; cursor: pointer;">${t('graph_tab_thermal') || 'Térmica / W'}</button>
                        <button type="button" class="ally-g60-tab" data-gvista="1" style="flex: 1; height: 24px; padding: 0 3px; white-space: nowrap; border-radius: 5px; border: 1px solid transparent; background: rgba(255,255,255,0.06); color: #cbd5e1; font-size: 9px; font-weight: 600; cursor: pointer;">${t('graph_tab_load') || 'CPU / GPU'}</button>
                        <button type="button" class="ally-g60-tab" data-gvista="2" style="flex: 1; height: 24px; padding: 0 3px; white-space: nowrap; border-radius: 5px; border: 1px solid transparent; background: rgba(255,255,255,0.06); color: #cbd5e1; font-size: 9px; font-weight: 600; cursor: pointer;">${t('graph_tab_mem') || 'RAM / VRAM'}</button>
                        <span style="display: inline-flex; align-items: center; justify-content: center; height: 22px; padding: 0 5px; border-radius: 4px; background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.22); color: #cbd5e1; font-size: 9px; font-weight: 800; flex-shrink: 0;">RB</span>
                        <button type="button" id="ally-g60-close" style="width: 22px; height: 24px; border-radius: 5px; border: 1px solid transparent; background: rgba(255,255,255,0.06); color: #94a3b8; font-size: 10px; cursor: pointer; flex-shrink: 0; padding: 0;">✕</button>
                    </div>
                    <div style="display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 3px; font-size: 9px; white-space: nowrap;">
                        <strong id="ally-g60-lbl1" style="color: #fb7185;">${t('graph_temp_apu')}: -- °C</strong>
                        <span id="ally-g60-mm1" style="color: #94a3b8; font-size: 8.5px; white-space: nowrap;">${t('graph_min')} -- · ${t('graph_max')} --</span>
                    </div>
                    <div style="background: rgba(0,0,0,0.35); border-radius: 6px; height: 64px; margin-bottom: 7px; overflow: hidden;">
                        <svg id="ally-g60-svg1" viewBox="0 0 300 64" preserveAspectRatio="none" style="width: 100%; height: 100%; display: block;"></svg>
                    </div>
                    <div style="display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 3px; font-size: 9px; white-space: nowrap;">
                        <strong id="ally-g60-lbl2" style="color: #22c55e;">${t('graph_power_apu')}: -- W</strong>
                        <span id="ally-g60-mm2" style="color: #94a3b8; font-size: 8.5px; white-space: nowrap;">${t('graph_min')} -- · ${t('graph_max')} --</span>
                    </div>
                    <div style="background: rgba(0,0,0,0.35); border-radius: 6px; height: 64px; overflow: hidden;">
                        <svg id="ally-g60-svg2" viewBox="0 0 300 64" preserveAspectRatio="none" style="width: 100%; height: 100%; display: block;"></svg>
                    </div>
                </div>

            </div>
            <div id="ally-reboot-notice" style="display: none; background: rgba(245, 176, 65, 0.12); border: 1px solid #f5b041; border-radius: 8px; padding: 14px 12px; text-align: center; color: #fff; margin-top: 4px;">
                <div style="font-size: 20px; margin-bottom: 4px;">🔄</div>
                <div id="ally-reboot-title" style="font-size: 12.5px; font-weight: 700; color: #f5b041; margin-bottom: 4px;">${t("reboot_required")}</div>
                <div id="ally-reboot-desc" style="font-size: 11px; color: #dcdedf; line-height: 1.35;">${t("reboot_desc")}</div>
            </div>
            <div id="ally-game-bar" data-subcard="1" style="background: #1b2838; border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; padding: 0 10px; height: 36px; box-sizing: border-box; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; gap: 8px; opacity: 0.45; pointer-events: none; transition: opacity 0.15s;">
                <div id="ally-game-normal-view" style="display: flex; justify-content: space-between; align-items: center; gap: 8px; width: 100%;">
                    <div style="display: flex; align-items: center; gap: 8px; min-width: 0;">
                        <div role="button" tabindex="0" id="ally-game-icon-wrap" title="${t('force_close_tip')}" style="position: relative; width: 24px; height: 24px; border-radius: 4px; overflow: visible; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: #0e141b; border: 1px solid rgba(255,255,255,0.12); cursor: pointer;">
                            <img id="ally-game-icon" src="" style="display: none; width: 100%; height: 100%; border-radius: 3px; object-fit: cover; filter: grayscale(100%); opacity: 0.55; transition: filter 0.2s, opacity 0.2s;" />
                            <span id="ally-game-icon-fallback" style="font-size: 13px; filter: grayscale(100%); opacity: 0.6;">🎮</span>
                            <span id="ally-panic-badge" style="display: none; position: absolute; top: -4px; right: -4px; width: 12px; height: 12px; border-radius: 50%; background: #ef4444; color: #fff; font-size: 8px; font-weight: 800; align-items: center; justify-content: center; line-height: 1;">✕</span>
                        </div>
                        <span style="font-size: 11.5px; color: #dcdedf; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            ${t('current_config')}: <strong id="ally-game-cfg-lbl" style="color: #8b929a;">${t('global_cfg') || 'Global'}</strong>
                        </span>
                    </div>
                    <div style="display: flex; align-items: center; gap: 6px; flex-shrink: 0;">
                        <div role="button" tabindex="0" id="ally-btn-game-del" title="${t('delete_profile') || 'Eliminar perfil'}" style="display: none; background: rgba(231, 76, 60, 0.35); border: 1px solid #e74c3c; color: #ff7675; border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: 700; cursor: pointer;">🗑️</div>
                        <div id="ally-wrap-game-toggle" style="padding: 2px; border-radius: 6px; cursor: pointer; display: inline-flex; align-items: center;">
                            <span id="ally-btn-game-toggle" style="background: #2a475e; color: #8b929a; border-radius: 4px; padding: 3px 10px; font-size: 11px; font-weight: 700;">OFF</span>
                        </div>
                    </div>
                </div>
                <div id="ally-panic-confirm-view" style="display: none; align-items: center; justify-content: space-between; gap: 5px; width: 100%;">
                    <span style="font-size: 9.5px; color: #fca5a5; line-height: 1.1; flex: 1;">${t('force_close_msg')}</span>
                    <button id="ally-btn-panic-cancel" style="background: #2a475e; border: 1px solid transparent; color: #fff; border-radius: 4px; padding: 3px 6px; font-size: 10px; font-weight: 700; cursor: pointer; flex-shrink: 0;">${t('cancel')}</button>
                    <button id="ally-btn-panic-kill" style="background: #dc2626; border: 1px solid #f87171; color: #fff; border-radius: 4px; padding: 3px 6px; font-size: 10px; font-weight: 700; cursor: pointer; flex-shrink: 0;">${t('yes_close')}</button>
                </div>
            </div>
            <div style="display: flex; align-items: center; gap: 4px; margin-bottom: 11px;">
                <span class="ally-bumper-hint">LB</span>
                <button class="ally-subtab" data-tab="tdp" style="flex: 1; display: flex; align-items: center; justify-content: center; gap: 5px; padding: 6px 6px; border-radius: 6px; font-size: 11.5px; font-weight: 700; cursor: pointer; border: 1px solid transparent; background: #2a475e; color: #fff; white-space: nowrap;">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 12l4-4"/><path d="M7.5 16.5a6.5 6.5 0 1 1 9 0"/></svg>
                    <span>${t("tab_tdp")}</span>
                </button>
                <button class="ally-subtab" data-tab="fan" style="flex: 1; display: flex; align-items: center; justify-content: center; gap: 5px; padding: 6px 6px; border-radius: 6px; font-size: 11.5px; font-weight: 700; cursor: pointer; border: 1px solid transparent; background: #1b2838; color: #8b929a; white-space: nowrap;">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M12 10.2a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6zm0-8.2c2.5 0 4.2 1.8 3.6 4.1-.4 1.5-1.5 2.4-2.5 3 .9.2 1.8.8 2.2 1.7 1.3-.8 2.9-1.1 4.4-.2 2.1 1.2 2.4 3.6.7 5.2-1.1 1-2.6 1.1-3.8.5-.3.9-.9 1.6-1.8 2 .3 1.5-.1 3.1-1.6 3.9-2.1 1.1-4.5.1-5.1-2.1-.4-1.4.1-2.8 1-3.7-.7-.6-1.1-1.5-1.1-2.5-1.5.2-3.1-.4-3.7-2-.9-2.2.4-4.5 2.7-4.8 1.4-.2 2.7.5 3.4 1.5.6-.7 1.5-1.1 2.5-1.1-.1-1.5.6-3.1 2.2-3.6.4-.1.8-.2 1.3-.2z"/></svg>
                    <span>${t("tab_fans")}</span>
                </button>
                <button id="ally-tab-rgb" class="ally-subtab" data-tab="rgb" style="flex: 1; display: flex; align-items: center; justify-content: center; gap: 5px; padding: 6px 6px; border-radius: 6px; font-size: 11.5px; font-weight: 700; cursor: pointer; border: 1px solid transparent; background: #1b2838; color: #8b929a; white-space: nowrap;">
                    <svg width="14" height="14" viewBox="0 0 24 24"><defs><linearGradient id="allyRgbGrad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#ff3b30"/><stop offset="35%" stop-color="#ffcc00"/><stop offset="68%" stop-color="#34c759"/><stop offset="100%" stop-color="#007aff"/></linearGradient></defs><circle cx="12" cy="12" r="9" fill="url(#allyRgbGrad)"/><circle cx="12" cy="12" r="3.2" fill="#1b2838"/></svg>
                    <span>${t("tab_rgb")}</span>
                </button>
                <span class="ally-bumper-hint">RB</span>
            </div>

            <div id="ally-pane-tdp" style="background: #1e293b; border-radius: 8px; padding: 10px; color: #fff;">
                <div class="ally-pane-lock-banner">
                    <div class="ally-pane-lock-banner-title">${t("reboot_required")}</div>
                    <div class="ally-pane-lock-banner-desc">${t("hw_locked_desc")}</div>
                </div>
                <div id="ally-perfil-wrapper" style="position: relative; margin-bottom: 10px;">
                    <div id="ally-row-perfil" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; cursor: pointer;">
                        <span>${t("power_profile")}</span>
                        <span id="ally-perfil-badge" style="background: #2a475e; border: 1px solid #66c0f4; color: #fff; border-radius: 5px; padding: 5px 10px; font-weight: 600; font-size: 12px;">${t("performance")} (30W) ▾</span>
                    </div>
                    <div id="ally-perfil-menu" style="display: none; position: absolute; right: 0; top: 32px; width: 185px; background: #171d25; border: 1px solid #66c0f4; border-radius: 6px; z-index: 9999; overflow: hidden; box-shadow: 0 6px 16px rgba(0,0,0,0.75);">
                        <div class="ally-perfil-opt" data-val="0" style="padding: 9px 12px; font-size: 12px; cursor: pointer; border-bottom: 1px solid rgba(255,255,255,0.08);">${t("quiet")} (13W)</div>
                        <div class="ally-perfil-opt" data-val="1" style="padding: 9px 12px; font-size: 12px; cursor: pointer; border-bottom: 1px solid rgba(255,255,255,0.08);">${t("balanced")} (17W)</div>
                        <div class="ally-perfil-opt" data-val="2" style="padding: 9px 12px; font-size: 12px; cursor: pointer;">${t("performance")} (30W)</div>
                    </div>
                </div>
                <div id="ally-row-manual" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; margin-bottom: 8px; cursor: pointer; padding: 3px 0;">
                    <span id="ally-lbl-manual">${t("manual_tdp_limit")}</span>
                    <span id="ally-manual-badge" style="background: #2a475e; color: #fff; border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 11px;">OFF</span>
                </div>
                <div id="ally-manual-box" style="opacity: 0.4; pointer-events: none; transition: opacity 0.15s; margin-bottom: 10px;">
                    <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px;">
                        <span>${t("tdp_limit")}</span>
                        <strong id="ally-tdp-val" style="color: #66c0f4;">30 W</strong>
                    </div>
                    <input id="ally-tdp-slider" type="range" min="7" max="30" value="30" style="width: 100%; accent-color: #66c0f4; height: 22px; margin-bottom: 12px;  cursor: pointer;">
                    <div class="ally-subcard" data-subcard="1" style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px; margin-top: 8px; margin-bottom: 10px;">
                        <button class="ally-preset-btn" data-w="13" style="background: #1b2838; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 4px 0; font-size: 11px; font-weight: 700; cursor: pointer;">13W</button>
                        <button class="ally-preset-btn" data-w="17" style="background: #1b2838; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 4px 0; font-size: 11px; font-weight: 700; cursor: pointer;">17W</button>
                        <button class="ally-preset-btn" data-w="25" style="background: #1b2838; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 4px 0; font-size: 11px; font-weight: 700; cursor: pointer;">25W</button>
                        <button id="ally-preset-30" class="ally-preset-btn" data-w="30" style="background: #1b2838; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 4px 0; font-size: 11px; font-weight: 700; cursor: pointer;">30W</button>
                    </div>
                    <div id="ally-row-tdp-boost" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; cursor: pointer; padding: 3px 0;">
                        <span id="ally-lbl-pico" style="font-size: 11.5px; color: #8b929a;">${t("sppt_fppt_boost")}</span>
                        <span id="ally-tdp-boost-badge" style="background: #2a475e; color: #fff; border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 11px;">OFF</span>
                    </div>
                </div>




                <div style="border-top: 1px solid rgba(255,255,255,0.08); margin-top: 8px; padding-top: 8px;">
                    <div id="ally-grid-power" data-subcard="1" style="background: rgba(14, 20, 27, 0.55); outline: none; border: 1px solid rgba(255,255,255,0.08); border-radius: 9px; padding: 7px; margin: 6px 0; display: flex; flex-direction: column; gap: 7px;">
                        <div style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 10px; row-gap: 8px; width: 100%;">

                            <div id="ally-row-smt" style="display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 40px; background: #2a475e; color: #ffffff; border: 1px solid rgba(255,255,255,0.12); border-radius: 7px; padding: 6px 8px; box-sizing: border-box; cursor: pointer; transition: all 0.15s;">
                                <span id="ally-lbl-smt" data-i18n="smt_threads" style="font-size: 9.5px; font-weight: 700; line-height: 1.15; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;">${t('smt_threads')}</span>
                                <span id="ally-smt-badge" style="font-size: 9px; font-weight: 800; letter-spacing: 0.5px; opacity: 0.85;">ON</span>
                            </div>

                            <div id="ally-row-boost" style="display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 40px; background: #2a475e; color: #ffffff; border: 1px solid rgba(255,255,255,0.08); border-radius: 7px; padding: 6px 8px; box-sizing: border-box; cursor: pointer; transition: all 0.15s;">
                                <span id="ally-lbl-boost" style="font-size: 9.5px; font-weight: 700; line-height: 1.15; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;">CPU Boost</span>
                                <span id="ally-boost-badge" style="font-size: 9px; font-weight: 800; letter-spacing: 0.5px; opacity: 0.75;">OFF</span>
                            </div>

                            <div id="ally-row-tactil" style="display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 40px; background: #2a475e; color: #ffffff; border: 1px solid rgba(255,255,255,0.08); border-radius: 7px; padding: 6px 8px; box-sizing: border-box; cursor: pointer; transition: all 0.15s;">
                                <span id="ally-lbl-tactil" data-i18n="touchscreen" style="font-size: 9.5px; font-weight: 700; line-height: 1.15; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;">${t('touchscreen')}</span>
                                <span id="ally-tactil-badge" style="font-size: 9px; font-weight: 800; letter-spacing: 0.5px; opacity: 0.85;">ON</span>
                            </div>


                            <div id="ally-row-descarga" style="display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 40px; background: #2a475e; color: #ffffff; border: 1px solid rgba(255,255,255,0.08); border-radius: 7px; padding: 6px 8px; box-sizing: border-box; cursor: pointer; transition: all 0.15s;">
                                <span id="ally-lbl-descarga" data-i18n="download_mode" style="font-size: 9.5px; font-weight: 700; line-height: 1.15; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;">${t('download_mode')}</span>
                                <span id="ally-descarga-badge" style="font-size: 9px; font-weight: 800; letter-spacing: 0.5px; opacity: 0.75;">OFF</span>
                            </div>

                            <div id="ally-row-bat80" style="display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 40px; background: #2a475e; color: #ffffff; border: 1px solid rgba(255,255,255,0.12); border-radius: 7px; padding: 6px 8px; box-sizing: border-box; cursor: pointer; transition: all 0.15s;">
                                <span id="ally-lbl-bateria" data-i18n="battery_care_short" style="font-size: 9.5px; font-weight: 700; line-height: 1.15; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;">${t('battery_care_short')}</span>
                                <span id="ally-bat80-badge" style="font-size: 9px; font-weight: 800; letter-spacing: 0.5px; opacity: 0.85;">ON</span>
                            </div>
                            <div id="ally-row-viaje" style="display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 40px; background: #2a475e; color: #ffffff; border: 1px solid rgba(255,255,255,0.08); border-radius: 7px; padding: 6px 8px; box-sizing: border-box; cursor: pointer; transition: all 0.15s;">
                                <span id="ally-lbl-viaje" data-i18n="travel_100" style="font-size: 9.5px; font-weight: 700; line-height: 1.15; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%;">${t('travel_100')}</span>
                                <span id="ally-viaje-badge" style="font-size: 9px; font-weight: 800; letter-spacing: 0.5px; opacity: 0.75;">OFF</span>
                            </div>
                        </div>
                        <div id="ally-row-dl-susp" style="display: none; justify-content: space-between; align-items: center; width: 100%; box-sizing: border-box; margin: 0 !important; background: rgba(46, 204, 113, 0.12); border: 1px solid rgba(46, 204, 113, 0.4); border-radius: 7px; padding: 6px 10px; font-size: 11px; cursor: pointer;">
                            <span style="color: #a7f3d0;" data-i18n="on_finish">${t("on_finish")}</span>
                            <span id="ally-dl-susp-badge" style="background: #2ecc71; color: #0b0e14; border-radius: 4px; padding: 3px 9px; font-weight: 700; font-size: 11px;">${t("suspend_action")}</span>
                        </div>
                        <div id="ally-dl-info" style="display: none; width: 100%; box-sizing: border-box; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.1); border-radius: 7px; padding: 8px 10px; font-size: 10.5px; line-height: 1.35; color: #cbd5e1;">
                            <div id="ally-dl-info-txt" style="display: none;">⚡ ${t('dl_info_active')}</div>
                            <div id="ally-viaje-info-txt" style="display: none;">🔋 ${t('travel_info_active')}</div>
                        </div>
                    </div>
                </div>
                <div style="border-top: 1px solid rgba(255,255,255,0.08); margin-top: 8px; padding-top: 8px;">
                    <div id="ally-gpu-box" style="opacity: 0.4; pointer-events: none; transition: opacity 0.15s; margin-bottom: 8px;">
                        <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px;">
                            <span>${t("max_gpu_clock")}</span>
                            <strong id="ally-gpu-val" style="color: #66c0f4;">1800 MHz</strong>
                        </div>
                        <input id="ally-gpu-slider" type="range" min="800" max="2700" step="100" value="1800" style="width: 100%; margin: 4px 0;">
                        <div id="ally-gpu-ticks" style="position: relative; height: 22px; margin-top: 8px; font-size: 9.5px; color: #8b929a;"></div>
                    </div>
                    <div id="ally-row-gpu-manual" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; cursor: pointer; padding: 3px 0;">
                        <span id="ally-lbl-gpu-manual">${t("manual_gpu_clock")}</span>
                        <span id="ally-gpu-manual-badge" style="background: #2a475e; color: #fff; border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 11px;">OFF</span>
                    </div>
                </div>
            </div>
            <div id="ally-pane-fan" style="display: none; background: #1e293b; border-radius: 8px; padding: 10px; min-height: 155px; color: #fff;">
                <div class="ally-pane-lock-banner">
                    <div class="ally-pane-lock-banner-title">${t("reboot_required")}</div>
                    <div class="ally-pane-lock-banner-desc">${t("hw_locked_desc")}</div>
                </div>
                <div style="position: relative; margin-bottom: 10px;">
                    <div id="ally-row-fan-modo" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; cursor: pointer;">
                        <span>${t("mode")}</span>
                        <span id="ally-fan-modo-badge" style="background: #2a475e; border: 1px solid #66c0f4; color: #fff; border-radius: 5px; padding: 5px 10px; font-weight: 600; font-size: 12px;">${t("fan_auto_bios")} ▾</span>
                    </div>
                    <div id="ally-fan-modo-menu" style="display: none; position: absolute; right: 0; top: 32px; width: 195px; background: #171d25; border: 1px solid #66c0f4; border-radius: 6px; z-index: 9999; overflow: hidden; box-shadow: 0 6px 16px rgba(0,0,0,0.75);">
                        <div class="ally-fan-modo-opt" data-modo="auto" style="padding: 9px 12px; font-size: 12px; cursor: pointer; border-bottom: 1px solid rgba(255,255,255,0.08);">${t("fan_auto_bios")}</div>
                        <div class="ally-fan-modo-opt" data-modo="manual" style="padding: 9px 12px; font-size: 12px; cursor: pointer; border-bottom: 1px solid rgba(255,255,255,0.08);">${t("fan_manual_profiles")}</div>
                        <div class="ally-fan-modo-opt" data-modo="curva" style="padding: 9px 12px; font-size: 12px; cursor: pointer;">${t("fan_custom_curve")}</div>
                    </div>
                </div>

                <div id="ally-fan-sub-auto" style="font-size: 11px; color: #fff; text-align: center; padding: 28px 4px;">
                    ${t("fan_auto_desc")}
                </div>

                <div id="ally-fan-sub-manual" style="display: none;">
                    <div class="ally-subcard" data-subcard="1" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-bottom: 10px;">
                        <button class="ally-fan-preset" data-pct="30" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("fan_quiet")}</button>
                        <button class="ally-fan-preset" data-pct="60" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("fan_balanced")}</button>
                        <button class="ally-fan-preset" data-pct="90" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("fan_turbo")}</button>
                    </div>

                    <div id="ally-row-vincular" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; margin-bottom: 8px; cursor: pointer; padding: 3px 0;">
                        <span id="ally-lbl-vincular">${t("link_cpu_gpu")}</span>
                        <span id="ally-vincular-badge" style="background: #66c0f4; color: #0e141b; border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 11px;">ON</span>
                    </div>

                    <div id="ally-fan-ambos-box">
                        <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 6px;">
                            <span>${t("both")}</span>
                            <strong id="ally-fan-ambos-val" style="color: #66c0f4;">50%</strong>
                        </div>
                        <input id="ally-fan-ambos-slider" type="range" min="0" max="100" value="50" style="width: 100%; margin: 4px 0;">
                    </div>

                    <div id="ally-fan-sep-box" style="display: none; flex-direction: column; gap: 10px;">
                        <div>
                            <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 6px;">
                                <span>CPU Fan</span>
                                <strong id="ally-fan-cpu-val" style="color: #66c0f4;">50%</strong>
                            </div>
                            <input id="ally-fan-cpu-slider" type="range" min="0" max="100" value="50" style="width: 100%; margin: 4px 0;">
                        </div>
                        <div>
                            <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 6px;">
                                <span>GPU Fan</span>
                                <strong id="ally-fan-gpu-val" style="color: #66c0f4;">50%</strong>
                            </div>
                            <input id="ally-fan-gpu-slider" type="range" min="0" max="100" value="50" style="width: 100%; margin: 4px 0;">
                        </div>
                    </div>
                </div>

                <div id="ally-fan-sub-curva" style="display: none;">
                    <div class="ally-subcard" data-subcard="1" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-bottom: 8px;">
                        <button class="ally-curva-preset" data-pts="5,10,15,20,30,40,50,60" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 6px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("fan_quiet")}</button>
                        <button class="ally-curva-preset" data-pts="15,25,40,55,70,85,95,100" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 6px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("fan_balanced")}</button>
                        <button class="ally-curva-preset" data-pts="30,45,60,75,90,100,100,100" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 6px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("fan_turbo")}</button>
                    </div>
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 6px;">
                        <span style="font-size: 12px; font-weight: 700;">${t("curve_points")}</span>
                        <div class="ally-subcard" data-subcard="1" style="display: flex; align-items: center; gap: 6px; position: relative;">
                            <button id="ally-btn-curva-reset" title="${t("reset_curve_tip")}" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 5px 9px; font-size: 12px; font-weight: 700; cursor: pointer;">↺</button>
                            <div id="ally-row-curva-vista" style="cursor: pointer; border-radius: 5px;">
                                <span id="ally-curva-vista-badge" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 5px 10px; font-weight: 600; font-size: 11px; display: inline-block;">${t("manual_curve") || "Curva Manual"} ▾</span>
                            </div>
                            <div id="ally-curva-vista-menu" style="display: none; position: absolute; right: 0; top: 30px; width: 155px; background: #171d25; border: 1px solid #66c0f4; border-radius: 6px; z-index: 9999; overflow: hidden; box-shadow: 0 6px 16px rgba(0,0,0,0.75);">
                                <div class="ally-curva-vista-opt" data-vista="grafica" style="padding: 8px 12px; font-size: 11px; cursor: pointer; border-bottom: 1px solid rgba(255,255,255,0.08);">${t("manual_curve") || "Curva Manual"}</div>
                                <div class="ally-curva-vista-opt" data-vista="sliders" style="padding: 8px 12px; font-size: 11px; cursor: pointer;">${t("sliders") || "Deslizadores"}</div>
                            </div>
                        </div>
                    </div>
                    <div style="display: flex; flex-direction: column; gap: 8px;">
                        <div id="ally-curva-grafica-box" data-subcard="1" tabindex="0" style="width: 100%; touch-action: none; user-select: none; border-radius: 6px;">
                            <svg id="ally-curva-svg" viewBox="0 0 300 165" style="width: 100%; height: auto; display: block; overflow: visible; cursor: pointer;"></svg>
                        </div>
                        <div id="ally-subcard-curva" class="ally-subcard" data-subcard="1" style="display: none; flex-direction: column; gap: 8px;">
                            ${TEMPS.map((temp, i) => `
                                <div style="display: flex; align-items: center; gap: 8px;">
                                    <span style="width: 36px; font-size: 11px; color: #8b929a;">${temp}°C</span>
                                    <input class="ally-pt" data-idx="${i}" type="range" min="0" max="100" value="${CURVA_DEF.at(i)}" style="flex: 1;">
                                    <span class="ally-pt-val" style="width: 34px; text-align: right; font-size: 11px; font-weight: 600;">${CURVA_DEF.at(i)}%</span>
                                </div>
                            `).join("")}
                        </div>
                    </div>
                </div>
            </div>

            <div id="ally-pane-rgb" style="display: none; background: #1e293b; border-radius: 8px; padding: 10px; color: #fff;">
                <div class="ally-pane-lock-banner">
                    <div class="ally-pane-lock-banner-title">${t("reboot_required")}</div>
                    <div class="ally-pane-lock-banner-desc">${t("hw_locked_desc")}</div>
                </div>
                <div id="ally-row-rgb-activo" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; margin-bottom: 10px; cursor: pointer; padding: 2px 0;">
                    <span id="ally-lbl-rgb" style="font-weight: 600;">${t("led_lighting")}</span>
                    <div style="display: flex; align-items: center; gap: 8px;">
                        <span id="ally-rgb-circulo" style="width: 20px; height: 20px; border-radius: 50%; border: 1.5px solid #fff; background: rgb(0,210,255); display: inline-block; box-sizing: border-box;"></span>
                        <span id="ally-rgb-activo-badge" style="background: #66c0f4; color: #0e141b; border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 11px;">ON</span>
                    </div>
                </div>

                <div id="ally-rgb-controles" style="transition: opacity 0.15s;">
                    <div class="ally-subcard" data-subcard="1" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-bottom: 10px;">
                        <button class="ally-rgb-cat-btn" data-cat="fijo" style="background: #66c0f4; color: #0e141b; border: 1px solid #66c0f4; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_fixed")}</button>
                        <button class="ally-rgb-cat-btn" data-cat="efectos" style="background: #0e141b; color: #8b929a; border: 1px solid #2a475e; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_effects")}</button>
                        <button class="ally-rgb-cat-btn" data-cat="sensores" style="background: #0e141b; color: #8b929a; border: 1px solid #2a475e; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_sensors")}</button>
                    </div>

                    <div id="ally-rgb-sec-efectos" style="display: none; flex-direction: column; gap: 8px; margin-bottom: 10px;">
                       <div class="ally-subcard" data-subcard="1" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px;">
                            <button class="ally-rgb-modo-btn" data-modo="respiracion" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_breathing")}</button>
                            <button class="ally-rgb-modo-btn" data-modo="ciclo" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_color_cycle")}</button>
                            <button class="ally-rgb-modo-btn" data-modo="arcoiris" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_rainbow")}</button>
                        </div>

                        <div>
                            <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px;">
                                <span>${t("speed")}</span>
                                <strong id="ally-rgb-vel-val" style="color: #66c0f4;">${t("medium")}</strong>
                            </div>
                            <input id="ally-rgb-vel" type="range" min="1" max="3" step="1" value="2" style="width: 100%; margin: 4px 0;">
                            <div style="display: flex; justify-content: space-between; align-items: flex-start; font-size: 10px; color: #8b929a; margin-top: 2px;">
                                <div style="display: flex; flex-direction: column; align-items: flex-start;">
                                    <span style="width: 1px; height: 5px; background: #66c0f4; margin-bottom: 2px; margin-left: 8px;"></span>
                                    <span style="color: #fff;">${t("slow")}</span>
                                </div>
                                <span style="width: 1px; height: 5px; background: #4f6478;"></span>
                                <div style="display: flex; flex-direction: column; align-items: flex-end;">
                                    <span style="width: 1px; height: 5px; background: #4f6478; margin-bottom: 2px; margin-right: 8px;"></span>
                                    <span style="color: #fff;">${t("fast")}</span>
                                </div>
                            </div>
                        </div>
                    </div>

                   <div id="ally-rgb-sec-sensores" class="ally-subcard" data-subcard="1" style="display: none; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-bottom: 10px;">
                        <button class="ally-rgb-modo-btn" data-modo="temp" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_temp_short")}</button>
                        <button class="ally-rgb-modo-btn" data-modo="bateria" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_bat_short")}</button>
                        <button class="ally-rgb-modo-btn" data-modo="hora" style="background: #0e141b; border: 1px solid #3d5a73; color: #fff; border-radius: 5px; padding: 7px 0; font-size: 11px; font-weight: 700; cursor: pointer;">${t("rgb_time_short")}</button>
                    </div>

                    <div id="ally-rgb-colores-box" style="margin-bottom: 10px;">
                        <div style="font-size: 12px; color: #fff; margin-bottom: 6px;">${t("quick_colors")}</div>
                        <div class="ally-subcard" data-subcard="1" style="display: grid; grid-template-columns: repeat(7, 1fr); gap: 5px;">
                            <button class="ally-rgb-swatch" data-rgb="255,0,0" style="height: 26px; border-radius: 5px; border: 1px solid #444; background: rgb(255,0,0); cursor: pointer;"></button>
                            <button class="ally-rgb-swatch" data-rgb="0,210,255" style="height: 26px; border-radius: 5px; border: 2px solid #fff; background: rgb(0,210,255); cursor: pointer;"></button>
                            <button class="ally-rgb-swatch" data-rgb="165,40,255" style="height: 26px; border-radius: 5px; border: 1px solid #444; background: rgb(165,40,255); cursor: pointer;"></button>
                            <button class="ally-rgb-swatch" data-rgb="0,255,0" style="height: 26px; border-radius: 5px; border: 1px solid #444; background: rgb(0,255,0); cursor: pointer;"></button>
                            <button class="ally-rgb-swatch" data-rgb="255,110,0" style="height: 26px; border-radius: 5px; border: 1px solid #444; background: rgb(255,110,0); cursor: pointer;"></button>
                            <button class="ally-rgb-swatch" data-rgb="255,165,0" style="height: 26px; border-radius: 5px; border: 1px solid #444; background: rgb(255,165,0); cursor: pointer;"></button>
                            <button class="ally-rgb-swatch" data-rgb="255,255,255" style="height: 26px; border-radius: 5px; border: 1px solid #444; background: rgb(255,255,255); cursor: pointer;"></button>
                        </div>
                    </div>

                    <div id="ally-rgb-brillo-box">
                        <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px;">
                            <span>${t("led_brightness")}</span>
                            <strong id="ally-rgb-brillo-val" style="color: #66c0f4;">80%</strong>
                        </div>
                        <input id="ally-rgb-brillo" type="range" min="5" max="100" step="5" value="80" style="width: 100%; margin: 4px 0;">
                        <div id="ally-rgb-brillo-ticks" style="display: flex; justify-content: space-between; padding: 0 8px; margin-top: 2px;">
                            ${Array.from({length: 20}, (_, i) => '<span class="ally-brillo-tick" data-idx="' + i + '" style="width: 1px; height: 5px; background: #4f6478;"></span>').join("")}
                        </div>
                    </div>
                </div>
                <div id="ally-vib-section" style="margin-top: 8px; padding-top: 12px; border-top: 1px solid #2a475e; color: #fff;">
                    <div id="ally-row-vib-activo" style="display: flex; justify-content: space-between; align-items: center; font-size: 12px; margin-bottom: 10px; cursor: pointer; padding: 2px 0;">
                        <span id="ally-lbl-vib-activo">${t("vibration")}</span>
                        <span id="ally-vib-activo-badge" style="background: #66c0f4; color: #0e141b; border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 11px;">ON</span>
                    </div>
                    <div id="ally-vib-slider-wrap" style="transition: opacity 0.15s;">
                        <div style="display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px;">
                            <span id="ally-lbl-vib-val">${t("vibration")}</span>
                            <strong id="ally-vib-val" style="color: #66c0f4;">100%</strong>
                        </div>
                        <input id="ally-vib-slider" type="range" min="10" max="100" step="5" value="100" style="width: 100%; margin: 4px 0;">
                        <div id="ally-vib-ticks" style="display: flex; justify-content: space-between; padding: 0 8px; margin-top: 2px;">
                            ${Array.from({length: 19}, (_, i) => '<span class="ally-vib-tick" data-idx="' + i + '" style="width: 1px; height: 5px; background: #4f6478;"></span>').join("")}
                        </div>
                    </div>
                </div>
            </div>
        `;

        const activarPestana = (tab) => {
            if (tab === "rgb" && estado.soporta_rgb === false && estado.soporta_vib === false) tab = "tdp";
            tabActiva = tab;

            // Libera subtarjetas, edición de gráfica y menús desplegables al cambiar de pestaña (por mando o clic)
            if (typeof __allyResetEstadoPestana === "function") __allyResetEstadoPestana();

            box.querySelectorAll(".ally-subtab").forEach(b => {
                const activo = b.dataset.tab === tabActiva;
                b.style.background = activo ? "#2a475e" : "#1b2838";
                b.style.color = activo ? "#fff" : "#8b929a";
                b.style.borderColor = "transparent";
            });
            box.querySelector("#ally-pane-tdp").style.display = tabActiva === "tdp" ? "block" : "none";
            box.querySelector("#ally-pane-fan").style.display = tabActiva === "fan" ? "block" : "none";
            box.querySelector("#ally-pane-rgb").style.display = (tabActiva === "rgb" && (estado.soporta_rgb !== false || estado.soporta_vib !== false)) ? "block" : "none";
        };

        box.__activarPestana = activarPestana;

        box.querySelectorAll(".ally-subtab").forEach(btn => {
            btn.onclick = () => activarPestana(btn.dataset.tab);
        });

        const rowPerfil = box.querySelector("#ally-row-perfil");
        const menuPerfil = box.querySelector("#ally-perfil-menu");
        rowPerfil.onclick = (e) => {
            e.stopPropagation();
            if (estado.tdp_manual) return;
            menuPerfilAbierto = !menuPerfilAbierto;
            menuPerfil.style.display = menuPerfilAbierto ? "block" : "none";
        };
        box.querySelectorAll(".ally-perfil-opt").forEach(opt => {
            opt.onclick = (e) => {
                e.stopPropagation();
                const val = parseInt(opt.dataset.val);
                estado.perfil = val;
                estado.tdp = tdpPorPerfil(val, estado.ac_conectado);
                menuPerfilAbierto = false;
                menuPerfil.style.display = "none";
                actualizarUI();
                enviarComando({ cmd: "perfil", val });
            };
        });

        box.querySelector("#ally-row-manual").onclick = () => {
            estado.tdp_manual = !estado.tdp_manual;
            if (!estado.tdp_manual) {
                estado.tdp = tdpPorPerfil(estado.perfil, estado.ac_conectado);
                estado.tdp_boost = false;
                actualizarUI();
                enviarComando({ cmd: "perfil", val: estado.perfil });
            } else {
                actualizarUI();
                enviarComando({ cmd: "tdp", val: estado.tdp, boost_pico: estado.tdp_boost ? 1 : 0 });
            }
        };

        const tdpSlider = box.querySelector("#ally-tdp-slider");
        let timerTdp = null;
        tdpSlider.oninput = () => {
            __allyPintarRellenoSlider(tdpSlider);
            window.__allyUltimaEdicion = Date.now();
            const maxHw = estado.tdp_max || 30;
            const maxW = (estado.ac_conectado || maxHw > 30) ? maxHw : 25;
            const w = Math.max(7, Math.min(maxW, parseInt(tdpSlider.value)));
            estado.tdp = w;
            if (w < 25) estado.tdp_boost = false;
            actualizarUI();
            clearTimeout(timerTdp);
            timerTdp = setTimeout(() => {
                enviarComando({ cmd: "tdp", val: w, boost_pico: estado.tdp_boost ? 1 : 0 });
            }, 180);
        };
        box.querySelectorAll(".ally-preset-btn").forEach(btn => {
            btn.onclick = () => {
                clearTimeout(timerTdp);
                if (!estado.tdp_manual) estado.tdp_manual = true;
                const maxHw = estado.tdp_max || 30;
                const maxW = (estado.ac_conectado || maxHw > 30) ? maxHw : 25;
                const w = Math.max(7, Math.min(maxW, parseInt(btn.dataset.w)));
                estado.tdp = w;
                if (w < 25) estado.tdp_boost = false;
                actualizarUI();
                enviarComando({ cmd: "tdp", val: w, boost_pico: estado.tdp_boost ? 1 : 0 });
            };
        });
        box.querySelector("#ally-row-tdp-boost").onclick = () => {
            if (!estado.tdp_manual || estado.tdp < 25) return;
            estado.tdp_boost = !estado.tdp_boost;
            actualizarUI();
            enviarComando({ cmd: "tdp", val: estado.tdp, boost_pico: estado.tdp_boost ? 1 : 0 });
        };

        box.querySelector("#ally-row-boost").onclick = () => {
            estado.boost = !estado.boost;
            actualizarUI();
            enviarComando({ cmd: "cpu_boost", val: estado.boost ? 1 : 0 });
        };

        box.querySelector("#ally-row-bat80").onclick = () => {
            estado.bateria_80 = !estado.bateria_80;
            actualizarUI();
            enviarComando({ cmd: "bateria", val: estado.bateria_80 ? 1 : 0 });
        };
        const btnTactil = box.querySelector("#ally-row-tactil");
        if (btnTactil) {
            btnTactil.onclick = () => {
            if (!estado.juego_activo_id) return;
            estado.tactil = !(estado.tactil !== false);
            actualizarUI();
            enviarComando({ cmd: "tactil", val: estado.tactil ? 1 : 0 });
            };
        }
        const btnViaje = box.querySelector("#ally-row-viaje");
        if (btnViaje) {
            btnViaje.onclick = () => {
            if (!estado.bateria_80 || !estado.ac_conectado) return;
            estado.modo_viaje = !Boolean(estado.modo_viaje);
            actualizarUI();
            enviarComando({ cmd: "viaje", val: estado.modo_viaje ? 1 : 0 });
            };
        }
        box.querySelector("#ally-row-smt").onclick = () => {
            estado.smt = !estado.smt;
            actualizarUI();
            enviarComando({ cmd: "smt", val: estado.smt ? 1 : 0 });
        };
        box.querySelector("#ally-row-gpu-manual").onclick = () => {
            estado.gpu_manual = !estado.gpu_manual;
            actualizarUI();
            if (estado.gpu_manual) {
                enviarComando({ cmd: "gpu", modo: "manual", val: estado.gpu_max });
            } else {
                enviarComando({ cmd: "gpu", modo: "auto" });
            }
        };

        const gpuSlider = box.querySelector("#ally-gpu-slider");
        let timerGpu = null;
        gpuSlider.oninput = () => {
            __allyPintarRellenoSlider(gpuSlider);
            window.__allyUltimaEdicion = Date.now();
            const mhz = Math.round(parseInt(gpuSlider.value) / 100) * 100;
            estado.gpu_max = mhz;
            actualizarUI();
            clearTimeout(timerGpu);
            timerGpu = setTimeout(() => {
                enviarComando({ cmd: "gpu", modo: "manual", val: mhz });
            }, 180);
        };


        // Selector de Modo Ventiladores (Automático / Manual / Curva)
        let menuFanModoAbierto = false;
        const rowFanModo = box.querySelector("#ally-row-fan-modo");
        const menuFanModo = box.querySelector("#ally-fan-modo-menu");
        rowFanModo.onclick = (e) => {
            e.stopPropagation();
            const abrir = menuFanModo.style.display !== "block";
            menuFanModoAbierto = abrir;
            menuFanModo.style.display = abrir ? "block" : "none";
        };
        box.querySelectorAll(".ally-fan-modo-opt").forEach(opt => {
            opt.onclick = (e) => {
                e.stopPropagation();
                const m = opt.dataset.modo;
                estado.modo_fan = m;
                menuFanModoAbierto = false;
                menuFanModo.style.display = "none";
                actualizarUI();
                if (m === "auto") {
                    enviarComando({ cmd: "fan_auto" });
                } else if (m === "manual") {
                    if (estado.vincular_fans) {
                        enviarComando({ cmd: "fan_ambos", val: estado.fan_pct });
                    } else {
                        enviarComando({ cmd: "fan_sep", cpu: estado.cpu_pct, gpu: estado.gpu_pct });
                    }
                } else if (m === "curva") {
                    enviarComando({ cmd: "guardar_curva", val: estado.curva.slice() });
                }
            };
        });

        // Presets Manuales: Silencioso (30%), Equilibrado (60%), Turbo (90%)
        box.querySelectorAll(".ally-fan-preset").forEach(btn => {
            btn.onclick = () => {
                const pct = parseInt(btn.dataset.pct);
                estado.modo_fan = "manual";
                estado.vincular_fans = true;
                estado.fan_pct = pct;
                estado.cpu_pct = pct;
                estado.gpu_pct = pct;
                actualizarUI();
                enviarComando({ cmd: "fan_ambos", val: pct });
            };
        });

        // Toggle Vincular CPU + GPU
        box.querySelector("#ally-row-vincular").onclick = () => {
            estado.vincular_fans = !estado.vincular_fans;
            actualizarUI();
            if (estado.vincular_fans) {
                enviarComando({ cmd: "fan_ambos", val: estado.fan_pct });
            } else {
                enviarComando({ cmd: "fan_sep", cpu: estado.cpu_pct, gpu: estado.gpu_pct });
            }
        };

        // Sliders Manuales (Ambos / CPU / GPU)
        let timerFanMan = null;
        const slAmbos = box.querySelector("#ally-fan-ambos-slider");
        slAmbos.oninput = () => {
            __allyPintarRellenoSlider(slAmbos);
            window.__allyUltimaEdicion = Date.now();
            const pct = parseInt(slAmbos.value);
            estado.fan_pct = pct;
            estado.cpu_pct = pct;
            estado.gpu_pct = pct;
            actualizarUI();
            clearTimeout(timerFanMan);
            timerFanMan = setTimeout(() => enviarComando({ cmd: "fan_ambos", val: pct }), 150);
        };
        const slCpu = box.querySelector("#ally-fan-cpu-slider");
        slCpu.oninput = () => {
            __allyPintarRellenoSlider(slCpu);
            window.__allyUltimaEdicion = Date.now();
            estado.cpu_pct = parseInt(slCpu.value);
            actualizarUI();
            clearTimeout(timerFanMan);
            timerFanMan = setTimeout(() => enviarComando({ cmd: "fan_sep", cpu: estado.cpu_pct, gpu: estado.gpu_pct }), 150);
        };
        const slGpu = box.querySelector("#ally-fan-gpu-slider");
        slGpu.oninput = () => {
            __allyPintarRellenoSlider(slGpu);
            window.__allyUltimaEdicion = Date.now();
            estado.gpu_pct = parseInt(slGpu.value);
            actualizarUI();
            clearTimeout(timerFanMan);
            timerFanMan = setTimeout(() => enviarComando({ cmd: "fan_sep", cpu: estado.cpu_pct, gpu: estado.gpu_pct }), 150);
        };

        let vistaGraficaCurva = localStorage.getItem("ally_vista_curva") !== "sliders";
        let menuCurvaVistaAbierto = false;
        const rowCurvaVista = box.querySelector("#ally-row-curva-vista");
        const badgeCurvaVista = box.querySelector("#ally-curva-vista-badge");
        const menuCurvaVista = box.querySelector("#ally-curva-vista-menu");
        const boxGraficaCurva = box.querySelector("#ally-curva-grafica-box");
        const boxSlidersCurva = box.querySelector("#ally-subcard-curva");
        const svgCurva = box.querySelector("#ally-curva-svg");

        function aplicarVistaCurva(esGrafica) {
            vistaGraficaCurva = esGrafica;
            localStorage.setItem("ally_vista_curva", esGrafica ? "grafica" : "sliders");
            if (badgeCurvaVista) badgeCurvaVista.textContent = (esGrafica ? (t("manual_curve") || "Curva Manual") : (t("sliders") || "Deslizadores")) + " ▾";
            if (boxGraficaCurva) boxGraficaCurva.style.display = esGrafica ? "block" : "none";
            if (boxSlidersCurva) boxSlidersCurva.style.display = esGrafica ? "none" : "flex";
            box.querySelectorAll(".ally-curva-vista-opt").forEach(opt => {
                const activo = (opt.dataset.vista === "grafica") === esGrafica;
                opt.style.background = activo ? "rgba(102,192,244,0.18)" : "transparent";
                opt.style.color = activo ? "#66c0f4" : "#fff";
                opt.style.fontWeight = activo ? "700" : "400";
            });
            if (esGrafica && window.__allyDibujarGraficaCurva) window.__allyDibujarGraficaCurva();
        }
        if (rowCurvaVista) {
            rowCurvaVista.onclick = (e) => {
                e.stopPropagation();
                const abrir = menuCurvaVista.style.display !== "block";
                menuCurvaVistaAbierto = abrir;
                menuCurvaVista.style.display = abrir ? "block" : "none";
            };
        }
        box.querySelectorAll(".ally-curva-vista-opt").forEach(opt => {
            opt.onclick = (e) => {
                e.stopPropagation();
                menuCurvaVistaAbierto = false;
                menuCurvaVista.style.display = "none";
                aplicarVistaCurva(opt.dataset.vista === "grafica");
            };
        });

        box.querySelector("#ally-btn-curva-reset").onclick = () => {
            estado.curva = CURVA_DEF.slice();
            actualizarUI();
            enviarComando({ cmd: "guardar_curva", val: estado.curva });
        };

        let nodoSeleccionado = 0;
        let nodoArrastrado = -1;


        function dibujarGraficaCurva() {
            if (!svgCurva) return;
            const pts = (Array.isArray(estado.curva) && estado.curva.length === 8) ? estado.curva : CURVA_DEF;
            const x0 = 34, x1 = 286, y0 = 14, y1 = 140;
            const ancho = x1 - x0, alto = y1 - y0;
            const coordX = (i) => x0 + (ancho * i) / 7;
            const coordY = (pct) => y1 - (alto * Math.max(0, Math.min(100, pct))) / 100;
            const tieneFoco = Boolean(window.__allyEditandoGrafica) || nodoArrastrado !== -1;



            let svg = "";
            for (let p = 0; p <= 100; p += 20) {
                const y = coordY(p);
                svg += `<line x1="${x0}" y1="${y}" x2="${x1}" y2="${y}" stroke="rgba(255,255,255,0.08)" stroke-width="1"/>`;
                svg += `<text x="${x0 - 5}" y="${y + 3}" fill="#8b929a" font-size="9" text-anchor="end">${p}%</text>`;
            }
            for (let i = 0; i < 8; i++) {
                const x = coordX(i);
                svg += `<line x1="${x}" y1="${y0}" x2="${x}" y2="${y1}" stroke="rgba(255,255,255,0.08)" stroke-width="1"/>`;
                svg += `<text x="${x}" y="${y1 + 14}" fill="#8b929a" font-size="9" text-anchor="middle">${TEMPS[i]}°</text>`;
            }
            const poly = pts.map((v, i) => `${coordX(i)},${coordY(v)}`).join(" ");
            svg += `<polyline fill="none" stroke="#3daee9" stroke-width="2" points="${poly}"/>`;

            const tempActual = Math.max(30, Math.min(100, Number(estado.temp) || 50));
            const posF = (tempActual - 30) / 10;
            const i0 = Math.min(6, Math.floor(posF));
            const frac = posF - i0;
            const pctVivo = pts[i0] + (pts[i0 + 1] - pts[i0]) * frac;
            const vx = x0 + (ancho * posF) / 7;
            const vy = coordY(pctVivo);
            svg += `<circle cx="${vx}" cy="${vy}" r="7.5" fill="rgba(255,152,0,0.28)"/>`;
            svg += `<circle cx="${vx}" cy="${vy}" r="4.5" fill="#ff9800" stroke="#fff" stroke-width="1.2"/>`;

            for (let i = 0; i < 8; i++) {
                const cx = coordX(i), cy = coordY(pts[i]);
                const activo = tieneFoco && (i === nodoSeleccionado);
                svg += `<circle cx="${cx}" cy="${cy}" r="${activo ? 8 : 6.5}" fill="${activo ? "#3daee9" : "#ffffff"}" stroke="${activo ? "#ff9800" : "#3daee9"}" stroke-width="${activo ? 2.8 : 2.2}"/>`;
            }

            svgCurva.innerHTML = svg;

            const box = svgCurva.parentElement;
            if (box) {
                box.style.position = "relative";
                let badge = document.getElementById("ally-curva-badge");
                if (!badge) {
                    badge = document.createElement("div");
                    badge.id = "ally-curva-badge";
                    badge.style.cssText = "position:absolute;transform:translateX(-50%);background:#3daee9;color:#ffffff;font-size:10.5px;font-weight:800;line-height:1;padding:3px 6px;border-radius:4px;pointer-events:none;box-shadow:0 2px 5px rgba(0,0,0,0.45);z-index:5;";
                    box.appendChild(badge);
                }
                if (tieneFoco) {
                    const vb = svgCurva.viewBox.baseVal;
                    const vbW = (vb && vb.width) ? vb.width : 300;
                    const vbH = (vb && vb.height) ? vb.height : 160;
                    const cx = coordX(nodoSeleccionado), cy = coordY(pts[nodoSeleccionado]);
                    const esAlto = pts[nodoSeleccionado] >= 80;
                    badge.textContent = `${pts[nodoSeleccionado]}%`;
                    badge.style.left = `${(cx / vbW) * 100}%`;
                    badge.style.top = esAlto ? `calc(${(cy / vbH) * 100}% + 10px)` : `calc(${(cy / vbH) * 100}% - 26px)`;
                    badge.style.display = "block";
                } else {
                    badge.style.display = "none";
                }
            }
        }
        window.__allyDibujarGraficaCurva = dibujarGraficaCurva;
        window.__allyMoverNodoGrafica = (deltaIdx, deltaPct) => {
            if (deltaIdx !== 0) {
                const nuevoIdx = Math.max(0, Math.min(7, nodoSeleccionado + deltaIdx));
                if (nuevoIdx !== nodoSeleccionado) {
                    nodoSeleccionado = nuevoIdx;
                    dibujarGraficaCurva();
                    reproducirSfx("nav");
                } else {
                    reproducirSfx("limite");
                }
            }
            if (deltaPct !== 0) {
                const actual = estado.curva.at(nodoSeleccionado) || 0;
                const nuevoPct = Math.max(0, Math.min(100, actual + deltaPct));
                if (nuevoPct !== actual) {
                    aplicarValorCurva(nodoSeleccionado, nuevoPct);
                    reproducirSfx(deltaPct > 0 ? "slider_up" : "slider_down");
                } else {
                    reproducirSfx("limite");
                }
            }
        };


        aplicarVistaCurva(vistaGraficaCurva);

        let timerFan = null;
        const aplicarValorCurva = (idx, v) => {
            window.__allyUltimaEdicion = Date.now();
            estado.curva.splice(idx, 1, v);
            for (let j = idx + 1; j < 8; j++) {
                if (estado.curva.at(j) < v) estado.curva.splice(j, 1, v);
            }
            for (let j = idx - 1; j >= 0; j--) {
                if (estado.curva.at(j) > v) estado.curva.splice(j, 1, v);
            }
            actualizarUI();
            clearTimeout(timerFan);
            timerFan = setTimeout(() => enviarComando({ cmd: "guardar_curva", val: estado.curva }), 150);
        };

        if (boxGraficaCurva) {
            boxGraficaCurva.onfocus = () => dibujarGraficaCurva();
            boxGraficaCurva.onblur = () => dibujarGraficaCurva();
            boxGraficaCurva.onkeydown = (ev) => {
                if (ev.key === "ArrowLeft") {
                    ev.preventDefault(); ev.stopPropagation();
                    nodoSeleccionado = Math.max(0, nodoSeleccionado - 1);
                    dibujarGraficaCurva();
                } else if (ev.key === "ArrowRight") {
                    ev.preventDefault(); ev.stopPropagation();
                    nodoSeleccionado = Math.min(7, nodoSeleccionado + 1);
                    dibujarGraficaCurva();
                } else if (ev.key === "ArrowUp") {
                    ev.preventDefault(); ev.stopPropagation();
                    aplicarValorCurva(nodoSeleccionado, Math.min(100, (estado.curva.at(nodoSeleccionado) || 0) + 5));
                } else if (ev.key === "ArrowDown") {
                    ev.preventDefault(); ev.stopPropagation();
                    aplicarValorCurva(nodoSeleccionado, Math.max(0, (estado.curva.at(nodoSeleccionado) || 0) - 5));
                }
            };
        }

        if (svgCurva) {
            const aplicarDesdePuntero = (ev) => {
                const rect = svgCurva.getBoundingClientRect();
                const relX = ((ev.clientX - rect.left) / rect.width) * 300;
                const relY = ((ev.clientY - rect.top) / rect.height) * 165;
                if (nodoArrastrado === -1) {
                    let mejorIdx = 0, mejorDist = 9999;
                    for (let i = 0; i < 8; i++) {
                        const cx = 34 + (252 * i) / 7;
                        const d = Math.abs(relX - cx);
                        if (d < mejorDist) { mejorDist = d; mejorIdx = i; }
                    }
                    nodoArrastrado = mejorIdx;
                    nodoSeleccionado = mejorIdx;
                }
                const pctCrudo = Math.round(((140 - relY) / 126) * 100);
                const v = Math.max(0, Math.min(100, Math.round(pctCrudo / 5) * 5));
                aplicarValorCurva(nodoArrastrado, v);
            };
            svgCurva.onpointerdown = (ev) => {
                nodoArrastrado = -1;
                window.__allyUltimaEdicion = Date.now();
                svgCurva.setPointerCapture(ev.pointerId);
                aplicarDesdePuntero(ev);
                dibujarGraficaCurva();
            };
            svgCurva.onpointermove = (ev) => { if (nodoArrastrado !== -1) aplicarDesdePuntero(ev); };
            svgCurva.onpointerup = () => { if (nodoArrastrado !== -1) { nodoArrastrado = -1; window.__allyUltimaEdicion = Date.now(); dibujarGraficaCurva(); } };
            svgCurva.onpointercancel = () => { if (nodoArrastrado !== -1) { nodoArrastrado = -1; window.__allyUltimaEdicion = Date.now(); dibujarGraficaCurva(); } };

        }

        const slidersFan = Array.from(box.querySelectorAll(".ally-pt"));
        slidersFan.forEach((sl, idx) => {
            sl.oninput = () => {
                __allyPintarRellenoSlider(sl);
                aplicarValorCurva(idx, parseInt(sl.value));
            };
        });


        // Presets de Curva Personalizada (Silencioso, Equilibrado, Turbo)
        box.querySelectorAll(".ally-curva-preset").forEach(btn => {
            btn.onclick = () => {
                estado.curva = btn.dataset.pts.split(",").map(Number);
                estado.modo_fan = "curva";
                actualizarUI();
                enviarComando({ cmd: "guardar_curva", val: estado.curva.slice() });
            };
        });

        // Controles RGB (Switch Encendido/Apagado + Selector de Modo + Colores + Brillo 5-100%)
        const aplicarRgb = () => {
            if (estado.soporta_rgb === false) return;
            actualizarUI();
            enviarComando({
                cmd: "rgb",
                modo: estado.rgb_modo,
                rgb: estado.rgb,
                brillo: estado.rgb_brillo,
                vel: estado.rgb_vel || 2
            });
        };

        box.querySelector("#ally-row-rgb-activo").onclick = () => {
            if (estado.rgb_brillo > 0) {
                estado.rgb_brillo_previo = estado.rgb_brillo;
                estado.rgb_brillo = 0;
            } else {
                estado.rgb_brillo = Math.max(5, estado.rgb_brillo_previo || 80);
            }
            aplicarRgb();
        };

        box.querySelectorAll(".ally-rgb-cat-btn").forEach(btn => {
            btn.onclick = () => {
                if (estado.rgb_brillo === 0) return;
                const cat = btn.dataset.cat;
                if (cat === "fijo") estado.rgb_modo = "fijo";
                else if (cat === "efectos" && !["respiracion", "ciclo", "arcoiris"].includes(estado.rgb_modo)) estado.rgb_modo = "respiracion";
                else if (cat === "sensores" && !["temp", "bateria", "hora"].includes(estado.rgb_modo)) estado.rgb_modo = "temp";
                aplicarRgb();
            };
        });

        box.querySelectorAll(".ally-rgb-modo-btn").forEach(btn => {
            btn.onclick = () => {
                if (estado.rgb_brillo === 0) return;
                estado.rgb_modo = btn.dataset.modo;
                aplicarRgb();
            };
        });

        box.querySelectorAll(".ally-rgb-swatch").forEach(btn => {
            btn.onclick = () => {
                if (estado.rgb_brillo === 0) return;
                estado.rgb = btn.dataset.rgb.split(",").map(Number);
                if (!["fijo", "respiracion"].includes(estado.rgb_modo)) {
                    estado.rgb_modo = "fijo";
                }
                aplicarRgb();
            };
        });

        const brilloSlider = box.querySelector("#ally-rgb-brillo");
        let timerRgb = null;
        brilloSlider.oninput = () => {
            if (estado.rgb_brillo === 0) return;
            window.__allyUltimaEdicion = Date.now();
            const v = Math.max(5, parseInt(brilloSlider.value));
            estado.rgb_brillo = v;
            estado.rgb_brillo_previo = v;
            actualizarUI();
            clearTimeout(timerRgb);
            timerRgb = setTimeout(aplicarRgb, 150);
        };

        const velSlider = box.querySelector("#ally-rgb-vel");
        velSlider.oninput = () => {
            if (estado.rgb_brillo === 0) return;
            estado.rgb_vel = parseInt(velSlider.value);
            aplicarRgb();
        };

        box.querySelector("#ally-btn-sync-modos").onclick = () => {
            if (estado.modo_descarga || estado.juego_perfil_activo || aplicandoPerfilJuego || cerrandoJuegoActivo) return;
            estado.sync_modos = !(estado.sync_modos !== false);
            actualizarUI();
            enviarComando({ cmd: "sync_modos", val: estado.sync_modos ? "1" : "0" });
        };

        const btnAutoAc = box.querySelector("#ally-tel-ac");
        if (btnAutoAc) {
            btnAutoAc.onclick = () => {
            if (autoAcAplicando || estado.modo_descarga || estado.juego_perfil_activo || aplicandoPerfilJuego || cerrandoJuegoActivo) return;
            const nuevoVal = !(estado.auto_ac_bat === true);
            iniciarTransicionAutoAc(nuevoVal);
            enviarComando({ cmd: "auto_ac_bat", val: nuevoVal ? "1" : "0" });
            reproducirSfx("ok");
            };
        }

        const btnSfx = box.querySelector("#ally-btn-sfx-mute");
        if (btnSfx) {
            btnSfx.onclick = () => {
                sfxMute = !sfxMute;
                estado.sonido_ui = !sfxMute;
                localStorage.setItem("ally_sfx_mute", sfxMute ? "1" : "0");
                actualizarIconoSfx();
                enviarComando({ cmd: "sonido_ui", val: sfxMute ? "0" : "1" });
                if (!sfxMute) reproducirSfx("on");
            };
        }
        setTimeout(actualizarIconoSfx, 0);
        const btnProt = box.querySelector("#ally-btn-prot");
        if (btnProt) {
            btnProt.onclick = () => {
                const nuevoEstado = !(estado.proteccion_termica !== false);
                estado.proteccion_termica = nuevoEstado;
                if (!nuevoEstado) estado.alerta_termica_activa = false;
                actualizarUI();
                enviarComando({ cmd: "proteccion_termica", val: nuevoEstado ? "1" : "0" });
                if (!sfxMute) reproducirSfx(nuevoEstado ? "on" : "off");
            };
        }

        const btnSleepEl = box.querySelector("#ally-btn-sleep");
        const sleepPopEl = box.querySelector("#ally-sleep-popover");
        const sleepStepMinsEl = box.querySelector("#ally-sleep-step-mins");
        const sleepStepActEl = box.querySelector("#ally-sleep-step-act");
        if (window._allySleepMinSel === undefined) window._allySleepMinSel = 30;

        const mostrarPasoSleepMins = () => {
            if (sleepStepActEl) sleepStepActEl.style.display = "none";
            if (sleepStepMinsEl) sleepStepMinsEl.style.display = "flex";
        };

        const mostrarPasoSleepAct = () => {
            if (sleepStepMinsEl) sleepStepMinsEl.style.display = "none";
            if (sleepStepActEl) sleepStepActEl.style.display = "flex";
        };

        if (btnSleepEl && sleepPopEl) {
            btnSleepEl.onclick = () => {
                if (sleepAplicando) return;
                if (estado.sleep_activo) {
                    sleepPopEl.style.display = "none";
                    window._allySleepMinSel = 30;
                    mostrarPasoSleepMins();
                    iniciarTransicionSleep(false);
                    enviarComando({ cmd: "sleep_timer", accion: "cancel" });
                } else {
                    const abriendo = !__allyEsEditable(sleepPopEl);
                    window._allySleepMinSel = 30;
                    sleepPopEl.style.display = abriendo ? "flex" : "none";
                    mostrarPasoSleepMins();
                }
            };
            sleepPopEl.querySelectorAll(".ally-sleep-opt").forEach(opt => {
                opt.onclick = () => {
                    if (sleepAplicando) return;
                    window._allySleepMinSel = parseInt(opt.dataset.min || "30", 10);
                    mostrarPasoSleepAct();
                };
            });
            sleepPopEl.querySelectorAll(".ally-sleep-act").forEach(actBtn => {
                actBtn.onclick = () => {
                    if (sleepAplicando) return;
                    const minsElegidos = window._allySleepMinSel || 30;
                    const accionFin = (actBtn.dataset.act === "poweroff") ? "poweroff" : "suspend";
                    estado.sleep_accion = accionFin;
                    sleepPopEl.style.display = "none";
                    window._allySleepMinSel = 30;
                    mostrarPasoSleepMins();
                    iniciarTransicionSleep(true);
                    enviarComando({ cmd: "sleep_timer", accion: "set", minutos: minsElegidos, accion_fin: accionFin });
                };
            });
        }

        const btnHwAlerta = box.querySelector("#ally-btn-hw-alerta");
        if (btnHwAlerta) {
            btnHwAlerta.onclick = (e) => {
                e.preventDefault();
                e.stopPropagation();
                if (!hwTieneFalloParcial() && !hwMenuAbierto) return;
                hwMenuAbierto = !hwMenuAbierto;
                if (!hwMenuAbierto) hwSubSeleccionado = "";
                actualizarUI();
                reproducirSfx(hwMenuAbierto ? "ok" : "back");
                if (typeof __allyEnfocarElemento === "function") {
                    if (hwMenuAbierto && !hwTieneErrorCritico()) {
                        const primAlerta = Array.from(box.querySelectorAll(".ally-hw-sub-btn")).find(b => estadoSubHw(b.dataset.sub) === "alerta");
                        if (primAlerta) __allyEnfocarElemento(primAlerta);
                    } else if (__allyEsEditable(btnHwAlerta)) {
                        __allyEnfocarElemento(btnHwAlerta);
                    }
                }
            };
        }

        box.querySelectorAll(".ally-hw-sub-btn").forEach(btn => {
            btn.onclick = (e) => {
                e.preventDefault();
                e.stopPropagation();
                const sub = btn.dataset.sub;
                if (estadoSubHw(sub) !== "alerta") return;
                hwSubSeleccionado = sub;
                iniciarReparacionHw(sub);
                reproducirSfx("ok");
            };
        });


        const iconWrapEl = box.querySelector("#ally-game-icon-wrap");
        const normalViewEl = box.querySelector("#ally-game-normal-view");
        const confirmViewEl = box.querySelector("#ally-panic-confirm-view");
        const btnPanicCancel = box.querySelector("#ally-btn-panic-cancel");
        const btnPanicKill = box.querySelector("#ally-btn-panic-kill");

        if (iconWrapEl && normalViewEl && confirmViewEl) {
            iconWrapEl.onclick = () => {
                if (!estado.juego_activo_id || cerrandoJuegoActivo) return;
                normalViewEl.style.display = "none";
                confirmViewEl.style.display = "flex";
                if (btnPanicCancel && window.__allyEnfocarElemento) {
                    window.__allyEnfocarElemento(btnPanicCancel);
                }
                reproducirSfx("on");
            };
        }
        if (btnPanicCancel && normalViewEl && confirmViewEl) {
            btnPanicCancel.onclick = () => {
            confirmViewEl.style.display = "none";
            normalViewEl.style.display = "flex";
            reproducirSfx("off");
            };
        }
        if (btnPanicKill && normalViewEl && confirmViewEl) {
          btnPanicKill.onclick = () => {
            confirmViewEl.style.display = "none";
            normalViewEl.style.display = "flex";
            cerrandoJuegoActivo = true;
            actualizarUI();
            if (typeof __allyEnfocarPrimeroDePestana === "function") {
              __allyEnfocarPrimeroDePestana();
            }
            enviarComando({ cmd: "forzar_cierre_juego", app_id: estado.juego_activo_id });
            reproducirSfx("on");
          };
        }

        function cerrarConfirmacionPanico() {
            if (confirmViewEl && confirmViewEl.style.display !== "none") {
            confirmViewEl.style.display = "none";
            if (normalViewEl) normalViewEl.style.display = "flex";
            }
        }

        const dlRowEl = box.querySelector("#ally-row-descarga");
        if (dlRowEl) {
            dlRowEl.onclick = () => {
                if (estado.juego_activo_id || desactivandoDescargaActivo) return;
                if (estado.modo_descarga) {
                    iniciarBloqueoDesactivandoDescarga();
                    enviarComando({ cmd: "modo_descarga", val: "off" });
                    reproducirSfx("off");
                } else {
                  iniciarTransicionDl(true, "suspend");
                  enviarComando({ cmd: "modo_descarga", val: "on", accion: "suspend" });
                  reproducirSfx("on");
              }
            };
        }
        const dlSuspEl = box.querySelector("#ally-row-dl-susp");
        if (dlSuspEl) {
            const rotarAccionDl = (e) => {
                if (e) e.stopPropagation();
                const orden = ["none", "suspend", "poweroff"];
                const act = estado.descarga_accion_fin || "suspend";
                const sig = orden[(orden.indexOf(act) + 1) % orden.length];
                estado.descarga_accion_fin = sig;
                window.__allyDlAccionLock = Date.now() + 3000;
                window.__allyDlAccionValor = sig;
                actualizarUI();
                enviarComando({ cmd: "modo_descarga", val: "accion", accion: sig });
                reproducirSfx("ok");
            };
            dlSuspEl.onclick = rotarAccionDl;
            const badgeEl = dlSuspEl.querySelector("#ally-dl-susp-badge");
            if (badgeEl) badgeEl.onclick = rotarAccionDl;
        }

        box.addEventListener("pointerdown", (ev) => {
            if (!ev.target.closest("#ally-game-bar")) {
                const cView = document.getElementById("ally-panic-confirm-view");
                const nView = document.getElementById("ally-game-normal-view");
                if (cView && cView.style.display !== "none") {
                    cView.style.display = "none";
                    if (nView) nView.style.display = "flex";
                }
            }
            window.__allyNavActivo = true;
            box.classList.add("ally-gp-active");
            const selAll = "#ally-btn-sync-modos, #ally-tel-ac, #ally-perfil-badge, #ally-row-fan-modo, .ally-perfil-opt, .ally-fan-modo-opt, #ally-row-manual, #ally-row-tdp-boost, #ally-row-boost, #ally-row-bat80, #ally-row-viaje, #ally-row-vincular, #ally-row-tactil, #ally-row-descarga, #ally-row-dl-susp, #ally-row-rgb-activa, #ally-row-vib-activa, #ally-row-smt, #ally-row-gpu-manual, #ally-row-curva-vista, .ally-curva-vista-opt, .ally-dl-opt, .ally-rgb-swatch, button, input[type='range'], [data-subcard='1']";
            const el = ev.target.closest(selAll);
            const sub = ev.target.closest("[data-subcard='1']");
            if (el && el !== sub && __allyEsEditable(el)) {
                __allySubcardActiva = sub || null;
                __allyEnfocarElemento(el);
            } else if (sub && __allyEsEditable(sub)) {
                __allySubcardActiva = null;
                __allyEnfocarElemento(sub);
            }
        });

        const aplicarVibracion = (probar) => {
            window.__allyUltimaEdicion = Date.now();
            actualizarUI();
            enviarComando({
                cmd: "vibracion",
                val: estado.vib_pct || 100,
                activa: estado.vib_activa !== false ? 1 : 0,
                probar: probar || ""
            });
        };

        const vibRow = box.querySelector("#ally-row-vib-activo");
        if (vibRow) {
            vibRow.onclick = () => {
                const nueva = estado.vib_activa === false;
                estado.vib_activa = nueva;
                aplicarVibracion(nueva ? "ambos" : "");
            };
        }

        const vibSlider = box.querySelector("#ally-vib-slider");
        if (vibSlider) {
            vibSlider.oninput = () => {
                window.__allyUltimaEdicion = Date.now();
                const v = Math.max(10, Math.min(100, parseInt(vibSlider.value, 10) || 100));
                estado.vib_pct = v;
                actualizarUI();
            };
            vibSlider.onchange = () => {
                aplicarVibracion("ambos");
            };
        }

        const btnGameToggle = box.querySelector("#ally-wrap-game-toggle");
        if (btnGameToggle) {
            btnGameToggle.onclick = () => {
                if (aplicandoPerfilJuego || autoAcAplicando || cerrandoJuegoActivo) return;
                if (!estado.juego_activo_id) return;
                const nuevoAct = !estado.juego_perfil_activo;
                estado.juego_perfil_activo = nuevoAct;
                if (nuevoAct) estado.juego_tiene_perfil = true;
                iniciarBloqueoAplicando(nuevoAct);
                actualizarUI();
                const items = typeof __allyObtenerItemsNivel === "function" ? __allyObtenerItemsNivel() : [];
                const idx = items.indexOf(btnGameToggle);
                if (idx >= 0 && typeof __allyEnfocarItem === "function") __allyEnfocarItem(idx);
                window.__allyForzarHasta = Date.now() + 3000;
                enviarComando({
                    cmd: "toggle_perfil_juego",
                    app_id: estado.juego_activo_id,
                    val: nuevoAct ? 1 : 0
                });
            };
        }

        const btnGameDel = box.querySelector("#ally-btn-game-del");
        if (btnGameDel) {
            btnGameDel.onclick = () => {
                if (aplicandoPerfilJuego || autoAcAplicando || cerrandoJuegoActivo) return;
                if (!estado.juego_activo_id) return;
                estado.juego_perfil_activo = false;
                estado.juego_tiene_perfil = false;
                iniciarBloqueoAplicando(nuevoAct);
                actualizarUI();
                const items = typeof __allyObtenerItemsNivel === "function" ? __allyObtenerItemsNivel() : [];
                const idx = items.indexOf(btnGameToggle);
                if (idx >= 0 && typeof __allyEnfocarItem === "function") __allyEnfocarItem(idx);
                window.__allyForzarHasta = Date.now() + 3000;
                enviarComando({
                    cmd: "borrar_perfil_juego",
                    app_id: estado.juego_activo_id
                });
            };
        }

        // Protección global anti-rebote para todos los sliders (<input type="range">) en Gamescope
        ["pointerdown", "input", "pointerup", "pointercancel"].forEach((evt) => {
            box.addEventListener(evt, (ev) => {
            if (ev.target && ev.target.matches && ev.target.matches('input[type="range"]')) {
                window.__allyUltimaEdicion = Date.now();
            }
            }, true);
        });
        box.addEventListener("pointermove", (ev) => {
            if (ev.buttons > 0 && ev.target && ev.target.matches && ev.target.matches('input[type="range"]')) {
            window.__allyUltimaEdicion = Date.now();
            }
        }, true);

        return box;
    }


    function actualizarUI() {
        const sec = document.getElementById("ally-center-qam-section");
        if (estado.sonido_ui !== undefined) {
            const nuevoMute = estado.sonido_ui === false;
            if (sfxMute !== nuevoMute) {
                sfxMute = nuevoMute;
                localStorage.setItem("ally_sfx_mute", sfxMute ? "1" : "0");
                actualizarIconoSfx();
            }
        }
        if (!sec) return;
        const sockOk = estado.socket_ok !== false;
        const incomp = sockOk && Boolean(estado.hw_incompatible);
        const bloquearUI = !sockOk || incomp;
        const rebootBox = sec.querySelector("#ally-reboot-notice");
        const btnSyncEl = sec.querySelector("#ally-btn-sync-modos");
        const btnAutoAcEl = sec.querySelector("#ally-tel-ac");


        if (rebootBox) {
            rebootBox.style.display = bloquearUI ? "block" : "none";
            const daemonOk = estado.daemon_ok !== false;
            const icoEl = rebootBox.firstElementChild;
            const titleEl = rebootBox.querySelector("#ally-reboot-title");
            const descEl = rebootBox.querySelector("#ally-reboot-desc");
            if (icoEl) icoEl.textContent = !sockOk ? "🔄" : "⚠️";
            if (titleEl) titleEl.textContent = !sockOk ? (daemonOk ? t("reboot_required") : t("service_inactive")) : t("hw_incompatible");
            if (descEl) descEl.textContent = !sockOk ? (daemonOk ? t("reboot_desc") : t("service_inactive_desc")) : t("hw_incompatible_desc");

            let hermano = rebootBox.nextElementSibling;
            while (hermano) {
                if (bloquearUI) {
                    if (hermano.dataset.origDisplay === undefined) {
                        hermano.dataset.origDisplay = hermano.style.display || "block";
                    }
                    hermano.style.display = "none";
                } else if (hermano.dataset.origDisplay !== undefined) {
                    hermano.style.display = hermano.dataset.origDisplay;
                    delete hermano.dataset.origDisplay;
                }
                hermano = hermano.nextElementSibling;
            }
        }
        [
            btnSyncEl,
            btnAutoAcEl,
            sec.querySelector("#ally-btn-sfx-mute"),
            sec.querySelector("#ally-btn-prot"),
            sec.querySelector("#ally-btn-sleep")
        ].forEach(btn => {
            if (btn) {
                btn.style.opacity = !bloquearUI ? "1" : "0.45";
                btn.style.pointerEvents = !bloquearUI ? "auto" : "none";
            }
        });

        // Actualizar círculo y popover flotante de diagnóstico HW
        const btnHw = sec.querySelector("#ally-btn-hw-alerta");
        const popHw = sec.querySelector("#ally-hw-popover");
        const falloParcial = hwTieneFalloParcial();
        const errCritico = hwTieneErrorCritico();

        const manteniendoseVerde = (!falloParcial && hwMenuAbierto);

        if (!falloParcial) {
            hwSubSeleccionado = "";
            if (hwMenuAbierto && !window.__allyCerrandoHwTimer) {
                window.__allyCerrandoHwTimer = setTimeout(() => {
                    window.__allyCerrandoHwTimer = null;
                    if (!hwTieneFalloParcial()) {
                        hwMenuAbierto = false;
                        const p = document.getElementById("ally-hw-popover");
                        const b = document.getElementById("ally-btn-hw-alerta");
                        if (p) p.style.display = "none";
                        if (b) b.style.display = "none";
                        if (window.__allyNavActivo && typeof __allyEnfocarPrimeroDePestana === "function") {
                            __allyEnfocarPrimeroDePestana();
                        }
                    }
                }, 650);
            }
        }
        if (btnHw) {
            btnHw.style.display = (falloParcial || manteniendoseVerde) ? "inline-block" : "none";
            const focoBtn = (__allyElFoco === btnHw);
            const colorBtn = manteniendoseVerde ? "#22c55e" : (errCritico ? "#ef4444" : "#facc15");
            btnHw.style.setProperty("background", colorBtn, "important");
            btnHw.style.setProperty("border-color", focoBtn ? "#66c0f4" : "#ffffff", "important");
            if (focoBtn) {
                btnHw.style.setProperty("box-shadow", "0 0 0 2.5px #66c0f4, 0 0 10px rgba(102, 192, 244, 0.85)", "important");
            } else {
                btnHw.style.removeProperty("box-shadow");
            }
        }

        if (popHw) {
            popHw.style.display = hwMenuAbierto ? "flex" : "none";
            popHw.style.borderColor = manteniendoseVerde ? "#22c55e" : (errCritico ? "#ef4444" : "#facc15");
            const iconsRow = popHw.querySelector("#ally-hw-icons-row");
            const rebootRow = popHw.querySelector("#ally-hw-reboot-row");
            if (iconsRow) iconsRow.style.display = errCritico ? "none" : "flex";
            if (rebootRow) rebootRow.style.display = errCritico ? "flex" : "none";

            const SVG_MAP = {
                tdp: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 12l4-4"/><path d="M7.5 16.5a6.5 6.5 0 1 1 9 0"/></svg>',
                fan: '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><path d="M12 10.2a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6zm0-8.2c2.5 0 4.2 1.8 3.6 4.1-.4 1.5-1.5 2.4-2.5 3 .9.2 1.8.8 2.2 1.7 1.3-.8 2.9-1.1 4.4-.2 2.1 1.2 2.4 3.6.7 5.2-1.1 1-2.6 1.1-3.8.5-.3.9-.9 1.6-1.8 2 .3 1.5-.1 3.1-1.6 3.9-2.1 1.1-4.5.1-5.1-2.1-.4-1.4.1-2.8 1-3.7-.7-.6-1.1-1.5-1.1-2.5-1.5.2-3.1-.4-3.7-2-.9-2.2.4-4.5 2.7-4.8 1.4-.2 2.7.5 3.4 1.5.6-.7 1.5-1.1 2.5-1.1-.1-1.5.6-3.1 2.2-3.6.4-.1.8-.2 1.3-.2z"/></svg>',
                rgb: '<svg width="13" height="13" viewBox="0 0 24 24"><defs><linearGradient id="allyMiniRgb" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#ff3b30"/><stop offset="35%" stop-color="#ffcc00"/><stop offset="68%" stop-color="#34c759"/><stop offset="100%" stop-color="#007aff"/></linearGradient></defs><circle cx="12" cy="12" r="9" fill="url(#allyMiniRgb)"/><circle cx="12" cy="12" r="3.2" fill="#1b2838"/></svg>',
                refresh: '<svg class="ally-hw-spin" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M21 2v6h-6"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M3 22v-6h6"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>'
            };

            popHw.querySelectorAll(".ally-hw-sub-btn").forEach(b => {
                const sub = b.dataset.sub;
                const st = estadoSubHw(sub);
                const esOk = st === "ok";
                const esErr = st === "error";
                const esRep = st === "reparando";
                const tieneFoco = (__allyElFoco === b && st === "alerta");

                b.style.pointerEvents = (st === "alerta" || esRep) ? "auto" : "none";
                b.style.setProperty("border-color", tieneFoco ? "#66c0f4" : (esOk ? "#22c55e" : (esErr ? "#ef4444" : "#facc15")), "important");
                b.style.setProperty("color", esOk ? "#22c55e" : (esErr ? "#ef4444" : "#facc15"), "important");
                b.style.setProperty("background", esOk ? "#163322" : (esErr ? "#3b181c" : (tieneFoco || esRep ? "#5e4c14" : "#382f14")), "important");
                if (tieneFoco) {
                    b.style.setProperty("box-shadow", "0 0 0 2px #66c0f4, 0 0 8px rgba(102, 192, 244, 0.85)", "important");
                } else {
                    b.style.removeProperty("box-shadow");
                }
                b.innerHTML = esRep ? SVG_MAP.refresh : SVG_MAP[sub];
                const spinSvg = b.querySelector(".ally-hw-spin");
                if (spinSvg) spinSvg.style.animation = "allySpin 0.75s linear infinite";
            });
        }

        if (bloquearUI) return;

        [["#ally-pane-tdp", "tdp"], ["#ally-pane-fan", "fan"], ["#ally-pane-rgb", "rgb"]].forEach(([sel, sub]) => {
            const pane = sec.querySelector(sel);
            if (!pane) return;
            const bloqueado = estadoSubHw(sub) === "error";
            pane.classList.toggle("ally-pane-locked", bloqueado);
            const banner = pane.querySelector(".ally-pane-lock-banner");
            if (banner) banner.style.display = bloqueado ? "block" : "none";
        });

        const hayJuego = Boolean(estado.juego_activo_id);
        const perfilJuegoOn = hayJuego && Boolean(estado.juego_perfil_activo);
        if (!hayJuego) {
            const cView = sec.querySelector("#ally-panic-confirm-view");
            const nView = sec.querySelector("#ally-game-normal-view");
            if (cView && cView.style.display !== "none") {
                cView.style.display = "none";
                if (nView) nView.style.display = "flex";
            }
        }

        // Ocultar pestaña y panel RGB en modelos sin iluminación RGB (ej. ROG Xbox Ally)
        const tieneRgb = estado.soporta_rgb !== false;
        const tieneVib = estado.soporta_vib !== false;
        const tienePerif = tieneRgb || tieneVib;
        const tabRgbBtn = sec.querySelector("#ally-tab-rgb");
        if (tabRgbBtn) tabRgbBtn.style.display = tienePerif ? "flex" : "none";
        const rgbRow = sec.querySelector("#ally-row-rgb-activo");
        if (rgbRow) rgbRow.style.display = tieneRgb ? "flex" : "none";
        const rgbControles = sec.querySelector("#ally-rgb-controles");
        if (rgbControles) rgbControles.style.display = tieneRgb ? "block" : "none";
        if (!tienePerif && tabActiva === "rgb" && sec.__activarPestana) {
            sec.__activarPestana("tdp");
        }

        const vibSec = sec.querySelector("#ally-vib-section");
        if (vibSec) {
            vibSec.style.display = tieneVib ? "block" : "none";
            vibSec.style.marginTop = tieneRgb ? "12px" : "0";
            vibSec.style.paddingTop = tieneRgb ? "12px" : "0";
            vibSec.style.borderTop = tieneRgb ? "1px solid #2a475e" : "none";
            const vAct = estado.vib_activa !== false;
            const vPct = Math.max(10, Math.min(100, parseInt(estado.vib_pct, 10) || 100));
            const vBadge = sec.querySelector("#ally-vib-activo-badge");
            const vVal = sec.querySelector("#ally-vib-val");
            const vWrap = sec.querySelector("#ally-vib-slider-wrap");
            const vSl = sec.querySelector("#ally-vib-slider");
            const vLblAct = sec.querySelector("#ally-lbl-vib-activo");
            const vLblVal = sec.querySelector("#ally-lbl-vib-val");
            if (vLblAct) vLblAct.style.color = vAct ? "#ffffff" : "#8b929a";
            if (vLblVal) vLblVal.style.color = vAct ? "#ffffff" : "#8b929a";
            if (vBadge) {
                vBadge.textContent = vAct ? "ON" : "OFF";
                vBadge.style.background = vAct ? "#66c0f4" : "#2a475e";
                vBadge.style.color = vAct ? "#0e141b" : "#fff";
            }
            if (vVal) vVal.textContent = `${vPct}%`;
            if (vWrap) {
                vWrap.style.opacity = vAct ? "1" : "0.45";
                vWrap.style.pointerEvents = vAct ? "auto" : "none";
            }
            if (vSl) {
                if (document.activeElement !== vSl) vSl.value = vPct;
                const pctV = ((vPct - 10) / 90) * 100;
                vSl.style.background = `linear-gradient(to right, #66c0f4 ${pctV}%, #2a475e ${pctV}%)`;
            }
            sec.querySelectorAll(".ally-vib-tick").forEach((tk, idx) => {
                tk.style.background = (vAct && (10 + idx * 5) <= vPct) ? "#66c0f4" : "#4f6478";
            });
        }


        sec.querySelector("#ally-tel-modelo").textContent = `⚡ ${estado.modelo || "Ally X Native Control"}`;
        const btnSync = sec.querySelector("#ally-btn-sync-modos");
        if (btnSync) {
            const sOn = estado.sync_modos !== false;
            btnSync.textContent = sOn ? `🔗 ${t("sync_on")}` : `🔓 ${t("per_mode")}`;
            btnSync.style.borderColor = sOn ? "#66c0f4" : "#f5b041";
            btnSync.style.background = sOn ? "rgba(102, 192, 244, 0.18)" : "rgba(245, 176, 65, 0.16)";
            btnSync.style.color = sOn ? "#66c0f4" : "#f5b041";
            const blqSync = perfilJuegoOn || !!estado.modo_descarga || aplicandoPerfilJuego || cerrandoJuegoActivo || autoAcAplicando;
            btnSync.style.opacity = blqSync ? "0.4" : "1";
            btnSync.style.pointerEvents = blqSync ? "none" : "auto";
        }

        const btnProt = sec.querySelector("#ally-btn-prot");
        if (btnProt) {
            const ptActiva = (estado.proteccion_termica !== false);
            const enAlerta = ptActiva && !!estado.alerta_termica_activa;
            btnProt.classList.toggle("ally-prot-alerta", enAlerta);
            if (!enAlerta) {
                if (ptActiva) {
                    btnProt.style.background = "rgba(102, 192, 244, 0.18)";
                    btnProt.style.borderColor = "#66c0f4";
                    btnProt.style.color = "#66c0f4";
                    btnProt.style.opacity = "1";
                } else {
                    btnProt.style.background = "rgba(27, 40, 56, 0.7)";
                    btnProt.style.borderColor = "rgba(255, 255, 255, 0.15)";
                    btnProt.style.color = "#8b929a";
                    btnProt.style.opacity = "1";
                }
            }
        }

        const btnSleep = sec.querySelector("#ally-btn-sleep");
        if (btnSleep) {
            const slpOn = Boolean(estado.sleep_activo) && Number(estado.sleep_restante_seg || 0) > 0;
            if (sleepAplicando && sleepEsperado !== null && slpOn === sleepEsperado && !sleepConfirmadoTs) {
                sleepConfirmadoTs = Date.now();
                if (sleepMaxTimer) clearTimeout(sleepMaxTimer);
                sleepMaxTimer = setTimeout(() => {
                    sleepAplicando = false;
                    sleepEsperado = null;
                    sleepConfirmadoTs = 0;
                    actualizarUI();
                }, 1000);
            }
            btnSleep.classList.toggle("ally-sleep-running", slpOn && !sleepAplicando);
            const esApagarSleep = (estado.sleep_accion === "poweroff");
            const bgSleepActivo = esApagarSleep ? "rgba(239, 68, 68, 0.22)" : "rgba(102, 192, 244, 0.22)";
            const bdSleepActivo = esApagarSleep ? "#ef4444" : "#66c0f4";
            const fgSleepActivo = esApagarSleep ? "#fca5a5" : "#ffffff";

            if (sleepAplicando) {
                btnSleep.style.pointerEvents = "none";
                btnSleep.style.opacity = "0.75";
                btnSleep.style.width = "24px";
                btnSleep.style.minWidth = "24px";
                btnSleep.innerHTML = `<span class="ally-spin-hourglass">⏳</span>`;
                btnSleep.style.background = bgSleepActivo;
                btnSleep.style.borderColor = bdSleepActivo;
                btnSleep.style.color = fgSleepActivo;
            } else if (slpOn) {
                const remSec = Number(estado.sleep_restante_seg || 0);
                const minsRest = Math.ceil(remSec / 60);
                btnSleep.style.pointerEvents = "auto";
                btnSleep.style.opacity = "1";
                btnSleep.style.width = "24px";
                btnSleep.style.minWidth = "24px";
                btnSleep.style.maxWidth = "24px";
                btnSleep.style.padding = "0";
                btnSleep.style.fontSize = "9.5px";
                btnSleep.style.letterSpacing = "-0.4px";
                btnSleep.textContent = `${minsRest}m`;
                btnSleep.title = t("cancel_timer");
                btnSleep.style.background = bgSleepActivo;
                btnSleep.style.borderColor = bdSleepActivo;
                btnSleep.style.color = fgSleepActivo;

                if (remSec <= 5) {
                    btnSleep.classList.remove("ally-sleep-blink-1", "ally-sleep-blink-2");
                    btnSleep.classList.add("ally-sleep-blink-urgent");
                } else {
                    btnSleep.classList.remove("ally-sleep-blink-urgent");
                    if (remSec <= 300 && remSec > 294 && !sleepBlink5Hecho) {
                        sleepBlink5Hecho = true;
                        btnSleep.classList.remove("ally-sleep-blink-1");
                        void btnSleep.offsetWidth;
                        btnSleep.classList.add("ally-sleep-blink-1");
                    }
                    if (remSec <= 60 && remSec > 54 && !sleepBlink1Hecho) {
                        sleepBlink1Hecho = true;
                        btnSleep.classList.remove("ally-sleep-blink-2");
                        void btnSleep.offsetWidth;
                        btnSleep.classList.add("ally-sleep-blink-2");
                    }
                }
            } else {
                sleepBlink5Hecho = false;
                sleepBlink1Hecho = false;
                btnSleep.classList.remove("ally-sleep-blink-1", "ally-sleep-blink-2", "ally-sleep-blink-urgent");
                btnSleep.style.width = "24px";
                btnSleep.style.minWidth = "24px";
                btnSleep.innerHTML = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
                btnSleep.title = t("sleep_timer");
                btnSleep.style.background = "transparent";
                btnSleep.style.borderColor = "rgba(255, 255, 255, 0.15)";
                btnSleep.style.color = "#8b929a";
                btnSleep.style.padding = "0 4px";
                btnSleep.style.fontSize = "11px";
                btnSleep.style.pointerEvents = "auto";
                btnSleep.style.opacity = "1";

            }
        }

        sec.querySelector("#ally-tel-ac").textContent = estado.ac_conectado ? "AC" : "BAT";
        const tempVal = Number(estado.temp ?? 0);
        let pTramo = window.__allyTramoTemp ?? 0;
        let nuevoTramo = 0;
        if (tempVal >= 90 || (pTramo === 5 && tempVal > 88)) nuevoTramo = 5;
        else if (tempVal > 85 || (pTramo >= 4 && tempVal > 83)) nuevoTramo = 4;
        else if (tempVal > 75 || (pTramo >= 3 && tempVal > 73)) nuevoTramo = 3;
        else if (tempVal > 65 || (pTramo >= 2 && tempVal > 63)) nuevoTramo = 2;
        else if (tempVal > 48 || (pTramo >= 1 && tempVal > 46)) nuevoTramo = 1;
        window.__allyTramoTemp = nuevoTramo;
        const tempEl = sec.querySelector("#ally-tel-temp");
        tempEl.textContent = `${estado.temp ?? "--"} °C`;
        if ((estado.rgb_modo || "fijo") === "temp" && (estado.rgb_brillo ?? 80) > 0) {
            tempEl.style.color = nuevoTramo === 0 ? "#38bdf8" :
                                 nuevoTramo === 1 ? "#22c55e" :
                                 nuevoTramo === 2 ? "#eab308" :
                                 nuevoTramo === 3 ? "#f97316" :
                                                    "#ef4444";
        } else {
            tempEl.style.color = tempVal >= 85 ? "#ef4444" :
                                 tempVal >= 75 ? "#f97316" :
                                 tempVal >= 65 ? "#eab308" :
                                 tempVal >= 49 ? "#22c55e" :
                                                 "#38bdf8";
        }
        sec.querySelector("#ally-tel-watts").textContent = `${estado.watts ?? "--"} W`;
        const cpuUsoEl = sec.querySelector("#ally-tel-cpu-uso");
        const gpuUsoEl = sec.querySelector("#ally-tel-gpu-uso");
        if (cpuUsoEl) cpuUsoEl.textContent = `${estado.cpu_uso ?? 0}%`;
        if (gpuUsoEl) gpuUsoEl.textContent = `${estado.gpu_uso ?? 0}%`;
        sec.querySelector("#ally-tel-cpu").textContent = `${((estado.cpu_mhz ?? 0) / 1000).toFixed(1)} GHz`;
        sec.querySelector("#ally-tel-gpu").textContent = `${((estado.gpu_mhz ?? 0) / 1000).toFixed(1)} GHz`;
        const fanCpuEl = sec.querySelector("#ally-tel-fan-cpu");
        const fanGpuEl = sec.querySelector("#ally-tel-fan-gpu");
        if (fanCpuEl) fanCpuEl.textContent = `C: ${estado.cpu_rpm ?? 0}`;
        if (fanGpuEl) fanGpuEl.textContent = `G: ${estado.gpu_rpm ?? 0}`;
        const acEl = sec.querySelector("#ally-tel-ac");
        const pctBat = estado.bat_pct ?? 100;
        if (acEl) {
            const enJuegoPerfil = Boolean(estado.juego_perfil_activo);
            const autoOn = Boolean(estado.auto_ac_bat);
            if (autoAcAplicando && autoAcEsperado !== null && autoOn === autoAcEsperado && !autoAcConfirmadoTs) {
                autoAcConfirmadoTs = Date.now();
                if (autoAcMaxTimer) clearTimeout(autoAcMaxTimer);
                    autoAcMaxTimer = setTimeout(() => {
                    autoAcAplicando = false;
                    autoAcEsperado = null;
                    autoAcConfirmadoTs = 0;
                    actualizarUI();
                }, 1000);
            }

            const autoVisual = (autoAcAplicando && autoAcEsperado !== null) ? autoAcEsperado : autoOn;
            const blqAc = enJuegoPerfil || !!estado.modo_descarga || autoAcAplicando || aplicandoPerfilJuego || cerrandoJuegoActivo;


            if (enJuegoPerfil) {
                acEl.textContent = (estado.ac_conectado ? "🎮🔌 " : "🎮🔋 ") + pctBat + "%";
                acEl.style.borderColor = "#a855f7";
                acEl.style.background = "rgba(168, 85, 247, 0.18)";
                acEl.style.color = "#d8b4fe";
            } else {
                if (autoAcAplicando) {
                acEl.innerHTML = `<span class="ally-spin-hourglass">⏳</span> ${pctBat}%`;
                } else {
                acEl.textContent = (estado.ac_conectado ? "🔌 " : "🔋 ") + pctBat + "%";
                }
                acEl.style.borderColor = autoVisual ? "#f5b041" : "#66c0f4";
                acEl.style.background = autoVisual ? "rgba(245, 176, 65, 0.16)" : "rgba(102, 192, 244, 0.16)";
                acEl.style.color = estado.ac_conectado ? "#58d68d" : "#f5b041";
            }
            acEl.style.opacity = (enJuegoPerfil || !!estado.modo_descarga || aplicandoPerfilJuego || cerrandoJuegoActivo) ? "0.6" : (autoAcAplicando ? "0.75" : "1");
            acEl.style.pointerEvents = blqAc ? "none" : "auto";
        }

        const batLbl = sec.querySelector("#ally-tel-bat-lbl");
        const batWattsEl = sec.querySelector("#ally-tel-bat-watts");
        const tiempoLbl = sec.querySelector("#ally-tel-tiempo-lbl");
        const tiempoEl = sec.querySelector("#ally-tel-bat-tiempo");
        const wBat = parseFloat(estado.bat_watts || "0");

        if (estado.ac_conectado && wBat < 0.5) {
            batLbl.textContent = `🔋 ${t("battery")}:`;
            batWattsEl.textContent = estado.bateria_80 ? t("limit_80") : t("full");
            batWattsEl.style.color = "#58d68d";
            tiempoLbl.textContent = `${t("status")}:`;
            tiempoEl.textContent = t("idle");
            tiempoEl.style.color = "#58d68d";
        } else if (estado.ac_conectado) {
            batLbl.textContent = `⚡ ${t("charging")}:`;
            batWattsEl.textContent = `+${estado.bat_watts} W`;
            batWattsEl.style.color = "#66c0f4";
            tiempoLbl.textContent = `${t("status")}:`;
            tiempoEl.textContent = t("in_charge");
            tiempoEl.style.color = "#66c0f4";
        } else {
            batLbl.textContent = `🔋 ${t("consumption")}:`;
            batWattsEl.textContent = `${estado.bat_watts ?? "0.0"} W`;
            batWattsEl.style.color = "#dcdedf";
            tiempoLbl.textContent = `${t("remaining")}:`;
            tiempoEl.textContent = estado.bat_tiempo || "--";
            tiempoEl.style.color = "#66c0f4";
        }
        const maxHw = estado.tdp_max || 30;
        const pMax = estado.ac_conectado ? `${maxHw}W` : "25W";
        const nombres = { 0: `${t("quiet")} (13W)`, 1: `${t("balanced")} (17W)`, 2: `${t("performance")} (${pMax})` };
        const elPerfilTxt = sec.querySelector("#ally-perfil-badge");
        if (elPerfilTxt) elPerfilTxt.textContent = (nombres[estado.perfil] ?? `${t("performance")} (${pMax})`) + " ▾";
        const optRend = sec.querySelector('.ally-perfil-opt[data-val="2"]');
        if (optRend) optRend.textContent = `${t("performance")} (${pMax})`;
        const manualOn = Boolean(estado.tdp_manual);
        const mBadge = sec.querySelector("#ally-manual-badge");
        if (mBadge) {
            mBadge.textContent = manualOn ? "ON" : "OFF";
            mBadge.style.background = manualOn ? "#66c0f4" : "#2a475e";
            mBadge.style.color = manualOn ? "#0e141b" : "#fff";
        }
        const lblManual = sec.querySelector("#ally-lbl-manual");
        if (lblManual) lblManual.style.color = manualOn ? "#dcdedf" : "#8b929a";
        const mBox = sec.querySelector("#ally-manual-box");
        if (mBox) {
            mBox.style.opacity = manualOn ? "1" : "0.4";
            mBox.style.pointerEvents = manualOn ? "auto" : "none";
        }
        const pWrap = sec.querySelector("#ally-perfil-wrapper");
        if (pWrap) {
            pWrap.style.opacity = manualOn ? "0.4" : "1";
            pWrap.style.pointerEvents = manualOn ? "none" : "auto";
        }
        const maxActual = (estado.ac_conectado || maxHw > 30) ? maxHw : 25;
        const preset30 = sec.querySelector("#ally-preset-30");
        if (preset30) {
            preset30.style.display = maxActual >= 30 ? "block" : "none";
            preset30.dataset.w = String(maxActual);
            preset30.textContent = `${maxActual}W`;
        }
        if (!manualOn) {
            estado.tdp = tdpPorPerfil(estado.perfil, estado.ac_conectado);
        } else if (estado.tdp > maxActual) {
            estado.tdp = maxActual;
        }
        const tdpS = sec.querySelector("#ally-tdp-slider");
        tdpS.max = maxActual;
        tdpS.value = estado.tdp;
        __allyPintarRellenoSlider(tdpS);
        sec.querySelector("#ally-tdp-val").textContent = `${estado.tdp} W`;

        const tbHabilitado = manualOn && estado.tdp >= 25;
        const tbActivo = tbHabilitado && Boolean(estado.tdp_boost);
        const tbRow = sec.querySelector("#ally-row-tdp-boost");
        const tbBadge = sec.querySelector("#ally-tdp-boost-badge");
        tbRow.style.opacity = tbHabilitado ? "1" : "0.4";
        tbRow.style.pointerEvents = tbHabilitado ? "auto" : "none";
        tbBadge.textContent = tbActivo ? "ON" : "OFF";
        tbBadge.style.background = tbActivo ? "#66c0f4" : "#2a475e";
        tbBadge.style.color = tbActivo ? "#0e141b" : "#fff";
        const lblPico = sec.querySelector("#ally-lbl-pico");
        if (lblPico) lblPico.style.color = tbActivo ? "#dcdedf" : "#8b929a";

        const smtRow = sec.querySelector("#ally-row-smt");
        if (smtRow) smtRow.style.display = estado.smt_soporta === false ? "none" : "flex";

        const aplicarEstiloTile = (rowId, badgeId, activo) => {
            const r = sec.querySelector(rowId);
            const b = sec.querySelector(badgeId);
            if (!r || !b) return;
            b.textContent = activo ? "ON" : "OFF";
            b.style.opacity = activo ? "0.9" : "0.85";
            r.style.background = activo ? "#66c0f4" : "#2a475e";
            r.style.color = activo ? "#0e141b" : "#ffffff";
            r.style.borderColor = activo ? "#66c0f4" : "rgba(255,255,255,0.12)";
        };
        const tactilRow = sec.querySelector("#ally-row-tactil");
        if (tactilRow) {
        tactilRow.style.display = "flex";
        const soportaTactil = estado.soporta_tactil !== false;
        const hayJuego = Boolean(estado.juego_activo_id);
        const tactilHabilitado = soportaTactil && hayJuego;
        const tactilOn = tactilHabilitado ? (estado.tactil !== false) : true;
        aplicarEstiloTile("#ally-row-tactil", "#ally-tactil-badge", tactilOn);
        tactilRow.style.opacity = tactilHabilitado ? "1" : "0.4";
        tactilRow.style.pointerEvents = tactilHabilitado ? "auto" : "none";
        }
        const viajeActivo = Boolean(estado.modo_viaje);
        const bat80Activo = Boolean(estado.bateria_80);
        aplicarEstiloTile("#ally-row-bat80", "#ally-bat80-badge", bat80Activo);
        const bat80Row = sec.querySelector("#ally-row-bat80");
        if (bat80Row) {
            bat80Row.style.opacity = viajeActivo ? "0.45" : "1";
            bat80Row.style.pointerEvents = viajeActivo ? "none" : "auto";
        }
        const viajeHabilitado = bat80Activo && Boolean(estado.ac_conectado);
        aplicarEstiloTile("#ally-row-viaje", "#ally-viaje-badge", viajeActivo);
        const viajeRow = sec.querySelector("#ally-row-viaje");
        if (viajeRow) {
            viajeRow.style.opacity = viajeHabilitado ? "1" : "0.4";
            viajeRow.style.pointerEvents = viajeHabilitado ? "auto" : "none";
        }
        aplicarEstiloTile("#ally-row-smt", "#ally-smt-badge", Boolean(estado.smt));
        aplicarEstiloTile("#ally-row-boost", "#ally-boost-badge", Boolean(estado.boost));
        aplicarEstiloTile("#ally-row-descarga", "#ally-descarga-badge", Boolean(estado.modo_descarga));
        const dlRow = sec.querySelector("#ally-row-descarga");
        const dlBadge = sec.querySelector("#ally-descarga-badge");
        if (dlRow) {
            if (desactivandoDescargaActivo) {
                dlRow.style.opacity = "0.65";
                dlRow.style.pointerEvents = "none";
                dlRow.style.background = "#1b2838";
                dlRow.style.color = "#f39c12";
                dlRow.style.borderColor = "rgba(243, 156, 18, 0.45)";
                if (dlBadge) dlBadge.innerHTML = `<span class="ally-spinner"></span>${t("deactivating")}`;
            } else {
                dlRow.style.opacity = hayJuego ? "0.4" : "1";
                dlRow.style.pointerEvents = hayJuego ? "none" : "auto";
            }
        }
        const dlInfo = sec.querySelector("#ally-dl-info");
        if (dlInfo) {
            const dlAct = Boolean(estado.modo_descarga);
            const viajeAct = Boolean(estado.modo_viaje);
            dlInfo.style.display = (dlAct || viajeAct) ? "block" : "none";
            const dlTxt = dlInfo.querySelector("#ally-dl-info-txt");
            const viajeTxt = dlInfo.querySelector("#ally-viaje-info-txt");
            if (dlTxt) dlTxt.style.display = dlAct ? "block" : "none";
            if (viajeTxt) {
                viajeTxt.style.display = viajeAct ? "block" : "none";
                viajeTxt.style.marginTop = (dlAct && viajeAct) ? "6px" : "0";
                viajeTxt.style.paddingTop = (dlAct && viajeAct) ? "6px" : "0";
                viajeTxt.style.borderTop = (dlAct && viajeAct) ? "1px solid rgba(255,255,255,0.08)" : "none";
            }
        }
        const dlSuspBadge = sec.querySelector("#ally-dl-susp-badge, #ally-dlsusp-badge");
        const dlOn = Boolean(estado.modo_descarga) && !desactivandoDescargaActivo;
        const dlSuspRow = sec.querySelector("#ally-row-dl-susp");
        if (dlSuspRow) dlSuspRow.style.display = dlOn ? "flex" : "none";

        if (dlSuspBadge) {
            if (Date.now() < (window.__allyDlAccionLock || 0) && window.__allyDlAccionValor) {
                estado.descarga_accion_fin = window.__allyDlAccionValor;
            }
            const acc = estado.descarga_accion_fin || "suspend";
            const mapaTxt = { none: `${t("do_nothing")}`, suspend: `${t("suspend_action")}`, poweroff: `${t("poweroff_action")}` };
            dlSuspBadge.textContent = mapaTxt[acc] || `${t("suspend_action")}`;
            dlSuspBadge.style.background = acc === "none" ? "#2a475e" : (acc === "poweroff" ? "#e74c3c" : "#2ecc71");
            dlSuspBadge.style.color = acc === "none" ? "#fff" : (acc === "poweroff" ? "#fff" : "#0b0e14");
        }

        const gpuOn = Boolean(estado.gpu_manual);
        const gpuBadge = sec.querySelector("#ally-gpu-manual-badge");
        gpuBadge.textContent = gpuOn ? "ON" : "OFF";
        gpuBadge.style.background = gpuOn ? "#66c0f4" : "#2a475e";
        gpuBadge.style.color = gpuOn ? "#0e141b" : "#fff";
        const lblGpuMan = sec.querySelector("#ally-lbl-gpu-manual");
        if (lblGpuMan) lblGpuMan.style.color = gpuOn ? "#dcdedf" : "#8b929a";
        const gpuBox = sec.querySelector("#ally-gpu-box");
        gpuBox.style.opacity = gpuOn ? "1" : "0.4";
        gpuBox.style.pointerEvents = gpuOn ? "auto" : "none";

        const gMin = estado.gpu_min_mhz || 800;
        const gMax = estado.gpu_max_mhz || 2700;
        const gpuS = sec.querySelector("#ally-gpu-slider");
        gpuS.min = gMin;
        gpuS.max = gMax;
        gpuS.value = Math.max(gMin, Math.min(gMax, estado.gpu_max || 1800));
        __allyPintarRellenoSlider(gpuS);
        sec.querySelector("#ally-gpu-val").textContent = `${gpuS.value} MHz`;

        const ticksEl = sec.querySelector("#ally-gpu-ticks");
        if (ticksEl) {
            const minHw = gMin;
            const maxHw = gMax;
            const rangoKey = `${minHw}-${maxHw}`;
            if (ticksEl.dataset.rango !== rangoKey) {
                ticksEl.dataset.rango = rangoKey;
                const marcas = [minHw, 1400, 2100, maxHw].filter((v, idx, arr) => v >= minHw && v <= maxHw && arr.indexOf(v) === idx);
                let html = "";
                for (let f = minHw; f <= maxHw; f += 100) {
                    const pct = ((f - minHw) / (maxHw - minHw)) * 100;
                    const esPrincipal = marcas.includes(f);
                    const alto = esPrincipal ? "6px" : "4px";
                    const color = esPrincipal ? "#3dace9" : "rgba(61, 174, 233, 0.55)";
                    html += `<span style="position: absolute; top: 0; left: calc(12px + (100% - 24px) * ${pct / 100}); transform: translateX(-50%); width: 1.5px; height: ${alto}; background: ${color};"></span>`;
                }
                html += marcas.map(v => {
                    const pct = ((v - minHw) / (maxHw - minHw)) * 100;
                    return `<span style="position: absolute; top: 8px; left: calc(11px + (100% - 22px) * ${pct / 100}); transform: translateX(-50%); white-space: nowrap;">${v}</span>`;
                }).join("");
                ticksEl.innerHTML = html;
            }
        }

        const modoFan = estado.modo_fan || "auto";
        const nombresFan = { auto: t("fan_auto_bios"), manual: t("fan_manual_profiles"), curva: t("fan_custom_curve") };
        sec.querySelector("#ally-fan-modo-badge").textContent = (nombresFan[modoFan] || t("fan_auto_bios")) + " ▾";
        sec.querySelector("#ally-fan-sub-auto").style.display = modoFan === "auto" ? "block" : "none";
        sec.querySelector("#ally-fan-sub-manual").style.display = modoFan === "manual" ? "block" : "none";
        sec.querySelector("#ally-fan-sub-curva").style.display = modoFan === "curva" ? "block" : "none";

        const vincOn = Boolean(estado.vincular_fans);
        const vincBadge = sec.querySelector("#ally-vincular-badge");
        vincBadge.textContent = vincOn ? "ON" : "OFF";
        vincBadge.style.background = vincOn ? "#66c0f4" : "#2a475e";
        vincBadge.style.color = vincOn ? "#0e141b" : "#fff";
        const lblVinc = sec.querySelector("#ally-lbl-vincular");
        if (lblVinc) lblVinc.style.color = vincOn ? "#dcdedf" : "#8b929a";

        sec.querySelector("#ally-fan-ambos-box").style.display = vincOn ? "block" : "none";
        sec.querySelector("#ally-fan-sep-box").style.display = vincOn ? "none" : "flex";

        const pctAmbos = estado.fan_pct ?? 50;
        sec.querySelector("#ally-fan-ambos-slider").value = pctAmbos;
        __allyPintarRellenoSlider(sec.querySelector("#ally-fan-ambos-slider"));
        sec.querySelector("#ally-fan-ambos-val").textContent = `${pctAmbos}%`;
        sec.querySelector("#ally-fan-cpu-slider").value = estado.cpu_pct ?? pctAmbos;
        __allyPintarRellenoSlider(sec.querySelector("#ally-fan-cpu-slider"));
        sec.querySelector("#ally-fan-cpu-val").textContent = `${estado.cpu_pct ?? pctAmbos}%`;
        sec.querySelector("#ally-fan-gpu-slider").value = estado.gpu_pct ?? pctAmbos;
        __allyPintarRellenoSlider(sec.querySelector("#ally-fan-gpu-slider"));
        sec.querySelector("#ally-fan-gpu-val").textContent = `${estado.gpu_pct ?? pctAmbos}%`;

        if (Array.isArray(estado.curva) && estado.curva.length === 8) {
            const vals = sec.querySelectorAll(".ally-pt-val");
            sec.querySelectorAll(".ally-pt").forEach((sl, i) => {
                sl.value = estado.curva.at(i);
                __allyPintarRellenoSlider(sl);
                if (vals.item(i)) vals.item(i).textContent = `${estado.curva.at(i)}%`;
            });
            if (window.__allyDibujarGraficaCurva) window.__allyDibujarGraficaCurva();

        }

        if (!tieneRgb) return;

        const rgbOn = (estado.rgb_brillo ?? 80) > 0;
        if (rgbOn) estado.rgb_brillo_previo = estado.rgb_brillo;
        const rgbActBadge = sec.querySelector("#ally-rgb-activo-badge");
        rgbActBadge.textContent = rgbOn ? "ON" : "OFF";
        const lblRgb = sec.querySelector("#ally-lbl-rgb");
        if (lblRgb) lblRgb.style.color = rgbOn ? "#dcdedf" : "#8b929a";
        rgbActBadge.style.background = rgbOn ? "#66c0f4" : "#2a475e";
        rgbActBadge.style.color = rgbOn ? "#0e141b" : "#fff";

        const rgbCtrl = sec.querySelector("#ally-rgb-controles");
        rgbCtrl.style.opacity = rgbOn ? "1" : "0.4";
        rgbCtrl.style.pointerEvents = rgbOn ? "auto" : "none";

        const modoRgb = estado.rgb_modo || "fijo";
        const circEl = sec.querySelector("#ally-rgb-circulo");
        if (circEl) {
            if (!document.getElementById("ally-rgb-anim-style")) {
                const st = document.createElement("style");
                st.id = "ally-rgb-anim-style";
                st.textContent = "@keyframes allySpin { to { transform: rotate(360deg); } } @keyframes allyPulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; } }";
                document.head.appendChild(st);
            }
            const velAct = estado.rgb_vel || 2;
            const durSpin = velAct === 1 ? "4.5s" : (velAct === 3 ? "1.2s" : "2.5s");
            const durPulse = velAct === 1 ? "3.6s" : (velAct === 3 ? "1.1s" : "2.0s");
            const rgbArr = Array.isArray(estado.rgb) && estado.rgb.length === 3 ? estado.rgb : [0, 210, 255];
            const rgbCss = `rgb(${rgbArr[0]}, ${rgbArr[1]}, ${rgbArr[2]})`;

            circEl.style.animation = "none";
            if (!rgbOn) {
                circEl.style.background = "#222222";
            } else if (modoRgb === "ciclo" || modoRgb === "arcoiris") {
                circEl.style.background = "linear-gradient(90deg, #ff0000 0%, #00ff00 33%, #00d2ff 66%, #a528ff 100%)";
                circEl.style.animation = `allySpin ${durSpin} linear infinite`;
            } else if (modoRgb === "respiracion") {
                circEl.style.background = rgbCss;
                circEl.style.animation = `allyPulse ${durPulse} ease-in-out infinite`;
            } else if (modoRgb === "temp") {
                const tr = window.__allyTramoTemp ?? 0;
                if (tr === 0) circEl.style.background = "rgb(0, 210, 255)";
                else if (tr === 1) circEl.style.background = "rgb(0, 255, 0)";
                else if (tr === 2) circEl.style.background = "rgb(255, 220, 0)";
                else if (tr === 3) circEl.style.background = "rgb(255, 105, 0)";
                else {
                    circEl.style.background = "rgb(255, 0, 0)";
                    if (tr === 5) circEl.style.animation = "allyPulse 1.0s ease-in-out infinite";
                }
            } else if (modoRgb === "bateria") {
                const b = estado.bat_pct ?? 80;
                circEl.style.background = estado.ac_conectado ? "rgb(0,255,0)" : (b > 60 ? "rgb(0,255,0)" : (b >= 25 ? "rgb(255,165,0)" : (b > 10 ? "rgb(255,110,0)" : "rgb(255,0,0)")));
            } else if (modoRgb === "hora") {
                const h = new Date().getHours();
                circEl.style.background = (h >= 7 && h < 13) ? "rgb(255,255,255)" : ((h >= 13 && h < 20) ? "rgb(0,210,255)" : "rgb(255,0,0)");
            } else {
                circEl.style.background = rgbCss;
            }
        }

        const catRgb = ["respiracion", "ciclo", "arcoiris"].includes(modoRgb)
            ? "efectos"
            : (["temp", "bateria", "hora"].includes(modoRgb) ? "sensores" : "fijo");

        sec.querySelectorAll(".ally-rgb-cat-btn").forEach(btn => {
            const act = btn.dataset.cat === catRgb;
            btn.style.background = act ? "#66c0f4" : "#0e141b";
            btn.style.color = act ? "#0e141b" : "#8b929a";
            btn.style.borderColor = act ? "#66c0f4" : "#2a475e";
        });

        sec.querySelector("#ally-rgb-sec-efectos").style.display = catRgb === "efectos" ? "flex" : "none";
        sec.querySelector("#ally-rgb-sec-sensores").style.display = catRgb === "sensores" ? "grid" : "none";

        sec.querySelectorAll(".ally-rgb-modo-btn").forEach(btn => {
            const act = btn.dataset.modo === modoRgb;
            btn.style.background = act ? "#2a475e" : "#0e141b";
            btn.style.borderColor = act ? "#66c0f4" : "#3d5a73";
            btn.style.color = act ? "#66c0f4" : "#fff";
        });

        const usaColor = ["fijo", "respiracion"].includes(modoRgb);
        sec.querySelector("#ally-rgb-colores-box").style.display = usaColor ? "block" : "none";
        const rgbStr = Array.isArray(estado.rgb) ? estado.rgb.join(",") : "";
        sec.querySelectorAll(".ally-rgb-swatch").forEach(btn => {
            const act = (btn.dataset.rgb || "") === rgbStr;
            btn.dataset.activo = act ? "1" : "0";
            btn.style.transform = act ? "scale(1.08)" : "scale(1)";
        });
        sec.querySelector("#ally-rgb-brillo-box").style.display = ["ciclo", "arcoiris"].includes(modoRgb) ? "none" : "block";

        const brilloVis = rgbOn ? Math.max(5, estado.rgb_brillo) : Math.max(5, estado.rgb_brillo_previo || 80);
        const brSl = sec.querySelector("#ally-rgb-brillo");
        const pctBr = ((brilloVis - 5) / 95) * 100;
        brSl.value = brilloVis;
        brSl.style.background = `linear-gradient(to right, #66c0f4 ${pctBr}%, #2a475e ${pctBr}%)`;
        sec.querySelector("#ally-rgb-brillo-val").textContent = `${brilloVis}%`;
        sec.querySelectorAll(".ally-brillo-tick").forEach((tk, idx) => {
            tk.style.background = ((idx + 1) * 5) <= brilloVis ? "#66c0f4" : "#4f6478";
        });

        const velAct = estado.rgb_vel || 2;
        const velSl = sec.querySelector("#ally-rgb-vel");
        const pctVel = ((velAct - 1) / 2) * 100;
        velSl.value = velAct;
        velSl.style.background = `linear-gradient(to right, #66c0f4 ${pctVel}%, #3b5b78 ${pctVel}%)`;
        velSl.style.setProperty("--vel-pct", `${pctVel}%`);
        sec.querySelector("#ally-rgb-vel-val").textContent = velAct === 1 ? t("slow") : (velAct === 3 ? t("fast") : t("medium"));



        const gameBar = sec.querySelector("#ally-game-bar");
        if (gameBar) {
            if (aplicandoPerfilJuego) {
                gameBar.classList.add("ally-game-bar-applying");
            } else {
                gameBar.classList.remove("ally-game-bar-applying");
            }
            const barActiva = hayJuego && !cerrandoJuegoActivo && !autoAcAplicando;
            gameBar.style.opacity = barActiva ? "1" : "0.45";
            gameBar.style.pointerEvents = barActiva ? "auto" : "none";
            gameBar.style.borderColor = "rgba(255,255,255,0.08)";

            const imgEl = sec.querySelector("#ally-game-icon");
            const fbEl = sec.querySelector("#ally-game-icon-fallback");
            if (imgEl && fbEl) {
                if (hayJuego && estado.juego_icono_b64) {
                    if (imgEl.src !== estado.juego_icono_b64) imgEl.src = estado.juego_icono_b64;
                    imgEl.style.display = "block";
                    imgEl.style.filter = perfilJuegoOn ? "none" : "grayscale(100%)";
                    imgEl.style.opacity = perfilJuegoOn ? "1" : "0.55";
                    fbEl.style.display = "none";
                } else {
                    imgEl.style.display = "none";
                    fbEl.style.display = "flex";
                    fbEl.style.filter = perfilJuegoOn ? "none" : "grayscale(100%)";
                    fbEl.style.opacity = perfilJuegoOn ? "1" : "0.5";
                }
            }

            const cfgLbl = sec.querySelector("#ally-game-cfg-lbl");
            if (cfgLbl) {
                cfgLbl.textContent = perfilJuegoOn ? (t("game_cfg") || "Juego") : (t("global_cfg") || "Global");
                cfgLbl.style.color = perfilJuegoOn ? "#66c0f4" : "#8b929a";
            }

            const panicBadge = sec.querySelector("#ally-panic-badge");
            if (panicBadge) panicBadge.style.display = hayJuego ? "flex" : "none";

            if (cerrandoJuegoActivo && !hayJuego && !cerrandoJuegoTimer) {
                cerrandoJuegoTimer = setTimeout(() => {
                cerrandoJuegoActivo = false;
                cerrandoJuegoTimer = null;
                actualizarUI();
                }, 1000);
            }

            const btnTog = sec.querySelector("#ally-btn-game-toggle");
            if (btnTog) {
                btnTog.style.pointerEvents = autoAcAplicando ? "none" : "auto";
                btnTog.style.opacity = autoAcAplicando ? "0.55" : "1";
                btnTog.style.background = perfilJuegoOn ? "#66c0f4" : "#3d5a73";
                btnTog.style.color = perfilJuegoOn ? "#0e141b" : "#dbeafe";
                if (cerrandoJuegoActivo) {
                    btnTog.style.pointerEvents = "none";
                    btnTog.innerHTML = `<span class="ally-spinner"></span>${t("closing")}`;
                } else if (aplicandoPerfilJuego) {
                    btnTog.style.pointerEvents = "none";
                    btnTog.innerHTML = `<span class="ally-spinner"></span>${t("applying") || "Aplicando..."}`;
                } else {
                    btnTog.textContent = perfilJuegoOn ? "ON" : "OFF";
                }
            }

            const btnDel = sec.querySelector("#ally-btn-game-del");
            if (btnDel) {
                const blqDel = aplicandoPerfilJuego || autoAcAplicando;
                btnDel.style.display = (hayJuego && estado.juego_tiene_perfil) ? "inline-block" : "none";
                btnDel.style.pointerEvents = blqDel ? "none" : "auto";
                btnDel.style.opacity = blqDel ? "0.45" : "1";
            }
        }
    }

    function __allyPintarRellenoSlider(sl) {
        if (!sl) return;
        const min = parseFloat(sl.min) || 0;
        const max = parseFloat(sl.max) || 100;
        const val = parseFloat(sl.value) || 0;
        const pct = max > min ? ((val - min) * 100) / (max - min) : 0;
        sl.style.background = `linear-gradient(to right, #66c0f4 0%, #66c0f4 ${pct}%, #2a475e ${pct}%, #2a475e 100%)`;
    }
    //-- GRAFICAS --
    window.__allyGraf60Vista = 0;
    window.__allyGraf60Data = null;
    window.__allyDynMinW = 0;
    window.__allyDynMaxW = 15;
    window.__allyDynInit = false;

    function __allySvgPastilla(info, W, H, evitarY) {
        if (!info) return { html: "", by: -1 };
        const bw = Math.max(28, info.texto.length * 6.2 + 8), bh = 14;
        let bx = (info.x + 5 + bw <= W - 2) ? (info.x + 5) : (info.x - 6 - bw);
        let by = Math.max(2, Math.min(H - bh - 2, info.y - bh / 2));

        if (evitarY !== undefined && evitarY >= 0 && Math.abs(by - evitarY) < (bh + 4)) {
            if (by <= evitarY) {
                by = Math.max(2, evitarY - bh - 4);
                if (Math.abs(by - evitarY) < (bh + 4)) by = Math.min(H - bh - 2, evitarY + bh + 4);
            } else {
                by = Math.min(H - bh - 2, evitarY + bh + 4);
                if (Math.abs(by - evitarY) < (bh + 4)) by = Math.max(2, evitarY - bh - 4);
            }
        }

        let hPastilla = `<rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh}" rx="3" fill="rgba(18,22,28,0.95)" stroke="${info.color}" stroke-width="1"/>`;
        hPastilla += `<text x="${(bx + 4).toFixed(1)}" y="${(by + 10.5).toFixed(1)}" fill="${info.color}" font-size="9.5" font-weight="700" font-family="sans-serif">${info.texto}</text>`;
        return { html: hPastilla, by: by };
    }

    function __allySvgCurva(svgId, arr, minV, maxV, color, fillRgba, etiqueta, punteada, arr2, minV2, maxV2, color2, etiqueta2) {
        const svg = document.getElementById(svgId);
        if (!svg) return;
        if (!arr || arr.length < 2) { svg.innerHTML = ""; return; }
        const W = 300, H = 64;
        const rango = (maxV - minV) > 0.1 ? (maxV - minV) : 1;
        const pts = [];
        let uX = 0, uY = 0;
        for (let i = 0; i < arr.length; i++) {
            const x = (i / 59.0) * (W - 8) + 4;
            const norm = Math.max(0, Math.min(1, (arr[i] - minV) / rango));
            const y = H - 7 - norm * (H - 16);
            pts.push(x.toFixed(1) + "," + y.toFixed(1));
            uX = x;
            uY = y;
        }

        let html = "";
        let info2 = null;

        if (arr2 && arr2.length >= 2) {
            const rMin2 = (minV2 !== undefined && minV2 !== null) ? minV2 : 0;
            const rMax2 = (maxV2 !== undefined && maxV2 !== null) ? maxV2 : 1;
            const r2 = (rMax2 - rMin2) > 0.1 ? (rMax2 - rMin2) : 1;
            const pts2 = [];
            let uX2 = 0, uY2 = 0;
            for (let i = 0; i < arr2.length; i++) {
                const x = (i / 59.0) * (W - 8) + 4;
                const norm = Math.max(0, Math.min(1, (arr2[i] - rMin2) / r2));
                const y = H - 7 - norm * (H - 16);
                pts2.push(x.toFixed(1) + "," + y.toFixed(1));
                uX2 = x;
                uY2 = y;
            }
            html += `<polyline points="${pts2.join(" ")}" fill="none" stroke="${color2}" stroke-width="1.8" stroke-dasharray="4,3"/>`;
            html += `<circle cx="${uX2.toFixed(1)}" cy="${uY2.toFixed(1)}" r="2.7" fill="${color2}" stroke="#111116" stroke-width="1.2"/>`;
            if (etiqueta2) {
                info2 = { x: uX2, y: uY2, texto: etiqueta2, color: color2 };
            }
        }

        if (fillRgba) {
            html += `<polygon points="4,${H} ${pts.join(" ")} ${uX.toFixed(1)},${H}" fill="${fillRgba}"/>`;
        }
        html += `<polyline points="${pts.join(" ")}" fill="none" stroke="${color}" stroke-width="1.8" ${punteada ? 'stroke-dasharray="4,3"' : ''}/>`;
        html += `<circle cx="${uX.toFixed(1)}" cy="${uY.toFixed(1)}" r="2.7" fill="${color}" stroke="#111116" stroke-width="1.2"/>`;

        const info1 = etiqueta ? { x: uX, y: uY, texto: etiqueta, color: color } : null;

        if (info1 && info2) {
            if (info2.y <= info1.y) {
                const p2 = __allySvgPastilla(info2, W, H, -1);
                const p1 = __allySvgPastilla(info1, W, H, p2.by);
                html += p2.html + p1.html;
            } else {
                const p1 = __allySvgPastilla(info1, W, H, -1);
                const p2 = __allySvgPastilla(info2, W, H, p1.by);
                html += p1.html + p2.html;
            }
        } else if (info2) {
            html += __allySvgPastilla(info2, W, H, -1).html;
        } else if (info1) {
            html += __allySvgPastilla(info1, W, H, -1).html;
        }

        svg.innerHTML = html;
    }


    function __allyStatsArr(arr) {
        if (!arr || !arr.length) return { min: 0, max: 0, act: 0 };
        let mn = arr[0], mx = arr[0];
        for (let i = 1; i < arr.length; i++) { if (arr[i] < mn) mn = arr[i]; if (arr[i] > mx) mx = arr[i]; }
        return { min: mn, max: mx, act: arr[arr.length - 1] };
    }

    window.__allyRenderGraficas60s = function(d) {
        if (d) window.__allyGraf60Data = d;
        const h = window.__allyGraf60Data;
        if (!h) return;
        const v = parseInt(window.__allyGraf60Vista || 0, 10) || 0;
        const l1 = document.getElementById("ally-g60-lbl1"), m1 = document.getElementById("ally-g60-mm1");
        const l2 = document.getElementById("ally-g60-lbl2"), m2 = document.getElementById("ally-g60-mm2");
        if (!l1 || !l2) return;
        const tMin = t("graph_min") || "Mín", tMax = t("graph_max") || "Máx";
        if (v === 0) {
            try {
            const s1 = __allyStatsArr(h.temp), s2 = __allyStatsArr(h.watts), sb = __allyStatsArr(h.bat_watts);
            l1.style.color = "#fb7185";
            l1.textContent = (t("graph_temp_apu") || "Temp APU") + ": " + s1.act + "°C";
            m1.textContent = tMin + " " + s1.min + "° · " + tMax + " " + s1.max + "°";
            __allySvgCurva("ally-g60-svg1", h.temp, 30, 95, "#fb7185", "rgba(251,113,133,0.18)", s1.act + "°", false);

            l2.style.color = "#22c55e";
            const cargando = Boolean(typeof estado !== "undefined" && estado && estado.ac_conectado);
            const colorBat = cargando ? "#38bdf8" : "#facc15";
            const signoBat = cargando ? "+" : "-";
            const fSizeBat = cargando ? "8.5px" : "9px";
            const batHtml = (sb.act > 0)
                ? `<span style="color:#64748b;"> | </span><span style="color:${colorBat}; font-size:${fSizeBat};">${t("graph_bat_short") || "Bat"}: ${signoBat}${sb.act} W</span>`
                : "";
            l2.innerHTML = (t("graph_power_apu") || "Consumo APU") + `: ${s2.act} W${batHtml}`;
            m2.textContent = tMin + " " + s2.min + "W · " + tMax + " " + s2.max + "W";

            const datos = [];
            if (h.watts) {
                for (let i = 0; i < h.watts.length; i++) {
                if (h.watts[i] > 0) datos.push(h.watts[i]);
                }
            }
            if (!cargando && h.bat_watts) {
                for (let j = 0; j < h.bat_watts.length; j++) {
                if (h.bat_watts[j] > 0) datos.push(h.bat_watts[j]);
                }
            }

            let minW = 0, maxW = 15;
            if (datos.length > 0) {
                datos.sort(function(a, b) { return a - b; });
                const p5 = datos[Math.floor(datos.length * 0.05)];
                const p95 = datos[Math.floor(datos.length * 0.95)];
                const rango = Math.max(p95 - p5, 6.0);
                const centro = (p95 + p5) / 2.0;
                const objMin = Math.max(0, centro - (rango * 0.575));
                const objMax = objMin + (rango * 1.15);

                if (!window.__allyDynInit) {
                window.__allyDynMinW = objMin;
                window.__allyDynMaxW = objMax;
                window.__allyDynInit = true;
                } else {
                const velMax = (objMax > window.__allyDynMaxW) ? 0.35 : 0.08;
                const velMin = (objMin < window.__allyDynMinW) ? 0.35 : 0.08;
                window.__allyDynMaxW += (objMax - window.__allyDynMaxW) * velMax;
                window.__allyDynMinW += (objMin - window.__allyDynMinW) * velMin;
                }
                minW = window.__allyDynMinW;
                maxW = window.__allyDynMaxW;
            }

            const arrBat = (sb.act > 0 || !cargando) ? h.bat_watts : null;
            const etiqBat = (arrBat && sb.act > 0) ? (signoBat + sb.act + "W") : "";
            __allySvgCurva("ally-g60-svg2", h.watts, minW, maxW, "#22c55e", "rgba(34,197,94,0.18)", s2.act + "W", false, arrBat, minW, maxW, colorBat, etiqBat);
            } catch (err) {
                l2.style.color = "#ef4444";
                l2.textContent = "ERR: " + (err && err.message ? err.message : err);
            }
        } else if (v === 1) {
            const s1 = __allyStatsArr(h.gpu_uso), s2 = __allyStatsArr(h.cpu_uso);
            l1.style.color = "#a855f7";
            l1.textContent = (t("graph_usage_gpu") || "Uso GPU") + ": " + s1.act + "%";
            m1.textContent = tMin + " " + s1.min + "% · " + tMax + " " + s1.max + "%";
            __allySvgCurva("ally-g60-svg1", h.gpu_uso, 0, 100, "#a855f7", "rgba(168,85,247,0.18)", s1.act + "%", false);

            l2.style.color = "#38bdf8";
            l2.textContent = (t("graph_usage_cpu") || "Uso CPU") + ": " + s2.act + "%";
            m2.textContent = tMin + " " + s2.min + "% · " + tMax + " " + s2.max + "%";
            __allySvgCurva("ally-g60-svg2", h.cpu_uso, 0, 100, "#38bdf8", "rgba(56,189,248,0.18)", s2.act + "%", false);
        } else {
            const s1 = __allyStatsArr(h.ram_gb), s2 = __allyStatsArr(h.vram_gb);
            const rTot = h.ram_total_gb || 16.0, vTot = h.vram_total_gb || 4.0;
            l1.style.color = "#38bdf8";
            l1.textContent = "RAM: " + s1.act + " / " + rTot + " GB";
            m1.textContent = tMin + " " + s1.min + " · " + tMax + " " + s1.max + " GB";
            __allySvgCurva("ally-g60-svg1", h.ram_gb, 0, rTot, "#38bdf8", "rgba(56,189,248,0.18)", s1.act + "G", false);

            l2.style.color = "#facc15";
            l2.textContent = "VRAM: " + s2.act + " / " + vTot + " GB";
            m2.textContent = tMin + " " + s2.min + " · " + tMax + " " + s2.max + " GB";
            __allySvgCurva("ally-g60-svg2", h.vram_gb, 0, vTot, "#facc15", "rgba(250,204,21,0.18)", s2.act + "G", false);
        }
    };

    window.__allySetGraf60Vista = function(idx) {
        window.__allyGraf60Vista = idx;
        document.querySelectorAll("#ally-graf60-popover .ally-g60-tab").forEach((b, i) => {
            const act = (i === idx);
            b.style.borderColor = act ? "#38bdf8" : "transparent";
            b.style.background = act ? "rgba(56,189,248,0.22)" : "rgba(255,255,255,0.06)";
            b.style.color = act ? "#38bdf8" : "#cbd5e1";
        });
        window.__allyRenderGraficas60s();
    };

       window.__allyAbrirGraf60 = function() {
        const pop = document.getElementById("ally-graf60-popover");
        const card = document.getElementById("ally-tel-card");
        if (!pop || !card) return;
        pop.style.display = "block";
        __allySubcardActiva = card;
        if (window.__allyWsLocal && window.__allyWsLocal.readyState === 1) {
            window.__allyWsLocal.send(JSON.stringify({ cmd: "graficas_qam", abierto: true }));
        }
        card.classList.remove("ally-gp-focus");
        const tabs = Array.from(pop.querySelectorAll(".ally-g60-tab"));
        const vIdx = parseInt(window.__allyGraf60Vista || 0, 10) || 0;
        if (tabs[vIdx]) __allyEnfocarElemento(tabs[vIdx]);
    };

    window.__allyCerrarGraf60 = function(devolverFoco) {
        const pop = document.getElementById("ally-graf60-popover");
        if (!pop || pop.style.display === "none") return;
        pop.style.display = "none";
        if (__allySubcardActiva && __allySubcardActiva.id === "ally-tel-card") __allySubcardActiva = null;
        if (window.__allyWsLocal && window.__allyWsLocal.readyState === 1) {
            window.__allyWsLocal.send(JSON.stringify({ cmd: "graficas_qam", abierto: false }));
        }
        if (devolverFoco) {
            const card = document.getElementById("ally-tel-card");
            if (card) __allyEnfocarElemento(card);
        }
    };


    if (!window.__allyGraf60ClickInstalled) {
        window.__allyGraf60ClickInstalled = true;
        document.addEventListener("click", (ev) => {
            const pop = document.getElementById("ally-graf60-popover");
            const card = document.getElementById("ally-tel-card");
            if (!pop || !card) return;
            if (ev.target.closest("#ally-tel-card")) {
                if (pop.style.display === "none") window.__allyAbrirGraf60();
                else window.__allyCerrarGraf60(true);
                return;
            }
            const tabBtn = ev.target.closest("#ally-graf60-popover .ally-g60-tab");
            if (tabBtn) {
                window.__allySetGraf60Vista(parseInt(tabBtn.dataset.gvista || "0", 10) || 0);
                return;
            }
            if (ev.target.closest("#ally-g60-close")) {
                window.__allyCerrarGraf60(true);
                return;
            }
            if (pop.style.display !== "none" && !ev.target.closest("#ally-graf60-popover")) {
                window.__allyCerrarGraf60(false);
            }
        }, true);
    }

     /////////////////////////////////////////////////////////////
    //--- MOTOR DE NAVEGACION CON MANDO (ESTILO STEAM NATIVO) ---
    //////////////////////////////////////////////////////////////

    window.__allyNavActivo = false;
    window.__allyResetFocoGlobal = function() {
        if (hwHayReparacionEnCurso()) return;
        if (typeof __allyDetenerHold === "function") __allyDetenerHold();
        __allySubcardActiva = null;
        hwMenuAbierto = false;
        hwSubSeleccionado = "";
        window.__allyNavActivo = false;
        window.__allyEstabaEnUltimoSteam = false;
        window.__allyEditandoGrafica = false;
        ["ally-perfil-menu", "ally-fan-modo-menu", "ally-curva-vista-menu", "ally-sleep-popover", "ally-dl-accion-menu", "ally-hw-popover", "ally-graf60-popover"].forEach(id => {
            const m = document.getElementById(id);
            if (m) m.style.display = "none";
        });
        if (window.__allyWsLocal && window.__allyWsLocal.readyState === 1) {
            window.__allyWsLocal.send(JSON.stringify({ cmd: "graficas_qam", abierto: false }));
        }
        const sec = document.getElementById("ally-center-qam-section");
        if (sec) sec.classList.remove("ally-gp-active");
        if (typeof __allyLimpiarFoco === "function") __allyLimpiarFoco();
    };

    let __allySubcardActiva = null;
    let __allyHoldTimer = null;
    let __allyHoldInterval = null;
    function __allyDetenerHold() {
        if (__allyHoldTimer) { clearTimeout(__allyHoldTimer); __allyHoldTimer = null; }
        if (__allyHoldInterval) { clearInterval(__allyHoldInterval); __allyHoldInterval = null; }
    }
    let __allyElFoco = null;
    let __allyLastTs = 0, __allyLastAcc = "";
    function __allyEsEditable(el) {
        if (!el || !el.isConnected) return false;
        if (el.disabled) return false;
        const st = window.getComputedStyle(el);
        if (st.display === "none" || st.visibility === "hidden" || st.pointerEvents === "none" || parseFloat(st.opacity) < 0.45) return false;
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
    }


    function __allyObtenerPaneActivo() {
        const sec = document.getElementById("ally-center-qam-section");
        if (!sec) return null;
        for (const id of ["ally-pane-tdp", "ally-pane-fan", "ally-pane-rgb"]) {
            const p = sec.querySelector(`#${id}`);
            if (p && __allyEsEditable(p)) return p;
        }
        return null;
    }

    function __allyObtenerItemsNivel(subcard) {
        const sec = document.getElementById("ally-center-qam-section");
        const cont = __allyObtenerPaneActivo();
        if (!sec || !cont) return [];

        const mP = document.getElementById("ally-perfil-menu");
        if (mP && __allyEsEditable(mP)) return Array.from(mP.querySelectorAll(".ally-perfil-opt")).filter(__allyEsEditable);
        const mSleep = document.getElementById("ally-sleep-popover");
        if (mSleep && __allyEsEditable(mSleep)) return Array.from(mSleep.querySelectorAll("button")).filter(__allyEsEditable);
        const mHw = document.getElementById("ally-hw-popover");
        if (mHw && __allyEsEditable(mHw)) {
            const activos = Array.from(mHw.querySelectorAll(".ally-hw-sub-btn")).filter(b => {
                const st = estadoSubHw(b.dataset.sub);
                return (st === "alerta" || st === "reparando") && __allyEsEditable(b);
            });
            if (activos.length > 0) return activos;
        }
        const mF = document.getElementById("ally-fan-modo-menu");
        if (mF && __allyEsEditable(mF)) return Array.from(mF.querySelectorAll(".ally-fan-modo-opt")).filter(__allyEsEditable);
        const mV = document.getElementById("ally-curva-vista-menu");
        if (mV && __allyEsEditable(mV)) return Array.from(mV.querySelectorAll(".ally-curva-vista-opt")).filter(__allyEsEditable);
        const sel = "[data-subcard='1'], #ally-perfil-badge, #ally-row-fan-modo, #ally-row-manual, #ally-row-tdp-boost, #ally-row-vincular, #ally-row-rgb-activo, #ally-row-vib-activo, #ally-row-gpu-manual, .ally-rgb-swatch, button, input[type='range']";
        if (subcard && __allyEsEditable(subcard)) {
            return Array.from(subcard.querySelectorAll("button, [role='button'], #ally-wrap-game-toggle, #ally-game-icon-wrap, #ally-row-smt, #ally-row-boost, #ally-row-tactil, #ally-row-descarga, #ally-row-bat80, #ally-row-viaje, #ally-row-dl-susp, input[type='range'], #ally-row-curva-vista")).filter(__allyEsEditable);
        }


        const items = [];
        if (subcard && subcard.id === "ally-tel-card") {
            const gPop = document.getElementById("ally-graf60-popover");
            if (gPop && gPop.style.display !== "none") {
                return Array.from(gPop.querySelectorAll(".ally-g60-tab, #ally-g60-close")).filter(__allyEsEditable);
            }
        }
        const grpQuick = document.getElementById("ally-grp-quick");
        const btnSync = document.getElementById("ally-btn-sync-modos");
        if (grpQuick && __allyEsEditable(grpQuick)) items.push(grpQuick);
        if (btnSync && __allyEsEditable(btnSync)) items.push(btnSync);
        const btnAutoAc = document.getElementById("ally-tel-ac");
        if (btnAutoAc && __allyEsEditable(btnAutoAc)) items.push(btnAutoAc);
        const btnHwAlerta = document.getElementById("ally-btn-hw-alerta");
        if (btnHwAlerta && __allyEsEditable(btnHwAlerta)) items.push(btnHwAlerta);
        const gameBar = document.getElementById("ally-game-bar");
        if (gameBar && __allyEsEditable(gameBar)) items.push(gameBar);

        cont.querySelectorAll(sel).forEach(el => {
            if (!__allyEsEditable(el)) return;
            if (el.dataset && el.dataset.subcard === "1") {
                if (el.id === "ally-curva-grafica-box" || el.id === "ally-grid-power" || Array.from(el.querySelectorAll("button, input[type='range'], #ally-row-curva-vista")).some(__allyEsEditable)) items.push(el);
                return;
            }
            const pSub = el.closest("[data-subcard='1']");
            if (pSub && __allyEsEditable(pSub)) return;
            items.push(el);
        });
        return items;
    }

    function __allyLimpiarFoco() {
        if (__allyElFoco) {
            __allyElFoco.classList.remove("ally-gp-focus");
            if (__allyElFoco.id === "ally-btn-game-del") {
                __allyElFoco.style.setProperty("background", "rgba(231, 76, 60, 0.35)", "important");
                __allyElFoco.style.removeProperty("outline");
                __allyElFoco.style.removeProperty("box-shadow");
            }
            if (__allyElFoco.id === "ally-btn-hw-alerta") {
                __allyElFoco.style.setProperty("background", hwTieneErrorCritico() ? "#ef4444" : "#facc15", "important");
                __allyElFoco.style.setProperty("border-color", "#ffffff", "important");
                __allyElFoco.style.removeProperty("box-shadow");
            }
            if (__allyElFoco.classList && __allyElFoco.classList.contains("ally-hw-sub-btn")) {
                __allyElFoco.style.removeProperty("box-shadow");
                __allyElFoco.style.setProperty("background", "#382f14", "important");
                __allyElFoco.style.setProperty("border-color", "#facc15", "important");
            }
            __allyElFoco = null;
        }
    }

    function __allyResetEstadoPestana() {
        __allySubcardActiva = null;

        // Limpia el borde azul residual de cualquier subtarjeta en la que estuvieras dentro
        const sec = document.getElementById("ally-center-qam-section");
        if (sec) {
            sec.querySelectorAll("[data-subcard='1']").forEach(sub => {
                sub.style.outline = "";
                sub.style.boxShadow = "";
            });
        }

        if (window.__allyEditandoGrafica) {
            window.__allyEditandoGrafica = false;
            const gBox = document.getElementById("ally-curva-grafica-box");
            if (gBox) gBox.style.outline = "";
            if (window.__allyDibujarGraficaCurva) window.__allyDibujarGraficaCurva();
        }
        ["ally-perfil-menu", "ally-fan-modo-menu", "ally-curva-vista-menu", "ally-sleep-popover", "ally-dl-accion-menu"].forEach(id => {
            const m = document.getElementById(id);
            if (m) m.style.display = "none";
        });
        const cView = document.getElementById("ally-panic-confirm-view");
        const nView = document.getElementById("ally-game-normal-view");
        if (cView && cView.style.display !== "none") {
            cView.style.display = "none";
            if (nView) nView.style.display = "flex";
        }

    }

    function __allyEnfocarElemento(el) {
        __allyLimpiarFoco();
        if (!el || !__allyEsEditable(el)) return;
        __allyElFoco = el;
        el.classList.add("ally-gp-focus");
        if (el.id === "ally-btn-game-del") {
            el.style.setProperty("background", "#e74c3c", "important");
            el.style.setProperty("color", "#ffffff", "important");
            el.style.setProperty("outline", "2px solid #ffffff", "important");
            el.style.setProperty("box-shadow", "0 0 10px rgba(231, 76, 60, 0.85)", "important");
        }
        if (el.id === "ally-btn-hw-alerta") {
            el.style.setProperty("background", hwTieneErrorCritico() ? "#ef4444" : "#facc15", "important");
            el.style.setProperty("border-color", "#66c0f4", "important");
            el.style.setProperty("box-shadow", "0 0 0 2.5px #66c0f4, 0 0 10px rgba(102, 192, 244, 0.85)", "important");
        }
        if (el.classList && el.classList.contains("ally-hw-sub-btn")) {
            el.style.setProperty("background", "#5e4c14", "important");
            el.style.setProperty("border-color", "#66c0f4", "important");
            el.style.setProperty("box-shadow", "0 0 0 2px #66c0f4, 0 0 8px rgba(102, 192, 244, 0.85)", "important");
        }
        try { el.scrollIntoView({ behavior: "instant", block: "nearest" }); } catch (e) {}
    }

    function __allyEnfocarPrimeroDePestana() {
        __allyResetEstadoPestana();
        const items = __allyObtenerItemsNivel(null);
        const btnSync = document.getElementById("ally-btn-sync-modos");
        const grpQuick = document.getElementById("ally-grp-quick");
        const telCard = document.getElementById("ally-tel-card");
        const gameBar = document.getElementById("ally-game-bar");
        const btnAutoAc = document.getElementById("ally-tel-ac");
        const prim = items.find(el => el !== btnSync && el !== btnAutoAc && el !== grpQuick && el !== gameBar) || items.at(0);

        if (prim) __allyEnfocarElemento(prim); else __allyLimpiarFoco();
    }




    function __allyInstalarTopeScroll(sec) {
    const sc = __allyObtenerScroller(sec);
    if (!sc || sc.__allyTopeInstalado) return;
    sc.__allyTopeInstalado = true;

    const proto = Object.getPrototypeOf(sc);
    const desc = Object.getOwnPropertyDescriptor(proto, "scrollTop") ||
                 Object.getOwnPropertyDescriptor(Element.prototype, "scrollTop");

    if (!desc || !desc.set || !desc.get) return;

    Object.defineProperty(sc, "scrollTop", {
        configurable: true,
        get() {
            return desc.get.call(this);
        },
        set(val) {
            // Si ya estamos dentro de Ally Control, dejamos pasar cualquier scroll libremente
            if (window.__allyNavActivo) {
                desc.set.call(this, val);
                return;
            }

            const s = document.getElementById("ally-center-qam-section");
            if (!s || !__allyEsEditable(s)) {
                desc.set.call(this, val);
                return;
            }

            // Calculamos el scrollTop máximo permitido antes de que tu widget suba demasiado
            const currentTop = desc.get.call(this);
            const rSc = this.getBoundingClientRect();
            const rSec = s.getBoundingClientRect();
            const maxScrollPermitido = Math.max(0, currentTop + (rSec.top - (rSc.top + 140)));

            // Clava el valor ANTES de que Chromium dibuje el frame (cero efecto resorte)
            desc.set.call(this, Math.min(val, maxScrollPermitido));
        }
    });
}



    function __allyObtenerScroller(el) {
        let p = el ? el.parentElement : null;
        while (p && p !== document.body) {
            const st = window.getComputedStyle(p);
            if ((st.overflowY === "auto" || st.overflowY === "scroll") && p.scrollHeight > p.clientHeight + 10) return p;
            p = p.parentElement;
        }
        return null;
    }

    window.__allyManejarMando = function(accion) {
        const now = Date.now();
        if (accion === __allyLastAcc && (now - __allyLastTs) < 45) return;
        __allyLastTs = now; __allyLastAcc = accion;

        const sec = document.getElementById("ally-center-qam-section");
        if (!sec || !__allyEsEditable(sec) || estado.socket_ok === false) {
            window.__allyNavActivo = false; if (sec) sec.classList.remove("ally-gp-active"); __allySubcardActiva = null; window.__allyEstabaEnUltimoSteam = false; __allyLimpiarFoco(); return;
        }

        const g60Modal = document.getElementById("ally-graf60-popover");
        if (g60Modal && g60Modal.style.display !== "none") {
            if (accion === "LB" || accion === "RB") {
                const vAct = parseInt(window.__allyGraf60Vista || 0, 10) || 0;
                const vSig = accion === "RB" ? (vAct + 1) % 3 : (vAct - 1 + 3) % 3;
                if (typeof window.__allySetGraf60Vista === "function") window.__allySetGraf60Vista(vSig);
                const tabsG = Array.from(g60Modal.querySelectorAll(".ally-g60-tab"));
                if (tabsG[vSig]) __allyEnfocarElemento(tabsG[vSig]);
                reproducirSfx("nav");
            } else if (accion === "B") {
                if (typeof window.__allyCerrarGraf60 === "function") window.__allyCerrarGraf60(true);
                reproducirSfx("back");
            }
            return;
        }
        if (!window.__allyNavActivo) {
            if (estado.socket_ok === false) return;
            if (accion !== "DOWN") {
                if (accion === "UP" || accion === "B" || accion === "LB" || accion === "RB") {
                    window.__allyEstabaEnUltimoSteam = false;
                }
                return;
            }
            const rect = sec.getBoundingClientRect();
            if (rect.width <= 50 || rect.top >= window.innerHeight || rect.bottom <= 40) return;
            const padre = sec.parentElement;
            if (!padre) return;
            const nativos = Array.from(padre.querySelectorAll("[tabindex], button, input, [role='switch'], [role='slider'], [role='button']"))
                .filter(el => !sec.contains(el) && __allyEsEditable(el) && (el.compareDocumentPosition(sec) & Node.DOCUMENT_POSITION_FOLLOWING));
            if (!nativos.length) return;
            const ultimoSteam = nativos.at(-1);
            const activo = document.activeElement;
            const enUltimoAhora = activo && (activo === ultimoSteam || ultimoSteam.contains(activo) || (activo.contains && activo.contains(ultimoSteam)));
            if (enUltimoAhora && window.__allyEstabaEnUltimoSteam) {
                window.__allyEstabaEnUltimoSteam = false;
                window.__allyNavActivo = true;
                sec.classList.add("ally-gp-active");
                __allyEnfocarPrimeroDePestana();
                reproducirSfx("nav");
            } else {
                window.__allyEstabaEnUltimoSteam = !!enUltimoAhora;
            }
            return;
        }


        if (accion === "LB" || accion === "RB") {
            const g60Open = document.getElementById("ally-graf60-popover");
            if (g60Open && g60Open.style.display !== "none") {
                const vAct = parseInt(window.__allyGraf60Vista || 0, 10) || 0;
                const vSig = accion === "RB" ? (vAct + 1) % 3 : (vAct - 1 + 3) % 3;
                if (typeof window.__allySetGraf60Vista === "function") window.__allySetGraf60Vista(vSig);
                const tabsG = Array.from(g60Open.querySelectorAll(".ally-g60-tab"));
                if (tabsG[vSig]) __allyEnfocarElemento(tabsG[vSig]);
                reproducirSfx("nav");
                return;
            }
            const tabs = Array.from(sec.querySelectorAll(".ally-subtab")).filter(__allyEsEditable);
            if (tabs.length >= 2) {
                __allySubcardActiva = null;
                window.__allyEditandoGrafica = false;
                __allyLimpiarFoco();

                let i = tabs.findIndex(b => b.dataset.tab === tabActiva);
                if (i < 0) i = 0;
                i = (accion === "RB") ? (i + 1) % tabs.length : (i - 1 + tabs.length) % tabs.length;
                tabs.at(i).click();
                reproducirSfx("tab");
                setTimeout(__allyEnfocarPrimeroDePestana, 30);
            }
            return;
        }
        let items = __allyObtenerItemsNivel(__allySubcardActiva);
        if (!items.length && __allySubcardActiva) { __allySubcardActiva = null; items = __allyObtenerItemsNivel(null); }
        if (!items.length) return;
        const mHwNav = document.getElementById("ally-hw-popover");
        if (mHwNav && __allyEsEditable(mHwNav) && (accion === "LEFT" || accion === "RIGHT")) {
            const idxHw = (__allyElFoco && items.includes(__allyElFoco)) ? items.indexOf(__allyElFoco) : 0;
            const sigHw = (idxHw + (accion === "RIGHT" ? 1 : -1) + items.length) % items.length;
            __allyEnfocarElemento(items[sigHw]);
            reproducirSfx("nav");
            return;
        }
        const mSleepNav = document.getElementById("ally-sleep-popover");
        if (mSleepNav && __allyEsEditable(mSleepNav) && (accion === "LEFT" || accion === "RIGHT")) {
            const idxM = (__allyElFoco && items.includes(__allyElFoco)) ? items.indexOf(__allyElFoco) : 0;
            const sigM = (idxM + (accion === "RIGHT" ? 1 : -1) + items.length) % items.length;
            __allyEnfocarElemento(items[sigM]);
            reproducirSfx("nav");
            return;
        }
        let idx = (__allyElFoco && items.includes(__allyElFoco)) ? items.indexOf(__allyElFoco) : -1;
        let act = (__allyElFoco && __allyElFoco.id === "ally-tel-card") ? __allyElFoco : null;
        if (!act) {
            if (idx < 0) {
                const bs = document.getElementById("ally-btn-sync-modos");
                const bsfx = document.getElementById("ally-btn-sfx-mute");
                const fb = (__allySubcardActivo && __allySubcardActivo.id === "ally-game-bar") ? (document.getElementById("ally-wrap-game-toggle") || items.at(0)) : (items.find(e => e !== bs && e !== bsfx) || items.at(0));
                idx = items.indexOf(fb);
                __allyEnfocarElemento(fb);
            }
            act = items.at(idx);
        }

        if (accion === "B") {
            const cView = document.getElementById("ally-panic-confirm-view");
            const nView = document.getElementById("ally-game-normal-view");
            if (cView && cView.style.display !== "none") {
                cView.style.display = "none";
                if (nView) nView.style.display = "flex";
            }
            const mSleep = document.getElementById("ally-sleep-popover");
            if (mSleep && __allyEsEditable(mSleep)) {
                const stepAct = document.getElementById("ally-sleep-step-act");
                const stepMins = document.getElementById("ally-sleep-step-mins");
                if (stepAct && __allyEsEditable(stepAct)) {
                    stepAct.style.display = "none";
                    if (stepMins) {
                        stepMins.style.display = "flex";
                        const minSel = window._allySleepMinSel || 30;
                        const optPrev = stepMins.querySelector(`.ally-sleep-opt[data-min="${minSel}"]`)
                            || stepMins.querySelector(".ally-sleep-opt");
                        if (optPrev) __allyEnfocarElemento(optPrev);
                    }
                    reproducirSfx("back");
                    return;
                }
                mSleep.style.display = "none";
                const bSleep = document.getElementById("ally-btn-sleep");
                if (bSleep) __allyEnfocarElemento(bSleep);
                reproducirSfx("back");
                return;
            }
            const mHw = document.getElementById("ally-hw-popover");
            if (mHw && __allyEsEditable(mHw)) {
                hwMenuAbierto = false;
                hwSubSeleccionado = "";
                actualizarUI();
                const bHw = document.getElementById("ally-btn-hw-alerta");
                if (bHw && __allyEsEditable(bHw)) {
                    __allyEnfocarElemento(bHw);
                } else {
                    __allyEnfocarPrimeroDePestana();
                }
                reproducirSfx("back");
                return;
            }
            __allyDetenerHold();
            const mP = document.getElementById("ally-perfil-menu");
            if (mP && __allyEsEditable(mP)) { mP.style.display = "none"; const t = document.getElementById("ally-perfil-badge"); if (__allyEsEditable(t)) __allyEnfocarElemento(t); return; }
            const mF = document.getElementById("ally-fan-modo-menu");
            if (mF && __allyEsEditable(mF)) { mF.style.display = "none"; const t = document.getElementById("ally-row-fan-modo"); if (__allyEsEditable(t)) __allyEnfocarElemento(t); return; }
            const mV = document.getElementById("ally-curva-vista-menu");
            if (mV && __allyEsEditable(mV)) { mV.style.display = "none"; const t = document.getElementById("ally-row-curva-vista"); if (__allyEsEditable(t)) __allyEnfocarElemento(t); return; }
            const mDl = document.getElementById("ally-dl-accion-menu");
            if (mDl && __allyEsEditable(mDl)) { mDl.style.display = "none"; const t = document.getElementById("ally-row-dl-susp"); if (__allyEsEditable(t)) __allyEnfocarElemento(t); reproducirSfx("back"); return; }
            if (window.__allyEditandoGrafica) {
                window.__allyEditandoGrafica = false;
                const gBox = document.getElementById("ally-curva-grafica-box");
                if (gBox) gBox.style.outline = "";
                if (window.__allyDibujarGraficaCurva) window.__allyDibujarGraficaCurva();
                reproducirSfx("back");
                return;
            }
            const g60P = document.getElementById("ally-graf60-popover");
            if (g60P && g60P.style.display !== "none") {
                if (typeof window.__allyCerrarGraf60 === "function") window.__allyCerrarGraf60(true);
                reproducirSfx("back");
                return;
            }
            if (__allySubcardActiva) {
                const prev = __allySubcardActiva;
                __allySubcardActiva = null;
                __allyEnfocarElemento(prev);
                reproducirSfx("back");
                return;
            }

            window.__allyNavActivo = false;
            sec.classList.remove("ally-gp-active");
            __allyLimpiarFoco();
            const sc = __allyObtenerScroller(sec);
            const raiz = sc || document;
            const nativos = Array.from(raiz.querySelectorAll("[tabindex], button, input")).filter(el => !sec.contains(el) && __allyEsEditable(el));
            if (nativos.length) {
                const destino = nativos.at(-1);
                destino.focus({ preventScroll: true });
                destino.scrollIntoView({ block: "nearest", behavior: "smooth" });
                window.__allyEstabaEnUltimoSteam = true;
            } else {
                window.__allyEstabaEnUltimoSteam = false;
            }
            reproducirSfx("back");
            return;
        }

        if (accion === "A") {
            if (act && act.tagName === "INPUT" && act.type === "range") {
                return;
            }
            if (act && act.id === "ally-tel-card") {
                if (typeof window.__allyAbrirGraf60 === "function") window.__allyAbrirGraf60();
                reproducirSfx("ok");
                return;
            }
            if (act && act.dataset && act.dataset.subcard === "1") {
                if (act.id === "ally-curva-grafica-box") {
                    window.__allyEditandoGrafica = true;
                    act.style.outline = "2px solid #66c0f4";
                    if (window.__allyDibujarGraficaCurva) window.__allyDibujarGraficaCurva();
                    reproducirSfx("ok");
                    return;
                }
                __allySubcardActiva = act;

                const h = __allyObtenerItemsNivel(act);
                if (h.length) {
                        const activo = (act.id === "ally-game-bar") ? document.getElementById("ally-wrap-game-toggle"): h.find(el => {
                            if (el.dataset && el.dataset.activo === "1") return true;
                            const bg = (el.style.backgroundColor || el.style.background || "").toLowerCase();
                            const bd = (el.style.borderColor || el.style.border || "").toLowerCase();
                            return bg.includes("102, 192, 244") || bg.includes("#66c0f4") || bg.includes("42, 71, 94") || bg.includes("#2a475e")|| bd.includes("102, 192, 244") || bd.includes("#66c0f4");
                    });
                    __allyEnfocarElemento(activo || h.at(0));
                }
                reproducirSfx("ok");
                return;
            }

            if (act && act.id === "ally-row-dl-susp") {
                const orden = ["none", "suspend", "poweroff"];
                const actAcc = estado.descarga_accion_fin || "suspend";
                const sig = orden[(orden.indexOf(actAcc) + 1) % orden.length];
                estado.descarga_accion_fin = sig;
                window.__allyDlAccionLock = Date.now() + 3000;
                window.__allyDlAccionValor = sig;
                actualizarUI();
                enviarComando({ cmd: "modo_descarga", val: "accion", accion: sig });
                reproducirSfx("ok");
                return;
            }

            if (act && act.tagName !== "INPUT") {
                const subA = __allySubcardActiva;
                reproducirSfx("ok");
                act.click();
                setTimeout(() => {
                    const mP = document.getElementById("ally-perfil-menu");
                    if (mP && __allyEsEditable(mP)) {
                        const actual = mP.querySelector(`.ally-perfil-opt[data-val="${estado.perfil}"]`) || mP.querySelector(".ally-perfil-opt");
                        if (actual) { __allyEnfocarElemento(actual); return; }
                    }
                    const mF = document.getElementById("ally-fan-modo-menu");
                    if (mF && __allyEsEditable(mF)) {
                        const actual = mF.querySelector(`.ally-fan-modo-opt[data-modo="${estado.modo_fan || "auto"}"]`) || mF.querySelector(".ally-fan-modo-opt");
                        if (actual) { __allyEnfocarElemento(actual); return; }
                    }
                    const mV = document.getElementById("ally-curva-vista-menu");
                    if (mV && __allyEsEditable(mV)) {
                        const vActual = (localStorage.getItem("ally_vista_curva") === "sliders") ? "sliders" : "grafica";
                        const actual = mV.querySelector(`.ally-curva-vista-opt[data-vista="${vActual}"]`) || mV.querySelector(".ally-curva-vista-opt");
                        if (actual) { __allyEnfocarElemento(actual); return; }
                    }
                    const mSleep = document.getElementById("ally-sleep-popover");
                    if (mSleep && __allyEsEditable(mSleep)) {
                        const stepAct = document.getElementById("ally-sleep-step-act");
                        const stepMins = document.getElementById("ally-sleep-step-mins");
                        if (stepAct && __allyEsEditable(stepAct)) {
                            const btnSusp = stepAct.querySelector('.ally-sleep-act[data-act="suspend"]');
                            if (btnSusp) __allyEnfocarElemento(btnSusp);
                            return;
                        }
                        if (stepMins && __allyEsEditable(stepMins)) {
                            const minSel = window._allySleepMinSel || 30;
                            const optMin = stepMins.querySelector(`.ally-sleep-opt[data-min="${minSel}"]`)
                                || stepMins.querySelector(".ally-sleep-opt");
                            if (optMin) __allyEnfocarElemento(optMin);
                            return;
                        }
                    }
                    if (act && act.classList && act.classList.contains("ally-sleep-act")) {
                        const bSleep = document.getElementById("ally-btn-sleep");
                        if (bSleep && __allyEsEditable(bSleep)) { __allyEnfocarElemento(bSleep); return; }
                    }

                    if (act && act.classList && act.classList.contains("ally-curva-vista-opt")) { const t = document.getElementById("ally-row-curva-vista"); if (__allyEsEditable(t)) { __allyEnfocarElemento(t); return; } }
                    if (act && act.classList && act.classList.contains("ally-fan-modo-opt")) { const t = document.getElementById("ally-row-fan-modo"); if (__allyEsEditable(t)) { __allyEnfocarElemento(t); return; } }

                    const nv = __allyObtenerItemsNivel(subA);
                    if (nv.includes(act)) __allyEnfocarElemento(act);
                    else if (nv.length) __allyEnfocarElemento(nv.at(Math.min(idx, nv.length - 1)));
                    else __allyEnfocarPrimeroDePestana();
                }, 35);
                return;
            }
            if (act && (act.id === "ally-btn-hw-alerta" || (act.classList && act.classList.contains("ally-hw-sub-btn")))) {
                act.click();
                return;
            }
            return;
        }

        if (accion === "LEFT" || accion === "RIGHT") {
            if (window.__allyEditandoGrafica && window.__allyMoverNodoGrafica) {
                window.__allyMoverNodoGrafica(accion === "RIGHT" ? 1 : -1, 0);
                return;
            }
            if (act && act.tagName === "INPUT" && act.type === "range") {
                const s = parseFloat(act.step) || 1, mn = parseFloat(act.min) || 0, mx = parseFloat(act.max) || 100, v = parseFloat(act.value) || 0;
                const nv = accion === "RIGHT" ? Math.min(mx, v + s) : Math.max(mn, v - s);
                if (nv !== v) {
                    act.value = String(nv);
                    act.dispatchEvent(new Event("input", { bubbles: true }));
                    act.dispatchEvent(new Event("change", { bubbles: true }));
                    reproducirSfx(accion === "RIGHT" ? "slider_up" : "slider_down");
                } else {
                    reproducirSfx("limite");
                }
                return;
            }
            const rA = act.getBoundingClientRect(), sig = idx + (accion === "RIGHT" ? 1 : -1);
            if (sig >= 0 && sig < items.length && Math.abs(items.at(sig).getBoundingClientRect().top - rA.top) < 18) {
                __allyEnfocarElemento(items.at(sig));
                reproducirSfx("nav");
            } else {
                reproducirSfx("limite");
            }
        }
        if (accion === "UP") {
            const mDl = document.getElementById("ally-dl-accion-menu");
            if (mDl && __allyEsEditable(mDl) && items.length) {
                __allyEnfocarElemento(items.at((idx - 1 + items.length) % items.length));
                reproducirSfx("nav");
                return;
            }
            if (window.__allyEditandoGrafica && window.__allyMoverNodoGrafica) { window.__allyMoverNodoGrafica(0, 5); return; }
            if (act && act.id === "ally-tel-card") {
                const grpTop = document.getElementById("ally-grp-quick");
                if (grpTop && __allyEsEditable(grpTop)) {
                    __allyEnfocarElemento(grpTop);
                    reproducirSfx("nav");
                } else {
                    reproducirSfx("limite");
                }
                return;
            }
            const rA = act.getBoundingClientRect();
            let movio = false;
            for (let i = idx - 1; i >= 0; i--) {
                const cand = items.at(i);
                if (cand.getBoundingClientRect().top < rA.top - 10) {
                    const tCardMid = document.getElementById("ally-tel-card");
                    if (tCardMid && __allyEsEditable(tCardMid) && rA.top > tCardMid.getBoundingClientRect().bottom - 4 && cand.getBoundingClientRect().top < tCardMid.getBoundingClientRect().top) {
                        __allyEnfocarElemento(tCardMid);
                        movio = true;
                        break;
                    }
                    const grpQuick = document.getElementById("ally-grp-quick");
                    if ((cand.id === "ally-btn-sync-modos" || cand.id === "ally-tel-ac") && grpQuick && __allyEsEditable(grpQuick)) {
                        __allyEnfocarElemento(grpQuick);
                    } else {
                        __allyEnfocarElemento(cand);
                    }
                    movio = true;
                    break;
                }
            }
            reproducirSfx(movio ? "nav" : "limite");
            return;
        }

        if (accion === "DOWN") {
            const tCardDn = document.getElementById("ally-tel-card");
            if (act && (act.id === "ally-grp-quick" || act.id === "ally-btn-sync-modos" || act.id === "ally-tel-ac") && tCardDn && __allyEsEditable(tCardDn)) {
                __allyEnfocarElemento(tCardDn);
                reproducirSfx("nav");
                return;
            }
            if (act && act.id === "ally-tel-card") {
                const gBarDn = document.getElementById("ally-game-bar");
                const destDn = (gBarDn && __allyEsEditable(gBarDn)) ? gBarDn : (items.find(e => e.id !== "ally-grp-quick" && e.id !== "ally-btn-sync-modos" && e.id !== "ally-tel-ac") || items.at(0));
                if (destDn) {
                    __allyEnfocarElemento(destDn);
                    reproducirSfx("nav");
                    return;
                }
            }
            const mDl = document.getElementById("ally-dl-accion-menu");
            if (mDl && __allyEsEditable(mDl) && items.length) {
                __allyEnfocarElemento(items.at((idx + 1) % items.length));
                reproducirSfx("nav");
                return;
            }
            if (window.__allyEditandoGrafica && window.__allyMoverNodoGrafica) { window.__allyMoverNodoGrafica(0, -5); return; }
            const rA = act.getBoundingClientRect();
            let movio = false;
            for (let i = idx + 1; i < items.length; i++) { if (items.at(i).getBoundingClientRect().top > rA.top + 10) { __allyEnfocarElemento(items.at(i)); movio = true; break; } }
            reproducirSfx(movio ? "nav" : "limite");
            return;
        }

    };

    if (!window.__allySteamLockInstalled) {
        window.__allySteamLockInstalled = true;
            ["vgp_onbuttondown", "vgp_onbuttonup", "vgp_direction", "keydown", "keyup", "keypress"].forEach(evName => {
            window.addEventListener(evName, (e) => {
                // 27 = Boton Steam / Guia | 28 = Boton QAM (Ally y mandos externos)
                if (e.detail && (e.detail.button === 27 || e.detail.button === 28)) {
                    if (evName === "vgp_onbuttondown" && typeof enviarComando === "function") {
                        enviarComando({ cmd: "tactil", val: "overlay_on" });
                    }
                    const sec = document.getElementById("ally-center-qam-section");
                    if (window.__allyNavActivo && sec && __allyEsEditable(sec)) {
                        if (evName === "vgp_onbuttondown") {
                            __allyDetenerHold();
                            const mP = document.getElementById("ally-perfil-menu");
                            if (mP) mP.style.display = "none";
                            const mF = document.getElementById("ally-fan-modo-menu");
                            if (mF) mF.style.display = "none";
                            __allySubcardActiva = null;
                            window.__allyNavActivo = false;
                            window.__allyEstabaEnUltimoSteam = false;
                            __allyLimpiarFoco();
                            sec.classList.remove("ally-gp-active");
                        }
                        return;
                    }
                }
                const sec = document.getElementById("ally-center-qam-section");
                if (!window.__allyNavActivo || !sec || !__allyEsEditable(sec)) return;
                e.stopImmediatePropagation();
                e.preventDefault();
            }, true);
        });
        document.addEventListener("focusin", (e) => {
            const sec = document.getElementById("ally-center-qam-section");
            if (window.__allyNavActivo && sec && __allyEsEditable(sec) && !sec.contains(e.target)) {
                e.stopImmediatePropagation();
                if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
            }
        }, true);
    }

    if (!window.__allyVisibilityHooked) {
        window.__allyVisibilityHooked = true;
        document.addEventListener("visibilitychange", () => {
            enviarComando({ cmd: "visibilidad_overlay", target: document.title || "overlay", visible: !document.hidden });
            if (document.hidden && window.__allyNavActivo) {
                __allyDetenerHold();
                const mP = document.getElementById("ally-perfil-menu");
                if (mP) mP.style.display = "none";
                const mF = document.getElementById("ally-fan-modo-menu");
                if (mF) mF.style.display = "none";
                __allySubcardActiva = null;
                window.__allyNavActivo = false;
                window.__allyEstabaEnUltimoSteam = false;
                __allyLimpiarFoco();
                const sec = document.getElementById("ally-center-qam-section");
                if (sec) sec.classList.remove("ally-gp-active");
            }
        });
        window.addEventListener("blur", () => {
            if (window.__allyResetFocoGlobal) window.__allyResetFocoGlobal();
        });
    }

    if (!window.__allySteamInputHooked && typeof SteamClient !== "undefined" && SteamClient.Input && SteamClient.Input.RegisterForControllerInputMessages) {
        window.__allySteamInputHooked = true;
        const MAPA_STEAM_BTN = { 20: "UP", 21: "DOWN", 22: "LEFT", 23: "RIGHT", 0: "A", 1: "B", 30: "LB", 31: "RB" };
        SteamClient.Input.RegisterForControllerInputMessages((nControllerIndex, nButton, bPressed) => {
            const ac = MAPA_STEAM_BTN[nButton];
            if (!bPressed) {
                if (ac === "LEFT" || ac === "RIGHT") __allyDetenerHold();
                return;
            }
            if (ac && window.__allyManejarMando) {
                window.__allyManejarMando(ac);
                if (ac === "LEFT" || ac === "RIGHT") {
                    __allyDetenerHold();
                    const elAct = __allyElFoco;
                    if (elAct && elAct.tagName === "INPUT" && elAct.type === "range") {
                        __allyHoldTimer = setTimeout(() => {
                            __allyHoldInterval = setInterval(() => {
                                if (!window.__allyNavActivo || __allyElFoco !== elAct) { __allyDetenerHold(); return; }
                                window.__allyManejarMando(ac);
                            },115);
                        }, 360);
                    }
                }
            }
        });
    }

    try {
        const iniObj = __ALLY_ESTADO_INICIAL__;
        if (iniObj && typeof iniObj === "object" && iniObj.temp !== undefined) {
            Object.assign(estado, iniObj);
            if (typeof actualizarUI === "function") actualizarUI();
        }
    } catch (e) {}

    window.__allyActualizarEstado = (jsonStr) => {
        try {
            const nuevo = typeof jsonStr === "string" ? JSON.parse(jsonStr) : jsonStr;
            try {
            if (nuevo && typeof nuevo === "object" && nuevo.temp !== undefined) {
                const copiaCache = Object.assign({}, nuevo);
                delete copiaCache.juego_icono_b64;
                localStorage.setItem("ally_estado_cache", JSON.stringify(copiaCache));
            }
            } catch (e) {}
            const forzarAhora = window.__allyForzarHasta && (Date.now() < window.__allyForzarHasta);
            const editandoReciente = !forzarAhora && window.__allyUltimaEdicion && (Date.now() - window.__allyUltimaEdicion < 2500);
            ["tdp", "fan", "rgb"].forEach(k => {
                const prop = "hw_" + k;
                if (nuevo[prop] === "alerta" && estado[prop] === "reparando") {
                    delete nuevo[prop];
                } else if (estado[prop] === "reparando" && nuevo[prop] && nuevo[prop] !== "reparando") {
                    const transcurrido = Date.now() - (hwInicioGiro[k] || 0);
                    if (transcurrido < 1200) {
                        const valorFinal = nuevo[prop];
                        delete nuevo[prop];
                        setTimeout(() => {
                            estado[prop] = valorFinal;
                            if (valorFinal === "ok") {
                                hwTimeoutLocal[k] = false;
                                hwIntentosLocal[k] = 0;
                            }
                            actualizarUI();
                        }, 1200 - transcurrido);
                    } else if (nuevo[prop] === "ok") {
                        hwTimeoutLocal[k] = false;
                        hwIntentosLocal[k] = 0;
                    }
                } else if (nuevo[prop] === "ok") {
                    hwTimeoutLocal[k] = false;
                    hwIntentosLocal[k] = 0;
                }
            });
            if (editandoReciente) {
                estado.temp = nuevo.temp;
                estado.watts = nuevo.watts;
                estado.cpu_mhz = nuevo.cpu_mhz;
                estado.gpu_mhz = nuevo.gpu_mhz;
                estado.cpu_uso = nuevo.cpu_uso;
                estado.gpu_uso = nuevo.gpu_uso;
                estado.cpu_rpm = nuevo.cpu_rpm;
                estado.gpu_rpm = nuevo.gpu_rpm;
                estado.ac_conectado = nuevo.ac_conectado;
                if (nuevo.bat_pct !== undefined) estado.bat_pct = nuevo.bat_pct;
                if (nuevo.bat_watts !== undefined) estado.bat_watts = nuevo.bat_watts;
                if (nuevo.bat_tiempo !== undefined) estado.bat_tiempo = nuevo.bat_tiempo;
                if (nuevo.hw_tdp !== undefined) estado.hw_tdp = nuevo.hw_tdp;
                if (nuevo.hw_fan !== undefined) estado.hw_fan = nuevo.hw_fan;
                if (nuevo.hw_rgb !== undefined) estado.hw_rgb = nuevo.hw_rgb;
                if (nuevo.hw_incompatible !== undefined) estado.hw_incompatible = nuevo.hw_incompatible;
                if (nuevo.soporta_rgb !== undefined) estado.soporta_rgb = nuevo.soporta_rgb;
                if (nuevo.soporta_vib !== undefined) estado.soporta_vib = nuevo.soporta_vib;
                if (nuevo.modelo) estado.modelo = nuevo.modelo;
                if (nuevo.sleep_activo !== undefined) estado.sleep_activo = nuevo.sleep_activo;
                if (nuevo.sleep_accion !== undefined) estado.sleep_accion = nuevo.sleep_accion;
                if (nuevo.sleep_restante_seg !== undefined) estado.sleep_restante_seg = nuevo.sleep_restante_seg;
                if (!dlAplicando) {
                    if (nuevo.modo_descarga !== undefined) estado.modo_descarga = nuevo.modo_descarga;
                    if (nuevo.descarga_accion_fin !== undefined && Date.now() >= (window.__allyDlAccionLock || 0)) {
                        estado.descarga_accion_fin = nuevo.descarga_accion_fin;
                    }
                }
            } else {
                const prevDlModo = estado.modo_descarga;
                const prevDlAcc = estado.descarga_accion_fin;
                const prevAutoAc = estado.auto_ac_bat;
                Object.assign(estado, nuevo);
                if (autoAcAplicando && autoAcEsperado !== null && Boolean(nuevo.auto_ac_bat) !== autoAcEsperado) {
                    estado.auto_ac_bat = prevAutoAc;
                }
                if (Date.now() < (window.__allyDlAccionLock || 0) && window.__allyDlAccionValor) {
                    estado.descarga_accion_fin = window.__allyDlAccionValor;
                }
            }

            finalizarBloqueoAplicando(nuevo);
            actualizarUI();

        } catch (e) {}
    };
    let __allyEstadoEnCurso = false;
    window.__allyIntervaloEstado = setInterval(() => {
        const sec = document.getElementById("ally-center-qam-section");
        if (sec && sec.__allyVisible && !__allyEstadoEnCurso) {
            __allyEstadoEnCurso = true;
            enviarComando({ cmd: "estado" });
            setTimeout(() => { __allyEstadoEnCurso = false; }, 350);
        }
    }, 1000);

    let _allyUltimoRefreshTs = 0;
    function notificarVisibilidadYRefrescar(visible) {
        enviarComando({ cmd: "visibilidad_overlay", target: document.title || "overlay", visible: !!visible });
        if (visible) {
            const ahora = Date.now();
            if (ahora - _allyUltimoRefreshTs > 300) {
                _allyUltimoRefreshTs = ahora;
                enviarComando({ cmd: "estado" });
            }
        }
    }

    function intentarMontarEnConfigRapida() {
        if (document.hidden) {
            if (window.__allyNavActivo && typeof window.__allyResetFocoGlobal === 'function') {
                window.__allyResetFocoGlobal();
            }
        }

        const wifiEl = Array.from(document.querySelectorAll("div, span, label")).find(el => {
            const txt = (el.textContent || "").trim();
            return ["Wi-Fi", "WLAN", "Modo avión", "Airplane Mode", "Modo Avião", "Mode avion", "Flugmodus", "機内モード", "飞行模式", "无线局域网"].includes(txt);
        });
        if (!wifiEl) return;

        let cont = wifiEl.parentElement;
        while (cont && cont.parentElement && cont.parentElement !== document.body) {
            const cTxt = cont.textContent || "";
            if (["ESCALA", "SCALE", "SKALIERUNG", "ÉCHELLE", "スケーリング", "缩放"].some(k => cTxt.includes(k)) || cont.children.length >= 4) {
                break;
            }
            cont = cont.parentElement;
        }
        if (!cont || cont === document.body) return;

        const destino = (cont.parentElement && cont.parentElement !== document.body) ? cont.parentElement : cont;
        if (destino.children.length < 2) return;
        let sec = document.getElementById("ally-center-qam-section");
        if (sec && sec.isConnected) {
            if (!sec.querySelector("#ally-rgb-circulo")) {
                sec.remove();
                sec = null;
            } else {
                if (sec.parentElement !== destino || destino.lastElementChild !== sec) {
                    destino.appendChild(sec);
                    if (typeof actualizarUI === "function") actualizarUI();
                }
                const rect = sec.getBoundingClientRect();
                const visibleAhora = !document.hidden && sec.offsetParent !== null && rect.width > 0 && rect.height > 0 && rect.left < window.innerWidth && rect.right > 0;
                if (visibleAhora && !sec.__allyVisible) {
                    notificarVisibilidadYRefrescar(true);
                } else if (!visibleAhora && sec.__allyVisible) {
                    notificarVisibilidadYRefrescar(false);
                }
                sec.__allyVisible = visibleAhora;
                return;
            }
        }

        sec = crearSeccionAlly();
        sec.__allyVisible = true;
        destino.appendChild(sec);
        if (typeof actualizarUI === "function") actualizarUI();
        __allyInstalarTopeScroll(sec);

        const obsVis = new IntersectionObserver((entries) => {
            const vis = entries.some(e => e.isIntersecting) && !document.hidden;
            if (vis !== sec.__allyVisible) {
                sec.__allyVisible = vis;
                notificarVisibilidadYRefrescar(vis);
            }
        }, { threshold: 0.05 });
        obsVis.observe(sec);

        notificarVisibilidadYRefrescar(true);
    }

    if (window.__allyMountTimer) clearInterval(window.__allyMountTimer);
    window.__allyMountTimer = setInterval(intentarMontarEnConfigRapida, 200);

    let _allyObsTimer = null;
    window.__allyObs = new MutationObserver(() => {
        if (_allyObsTimer) return;
        _allyObsTimer = setTimeout(() => {
            _allyObsTimer = null;
            intentarMontarEnConfigRapida();
        }, 30);
    });
    window.__allyObs.observe(document.documentElement, { childList: true, subtree: true });


    intentarMontarEnConfigRapida();
    setTimeout(() => { if (!document.getElementById("ally-center-qam-section")) intentarMontarEnConfigRapida(); }, 50);
    setTimeout(() => { if (!document.getElementById("ally-center-qam-section")) intentarMontarEnConfigRapida(); }, 150);


}catch (errAlly) {
    if (typeof window.allyBridgeSend === "function") {
        window.allyBridgeSend(JSON.stringify({ cmd: "js_err", msg: String(errAlly && errAlly.stack ? errAlly.stack : errAlly) }));
    }
}
})();""".replace("__JS_STRINGS_I18N__", JS_STRINGS_I18N).replace("__LANG_UI__", LANG_UI).replace("__SFX_AVAILABLE__", SFX_AVAILABLE).replace("__SFX_B64_JSON__", SFX_B64_JSON)

SOCKETS_ACTIVOS = {}
PUERTO_WS_LOCAL = 0
TOKEN_WS_LOCAL = secrets.token_hex(24)
CLIENTES_WS_LOCAL = set()
TARGETS_INYECTADOS = set()

async def empujar_estado_ws_local(data_dict):
    if not CLIENTES_WS_LOCAL:
        return
    msg = json.dumps({"tipo": "estado", "data": data_dict})
    for cli in list(CLIENTES_WS_LOCAL):
        try:
            await cli.send(msg)
        except Exception:
            CLIENTES_WS_LOCAL.discard(cli)
    if GRAFICAS_QAM_ABIERTAS:
      try:
          with open("/run/ally-native-control/history_60s.json", "r", encoding="utf-8") as fh:
              msg_h = json.dumps({"tipo": "hist_60s", "data": json.load(fh)})
          for cli in list(CLIENTES_WS_LOCAL):
              try:
                  await cli.send(msg_h)
              except Exception:
                  pass
      except Exception:
          pass


async def manejar_cliente_ws_local(ws):
    autenticado = False
    try:
        primer_msg = await asyncio.wait_for(ws.recv(), timeout=2.5)
        auth_data = json.loads(primer_msg)
        if isinstance(auth_data, dict) and secrets.compare_digest(str(auth_data.get("token", "")), TOKEN_WS_LOCAL):
            autenticado = True
            CLIENTES_WS_LOCAL.add(ws)
        else:
            await ws.close(code=4001, reason="Unauthorized")
            return

        async def responder_fn(st_str):
            try:
                obj = json.loads(st_str) if isinstance(st_str, str) else st_str
                await ws.send(json.dumps({"tipo": "estado", "data": obj}))
            except Exception:
                pass

        st_init = await asyncio.to_thread(leer_estado_str)
        if st_init:
            await responder_fn(st_init)

        async for raw in ws:
            payload = json.loads(raw)
            if isinstance(payload, str):
                continue
            await procesar_comando_bridge(payload, responder_fn)
    except Exception:
        pass
    finally:
        if autenticado:
            CLIENTES_WS_LOCAL.discard(ws)
            if not CLIENTES_WS_LOCAL:
                OVERLAY_VISIBLE_POR_TARGET.clear()
                await sincronizar_tactil_overlay_ws()


async def procesar_comando_bridge(payload, responder_fn):
    global JUEGO_ACTUAL_ID, JUEGO_ICONO_B64
    cmd = payload.get("cmd")
    if cmd == "estado":
        st_raw = await asyncio.to_thread(leer_estado_str)
        if st_raw:
            await responder_fn(st_raw)
    elif cmd == "graficas_qam":
        global GRAFICAS_QAM_ABIERTAS
        GRAFICAS_QAM_ABIERTAS = bool(payload.get("abierto", False))
        if GRAFICAS_QAM_ABIERTAS:
            async def _empujar_hist60_loop():
                ultimo_mtime = 0
                while GRAFICAS_QAM_ABIERTAS and CLIENTES_WS_LOCAL:
                    try:
                        st_m = os.stat("/run/ally-native-control/history_60s.json").st_mtime_ns
                        if st_m != ultimo_mtime:
                            ultimo_mtime = st_m
                            with open("/run/ally-native-control/history_60s.json", "r", encoding="utf-8") as fh:
                                msg_h = json.dumps({"tipo": "hist_60s", "data": json.load(fh)})
                            for cli in list(CLIENTES_WS_LOCAL):
                                try:
                                    await cli.send(msg_h)
                                except Exception:
                                    pass
                    except Exception:
                        pass
                    await asyncio.sleep(0.2)
            asyncio.create_task(_empujar_hist60_loop())


    elif cmd == "perfil":
        await ejecutar_ally_async(["perfil", str(payload.get("val", 1))])
    elif cmd == "tdp":
        await ejecutar_ally_async(["tdp", str(payload.get("val", 17)), str(payload.get("boost_pico", 0))])
    elif cmd == "cpu_boost":
        await ejecutar_ally_async(["boost", str(payload.get("val", 0))])
    elif cmd == "bateria":
        await ejecutar_ally_async(["bateria", str(payload.get("val", 1))])
    elif cmd == "smt":
        await ejecutar_ally_async(["smt", str(payload.get("val", 1))])
    elif cmd == "gpu":
        if payload.get("modo") == "auto":
            await ejecutar_ally_async(["gpu", "auto"])
        else:
            await ejecutar_ally_async(["gpu", "manual", str(int(payload.get("val", 1800)))])
    elif cmd == "guardar_curva":
        pts_csv = ",".join(str(int(x)) for x in payload.get("val", []))
        await ejecutar_ally_async(["guardar_curva", pts_csv])
    elif cmd == "fan_auto":
        await ejecutar_ally_async(["auto"])
    elif cmd == "fan_ambos":
        await ejecutar_ally_async(["ambos", str(int(payload.get("val", 50))), "guardar"])
    elif cmd == "fan_sep":
        await ejecutar_ally_async(["cpu_fan", str(int(payload.get("cpu", 50)))])
        await ejecutar_ally_async(["gpu_fan", str(int(payload.get("gpu", 50)))])
    elif cmd == "rgb":
        modo = str(payload.get("modo", "fijo"))
        rgb_val = payload.get("rgb") or [0, 210, 255]
        r, g, b = [str(int(c)) for c in rgb_val]
        br = str(int(payload.get("brillo", 80)))
        vel = str(int(payload.get("vel", 2)))
        await ejecutar_ally_async(["rgb", modo, r, g, b, br, "1", vel])
    elif cmd == "vibracion":
        val_v = str(max(10, min(100, int(payload.get("val", 100)))))
        act_v = "1" if payload.get("activa", True) else "0"
        prob_v = str(payload.get("probar", ""))
        cmd_args = ["vibracion", val_v, act_v]
        if prob_v in ("ambos", "izq", "der"):
            cmd_args.append(prob_v)
        await ejecutar_ally_async(cmd_args)
    elif cmd == "sync_modos":
        await ejecutar_ally_async(["sync_modos", str(payload.get("val", "1"))], modo="game")
        st_str = await asyncio.to_thread(leer_estado_str)
        await responder_fn(st_str)
    elif cmd == "auto_ac_bat":
        await ejecutar_ally_async(["auto_ac_bat", str(payload.get("val", "1"))], modo="game")
        st_str = await asyncio.to_thread(leer_estado_str)
        await responder_fn(st_str)

    elif cmd == "sonido_ui":
        await ejecutar_ally_async(["sonido_ui", str(payload.get("val", "1"))], modo="game")
    elif cmd == "proteccion_termica":
        await ejecutar_ally_async(["proteccion_termica", str(payload.get("val", "1"))], modo="game")
    elif cmd == "set_juego_activo":
        aid = str(payload.get("app_id", "")).strip()
        if aid:
            JUEGO_ACTUAL_ID = aid
            JUEGO_ICONO_B64 = await asyncio.to_thread(obtener_icono_juego_b64, aid)
            await ejecutar_ally_async(["set_juego_activo", aid], modo="game")
        else:
            JUEGO_ACTUAL_ID = ""
            JUEGO_ICONO_B64 = ""
            await ejecutar_ally_async(["set_juego_activo", "none"], modo="game")
        await responder_fn({"juego_activo_id": JUEGO_ACTUAL_ID, "juego_icono_b64": JUEGO_ICONO_B64})
    elif cmd == "toggle_perfil_juego":
        aid = str(payload.get("app_id", "")).strip()
        val = "1" if payload.get("val") else "0"
        if aid:
            JUEGO_ACTUAL_ID = aid
            await ejecutar_ally_async(["toggle_perfil_juego", aid, val], modo="game")
            st_str = await asyncio.to_thread(leer_estado_str)
            await responder_fn(st_str)
    elif cmd == "borrar_perfil_juego":
        aid = str(payload.get("app_id", "")).strip()
        if aid:
            JUEGO_ACTUAL_ID = aid
            await ejecutar_ally_async(["borrar_perfil_juego", aid], modo="game")
            st_str = await asyncio.to_thread(leer_estado_str)
            await responder_fn(st_str)
    elif cmd == "forzar_cierre_juego":
        aid = str(payload.get("app_id", "")).strip() or JUEGO_ACTUAL_ID
        await ejecutar_ally_async(["forzar_cierre_juego", aid], modo="game")
    elif cmd == "sleep_timer":
        accion = str(payload.get("accion", "set"))
        if accion == "cancel":
            await ejecutar_ally_async(["sleep_timer", "cancel"], modo="game")
        else:
            minutos = int(payload.get("minutos", 30))
            accion_fin = str(payload.get("accion_fin", "suspend"))
            if accion_fin not in ("suspend", "poweroff"):
                accion_fin = "suspend"
            await ejecutar_ally_async(["sleep_timer", "set", str(minutos), accion_fin], modo="game")
    elif cmd == "modo_descarga":
        val = str(payload.get("val", "off"))
        if val == "vistazo":
            await asyncio.to_thread(enviar_socket_rapido, ["modo_descarga", "vistazo"])
        elif val == "on":
            acc = str(payload.get("accion", "suspend"))
            await ejecutar_ally_async(["modo_descarga", "on", acc], modo="game")
        elif val == "accion":
            acc = str(payload.get("accion", "suspend"))
            await ejecutar_ally_async(["modo_descarga", "accion", acc], modo="game")
        else:
            await ejecutar_ally_async(["modo_descarga", "off"], modo="game")
    elif cmd == "visibilidad_overlay":
        tgt = str(payload.get("target", "overlay")).strip()
        vis = bool(payload.get("visible", False))
        if any(k in tgt for k in ("QuickAccess", "MainMenu")):
            OVERLAY_VISIBLE_POR_TARGET[tgt] = vis
            await sincronizar_tactil_overlay_ws()
    elif cmd == "reparar_hw":
        sub = str(payload.get("sub", "")).strip()
        if sub in ("tdp", "fan", "rgb"):
            await ejecutar_ally_async(["reparar_hw", sub], modo="game")
    elif cmd == "viaje":
        await ejecutar_ally_async(["viaje", str(payload.get("val", 0))], modo="game")
    elif cmd == "tactil":
        val_t = str(payload.get("val", "1")).strip()
        if val_t in ("0", "1", "overlay_on", "overlay_off"):
            if val_t == "overlay_on":
                async def _push_ram_al_abrir():
                    st = await asyncio.to_thread(leer_estado_str)
                    if st:
                        await empujar_estado_ws_local(json.loads(st))
                asyncio.create_task(_push_ram_al_abrir())
            elif val_t == "overlay_off":
                GRAFICAS_QAM_ABIERTAS = False
            await ejecutar_ally_async(["tactil", val_t], modo="game")







def construir_js_inyectable():
    try:
        st_ini_obj = json.loads(leer_estado_str() or "{}")
    except Exception:
        st_ini_obj = {}
    return (
        JS_INJECT
        .replace("__ALLY_WS_PORT__", str(PUERTO_WS_LOCAL))
        .replace("__ALLY_WS_TOKEN__", json.dumps(TOKEN_WS_LOCAL))
        .replace("__ALLY_ESTADO_INICIAL__", json.dumps(st_ini_obj))
    )


async def inyectar_target_oneshot(target_id, ws_url):
    if not ws_url.startswith(("ws://127.0.0.1:", "ws://localhost:")):
        return
    try:
        script_final = construir_js_inyectable()
        async with websockets.connect(ws_url, max_size=None, open_timeout=1.5) as ws:
            await ws.send(json.dumps({
                "id": 1,
                "method": "Runtime.evaluate",
                "params": {"expression": script_final}
            }))
            await asyncio.wait_for(ws.recv(), timeout=1.5)
        TARGETS_INYECTADOS.add(target_id)
    except Exception as e:
        print("ERR_INJECT_ONESHOT:", e, flush=True)



async def _sincronizar_huerfanos_bg():
    ids_inst = await asyncio.to_thread(obtener_juegos_steam_instalados)
    if ids_inst:
        await ejecutar_ally_async(["limpiar_huerfanos", ",".join(ids_inst)], "game")




def enviar_socket_rapido(args):
    try:
        if os.path.exists("/run/ally-native-control.sock"):
            cli = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            cli.settimeout(1.0)
            cli.connect("/run/ally-native-control.sock")
            cli.sendall((json.dumps({"args": ["--modo", "game"] + list(args)}) + "\n").encode("utf-8"))
            cli.recv(256)
            cli.close()
    except Exception:
        pass



_kb_ws_cache = {}
_ultimo_check_kb = 0.0

async def _enviar_js_cortina(ws_url, js_code):
    ws = _kb_ws_cache.get(ws_url)
    for _ in range(2):
        try:
            if ws is None or getattr(ws, "closed", False) or (hasattr(ws, "state") and getattr(ws.state, "name", "") != "OPEN"):
                ws = await websockets.connect(ws_url, open_timeout=1.0)
                _kb_ws_cache[ws_url] = ws
            return await _cdp_eval(ws, js_code)
        except Exception:
            try:
                if ws is not None:
                    await ws.close()
            except Exception:
                pass
            _kb_ws_cache.pop(ws_url, None)
            ws = None
    return None

_teclado_virtual_previo = False
async def sincronizar_teclado_virtual_ws(targets, juego_activo=False):
    global _teclado_virtual_previo, _ultimo_check_kb
    if not juego_activo:
        _teclado_virtual_previo = False
        for ws in list(_kb_ws_cache.values()):
            try:
                await ws.close()
            except Exception:
                pass
        _kb_ws_cache.clear()
        return
    live_st = _leer_live_state()
    if not live_st.get("soporta_tactil", False):
        return
    tactil_activo = bool(live_st.get("tactil", True)) and bool(live_st.get("tactil_hw", True))
    if tactil_activo and not _teclado_virtual_previo:
        return
    ahora = time.monotonic()
    intervalo_kb = 0.12 if _teclado_virtual_previo else 0.4
    if ahora - _ultimo_check_kb < intervalo_kb:
        return
    _ultimo_check_kb = ahora

    ws_candidatos = []
    for t in targets:
        if t.get("type") != "page":
            continue
        titulo = t.get("title", "")
        ws_url = t.get("webSocketDebuggerUrl")
        if not ws_url:
            continue
        if "Big Picture" in titulo or "MainMenu" in titulo or "QuickAccess" in titulo:
            ws_candidatos.append((0 if "Big Picture" in titulo else 1, ws_url))

    ws_candidatos.sort(key=lambda x: x[0])

    kb_visible = False
    js_check_kb = """(() => {
        const els = document.querySelectorAll('[class*="Layout_"]');
        for (const el of els) {
            const cls = String(el.className || '');
            if (!cls.includes('Layout_') || !cls.includes('DefaultTheme')) continue;
            const r = el.getBoundingClientRect();
            const st = window.getComputedStyle(el);
            if (r.width > 400 && r.height > 140 && r.top >= 150 && st.display !== 'none' && st.visibility !== 'hidden' && parseFloat(st.opacity || '1') > 0.2) {
                return true;
            }
        }
        const modals = document.querySelectorAll('[role="dialog"], [class*="ModalPosition"], [class*="DialogContent"]');
        for (const m of modals) {
            if (!m.querySelector('input')) continue;
            const r = m.getBoundingClientRect();
            const st = window.getComputedStyle(m);
            if (r.width > 300 && r.height > 120 && st.display !== 'none' && st.visibility !== 'hidden' && parseFloat(st.opacity || '1') > 0.2) {
                return true;
            }
        }
        return false;
    })()"""
    for _, ws_url in ws_candidatos:
        res = await _enviar_js_cortina(ws_url, js_check_kb)
        val = res.get("result", {}).get("result", {}).get("value", False) if isinstance(res, dict) else False
        if bool(val):
            kb_visible = True
            break

    if kb_visible != _teclado_virtual_previo:
        _teclado_virtual_previo = kb_visible
        OVERLAY_VISIBLE_POR_TARGET["__VirtualKeyboard__"] = kb_visible
        await sincronizar_tactil_overlay_ws()

CORTINA_ULTIMO_ESTADO = None
_tactil_overlay_previo = None
OVERLAY_VISIBLE_POR_TARGET = {}
async def sincronizar_tactil_overlay_ws():
    global _tactil_overlay_previo
    live_st = _leer_live_state()
    if not live_st.get("soporta_tactil", False):
        return
    overlay_abierto = any(OVERLAY_VISIBLE_POR_TARGET.values())
    if overlay_abierto != _tactil_overlay_previo:
        _tactil_overlay_previo = overlay_abierto
        await ejecutar_ally_async(["tactil", "overlay_on" if overlay_abierto else "overlay_off"])

async def sincronizar_cortina_ws():
    global CORTINA_ULTIMO_ESTADO
    live_st = _leer_live_state()
    mostrar = bool(live_st.get("modo_descarga")) and bool(live_st.get("pantalla_apagada"))
    if mostrar == CORTINA_ULTIMO_ESTADO:
        return
    CORTINA_ULTIMO_ESTADO = mostrar
    if not CLIENTES_WS_LOCAL:
        return
    msg = json.dumps({"tipo": "cortina", "mostrar": mostrar})
    for cli in list(CLIENTES_WS_LOCAL):
        try:
            await cli.send(msg)
        except Exception:
            CLIENTES_WS_LOCAL.discard(cli)



_live_state_mtime = 0
_live_state_cache = {}

def _leer_live_state():
    global _live_state_mtime, _live_state_cache
    ruta = "/run/ally-native-control/live_state.json"
    try:
        mtime = os.stat(ruta).st_mtime_ns
        if mtime != _live_state_mtime:
            with open(ruta, "r", encoding="utf-8") as f:
                _live_state_cache = json.load(f)
            _live_state_mtime = mtime
    except Exception:
        _live_state_mtime = 0
        _live_state_cache = {}
    return _live_state_cache




async def _cdp_eval(ws, expr):
    try:
        await ws.send(json.dumps({
            "id": 1,
            "method": "Runtime.evaluate",
            "params": {"expression": expr, "returnByValue": True}
        }))
        async def _esperar_respuesta():
            while True:
                raw = await ws.recv()
                msg = json.loads(raw)
                if msg.get("id") == 1:
                    return msg
        return await asyncio.wait_for(_esperar_respuesta(), timeout=1.5)
    except Exception:
        return None





_alerta_termica_previa = False
_alerta_sueno_enviada = False


_banner_lock = threading.Lock()
_banner_cancelar_ev = threading.Event()
_banner_prioridad_activa = 0
_CACHE_BANNERS_BGRA = {}

def _generar_banner_bgra(titulo, cuerpo, color_hex):
    w, h = 480, 84
    r_b, g_b, b_b = int(color_hex[1:3], 16), int(color_hex[3:5], 16), int(color_hex[5:7], 16)
    try:
        import cairo, gi
        gi.require_version("Pango", "1.0")
        gi.require_version("PangoCairo", "1.0")
        from gi.repository import Pango, PangoCairo

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        ctx = cairo.Context(surface)

        ctx.set_source_rgba(26 / 255.0, 32 / 255.0, 41 / 255.0, 1.0)
        ctx.rectangle(0, 0, w, h)
        ctx.fill()

        ctx.set_source_rgba(r_b / 255.0, g_b / 255.0, b_b / 255.0, 1.0)
        ctx.rectangle(0, 0, 5, h)
        ctx.fill()

        ctx.set_source_rgba(51 / 255.0, 65 / 255.0, 85 / 255.0, 1.0)
        ctx.set_line_width(1.0)
        ctx.rectangle(0.5, 0.5, w - 1, h - 1)
        ctx.stroke()

        if ICONO_X11_BGRA_48:
            ico_surf = cairo.ImageSurface.create_for_data(
                bytearray(ICONO_X11_BGRA_48), cairo.FORMAT_ARGB32, 48, 48, 48 * 4
            )
            ctx.set_source_surface(ico_surf, 18, 18)
            ctx.paint()

        max_w = w - 88
        layout_t = PangoCairo.create_layout(ctx)
        layout_t.set_text(str(titulo), -1)
        sz_t = 9.0
        while sz_t >= 7.2:
            layout_t.set_font_description(Pango.FontDescription(f"Noto Sans Bold {sz_t:.1f}"))
            if layout_t.get_pixel_size()[0] <= max_w:
                break
            sz_t -= 0.3
        layout_t.set_width(max_w * Pango.SCALE)
        layout_t.set_ellipsize(Pango.EllipsizeMode.END)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 1.0)
        ctx.move_to(80, 15)
        PangoCairo.show_layout(ctx, layout_t)



        layout_c = PangoCairo.create_layout(ctx)
        layout_c.set_width((w - 92) * Pango.SCALE)
        layout_c.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout_c.set_font_description(Pango.FontDescription("Noto Sans 8.5"))
        layout_c.set_text(str(cuerpo), -1)
        ctx.set_source_rgba(203 / 255.0, 213 / 255.0, 225 / 255.0, 1.0)
        ctx.move_to(80, 36)
        PangoCairo.show_layout(ctx, layout_c)

        surface.flush()
        return bytes(surface.get_data())
    except Exception:
        pass

    # Fallback automático a PIL si en alguna distro minimalista faltara PangoCairo
    try:
        import textwrap
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new("RGBA", (w, h), (26, 32, 41, 255))
        draw = ImageDraw.Draw(im)
        draw.rectangle([0, 0, 5, h - 1], fill=(r_b, g_b, b_b, 255))
        draw.rectangle([0, 0, w - 1, h - 1], outline=(51, 65, 85, 255), width=1)
        if ICONO_X11_BGRA_48:
            ico_pil = Image.frombytes("RGBA", (48, 48), ICONO_X11_BGRA_48, "raw", "BGRA")
            im.paste(ico_pil, (18, 18))
        font_path = next((fp for fp in (
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        ) if os.path.isfile(fp)), None)
        f_t = ImageFont.truetype(font_path, 12) if font_path else ImageFont.load_default()
        f_c = ImageFont.truetype(font_path, 10) if font_path else ImageFont.load_default()
        draw.text((80, 16), str(titulo), fill=(255, 255, 255, 255), font=f_t)
        lineas = textwrap.wrap(str(cuerpo or ""), width=60)[:3]
        for i, l in enumerate(lineas):
            draw.text((80, 38 + i * 14), l, fill=(203, 213, 225, 255), font=f_c)
        return im.tobytes("raw", "BGRA")
    except Exception:
        return None



def _asegurar_cache_banner(clave, titulo, cuerpo, color_hex):
    if clave not in _CACHE_BANNERS_BGRA:
        bgra = _generar_banner_bgra(titulo, cuerpo, color_hex)
        if bgra:
            _CACHE_BANNERS_BGRA[clave] = bgra
    return _CACHE_BANNERS_BGRA.get(clave)


class _XSetWindowAttributes(ctypes.Structure):
    _fields_ = [
        ("background_pixmap", ctypes.c_ulong),
        ("background_pixel", ctypes.c_ulong),
        ("border_pixmap", ctypes.c_ulong),
        ("border_pixel", ctypes.c_ulong),
        ("bit_gravity", ctypes.c_int),
        ("win_gravity", ctypes.c_int),
        ("backing_store", ctypes.c_int),
        ("backing_planes", ctypes.c_ulong),
        ("backing_pixel", ctypes.c_ulong),
        ("save_under", ctypes.c_int),
        ("event_mask", ctypes.c_long),
        ("do_not_propagate_mask", ctypes.c_long),
        ("override_redirect", ctypes.c_int),
        ("colormap", ctypes.c_ulong),
        ("cursor", ctypes.c_ulong),
    ]

class _XImage(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("xoffset", ctypes.c_int),
        ("format", ctypes.c_int),
        ("data", ctypes.c_char_p),
        ("byte_order", ctypes.c_int),
        ("bitmap_unit", ctypes.c_int),
        ("bitmap_bit_order", ctypes.c_int),
        ("bitmap_pad", ctypes.c_int),
        ("depth", ctypes.c_int),
        ("bytes_per_line", ctypes.c_int),
        ("bits_per_pixel", ctypes.c_int),
        ("red_mask", ctypes.c_ulong),
        ("green_mask", ctypes.c_ulong),
        ("blue_mask", ctypes.c_ulong),
        ("obdata", ctypes.c_void_p),
    ]

def _reproducir_sfx_memoria(sfx_clave):
    wav_bytes = SFX_WAV_MEMORIA.get(sfx_clave)
    if not wav_bytes:
        return
    for cmd in (["pw-play", "-"], ["paplay"], ["aplay", "-q", "-"]):
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            threading.Thread(
                target=lambda p=proc: (p.stdin.write(wav_bytes), p.stdin.close()),
                daemon=True,
            ).start()
            return
        except FileNotFoundError:
            continue
        except Exception:
            break

def _detectar_display_gamescope():
    if os.path.exists("/tmp/.X11-unix/X0"):
        return b":0"
    disp = os.environ.get("DISPLAY")
    return disp.encode("ascii") if disp else b":0"



def _renderizar_banner_x11(titulo, cuerpo, color_hex, prioridad, sfx_clave, cache_key=""):
    global _banner_prioridad_activa
    with _banner_lock:
        _banner_prioridad_activa = prioridad
        _banner_cancelar_ev.clear()
        x11 = None
        dpy = None
        win = 0
        gc = None
        colormap = 0
        fs_titulo = None
        fs_cuerpo = None

        try:
            try:
                locale.setlocale(locale.LC_ALL, "")
            except Exception:
                pass

            x11 = ctypes.cdll.LoadLibrary("libX11.so.6")

            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XDefaultScreen.argtypes = [ctypes.c_void_p]
            x11.XDefaultScreen.restype = ctypes.c_int
            x11.XDisplayWidth.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XDisplayWidth.restype = ctypes.c_int
            x11.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XRootWindow.restype = ctypes.c_ulong
            x11.XDefaultVisual.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XDefaultVisual.restype = ctypes.c_void_p
            x11.XDefaultDepth.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XDefaultDepth.restype = ctypes.c_int
            x11.XConnectionNumber.argtypes = [ctypes.c_void_p]
            x11.XConnectionNumber.restype = ctypes.c_int
            x11.XCreateWindow.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_int,
                ctypes.c_uint, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XSetWindowAttributes)
            ]
            x11.XCreateWindow.restype = ctypes.c_ulong
            x11.XCreateGC.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
            x11.XCreateGC.restype = ctypes.c_void_p
            x11.XSetForeground.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
            x11.XFillRectangle.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
            x11.XDrawRectangle.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]

            x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            x11.XInternAtom.restype = ctypes.c_ulong
            x11.XChangeProperty.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int
            ]
            x11.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]

            x11.XCreateFontSet.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p,
                ctypes.POINTER(ctypes.POINTER(ctypes.c_char_p)),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_char_p),
            ]
            x11.XCreateFontSet.restype = ctypes.c_void_p
            x11.XFreeStringList.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
            x11.XFreeFontSet.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            x11.Xutf8DrawString.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int
            ]

            x11.XCreateImage.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_int,
                ctypes.c_int, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint,
                ctypes.c_int, ctypes.c_int
            ]
            x11.XCreateImage.restype = ctypes.POINTER(_XImage)
            x11.XPutImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(_XImage), ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
            x11.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XFlush.argtypes = [ctypes.c_void_p]
            x11.XPending.argtypes = [ctypes.c_void_p]
            x11.XPending.restype = ctypes.c_int
            x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            x11.XDestroyWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XFreeGC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            dpy = x11.XOpenDisplay(_detectar_display_gamescope())
            if not dpy:
                return

            screen = x11.XDefaultScreen(dpy)
            screen_w = x11.XDisplayWidth(dpy, screen)
            root = x11.XRootWindow(dpy, screen)

            class _XVisualInfo(ctypes.Structure):
                _fields_ = [
                    ("visual", ctypes.c_void_p),
                    ("visualid", ctypes.c_ulong),
                    ("screen", ctypes.c_int),
                    ("depth", ctypes.c_int),
                    ("c_class", ctypes.c_int),
                    ("red_mask", ctypes.c_ulong),
                    ("green_mask", ctypes.c_ulong),
                    ("blue_mask", ctypes.c_ulong),
                    ("colormap_size", ctypes.c_int),
                    ("bits_per_rgb", ctypes.c_int),
                ]

            x11.XMatchVisualInfo.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(_XVisualInfo)]
            x11.XMatchVisualInfo.restype = ctypes.c_int
            x11.XCreateColormap.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int]
            x11.XCreateColormap.restype = ctypes.c_ulong
            x11.XFreeColormap.argtypes = [ctypes.c_void_p, ctypes.c_ulong]

            vinfo = _XVisualInfo()
            if x11.XMatchVisualInfo(dpy, screen, 32, 4, ctypes.byref(vinfo)):
                visual = vinfo.visual
                depth = 32
                colormap = x11.XCreateColormap(dpy, root, visual, 0)
            else:
                visual = x11.XDefaultVisual(dpy, screen)
                depth = x11.XDefaultDepth(dpy, screen)
                colormap = 0

            banner_w = 480
            banner_h = 84
            pos_x = max(16, screen_w - banner_w - 24)
            pos_y = 76
            win_w = screen_w
            win_h = pos_y + banner_h + 10

            bg_pixel = 0xFF1A2029 if depth == 32 else 0x1A2029
            borde_pixel = (0xFF000000 | int(color_hex.lstrip("#"), 16)) if depth == 32 else int(color_hex.lstrip("#"), 16)

            attrs = _XSetWindowAttributes()
            attrs.background_pixel = 0x00000000
            attrs.border_pixel = 0x00000000
            attrs.override_redirect = 1
            attrs.event_mask = 1 << 15
            if colormap:
                attrs.colormap = colormap

            mask = (1 << 1) | (1 << 3) | (1 << 9) | (1 << 11) | ((1 << 13) if colormap else 0)
            win = x11.XCreateWindow(
                dpy, root, 0, 0, win_w, win_h,
                0, depth, 1, visual, mask, ctypes.byref(attrs)
            )
            gc = x11.XCreateGC(dpy, win, 0, None)

            atom_wm_type = x11.XInternAtom(dpy, b"_NET_WM_WINDOW_TYPE", 0)
            atom_notif = x11.XInternAtom(dpy, b"_NET_WM_WINDOW_TYPE_NOTIFICATION", 0)
            atom_atom = x11.XInternAtom(dpy, b"ATOM", 0)
            if atom_wm_type and atom_notif and atom_atom:
                val_notif = struct.pack("L", atom_notif)
                x11.XChangeProperty(dpy, win, atom_wm_type, atom_atom, 32, 0, val_notif, 1)

            atom_gs_overlay = x11.XInternAtom(dpy, b"GAMESCOPE_EXTERNAL_OVERLAY", 0)
            atom_steam_notif = x11.XInternAtom(dpy, b"STEAM_NOTIFICATION", 0)
            atom_cardinal = x11.XInternAtom(dpy, b"CARDINAL", 0)
            if atom_cardinal:
                val_one = struct.pack("I", 1)
                if atom_gs_overlay:
                    x11.XChangeProperty(dpy, win, atom_gs_overlay, atom_cardinal, 32, 0, val_one, 1)
                if atom_steam_notif:
                    x11.XChangeProperty(dpy, win, atom_steam_notif, atom_cardinal, 32, 0, val_one, 1)

            banner_bgra = (
                _asegurar_cache_banner(cache_key, titulo, cuerpo, color_hex)
                if cache_key else _generar_banner_bgra(titulo, cuerpo, color_hex)
            )
            ximg_banner = None
            banner_buf = None
            if banner_bgra and depth >= 24:
                banner_buf = ctypes.create_string_buffer(banner_bgra, len(banner_bgra))
                ximg_banner = x11.XCreateImage(
                    dpy, visual, depth, 2, 0,
                    ctypes.cast(banner_buf, ctypes.c_char_p),
                    banner_w, banner_h, 32, banner_w * 4
                )

            if ximg_banner:
                def _dibujar():
                    x11.XPutImage(dpy, win, gc, ximg_banner, 0, 0, pos_x, pos_y, banner_w, banner_h)
                    x11.XFlush(dpy)
            else:
                def _crear_fontset(patron):
                    for pat in (patron, b"fixed,*"):
                        missing = ctypes.POINTER(ctypes.c_char_p)()
                        n_missing = ctypes.c_int(0)
                        def_str = ctypes.c_char_p()
                        fs = x11.XCreateFontSet(
                            dpy, pat, ctypes.byref(missing), ctypes.byref(n_missing), ctypes.byref(def_str)
                        )
                        if missing:
                            x11.XFreeStringList(missing)
                        if fs:
                            return fs
                    return None

                fs_titulo = _crear_fontset(b"-*-fixed-bold-r-normal--15-*-*-*-*-*-*-*,-*-bold-r-normal--15-*-*-*-*-*-*-*,*")
                fs_cuerpo = _crear_fontset(b"-*-fixed-medium-r-normal--13-*-*-*-*-*-*-*,-*-medium-r-normal--13-*-*-*-*-*-*-*,*")
                txt_titulo = str(titulo).encode("utf-8")
                txt_cuerpo = str(cuerpo).encode("utf-8")
                ximg = None
                img_buf = None
                if ICONO_X11_BGRA_48 and depth >= 24:
                    img_buf = ctypes.create_string_buffer(ICONO_X11_BGRA_48, len(ICONO_X11_BGRA_48))
                    ximg = x11.XCreateImage(
                        dpy, visual, depth, 2, 0,
                        ctypes.cast(img_buf, ctypes.c_char_p), 48, 48, 32, 48 * 4
                    )

                def _dibujar():
                    col_borde_ext = 0xFF334155 if depth == 32 else 0x334155
                    col_txt_t = 0xFFFFFFFF if depth == 32 else 0xFFFFFF
                    col_txt_c = 0xFFCBD5E1 if depth == 32 else 0xCBD5E1
                    x11.XSetForeground(dpy, gc, bg_pixel)
                    x11.XFillRectangle(dpy, win, gc, pos_x, pos_y, banner_w, banner_h)
                    x11.XSetForeground(dpy, gc, borde_pixel)
                    x11.XFillRectangle(dpy, win, gc, pos_x, pos_y, 6, banner_h)
                    x11.XSetForeground(dpy, gc, col_borde_ext)
                    x11.XDrawRectangle(dpy, win, gc, pos_x, pos_y, banner_w - 1, banner_h - 1)
                    if ximg:
                        x11.XPutImage(dpy, win, gc, ximg, 0, 0, pos_x + 18, pos_y + 18, 48, 48)
                    if fs_titulo:
                        x11.XSetForeground(dpy, gc, col_txt_t)
                        x11.Xutf8DrawString(dpy, win, fs_titulo, gc, pos_x + 80, pos_y + 36, txt_titulo, len(txt_titulo))
                    if fs_cuerpo:
                        x11.XSetForeground(dpy, gc, col_txt_c)
                        x11.Xutf8DrawString(dpy, win, fs_cuerpo, gc, pos_x + 80, pos_y + 60, txt_cuerpo, len(txt_cuerpo))
                    x11.XFlush(dpy)

            x11.XMapWindow(dpy, win)
            x11.XRaiseWindow(dpy, win)
            _dibujar()
            _reproducir_sfx_memoria(sfx_clave)

            ev_buf = ctypes.create_string_buffer(192)
            x_fd = x11.XConnectionNumber(dpy)
            fin = time.monotonic() + 5.5
            while time.monotonic() < fin:
                if _banner_cancelar_ev.is_set():
                    break
                while x11.XPending(dpy) > 0:
                    x11.XNextEvent(dpy, ev_buf)
                    if struct.unpack("i", ev_buf.raw[:4])[0] == 12:
                        _dibujar()
                restante = fin - time.monotonic()
                if restante <= 0:
                    break
                select.select([x_fd], [], [], min(0.15, restante))

        except Exception as e:
            print(f"[ALLY-BANNER-ERR] {e}", flush=True)
        finally:
            if dpy:
                if fs_titulo:
                    x11.XFreeFontSet(dpy, fs_titulo)
                if fs_cuerpo:
                    x11.XFreeFontSet(dpy, fs_cuerpo)
                if gc:
                    x11.XFreeGC(dpy, gc)
                if win:
                    x11.XDestroyWindow(dpy, win)
                if colormap:
                    x11.XFreeColormap(dpy, colormap)
                x11.XCloseDisplay(dpy)
            _banner_prioridad_activa = 0


def disparar_banner_steam(titulo, cuerpo, color_hex="#dc2626", prioridad=1, sfx_clave="toast", cache_key=""):
    if prioridad < _banner_prioridad_activa:
        return
    if _banner_prioridad_activa > 0 and prioridad > _banner_prioridad_activa:
        _banner_cancelar_ev.set()
    threading.Thread(
        target=_renderizar_banner_x11,
        args=(titulo, cuerpo, color_hex, prioridad, sfx_clave, cache_key),
        daemon=True,
    ).start()


_ultimo_osd_perfil_seq = None

def _armar_banner_osd_perfil(osd):
    ev = str(osd.get("evento", ""))
    en_ac = bool(osd.get("en_ac", True))
    juego_on = bool(osd.get("juego_activo", False))
    modo_sync = bool(osd.get("modo_sync", True))
    auto_power = bool(osd.get("auto_ac_bat", False))

    prefijo = ""
    if ev == "cable":
        prefijo = f"{TEXTOS_ALERTAS['osd_ac_detected' if en_ac else 'osd_bat_detected']} · "

    if juego_on:
        titulo = f"{prefijo}{TEXTOS_ALERTAS['osd_badge_game']}"
        cuerpo = TEXTOS_ALERTAS["osd_body_game_cable" if ev == "cable" else "osd_body_game_on"]
        return titulo, cuerpo, "#a855f7"

    b_modo = TEXTOS_ALERTAS["osd_badge_sync" if modo_sync else "osd_badge_per_mode"]
    b_pwr = TEXTOS_ALERTAS["osd_badge_auto_power" if auto_power else "osd_badge_sync_power"]
    titulo = f"{prefijo}{b_modo} · {b_pwr}"

    if modo_sync and auto_power:
        k_body = "osd_body_sync_auto"
    elif not modo_sync and auto_power:
        k_body = "osd_body_permode_auto"
    elif modo_sync and not auto_power:
        k_body = "osd_body_sync_syncpower"
    else:
        k_body = "osd_body_permode_syncpower"

    color_borde = "#f5b041" if (auto_power or not modo_sync) else "#38bdf8"
    return titulo, TEXTOS_ALERTAS[k_body], color_borde




async def sincronizar_alertas(targets, en_modo_juego=False):
    global _alerta_termica_previa, _alerta_sueno_enviada, _ultimo_osd_perfil_seq
    if not en_modo_juego:
        _alerta_termica_previa = False
        _alerta_sueno_enviada = False
        _ultimo_osd_perfil_seq = None
        _CACHE_BANNERS_BGRA.clear()
        return

    termica_activa = os.path.exists("/run/ally-native-control/alerta_termica")
    live = _leer_live_state()
    prot_on = bool(live.get("proteccion_termica", True))
    sleep_activo = bool(live.get("sleep_activo", False))
    sleep_restante = int(live.get("sleep_restante_seg", 0))

    if prot_on and "thermal" not in _CACHE_BANNERS_BGRA:
        await asyncio.to_thread(_asegurar_cache_banner, "thermal", TEXTOS_ALERTAS["thermal_title"], TEXTOS_ALERTAS["thermal_body"], "#dc2626")
    elif not prot_on:
        _CACHE_BANNERS_BGRA.pop("thermal", None)

    if sleep_activo:
        es_ap = (str(live.get("sleep_accion", "suspend")) == "poweroff")
        k_slp = "poweroff" if es_ap else "sleep"
        _CACHE_BANNERS_BGRA.pop("sleep" if es_ap else "poweroff", None)
        if k_slp not in _CACHE_BANNERS_BGRA:
            await asyncio.to_thread(_asegurar_cache_banner, k_slp, TEXTOS_ALERTAS[f"{k_slp}_title"], TEXTOS_ALERTAS[f"{k_slp}_body"], "#dc2626" if es_ap else "#1d4ed8")
    else:
        _CACHE_BANNERS_BGRA.pop("sleep", None)
        _CACHE_BANNERS_BGRA.pop("poweroff", None)

    if termica_activa and not _alerta_termica_previa:
        _alerta_termica_previa = True
        if sleep_activo and 0 < sleep_restante <= 60:
            _alerta_sueno_enviada = True
        disparar_banner_steam(TEXTOS_ALERTAS["thermal_title"], TEXTOS_ALERTAS["thermal_body"], "#dc2626", prioridad=2, sfx_clave="toast", cache_key="thermal")
    elif not termica_activa:
        _alerta_termica_previa = False

    if sleep_activo and 0 < sleep_restante <= 60:
        if not _alerta_sueno_enviada:
            _alerta_sueno_enviada = True
            if not termica_activa and _banner_prioridad_activa < 2:
                es_apagar = (str(live.get("sleep_accion", "suspend")) == "poweroff")
                disparar_banner_steam(
                    TEXTOS_ALERTAS["poweroff_title"] if es_apagar else TEXTOS_ALERTAS["sleep_title"],
                    TEXTOS_ALERTAS["poweroff_body"] if es_apagar else TEXTOS_ALERTAS["sleep_body"],
                    "#dc2626" if es_apagar else "#1d4ed8",
                    prioridad=1,
                    sfx_clave="toast",
                    cache_key="poweroff" if es_apagar else "sleep",
                )
    elif not sleep_activo or sleep_restante > 60:
        _alerta_sueno_enviada = False

    osd = live.get("osd_perfil")
    if isinstance(osd, dict):
        seq = int(osd.get("seq", 0))
        if _ultimo_osd_perfil_seq is None:
            _ultimo_osd_perfil_seq = seq
        elif seq > _ultimo_osd_perfil_seq:
            _ultimo_osd_perfil_seq = seq
            if not termica_activa and _banner_prioridad_activa < 1:
                tit_osd, body_osd, col_osd = _armar_banner_osd_perfil(osd)
                disparar_banner_steam(
                    tit_osd,
                    body_osd,
                    col_osd,
                    prioridad=0,
                    sfx_clave="toast",
                )
    elif _ultimo_osd_perfil_seq is None:
        _ultimo_osd_perfil_seq = 0


def detectar_gamescope_activo():
    global _ULTIMO_PID_GAMESCOPE
    if _ULTIMO_PID_GAMESCOPE:
        try:
            with open(f"/proc/{_ULTIMO_PID_GAMESCOPE}/comm", "r") as f:
                if "gamescope" in f.read():
                    return True
        except Exception:
            _ULTIMO_PID_GAMESCOPE = None

    try:
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    with open(f"/proc/{pid}/comm", "r") as f:
                        if "gamescope" in f.read():
                            _ULTIMO_PID_GAMESCOPE = pid
                            return True
                except Exception:
                    continue
    except Exception:
        pass
    return False



async def bucle_principal():
    tareas_activas = {}
    global JUEGO_ACTUAL_ID, JUEGO_ICONO_B64, PUERTO_WS_LOCAL, _tactil_overlay_previo
    servidor_ws_local = await websockets.serve(manejar_cliente_ws_local, "127.0.0.1", 0, max_size=None)
    PUERTO_WS_LOCAL = servidor_ws_local.sockets[0].getsockname()[1]
    print(f"ALLY-BRIDGE WS PRIVADO LISTO EN 127.0.0.1:{PUERTO_WS_LOCAL}", flush=True)
    registrar_log_bridge("OK", f"Puente Steam listo en 127.0.0.1:{PUERTO_WS_LOCAL}")
    actualizar_doctor_bridge(
        forzar=True,
        cef_targets_activos=0,
        targets_inyectados=0,
        clientes_ws_local=0,
        entorno_actual="desktop",
        gamescope_activo=False,
        juego_actual_id="",
    )
    entorno_anterior = None
    entorno_actual = "desktop"
    juego_anterior = ""
    gamescope_anterior = None
    prev_wall = time.time()
    prev_mono = time.monotonic()
    _ultimo_intento_inyect = 0.0

    while True:
        try:
            now_wall = time.time()
            now_mono = time.monotonic()
            if (now_wall - prev_wall) - (now_mono - prev_mono) > 5.0:
                for t_old in list(tareas_activas.values()):
                    t_old.cancel()
                tareas_activas.clear()
                t_esp = time.monotonic()
                while time.monotonic() - t_esp < 10.0:
                    if os.path.exists("/run/ally-native-control.sock"):
                        break
                    await asyncio.sleep(0.2)
                if JUEGO_ACTUAL_ID:
                    await ejecutar_ally_async(["set_juego_activo", JUEGO_ACTUAL_ID], modo="game")
                else:
                    await ejecutar_ally_async(["aplicar_modo", entorno_anterior or "game"], modo=entorno_anterior or "game")
            prev_wall = now_wall
            prev_mono = now_mono

            en_sesion_kde = os.environ.get("XDG_CURRENT_DESKTOP", "").upper() == "KDE"
            gamescope_actual = detectar_gamescope_activo() if not en_sesion_kde else False

            targets = await asyncio.to_thread(obtener_targets)
            await sincronizar_cortina_ws()

            ahora_iny = time.monotonic()
            ids_actuales = set()
            for t in targets:
                title = t.get("title", "")
                tid = t.get("id", "")
                if tid and any(k in title for k in ("QuickAccess", "MainMenu", "Big Picture")):
                    ids_actuales.add(tid)

            entorno_actual = "game" if (ids_actuales or gamescope_actual) else "desktop"

            # Se dispara si cambió el entorno O si acaba de cerrarse la sesión de gamescope
            if entorno_actual != entorno_anterior or (gamescope_anterior is True and not gamescope_actual):
                entorno_anterior = entorno_actual

                if entorno_actual == "desktop":
                    await ejecutar_ally_async(["set_juego_activo", "none"], "desktop")
                    OVERLAY_VISIBLE_POR_TARGET.clear()
                    await sincronizar_tactil_overlay_ws()
                    await asyncio.sleep(1.8)
                    await ejecutar_ally_async(["aplicar_modo", entorno_actual], entorno_actual)
                else:
                    asyncio.create_task(ejecutar_ally_async(["aplicar_modo", entorno_actual], entorno_actual))
                    asyncio.create_task(_sincronizar_huerfanos_bg())

            if entorno_actual == "game" and (ahora_iny - _ULTIMO_MANGO_CHECK) >= 5.0:
                asyncio.create_task(asyncio.to_thread(sincronizar_mangohud_n2))

            for t in targets:
                title = t.get("title", "")
                ws_url = t.get("webSocketDebuggerUrl", "")
                tid = t.get("id", "")
                if not ws_url or not tid:
                    continue
                if tid in ids_actuales:
                    necesita_inyectar = (tid not in TARGETS_INYECTADOS) or (not CLIENTES_WS_LOCAL and (ahora_iny - _ultimo_intento_inyect) >= 4.0)
                    if necesita_inyectar:
                        if tid not in tareas_activas or tareas_activas[tid].done():
                            _ultimo_intento_inyect = ahora_iny
                            tareas_activas[tid] = asyncio.create_task(inyectar_target_oneshot(tid, ws_url))

            juego_actual = await asyncio.to_thread(detectar_appid_en_proc) if entorno_actual == "game" else ""
            await sincronizar_alertas(targets, gamescope_actual or (entorno_actual == "game"))
            if entorno_actual == "game":
                await sincronizar_teclado_virtual_ws(targets, bool(juego_actual))
            else:
                await sincronizar_teclado_virtual_ws(targets, False)
            if juego_actual != juego_anterior:
                juego_anterior = juego_actual
                JUEGO_ACTUAL_ID = juego_actual
                registrar_log_bridge("OK", f"Cambio juego/entorno: {juego_actual or 'ninguno'} ({entorno_actual})")

                async def _aplicar_transicion_juego(_jid=juego_actual, _entorno=entorno_actual):
                    global JUEGO_ICONO_B64, _tactil_overlay_previo
                    await ejecutar_ally_async(["set_juego_activo", _jid or "none"], _entorno)
                    if _jid and _jid != "none":
                        OVERLAY_VISIBLE_POR_TARGET.clear()
                        _tactil_overlay_previo = None
                        await sincronizar_tactil_overlay_ws()
                    st_juego, icono_b64 = await asyncio.gather(
                        asyncio.to_thread(leer_estado_str),
                        asyncio.to_thread(obtener_icono_juego_b64, _jid) if _jid else asyncio.sleep(0, result="")
                    )
                    JUEGO_ICONO_B64 = icono_b64 or ""
                    if st_juego:
                        data_juego = json.loads(st_juego)
                        data_juego["juego_activo_id"] = _jid
                        data_juego["juego_icono_b64"] = JUEGO_ICONO_B64
                        await empujar_estado_ws_local(data_juego)

                asyncio.create_task(_aplicar_transicion_juego())

            for tid in list(tareas_activas.keys()):
                if tid not in ids_actuales or tareas_activas[tid].done():
                    tareas_activas.pop(tid, None)
            TARGETS_INYECTADOS.intersection_update(ids_actuales)

            actualizar_doctor_bridge(
                cef_targets_activos=len(ids_actuales),
                targets_inyectados=len(TARGETS_INYECTADOS),
                clientes_ws_local=len(CLIENTES_WS_LOCAL),
                entorno_actual=str(entorno_actual),
                gamescope_activo=bool(gamescope_actual),
                juego_actual_id=str(juego_actual or ""),
            )

            gamescope_anterior = gamescope_actual
        except Exception as e:
            print(f"[ALLY-BRIDGE ERROR] {e}", flush=True)
            registrar_log_bridge("ERROR", "Excepción en bucle_principal", str(e)[:160])

        await asyncio.sleep(0.2 if entorno_actual == "game" else 1.5)


if __name__ == "__main__":
    try:
        for steam_dir in (
            "~/.local/share/Steam",
            "~/.steam/steam",
            "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
        ):
            cef_flag = os.path.expanduser(f"{steam_dir}/.cef-enable-remote-debugging")
            if os.path.isdir(os.path.dirname(cef_flag)) and not os.path.exists(cef_flag):
                open(cef_flag, "a").close()
    except Exception:
        pass

    try:
        asyncio.run(bucle_principal())
    except KeyboardInterrupt:
        pass
