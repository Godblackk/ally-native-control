<div align="right">

🌐 **Idioma / Language:** **Español** | [English](ARQUITECTURA.en.md)

</div>

# 🛠️ Arquitectura Técnica — Ally Native Control

Este documento describe el diseño interno, los protocolos de comunicación con el hardware y el flujo de servicios en segundo plano de **Ally Native Control**.

---

### Diagrama de Flujo y Comunicación

```text
+-----------------------------------------------------------------------------+
|                           CAPA DE INTERFAZ (USUARIO)                        |
|                                                                             |
|  +-----------------------------------+   +-------------------------------+  |
|  |       Steam QAM (CEF UI)          |   |   Plasmoid KDE Plasma (QML)   |  |
|  |  - Inyección One-Shot (:8080)     |   |  - Ejecuta estado.sh / hist60 |  |
|  |  - WebSocket efímero + Token      |   |  - Envío órdenes vía CLI      |  |
|  +-----------------+-----------------+   +-------+---------------+-------+  |
+--------------------|-----------------------------|---------------|----------+
                     |                             |               ^
                     v                             |               | (JSON)
+------------------------------------+             |               |
|  PUENTE STEAM (ally-steam-bridge)  |-------------+---------------+
|  - Ejecuta estado.sh / lee estado  |             |               |
|  - Perfiles AppID + Audio en RAM   |             |               |
|  - Stream bajo demanda history_60s |             |               |
+--------------------+---------------+             |               |
                     |                             |               |
                     +--------------+--------------+               |
                                    | (Unix Socket + SO_PEERCRED)  |
                                    v                              |
+-----------------------------------------------------------------------------+
|                    CAPA DE HARDWARE Y TELEMETRÍA (SISTEMA)                  |
|                                                                             |
|  +---------------------------------+     +-------------------------------+  |
|  | Demonio Root (ally-native-ctrl) |     |          estado.sh            |  |
|  | - Control TDP, Fans, RGB, S2idle|     |  - Une 3 fuentes en 1 JSON:   |  |
|  | - Escribe RAM (live + hist_60s) |     |    1. /sys y /proc (en vivo)  |  |
|  +----------------+----------------+     |    2. /etc/ally-native...json |  |
|                   |                      |    3. live_state.json (RAM)   |  |
|                   v                      +-------+---------------+-------+  |
|  +---------------------------------+             |               ^          |
|  |  /run/ally-native-control/      |-------------+               |          |
|  |  live_state + history_60s.json  |   (lee estado volátil)      |          |
|  |  + alerta_termica               |                             |          |
|  +---------------------------------+                             |          |
+-------------------|----------------------------------------------|----------+
                    | (escritura/control)                          | (lectura)
                    v                                              |
       [ Hardware ASUS ROG Ally / Ally X / Xbox Ally (sysfs / hwmon) ]

```

---

## 1. Visión General del Sistema

El proyecto está dividido en tres capas desacopladas para garantizar seguridad, bajo consumo de recursos y compatibilidad tanto en **KDE Plasma 6** (Modo Escritorio) como en **SteamOS / Gamescope** (Modo Juego):

- **Capa de presentación:**
  - **Plasmoid KDE Plasma 6 (`main.qml` + `i18n.js`):** Interfaz nativa para escritorio con telemetría, TDP, curvas de ventiladores y RGB (cuando el modelo lo soporta).
  - **Steam Gaming Mode / QAM (`ally_steam_bridge.py`):** Inyección HTML/JS vía CEF en `QuickAccess` con navegación nativa mediante mando y sistema propio de notificaciones nativas X11 (`GAMESCOPE_EXTERNAL_OVERLAY`) con síntesis de audio WAV en memoria.
- **Capa de puente (`ally_steam_bridge.py` — `systemd --user`):**
  - Detecta el estado de Gamescope / Steam Big Picture o KDE Plasma.
  - Inyecta la pestaña en `QuickAccess` y gestiona la navegación con mando (`D-Pad`, `A`, `B`, `LB`, `RB`, botones `Steam` y `QAM`).
  - Lee telemetría ligera mediante `estado.sh` y envía órdenes directamente al socket Unix `/run/ally-native-control.sock` sin `sudo`.
