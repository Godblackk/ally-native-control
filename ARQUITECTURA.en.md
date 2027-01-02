<div align="right">

🌐 **Language / Idioma:** [Español](ARQUITECTURA.md) | **English**

</div>

# 🛠️ Technical Architecture & Design — Ally Native Control

This document details the internal architecture, hardware interfaces, inter-process communication (IPC), and security model of **Ally Native Control** for Linux.

---

### Data Flow & Communication Diagram

```text
+-----------------------------------------------------------------------------+
|                            INTERFACE LAYER (USER)                           |
|                                                                             |
|  +-----------------------------------+   +-------------------------------+  |
|  |       Steam QAM (CEF UI)          |   |   KDE Plasma Plasmoid (QML)   |  |
|  |  - One-Shot Injection (:8080)     |   |  - Runs estado.sh / hist_60s  |  |
|  |  - Ephemeral WebSocket + Token    |   |  - Sends commands via CLI     |  |
|  +-----------------+-----------------+   +-------+---------------+-------+  |
+--------------------|-----------------------------|---------------|----------+
                     |                             |               ^
                     v                             |               | (JSON)
+------------------------------------+             |               |
|  STEAM BRIDGE (ally-steam-bridge)  |-------------+---------------+
|  - Runs estado.sh / reads state    |             |               |
|  - AppID Profiles + In-RAM Audio   |             |               |
|  - On-demand history_60s stream    |             |               |
+--------------------+---------------+             |               |
                     |                             |               |
                     +--------------+--------------+               |
                                    | (Unix Socket + SO_PEERCRED)  |
                                    v                              |
+-----------------------------------------------------------------------------+
|                    HARDWARE & TELEMETRY LAYER (SYSTEM)                      |
|                                                                             |
|  +---------------------------------+     +-------------------------------+  |
|  | Root Daemon (ally-native-ctrl)  |     |          estado.sh            |  |
|  | - TDP, Fans, RGB, S2idle Ctrl   |     |  - Merges 3 sources into JSON:|  |
|  | - Writes RAM (live + hist_60s)  |     |    1. /sys & /proc (live)     |  |
|  +----------------+----------------+     |    2. /etc/ally-native...json |  |
|                   |                      |    3. live_state.json (RAM)   |  |
|                   v                      +-------+---------------+-------+  |
|  +---------------------------------+             |               ^          |
|  |  /run/ally-native-control/      |-------------+               |          |
|  |  live_state + history_60s.json  |   (reads volatile state)    |          |
|  |  + thermal_warn                 |                             |          |
|  +---------------------------------+                             |          |
+-------------------|----------------------------------------------|----------+
                    | (write/control)                              | (read)
                    v                                              |
       [ Hardware ASUS ROG Ally / Ally X / Xbox Ally (sysfs / hwmon) ]
```

---

## 1. General Architecture Overview

The project is split into three decoupled layers to keep memory usage minimal, avoid blocking the graphical interface, and enforce strict privilege separation:

- **Presentation layer:**
  - **KDE Plasma 6 Plasmoid (`main.qml` + `i18n.js`):** Desktop widget for telemetry, TDP, fan curves, and RGB lighting (when supported by the model).
  - **Steam Gaming Mode / QAM (`ally_steam_bridge.py`):** HTML/JS injection via CEF into `QuickAccess` with native controller navigation and custom native X11 notifications (`GAMESCOPE_EXTERNAL_OVERLAY`) with in-memory WAV audio synthesis.
- **Bridge layer (`ally_steam_bridge.py` — `systemd --user`):**
  - Detects Gamescope / Steam Big Picture or KDE Plasma session state.
  - Injects the control section into `QuickAccess` and handles gamepad navigation (`D-Pad`, `A`, `B`, `LB`, `RB`, `Steam` and `QAM` buttons).
  - Reads lightweight telemetry via `estado.sh` and sends commands directly to the `/run/ally-native-control.sock` Unix socket without `sudo`.
