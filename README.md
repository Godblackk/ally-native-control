<div align="right">
  <a href="README.en.md">🇺🇸 English</a>
</div>

<div align="center">
  <img src="org.ally.nativecontrol/contents/icons/logo-ally.png" alt="Ally Native Control Logo" width="120"/>
  <h1>Ally Native Control</h1>
  <p><b>Centro de control nativo, ligero y unificado para ASUS ROG Ally (Z1 / Z1 Extreme / Ally X / Xbox Ally) en KDE Plasma 6 y Modo Juego (SteamOS / Bazzite / CachyOS).</b></p>

  ![Plasma 6](https://img.shields.io/badge/KDE-Plasma%206-1d99f3?style=flat-square&logo=kde)
  ![Hardware](https://img.shields.io/badge/Hardware-ASUS%20ROG%20Ally%20%2F%20Ally%20X%20%2F%20Xbox%20Ally-ff0033?style=flat-square&logo=asus)
  ![License](https://img.shields.io/badge/License-GPLv3-green?style=flat-square)
  ![Languages](https://img.shields.io/badge/Idiomas-ES%20%7C%20EN%20%7C%20PT%20%7C%20FR%20%7C%20DE%20%7C%20JA%20%7C%20ZH-orange?style=flat-square)

</div>

---

## 📖 Descripción

**Ally Native Control** es un widget nativo escrito en QML y Python diseñado específicamente para sustituir herramientas pesadas o interfaces fragmentadas en Linux. Permite gestionar el rendimiento energético, curvas térmicas de ventilación, iluminación RGB, intensidad de vibración háptica y límites de carga de batería, tanto desde la bandeja del sistema en **Modo Escritorio** como directamente desde el menú rápido de **Modo Juego (Steam Big Picture / Gamepad UI)**, utilizando las interfaces oficiales del kernel Linux (`asus-armoury` / `asus-nb-wmi` / `asus_rog_ally`).

---

## 📸 Capturas de Pantalla

### 🎮 Modo Juego (Integración Nativa en QAM)

<div align="center">
<table>
  <tr>
    <td align="center"><b>Energía, TDP y GPU</b></td>
    <td align="center"><b>Ventilacion</b></td>
    <td align="center"><b>RGB y Vibración</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-tdp-manual.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perso-todo.png" width="230"></td>
    <td><img src="docs/capturas/game-rgb-fijo.png" width="230"></td>
  </tr>
</table>
</div>

<details>
<summary><b>📂 Ver más capturas de Modo Juego (9 imágenes adicionales)</b></summary>
<br>
<div align="center">
<table>
  <tr>
    <td align="center"><b>Perfiles Energía</b></td>
    <td align="center"><b>Perfiles por Juego</b></td>
    <td align="center"><b>Ventiladores (Modos)</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-tdp-perfiles.png" width="230"></td>
    <td><img src="docs/capturas/game-tdp-perfil-game.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perfiles.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>Ventilador Vinculado</b></td>
    <td align="center"><b>Ventiladores Dual</b></td>
    <td align="center"><b>Ventiladores por Deslizadores</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-venti-perfiles-unico.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perfiles-dual.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perso-cascada.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>RGB Efectos</b></td>
    <td align="center"><b>RGB Sensores</b></td>
    <td align="center"><b>Modo BIOS</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-rgb-efecto.png" width="230"></td>
    <td><img src="docs/capturas/game-rgb-sensor.png" width="230"></td>
    <td><img src="docs/capturas/game-venti-perfiles-bios.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>Perfiles Personalizada</b></td>
    <td align="center"><b>Graficos Sensores</b></td>
    <td align="center"><b>Cuidado HW</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/game-venti-perso-perfiles.png" width="230"></td>
    <td><img src="docs/capturas/game-tdp-graficos.png" width="230"></td>
    <td><img src="docs/capturas/game-noti-hw.png" width="230"></td>
  </tr>
</table>
</div>
</details>

### 🖥️ Modo Escritorio (Widget KDE Plasma 6)

<div align="center">
<table>
  <tr>
    <td align="center"><b>Energía, TDP y GPU</b></td>
    <td align="center"><b>Ventilacion</b></td>
    <td align="center"><b>RGB y Vibración</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-tdp-manual.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-curva.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-fijo.png" width="230"></td>
  </tr>
</table>
</div>

<details>
<summary><b>📂 Ver más capturas de Modo Escritorio (12 imágenes adicionales)</b></summary>
<br>
<div align="center">
<table>
  <tr>
    <td align="center"><b>Perfiles TDP</b></td>
    <td align="center"><b>Ventiladores (BIOS)</b></td>
    <td align="center"><b>Curva (Deslizadores)</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-tdp-perfiles.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-bios.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-desliz.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>Ventilador Vinculado</b></td>
    <td align="center"><b>Ventiladores Dual</b></td>
    <td align="center"><b>Modos RGB</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-venti-perfil-solo.png" width="230"></td>
    <td><img src="docs/capturas/kde-venti-perfil-dual.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-modos.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>RGB Respiración</b></td>
    <td align="center"><b>RGB Ciclo</b></td>
    <td align="center"><b>RGB Sensor Temp</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-rgb-respi.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-ciclo.png" width="230"></td>
    <td><img src="docs/capturas/kde-rgb-temp.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>RGB Apagado</b></td>
    <td align="center"><b>Perfil Automático</b></td>
    <td align="center"><b>Perfil Manual</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-rgb-off.png" width="230"></td>
    <td><img src="docs/capturas/kde-tdp-auto.png" width="230"></td>
    <td><img src="docs/capturas/kde-tdp-gpu-manual.png" width="230"></td>
  </tr>
  <tr>
    <td align="center"><b>Importación/Exportación</b></td>
    <td align="center"><b>Graficos Sensores</b></td>
    <td align="center"><b>Cuidado HW</b></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/kde-import-export.png" width="230"></td>
    <td><img src="docs/capturas/kde-tdp-graficos.png" width="230"></td>
    <td><img src="docs/capturas/kde-noti-hw.png" width="230"></td>
  </tr>
</table>
</div>
</details>

---

## ✨ Características Principales

* **⚡ Control Granular de TDP (SPL, SPPT y FPPT):**
  * **Perfiles Rápidos:** Ahorro (13W), Equilibrado (17W) y Rendimiento (25W / 30W conectado, 35W en ROG Xbox Ally X).
  * **Modo Personalizado (Manual):** Ajuste independiente de potencia sostenida (**SPL**), boost corto (**SPPT**) y boost máximo (**FPPT**) con pasos de 1W (de 7W a 30W, hasta 35W en ROG Xbox Ally X).
  * **Boost de CPU:** Activación y desactivación instantánea del *CPU Turbo Boost*.
  * **Control de Multi-Hilo (SMT):** Activación y desactivación en caliente de los hilos lógicos de la CPU (*Simultaneous Multithreading*) para optimizar juegos sensibles a latencia o ahorrar energía.
  * **Frecuencia Máxima de GPU (iGPU):** Modo automático o límite manual de reloj máximo de la gráfica integrada (`pp_od_clk_voltage`, de 800 MHz a 2700 MHz en pasos de 100 MHz) tanto en Escritorio como en Modo Juego.
  * **Sincronización Inteligente (`🔗 Sync` / `🔒 Por Modo`):** Sincroniza en tiempo real los perfiles de energía, TDP, GPU, SMT, ventiladores y RGB entre Escritorio y Modo Juego (**borde azul unificado**), o conserva ajustes independientes para cada entorno (**borde amarillo separado**).
  * **Perfiles Automáticos AC / Batería (`🔌 AC` / `🔋 BAT`):** Separa automáticamente tus configuraciones entre **corriente alterna (`AC`)** y **batería (`BAT`)** tanto en Escritorio como en Modo Juego (`4` sub-perfiles independientes en `perfiles_energia_idle`), aplicando los cambios al instante al enchufar o desenchufar el cargador (con filtro anti-rebote de `4 s`) y respetando la jerarquía de prioridad estricta: **Perfil por Juego > Auto AC/Bat > Por Modo / Sync**.
* **🎮 Integración Nativa con Modo Juego (Steam CEF + Overlay X11):**
  * Aparece integrado en el panel lateral de acceso rápido (QAM) dentro de Steam Big Picture / Modo Juego.
  * **Notificaciones Nativas X11:** Los avisos visuales y sonoros (WAV en memoria con cola de prioridad) se dibujan directamente sobre Gamescope mediante ventanas nativas X11 sin depender de las notificaciones internas de SteamUI *(nota: al mostrar un aviso durante ~5.5 s, Gamescope oculta temporalmente la telemetría de MangoHud por compartir la capa `GAMESCOPE_EXTERNAL_OVERLAY`)*.
  * Manejo completo de la interfaz con mandos, tanto los integrados de la consola como mandos externos.
  * **Montaje Instantáneo (`0 ms`) y Telemetría sin Parpadeos:** Pre-montaje en segundo plano dentro del QAM con inyección de un solo disparo, canal WebSocket efímero autenticado y estado inicial incrustado desde el primer fotograma.
* **🎮 Perfiles Aislados por Juego (`perfiles_juego`):**
  * Detecta automáticamente el juego activo en Steam (ignorando launchers auxiliares como Rockstar, EA o Ubisoft) y permite guardar configuraciones independientes de TDP, CPU, GPU, ventiladores, RGB, vibración y **bloqueo de pantalla táctil (`i2c_hid_acpi`)** desde el inicio de la partida, con reactivación automática al abrir el menú rápido, el **teclado virtual de Steam** o los cuadros modales de texto.
  * También permite desactivar la pantalla táctil de forma **temporal en RAM** durante cualquier partida activa sin necesidad de crear o activar un perfil de juego, restaurándola automáticamente al cerrar el juego.
  * Subsección segura en el QAM (`A` entra directo al interruptor `ON/OFF`, `B` sale) con indicador dinámico `Aplicando...` ligado a la confirmación real del hardware más un margen anti-spam de `1 s`.
* **🔊 Sonidos Nativos de Interfaz (Steam Deck UI):**
  * Reproduce de forma instantánea los efectos de sonido oficiales de Steam Big Picture al navegar, cambiar pestañas, ajustar deslizadores o alcanzar topes, con botón rápido de silencio global persistente (`sonido_ui`) que sobrevive a reinicios, apagados y suspensiones, impulsado por un nuevo motor de audio nativo sin procesos externos para una respuesta instantánea.
* **❄️ Curvas de Ventilación Personalizadas:**
  * Gráfica interactiva de 8 puntos de temperatura/velocidad (`pwm1_auto_point*`) con punto térmico en vivo, edición táctil o con mando, vista alternativa de deslizadores y preajustes (Silencioso, Equilibrado, Turbo), tanto en Escritorio como en Modo Juego.
* **🌈 Iluminación RGB y Vibración Háptica:**
  * Control directo de los LEDs de los joysticks (Estático, Respiración, Ciclo de color, Arcoíris, Sensores de Temperatura/Batería/Hora y Apagado) con selector de color, brillo y velocidad.
  * **Control de Intensidad de Vibración (`10%–100%` + ON/OFF):** Ajuste de ganancia hardware del controlador (`vibration_intensity` + `apply_all`) con pulso háptico instantáneo de prueba (`EV_FF` / `FF_RUMBLE`) al ajustar el deslizador y sincronización entre Escritorio y Modo Juego.
* **🔋 Salud de Batería y Monitorización en Tiempo Real:**
  * Límite de carga al **80%** (Cuidado de batería), **100%** permanente o **Carga 100% Temporal (Modo Viaje)** con aviso informativo integrado en el QAM que carga al 100% por única vez y restaura automáticamente el cuidado al 80% al desenchufar el cargador.
  * **Telemetría Fluida y Desacoplada en Tiempo Real (`0.8 s`):** Uso (`%`) y frecuencias en GHz de CPU y GPU, temperatura de la APU con sincronización RGB dinámica, RPM de ambos ventiladores, consumo de la APU y estado de la batería mediante lectura directa en RAM sin bloquearse mientras ajustas deslizadores, además de soporte completo para los perfiles de hasta **35W** en **ROG Xbox Ally X**.
  * **Gráficas Históricas en Vivo (60 s) en Escritorio y QAM:** Al tocar o pulsar `A` sobre la tarjeta de telemetría tanto en **KDE Plasma** como en el **QAM de Modo Juego**, se despliega un panel flotante de 3 pestañas navegables con mando (`LB` / `RB` y cierre modal con `B`): **Térmica / W** (temperatura de APU + consumo de APU con curva superpuesta de potencia real de batería en descarga `-W` amarilla y carga `+W` celeste), **CPU / GPU** (uso en tiempo real de procesador y gráfica) y **RAM / VRAM** (memoria del sistema y VRAM dedicada asignada en GB), impulsado por un búfer circular en RAM (`/run/ally-native-control/history_60s.json`) con **0 % de sobrecarga** cuando está cerrado.
* **📊 Telemetría Mejorada en Modo Juego (MangoHud Nivel 2):**
  * Enriquece automáticamente el Nivel 2 del monitor de rendimiento de Gamescope con etiqueta limpia **`FPS`**, **temperaturas y consumo en vatios (`W`) de CPU y GPU en tiempo real, uso de VRAM, consumo total de batería (`W`) y reloj (`HH:MM`)** junto a la gráfica de *frametime*, manteniendo intactos los niveles 1, 3 y 4 oficiales y limpiando la configuración automáticamente al desinstalar.
  * **Sincronización Térmica RGB Unificada:** Los indicadores de temperatura de la APU, la vista previa RGB y los LEDs físicos de los joysticks comparten exactamente los mismos umbrales e histéresis (`48/46 °C`, `65/63 °C`, `75/73 °C`, `85/83 °C`, `90/88 °C`) en Escritorio y Modo Juego.
* **🌐 Soporte Multi-idioma Automático:**
  * Detecta automáticamente el idioma del sistema y adapta la interfaz de escritorio y Modo Juego en **Español, Inglés, Portugués, Francés, Alemán, Japonés y Chino Simplificado** *(con **Inglés** por defecto para cualquier otro idioma)*.
* **🔒 Demon Persistente sin `sudo` y Protección Inteligente:**
  * **Respuesta Instantánea y Blindaje `SO_PEERCRED` (`Unix Domain Socket`):** Comunicación directa en memoria (`< 1 ms`) mediante grupo dedicado `allycontrol` y validación de credenciales del kernel (`PID`, `UID`, `GID` y ruta del proceso), sin abrir procesos `sudo` en cada ajuste.
  * **Persistencia ante Cargador AC y Perfiles del Sistema:** Detecta automáticamente cuando conectas o desconectas el cargador (o cuando el sistema cambia el perfil ACPI) y restaura al instante tanto tu **límite de TDP** como **tu curva/velocidad de ventiladores**.
  * **Suspensión (`s2idle`), Apagado (`SIGTERM`) y Arranque Adaptativo Blindados:** Silencia los módulos del giroscopio (`bmi323_i2c` / `bmi260_i2c` / `inv_icm42600_i2c`) antes de suspender para evitar bloqueos I2C al mover la consola, detecta dinámicamente re-enumeraciones USB del controlador RGB al despertar (`_PREV_RGB_INO`) y restablece límites de GPU y ventiladores al apagar (`Before=shutdown.target`).
* **🛡️ Protección Térmica Activa (`≥ 90 °C`):** 
  * Interruptor global dedicado en el QAM de Modo Juego (agrupado junto al control de sonido) que monitorea la APU en tiempo real. Si la temperatura alcanza o supera los **90 °C** durante 3 segundos, emite **2 pulsos hápticos de aviso**, hace **parpadear el icono de escudo en rojo**, cambia temporalmente los joysticks RGB a **respiración rojo intenso** (si estaban encendidos), **desactiva el CPU Boost** y aplica automáticamente la **curva de ventiladores Turbo** sobre el perfil activo (juego, general o ambos en modo *Sync*), restaurando la iluminación al enfriar a **≤ 83 °C** o cediendo el control al instante (`0 ms`) ante cualquier ajuste manual.
* **📥 Modo Descarga (Modo Juego):**
  * Modo de ultrabajo consumo pensado para descargar juegos en Steam sin ruido ni desgaste de pantalla: ajusta el TDP a **10W / 15W / 15W**, activa el perfil silencioso con curva plana de ventiladores y apaga por completo los LEDs RGB sin modificar tus perfiles guardados.
  * Oscurece la pantalla tras **15 segundos** sin tocarla (si no hay monitores externos conectados) y despierta al instante al tocar la pantalla o pulsar cualquier botón para revisar el progreso.
  * Detecta automáticamente cuándo terminan las descargas en Steam (esperando 60 segundos de margen), protege la batería suspendiendo al llegar al **15%** sin cargador y permite elegir la acción final: **Suspender**, **Apagar** o **No hacer nada**.
* **⏳ Temporizador de Sueño y Cierre Forzado de Juegos:**
  * **Temporizador de Suspensión / Apagado (`Sleep Timer`):** Programa desde el panel rápido (QAM) la **suspensión** o el **apagado** automático de la consola mediante un selector en dos pasos (`30m / 60m / 90m` → `Suspender` / `Apagar`), con cuenta atrás diferenciada en azul o rojo, aviso visual a 1 minuto y cancelación mutua con Modo Descarga.
  * **Cerrar Juego Forzadamente:** Permite terminar de forma rápida y segura aquellos juegos que se quedan trabados o congelados en Steam sin salir de Modo Juego.
* **🩺 Autodiagnóstico de Hardware y Reparación en Caliente (`TDP`, `Ventiladores`, `RGB`):**
  * Monitoriza de forma pasiva y sin consumo extra de batería la disponibilidad real de cada subsistema del kernel (`asus-armoury`, `asus_custom_fan_curve` y endpoint HID RGB/vibración) tanto en **Modo Escritorio** como en **Modo Juego (QAM)**.
  * **Indicador Discreto sin Desplazar la Interfaz:** Si un subsistema queda trabado tras despertar de suspensión o por una actualización del sistema, aparece un indicador circular compacto junto al título (`⚡ Ally X Native Control`) que despliega una ventanita flotante con el estado individual de cada componente, permitiendo **reiniciar solo el subsistema afectado** en 1 toque sin reiniciar todo el servicio ni interrumpir el control térmico.
  * **Protección de Suspensión y Escalado de Errores:** Pausa las alertas mientras la consola entra en reposo (`SUSPENDIENDO_SISTEMA`), soporta hasta **2 intentos de recuperación** con tiempo límite de `8 s` y cambia a aviso rojo (**"Reinicia el sistema"**) si el controlador USB del MCU requiere un reinicio completo.
* **💾 Respaldo y Restauración de Configuración (Exportar / Importar):**
  * **Exportación e Importación en 1 Toque (KDE Plasma):** Botón integrado (`💾`) en la barra de estado del widget de escritorio que despliega opciones rápidas para guardar toda tu configuración en un archivo `.json` o restaurarla al instante con confirmación visual en vivo.
  * **Validación Estricta de Esquema y Seguridad (`SO_PEERCRED`):** Antes de aplicar cambios en caliente al hardware, el demonio valida el propietario del archivo (`UID`), bloquea enlaces simbólicos y rutas protegidas del sistema, limita el tamaño a `512 KB` y verifica estrictamente tipos y rangos seguros de TDP, GPU, curvas de ventiladores, modos RGB y perfiles por juego (`perfiles_juego`), rechazando archivos corruptos o manipulados sin alterar la configuración activa.
 
---

### 🎨 Guía Rápida de Iconos y Código de Colores (KDE Plasma y Gamescope)

Tanto la barra superior del widget en **KDE Plasma 6** como las pastillas de cabecera del **QAM en Modo Juego** utilizan un sistema unificado de colores e iconos para indicar qué perfil gobierna el hardware en cada momento:

| Indicador / Combinación | Color de Borde | Significado |
| :--- | :--- | :--- |
| **`🔗 Sync`** | **Azul** (`#38bdf8` / `#66c0f4`) | **Modo Unificado entre Entornos:** Escritorio y Modo Juego comparten exactamente los mismos ajustes. |
| **`🔒 Por Modo`** | **Amarillo** (`#f5b041`) | **Modos Separados:** Escritorio y Modo Juego conservan configuraciones independientes. |
| **`🔌 AC` / `🔋 BAT`** *(Borde Azul)* | **Azul** (`#38bdf8` / `#66c0f4`) | **`Auto AC/Bat` Desactivado:** Se usa un único perfil general sin importar si la consola está enchufada o en batería. |
| **`🔌 AC` / `🔋 BAT`** *(Borde Amarillo)* | **Amarillo** (`#f5b041`) | **`Auto AC/Bat` Activado:** La consola cambia automáticamente entre tus perfiles guardados de **Corriente (`AC`)** y **Batería (`BAT`)**. |
| **`🎮🔌` / `🎮🔋`** *(Solo Gamescope)* | **Morado** (`#a855f7`) | **Perfil Específico por Juego Activo:** Tiene prioridad máxima sobre `Auto AC/Bat` y `Sync / Por Modo`. El segundo icono indica si el juego está operando con **corriente (`🔌`)** o **batería (`🔋`)**. |
| **`⏳`** *(Solo Gamescope)* | Dinámico | **Aplicando en Hardware:** El demonio está escribiendo el cambio de perfil en el sistema (con bloqueo anti-spam integrado). |

---

## 🛠️ Requisitos Previos

* **Hardware:** ASUS ROG Ally (RC71L), ROG Ally X (RC72LA) o ROG Xbox Ally / Ally X (2025).
* **Entorno de Escritorio:** KDE Plasma 6.0 o superior.
* **Kernel Linux:** Versión `6.10+` recomendada (con soporte para `asus-armoury` o `asus-nb-wmi`).
* **Dependencias del sistema:** `python3`, `python-websockets` *(instalada automáticamente si falta en distros mutables)*, `systemd` y `zenity` *(opcional, con modo terminal automático)*.
* **Sistemas compatibles:** Distribuciones tradicionales (CachyOS, Arch, EndeavourOS, Fedora) e inmutables (**SteamOS**, **Bazzite**), desplegando archivos exclusivamente en rutas escribibles (`/etc/` y `~/.local/share/`).

> **Nota de compatibilidad:** El desarrollo y las pruebas en hardware real se realizan principalmente sobre **CachyOS (Handheld Edition)**. El soporte para **SteamOS, Bazzite, Arch, EndeavourOS y Fedora** está diseñado bajo las rutas estándar de kernel (`asus-armoury`, `hwmon`), `gamescope` y `MangoHud`; si utilizas alguna de estas distribuciones y encuentras algún detalle particular, ¡tus reportes y PRs en [Issues](https://github.com/Godblackk/ally-native-control/issues) son bienvenidos!

> **Alcance del hardware:** Este proyecto está diseñado exclusivamente para la familia **ASUS ROG Ally** (*Z1, Z1 Extreme, Ally X y Xbox Ally*), aprovechando las interfaces nativas de ASUS en el kernel de Linux (`asus-armoury` / `asus-wmi`). No se brinda soporte oficial para otras consolas portátiles, aunque las contribuciones externas (*Pull Requests*) bien estructuradas siempre son bienvenidas.


### Compatibilidad de Hardware y Sistemas

* **ASUS ROG Ally (Z1 / Z1 Extreme - 2023) y Ally X (2024):** Compatibilidad completa con ajuste de TDP (**hasta 25W en batería / 30W en corriente**), control de ventiladores, iluminación RGB nativa y límite de carga al 80%.
* **ASUS ROG Xbox Ally (`RC73YA`) / Ally X (`RC73XA`):** Soporte nativo para control de TDP (`hasta 20 W` / `24 W Boost` en Xbox Ally y `hasta 35 W` en Xbox Ally X), frecuencia GPU dinámica (`400–1800 MHz` y `800–2900 MHz` respectivamente), energía y ventiladores mediante `asus-armoury` y `hwmon`. *(Nota: las secciones de **RGB y Vibración se ocultan automáticamente** cuando el kernel no expone dichos nodos HID).*



### ⚠️ Nota sobre Otros Gestores de Control

* No ejecutes de forma simultánea otros gestores de hardware (como Handheld Daemon / HHD, SimpleDeckyTDP, PowerControl, OpenRGB o perfiles agresivos de `power-profiles-daemon` / `tuned`), ya que intentarán sobrescribir los valores del hardware al mismo tiempo y provocarán conflictos o cambios inesperados. Desactiva el control de TDP, ventiladores y RGB en dichas herramientas antes de usar **Ally Native Control**.

---

## 🛠️ Instalación y Desinstalación

### Instalación Rápida (Gráfica - Recomendada)

1. **[Descargar Instalador](https://github.com/Godblackk/ally-native-control/releases/latest/download/install_ally_native_control.desktop)** *(Si tu navegador le añade `.download` al final del nombre, bórralo)*.
2. Muévelo al **Escritorio** (o déjalo en **Descargas**) y haz **doble clic** sobre él. Selecciona **Continuar / Ejecutar** cuando KDE Plasma lo solicite.
3. Se abrirá una ventana de **terminal** pidiendo tu **contraseña de usuario** (`sudo`) para autorizar los permisos del sistema; escríbela y presiona **Enter** *(no verás caracteres mientras la escribes)*.
   *(Una vez autenticado, el progreso paso a paso por porcentajes y la confirmación final se mostrarán directamente en esa misma ventana de terminal)*.
4. **Añadir al escritorio (Modo Escritorio):** Haz clic derecho sobre tu panel o escritorio de KDE Plasma → **Añadir o gestionar widgets** → busca **Ally Native Control** y añádelo *(si es tu primera instalación, cierra sesión o reinicia una vez para activar los permisos del grupo `allycontrol`)*.


<details>
<summary>💻 <b>Instalación Manual mediante Terminal (Opcional)</b></summary>

1. Clona este repositorio en tu equipo:
   ```bash
   git clone https://github.com/Godblackk/ally-native-control.git
   cd ally-native-control
   ```

2. Otorga permisos de ejecución y lanza el instalador:
   ```bash
   chmod +x install.sh
   ./install.sh
   ```

</details>

### Desinstalación

* **Método Gráfico:** Descarga y ejecuta con doble clic **[Descargar desinstalador](https://github.com/Godblackk/ally-native-control/releases/latest/download/uninstall_ally_native_control.desktop)** *(ingresa tu contraseña en la terminal si se solicita)*.

<details>
<summary>💻 <b>Desinstalación Manual mediante Terminal (Opcional)</b></summary>

* Desde la carpeta del repositorio, ejecuta:
  ```bash
  chmod +x uninstall.sh
  ./uninstall.sh
  ```

</details>

---

## 📚 Documentación Técnica

¿Quieres saber cómo funciona internamente la comunicación por **Unix Domain Socket sin `sudo`**, el demonio de hardware, el puente WebSocket con Steam o las rutas `sysfs` del kernel?  
👉 Consulta la **[Guía de Arquitectura Técnica (ARQUITECTURA.md)](ARQUITECTURA.md)**.