- **Demonio privilegiado de hardware (`ally_native_control.py --daemon` — `/etc/ally-native-control/`, `root:root`):**
  - Expone el **Unix Domain Socket** `/run/ally-native-control.sock` (`root:allycontrol`, permisos `0660`) con validación estricta de comandos mediante lista blanca, bloqueo de concurrencia (`CMD_LOCK`) e inspección de credenciales del kernel (`SO_PEERCRED` verificando `PID`, `UID`, `GID` y `/proc/<PID>/cmdline` para aceptar únicamente procesos autorizados).
  - Incluye un **hilo vigilante unificado (`vigilar_hardware`)** que actualiza los modos RGB dinámicos por sensor (`temp`, `bateria`, `hora`), restaura automáticamente el umbral de batería al `80 %` al desconectar el cargador AC tras usar la carga temporal al `100 %`, e intercepta cambios externos de corriente AC o `power-profiles-daemon` para restaurar tanto el **TDP/perfil** como la **curva/velocidad de ventiladores**.
  - **Telemetría Rápida Desacoplada en RAM (`bucle_telemetria_ram` + `_RAM_LOCK`):** Ejecuta un hilo dedicado cada `0.8 s` protegido con exclusión mutua propia (`_RAM_LOCK`), independiente de `CMD_LOCK` y de la gracia manual (`GRACIA_MANUAL_SEG`). Esto garantiza que las lecturas de sensores (temperaturas, vatios, frecuencias y RPM) sigan actualizándose en tiempo real en `/run/ally-native-control/live_state.json` incluso mientras el usuario arrastra deslizadores o aplica cambios de configuración, respaldado en KDE Plasma por un temporizador de seguridad (`watchdogEstado`) que evita bloqueos de lectura.
  - Lee y escribe atributos en `sysfs` (`asus-armoury`, `hwmon`, `cpufreq`, `power_supply`, `i2c_hid_acpi`) y envía tramas HID de 64 bytes por `/dev/hidraw*` para la iluminación RGB.
  - Persiste la configuración de forma atómica en `/etc/ally-native-control.json` y restaura los ajustes en arranque (`boot`) y al despertar de suspensión (`systemd-sleep`).
- **Protección Térmica Activa (`≥ 90 °C`):** 
  - Monitorea la temperatura de la APU en Modo Juego / Big Picture cuando `proteccion_termica` está habilitada. Al sostener `≥ 90 °C` durante 3 ticks consecutivos, emite 2 pulsos `EV_FF`, activa la bandera `/run/ally-native-control/alerta_termica`, fuerza respiración roja en LEDs encendidos, desactiva `CPU Boost` (`boost: false`) y aplica la curva Turbo (`[30, 45, 60, 75, 90, 100, 100, 100]`) de forma persistente sobre el perfil activo mediante `guardar_estado_sistema()`. Al descender a `≤ 83 °C` (o ante cualquier comando manual / cambio de contexto), limpia la alerta al instante y restaura el estado RGB previo.
- **Modo Descarga (Gaming Mode / Big Picture):** 
  - Reduce temporalmente el consumo de hardware sin sobrescribir la configuración persistente del usuario: fija el perfil ACPI en `low-power`, límites PPT en `10W / 15W / 15W`, curva plana silenciosa (`[15, 15, 15, 15, 15, 35, 60, 85]`) y apaga los LEDs RGB por HID. Oscurece el backlight (`amdgpu_bl*`) tras `15 s` de inactividad (solo si no hay monitores externos conectados, permitiendo despertar al instante ante cualquier entrada táctil o evento `/dev/input/event*` para inspección temporal), bloquea la suspensión automática mediante `systemd-inhibit` mientras detecta descargas activas en bibliotecas `steamapps` (`downloading/` y `StateFlags`), protege la batería suspendiendo automáticamente al alcanzar `≤ 15 %` sin cargador, y ejecuta la acción configurada al finalizar (**Suspender**, **Apagar** o **No hacer nada**) tras `60 s` de inactividad de descarga.
- **Temporizador de Sueño / Apagado (`Sleep Timer`) y Cierre Forzado de Juego:** 
  - Permite programar tanto la **suspensión** como el **apagado** automático de la consola desde un desplegable compacto en dos pasos dentro del QAM (`30m / 60m / 90m` → `Suspender` / `Apagar` con iconos SVG, retorno con `B` al intervalo seleccionado, cuenta atrás diferenciada por color azul/rojo, aviso X11 a 1 minuto y cancelación mutua automática con **Modo Descarga**), además de finalizar de forma inmediata y segura procesos de juegos congelados en Steam.