- **Privileged hardware daemon (`ally_native_control.py --daemon` — `/etc/ally-native-control/`, `root:root`):**
  - Exposes the `/run/ally-native-control.sock` **Unix Domain Socket** (`root:allycontrol`, `0660` permissions) with strict command allowlisting, concurrency locking (`CMD_LOCK`), and kernel peer credential verification (`SO_PEERCRED` checking `PID`, `UID`, `GID`, and `/proc/<PID>/cmdline` to allow only authorized processes).
  - Runs a **unified background watcher thread (`vigilar_hardware`)** that updates dynamic sensor-based RGB modes (`temp`, `bateria`, `hora`), automatically restores the `80%` battery charge threshold upon unplugging AC power after a temporary `100%` charge, and intercepts external AC plug/unplug or `power-profiles-daemon` overrides to restore both **TDP/power profiles** and **fan curves/speeds**.
  - **Decoupled Fast RAM Telemetry (`bucle_telemetria_ram` + `_RAM_LOCK`):** Runs a dedicated thread every `0.8 s` protected by its own mutex (`_RAM_LOCK`), completely independent from `CMD_LOCK` and the manual grace period (`GRACIA_MANUAL_SEG`). This ensures live sensor telemetry (temperatures, wattage, clocks, and fan RPM) continues updating smoothly in `/run/ally-native-control/live_state.json` even while dragging sliders or applying hardware changes, paired with a QML safety watchdog (`watchdogEstado`) in KDE Plasma to prevent read stalls.
  - Reads and writes `sysfs` attributes (`asus-armoury`, `hwmon`, `cpufreq`, `power_supply`, `i2c_hid_acpi`) and sends 64-byte HID packets via `/dev/hidraw*` for RGB lighting.
  - Atomically persists state in `/etc/ally-native-control.json` and restores settings on `boot` and resume from suspend (`systemd-sleep`).
- **Active Thermal Protection (`≥ 90 °C`):** 
  - Monitors APU temperature in Game Mode / Big Picture whenever `proteccion_termica` is enabled. Upon sustaining `≥ 90 °C` for 3 consecutive ticks, it triggers 2 `EV_FF` pulses, creates `/run/ally-native-control/alerta_termica`, overrides active RGB rings to red breathing, disables `CPU Boost` (`boost: false`), and persistently applies the Turbo fan curve (`[30, 45, 60, 75, 90, 100, 100, 100]`) to the active profile via `guardar_estado_sistema()`. Once cooled to `≤ 83 °C` (or immediately upon any manual adjustment / context switch), it clears the alert and restores previous RGB lighting.
- **Download Mode (Gaming Mode / Big Picture):**
  - Temporarily reduces hardware power draw without overwriting the user's persistent settings: locks the ACPI profile to `low-power`, sets PPT limits to `10W / 15W / 15W`, applies a silent flat fan curve (`[15, 15, 15, 15, 15, 35, 60, 85]`), and turns off joystick RGB LEDs over HID. Dims the display backlight (`amdgpu_bl*`) after `15 s` of inactivity (only when no external monitors are connected, waking immediately upon any touch or `/dev/input/event*` input for quick inspection), inhibits automatic system sleep via `systemd-inhibit` while active downloads are detected across `steamapps` libraries (`downloading/` and `StateFlags`), protects battery health by automatically suspending at `≤ 15 %` on battery, and runs the selected post-download action (**Suspend**, **Shut Down**, or **Do Nothing**) after `60 s` of download inactivity.
- **Sleep / Power-Off Timer & Force Close Game:**
  - Schedules either automatic system **suspend** or **power off** directly from a two-step in-place QAM popover (`30m / 60m / 90m` → `Suspend` / `Power Off` SVG icons, `B` back navigation to the selected duration, blue/red color-coded countdown badge, 1-minute X11 toast warning, and automatic mutual cancellation with **Download Mode**), alongside immediately terminating frozen or unresponsive games in Steam.
