import QtQuick
import QtCore
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami
import QtQuick.Dialogs
import "i18n.js" as I18n



PlasmoidItem {
    id: root
    readonly property string lang: I18n.detectarIdioma(Qt.locale().name)
    function t(clave) { return I18n.tr(lang, clave) }
    onExpandedChanged: {
        if (root.expanded) {
            ejecutarComando("estado")
        } else {
            root.backupMenuAbierto = false
            root.hwMenuAbierto = false
            root.graficasAbiertas = false
        }
    }

    // Lee los valores de tdp y energia guardados por KDE Plasma al iniciar
    property string tituloConsola: "Ally X Native Control"
    property bool soportaRgb: true
    property int tabActual: Plasmoid.configuration.tabActual
    property int perfilEnergia: Plasmoid.configuration.perfilEnergia
    property bool tdpManual: Plasmoid.configuration.tdpManual
    property bool tdpBoost: false
    property int tdpWatts: Plasmoid.configuration.tdpWatts
    property bool cpuBoost: Plasmoid.configuration.cpuBoost
    property bool smtSoporta: true
    property bool smtActivo: true
    property bool gpuManual: false
    property int gpuMaxMhz: 1800
    property int gpuMinHw: 800
    property int gpuMaxHw: 2700
    property bool cuidadoBateria: Plasmoid.configuration.cuidadoBateria
    property bool modoViaje: false
    property string apuWatts: "0.0"
    property bool bloqueadoSync: false
    property bool syncModos: true
    property bool autoAcBat: false
    property bool bloqueadoAutoAc: false
    property bool soportaVib: true
    property bool vibActiva: true
    property int vibPct: 100
    property bool socketOk: true
    property bool daemonOk: true
    property bool arrastrandoControl: false
    property string hwTdp: "ok"
    property string hwFan: "ok"
    property string hwRgb: "ok"
    property bool hwIncompatible: false
    property bool hwMenuAbierto: false
    property bool graficasAbiertas: false
    property int graficaVista: 0   // 0: Térmica/W | 1: CPU/GPU | 2: RAM/VRAM
    property var histTemp: []
    property var histWatts: []
    property var histBatWatts: []
    property var histCpuUso: []
    property var histGpuUso: []
    property var histRamGb: []
    property var histVramGb: []
    property real histRamTotal: 16.0
    property real histVramTotal: 4.0
    property int histTick: 0
    property string hwSubSeleccionado: ""
    property bool backupMenuAbierto: false
    property bool backupPrevHide: true
    property string backupMsgTexto: ""
    property color backupMsgColor: "#58d68d"
    property var hwTimeoutLocal: ({ "tdp": false, "fan": false, "rgb": false })


    readonly property bool hwTieneFalloParcial: root.socketOk && !root.hwIncompatible && (root.hwTdp !== "ok" || root.hwFan !== "ok" || root.hwRgb !== "ok")
    readonly property bool hwTieneErrorCritico: root.hwTdp === "error" || root.hwFan === "error" || root.hwRgb === "error" || root.hwTimeoutLocal.tdp || root.hwTimeoutLocal.fan || root.hwTimeoutLocal.rgb

    function estadoSubHw(sub) {
        let raw = (sub === "tdp") ? root.hwTdp : ((sub === "fan") ? root.hwFan : root.hwRgb)
        if (raw === "ok") return "ok"
        if (raw === "error" || root.hwTimeoutLocal[sub]) return "error"
        return raw
    }

    function iniciarReparacionHw(sub) {
        if (estadoSubHw(sub) !== "alerta") return
        if (sub === "tdp") root.hwTdp = "reparando"
        else if (sub === "fan") root.hwFan = "reparando"
        else if (sub === "rgb") root.hwRgb = "reparando"
        ejecutarComando("reparar_hw " + sub)
        timerTimeoutHw.subEnCurso = sub
        timerTimeoutHw.restart()
    }

    Timer {
        id: timerTimeoutHw
        interval: 8000
        repeat: false
        property string subEnCurso: ""
        onTriggered: {
            if (!subEnCurso) return
            let st = root.estadoSubHw(subEnCurso)
            if (st === "reparando" || st === "alerta") {
                    let copia = Object.assign({}, root.hwTimeoutLocal)
                    copia[subEnCurso] = true
                    root.hwTimeoutLocal = copia
            }
            subEnCurso = ""
        }
    }

    Timer {
        id: timerBackupMsg
        interval: 4500
        repeat: false
        onTriggered: root.backupMsgTexto = ""
    }

    function mostrarAvisoBackup(msg, ok) {
        root.backupMsgTexto = msg
        root.backupMsgColor = ok ? "#58d68d" : "#ef4444"
        timerBackupMsg.restart()
    }

    function limpiarRutaFileUrl(fileUrl) {
        let s = decodeURIComponent(fileUrl.toString())
        if (s.startsWith("file://")) s = s.substring(7)
            return s.replace(/'/g, "'\\''")
    }

    FileDialog {
        id: dialogExportarBackup
        title: t("backup_export")
        fileMode: FileDialog.SaveFile
        modality: Qt.NonModal
        defaultSuffix: "json"
            nameFilters: ["JSON (*.json)"]
            onVisibleChanged: {
                if (!visible) {
                    root.hideOnWindowDeactivate = root.backupPrevHide
                }
            }
            onAccepted: {
                root.expanded = true
                let rutaSegura = root.limpiarRutaFileUrl(selectedFile)
                if (!rutaSegura.toLowerCase().endsWith(".json")) {
                    rutaSegura += ".json"
                }
                ejecutarComando("exportar_backup '" + rutaSegura + "'")
            }
    }

    FileDialog {
        id: dialogImportarBackup
        title: t("backup_import")
        fileMode: FileDialog.OpenFile
        modality: Qt.NonModal
        nameFilters: ["JSON (*.json)"]
        onVisibleChanged: {
            if (!visible) {
                root.hideOnWindowDeactivate = root.backupPrevHide
            }
        }
        onAccepted: {
            root.expanded = true
            const rutaSegura = root.limpiarRutaFileUrl(selectedFile)
            if (!rutaSegura.toLowerCase().endsWith(".json")) {
                root.mostrarAvisoBackup(t("backup_err_invalid"), false)
                return
            }
            ejecutarComando("importar_backup '" + rutaSegura + "'")
        }
    }


    function aplicarVibracion(probar) {
        pausarSync()
        let sufijo = probar ? (" " + probar) : ""
        ejecutarComando("vibracion " + root.vibPct + " " + (root.vibActiva ? "1" : "0") + sufijo)
    }


    Timer {
        id: timerBloqueo
        interval: 3000
        onTriggered: root.bloqueadoSync = false
    }
    function pausarSync() {
        root.bloqueadoSync = true
        timerBloqueo.restart()
    }
    property bool acConectado: false
    property int batPct: 100
    property string batWatts: "0.0"
    property string batTiempo: "AC"
    property int maxTdpHw: 30
    property int maxTdpActual: (root.acConectado || root.maxTdpHw > 30) ? root.maxTdpHw : 25

    // Lee los valores de ventiladores guardados por KDE Plasma al iniciar
    property int modoActual: Plasmoid.configuration.modoActual
    property int vistaCurva: Plasmoid.configuration.vistaCurva
    property bool vincularFans: Plasmoid.configuration.vincularFans
    property int velAmbos: Plasmoid.configuration.velAmbos
    property int velCpu: Plasmoid.configuration.velCpu
    property int velGpu: Plasmoid.configuration.velGpu

    property var curvaTemps: Array(30, 40, 50, 60, 70, 80, 90, 100)
    property var curvaPuntos: Array(15, 25, 40, 55, 70, 85, 95, 100)
    signal curvaActualizada()
    property int cpuMhz: 0
    property int gpuMhz: 0
    property int cpuUso: 0
    property int gpuUso: 0
    property int cpuRpm: 0
    property int gpuRpm: 0
    property int cpuTemp: 0
    property string rgbModo: "fijo"
    property int rgbR: 255
    property int rgbG: 0
    property int rgbB: 60
    property int rgbBrillo: 80
    property int rgbVel: 2
    property int rgbBrilloPrevio: 80

    function aplicarRgb() {
        if (!root.soportaRgb) return;
        pausarSync()
        ejecutarComando("rgb " + root.rgbModo + " " + root.rgbR + " " + root.rgbG + " " + root.rgbB + " " + root.rgbBrillo + " 1 " + root.rgbVel)
    }

    Timer {
        id: timerRgbLive
        interval: 80
        repeat: false
        onTriggered: {
            if (!root.soportaRgb) return;
            pausarSync()
            ejecutarComando("rgb_live " + root.rgbModo + " " + root.rgbR + " " + root.rgbG + " " + root.rgbB + " " + root.rgbBrillo + " " + root.rgbVel)
        }
    }

    function aplicarRgbEnVivo() {
        if (!root.soportaRgb || root.rgbModo !== "fijo") return;
        pausarSync()
        if (!timerRgbLive.running) timerRgbLive.restart()
    }

    property string scriptPath: StandardPaths.writableLocation(StandardPaths.GenericDataLocation) + "/plasma/plasmoids/org.ally.nativecontrol/contents/scripts/estado.sh"

    // Guarda solo el estado visual de la interfaz en Plasma
    function guardarConfig() {
        Plasmoid.configuration.vistaCurva = root.vistaCurva
        Plasmoid.configuration.tabActual = root.tabActual
    }


    function aplicarTodoEnergia() {
        pausarSync()
        if (root.tdpManual) {
            if (root.tdpWatts < 25) root.tdpBoost = false
                ejecutarComando("tdp " + root.tdpWatts + (root.tdpBoost ? " 1" : " 0"))
        } else {
            ejecutarComando("perfil " + root.perfilEnergia)
        }
        aplicarEstadoActual()
    }

    // Aplica el modo activo al chip de la Ally X
    function aplicarEstadoActual() {
        if (root.modoActual === 0) {
            ejecutarComando("auto")
        } else if (root.modoActual === 1) {
            if (root.vincularFans) {
                ejecutarComando("ambos " + root.velAmbos)
            } else {
                ejecutarComando("cpu_fan " + root.velCpu)
                ejecutarComando("gpu_fan " + root.velGpu)
            }
        } else if (root.modoActual === 2) {
            aplicarCurva()
        }
    }

    // Al arrancar el escritorio o reiniciar Plasma: consulta estado (el servicio puente ya aplica el perfil)
    Component.onCompleted: {
        ejecutarComando("estado")
    }

    Plasma5Support.DataSource {
        id: ejecutor
        engine: "executable"
        connectedSources: Array()
        onNewData: (sourceName, data) => {
            if (sourceName.indexOf("exportar_backup") !== -1 || sourceName.indexOf("importar_backup") !== -1) {
                const out = (data && data.stdout) ? data.stdout.trim() : ""
                if (out === "BACKUP_EXPORT_OK") {
                    root.mostrarAvisoBackup(t("backup_exported"), true)
                } else if (out === "BACKUP_IMPORT_OK") {
                    root.mostrarAvisoBackup(t("backup_imported"), true)
                    ejecutarComando("estado")
                } else if (sourceName.indexOf("exportar_backup") !== -1) {
                    root.mostrarAvisoBackup(t("backup_err_export"), false)
                } else {
                    root.mostrarAvisoBackup(t("backup_err_invalid"), false)
                }
                disconnectSource(sourceName)
                return
            }
            if (sourceName.indexOf("estado") !== -1) {
                root.estadoEnCurso = false
                watchdogEstado.stop()
                if (data.stdout && data.stdout.trim().length > 2) {
                    if (!root.procesarEstadoJson(data.stdout)) {
                        ejecutarEstadoFallback()
                    }
                } else {
                    ejecutarEstadoFallback()
                }
            }
            if (sourceName.indexOf("hist60s") !== -1) {
                if (data.stdout && data.stdout.trim().length > 2) {
                    try {
                        let h = JSON.parse(data.stdout)
                        root.histTemp = h.temp || []
                        root.histWatts = h.watts || []
                        root.histBatWatts = h.bat_watts || []
                        root.histCpuUso = h.cpu_uso || []
                        root.histGpuUso = h.gpu_uso || []
                        root.histRamGb = h.ram_gb || []
                        root.histVramGb = h.vram_gb || []
                        if (h.ram_total_gb > 0) root.histRamTotal = h.ram_total_gb
                            if (h.vram_total_gb > 0) root.histVramTotal = h.vram_total_gb
                                root.histTick++
                    } catch (e) {}
                }
            }
            disconnectSource(sourceName)
        }
    }

    function procesarEstadoJson(rawStdout) {
        try {
            let info = JSON.parse(rawStdout)
            if (info.daemon_ok !== undefined) root.daemonOk = Boolean(info.daemon_ok)
            if (info.socket_ok !== undefined) root.socketOk = Boolean(info.socket_ok)
            if (info.hw_incompatible !== undefined) root.hwIncompatible = Boolean(info.hw_incompatible)
            if (info.hw_tdp !== undefined) {
                root.hwTdp = info.hw_tdp
                if (info.hw_tdp === "ok") {
                    if (timerTimeoutHw.subEnCurso === "tdp") timerTimeoutHw.stop()
                    if (root.hwTimeoutLocal.tdp) { let c = Object.assign({}, root.hwTimeoutLocal); c.tdp = false; root.hwTimeoutLocal = c }
                }
            }
            if (info.hw_fan !== undefined) {
                root.hwFan = info.hw_fan
                if (info.hw_fan === "ok") {
                    if (timerTimeoutHw.subEnCurso === "fan") timerTimeoutHw.stop()
                    if (root.hwTimeoutLocal.fan) { let c = Object.assign({}, root.hwTimeoutLocal); c.fan = false; root.hwTimeoutLocal = c }
                }
            }
            if (info.hw_rgb !== undefined) {
                root.hwRgb = info.hw_rgb
                if (info.hw_rgb === "ok") {
                    if (timerTimeoutHw.subEnCurso === "rgb") timerTimeoutHw.stop()
                    if (root.hwTimeoutLocal.rgb) { let c = Object.assign({}, root.hwTimeoutLocal); c.rgb = false; root.hwTimeoutLocal = c }
                }
            }
            if (!root.hwTieneFalloParcial) {
                root.hwMenuAbierto = false
                root.hwSubSeleccionado = ""
            }
            if (!root.socketOk) {
                root.cpuMhz = 0
                root.gpuMhz = 0
                root.cpuUso = 0
                root.gpuUso = 0
                root.cpuRpm = 0
                root.gpuRpm = 0
                root.cpuTemp = 0
                root.apuWatts = "0.0"
                return true
            }
            if (info.sync_modos === false && !info.auto_ac_bat && info.perfiles_modo && info.perfiles_modo.desktop) {
                Object.assign(info, info.perfiles_modo.desktop)
            }
            if (info.modelo) root.tituloConsola = info.modelo
            if (info.soporta_rgb !== undefined) root.soportaRgb = Boolean(info.soporta_rgb)
            if (info.soporta_vib !== undefined) root.soportaVib = Boolean(info.soporta_vib)
            if (!root.soportaRgb && !root.soportaVib && root.tabActual === 2) {
                root.tabActual = 0
                }
            root.cpuMhz = info.cpu_mhz || 0
            root.gpuMhz = info.gpu_mhz || 0
            root.cpuUso = info.cpu_uso || 0
            root.gpuUso = info.gpu_uso || 0
            root.cpuRpm = info.cpu_rpm || 0
            root.gpuRpm = info.gpu_rpm || 0
            root.cpuTemp = info.temp || 0
            root.apuWatts = info.watts || "0.0"
            if (info.bat_pct !== undefined) root.batPct = info.bat_pct
            if (info.bat_watts !== undefined) root.batWatts = info.bat_watts
            if (info.bat_tiempo !== undefined) root.batTiempo = info.bat_tiempo
            if (info.tdp_max !== undefined && info.tdp_max > 0) root.maxTdpHw = info.tdp_max
            if (!root.bloqueadoSync && !root.arrastrandoControl) {
                if (info.tdp !== undefined) root.tdpWatts = info.tdp
                if (info.tdp_manual !== undefined) root.tdpManual = info.tdp_manual
                if (info.perfil !== undefined) {
                    var pSys = parseInt(info.perfil)
                    root.perfilEnergia = pSys
                }
                if (!root.tdpManual) root.tdpWatts = (root.perfilEnergia === 0) ? 13 : (root.perfilEnergia === 1 ? 17 : (root.acConectado ? root.maxTdpHw : 25))
                if (info.tdp_boost !== undefined) root.tdpBoost = info.tdp_boost
                if (info.boost !== undefined) root.cpuBoost = info.boost
                if (info.bateria_80 !== undefined) root.cuidadoBateria = info.bateria_80
                if (info.modo_viaje !== undefined) root.modoViaje = info.modo_viaje
                if (info.curva && info.curva.length === 8) {
                    root.curvaPuntos = info.curva.slice()
                    root.curvaActualizada()
                }
                if (info.modo_fan !== undefined) {
                    root.modoActual = (info.modo_fan === "auto") ? 0 : (info.modo_fan === "manual" ? 1 : 2)
                }
                if (info.vincular_fans !== undefined) root.vincularFans = info.vincular_fans
                if (info.fan_pct !== undefined) root.velAmbos = info.fan_pct
                if (info.cpu_pct !== undefined) root.velCpu = info.cpu_pct
                if (info.gpu_pct !== undefined) root.velGpu = info.gpu_pct
                if (info.rgb_modo !== undefined) root.rgbModo = info.rgb_modo
                if (info.rgb && info.rgb.length === 3) {
                    root.rgbR = info.rgb[0]; root.rgbG = info.rgb[1]; root.rgbB = info.rgb[2]
                }
                if (info.rgb_brillo !== undefined) root.rgbBrillo = info.rgb_brillo
                if (info.rgb_vel !== undefined) root.rgbVel = info.rgb_vel
                if (info.sync_modos !== undefined) root.syncModos = info.sync_modos
                if (info.auto_ac_bat !== undefined && !root.bloqueadoAutoAc) root.autoAcBat = Boolean(info.auto_ac_bat)
                if (info.smt !== undefined) root.smtActivo = info.smt
                if (info.gpu_manual !== undefined) root.gpuManual = info.gpu_manual
                if (info.gpu_max !== undefined) root.gpuMaxMhz = info.gpu_max
                if (info.vib_activa !== undefined) root.vibActiva = info.vib_activa
                if (info.vib_pct !== undefined) root.vibPct = info.vib_pct
            }
            if (info.smt_soporta !== undefined) root.smtSoporta = info.smt_soporta
            if (info.gpu_min_mhz !== undefined) root.gpuMinHw = info.gpu_min_mhz
            if (info.gpu_max_mhz !== undefined) root.gpuMaxHw = info.gpu_max_mhz
            if (info.ac_conectado !== undefined) {
                let cambioAc = (root.acConectado !== info.ac_conectado)
                root.acConectado = info.ac_conectado
                if (!root.acConectado && root.maxTdpHw <= 30 && root.tdpWatts > 25) {
                    root.tdpWatts = 25
                }
                if (cambioAc) {
                    if (!root.tdpManual && root.perfilEnergia === 2) {
                        root.tdpWatts = root.acConectado ? root.maxTdpHw : 25
                    }
                }
            }
            return true
        } catch (e) {
            console.warn("AllyNativeControl error:", e)
            return false
        }
    }

    property bool estadoEnCurso: false

    Timer {
        id: watchdogEstado
        interval: 4000
        repeat: false
        onTriggered: {
            if (root.estadoEnCurso) {
                root.estadoEnCurso = false
            }
        }
    }

    function ejecutarEstadoFallback() {
        let rutaSh = scriptPath.toString().replace("file://", "")
        ejecutor.connectSource('/bin/bash "' + rutaSh + '" ' + Date.now())
    }

    function ejecutarComando(args) {
        if (args === "estado") {
            if (root.estadoEnCurso) return
                root.estadoEnCurso = true
                watchdogEstado.restart()
                ejecutor.connectSource('/usr/bin/cat /run/ally-native-control/live_state.json #estado_' + Date.now())
                if (root.graficasAbiertas) {
                    ejecutor.connectSource('/usr/bin/cat /run/ally-native-control/history_60s.json #hist60s_' + Date.now())
                }

        } else {
            let rutaPy = scriptPath.toString().replace("file://", "").replace("estado.sh", "ally_native_control.py")
            ejecutor.connectSource('/usr/bin/python3 "' + rutaPy + '" ' + args + ' #' + Date.now())
        }
    }


    function aplicarPreset(porcentaje) {
        root.vincularFans = true
        root.velAmbos = porcentaje
        guardarConfig()
        ejecutarComando("ambos " + porcentaje + " guardar")
    }

    function actualizarPuntoCurva(indice, nuevoValor) {
        let valorLimpio = Math.round(nuevoValor / 5) * 5
        valorLimpio = Math.max(0, Math.min(100, valorLimpio))
        let copia = root.curvaPuntos.slice()
        copia[indice] = valorLimpio

        for (let i = indice + 1; i < 8; i++) {
            if (copia[i] < valorLimpio) copia[i] = valorLimpio
        }
        for (let i = indice - 1; i >= 0; i--) {
            if (copia[i] > valorLimpio) copia[i] = valorLimpio
        }

        root.curvaPuntos = copia
        root.curvaActualizada()
    }

    function aplicarCurva() {
        guardarConfig()
        ejecutarComando("guardar_curva " + root.curvaPuntos.join(","))
    }

    Timer {
        interval: (root.hwTdp === "reparando" || root.hwFan === "reparando" || root.hwRgb === "reparando") ? 400 : (root.expanded ? 1000 : (root.cpuTemp >= 80 ? 2500 : 8000))
        running: root.visible || root.expanded
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            if (!root.estadoEnCurso) ejecutarComando("estado")
        }
    }




    compactRepresentation: Kirigami.Icon {
        source: root.tdpManual ? Qt.resolvedUrl("../icons/manual.svg") :
                (root.perfilEnergia === 0 ? Qt.resolvedUrl("../icons/leaf.svg") :
                (root.perfilEnergia === 1 ? Qt.resolvedUrl("../icons/balance.svg") :
                Qt.resolvedUrl("../icons/rocket.svg")))
        isMask: true
        color: root.cpuTemp >= 90 ? "#ff1e1e" : Kirigami.Theme.textColor

        SequentialAnimation on opacity {
                    running: root.cpuTemp >= 90
                    loops: Animation.Infinite
                    onRunningChanged: if (!running) parent.opacity = 1.0

                    NumberAnimation { to: 0.2; duration: 400; easing.type: Easing.InOutSine }
                    NumberAnimation { to: 1.0; duration: 400; easing.type: Easing.InOutSine }
                }


        MouseArea {
            anchors.fill: parent
            onClicked: root.expanded = !root.expanded
        }
    }


    fullRepresentation: Item {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 19
        Layout.preferredWidth: Kirigami.Units.gridUnit * 19
        Layout.minimumHeight: mainLayout.implicitHeight + Kirigami.Units.mediumSpacing * 2
        Layout.preferredHeight: Layout.minimumHeight

        MouseArea {
            anchors.fill: parent
            enabled: root.backupMenuAbierto || root.hwMenuAbierto
            onPressed: (mouse) => {
                root.backupMenuAbierto = false
                root.hwMenuAbierto = false
                mouse.accepted = false
            }
        }

        ColumnLayout {
            id: mainLayout
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Kirigami.Units.mediumSpacing
            spacing: Kirigami.Units.smallSpacing

            // Cabecera compacta
            RowLayout {
                Layout.fillWidth: true
                PlasmaComponents.Label {
                    text: root.tituloConsola
                    font.pointSize: 10
                    font.bold: true
                    Layout.fillWidth: true
                }
                Rectangle {
                    enabled: root.socketOk
                    opacity: root.socketOk ? 1.0 : 0.45
                    radius: 5
                    implicitWidth: lblSyncModos.implicitWidth + 14
                    implicitHeight: 20
                    color: root.syncModos ? Qt.rgba(102/255, 192/255, 244/255, 0.18) : Qt.rgba(245/255, 176/255, 65/255, 0.18)
                    border.color: root.syncModos ? "#66c0f4" : "#f5b041"
                    border.width: 1
                    PlasmaComponents.Label {
                        id: lblSyncModos
                        anchors.centerIn: parent
                        text: root.syncModos ? ("🔗 " + t("sync_on")) : ("🔒 " + t("per_mode"))
                        font.pointSize: 7.5
                        font.bold: true
                        color: root.syncModos ? "#66c0f4" : "#f5b041"
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.syncModos = !root.syncModos
                            ejecutarComando("sync_modos " + (root.syncModos ? "1" : "0"))
                            timerRefrescoSync.restart()
                        }
                    }
                    Timer {
                        id: timerRefrescoSync
                        interval: 300
                        repeat: false
                        onTriggered: ejecutarComando("estado")
                    }
                }
                PlasmaComponents.ToolButton {
                    icon.name: "window-pin"
                    icon.width: 16
                    icon.height: 16
                    checkable: true
                    checked: root.hideOnWindowDeactivate === false
                    onToggled: root.hideOnWindowDeactivate = !checked
                }
                Rectangle {
                    radius: 5
                    implicitWidth: lblAcBat.implicitWidth + 14
                    implicitHeight: 20
                    opacity: root.bloqueadoAutoAc ? 0.75 : 1.0
                    color: root.autoAcBat
                    ? Qt.rgba(245/255, 176/255, 65/255, 0.16)
                    : Qt.rgba(56/255, 189/255, 248/255, 0.16)
                    border.color: root.autoAcBat ? "#f5b041" : "#38bdf8"
                    border.width: 1
                    PlasmaComponents.Label {
                        id: lblAcBat
                        anchors.centerIn: parent
                        text: (root.acConectado ? "🔌 AC · " : "🔋 BAT · ") + root.batPct + "%"
                        font.pointSize: 7.5
                        font.bold: true
                        color: root.acConectado ? "#58d68d" : "#f5b041"
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: root.bloqueadoAutoAc ? Qt.BusyCursor : Qt.PointingHandCursor
                        onClicked: {
                            if (root.bloqueadoAutoAc) return
                                root.autoAcBat = !root.autoAcBat
                                root.bloqueadoAutoAc = true
                                ejecutarComando("auto_ac_bat " + (root.autoAcBat ? "1" : "0"))
                                timerRefrescoAutoAc.restart()
                        }
                    }
                    Timer {
                        id: timerRefrescoAutoAc
                        interval: 2500
                        repeat: false
                        onTriggered: {
                            root.bloqueadoAutoAc = false
                            ejecutarComando("estado")
                        }
                    }
                }
                Rectangle {
                    id: btnAlertaHw
                    visible: root.hwTieneFalloParcial
                    width: 16
                    height: 16
                    radius: 8
                    color: root.hwTieneErrorCritico ? "#ef4444" : "#facc15"
                    border.color: "#ffffff"
                    border.width: 1

                    SequentialAnimation on opacity {
                        running: root.hwTieneFalloParcial && !root.hwTieneErrorCritico
                        loops: Animation.Infinite
                        NumberAnimation { from: 1.0; to: 0.45; duration: 700 }
                        NumberAnimation { from: 0.45; to: 1.0; duration: 700 }
                        onRunningChanged: if (!running) parent.opacity = 1.0
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.hwMenuAbierto = !root.hwMenuAbierto
                            if (!root.hwMenuAbierto) root.hwSubSeleccionado = ""
                        }
                    }
                }

            }

            // Tarjeta unificada de telemetría + batería en KDE Plasma
            Rectangle {
                id: tarjetaTelemetriaTop
                Layout.fillWidth: true
                implicitHeight: telWrapper.implicitHeight + 12
                radius: 6
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.06)
                border.width: 1
                border.color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1)

                ColumnLayout {
                    id: telWrapper
                    anchors.fill: parent
                    anchors.margins: 6
                    spacing: 6

                    Item {
                        Layout.fillWidth: true
                        Layout.preferredHeight: gridTelemetria.implicitHeight + 4
                        implicitHeight: gridTelemetria.implicitHeight + 4


                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: -3
                            radius: 5
                            color: root.graficasAbiertas
                            ? Qt.rgba(56/255, 189/255, 248/255, 0.14)
                            : (maTelemetriaTop.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent")
                            border.width: root.graficasAbiertas ? 1 : 0
                            border.color: Qt.rgba(56/255, 189/255, 248/255, 0.35)
                        }


                        // 1. Fila superior: 6 columnas de métricas
                        GridLayout {
                            id: gridTelemetria
                            width: parent.width
                            columns: 6
                            columnSpacing: 6
                            rowSpacing: 2

                            // Títulos
                            PlasmaComponents.Label { text: "CPU"; opacity: 0.6; font.pointSize: 7.5; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: "GPU"; opacity: 0.6; font.pointSize: 7.5; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: "APU"; opacity: 0.6; font.pointSize: 7.5; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: t("consumption"); opacity: 0.6; font.pointSize: 7.5; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: "Fan CPU"; opacity: 0.6; font.pointSize: 7.5; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: "Fan GPU"; opacity: 0.6; font.pointSize: 7.5; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }

                            // Valores
                            ColumnLayout {
                                spacing: 0
                                Layout.fillWidth: true
                                PlasmaComponents.Label { text: root.cpuUso + "%"; font.pointSize: 8.5; font.bold: true; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                                PlasmaComponents.Label { text: (root.cpuMhz / 1000).toFixed(1) + " GHz"; font.pointSize: 7.2; opacity: 0.7; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            }
                            ColumnLayout {
                                spacing: 0
                                Layout.fillWidth: true
                                PlasmaComponents.Label { text: root.gpuUso + "%"; font.pointSize: 8.5; font.bold: true; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                                PlasmaComponents.Label { text: (root.gpuMhz / 1000).toFixed(1) + " GHz"; font.pointSize: 7.2; opacity: 0.7; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            }
                            PlasmaComponents.Label {
                                text: root.cpuTemp + " °C"
                                font.pointSize: 10.5
                                font.bold: true
                                color: {
                                    if (root.rgbModo === "temp" && root.rgbBrillo > 0) {
                                        let tr = rgbIndicadorCirculo.tramoTemp
                                        if (tr === 0) return "#38bdf8"
                                        if (tr === 1) return "#22c55e"
                                        if (tr === 2) return "#eab308"
                                        if (tr === 3) return "#f97316"
                                        return "#ef4444"
                                    }
                                    return root.cpuTemp >= 85 ? "#ef4444" :
                                    root.cpuTemp >= 75 ? "#f97316" :
                                    root.cpuTemp >= 65 ? "#eab308" :
                                    root.cpuTemp >= 49 ? "#22c55e" :
                                    "#38bdf8"
                                }
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                            }

                            PlasmaComponents.Label { text: root.apuWatts + " W"; font.pointSize: 10.5; font.bold: true; color: Kirigami.Theme.positiveTextColor; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: root.cpuRpm + " RPM"; font.pointSize: 9.5; font.bold: true; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                            PlasmaComponents.Label { text: root.gpuRpm + " RPM"; font.pointSize: 9.5; font.bold: true; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                        }
                        MouseArea {
                            id: maTelemetriaTop
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                root.graficasAbiertas = !root.graficasAbiertas
                                if (root.graficasAbiertas) {
                                    ejecutor.connectSource('/usr/bin/cat /run/ally-native-control/history_60s.json #hist60s_' + Date.now())
                                }
                            }
                        }
                    }

                    // Línea divisoria sutil (igual que en Gamescope)
                    Rectangle {
                        Layout.fillWidth: true
                        height: 1
                        color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.08)
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        PlasmaComponents.Label {
                            property real wBatNum: parseFloat(root.batWatts) || 0
                            text: root.acConectado
                            ? (wBatNum < 0.5 ? ("🔋 " + t("battery") + ": " + (root.modoViaje ? t("travel_100") : (root.cuidadoBateria ? t("limit_80") : t("full")))) : ("⚡ " + t("charging") + ": " + root.batWatts + " W"))
                            : ("🔋 " + t("consumption") + ": " + root.batWatts + " W")
                            font.pointSize: 8
                            opacity: 0.85
                            Layout.fillWidth: true
                        }
                        PlasmaComponents.Label {
                            visible: !root.backupMenuAbierto
                            property real wBatNum: parseFloat(root.batWatts) || 0
                            text: root.backupMsgTexto !== ""
                            ? root.backupMsgTexto
                            : (root.acConectado
                            ? ("🔌 " + t("status") + ": " + (wBatNum < 0.5 ? t("idle") : t("in_charge")))
                            : ("⏳ " + t("remaining") + ": " + root.batTiempo))
                            font.pointSize: 8
                            font.bold: true
                            color: root.backupMsgTexto !== "" ? root.backupMsgColor : "#38bdf8"
                        }
                        // Botones expandidos en la misma fila (sin tapar pestañas)
                        RowLayout {
                            visible: root.backupMenuAbierto
                            spacing: 4

                            Rectangle {
                                implicitWidth: lblExpInline.implicitWidth + 10
                                implicitHeight: 18
                                radius: 4
                                color: maExp.containsMouse ? Qt.rgba(102/255, 192/255, 244/255, 0.30) : Qt.rgba(102/255, 192/255, 244/255, 0.14)
                                border.width: 1
                                border.color: "#66c0f4"
                                PlasmaComponents.Label {
                                    id: lblExpInline
                                    anchors.centerIn: parent
                                    text: t("backup_export")
                                    font.pointSize: 7.5
                                    font.bold: true
                                    color: "#66c0f4"
                                }
                                MouseArea {
                                    id: maExp
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.backupMenuAbierto = false
                                        root.backupPrevHide = root.hideOnWindowDeactivate
                                        root.hideOnWindowDeactivate = false
                                        const homeUrl = StandardPaths.standardLocations(StandardPaths.HomeLocation)[0]
                                        dialogExportarBackup.selectedFile = homeUrl + "/ally-native-control-backup.json"
                                        dialogExportarBackup.open()
                                    }
                                }
                            }

                            Rectangle {
                                implicitWidth: lblImpInline.implicitWidth + 10
                                implicitHeight: 18
                                radius: 4
                                color: maImp.containsMouse ? Qt.rgba(88/255, 214/255, 141/255, 0.30) : Qt.rgba(88/255, 214/255, 141/255, 0.14)
                                border.width: 1
                                border.color: "#58d68d"
                                PlasmaComponents.Label {
                                    id: lblImpInline
                                    anchors.centerIn: parent
                                    text: t("backup_import")
                                    font.pointSize: 7.5
                                    font.bold: true
                                    color: "#58d68d"
                                }
                                MouseArea {
                                    id: maImp
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.backupMenuAbierto = false
                                        root.backupPrevHide = root.hideOnWindowDeactivate
                                        root.hideOnWindowDeactivate = false
                                        dialogImportarBackup.open()
                                    }
                                }
                            }
                        }

                        // Botón disparador compacto
                        Rectangle {
                            id: btnBackupToggle
                            width: 22
                            height: 22
                            radius: 4
                            color: root.backupMenuAbierto ? Qt.rgba(1, 1, 1, 0.20) : (maBackupToggle.containsMouse ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(1, 1, 1, 0.08))
                            border.width: 1
                            border.color: root.backupMenuAbierto ? Qt.rgba(1, 1, 1, 0.65) : (maBackupToggle.containsMouse ? Qt.rgba(1, 1, 1, 0.45) : Qt.rgba(1, 1, 1, 0.28))

                            Text {
                                anchors.centerIn: parent
                                text: "💾"
                                font.pixelSize: 13
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                opacity: root.backupMenuAbierto ? 1.0 : (maBackupToggle.containsMouse ? 1.0 : 0.90)
                            }

                            MouseArea {
                                id: maBackupToggle
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.backupMenuAbierto = !root.backupMenuAbierto
                            }
                        }
                    }
                }
            }
            // Selector de Pestañas
            RowLayout {
                visible: root.socketOk
                Layout.fillWidth: true
                spacing: 4

                PlasmaComponents.Button {
                    text: t("tab_tdp")
                    icon.name: "speedometer"
                    font.pointSize: 8
                    Layout.fillWidth: true
                    highlighted: root.tabActual === 0
                    onClicked: {
                        root.tabActual = 0
                        guardarConfig()
                    }
                }
                PlasmaComponents.Button {
                    text: t("tab_fans")
                    icon.source: Qt.resolvedUrl("../icons/fan.svg")
                    font.pointSize: 8
                    Layout.fillWidth: true
                    highlighted: root.tabActual === 1
                    onClicked: {
                        root.tabActual = 1
                        guardarConfig()
                        if (root.modoActual === 2 && root.vistaCurva === 0 && typeof graficoCanvas !== "undefined") graficoCanvas.requestPaint()
                    }
                }
                PlasmaComponents.Button {
                    visible: root.soportaRgb || root.soportaVib
                    text: t("tab_rgb")
                    icon.name: "color-management"
                    font.pointSize: 8
                    Layout.fillWidth: true
                    highlighted: root.tabActual === 2
                    onClicked: {
                        root.tabActual = 2
                        guardarConfig()
                    }
                }
            }
            // TARJETA DE BLOQUEO POR REINICIO PENDIENTE
            Rectangle {
                visible: !root.socketOk
                Layout.fillWidth: true
                Layout.preferredHeight: avisoReinicioCol.implicitHeight + 24
                radius: 6
                color: Qt.rgba(245/255, 176/255, 65/255, 0.12)
                border.width: 1
                border.color: "#f5b041"

                ColumnLayout {
                    id: avisoReinicioCol
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 8
                    Kirigami.Icon {
                        source: "system-reboot"
                        Layout.alignment: Qt.AlignHCenter
                        Layout.preferredWidth: 28
                        Layout.preferredHeight: 28
                        color: "#f5b041"
                    }
                    PlasmaComponents.Label {
                        text: root.hwIncompatible ? t("hw_incompatible") : (root.daemonOk ? t("reboot_required") : t("service_inactive"))
                        font.pointSize: 10
                        font.bold: true
                        color: root.hwIncompatible ? "#ef4444" : "#f59e0b"
                        Layout.alignment: Qt.AlignHCenter
                    }

                    PlasmaComponents.Label {
                        text: root.hwIncompatible ? t("hw_incompatible_desc") : (root.daemonOk ? t("reboot_desc") : t("service_inactive_desc"))
                        font.pointSize: 8.5
                        opacity: 0.85
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignHCenter
                        Layout.fillWidth: true
                    }
                }
            }


            // Tarjeta contenedora para el contenido de las pestañas (TDP / Ventiladores / RGB)
            Rectangle {
                visible: root.socketOk
                Layout.fillWidth: true
                implicitHeight: contenidoTabs.implicitHeight + 16
                radius: 6
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.06)
                border.width: 1
                border.color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1)

                ColumnLayout {
                    id: contenidoTabs
                    property bool tabBloqueada: (root.tabActual === 0 && (root.hwTdp === "error" || Boolean(root.hwTimeoutLocal && root.hwTimeoutLocal.tdp)))
                    || (root.tabActual === 1 && (root.hwFan === "error" || Boolean(root.hwTimeoutLocal && root.hwTimeoutLocal.fan)))
                    || (root.tabActual === 2 && (root.hwRgb === "error" || Boolean(root.hwTimeoutLocal && root.hwTimeoutLocal.rgb)))
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 8
                    spacing: Kirigami.Units.smallSpacing

                    Rectangle {
                        visible: contenidoTabs.tabBloqueada
                        Layout.fillWidth: true
                        implicitHeight: avisoTabCol.implicitHeight + 16
                        radius: 6
                        color: Qt.rgba(239/255, 68/255, 68/255, 0.14)
                        border.width: 1
                        border.color: "#ef4444"

                        ColumnLayout {
                            id: avisoTabCol
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 4

                            RowLayout {
                                Layout.alignment: Qt.AlignHCenter
                                spacing: 6
                                Kirigami.Icon {
                                    source: "dialog-error"
                                    Layout.preferredWidth: 16
                                    Layout.preferredHeight: 16
                                    color: "#f87171"
                                }
                                PlasmaComponents.Label {
                                    text: t("reboot_required")
                                    font.pointSize: 9
                                    font.bold: true
                                    color: "#fca5a5"
                                }
                            }
                            PlasmaComponents.Label {
                                text: t("hw_locked_desc")
                                font.pointSize: 8
                                opacity: 0.9
                                wrapMode: Text.WordWrap
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                        }
                    }
                    // SECCION ENERGIA
                    // PESTAÑA 0: TDP Y ENERGÍA
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.tabActual === 0
                        enabled: !(root.hwTdp === "error" || Boolean(root.hwTimeoutLocal && root.hwTimeoutLocal.tdp))
                        opacity: enabled ? 1.0 : 0.35
                        spacing: Kirigami.Units.smallSpacing

                        RowLayout {
                            Layout.fillWidth: true
                            enabled: !root.tdpManual
                            opacity: !root.tdpManual ? 1.0 : 0.55
                            PlasmaComponents.Label { text: t("power_profile"); font.pointSize: 9; Layout.fillWidth: true }
                            PlasmaComponents.ComboBox {
                                id: comboPerfil
                                font.pointSize: 8
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 8.5
                                textRole: "texto"
                                displayText: root.tdpManual
                                ? t("manual_custom")
                                : (root.perfilEnergia === 0
                                ? (t("quiet") + " (13W)")
                                : (root.perfilEnergia === 1
                                ? (t("balanced") + " (17W)")
                                : (root.acConectado ? (t("performance") + " (30W)") : (t("performance") + " (25W)"))))
                                model: ListModel {
                                    id: modeloPerfil
                                    ListElement { texto: "" }
                                    ListElement { texto: "" }
                                    ListElement { texto: "" }
                                }
                                function refrescarTextos() {
                                    modeloPerfil.setProperty(0, "texto", t("quiet") + " (13W)")
                                    modeloPerfil.setProperty(1, "texto", t("balanced") + " (17W)")
                                    modeloPerfil.setProperty(2, "texto", root.acConectado ? (t("performance") + " (30W)") : (t("performance") + " (25W)"))
                                    comboPerfil.currentIndex = root.perfilEnergia
                                }
                                Component.onCompleted: refrescarTextos()
                                onVisibleChanged: if (visible) refrescarTextos()
                                Connections {
                                    target: root
                                    function onPerfilEnergiaChanged() { comboPerfil.refrescarTextos() }
                                    function onTdpManualChanged() { comboPerfil.refrescarTextos() }
                                    function onAcConectadoChanged() { comboPerfil.refrescarTextos() }
                                }
                                onActivated: (index) => {
                                    pausarSync()
                                    root.perfilEnergia = index
                                    root.tdpManual = false
                                    root.tdpBoost = false
                                    root.tdpWatts = (index === 0) ? 13 : (index === 1 ? 17 : (root.acConectado ? root.maxTdpHw : 25))
                                    ejecutarComando("perfil " + index)
                                }
                            }
                        }

                        Kirigami.Separator { Layout.fillWidth: true }

                        PlasmaComponents.Switch {
                            text: t("manual_tdp_limit")
                            font.pointSize: 9
                            checked: root.tdpManual
                            onToggled: {
                                root.tdpManual = checked
                                pausarSync()
                                guardarConfig()
                                if (checked) {
                                    root.aplicarTodoEnergia()
                                } else {
                                    ejecutarComando("perfil " + root.perfilEnergia)
                                }
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            enabled: root.tdpManual
                            opacity: root.tdpManual ? 1.0 : 0.5
                            spacing: 2

                            RowLayout {
                                Layout.fillWidth: true
                                PlasmaComponents.Label { text: t("tdp_limit"); font.pointSize: 9; Layout.fillWidth: true }
                                PlasmaComponents.Label { text: root.tdpWatts + " W"; font.pointSize: 9.5; font.bold: true }
                            }
                            PlasmaComponents.Slider {
                                id: sliderTdp
                                Layout.fillWidth: true
                                from: 7; to: root.maxTdpActual; stepSize: 1
                                value: root.tdpWatts
                                onToChanged: if (!pressed) value = root.tdpWatts
                                Connections {
                                    target: root
                                    function onTdpWattsChanged() {
                                        if (!sliderTdp.pressed) sliderTdp.value = root.tdpWatts
                                    }
                                }
                                onMoved: {
                                    pausarSync()
                                    root.tdpWatts = Math.round(value)
                                    if (root.tdpWatts < 25) root.tdpBoost = false
                                }
                                onPressedChanged: {
                                    root.arrastrandoControl = pressed
                                    root.pausarSync()
                                    if (!pressed) {
                                        root.aplicarTodoEnergia()
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                PlasmaComponents.Button {
                                    text: "13W"; font.pointSize: 8; Layout.fillWidth: true
                                    highlighted: root.tdpWatts === 13
                                    onClicked: { pausarSync(); root.tdpWatts = 13; root.tdpBoost = false; guardarConfig(); ejecutarComando("tdp 13 0") }
                                }
                                PlasmaComponents.Button {
                                    text: "17W"; font.pointSize: 8; Layout.fillWidth: true
                                    highlighted: root.tdpWatts === 17
                                    onClicked: { pausarSync(); root.tdpWatts = 17; root.tdpBoost = false; guardarConfig(); ejecutarComando("tdp 17 0") }
                                }
                                PlasmaComponents.Button {
                                    text: "25W"; font.pointSize: 8; Layout.fillWidth: true
                                    highlighted: root.tdpWatts === 25
                                    onClicked: { pausarSync(); root.tdpWatts = 25; guardarConfig(); ejecutarComando("tdp 25" + (root.tdpBoost ? " 1" : " 0")) }
                                }
                                PlasmaComponents.Button {
                                    text: "30W"; font.pointSize: 8; Layout.fillWidth: true
                                    enabled: root.acConectado
                                    opacity: root.acConectado ? 1.0 : 0.4
                                    highlighted: root.tdpWatts === 30
                                    onClicked: { pausarSync(); root.tdpWatts = 30; guardarConfig(); ejecutarComando("tdp 30" + (root.tdpBoost ? " 1" : " 0")) }
                                }
                            }
                            PlasmaComponents.Switch {
                                text: t("sppt_fppt_boost")
                                font.pointSize: 9
                                enabled: root.tdpManual && root.tdpWatts >= 25
                                checked: root.tdpBoost
                                onToggled: {
                                    pausarSync()
                                    root.tdpBoost = checked
                                    guardarConfig()
                                    ejecutarComando("tdp " + root.tdpWatts + (checked ? " 1" : " 0"))
                                }
                            }
                        }

                        Kirigami.Separator { Layout.fillWidth: true }

                        PlasmaComponents.Switch {
                            visible: root.smtSoporta
                            text: t("smt_threads")
                            font.pointSize: 9
                            checked: root.smtActivo
                            onToggled: {
                                pausarSync()
                                root.smtActivo = checked
                                ejecutarComando("smt " + (checked ? "1" : "0"))
                            }
                        }

                        PlasmaComponents.Switch {
                            text: "CPU Boost"
                            font.pointSize: 9
                            checked: root.cpuBoost
                            onToggled: {
                                pausarSync()
                                root.cpuBoost = checked
                                guardarConfig()
                                ejecutarComando("boost " + (checked ? "1" : "0"))
                            }
                        }

                        PlasmaComponents.Switch {
                            text: t("battery_care")
                            font.pointSize: 9
                            checked: root.cuidadoBateria
                            enabled: !root.modoViaje
                            opacity: enabled ? 1.0 : 0.45
                            onToggled: {
                                pausarSync()
                                root.cuidadoBateria = checked
                                guardarConfig()
                                ejecutarComando("bateria " + (checked ? "1" : "0"))
                            }
                        }

                        PlasmaComponents.Switch {
                            text: t("travel_100")
                            font.pointSize: 9
                            checked: root.modoViaje
                            enabled: root.cuidadoBateria && root.acConectado
                            opacity: enabled ? 1.0 : 0.45
                            onToggled: {
                                pausarSync()
                                root.modoViaje = checked
                                ejecutarComando("viaje " + (checked ? "1" : "0"))
                            }
                        }

                        Kirigami.Separator { Layout.fillWidth: true }

                        ColumnLayout {
                            Layout.fillWidth: true
                            enabled: root.gpuManual
                            opacity: root.gpuManual ? 1.0 : 0.5
                            spacing: 2

                            RowLayout {
                                Layout.fillWidth: true
                                PlasmaComponents.Label { text: t("max_gpu_clock"); font.pointSize: 9; Layout.fillWidth: true }
                                PlasmaComponents.Label { text: root.gpuMaxMhz + " MHz"; font.pointSize: 9.5; font.bold: true }
                            }
                            PlasmaComponents.Slider {
                                id: sliderGpu
                                Layout.fillWidth: true
                                from: root.gpuMinHw; to: root.gpuMaxHw; stepSize: 100
                                value: root.gpuMaxMhz
                                onToChanged: if (!pressed) value = root.gpuMaxMhz
                                Connections {
                                    target: root
                                    function onGpuMaxMhzChanged() {
                                        if (!sliderGpu.pressed) sliderGpu.value = root.gpuMaxMhz
                                    }
                                }
                                onMoved: {
                                    pausarSync()
                                    root.gpuMaxMhz = Math.round(value / 100) * 100
                                }
                                onPressedChanged: {
                                    root.arrastrandoControl = pressed
                                    pausarSync()
                                    if (!pressed) {
                                        ejecutarComando("gpu manual " + root.gpuMaxMhz)
                                    }
                                }
                            }
                            Item {
                                Layout.fillWidth: true
                                height: 18
                                Repeater {
                                    model: Array(root.gpuMinHw, Math.round((root.gpuMinHw + (root.gpuMaxHw - root.gpuMinHw) * 0.33) / 100) * 100, Math.round((root.gpuMinHw + (root.gpuMaxHw - root.gpuMinHw) * 0.66) / 100) * 100, root.gpuMaxHw)
                                    delegate: Item {
                                        readonly property real pct: (modelData - root.gpuMinHw) / Math.max(1, root.gpuMaxHw - root.gpuMinHw)
                                        readonly property real usableW: sliderGpu.availableWidth - sliderGpu.handle.width
                                        x: sliderGpu.leftPadding + (sliderGpu.handle.width / 2) + (pct * usableW) - (width / 2)
                                        width: 32
                                        height: 18
                                        Rectangle {
                                            width: 2; height: 4; radius: 1
                                            color: root.gpuMaxMhz >= modelData ? "#3daee9" : Qt.rgba(1, 1, 1, 0.3)
                                            anchors.top: parent.top
                                            anchors.horizontalCenter: parent.horizontalCenter
                                        }
                                        PlasmaComponents.Label {
                                            text: modelData + ""
                                            font.pointSize: 7
                                            opacity: 0.75
                                            anchors.bottom: parent.bottom
                                            anchors.horizontalCenter: parent.horizontalCenter
                                        }
                                    }
                                }
                            }
                        }
                        PlasmaComponents.Switch {
                            text: t("manual_gpu_clock")
                            font.pointSize: 9
                            checked: root.gpuManual
                            onToggled: {
                                pausarSync()
                                root.gpuManual = checked
                                if (checked) {
                                    ejecutarComando("gpu manual " + root.gpuMaxMhz)
                                } else {
                                    ejecutarComando("gpu auto")
                                }
                            }
                        }

                    }
                    // SECCION VENTILADORES
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.tabActual === 1
                        enabled: !(root.hwFan === "error" || Boolean(root.hwTimeoutLocal && root.hwTimeoutLocal.fan))
                        opacity: enabled ? 1.0 : 0.35
                        RowLayout {
                            Layout.fillWidth: true
                            PlasmaComponents.Label { text: t("mode"); font.pointSize: 9; Layout.fillWidth: true }
                            PlasmaComponents.ComboBox {
                                font.pointSize: 9
                                Layout.preferredWidth: Kirigami.Units.gridUnit * 8.5
                                model: Array(t("fan_auto_bios"), t("fan_manual_profiles"), t("fan_custom_curve"))
                                currentIndex: root.modoActual
                                onActivated: (index) => {
                                    pausarSync()
                                    root.modoActual = index
                                    guardarConfig()
                                    if (index === 0) {
                                        ejecutarComando("auto")
                                    } else if (index === 1) {
                                        if (root.vincularFans) {
                                            ejecutarComando("ambos " + root.velAmbos + " guardar")
                                        } else {
                                            ejecutarComando("cpu_fan " + root.velCpu)
                                            ejecutarComando("gpu_fan " + root.velGpu)
                                        }
                                    } else if (index === 2) {
                                        aplicarCurva()
                                        if (typeof graficoCanvas !== "undefined") graficoCanvas.requestPaint()
                                    }
                                }
                            }
                        }
                        Kirigami.Separator { Layout.fillWidth: true }
                        Rectangle {
                            visible: root.modoActual === 0
                            Layout.fillWidth: true
                            implicitHeight: lblFanAutoDesc.implicitHeight + 24
                            radius: 8
                            color: Qt.rgba(1, 1, 1, 0.04)
                            border.color: Qt.rgba(1, 1, 1, 0.08)
                            border.width: 1

                            PlasmaComponents.Label {
                                id: lblFanAutoDesc
                                anchors.fill: parent
                                anchors.margins: 20
                                text: t("fan_auto_desc")
                                font.pointSize: 10
                                opacity: 0.75
                                wrapMode: Text.WordWrap
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }

                        // SECCIÓN 1: MANUAL (PERFILES)
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: root.modoActual === 1
                            spacing: Kirigami.Units.smallSpacing

                            Kirigami.Separator { Layout.fillWidth: true }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 4

                                PlasmaComponents.Button {
                                    text: t("fan_quiet")
                                    font.pointSize: 8
                                    Layout.fillWidth: true
                                    highlighted: root.vincularFans && root.velAmbos === 30
                                    onClicked: aplicarPreset(30)
                                }
                                PlasmaComponents.Button {
                                    text: t("fan_balanced")
                                    font.pointSize: 8
                                    Layout.fillWidth: true
                                    highlighted: root.vincularFans && root.velAmbos === 60
                                    onClicked: aplicarPreset(60)
                                }
                                PlasmaComponents.Button {
                                    text: t("fan_turbo")
                                    font.pointSize: 8
                                    Layout.fillWidth: true
                                    highlighted: root.vincularFans && root.velAmbos === 90
                                    onClicked: aplicarPreset(90)
                                }
                            }

                            PlasmaComponents.Switch {
                                text: t("link_cpu_gpu")
                                font.pointSize: 9
                                checked: root.vincularFans
                                onToggled: {
                                    root.vincularFans = checked
                                    guardarConfig()
                                    if (checked) {
                                        ejecutarComando("ambos " + root.velAmbos)
                                    } else {
                                        ejecutarComando("cpu_fan " + root.velCpu)
                                        ejecutarComando("gpu_fan " + root.velGpu)
                                    }
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: root.vincularFans
                                spacing: 0
                                RowLayout {
                                    Layout.fillWidth: true
                                    PlasmaComponents.Label { text: t("both"); font.pointSize: 9; Layout.fillWidth: true }
                                    PlasmaComponents.Label { text: root.velAmbos + "%"; font.pointSize: 9; font.bold: true }
                                }
                                PlasmaComponents.Slider {
                                    id: sliderVelAmbos
                                    Layout.fillWidth: true
                                    from: 0; to: 100; stepSize: 5
                                    value: pressed ? value : root.velAmbos
                                    onMoved: { pausarSync(); root.velAmbos = value }
                                    onPressedChanged: {
                                        root.arrastrandoControl = pressed
                                        pausarSync()
                                        if (!pressed) {
                                            guardarConfig()
                                            ejecutarComando("ambos " + root.velAmbos + " guardar")
                                        }
                                    }
                                    Connections {
                                        target: root
                                        function onVelAmbosChanged() {
                                            if (!sliderVelAmbos.pressed) sliderVelAmbos.value = root.velAmbos
                                        }
                                    }
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: !root.vincularFans
                                spacing: 0
                                RowLayout {
                                    Layout.fillWidth: true
                                    PlasmaComponents.Label { text: "CPU Fan"; font.pointSize: 9; Layout.fillWidth: true }
                                    PlasmaComponents.Label { text: root.velCpu + "%"; font.pointSize: 9; font.bold: true }
                                }
                                PlasmaComponents.Slider {
                                    id: sliderVelCpu
                                    Layout.fillWidth: true
                                    from: 0; to: 100; stepSize: 5
                                    value: pressed ? value : root.velCpu
                                    onMoved: { pausarSync(); root.velCpu = value }
                                    onPressedChanged: {
                                        root.arrastrandoControl = pressed
                                        pausarSync()
                                        if (!pressed) ejecutarComando("cpu_fan " + root.velCpu)
                                    }
                                    Connections {
                                        target: root
                                        function onVelCpuChanged() {
                                            if (!sliderVelCpu.pressed) sliderVelCpu.value = root.velCpu
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    PlasmaComponents.Label { text: "GPU Fan"; font.pointSize: 9; Layout.fillWidth: true }
                                    PlasmaComponents.Label { text: root.velGpu + "%"; font.pointSize: 9; font.bold: true }
                                }
                                PlasmaComponents.Slider {
                                    id: sliderVelGpu
                                    Layout.fillWidth: true
                                    from: 0; to: 100; stepSize: 5
                                    value: pressed ? value : root.velGpu
                                    onMoved: { pausarSync(); root.velGpu = value }
                                    onPressedChanged: {
                                        root.arrastrandoControl = pressed
                                        pausarSync()
                                        if (!pressed) ejecutarComando("gpu_fan " + root.velGpu)
                                    }
                                    Connections {
                                        target: root
                                        function onVelGpuChanged() {
                                            if (!sliderVelGpu.pressed) sliderVelGpu.value = root.velGpu
                                        }
                                    }
                                }
                            }
                        }

                        // SECCIÓN 2: CURVA PERSONALIZADA
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: root.modoActual === 2
                            spacing: Kirigami.Units.smallSpacing

                            Kirigami.Separator { Layout.fillWidth: true }

                            RowLayout {
                                Layout.fillWidth: true
                                PlasmaComponents.Label { text: t("view"); font.pointSize: 9; Layout.fillWidth: true }

                                PlasmaComponents.ToolButton {
                                    icon.name: "edit-undo"
                                    icon.width: 16
                                    icon.height: 16
                                    PlasmaComponents.ToolTip.visible: hovered
                                    PlasmaComponents.ToolTip.text: t("reset_curve_tip")
                                    onClicked: {
                                        root.curvaPuntos = Array(15, 25, 40, 55, 70, 85, 95, 100)
                                        root.curvaActualizada()
                                        root.aplicarCurva()
                                    }
                                }

                                PlasmaComponents.ComboBox {
                                    font.pointSize: 8
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 8.5
                                    model: Array(t("manual_curve"), t("sliders"))
                                    currentIndex: root.vistaCurva
                                    onActivated: (index) => {
                                        root.vistaCurva = index
                                        guardarConfig()
                                        if (index === 0) graficoCanvas.requestPaint()
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                PlasmaComponents.Button {
                                    text: t("fan_quiet")
                                    font.pointSize: 8
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 26
                                    onClicked: {
                                        root.curvaPuntos = Array(5, 10, 15, 20, 30, 40, 50, 60)
                                        root.curvaActualizada()
                                        root.aplicarCurva()
                                    }
                                }
                                PlasmaComponents.Button {
                                    text: t("fan_balanced")
                                    font.pointSize: 8
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 26
                                    onClicked: {
                                        root.curvaPuntos = Array(15, 25, 40, 55, 70, 85, 95, 100)
                                        root.curvaActualizada()
                                        root.aplicarCurva()
                                    }
                                }
                                PlasmaComponents.Button {
                                    text: t("fan_turbo")
                                    font.pointSize: 8
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 26
                                    onClicked: {
                                        root.curvaPuntos = Array(30, 45, 60, 75, 90, 100, 100, 100)
                                        root.curvaActualizada()
                                        root.aplicarCurva()
                                    }
                                }
                            }

                            // VISTA A: GRÁFICO CON EJE Y (100% / 50% / 0%) Y EJE X (30° a 100°)
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: Kirigami.Units.gridUnit * 9.5
                                visible: root.vistaCurva === 0
                                color: Qt.rgba(0, 0, 0, 0.25)
                                radius: 6
                                border.color: Qt.rgba(1, 1, 1, 0.15)
                                border.width: 1

                                Connections {
                                    target: root
                                    function onCurvaPuntosChanged() {
                                        if (root.expanded && graficoCanvas.visible) graficoCanvas.requestPaint()
                                    }
                                    function onCpuTempChanged() {
                                        if (root.expanded && graficoCanvas.visible) graficoCanvas.requestPaint()
                                    }
                                }

                                Canvas {
                                    id: graficoCanvas
                                    anchors.fill: parent
                                    onVisibleChanged: {
                                        if (visible) {
                                            opacity = 0
                                            timerPintar.restart()
                                        }
                                    }
                                    Timer {
                                        id: timerPintar
                                        interval: 120
                                        onTriggered: {
                                            graficoCanvas.requestPaint()
                                            graficoCanvas.opacity = 1
                                        }
                                    }

                                    onPaint: {
                                        let ctx = getContext("2d")
                                        ctx.clearRect(0, 0, width, height)

                                        if (puntosRepeater.count < 8) return

                                            ctx.strokeStyle = "rgba(255, 255, 255, 0.12)"
                                            ctx.lineWidth = 1
                                            let topY = 14
                                            let botY = height - 26
                                            let izqX = 34
                                            let derX = width - 10
                                            for (let k = 0; k <= 5; k++) {
                                                let y = topY + (k / 5.0) * (botY - topY)
                                                ctx.beginPath()
                                                ctx.moveTo(izqX, y)
                                                ctx.lineTo(derX, y)
                                                ctx.stroke()
                                            }

                                            ctx.strokeStyle = "#3daee9"
                                            ctx.beginPath()
                                            for (let i = 0; i < 8; i++) {
                                                let item = puntosRepeater.itemAt(i)
                                                if (item && item.circulo) {
                                                    let centro = mapFromItem(item.circulo, 7, 7)
                                                    if (i === 0) ctx.moveTo(centro.x, centro.y)
                                                        else ctx.lineTo(centro.x, centro.y)
                                                }
                                            }
                                            ctx.stroke()

                                            let tempClamped = Math.max(30, Math.min(100, root.cpuTemp))
                                            let posFraccion = (tempClamped - 30) / 10.0
                                            let idxBajo = Math.min(6, Math.floor(posFraccion))
                                            let idxAlto = idxBajo + 1
                                            let tSegmento = posFraccion - idxBajo

                                            let itemBajo = puntosRepeater.itemAt(idxBajo)
                                            let itemAlto = puntosRepeater.itemAt(idxAlto)
                                            if (itemBajo && itemBajo.circulo && itemAlto && itemAlto.circulo) {
                                                let p1 = mapFromItem(itemBajo.circulo, 7, 7)
                                                let p2 = mapFromItem(itemAlto.circulo, 7, 7)
                                                let curX = p1.x + (p2.x - p1.x) * tSegmento
                                                let curY = p1.y + (p2.y - p1.y) * tSegmento

                                                ctx.fillStyle = root.cpuTemp >= 80 ? "rgba(255, 85, 85, 0.35)" : "rgba(255, 170, 0, 0.35)"
                                                ctx.beginPath()
                                                ctx.arc(curX, curY, 9, 0, Math.PI * 2)
                                                ctx.fill()

                                                ctx.fillStyle = root.cpuTemp >= 80 ? "#ff5555" : "#ffaa00"
                                                ctx.beginPath()
                                                ctx.arc(curX, curY, 5, 0, Math.PI * 2)
                                                ctx.fill()

                                                ctx.strokeStyle = "#ffffff"
                                                ctx.lineWidth = 1.5
                                                ctx.stroke()
                                            }
                                    }
                                    Connections {
                                        target: root
                                        function onCurvaActualizada() { graficoCanvas.requestPaint() }
                                    }
                                }

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 6
                                    spacing: 2

                                    ColumnLayout {
                                        Layout.fillHeight: true
                                        Layout.fillWidth: false
                                        Layout.preferredWidth: 28
                                        Layout.bottomMargin: 13
                                        spacing: 0

                                        Repeater {
                                            model: Array("100%", "80%", "60%", "40%", "20%", "0%")
                                            delegate: Item {
                                                Layout.fillWidth: true
                                                Layout.fillHeight: index < 5
                                                Layout.preferredHeight: index === 5 ? 10 : 1

                                                PlasmaComponents.Label {
                                                    text: modelData
                                                    font.pointSize: 7
                                                    opacity: 0.7
                                                    anchors.right: parent.right
                                                    anchors.top: parent.top
                                                }
                                            }
                                        }
                                    }

                                    Row {
                                        id: filaNodos
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        spacing: 0
                                        onWidthChanged: graficoCanvas.requestPaint()

                                        Repeater {
                                            id: puntosRepeater
                                            model: 8
                                            ColumnLayout {
                                                id: colItem
                                                property alias circulo: puntoVisual
                                                width: filaNodos.width / 8
                                                height: filaNodos.height
                                                spacing: 2

                                                PlasmaComponents.Slider {
                                                    id: nodoSlider
                                                    orientation: Qt.Vertical
                                                    topPadding: 0
                                                    bottomPadding: 0
                                                    implicitWidth: 22
                                                    Layout.preferredWidth: 22
                                                    Layout.fillHeight: true
                                                    Layout.alignment: Qt.AlignHCenter
                                                    from: 0; to: 100; stepSize: 5
                                                    value: root.curvaPuntos[index]
                                                    Connections {
                                                        target: root
                                                        function onCurvaActualizada() {
                                                            if (!nodoSlider.pressed) nodoSlider.value = root.curvaPuntos[index]
                                                        }
                                                    }
                                                    onMoved: {
                                                        root.pausarSync()
                                                        root.actualizarPuntoCurva(index, value)
                                                    }
                                                    onPressedChanged: {
                                                        root.arrastrandoControl = pressed
                                                        root.pausarSync()
                                                        if (!pressed) root.aplicarCurva()
                                                    }
                                                    Rectangle {
                                                        anchors.horizontalCenter: parent.horizontalCenter
                                                        y: 7
                                                        height: parent.height - 14
                                                        width: 1
                                                        color: Qt.rgba(1, 1, 1, 0.12)
                                                        z: -1
                                                    }

                                                    background: Item {
                                                        implicitWidth: 22
                                                        implicitHeight: 100
                                                    }

                                                    handle: Rectangle {
                                                        id: puntoVisual
                                                        x: (nodoSlider.width - width) / 2
                                                        y: nodoSlider.topPadding + nodoSlider.visualPosition * (nodoSlider.availableHeight - height)
                                                        width: 14
                                                        height: 14
                                                        radius: 7
                                                        color: nodoSlider.pressed ? "#3daee9" : "#ffffff"
                                                        border.color: "#3daee9"
                                                        border.width: 2

                                                        Rectangle {
                                                            visible: nodoSlider.pressed
                                                            anchors.bottom: parent.top
                                                            anchors.bottomMargin: 4
                                                            anchors.horizontalCenter: parent.horizontalCenter
                                                            width: 30
                                                            height: 16
                                                            radius: 4
                                                            color: "#3daee9"
                                                            PlasmaComponents.Label {
                                                                anchors.centerIn: parent
                                                                text: Math.round(nodoSlider.value) + "%"
                                                                font.pointSize: 7
                                                                font.bold: true
                                                                color: "#ffffff"
                                                            }
                                                        }
                                                    }
                                                }

                                                PlasmaComponents.Label {
                                                    text: root.curvaTemps[index] + "°"
                                                    font.pointSize: 7
                                                    opacity: 0.7
                                                    Layout.alignment: Qt.AlignHCenter
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            // VISTA B: DESLIZADORES EN CASCADA
                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: root.vistaCurva === 1
                                spacing: 0

                                Repeater {
                                    id: repCurvaSliders
                                    model: 8
                                    RowLayout {
                                        property alias sliderVal: slCurva.value
                                        Layout.fillWidth: true
                                        spacing: 4
                                        PlasmaComponents.Label {
                                            text: root.curvaTemps[index] + " °C"
                                            font.pointSize: 8
                                            Layout.preferredWidth: Kirigami.Units.gridUnit * 2.3
                                            font.bold: true
                                        }
                                        PlasmaComponents.Slider {
                                            id: slCurva
                                            Layout.fillWidth: true
                                            Layout.preferredHeight: 18
                                            from: 0; to: 100; stepSize: 5
                                            Component.onCompleted: slCurva.value = root.curvaPuntos[index]
                                            Connections {
                                                target: root
                                                function onCurvaActualizada() {
                                                    if (!slCurva.pressed) slCurva.value = root.curvaPuntos[index]
                                                }
                                            }
                                            onMoved: {
                                                root.pausarSync()
                                                root.actualizarPuntoCurva(index, value)
                                            }
                                            onPressedChanged: {
                                                root.arrastrandoControl = pressed
                                                root.pausarSync()
                                                if (!pressed) root.aplicarCurva()
                                            }
                                        }
                                        PlasmaComponents.Label {
                                            text: root.curvaPuntos[index] + "%"
                                            font.pointSize: 8
                                            Layout.preferredWidth: Kirigami.Units.gridUnit * 2.2
                                            horizontalAlignment: Text.AlignRight
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // PESTAÑA 3: ILUMINACION RGB (oculta automáticamente en ROG Xbox Ally)
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.tabActual === 2 && (root.soportaRgb || root.soportaVib)
                        enabled: !(root.hwRgb === "error" || Boolean(root.hwTimeoutLocal && root.hwTimeoutLocal.rgb))
                        opacity: enabled ? 1.0 : 0.35
                        spacing: Kirigami.Units.smallSpacing
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: root.soportaRgb
                            spacing: Kirigami.Units.smallSpacing
                            RowLayout {
                                Layout.fillWidth: true
                                PlasmaComponents.Switch {
                                    text: t("joystick_lighting")
                                    font.pointSize: 9
                                    Layout.fillWidth: true
                                    checked: root.rgbBrillo > 0
                                    onToggled: {
                                        if (checked) {
                                            root.rgbBrillo = root.rgbBrilloPrevio > 0 ? root.rgbBrilloPrevio : 80
                                        } else {
                                            root.rgbBrilloPrevio = root.rgbBrillo
                                            root.rgbBrillo = 0
                                        }
                                        root.aplicarRgb()
                                    }
                                }
                                Rectangle {
                                    id: rgbIndicadorCirculo
                                    width: 22; height: 22; radius: 11
                                    clip: true
                                    property int tramoTemp: 0

                                    color: {
                                        if (root.rgbBrillo === 0) return "#222222"
                                        if (root.rgbModo === "temp") {
                                            var t = root.cpuTemp
                                            var p = tramoTemp
                                            var nuevo = 0
                                            if (t >= 90 || (p === 5 && t > 88)) nuevo = 5
                                            else if (t > 85 || (p >= 4 && t > 83)) nuevo = 4
                                            else if (t > 75 || (p >= 3 && t > 73)) nuevo = 3
                                            else if (t > 65 || (p >= 2 && t > 63)) nuevo = 2
                                            else if (t > 48 || (p >= 1 && t > 46)) nuevo = 1
                                            if (nuevo !== p) tramoTemp = nuevo

                                            if (nuevo === 0) return Qt.rgba(0, 210/255, 1, 1)   // Azul / cian
                                            if (nuevo === 1) return Qt.rgba(0, 1, 0, 1)         // Verde
                                            if (nuevo === 2) return Qt.rgba(1, 220/255, 0, 1)   // Amarillo
                                            if (nuevo === 3) return Qt.rgba(1, 65/255, 0, 1)    // Naranja
                                            return Qt.rgba(1, 0, 0, 1)                          // Rojo (tramo 4 y 5)
                                        }
                                        if (root.rgbModo === "hora") {
                                            let h = new Date().getHours()
                                            if (h >= 7 && h < 13) return Qt.rgba(1, 1, 1, 1)
                                            if (h >= 13 && h < 20) return Qt.rgba(0, 210/255, 1, 1)
                                            return Qt.rgba(1, 0, 0, 1)
                                        }
                                        if (root.rgbModo === "bateria") {
                                            if (root.acConectado || root.batPct > 60) return Qt.rgba(0, 1, 0, 1)
                                            if (root.batPct >= 25) return Qt.rgba(1, 165/255, 0, 1)
                                            if (root.batPct > 10) return Qt.rgba(1, 110/255, 0, 1)
                                            return Qt.rgba(1, 0, 0, 1)
                                        }
                                        return Qt.rgba(root.rgbR / 255, root.rgbG / 255, root.rgbB / 255, 1)
                                    }
                                    border.color: "#ffffff"; border.width: 1.5

                                    SequentialAnimation on opacity {
                                        id: animPulsoCirculo
                                        property bool alertaTemp: rgbIndicadorCirculo.tramoTemp === 5 && root.rgbModo === "temp"
                                        loops: Animation.Infinite
                                        running: root.expanded && root.visible && root.rgbBrillo > 0 && (root.rgbModo === "respiracion" || alertaTemp)
                                        NumberAnimation {
                                            from: 1.0; to: 0.25
                                            duration: animPulsoCirculo.alertaTemp ? 350 : (root.rgbVel === 1 ? 1800 : (root.rgbVel === 3 ? 350 : 1000))
                                        }
                                        NumberAnimation {
                                            from: 0.25; to: 1.0
                                            duration: animPulsoCirculo.alertaTemp ? 350 : (root.rgbVel === 1 ? 1800 : (root.rgbVel === 3 ? 350 : 1000))
                                        }
                                        onRunningChanged: if (!running) rgbIndicadorCirculo.opacity = 1.0
                                    }


                                    Rectangle {
                                        anchors.fill: parent
                                        radius: 11
                                        visible: root.rgbBrillo > 0 && (root.rgbModo === "ciclo" || root.rgbModo === "arcoiris")
                                        gradient: Gradient {
                                            orientation: Gradient.Horizontal
                                            GradientStop { position: 0.0; color: "#ff0000" }
                                            GradientStop { position: 0.33; color: "#00ff00" }
                                            GradientStop { position: 0.66; color: "#00d2ff" }
                                            GradientStop { position: 1.0; color: "#a528ff" }
                                        }
                                        RotationAnimator on rotation {
                                            from: 0; to: 360
                                            duration: root.rgbVel === 1 ? 4500 : (root.rgbVel === 3 ? 1200 : 2500)
                                            loops: Animation.Infinite
                                            running: root.expanded && root.visible && root.rgbBrillo > 0 && (root.rgbModo === "ciclo" || root.rgbModo === "arcoiris")
                                        }
                                    }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                enabled: root.rgbBrillo > 0
                                opacity: root.rgbBrillo > 0 ? 1.0 : 0.45
                                PlasmaComponents.Label { text: t("mode"); font.pointSize: 9; Layout.fillWidth: true }
                                PlasmaComponents.ComboBox {
                                    font.pointSize: 8.5
                                    Layout.preferredWidth: Kirigami.Units.gridUnit * 8.5
                                    readonly property var modosLista: Array("fijo", "respiracion", "ciclo", "arcoiris", "temp", "bateria", "hora")
                                    model: [t("rgb_fixed_color"), t("rgb_breathing"), t("rgb_color_cycle"), t("rgb_rainbow"), t("rgb_apu_temp"), t("rgb_bat_level"), t("rgb_time_cycle")]
                                    currentIndex: Math.max(0, modosLista.indexOf(root.rgbModo))
                                    onActivated: (index) => {
                                        root.rgbModo = modosLista[index]
                                        root.aplicarRgb()
                                    }
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: root.rgbModo !== "ciclo" && root.rgbModo !== "arcoiris"
                                enabled: root.rgbBrillo > 0
                                opacity: root.rgbBrillo > 0 ? 1.0 : 0.45
                                spacing: 0
                                RowLayout {
                                    Layout.fillWidth: true
                                    PlasmaComponents.Label { text: t("brightness"); font.pointSize: 9; Layout.fillWidth: true }
                                    PlasmaComponents.Label { text: root.rgbBrillo + "%"; font.pointSize: 9; font.bold: true }
                                }
                                PlasmaComponents.Slider {
                                    id: sliderRgbBrillo
                                    Layout.fillWidth: true
                                    from: 5; to: 100; stepSize: 5
                                    value: pressed ? value : Math.max(5, root.rgbBrillo)
                                    onMoved: {
                                        root.pausarSync()
                                        root.rgbBrillo = value
                                        root.aplicarRgbEnVivo()
                                    }
                                    onPressedChanged: {
                                        root.arrastrandoControl = pressed
                                        root.pausarSync()
                                        if (!pressed) {
                                            timerRgbLive.stop()
                                            root.rgbBrilloPrevio = root.rgbBrillo
                                            root.aplicarRgb()
                                        }
                                    }
                                    Connections {
                                        target: root
                                        function onRgbBrilloChanged() {
                                            if (!sliderRgbBrillo.pressed) sliderRgbBrillo.value = root.rgbBrillo
                                        }
                                    }
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: root.rgbModo === "respiracion" || root.rgbModo === "ciclo" || root.rgbModo === "arcoiris"
                                enabled: root.rgbBrillo > 0
                                opacity: root.rgbBrillo > 0 ? 1.0 : 0.45
                                spacing: 0
                                RowLayout {
                                    Layout.fillWidth: true
                                    PlasmaComponents.Label { text: t("speed"); font.pointSize: 9; Layout.fillWidth: true }
                                    PlasmaComponents.Label {
                                        text: root.rgbVel === 1 ? t("slow") : (root.rgbVel === 3 ? t("fast") : t("medium"))
                                        font.pointSize: 9; font.bold: true
                                    }
                                }
                                PlasmaComponents.Slider {
                                    id: sliderRgbVel
                                    Layout.fillWidth: true
                                    from: 1; to: 3; stepSize: 1
                                    value: pressed ? value : root.rgbVel
                                    onMoved: {
                                        root.pausarSync()
                                        root.rgbVel = value
                                    }
                                    onPressedChanged: {
                                        root.arrastrandoControl = pressed
                                        root.pausarSync()
                                        if (!pressed) root.aplicarRgb()
                                    }
                                    Connections {
                                        target: root
                                        function onRgbVelChanged() {
                                            if (!sliderRgbVel.pressed) sliderRgbVel.value = root.rgbVel
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    PlasmaComponents.Label { text: t("slow"); font.pointSize: 7.5; opacity: 0.7; Layout.fillWidth: true }
                                    PlasmaComponents.Label { text: t("fast"); font.pointSize: 7.5; opacity: 0.7 }
                                }
                            }

                            // Controles de color (solo visibles en modo Fijo y Respiración)
                            ColumnLayout {
                                Layout.fillWidth: true
                                visible: root.rgbModo === "fijo" || root.rgbModo === "respiracion"
                                enabled: root.rgbBrillo > 0
                                opacity: root.rgbBrillo > 0 ? 1.0 : 0.45
                                spacing: Kirigami.Units.smallSpacing

                                Kirigami.Separator { Layout.fillWidth: true }

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Repeater {
                                        model: Array(
                                            { r: 255, g: 0, b: 0 },     // Rojo
                                            { r: 0, g: 210, b: 255 },   // Cian
                                            { r: 165, g: 40, b: 255 },  // Morado / Violeta
                                            { r: 0, g: 255, b: 0 },     // Verde
                                            { r: 255, g: 110, b: 0 },   // Naranja
                                            { r: 255, g: 165, b: 0 },   // Amarillo
                                            { r: 255, g: 255, b: 255 }  // Blanco
                                        )
                                        delegate: Rectangle {
                                            Layout.fillWidth: true
                                            height: 22; radius: 6
                                            color: Qt.rgba(modelData.r / 255, modelData.g / 255, modelData.b / 255, 1)
                                            border.color: (root.rgbR === modelData.r && root.rgbG === modelData.g && root.rgbB === modelData.b) ? "#ffffff" : "transparent"
                                            border.width: 2
                                            MouseArea {
                                                anchors.fill: parent
                                                onClicked: {
                                                    root.rgbR = modelData.r; root.rgbG = modelData.g; root.rgbB = modelData.b
                                                    root.aplicarRgb()
                                                }
                                            }
                                        }
                                    }
                                }

                                Repeater {
                                    model: Array(
                                        { label: "R", col: "#ff5555", prop: "rgbR" },
                                        { label: "G", col: "#55dd77", prop: "rgbG" },
                                        { label: "B", col: "#44aaff", prop: "rgbB" }
                                    )
                                    delegate: RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 6
                                        PlasmaComponents.Label { text: modelData.label; color: modelData.col; font.bold: true; font.pointSize: 8.5; Layout.preferredWidth: 14 }
                                        PlasmaComponents.Slider {
                                            id: sliderRgbCanal
                                            Layout.fillWidth: true; Layout.preferredHeight: 18
                                            from: 0; to: 255; stepSize: 5
                                            value: pressed ? value : root[modelData.prop]
                                            onMoved: {
                                                root.pausarSync()
                                                root[modelData.prop] = value
                                                root.aplicarRgbEnVivo()
                                            }
                                            onPressedChanged: {
                                                root.arrastrandoControl = pressed
                                                root.pausarSync()
                                                if (!pressed) root.aplicarRgb()
                                            }
                                        }
                                        Connections {
                                            target: root
                                            function onRgbRChanged() { if (modelData.prop === "rgbR" && !sliderRgbCanal.pressed) sliderRgbCanal.value = root.rgbR }
                                            function onRgbGChanged() { if (modelData.prop === "rgbG" && !sliderRgbCanal.pressed) sliderRgbCanal.value = root.rgbG }
                                            function onRgbBChanged() { if (modelData.prop === "rgbB" && !sliderRgbCanal.pressed) sliderRgbCanal.value = root.rgbB }
                                        }
                                        PlasmaComponents.Label { text: root[modelData.prop]; font.pointSize: 8; Layout.preferredWidth: 24; horizontalAlignment: Text.AlignRight }
                                    }
                                }
                            }
                        }
                        // SECCION DE VIBRACION DE MANDO
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.topMargin: Kirigami.Units.largeSpacing
                            visible: root.soportaVib
                            spacing: Kirigami.Units.smallSpacing

                            Kirigami.Separator { Layout.fillWidth: true }

                            RowLayout {
                                Layout.fillWidth: true
                                Layout.topMargin: Kirigami.Units.mediumSpacing
                                PlasmaComponents.Switch {
                                    text: t("vibration")
                                    font.pointSize: 9
                                    font.bold: true
                                    Layout.fillWidth: true
                                    checked: root.vibActiva
                                    onToggled: {
                                        root.vibActiva = checked
                                        root.aplicarVibracion(checked ? "ambos" : "")
                                    }
                                }
                                PlasmaComponents.Label {
                                    text: root.vibActiva ? (root.vibPct + "%") : "OFF"
                                    font.pointSize: 9
                                    font.bold: true
                                    opacity: root.vibActiva ? 1.0 : 0.5
                                }
                            }

                            PlasmaComponents.Slider {
                                id: sliderVib
                                Layout.fillWidth: true
                                enabled: root.vibActiva
                                opacity: root.vibActiva ? 1.0 : 0.45
                                from: 10; to: 100; stepSize: 5
                                value: pressed ? value : Math.max(10, root.vibPct)

                                property int valorAlEmpezar: Math.max(10, root.vibPct)
                                property bool movidoPorTecla: false

                                Keys.onPressed: function(event) {
                                    if (event.key === Qt.Key_Left || event.key === Qt.Key_Right) {
                                        if (!event.isAutoRepeat) {
                                            valorAlEmpezar = value
                                            movidoPorTecla = true
                                        }
                                        if (event.key === Qt.Key_Left) decrease()
                                        else increase()
                                        pausarSync()
                                        root.vibPct = value
                                        event.accepted = true
                                    }
                                }

                                Keys.onReleased: function(event) {
                                    if ((event.key === Qt.Key_Left || event.key === Qt.Key_Right) && !event.isAutoRepeat) {
                                        movidoPorTecla = false
                                        if (value !== valorAlEmpezar) {
                                            root.aplicarVibracion("ambos")
                                        }
                                    }
                                }

                                onMoved: {
                                    pausarSync()
                                    root.vibPct = value
                                }

                                onPressedChanged: {
                                    root.arrastrandoControl = pressed
                                    pausarSync()
                                    if (pressed) {
                                        if (!movidoPorTecla) valorAlEmpezar = value
                                    } else {
                                        if (movidoPorTecla) return
                                            if (value !== valorAlEmpezar) {
                                                root.aplicarVibracion("ambos")
                                            }
                                    }
                                }
                                Connections {
                                    target: root
                                    function onVibPctChanged() {
                                        if (!sliderVib.pressed) sliderVib.value = Math.max(10, root.vibPct)
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Item { Layout.fillHeight: true }
        }
        //SECCION VENTANITA DE HW
        // Ventanita flotante de diagnóstico HW (3 cuadros si amarillo, aviso de reinicio si rojo)
        Rectangle {
            id: ventanaDiagHw
            visible: root.hwTieneFalloParcial && root.hwMenuAbierto
            z: 999
            onVisibleChanged: {
                if (visible && ventanaDiagHw.parent && btnAlertaHw) {
                    let p = btnAlertaHw.mapToItem(ventanaDiagHw.parent, btnAlertaHw.width, btnAlertaHw.height);
                    x = Math.max(8, p.x - width);
                    y = p.y + 4;
                }
            }
            width: (root.hwTieneErrorCritico ? rowDiagReboot.implicitWidth : rowDiagIcons.implicitWidth) + 14
            height: 28
            radius: 7
            color: Qt.rgba(24/255, 27/255, 32/255, 0.96)
            border.width: 1.5
            border.color: root.hwTieneErrorCritico ? "#ef4444" : "#facc15"

            // Modo 1: Amarillo (3 cuadros reparables)
            RowLayout {
                id: rowDiagIcons
                visible: !root.hwTieneErrorCritico
                anchors.centerIn: parent
                spacing: 5

                Repeater {
                    model: [
                        { key: "tdp", ico: "speedometer", isUrl: false, mask: true },
                        { key: "fan", ico: "../icons/fan.svg", isUrl: true, mask: true },
                        { key: "rgb", ico: "color-management", isUrl: false, mask: false }
                    ]
                    delegate: Rectangle {
                        readonly property string st: root.estadoSubHw(modelData.key)
                        readonly property bool ok: st === "ok"
                        readonly property bool err: st === "error"
                        readonly property bool reparando: st === "reparando"
                        readonly property bool armado: (root.hwSubSeleccionado === modelData.key && st === "alerta") || reparando

                        width: 22; height: 20; radius: 5
                        color: ok ? Qt.rgba(34/255, 197/255, 94/255, 0.18)
                        : (err ? Qt.rgba(239/255, 68/255, 68/255, 0.25)
                        : Qt.rgba(250/255, 204/255, 21/255, armado ? 0.35 : 0.18))
                        border.width: armado ? 1.5 : 1
                        border.color: ok ? "#22c55e" : (err ? "#ef4444" : "#facc15")

                        Kirigami.Icon {
                            id: icoDiagItem
                            anchors.centerIn: parent
                            width: 13; height: 13
                            isMask: armado ? true : modelData.mask
                            source: armado ? "view-refresh" : (modelData.isUrl ? Qt.resolvedUrl(modelData.ico) : modelData.ico)
                            color: ok ? "#22c55e" : (err ? "#ef4444" : "#facc15")

                            RotationAnimator on rotation {
                                from: 0; to: 360
                                duration: 750
                                loops: Animation.Infinite
                                running: reparando
                                onRunningChanged: if (!running) icoDiagItem.rotation = 0
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            enabled: st === "alerta"
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: {
                                if (root.hwSubSeleccionado === modelData.key) {
                                    root.iniciarReparacionHw(modelData.key)
                                } else {
                                    root.hwSubSeleccionado = modelData.key
                                }
                            }
                        }
                    }
                }
            }

            // Modo 2: Rojo (tras 2 intentos fallidos o timeout -> pide reiniciar)
            RowLayout {
                id: rowDiagReboot
                visible: root.hwTieneErrorCritico
                anchors.centerIn: parent
                spacing: 5

                Kirigami.Icon {
                    Layout.preferredWidth: 13
                    Layout.preferredHeight: 13
                    isMask: true
                    source: "system-reboot"
                    color: "#ef4444"
                }

                PlasmaComponents.Label {
                    text: t("hw_reboot_needed")
                    font.pointSize: 8
                    font.bold: true
                    color: "#ef4444"
                }
            }
        }


        //SECCION DE GRAFICOS
        // Cerrar gráficas al hacer clic fuera de la ventana flotante
        MouseArea {
            visible: root.graficasAbiertas
            anchors.fill: parent
            z: 849
            onClicked: root.graficasAbiertas = false
        }
        // Ventanita flotante de Historial 60s (Térmica/W, CPU/GPU, RAM/VRAM)
        Rectangle {
            id: ventanaGraficas60s
            visible: root.graficasAbiertas
            z: 850
            x: tarjetaTelemetriaTop.mapToItem(ventanaGraficas60s.parent, 0, 0).x
            y: tarjetaTelemetriaTop.mapToItem(ventanaGraficas60s.parent, 0, tarjetaTelemetriaTop.height).y + 2
            width: tarjetaTelemetriaTop.width
            height: 226
            radius: 10
            color: Qt.rgba(22/255, 25/255, 30/255, 0.97)
            border.width: 1
            border.color: Qt.rgba(56/255, 189/255, 248/255, 0.35)
            Connections {
                target: root
                function onHistTickChanged() {
                    if (ventanaGraficas60s.visible) {
                        canvasGrafica1.requestPaint()
                        canvasGrafica2.requestPaint()
                    }
                }
            }

            function statsLista(arr) {
                if (!arr || arr.length === 0) return { min: 0, max: 0, act: 0 }
                let mn = arr[0], mx = arr[0]
                for (let i = 1; i < arr.length; i++) {
                    if (arr[i] < mn) mn = arr[i]
                        if (arr[i] > mx) mx = arr[i]
                }
                return { min: mn, max: mx, act: arr[arr.length - 1] }
            }

            function dibujarLinea(ctx, arr, w, h, minV, maxV, colorLinea, colorRelleno, punteada, etiquetaPunta) {
                if (!arr || arr.length < 2) return null
                    let rango = (maxV - minV) > 0.1 ? (maxV - minV) : 1
                    let ultX = 0, ultY = 0
                    ctx.save()
                    ctx.beginPath()
                    if (punteada) ctx.setLineDash([4, 3])
                        for (let i = 0; i < arr.length; i++) {
                            let x = (i / 59.0) * (w - 8) + 4
                            let norm = Math.max(0, Math.min(1, (arr[i] - minV) / rango))
                            let y = h - 7 - norm * (h - 16)
                            if (i === 0) ctx.moveTo(x, y)
                                else ctx.lineTo(x, y)
                                    ultX = x
                                    ultY = y
                        }
                        ctx.strokeStyle = colorLinea
                        ctx.lineWidth = 1.8
                        ctx.stroke()
                        ctx.setLineDash([])
                        if (colorRelleno) {
                            ctx.lineTo(ultX, h)
                            ctx.lineTo(4, h)
                            ctx.closePath()
                            ctx.fillStyle = colorRelleno
                            ctx.fill()
                        }

                        // Puntito en el valor actual
                        ctx.beginPath()
                        ctx.arc(ultX, ultY, 2.7, 0, Math.PI * 2)
                        ctx.fillStyle = colorLinea
                        ctx.fill()
                        ctx.lineWidth = 1.2
                        ctx.strokeStyle = "#111116"
                        ctx.stroke()
                        ctx.restore()

                        if (!etiquetaPunta) return null
                            return { x: ultX, y: ultY, texto: etiquetaPunta, color: colorLinea }
            }

            function dibujarPastilla(ctx, info, w, h, evitarY) {
                if (!info) return -1
                    ctx.save()
                    ctx.font = "bold 9.5px sans-serif"
                    let tw = ctx.measureText(info.texto).width
                    let boxW = tw + 8
                    let boxH = 14
                    let bx = (info.x + 5 + boxW <= w - 2) ? (info.x + 5) : (info.x - 6 - boxW)
                    let by = Math.max(2, Math.min(h - boxH - 2, info.y - boxH / 2))

                    // Anti-solapamiento con separación limpia (boxH + 4)
                    if (evitarY !== undefined && evitarY >= 0 && Math.abs(by - evitarY) < (boxH + 4)) {
                        if (by <= evitarY) {
                            by = Math.max(2, evitarY - boxH - 4)
                            if (Math.abs(by - evitarY) < (boxH + 4)) by = Math.min(h - boxH - 2, evitarY + boxH + 4)
                        } else {
                            by = Math.min(h - boxH - 2, evitarY + boxH + 4)
                            if (Math.abs(by - evitarY) < (boxH + 4)) by = Math.max(2, evitarY - boxH - 4)
                        }
                    }

                    let r = 3
                    ctx.beginPath()
                    ctx.moveTo(bx + r, by)
                    ctx.lineTo(bx + boxW - r, by)
                    ctx.arcTo(bx + boxW, by, bx + boxW, by + r, r)
                    ctx.lineTo(bx + boxW, by + boxH - r)
                    ctx.arcTo(bx + boxW, by + boxH, bx + boxW - r, by + boxH, r)
                    ctx.lineTo(bx + r, by + boxH)
                    ctx.arcTo(bx, by + boxH, bx, by + boxH - r, r)
                    ctx.lineTo(bx, by + r)
                    ctx.arcTo(bx, by, bx + r, by, r)
                    ctx.closePath()
                    ctx.fillStyle = "rgba(18, 22, 28, 0.95)"
                    ctx.fill()
                    ctx.lineWidth = 1
                    ctx.strokeStyle = info.color
                    ctx.stroke()

                    ctx.fillStyle = info.color
                    ctx.fillText(info.texto, bx + 4, by + 10.5)
                    ctx.restore()
                    return by
            }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 5

                // Cabecera con selector de 3 vistas y cerrar
                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 22
                    spacing: 4

                    Repeater {
                        model: [t("graph_tab_thermal"), t("graph_tab_load"), t("graph_tab_mem")]
                        delegate: Rectangle {
                            Layout.fillWidth: true
                            height: 22
                            radius: 5
                            color: root.graficaVista === index ? Qt.rgba(56/255, 189/255, 248/255, 0.25) : Qt.rgba(1, 1, 1, 0.05)
                            border.width: root.graficaVista === index ? 1 : 0
                            border.color: "#38bdf8"
                            PlasmaComponents.Label {
                                anchors.centerIn: parent
                                text: modelData
                                font.pointSize: 7.5
                                font.bold: root.graficaVista === index
                                color: root.graficaVista === index ? "#38bdf8" : "#cbd5e1"
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.graficaVista = index
                                    canvasGrafica1.requestPaint()
                                    canvasGrafica2.requestPaint()
                                }
                            }
                        }
                    }

                    Rectangle {
                        width: 22; height: 22; radius: 5
                        color: maCerrarGraf.containsMouse ? Qt.rgba(239/255, 68/255, 68/255, 0.25) : Qt.rgba(1, 1, 1, 0.05)
                        PlasmaComponents.Label {
                            anchors.centerIn: parent
                            text: "✕"
                            font.pointSize: 8
                            color: "#94a3b8"
                        }
                        MouseArea {
                            id: maCerrarGraf
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.graficasAbiertas = false
                        }
                    }
                }

                // Etiquetas Gráfica 1
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 16
                    implicitHeight: 16
                    property var s1: root.graficaVista === 0 ? ventanaGraficas60s.statsLista(root.histTemp)
                    : (root.graficaVista === 1 ? ventanaGraficas60s.statsLista(root.histGpuUso)
                    : ventanaGraficas60s.statsLista(root.histRamGb))
                    PlasmaComponents.Label {
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.graficaVista === 0 ? (t("graph_temp_apu") + ": " + parent.s1.act + " °C")
                        : (root.graficaVista === 1 ? (t("graph_usage_cpu") + ": " + parent.s1.act + "%")
                        : ("RAM: " + parent.s1.act + " / " + root.histRamTotal + " GB"))
                        font.pointSize: 8; font.bold: true
                        color: root.graficaVista === 0 ? "#fb7185" : (root.graficaVista === 1 ? "#a855f7" : "#38bdf8")
                    }
                    PlasmaComponents.Label {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.graficaVista === 0 ? (t("graph_min") + " " + parent.s1.min + "° · " + t("graph_max") + " " + parent.s1.max + "°")
                        : (root.graficaVista === 1 ? (t("graph_min") + " " + parent.s1.min + "% · " + t("graph_max") + " " + parent.s1.max + "%")
                        : (t("graph_min") + " " + parent.s1.min + " · " + t("graph_max") + " " + parent.s1.max + " GB"))
                        font.pointSize: 7.5; opacity: 0.85
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 6
                    color: Qt.rgba(0, 0, 0, 0.28)
                    Canvas {
                        id: canvasGrafica1
                        anchors.fill: parent
                        onVisibleChanged: if (visible) requestPaint()
                        onWidthChanged: if (width > 0) requestPaint()
                        onHeightChanged: if (height > 0) requestPaint()
                        onPaint: {
                            let ctx = getContext("2d")
                            ctx.clearRect(0, 0, width, height)
                            if (root.graficaVista === 0) {
                                let v = root.histTemp.length > 0 ? (root.histTemp[root.histTemp.length - 1] + "°") : ""
                                let p = ventanaGraficas60s.dibujarLinea(ctx, root.histTemp, width, height, 30, 95, "#f87171", "rgba(248, 113, 113, 0.18)", false, v)
                                if (p) ventanaGraficas60s.dibujarPastilla(ctx, p, width, height)
                            } else if (root.graficaVista === 1) {
                                let v = root.histGpuUso.length > 0 ? (root.histGpuUso[root.histGpuUso.length - 1] + "%") : ""
                                let p = ventanaGraficas60s.dibujarLinea(ctx, root.histGpuUso, width, height, 0, 100, "#a855f7", "rgba(168, 85, 247, 0.18)", false, v)
                                if (p) ventanaGraficas60s.dibujarPastilla(ctx, p, width, height)
                            } else {
                                let v = root.histRamGb.length > 0 ? (root.histRamGb[root.histRamGb.length - 1] + "G") : ""
                                let p = ventanaGraficas60s.dibujarLinea(ctx, root.histRamGb, width, height, 0, root.histRamTotal, "#38bdf8", "rgba(56, 189, 248, 0.18)", false, v)
                                if (p) ventanaGraficas60s.dibujarPastilla(ctx, p, width, height)
                            }
                        }
                    }
                }

                // Etiquetas Gráfica 2
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 16
                    implicitHeight: 16
                    property var s2: root.graficaVista === 0 ? ventanaGraficas60s.statsLista(root.histWatts)
                    : (root.graficaVista === 1 ? ventanaGraficas60s.statsLista(root.histCpuUso)
                    : ventanaGraficas60s.statsLista(root.histVramGb))
                    property var sBat: ventanaGraficas60s.statsLista(root.histBatWatts)
                    PlasmaComponents.Label {
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.RichText
                        text: root.graficaVista === 0
                        ? (t("graph_power_apu") + ": " + parent.s2.act + " W"
                        + (parent.sBat.act > 0
                        ? (" <font color='#64748b'>|</font> <font color='" + (root.acConectado ? "#38bdf8" : "#facc15") + "'>"
                        + t("graph_bat_short") + ": " + (root.acConectado ? "+" : "-") + parent.sBat.act + " W</font>")
                        : ""))
                        : (root.graficaVista === 1 ? (t("graph_usage_gpu") + ": " + parent.s2.act + "%")
                        : ("VRAM: " + parent.s2.act + " / " + root.histVramTotal + " GB"))
                        font.pointSize: 8; font.bold: true
                        color: root.graficaVista === 0 ? "#22c55e" : (root.graficaVista === 1 ? "#38bdf8" : "#facc15")
                    }
                    PlasmaComponents.Label {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.graficaVista === 0 ? (t("graph_min") + " " + parent.s2.min + "W · " + t("graph_max") + " " + parent.s2.max + "W")
                        : (root.graficaVista === 1 ? (t("graph_min") + " " + parent.s2.min + "% · " + t("graph_max") + " " + parent.s2.max + "%")
                        : (t("graph_min") + " " + parent.s2.min + " · " + t("graph_max") + " " + parent.s2.max + " GB"))
                        font.pointSize: 7.5; opacity: 0.85
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 6
                    color: Qt.rgba(0, 0, 0, 0.28)
                    Canvas {
                        id: canvasGrafica2
                        property real dynMinW: 0
                        property real dynMaxW: 15
                        property bool dynInit: false

                        anchors.fill: parent
                        onVisibleChanged: if (visible) requestPaint()
                        onWidthChanged: if (width > 0) requestPaint()
                        onHeightChanged: if (height > 0) requestPaint()
                        onPaint: {
                            let ctx = getContext("2d")
                            ctx.clearRect(0, 0, width, height)
                            if (root.graficaVista === 0) {
                                // 1. Reunir datos activos para el encuadre (APU + Descarga de batería)
                                let datos = []
                                for (let i = 0; i < root.histWatts.length; i++) {
                                    if (root.histWatts[i] > 0) datos.push(root.histWatts[i])
                                }
                                if (!root.acConectado) {
                                    for (let j = 0; j < root.histBatWatts.length; j++) {
                                        if (root.histBatWatts[j] > 0) datos.push(root.histBatWatts[j])
                                    }
                                }

                                let minW = 0
                                let maxW = 15

                                if (datos.length > 0) {
                                    // 2. Percentil 5 y Percentil 95 para ignorar picos aislados de 1-2 segundos
                                    datos.sort(function(a, b) { return a - b })
                                    let p5 = datos[Math.floor(datos.length * 0.05)]
                                    let p95 = datos[Math.floor(datos.length * 0.95)]

                                    // 3. Ventana mínima de 6W y 15% de aire arriba/abajo
                                    let rango = Math.max(p95 - p5, 6.0)
                                    let centro = (p95 + p5) / 2.0
                                    let objMin = Math.max(0, centro - (rango * 0.575))
                                    let objMax = objMin + (rango * 1.15)

                                    // 4. Inicializar sin salto la primera vez, luego aplicar inercia suave
                                    if (!canvasGrafica2.dynInit) {
                                        canvasGrafica2.dynMinW = objMin
                                        canvasGrafica2.dynMaxW = objMax
                                        canvasGrafica2.dynInit = true
                                    } else {
                                        let velMax = (objMax > canvasGrafica2.dynMaxW) ? 0.35 : 0.08
                                        let velMin = (objMin < canvasGrafica2.dynMinW) ? 0.35 : 0.08
                                        canvasGrafica2.dynMaxW += (objMax - canvasGrafica2.dynMaxW) * velMax
                                        canvasGrafica2.dynMinW += (objMin - canvasGrafica2.dynMinW) * velMin
                                    }

                                    minW = canvasGrafica2.dynMinW
                                    maxW = canvasGrafica2.dynMaxW
                                }
                                // 5. Dibujar ambas líneas primero y ambas pastillas al frente al final
                                let pBat = null
                                if (root.histBatWatts.length > 0 && (root.histBatWatts[root.histBatWatts.length - 1] > 0 || !root.acConectado)) {
                                    let valBat = root.histBatWatts[root.histBatWatts.length - 1]
                                    let vBat = (valBat > 0) ? ((root.acConectado ? "+" : "-") + valBat + "W") : ""
                                    pBat = ventanaGraficas60s.dibujarLinea(ctx, root.histBatWatts, width, height, minW, maxW, root.acConectado ? "#38bdf8" : "#facc15", "", true, vBat)
                                }
                                let pApu = null
                                if (root.histWatts.length > 0) {
                                    let v = root.histWatts[root.histWatts.length - 1] + "W"
                                    pApu = ventanaGraficas60s.dibujarLinea(ctx, root.histWatts, width, height, minW, maxW, "#22c55e", "rgba(34, 197, 94, 0.18)", false, v)
                                }

                                // Dibujar pastillas siempre por encima de las líneas y ordenadas verticalmente
                                if (pBat && pApu) {
                                    if (pBat.y <= pApu.y) {
                                        let y1 = ventanaGraficas60s.dibujarPastilla(ctx, pBat, width, height, -1)
                                        ventanaGraficas60s.dibujarPastilla(ctx, pApu, width, height, y1)
                                    } else {
                                        let y1 = ventanaGraficas60s.dibujarPastilla(ctx, pApu, width, height, -1)
                                        ventanaGraficas60s.dibujarPastilla(ctx, pBat, width, height, y1)
                                    }
                                } else if (pBat) {
                                    ventanaGraficas60s.dibujarPastilla(ctx, pBat, width, height, -1)
                                } else if (pApu) {
                                    ventanaGraficas60s.dibujarPastilla(ctx, pApu, width, height, -1)
                                }
                            } else if (root.graficaVista === 1) {
                                let v = root.histCpuUso.length > 0 ? (root.histCpuUso[root.histCpuUso.length - 1] + "%") : ""
                                let p = ventanaGraficas60s.dibujarLinea(ctx, root.histCpuUso, width, height, 0, 100, "#38bdf8", "rgba(56, 189, 248, 0.18)", false, v)
                                if (p) ventanaGraficas60s.dibujarPastilla(ctx, p, width, height)
                            } else {
                                let v = root.histVramGb.length > 0 ? (root.histVramGb[root.histVramGb.length - 1] + "G") : ""
                                let p = ventanaGraficas60s.dibujarLinea(ctx, root.histVramGb, width, height, 0, root.histVramTotal, "#facc15", "rgba(250, 204, 21, 0.18)", false, v)
                                if (p) ventanaGraficas60s.dibujarPastilla(ctx, p, width, height)
                            }
                        }
                    }
                }
            }
        }
    }
}