- **Autodiagnóstico de Hardware y Recuperación Selectiva (`verificar_salud_hardware` / `reparar_hw`):**
  - Evalúa en cada ciclo de `vigilar_hardware()` la presencia real en `sysfs` y `/dev/hidraw*` de los tres subsistemas críticos (`tdp`, `fan` y `rgb`), publicando `hw_salud` y `hw_incompatible` en `/run/ally-native-control/live_state.json`.
  - **Inmunidad en Suspensión (`SUSPENDIENDO_SISTEMA`):** Al ejecutarse `preparar_hardware_suspension()`, se congela el rastreo de salud para evitar falsos positivos mientras el kernel restablece `pwm1_enable = 2` y desconecta el bus USB, reactivándose tras la reanudación en `_hilo_restaurar_rgb_wake()`.
  - **Recuperación Aislada en Caliente:** Expone el comando `reparar_hw <tdp|fan|rgb>` en el socket Unix para relanzar únicamente el hilo del subsistema afectado (`_hilo_reparar_subsistema`) con exclusión mutua (`_SALUD_LOCK` / `_RGB_LOCK`), aplicando un límite de `2` intentos (`HW_INTENTOS`) y timeout de `8 s` antes de escalar el estado de `"alerta"` a `"error"` crítico.
- **Kernel Linux (≥ 6.13) y firmware:** 
  - `/sys/class/firmware-attributes/asus-armoury/`, `/sys/class/hwmon/`, `/dev/hidraw*`, `/sys/bus/i2c/drivers/i2c_hid_acpi/` y ACPI.

---

## 2. Interfaces de Kernel y Hardware (`ally_native_control.py`)

### 2.1. Detección de Modelo (`detectar_hardware`)
* **`RC72LA` / `Ally X` (ROG Ally X) y `RC71L` / `Ally` (ROG Ally Z1 / Z1 Extreme):** Rango TDP de `7W` a **`25W` en batería** y hasta **`30W` conectado a corriente AC**, reloj GPU dinámico (`800–2700 MHz` en Z1E / Ally X, `800–2500 MHz` en Z1) y control RGB + vibración háptica habilitados.
* **ASUS ROG Xbox Ally (`RC73YA`, Ryzen Z2 A):** Rango TDP hasta `20W` (`24W` Boost), reloj GPU dinámico (`400–1800 MHz`); oculta automáticamente las secciones de RGB y vibración cuando el kernel no expone dichos nodos HID.
* **ASUS ROG Xbox Ally X (`RC73XA`, Ryzen AI Z2 Extreme):** Rango TDP hasta `35W`, reloj GPU dinámico (`800–2900 MHz`); adapta automáticamente la interfaz según los nodos HID disponibles en el kernel.

### 2.2. Perfiles de Energía, TDP, Boost y Batería (`sysfs`)
* **Perfil ACPI:** `/sys/firmware/acpi/platform_profile` (`low-power` / `quiet`, `balanced`, `performance`).
* **Límites PPT (`asus-armoury`):**
  * **SPL (Sostenido):** `/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value` (`7W–25W` en batería / `7W–30W` en corriente AC).
  * **SPPT (Boost 2 min):** `/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl2_sppt/current_value`
  * **FPPT (Boost 10 seg):** `/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl3_fppt/current_value`
* **CPU Turbo Boost:** `/sys/devices/system/cpu/cpufreq/boost` (`1` activo, `0` inactivo).
* **Cuidado de Batería (80%):** Detección dinámica en `/sys/class/power_supply/BAT*/charge_control_end_threshold` (`BAT0`, `BATT`, `BAT1`, valores `80` o `100`).
* **Multi-Hilo de CPU (SMT):** `/sys/devices/system/cpu/smt/control` (`on` / `off`).
* **Frecuencia Máxima de GPU (iGPU):** `/sys/class/drm/card*/device/pp_od_clk_voltage` (escritura de límite superior `s 1 <MHz>` + confirmación `c` en rango dinámico `800–2700 MHz`, o restauración automática `r` + `c`).