- **Hardware Self-Diagnostics & Selective Hot-Recovery (`verificar_salud_hardware` / `reparar_hw`):**
  - Continuously checks the real kernel availability in `sysfs` and `/dev/hidraw*` for the three core subsystems (`tdp`, `fan`, and `rgb`) during `vigilar_hardware()`, publishing `hw_salud` and `hw_incompatible` to `/run/ally-native-control/live_state.json`.
  - **Suspend Immunity (`SUSPENDIENDO_SISTEMA`):** Freezes health tracking as soon as `preparar_hardware_suspension()` runs so resetting `pwm1_enable = 2` or powering down the USB bus never triggers false alerts, resuming cleanly inside `_hilo_restaurar_rgb_wake()`.
  - **Isolated Hot-Recovery:** Exposes the `reparar_hw <tdp|fan|rgb>` command over the Unix socket to restart only the affected subsystem thread (`_hilo_reparar_subsistema`) under mutex protection (`_SALUD_LOCK` / `_RGB_LOCK`), enforcing a `2`-attempt cap (`HW_INTENTOS`) and an `8 s` timeout before escalating `"alerta"` to critical `"error"`.
- **Linux kernel (≥ 6.13) & firmware:** 
  - `/sys/class/firmware-attributes/asus-armoury/`, `/sys/class/hwmon/`, `/dev/hidraw*`, `/sys/bus/i2c/drivers/i2c_hid_acpi/`, and ACPI.

---

## 2. Kernel Interfaces (`ally_native_control.py`)

### 2.1 Model Detection (`detect_hardware`)
* **`RC72LA` / `Ally X` (ROG Ally X) and `RC71L` / `Ally` (ROG Ally Z1 / Z1 Extreme):** TDP range from `7W` to **`25W` on battery** and up to **`30W` on AC power**, dynamic GPU clock cap (`800–2700 MHz` on Z1E / Ally X, `800–2500 MHz` on Z1), with RGB lighting and haptic vibration enabled.
* **`ASUS ROG Xbox Ally` (`RC73YA`, Ryzen Z2 A):** TDP up to `20W` (`24W` Boost), dynamic GPU clock (`400–1800 MHz`); automatically hides RGB and vibration UI sections when the kernel does not expose those HID nodes.
* **`ASUS ROG Xbox Ally X` (`RC73XA`, Ryzen AI Z2 Extreme):** TDP up to `35W`, dynamic GPU clock (`800–2900 MHz`); dynamically adapts the UI based on available kernel HID interfaces.

### 2.2 Power Profiles, TDP, Boost & Battery (`sysfs`)
* **ACPI Profile:** `/sys/firmware/acpi/platform_profile` (`low-power` / `quiet`, `balanced`, `performance`).
* **PPT Limits (`asus-armoury`):**
  * **SPL (Sustained):** `/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value` (`7W–25W` on battery / `7W–30W` on AC power).
  * **SPPT (2-min Boost):** `/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl2_sppt/current_value`
  * **FPPT (10-sec Boost):** `/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl3_fppt/current_value`
* **CPU Turbo Boost:** `/sys/devices/system/cpu/cpufreq/boost` (`1` enabled, `0` disabled).
* **Battery Care (80%):** Dynamic detection at `/sys/class/power_supply/BAT*/charge_control_end_threshold` (`BAT0`, `BATT`, `BAT1`, values `80` or `100`).
* **CPU Multi-Threading (SMT):** `/sys/devices/system/cpu/smt/control` (`on` / `off`).
* **Max GPU Clock (iGPU):** `/sys/class/drm/card*/device/pp_od_clk_voltage` (writes upper clock cap `s 1 <MHz>` + commit `c` within dynamic range `800–2700 MHz`, or automatic reset `r` + `c`).

