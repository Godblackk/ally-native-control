<div align="right">
  <a href="README.md">🇪🇸 Español</a>
</div>

<div align="center">
  <img src="org.ally.nativecontrol/contents/icons/logo-ally.png" alt="Ally Native Control Logo" width="120"/>
  <h1>Ally Native Control</h1>
  <p><b>Native, lightweight, and unified control center for ASUS ROG Ally (Z1 / Z1 Extreme / Ally X / Xbox Ally) on KDE Plasma 6 and Game Mode (SteamOS / Bazzite / CachyOS).</b></p>

  ![Plasma 6](https://img.shields.io/badge/KDE-Plasma%206-1d99f3?style=flat-square&logo=kde)
  ![Hardware](https://img.shields.io/badge/Hardware-ASUS%20ROG%20Ally%20%2F%20Ally%20X%20%2F%20Xbox%20Ally-ff0033?style=flat-square&logo=asus)
  ![License](https://img.shields.io/badge/License-GPLv3-green?style=flat-square)
  ![Languages](https://img.shields.io/badge/Languages-ES%20%7C%20EN%20%7C%20PT%20%7C%20FR%20%7C%20DE%20%7C%20JA%20%7C%20ZH-orange?style=flat-square)

</div>

---

## 📖 Description

**Ally Native Control** is a native widget written in QML and Python, specifically designed to replace heavy tools or fragmented interfaces on Linux. It allows you to manage power profiles, custom fan curves, RGB lighting, haptic vibration intensity, and battery charge limits—both from the system tray in **Desktop Mode** and directly from the Quick Access Menu in **Game Mode (Steam Big Picture / Gamepad UI)**—using official Linux kernel interfaces (`asus-armoury` / `asus-nb-wmi` / `asus_rog_ally`).

---

### 📸 Screenshots

### 🎮 Gaming Mode (Native QAM Integration)

<div align="center">
<table>
  <tr>
    <td align="center"><b>Power, TDP & GPU</b></td>
    <td align="center"><b>Fans</b></td>
    <td align="center"><b>RGB & Vibration</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-tdp-manual.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perso-todo.png" width="230"></td>
    <td><img src="docs/capturas/game-rgb-fijo.png" width="230"></td>
  </tr>
</table>
</div>

<details>
<summary><b>📂 View more Game Mode screenshots (9 additional images)</b></summary>
<br>
<div align="center">
<table>
  <tr>
    <td align="center"><b>Power Profiles</b></td>
    <td align="center"><b>Per-Game Profiles</b></td>
    <td align="center"><b>Fans (Modes)</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-tdp-perfiles.png" width="230"></td>
    <td><img src="docs/capturas/game-tdp-perfil-game.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perfiles.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>Linked Fans</b></td>
    <td align="center"><b>Dual Fans</b></td>
    <td align="center"><b>Fans by Sliders</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-venti-perfiles-unico.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perfiles-dual.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perso-cascada.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>RGB Effects</b></td>
    <td align="center"><b>RGB Sensors</b></td>
    <td align="center"><b>BIOS Mode</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-rgb-efecto.png" width="230"></td>
    <td><img src="docs/capturas/game-rgb-sensor.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perfiles-bios.png" width="230"></td>
  </tr>
</table>
</div>
</details>

### 🖥️ Desktop Mode (KDE Plasma 6 Widget)

<div align="center">
<table>
  <tr>
    <td align="center"><b>Power, TDP & GPU</b></td>
    <td align="center"><b>Fans</b></td>
    <td align="center"><b>RGB & Vibration</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-tdp-manual.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-curva.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-fijo.png" width="230"></td>
  </tr>
</table>
</div>

<details>
<summary><b>📂 View more Desktop Mode screenshots (12 additional images)</b></summary>
<br>
<div align="center">
<table>
  <tr>
    <td align="center"><b>TDP Profiles</b></td>
    <td align="center"><b>Fans (BIOS)</b></td>
    <td align="center"><b>Curve (Sliders)</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-tdp-perfiles.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-bios.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-desliz.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>Linked Fans</b></td>
    <td align="center"><b>Dual Fans</b></td>
    <td align="center"><b>RGB Modes</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-venti-perfil-solo.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-perfil-dual.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-modos.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>RGB Breathing</b></td>
    <td align="center"><b>RGB Cycle</b></td>
    <td align="center"><b>RGB Temp Sensor</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-rgb-respi.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-ciclo.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-temp.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>RGB Off</b></td>
    <td align="center"><b>Automatic Profile</b></td>
    <td align="center"><b>Manual Profile</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-rgb-off.png" width="230"></td>
    <td><img src="docs/capturas/kde-tdp-auto.png" width="230"></td>
    <td><img src="docs/capturas/kde-tdp-gpu-manual.png" width="230"></td>
  </tr>
</table>
</div>
</details>

---

## ✨ Key Features

* **⚡ Granular TDP Control (SPL, SPPT & FPPT):**
  * **Quick Profiles:** Quiet (13W), Balanced (17W), and Performance (25W / 30W plugged in, 35W on ROG Xbox Ally X).
  * **Custom Mode (Manual):** Independent adjustment of sustained power (**SPL**), short boost (**SPPT**), and maximum boost (**FPPT**) in 1W steps (from 7W to 30W, up to 35W on ROG Xbox Ally X).
  * **CPU Boost:** Instant toggle for *CPU Turbo Boost*.
  * **Multi-Threading Control (SMT):** Hot-toggle CPU logical threads (*Simultaneous Multithreading*) to optimize latency-sensitive games or save power.
  * **Max GPU Clock (iGPU):** Automatic mode or manual upper clock limit for the integrated graphics (`pp_od_clk_voltage`, from 800 MHz to 2700 MHz in 100 MHz steps) in both Desktop and Game Mode.
  * **Smart Mode Sync (`🔗 Sync` / `🔒 Per Mode`):** Real-time bidirectional sync of power profiles, TDP, GPU, SMT, fans, and RGB between Desktop and Game Mode (**unified blue border**), or independent settings per environment (**separated yellow border**).
  * **Automatic AC / Battery Profiles (`🔌 AC` / `🔋 BAT`):** Automatically separates your settings between **AC power (`AC`)** and **battery (`BAT`)** across both Desktop and Game Mode (`4` isolated sub-profiles under `perfiles_energia_idle`), switching seamlessly upon plugging/unplugging the charger (with a `4 s` anti-bounce filter) while enforcing a strict 3-tier priority hierarchy: **Per-Game Profile > Auto AC/Bat > Per Mode / Sync**.
* **🎮 Native Game Mode Integration (Steam CEF + X11 Overlay):**
  * Seamlessly integrated into the Quick Access Menu (QAM) inside Steam Big Picture / Game Mode.
  * **Native X11 Notifications:** Visual and sound alerts (in-memory WAV synthesis with priority queuing) are rendered directly over Gamescope via native X11 windows without relying on internal SteamUI notifications *(note: while displaying an alert for ~4.5 s, Gamescope temporarily hides MangoHud telemetry as both share the `GAMESCOPE_EXTERNAL_OVERLAY` layer)*.
  * Full controller navigation using either the built-in handheld controls or external gamepads.
  * **Instant QAM Mounting (`0 ms`) & Zero-Flicker Telemetry:** Background pre-mounting inside the QAM with single-shot injection, an authenticated ephemeral local WebSocket, and embedded initial hardware state from the very first frame.
* **🎮 Isolated Per-Game Profiles (`perfiles_juego`):**
  * Automatically detects the active Steam game (ignoring auxiliary launchers such as Rockstar, EA, or Ubisoft) and saves independent settings for TDP, CPU, GPU, fans, RGB, haptics, and **touchscreen disablement (`i2c_hid_acpi`)** from game launch, automatically re-enabling touch when opening Quick Access, the **Steam virtual keyboard**, or modal text dialogs.
  * Also allows disabling the touchscreen **temporarily in RAM** during any active game session without creating or enabling a per-game profile, automatically restoring it on game exit.
  * Safe QAM sub-section (`A` jumps directly to the `ON/OFF` switch, `B` exits) with a dynamic `Applying...` indicator tied to real hardware confirmation plus a `1 s` anti-spam buffer.
* **🔊 Native UI Sound Effects (Steam Deck UI):**
    * Instantly plays official Steam Big Picture sound effects when navigating, switching tabs, adjusting sliders, or reaching limits, featuring a quick persistent global mute button (`sonido_ui`) that survives reboots, shutdowns, and suspend cycles, powered by a new native audio engine without external processes for instant feedback.
* **❄️ Custom Fan Curves:**
  * Interactive 8-point temperature/speed curve graph (`pwm1_auto_point*`) with live thermal indicator, touch and gamepad editing, switchable slider view, and presets (Silent, Balanced, Turbo) in both Desktop and Game Mode.
* **🌈 RGB Lighting & Haptic Vibration:**
  * Direct control over joystick LEDs (Static, Breathing, Color Cycle, Rainbow, Temperature/Battery/Time sensors, and Off) with color picker, brightness, and speed adjustment.
  * **Vibration Intensity Control (`10%–100%` + ON/OFF):** Hardware MCU gain adjustment (`vibration_intensity` + `apply_all`) with an instant haptic test pulse (`EV_FF` / `FF_RUMBLE`) when releasing the slider, fully synced between Desktop and Game Mode.
* **🔋 Battery Health & Real-Time Monitoring:**
  * Charge limit set to **80%** (Battery Care), permanent **100%**, or **Temporary 100% Charge (Travel Mode)** with an inline QAM status notice that charges to 100% once and automatically restores 80% battery care when unplugged.
  * **Smooth, Decoupled Real-Time Telemetry (`0.8 s`):** Live CPU and GPU utilization (`%`) and frequencies in GHz, APU temperature with dynamic RGB matching, fan RPM, APU power draw, and battery status read directly from RAM without stalling while dragging sliders, alongside full support for up to **35W** profiles on **ROG Xbox Ally X**.
  * **Live 60-Second Telemetry Graphs on Desktop & QAM:** Clicking or pressing `A` on the telemetry card in both **KDE Plasma** and the **Game Mode QAM** opens a 3-tab floating popover with full modal gamepad navigation (`LB` / `RB` tab switching and `B` close): **Thermal / W** (APU temperature + APU power draw overlaid with live battery wattage for `-W` yellow discharge and `+W` cyan charging), **CPU / GPU** (real-time processor and graphics utilization), and **RAM / VRAM** (system memory and dedicated VRAM usage in GB), backed by an in-RAM ring buffer (`/run/ally-native-control/history_60s.json`) with **zero overhead** when closed.
* **📊 Enhanced Game Mode Telemetry (MangoHud Level 2):**
  * Automatically upgrades Gamescope's Level 2 performance overlay with a clean **`FPS`** label, **real-time CPU & GPU temperatures and power draw (`W`), VRAM usage, total battery wattage (`W`), and system clock (`HH:MM`)** alongside the frametime graph, while preserving official Levels 1, 3, and 4 and cleanly reverting upon uninstallation.
  * **Unified Thermal RGB Synchronization:** APU temperature readouts, RGB preview dots, and physical joystick LEDs share the exact same temperature thresholds and hysteresis (`48/46 °C`, `65/63 °C`, `75/73 °C`, `85/83 °C`, `90/88 °C`) across Desktop and Game Mode.
* **🌐 Automatic Multi-Language Support:**
  * Automatically detects your system language and adapts both the Desktop and Game Mode interfaces into **Spanish, English, Portuguese, French, German, Japanese, and Simplified Chinese** *(defaulting to **English** for any other language)*.
* **🔒 `sudo`-less Background Daemon & Smart Protection:**
  * **Instant Response & `SO_PEERCRED` Hardening (`Unix Domain Socket`):** Direct in-memory IPC (`< 1 ms`) via a dedicated `allycontrol` group with kernel peer credential validation (`PID`, `UID`, `GID`, and process command line), without spawning `sudo` on every slider change.
  * **AC Charger & System Profile Persistence:** Automatically detects AC plug/unplug events or external ACPI profile overrides and immediately restores both your **TDP limit** and **custom fan curve/speed**.
  * **Hardened `s2idle` Suspend, Shutdown (`SIGTERM`) & Adaptive Boot:** Safely unloads gyroscope modules (`bmi323_i2c` / `bmi260_i2c` / `inv_icm42600_i2c`) prior to suspend to prevent I2C bus lockups when moving the device, dynamically detects RGB USB re-enumerations upon wakeup (`_PREV_RGB_INO`), and resets manual GPU caps and fans on shutdown (`Before=shutdown.target`).
* **🛡️ Active Thermal Protection (`≥ 90 °C`):** 
  * Dedicated global toggle in the Game Mode QAM (grouped alongside the UI sound control) that monitors APU temperature in real time. If temperature reaches or exceeds **90 °C** for 3 seconds, it triggers **2 short haptic pulses**, flashes the **shield icon in red**, temporarily sets active joystick RGB rings to **fast red breathing**, **disables CPU Boost**, and switches the active profile (per-game, general, or both when *Synced*) to the **Turbo fan curve**, restoring RGB lighting once cooled to **≤ 83 °C** or yielding control immediately (`0 ms`) upon any manual adjustment.
* **📥 Download Mode (Game Mode):**
  * Ultra-low-power mode built for downloading Steam games quietly without screen wear: sets TDP to **10W / 15W / 15W**, enables a silent flat fan curve, and turns off joystick RGB LEDs without altering your saved profiles.
  * Dims the display after **15 seconds** of inactivity (when no external monitors are connected) and wakes immediately on touch or button press so you can check progress.
  * Automatically detects when Steam finishes downloading (with a 60-second grace period), protects battery life by suspending at **15%** when unplugged, and lets you choose the final action: **Suspend**, **Shut Down**, or **Do Nothing**.
* **⏳ Sleep Timer & Force Close Game:**
  * **Sleep / Power-Off Timer:** Schedule either automatic system **suspend** or **power off** directly from the QAM via a two-step popover (`30m / 60m / 90m` → `Suspend` / `Power Off`), featuring a blue/red color-coded countdown, a 1-minute visual warning, and automatic mutual cancellation with Download Mode.
  * **Force Close Game:** Quickly and safely terminate frozen or unresponsive games in Steam without leaving Game Mode.
* **🩺 Hardware Self-Diagnostics & Hot-Repair (`TDP`, `Fans`, `RGB`):**
  * Passively monitors the availability of each kernel subsystem (`asus-armoury`, `asus_custom_fan_curve`, and the HID RGB/vibration endpoint) with zero extra battery overhead in both **Desktop Mode** and **Game Mode (QAM)**.
  * **Non-Intrusive Floating Popover:** If a subsystem stalls after waking from sleep or a system update, a compact status dot appears beside the header (`⚡ Ally X Native Control`), opening an overlay popover with individual subsystem status icons so you can **hot-restart only the affected thread** in one tap without restarting the entire daemon or interrupting thermal control.
  * **Suspend Guard & Error Escalation:** Suppresses false alerts while entering sleep (`SUSPENDIENDO_SISTEMA`), allows up to **2 recovery attempts** with an `8 s` timeout, and switches to a critical red prompt (**"Restart system"**) if the MCU USB controller requires a full reboot.
* **💾 Configuration Backup & Restore (Export / Import):**
  * **One-Click Export & Import (KDE Plasma):** Compact backup button (`💾`) in the desktop widget status bar with inline options to export your entire configuration to a `.json` file or restore it live with instant visual confirmation.
  * **Strict Schema & Security Validation (`SO_PEERCRED`):** Before applying changes live to hardware, the daemon verifies file ownership (`UID`), blocks symlinks and protected system paths, enforces a `512 KB` size cap, and strictly validates types and safe ranges for TDP, GPU clocks, fan curves, RGB modes, and per-game profiles (`perfiles_juego`), rejecting corrupted or tampered files without touching your active configuration.

---

### 🎨 Quick Guide to Icons & Color Coding (KDE Plasma & Gamescope)

Both the top bar in the **KDE Plasma 6** widget and the header pills in the **Game Mode QAM** share a unified color and icon language so you always know which profile is actively controlling the hardware:

| Indicator / Combination | Border Color | Meaning |
| :--- | :--- | :--- |
| **`🔗 Sync`** | **Blue** (`#38bdf8` / `#66c0f4`) | **Unified Environment Mode:** Desktop and Game Mode share the exact same settings. |
| **`🔒 Per Mode`** | **Yellow** (`#f5b041`) | **Separated Modes:** Desktop and Game Mode maintain independent configurations. |
| **`🔌 AC` / `🔋 BAT`** *(Blue Border)* | **Blue** (`#38bdf8` / `#66c0f4`) | **`Auto AC/Bat` Off:** Uses a single general profile regardless of whether the handheld is plugged in or on battery. |
| **`🔌 AC` / `🔋 BAT`** *(Yellow Border)* | **Yellow** (`#f5b041`) | **`Auto AC/Bat` On:** Automatically switches between dedicated **AC Power (`AC`)** and **Battery (`BAT`)** sub-profiles. |
| **`🎮🔌` / `🎮🔋`** *(Gamescope only)* | **Purple** (`#a855f7`) | **Per-Game Profile Active:** Holds top priority over `Auto AC/Bat` and `Sync / Per Mode`. The second icon shows whether the active game is running on **AC power (`🔌`)** or **battery (`🔋`)**. |
| **`⏳`** *(Gamescope only)* | Dynamic | **Applying to Hardware:** The root daemon is committing the profile transition (with built-in anti-spam lock). |

---

## 🛠️ Prerequisites

* **Hardware:** ASUS ROG Ally (RC71L), ROG Ally X (RC72LA), or ROG Xbox Ally / Ally X (2025).
* **Desktop Environment:** KDE Plasma 6.0 or higher.
* **Linux Kernel:** Version `6.10+` recommended (with `asus-armoury` or `asus-nb-wmi` support).
* **System dependencies:** `python3`, `python-websockets`, `systemd`, and `zenity` *(optional; automatically falls back to terminal output)*.
* **Supported distributions:** Traditional (CachyOS, Arch, EndeavourOS, Fedora) and immutable systems (**SteamOS**, **Bazzite**), installing files strictly into writable paths (`/etc/` and `~/.local/share/`).

> **Compatibility Note:** Active development and real-hardware testing are primarily conducted on **CachyOS (Handheld Edition)**. Support for **SteamOS, Bazzite, Arch, EndeavourOS, and Fedora** is built around standard kernel (`asus-armoury`, `hwmon`), `gamescope`, and `MangoHud` paths; if you run any of these distributions and notice any quirks, feedback and PRs via [Issues](https://github.com/Godblackk/ally-native-control/issues) are welcome!

> **Hardware Scope:** This project is designed exclusively for the **ASUS ROG Ally** lineup (*Z1, Z1 Extreme, Ally X, and Xbox Ally*), leveraging native ASUS interfaces in the Linux kernel (`asus-armoury` / `asus-wmi`). Official support for other handheld consoles is out of scope, though well-structured community contributions (*Pull Requests*) are always welcome.


### Hardware & System Compatibility

* **ASUS ROG Ally (Z1 / Z1 Extreme - 2023) and Ally X (2024):** Full support for TDP adjustment (**up to 25W on battery / 30W plugged in**), fan curve control, native RGB lighting, and 80% battery charge limit.
* **ASUS ROG Xbox Ally (`RC73YA`) / Ally X (`RC73XA`):** Native support for TDP control (`up to 20 W` / `24 W Boost` on Xbox Ally and `up to 35 W` on Xbox Ally X), dynamic GPU clock caps (`400–1800 MHz` and `800–2900 MHz` respectively), power limits, and fan curves via `asus-armoury` and `hwmon`. *(Note: **RGB and Vibration sections are hidden automatically** when the kernel does not expose those HID nodes).*

### ⚠️ Note on Other Control Managers

* Do not run other hardware managers simultaneously (such as Handheld Daemon / HHD, SimpleDeckyTDP, PowerControl, OpenRGB, or aggressive `power-profiles-daemon` / `tuned` profiles), as they will attempt to overwrite hardware values at the same time and cause conflicts or unexpected behavior. Disable TDP, fan, and RGB control in those tools before using **Ally Native Control**.

---

## 🛠️ Installation & Uninstallation

### Quick Installation (Graphical - Recommended)

1. **[Download Installer](https://github.com/Godblackk/ally-native-control/releases/latest/download/install_ally_native_control.desktop)** *(If your browser appends `.download` to the filename, remove it)*.
2. Move it to your **Desktop** (or leave it in **Downloads**) and **double-click** it. Select **Continue / Execute** when prompted by KDE Plasma.
3. A **terminal** window will open asking for your **user password** (`sudo`) to authorize system permissions—type it and press **Enter** *(characters won't be visible while typing)*.
  *(Once authenticated, step-by-step progress percentages and the final confirmation will be displayed directly in that same terminal window)*.
4. **Add to Desktop (Desktop Mode):** Right-click your KDE Plasma panel or desktop → **Add or Manage Widgets** → search for **Ally Native Control** and add it *(on first install, log out or reboot once to activate the `allycontrol` group permissions)*.

<details>
<summary>💻 <b>Manual Installation via Terminal (Optional)</b></summary>

1. Clone this repository to your device:
   ```bash
   git clone https://github.com/Godblackk/ally-native-control.git
   cd ally-native-control
   ```

2. Grant execution permissions and run the installer:
   ```bash
   chmod +x install.sh
   ./install.sh
   ```

</details>

### Uninstallation

* **Graphical Method:** Download and double-click **[Download Uninstaller](https://github.com/Godblackk/ally-native-control/releases/latest/download/uninstall_ally_native_control.desktop)** *(enter your password in the terminal if prompted)*.

<details>
<summary>💻 <b>Manual Uninstallation via Terminal (Optional)</b></summary>

* From the repository folder, run:
  ```bash
  chmod +x uninstall.sh
  ./uninstall.sh
  ```

</details>

---

## 📚 Technical Documentation

Want to know how the **`sudo`-less Unix Domain Socket IPC**, the background hardware daemon, the Steam WebSocket bridge, or kernel `sysfs` paths work under the hood?  
👉 Check out the **[Technical Architecture Guide (ARQUITECTURA.en.md)](ARQUITECTURA.en.md)**.