### 2.3. Curvas Térmicas de Ventiladores (`asus_custom_fan_curve`)
Localiza dinámicamente el nodo `hwmon` cuyo atributo `name` corresponde a `asus_custom_fan_curve`:
* **Control independiente:** `pwm1` controla el ventilador de **CPU** y `pwm2` el de **GPU**.
* **Modos soportados:**
  * `auto`: Deshabilita la curva manual (`pwm1_enable = 2`, `pwm2_enable = 2`) devolviendo el control al firmware.
  * `manual`: Escribe una curva plana de 8 puntos (`[pct] * 8`) con `pwmX_enable = 1`. Soporta porcentajes vinculados (`vincular_fans: true`) o independientes (`cpu_pct` y `gpu_pct`), activando ambos canales al finalizar para permitir el control o detención individual según el EC.
  * `curva`: Escribe 8 pares `(temperatura °C, velocidad %)` en `pwmX_auto_point1_temp`..`8` y `pwmX_auto_point1_pwm`..`8`, escribiendo `pwmX_enable = 1` al finalizar.

### 2.4. Iluminación RGB Directa por HID
Controla los anillos LED de los joysticks escribiendo paquetes HID crudos (`0x5A`, `0xBA`...) directamente en `/dev/hidraw*` sobre el controlador ASUS (`0x0b05:0x1abe` / `0x1b4c`), omitiendo `sysfs` parciales para evitar conflictos con los colores ni rebotes en modos dinámicos (`temp`, `bateria`, `hora`).
* **Resiliencia en arranque, suspensión y reinicios USB (`_hilo_restaurar_rgb_wake` + `_PREV_RGB_INO`):** Al iniciar, `iniciar_demonio()` limpia la caché de ticks RGB y espera activamente la enumeración de los nodos `/dev/hidraw*` del bus USB. Al despertar de suspensión, `vigilar_hardware()` lanza un hilo asíncrono dedicado (`_hilo_restaurar_rgb_wake`) que recarga los controladores del giroscopio, sondea dinámicamente hasta `15.0 s` la reaparición del endpoint Aura (`:1.2` / `input2`) en `/dev/hidraw*`, valida el éxito real de escritura en `escribir_led_rgb()` y envía confirmaciones escalonadas (`0.4 s`, `1.6 s` y `2.0 s`). Complementariamente, `vigilar_hardware()` monitoriza el inodo físico de `/sys/class/leds/ally:rgb:joystick_rings` (`_PREV_RGB_INO`) para detectar re-enumeraciones USB lentas (`3s–5s`) del driver `asus_rog_ally` y reaplicar automáticamente la secuencia `pkt_init` junto con el perfil de iluminación en cualquier modo.
* **Detección de hardware:** Desactiva automáticamente los controles de iluminación en variantes sin LEDs como la **ROG Xbox Ally / Xbox Ally X**, manteniendo visible la sección de vibración si el kernel la soporta.
* **Blindaje y concurrencia (v1.2.2):** Selección automática del endpoint RGB válido (`input2` / `:1.2`) mediante prueba de escritura en `/dev/hidraw*`, secuencia de despertar del MCU (`\x5AASUS Tech.Inc.`) y exclusión mutua con `_RGB_LOCK` para evitar colisiones entre hilos o bloqueos tras suspensiones.

### 2.5. Control de Vibración Háptica (`asus_rog_ally`)
Detecta dinámicamente `/sys/bus/hid/devices/*0B05*/vibration_intensity`:
* **Escalado hardware (`0–64`):** Convierte el porcentaje de la interfaz (`10%–100%`, o `0%` cuando está desactivado) a la escala nativa del MCU (`round(pct * 64 / 100)`), escribiendo `<izq> <der>` en `vibration_intensity` y confirmando el cambio con `1` en `apply_all`.
* **Pulso háptico de prueba (`EV_FF`):** Al soltar el deslizador o reactivar la vibración, el demonio emite un pulso breve proporcional (`FF_RUMBLE`, `160–180 ms`) directamente sobre los dispositivos `/dev/input/event*` con soporte Force Feedback para sentir la potencia real en tiempo real.