### 2.3 Thermal Fan Curves (`asus_custom_fan_curve`)
Dynamically locates the `hwmon` node whose `name` attribute matches `asus_custom_fan_curve`:
* **Independent control:** `pwm1` controls the **CPU** fan and `pwm2` controls the **GPU** fan.
* **Supported modes:**
  * `auto`: Disables the manual curve (`pwm1_enable = 2`, `pwm2_enable = 2`), returning control to the firmware.
  * `manual`: Writes a flat 8-point curve (`[pct] * 8`) with `pwmX_enable = 1`. Supports linked percentages (`vincular_fans: true`) or independent values (`cpu_pct` and `gpu_pct`), enabling both channels when finalized to allow individual control or stopping according to the EC.
  * `curva`: Writes 8 `[temperature °C, speed %]` pairs into `pwmX_auto_point1_temp..8` and `pwmX_auto_point1_pwm..8`, writing `pwmX_enable = 1` upon completion.

### 2.4. Direct HID RGB Lighting
Controls the joystick LED rings by writing raw HID packets (`0x5A`, `0xBA`...) directly to `/dev/hidraw*` on the ASUS controller (`0x0b05:0x1abe` / `0x1b4c`), bypassing partial `sysfs` nodes to prevent color conflicts or slider bounce in dynamic modes (`temp`, `bateria`, `hora`).
* **Boot, Suspend & USB Reset Resilience (`_hilo_restaurar_rgb_wake` + `_PREV_RGB_INO`):** On startup, `iniciar_demonio()` clears the RGB tick cache and actively waits for USB `/dev/hidraw*` node enumeration. Upon waking from suspend, `vigilar_hardware()` spawns a dedicated asynchronous thread (`_hilo_restaurar_rgb_wake`) that reloads gyroscope kernel modules, dynamically polls up to `15.0 s` for the Aura endpoint (`:1.2` / `input2`) to reappear in `/dev/hidraw*`, verifies actual HID write success via `escribir_led_rgb()`, and sends staggered confirmations (`0.4 s`, `1.6 s`, and `2.0 s`). Additionally, `vigilar_hardware()` monitors the physical inode of `/sys/class/leds/ally:rgb:joystick_rings` (`_PREV_RGB_INO`) to detect slow USB re-enumerations (`3s–5s`) triggered by the `asus_rog_ally` driver and automatically reapply `pkt_init` along with the active lighting profile across all modes.
* **Hardware detection:** Automatically hides RGB controls on LED-less variants such as the **ROG Xbox Ally / Xbox Ally X**, while keeping the vibration section visible whenever supported by the kernel.
* **Concurrency & Bus Hardening (v1.2.2):** Automatic detection of the valid RGB endpoint (`input2` / `:1.2`) via write verification on `/dev/hidraw*`, MCU wake-up sequence (`\x5AASUS Tech.Inc.`), and mutex locking (`_RGB_LOCK`) to prevent thread contention or controller lockups after sleep/resume cycles.

### 2.5. Haptic Vibration Control (`asus_rog_ally`)
Dynamically detects `/sys/bus/hid/devices/*0B05*/vibration_intensity`:
* **Hardware scaling (`0–64`):** Maps the UI percentage (`10%–100%`, or `0%` when toggled off) onto the MCU's native `0–64` range (`round(pct * 64 / 100)`), writing `<left> <right>` to `vibration_intensity` and committing the change with `1` in `apply_all`.
* **Instant haptic test pulse (`EV_FF`):** When releasing the slider or toggling vibration back on, the daemon triggers a short proportional rumble pulse (`FF_RUMBLE`, `160–180 ms`) directly on Force Feedback `/dev/input/event*` devices so the user feels the exact intensity immediately.