### 2.6. Control de Pantalla Táctil por Juego (`i2c_hid_acpi`)
Identifica dinámicamente al iniciar el demonio el nodo del digitalizador táctil en `/sys/bus/i2c/devices/` (`ELAN` / `NVTK` bajo `i2c_hid_acpi`):
* **Aislamiento por `AppID` (`perfiles_juegos`):** Permite desactivar la pantalla táctil (`"touchscreen": false`) de forma exclusiva en juegos individuales mediante escritura en `/sys/bus/i2c/drivers/i2c_hid_acpi/unbind`, evitando toques accidentales durante partidas sin afectar el escritorio ni otros títulos.
* **Desactivación temporal en RAM (`tactil_juego_ram`):** Permite apagar la pantalla táctil durante cualquier partida activa sin perfil de juego habilitado mediante `/run/ally-native-control/tactil_juego_ram`, eliminándose automáticamente al cambiar o cerrar el juego.
* **Reglas de reactivación automática (Fail-safe y Teclado Virtual):** Aplica `unbind` desde el primer fotograma al lanzar el título y ejecuta `bind` automáticamente al abrir el menú rápido (`QAM` / `MainMenu`), al desplegarse el **teclado virtual de Steam (`Layout_*` / `DefaultTheme`)** o sus **diálogos modales de entrada de texto (`Enviar / Cancelar`)** en CEF (con sondeo acelerado de `0.12 s` mientras el teclado está abierto para restaurar el bloqueo al instante tras cerrarlo), al cerrar el título, al cambiar a un juego sin bloqueo táctil o dentro de `preparar_hardware_suspension()` antes de entrar en `s2idle`.

---

## 3. Puente con Steam Gaming Mode (`ally_steam_bridge.py`)

### 3.1. Inyección One-Shot vía CEF y WebSocket Dinámico
Para evitar tráfico constante sobre el depurador remoto de Chromium (`127.0.0.1:8080`), el servicio `ally-steam-bridge.service` separa la inyección del canal de datos:
1. **Servidor WebSocket efímero autenticado:** Levanta un servidor local en `127.0.0.1` sobre un puerto dinámico asignado por el kernel (`puerto 0`) protegido por un token aleatorio de sesión generado en memoria.
2. **Prioridad de perfil e inyección única (`Runtime.evaluate`):** Al entrar en Modo Juego, prioriza de forma asíncrona la aplicación del perfil activo (`aplicar_modo`) antes de consultar `QuickAccess`, ejecuta una inyección única con margen anti-bombardeo (`4.0 s`) incrustando directamente el estado inicial (`__ALLY_ESTADO_INICIAL__`), y cierra inmediatamente la sesión DevTools sobre el puerto `8080`.
3. **Pre-montaje instantáneo (`0 ms`) y blindaje de foco:** Pre-monta el contenedor `#ally-center-qam-section` en segundo plano mediante `MutationObserver` sin bloquearse cuando la pestaña está oculta (`document.hidden`), interceptando eventos direccionales en fase de captura (`{ capture: true }` + `stopImmediatePropagation()`) y manteniendo el scroll centrado con `scrollIntoView({ block: "nearest" })`.

### 3.2. Navegación 100 % Nativa con Mando
Para evitar conflictos con el sistema de foco espacial de SteamUI (`GamepadUI`), el script inyectado implementa su propia máquina de estados de navegación:
* **Interceptación selectiva de eventos:** Mientras el foco reside dentro de `#ally-center-qam-section`, el bridge intercepta las acciones direccionales y de activación mediante `stopPropagation()` para evitar mover los menús subyacentes de SteamUI, manteniendo aislamiento de estado tras reanudación (`post-resume`) para impedir desplazamientos simultáneos después de suspender. Al pulsar `B` en el nivel raíz del panel, devuelve el control limpio al menú nativo de Steam.
* **Navegación por niveles y subtarjetas:** Permite desplazarse entre controles, ajustar sliders de forma continua manteniendo pulsada izquierda/derecha y cambiar de pestaña con `LB` / `RB`.
* **Gráfica interactiva SVG de curva térmica:** Renderiza en tiempo real los 8 puntos de temperatura/velocidad con indicador térmico activo (`estado.temp`), permitiendo arrastrar nodos por pantalla táctil o editarlos punto por punto con el mando, alternando mediante selector nativo persistente (`localStorage`) con la vista de deslizadores.
* **Perfiles aislados por juego (`perfiles_juegos`):** Detecta el `AppID` activo de Steam (ignorando launchers auxiliares como Rockstar, EA o Ubisoft para conservar el juego real) y muestra una subsección navegable en el QAM (`A` entra directo al interruptor seguro `ON/OFF`, `B` sale) con indicador dinámico `Aplicando...` ligado a la confirmación real del hardware más un margen anti-spam de `1 s`.
* **Motor de sonidos nativos de interfaz (SFX):** Utiliza un motor de audio nativo integrado (reemplazando el lanzamiento de reproductores externos como `pw-play`/`paplay`) para reproducir sin latencia ni procesos secundarios los efectos de navegación, activación y cierre sobre los recursos de sonido de Steam (`deck_ui_*.wav`), respetando la preferencia persistente de silencio (`sonido_ui`).
* **Personalización Híbrida de Telemetría Gamescope (`sincronizar_mangohud_n2`):** Sincroniza de forma no invasiva los perfiles de MangoHud en `~/.config/MangoHud/presets.conf` (y rutas Flatpak) junto con los archivos temporales de sesión de Gamescope (`/run/user/<uid>/gamescope.*/mangohud.config` y variables `MANGOHUD_FILE` en `/proc`), enriqueciendo únicamente el **Nivel 2** (`horizontal`) con etiqueta limpia **`FPS`** (`fps_text=FPS`), temperaturas y consumo eléctrico en vatios (`cpu_power`, `gpu_power`) de CPU y GPU, uso de VRAM, consumo total de batería (`battery_watt`) y reloj (`HH:MM`), mientras preserva intactos los niveles 1, 3 y 4 y se elimina limpiamente en `uninstall.sh`.
* **Optimización en Modo Escritorio (`sincronizar_alertas`):** Reutiliza el estado `en_modo_juego` proporcionado por el bucle principal para evitar consultas redundantes a `gamescope` mientras se opera en escritorio.

---

## 4. Persistencia, Telemetría y Servicios `systemd`

### 4.1. Archivo de Estado Atómico (`/etc/ally-native-control.json`)
Guarda todas las preferencias del usuario mediante escritura atómica (`tempfile` + `os.replace`) para evitar corrupción ante apagados repentinos:
* Modo de perfil (`sync_modos` o separación independiente `desktop` / `game` mediante `CLAVES_PERFIL`).
* Perfil energético, TDP manual (`tdp`, `tdp_manual`, `tdp_boost`), CPU Boost (`boost`), límite de carga de batería (`bateria_80`), estado SMT (`smt`) y reloj de GPU (`gpu_manual`, `gpu_max`).
* Modo de ventilación (`auto`, `manual`, `curva`), vinculación de ventiladores (`vincular_fans`, `fan_pct`, `cpu_pct`, `gpu_pct`) y los 8 puntos de temperatura/velocidad (`curva`).
* Configuración RGB (`rgb_modo`, `rgb`, `rgb_brillo`, `rgb_vel`, `rgb_activo`).
* Configuración de vibración háptica (`vib_activa`, `vib_vincular`, `vib_izq`, `vib_der`).
* Preferencias globales de interfaz y seguridad (`sonido_ui`, `proteccion_termica`).
* **Respaldo y Restauración Validada (`exportar_backup` / `importar_backup`):** Permite exportar `/etc/ally-native-control.json` hacia la carpeta de usuario con permisos `0644` y reimportarlo tras superar una validación estricta por lista blanca (`sanitizar_respaldo`, `_validar_ruta_usuario` con verificación `SO_PEERCRED` y bloqueo `O_NOFOLLOW` de enlaces simbólicos, tope de `512 KB`, y verificación estricta de rangos físicos y tipos en `CLAVES_PERFIL`, `CLAVES_JUEGO` y `MODOS_HW_AURA`), aplicando inmediatamente el estado restaurado mediante `restaurar_boot()` y `volcar_estado_vivo_ram()`.
* **Jerarquía de Perfiles en 3 Niveles (`resolver_config_efectiva`):**
  1. **Nivel 1 — Perfil por Juego (`perfiles_juego[<AppID>]`):** Prioridad absoluta mientras el juego esté en ejecución y tenga su perfil activado (`activo: true`), pausando y bloqueando en interfaz los conmutadores `Auto AC/Bat` y `Sync / Por Modo`.
  2. **Nivel 2 — Perfiles Automáticos AC/Batería (`auto_ac_bat: true` → `perfiles_energia_idle`):** Aísla 4 sub-perfiles completos (`desktop.ac`, `desktop.bateria`, `game.ac`, `game.bateria`) respetando `sync_modos` cuando está habilitado y filtrando cambios rápidos del cargador mediante *debounce* (`4.0 s`).
  3. **Nivel 3 — Perfiles Generales (`auto_ac_bat: false` → `perfiles_modo`):** Aplica `perfiles_modo.desktop` o `perfiles_modo.game` sin distinción de fuente de energía.