### 2.6. Per-Game Touchscreen Control (`i2c_hid_acpi`)
Dynamically identifies the touch digitizer node under `/sys/bus/i2c/devices/` (`ELAN` / `NVTK` bound to `i2c_hid_acpi`) when the daemon starts:
* **Per-`AppID` Isolation (`perfiles_juegos`):** Allows disabling the touchscreen (`"touchscreen": false`) exclusively for individual games by writing the bus ID to `/sys/bus/i2c/drivers/i2c_hid_acpi/unbind`, preventing accidental touches during gameplay without affecting Desktop Mode or other titles.
* **Ephemeral RAM disablement (`tactil_juego_ram`):** Allows disabling the touchscreen during any active game session without an enabled per-game profile via `/run/ally-native-control/tactil_juego_ram`, automatically deleted when switching or exiting the game.
* **Automatic Re-Enable Rules (Fail-Safe & Virtual Keyboard):** Applies `unbind` immediately upon game launch and automatically runs `bind` when opening the Steam overlay (`QAM` / `MainMenu`), whenever Steam's **Virtual Keyboard (`Layout_*` / `DefaultTheme`)** or **modal text-input dialogs (`Submit / Cancel`)** appear in CEF while typing in-game (polling at `0.12 s` while open for near-instant touch re-lock upon dismissal), when exiting the game, switching to a title without touch lock, or inside `preparar_hardware_suspension()` prior to entering `s2idle`.

---

## 3. Steam Gaming Mode Bridge (`ally_steam_bridge.py`)

### 3.1 One-Shot CEF Injection & Ephemeral Local WebSocket
To avoid keeping a persistent connection open against Chromium's remote debugger (`127.0.0.1:8080`), `ally-steam-bridge.service` decouples injection from ongoing telemetry traffic:
1. **Authenticated Ephemeral WebSocket Server:** Binds a local server on `127.0.0.1` using an OS-assigned dynamic port (`port 0`) secured with an in-memory random session token.
2. **Profile Priority & Single-Shot Evaluation (`Runtime.evaluate`):** When entering Game Mode, asynchronously prioritizes applying the active hardware profile (`aplicar_modo`) before querying `QuickAccess`, executes a single-shot injection with a `4.0 s` anti-flood cooldown embedding initial telemetry (`__ALLY_ESTADO_INICIAL__`), and immediately closes the DevTools session on port `8080`.
3. **Instant Background Pre-Mounting (`0 ms`) & Focus Guard:** Pre-mounts `#ally-center-qam-section` in the background via `MutationObserver` without aborting while the tab is hidden (`document.hidden`), intercepting directional inputs in capture phase (`{ capture: true }` + `stopImmediatePropagation()`) and keeping focus centered with `scrollIntoView({ block: "nearest" })`.

### 3.2 100% Native Controller Navigation
To prevent conflicts with SteamUI's spatial focus system (`GamepadUI`), the injected script implements its own navigation state machine:
* **Selective Event Interception:** While focus stays inside `#ally-center-qam-section`, the bridge intercepts directional and action inputs via `stopPropagation()` to prevent moving underlying SteamUI menus, maintaining post-resume state isolation so Steam and the Ally panel never move simultaneously after waking from sleep. Pressing `B` at the panel root cleanly returns control to Steam's native menu.
* **Level and sub-card navigation:** Allows moving across controls, smoothly adjusting sliders by holding left/right, and switching tabs with `LB` / `RB`.
* **Interactive SVG thermal fan curve graph:** Renders the 8 temperature/speed nodes with a live thermal dot (`estado.temp`), supporting direct touch dragging or per-node gamepad editing, switchable via a persistent native selector (`localStorage`) with the slider view.
* **Per-game isolated profiles (`perfiles_juegos`):** Detects the active Steam `AppID` (ignoring helper launchers such as Rockstar, EA, or Ubisoft to preserve the actual game) and renders a navigable sub-section in the QAM (`A` enters directly onto the safe `ON/OFF` toggle, `B` exits) with a dynamic `Applying...` state tied to real hardware confirmation plus a `1 s` anti-spam guard.
* **Native UI Sound Engine (SFX):** Uses an integrated native audio engine (replacing external player spawns like `pw-play`/`paplay`) to play navigation, toggle, and close sound effects over Steam's audio assets (`deck_ui_*.wav`) with zero latency or extra processes, respecting the persistent mute setting (`sonido_ui`).
* **Hybrid Gamescope Telemetry Customization (`sincronizar_mangohud_n2`):** Non-invasively syncs MangoHud presets in `~/.config/MangoHud/presets.conf` (including Flatpak paths) alongside live Gamescope session config files (`/run/user/<uid>/gamescope.*/mangohud.config` and `MANGOHUD_FILE` environment variables in `/proc`), upgrading only **Level 2** (`horizontal`) with a clean **`FPS`** label (`fps_text=FPS`), real-time CPU & GPU temperatures and power draw (`cpu_power`, `gpu_power`), VRAM usage, total battery wattage (`battery_watt`), and clock (`HH:MM`), while preserving official Levels 1, 3, and 4 and cleanly reverting upon `uninstall.sh`.
* **Desktop Mode Optimization (`sincronizar_alertas`):** Reuses the `en_modo_juego` state passed from the main loop to avoid redundant `gamescope` queries while running in Desktop Mode.

---

## 4. Persistence, Telemetry & `systemd` Services

### 4.1. Atomic State File (`/etc/ally-native-control.json`)
Stores all user preferences via atomic writes (`tempfile` + `os.replace`) to prevent file corruption on unexpected shutdowns:
* Profile mode (`sync_modos` or independent `desktop` / `game` separation via `CLAVES_PERFIL`).
* Power profile, manual TDP (`tdp`, `tdp_manual`, `tdp_boost`), CPU Boost (`boost`), battery charge limit (`bateria_80`), SMT state (`smt`), and GPU clock (`gpu_manual`, `gpu_max`).
* Fan mode (`auto`, `manual`, `curva`), fan linking (`vincular_fans`, `fan_pct`, `cpu_pct`, `gpu_pct`), and the 8 temperature/speed curve points (`curva`).
* RGB configuration (`rgb_modo`, `rgb`, `rgb_brillo`, `rgb_vel`, `rgb_activo`).
* Haptic vibration configuration (`vib_activa`, `vib_vincular`, `vib_izq`, `vib_der`).
* Global UI and safety preferences (`sonido_ui`, `proteccion_termica`).
* **Validated Backup & Restore (`exportar_backup` / `importar_backup`):** Allows exporting `/etc/ally-native-control.json` into the user folder with `0644` permissions and re-importing it after passing strict whitelist validation (`sanitizar_respaldo`, `validar_ruta_usuario` with `SO_PEERCRED` verification, `O_NOFOLLOW` symlink blocking, `512 KB` size cap, and strict physical range/type checks across `CLAVES_PERFIL`, `perfiles_energia_idle`, `CLAVES_JUEGO`, and `MODOS_HW_AURA`), immediately applying the restored state via `restaurar_boot()` and `volcar_estado_vivo_ram()`.
* **3-Tier Profile Priority Hierarchy (`resolver_config_efectiva`):**
  1. **Tier 1 — Per-Game Profile (`perfiles_juego[<AppID>]`):** Top priority whenever a tracked game is running with its profile enabled (`activo: true`), pausing and locking `Auto AC/Bat` and `Sync / Per Mode` controls in the UI.
  2. **Tier 2 — Automatic AC/Battery Profiles (`auto_ac_bat: true` → `perfiles_energia_idle`):** Isolates 4 complete sub-profiles (`desktop.ac`, `desktop.bateria`, `game.ac`, `game.bateria`), honoring `sync_modos` when active and filtering rapid charger plug/unplug events via a `4.0 s` debounce.
  3. **Tier 3 — General Mode Profiles (`auto_ac_bat: false` → `perfiles_modo`):** Applies `perfiles_modo.desktop` or `perfiles_modo.game` regardless of power source.