* **Aplicación Diferencial en Caliente (`restaurar_boot(forzar=False)`):** Compara la configuración efectiva contra `/run/ally-native-control/live_state.json` en RAM e inspecciona los nodos `sysfs` (`ajustar_bateria`, `ajustar_vibracion`) antes de escribir, evitando reescrituras redundantes en el EC (`~1.0 s`) y reduciendo las transiciones de modo/perfil a `~31 ms`, reservando `forzar=True` para arranque y despertar de suspensión (`resume`).

### 4.2. Servicios `systemd` y Hooks de Energía
* **`ally-native-control.service`:** Servicio `systemd` que corre como `root` con `Before=shutdown.target` y `TimeoutStopSec=3s` para gestionar el socket Unix, monitorear el cargador y temperatura, y restablecer GPU/ventiladores en automático al recibir `SIGTERM`.
* **`/etc/systemd/system-sleep/ally-native-control`:** Hook de `systemd-sleep` (persistente en sistemas inmutables como SteamOS y Bazzite) que antes de suspender (`pre/*`) ejecuta `preparar_hardware_suspension()` para reactivar SMT antes de encender todos los núcleos físicos (`online = 1`), restablecer `pp_od_clk_voltage` (`r` + `c`) y `pwmX_enable = 2`, re-enlazar la pantalla táctil (`i2c_hid_acpi`) si estaba desactivada y descargar los módulos del giroscopio (`bmi323_i2c`, `bmi260_i2c`, `inv_icm42600_i2c`) antes de entrar en `s2idle`. Al despertar (`post/*`), recarga los módulos y notifica `post_resume` por el socket Unix (`/run/ally-native-control.sock`) reaplicando de forma ordenada perfil ACPI, ventiladores, TDP, CPU, GPU y RGB.
* **`ally-steam-bridge.service`:** Servicio `systemd --user` que conecta el QAM de Steam Big Picture con el socket del demonio sin requerir privilegios elevados.

---

## 5. Instalación, Despliegue y Automatización

Tanto la instalación como la desinstalación están diseñadas para funcionar mediante archivos `.desktop` de doble clic o ejecutando `install.sh` / `uninstall.sh`:

1. **Autenticación por Consola:** Al ejecutar el lanzador o script, se abre una terminal que solicita la contraseña de usuario mediante `sudo` para elevar privilegios *(si el usuario tiene contraseña vacía / estado `NP` en SteamOS, el script configura una contraseña temporal automática para la sesión)*.
2. **Progreso y Retroalimentación en Consola:** Tras confirmar el cuadro inicial y validar los permisos en la terminal, el instalador muestra el avance porcentual en tiempo real y los mensajes de estado final directamente en la consola.
3. **Despliegue de Archivos:**
   * Instala el plasmoide QML en `~/.local/share/plasma/plasmoids/org.ally.nativecontrol/`.
   * Copia el daemon de Python en `/etc/ally-native-control/` con permisos `755`.
   * Crea el grupo dedicado `allycontrol`, añade al usuario activo, elimina cualquier regla heredada de `sudoers` y habilita el servicio `ally-native-control.service` en modo `--daemon`.
4. **Habilitación automática de CEF (Steam):**
   * Verifica la existencia del archivo `~/.steam/steam/.cef-enable-remote-debugging` (y sus rutas equivalentes en Flatpak o `~/.local/share/Steam`). Si no existe, lo crea automáticamente para garantizar que el panel QAM funcione tras reiniciar Steam o volver al Modo Juego.
5. **Aislamiento RGB frente a Launchers Externos (`SDL_JOYSTICK_HIDAPI`):**
   * Configura `SDL_JOYSTICK_HIDAPI=0` y `SDL_JOYSTICK_HIDAPI_STEAM=0` tanto en `~/.config/environment.d/ally-native-control.conf` como mediante `flatpak override --user` para evitar que aplicaciones externas (Heroic, juegos bajo Wine/Proton, Electron o Steam) reinicien o apaguen los aros RGB mediante el backend HIDAPI de SDL al iniciarse.