* **Hot Differential Application (`restaurar_boot(forzar=False)`):** Diffs effective settings against `/run/ally-native-control/live_state.json` in RAM and checks `sysfs` nodes (`ajustar_bateria`, `ajustar_vibracion`) prior to writing, skipping redundant EC writes (`~1.0 s`) and cutting mode/profile transitions down to `~31 ms`, while keeping `forzar=True` for boot and system resume.

### 4.2. `systemd` Services & Power Hooks
* **`ally-native-control.service`:** System-level `systemd` service running as `root` (`Before=shutdown.target`, `TimeoutStopSec=3s`) to manage the Unix socket, monitor AC/thermal state, and reset GPU/fans to auto upon `SIGTERM`.
* **`/etc/systemd/system-sleep/ally-native-control`:** A `systemd-sleep` hook (persistent across immutable systems such as SteamOS and Bazzite) that runs `preparar_hardware_suspension()` prior to suspend (`pre/*`) to re-enable SMT before bringing all physical CPU cores online (`online = 1`), reset `pp_od_clk_voltage` (`r` + `c`) and `pwmX_enable = 2`, re-bind the touchscreen (`i2c_hid_acpi`) if disabled, and unload ROG gyroscope modules (`bmi323_i2c`, `bmi260_i2c`, `inv_icm42600_i2c`) before entering `s2idle`. Upon wakeup (`post/*`), it reloads the modules and sends a `post_resume` notification over `/run/ally-native-control.sock`, cleanly reapplying ACPI profile, fans, TDP, CPU, GPU, and RGB in order.
* **`ally-steam-bridge.service`:** User-level `systemd --user` service bridging the Steam Big Picture QAM with the daemon socket without elevated privileges.
* **Validated Configuration Backup & Restore (`exportar_backup` / `importar_backup`):** Exports `/etc/ally-native-control.json` to a user-owned path (`0644`) and restores it only after passing strict allowlist and range checks (`sanitizar_respaldo`, `_validar_ruta_usuario` with `SO_PEERCRED` ownership verification and symlink blocking, `512 KB` size limit, and strict type/bounds validation across `CLAVES_PERFIL`, `CLAVES_JUEGO`, and `MODOS_HW_AURA`), immediately applying the restored state to hardware via `restaurar_boot()` and `volcar_estado_vivo_ram()`.

---

## 5. Installation, Deployment, and Automation

Both installation and uninstallation are designed to work via double-click `.desktop` launchers or by running `install.sh` / `uninstall.sh`:

1. **Console Authentication:** Running the launcher or script opens a terminal window that prompts for the user password via `sudo` to elevate privileges *(if the user has an empty password / `NP` status on SteamOS, the script automatically sets a temporary password for the session)*.
2. **Console Progress & Feedback:** After confirming the initial prompt and validating permissions in the terminal, the installer displays real-time percentage progress and final status messages directly in the console.
3. **File Deployment:**
   * Installs the QML plasmoid into `~/.local/share/plasma/plasmoids/org.ally.nativecontrol/`.
   * Copies the Python daemon to `/etc/ally-native-control/` with `755` permissions.
   * Creates the dedicated `allycontrol` group, adds the active user to it, removes any legacy `sudoers` rules, and enables the `ally-native-control.service` in `--daemon` mode.
4. **Automatic CEF Enabling (Steam):**
   * Checks for the existence of `~/.steam/steam/.cef-enable-remote-debugging` (and its equivalent paths for Flatpak or `~/.local/share/Steam`). If missing, it creates it automatically to ensure the QAM panel works after restarting Steam or returning to Gaming Mode.
5. **RGB Isolation from External Launchers (`SDL_JOYSTICK_HIDAPI`):**
   * Sets `SDL_JOYSTICK_HIDAPI=0` and `SDL_JOYSTICK_HIDAPI_STEAM=0` in both `~/.config/environment.d/ally-native-control.conf` and via `flatpak override --user` to prevent external applications (Heroic, Wine/Proton games, Electron apps, or Steam) from resetting or turning off the joystick RGB rings through SDL's HIDAPI backend upon launch.
