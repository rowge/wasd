import QtQuick
import QtQuick.Window

Window {
    id: win
    objectName: "installWindow"
    width: 1040
    height: 760
    visible: true
    title: "WASD Install"
    color: bg
    flags: Qt.Window | Qt.FramelessWindowHint

    function initialRoot() {
        try {
            if (typeof WasdRepo !== "undefined" && WasdRepo)
                return WasdRepo
        } catch (e) {
        }
        return ""
    }

    property string shareRoot: initialRoot()
    property bool tool: false
    property bool applying: false
    property bool avatarReady: true
    property var bridge: null
    property string titleFont: "Liberation Sans"
    property string bodyFont: "Liberation Sans"
    property int page: 0
    property int diskIndex: 0
    property string hostname: "wasd"
    property string userName: ""
    property string avatar: "knight.jpg"
    property bool setPassword: false
    property bool liveSession: false
    property bool erasing: false
    property string installStage: ""
    property int copyPercent: -1
    readonly property bool restartReady: installStage === "done" || (installStage === "failed" && savedLine.indexOf("WASD was copied.") === 0)
    property string stagesSeen: ""
    property bool restartAsked: false
    property bool restartSent: false
    property bool restartGate: false
    readonly property string continueLine: "Click Restart to continue."
    property string encodedChoices: ""
    property int displayPort: 0
    property var displayState: null
    property string lookOpen: ""
    property string loadingChoice: "stained-glass.jpg"
    property string loginChoice: "throne.jpg"
    readonly property string themeChoice: "We10XOS-dark"
    property string wallpaperChoice: "stained-glass.jpg"
    property string appsOpen: "general"
    property string appQuery: ""
    property string savedLine: ""
    property bool savedOffer: false
    property bool savedInstallOk: false
    property bool savedRestoreHome: false
    property bool homeWarn: false
    property var savedChoices: null
    property var savedLines: []
    property bool advancedOpen: false
    property bool gamesOpen: false
    property string gamesMode: "off"
    property int gamesDiskIndex: -1
    property int osGb: 128
    property int gamesGb: 32
    property string osGbText: "128"
    property string gamesGbText: "32"
    property bool gamesConfirmed: false
    property bool systemConfirmed: false
    property int actionIndex: -1
    property int confirmStep: 0
    property int confirmIndex: -1
    property string confirmAction: ""
    property bool confirmStartsInstall: false
    property bool orderRead: false
    property int driveListToken: 0
    property var wipeDrives: []
    property bool installBlocked: false
    property var files: ({})
    property var appOn: ({})
    property var gameOn: ({})
    property var emulatorOn: ({})
    property var agentOn: ({})
    property var launcherOn: ({})
    property bool battleNetWarn: false
    property bool rockstarWarn: false
    property bool rockstarWarnNext: false
    property bool starCitizenWarn: false
    property bool starCitizenWarnNext: false
    readonly property string battleNetWarnBody: "Do not log in at the end of the Battle.net installation. Just close the window."
    readonly property string rockstarWarnBody: "Click OK on the final error in the Rockstar installation. It still works."
    readonly property string starCitizenWarnBody: "Click No on the two errors that ask if you want to see more information. The launcher still works."
    property var searchHits: []
    property int searchSerial: 0
    property string searchShownIds: ""
    property var pickedExtras: []
    property var warnings: [
        "Turn off BitLocker and fast startup in Windows before you install.",
        "Set the firmware to UEFI in the BIOS. The motherboard manual explains how."
    ]

    readonly property color bg: "#14161a"
    readonly property color rail: "#101114"
    readonly property color titlebar: "#101114"
    readonly property color card: "#22252b"
    readonly property color ink: "#f4f2ee"
    readonly property color muted: "#a9a59e"
    readonly property color brass: "#7aa2ff"
    readonly property color button: "#f4f2ee"
    readonly property color buttonInk: "#16181c"
    readonly property color navOn: "#2a2d34"
    readonly property color danger: "#ff5c5c"
    readonly property color line: Qt.rgba(1, 1, 1, 0.12)

    readonly property var appNames: [
        "Discord", "Element", "Heroic", "Bottles", "OBS Studio", "GOverlay",
        "Easy Effects", "Piper", "OpenRGB", "LACT", "Gwenview", "Okular", "Calculator",
        "Haruna", "Kontainer", "Flatseal", "Protontricks", "Warehouse", "ProtonPlus",
        "Firmware", "VLC", "GIMP", "Bitwarden"
    ]
    readonly property var appIds: [
        "com.discordapp.Discord", "im.riot.Riot",
        "com.heroicgameslauncher.hgl", "com.usebottles.bottles", "com.obsproject.Studio",
        "io.github.benjamimgois.goverlay", "com.github.wwmm.easyeffects",
        "org.freedesktop.Piper", "org.openrgb.OpenRGB", "io.github.ilya_zlobintsev.LACT",
        "org.kde.gwenview", "org.kde.okular", "org.kde.kcalc", "org.kde.haruna",
        "io.github.DenysMb.Kontainer", "com.github.tchx84.Flatseal",
        "com.github.Matoking.protontricks", "io.github.flattool.Warehouse",
        "com.vysp3r.ProtonPlus", "org.gnome.Firmware", "org.videolan.VLC",
        "org.gimp.GIMP", "com.bitwarden.desktop"
    ]
    readonly property string sunshineName: "Sunshine"
    readonly property string sunshineId: "dev.lizardbyte.app.Sunshine"
    readonly property string opendeckName: "OpenDeck"
    readonly property string opendeckId: "me.amankhanna.opendeck"
    readonly property var hardcoreAppNames: [sunshineName, opendeckName]
    readonly property var hardcoreAppIds: [sunshineId, opendeckId]
    readonly property bool hardcore: {
        try {
            if (typeof WasdHardcore !== "undefined" && WasdHardcore)
                return true
        } catch (error) {
        }
        return false
    }
    readonly property var offeredAppNames: appNames.concat(hardcoreAppNames)
    readonly property var offeredAppIds: appIds.concat(hardcoreAppIds)
    readonly property var gameNames: [
        "itch.io (DRM-free indie games)", "0 A.D. (RTS)", "OpenTTD (transport sim)", "SuperTuxKart (kart racing)", "Luanti (voxel sandbox)",
        "Battle for Wesnoth (strategy)", "Freeciv (4X strategy)"
    ]
    readonly property var gameIds: [
        "io.itch.itch", "com.play0ad.zeroad", "org.openttd.OpenTTD",
        "net.supertuxkart.SuperTuxKart", "org.luanti.luanti",
        "org.wesnoth.Wesnoth", "org.freeciv.sdl2"
    ]
    readonly property var emulatorNames: [
        "RetroArch (multi-console)", "Dolphin (GameCube / Wii)", "PCSX2 (PS2)", "RPCS3 (PS3)"
    ]
    readonly property var emulatorIds: [
        "org.libretro.RetroArch", "org.DolphinEmu.dolphin-emu",
        "net.pcsx2.PCSX2", "net.rpcs3.RPCS3"
    ]
    readonly property var agentNames: [
        "Grok Build", "Grok Bot", "Grok", "Claude Code", "Codex", "OpenCode",
        "Antigravity", "Amp", "Command Code", "Copilot CLI", "Crush", "Cursor CLI",
        "Devin", "DeepSeek Harness", "Freebuff", "Hermes", "Kilo", "Kimi", "Kiro",
        "MiniMax Code", "Muse", "Oh My Pi", "Ori", "Pi", "Qwen", "ChatGPT", "Claude",
        "Hermes Desktop", "OpenClaw", "Perplexity", "T3 Code", "LM Studio", "Ollama"
    ]
    readonly property var launcherNames: [
        "Battle.net", "Rockstar Launcher", "Epic Games", "Epic Games (Windows)", "GOG Galaxy", "Ubisoft Connect",
        "Star Citizen", "Minecraft Java", "Minecraft Bedrock",
        "FTB (modded Minecraft)", "PolyMC (modded Minecraft)",
        "MultiMC (modded Minecraft)", "CurseForge (modded Minecraft)",
        "Spawn (AI-generated games)", "Game Jolt (indie games)"
    ]

    readonly property var iconFiles: files.icons || []
    readonly property var loadingFiles: files.loading || []
    readonly property var loginFiles: files.login || []
    readonly property var wallpaperFiles: files.wallpapers || []
    readonly property bool hostnameOk: /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/.test(hostname)
    readonly property bool userOk: userName.trim() === "" || (/^[a-z][a-z0-9-]{0,31}$/.test(userName.trim()) && userName.trim() !== "root")
    readonly property bool gamesChosen: gamesMode === "split" || gamesMode === "keep" || gamesMode === "format"
    readonly property bool showEraseButton: diskIndex >= 0
    readonly property string gamesAltLabel: "Choose drives"
    readonly property string eraseLabel: "Install WASD"
    readonly property string appSummary: appCount() + " selected"
    readonly property string gameSummary: selectedGameNames().join(", ") || "None selected"
    readonly property string emulatorSummary: selectedEmulatorNames().join(", ") || "None selected"
    readonly property string launcherSummary: selectedLauncherNames().join(", ") || "None selected"
    readonly property string agentSummary: selectedAgentNames().join(", ") || "None selected"
    property bool networkConnected: true
    property string networkDetail: "Wired"
    property int networkSerial: 0
    property bool networkOpen: false
    property bool networkBusy: false
    property string networkLine: ""
    property string wifiSsid: ""
    readonly property bool wifiNameOk: {
        const name = wifiSsid.trim()
        return name.length > 0 && !name.startsWith("-") && name.indexOf("\n") < 0 && name.length <= 32
    }
    readonly property string wifiNote: {
        const name = wifiSsid.trim()
        if (!name)
            return ""
        if (!wifiNameOk)
            return "That network name cannot be used."
        return "Saved. The first boot asks for the passphrase."
    }
    property string tcpMode: "auto"
    property string tcpAddress: ""
    property string tcpNetmask: ""
    property string tcpGateway: ""
    property string tcpDns: ""
    property string tcpInterface: ""
    property string tcpKind: ""
    property bool networkLineOk: true
    property var tcpDevices: [
        { device: "wlp3s0", kind: "wifi", label: "Wi-Fi" },
        { device: "enp4s0", kind: "ethernet", label: "Ethernet" }
    ]
    readonly property string tcpNote: tcpNoteFor(tcpMode, tcpAddress, tcpNetmask, tcpGateway, tcpDns, tcpInterface, tcpKind, wifiNameOk)
    readonly property bool tcpReady: tcpMode === "manual" && tcpNote.indexOf("Saved for the installed system.") === 0
    property var wifiNetworks: [
        { ssid: "Home", signal: 84, security: "WPA2" },
        { ssid: "Shop", signal: 42, security: "WPA2" }
    ]
    readonly property string networkStatus: networkConnected
            ? ("Connected." + (networkDetail ? " " + networkDetail + "." : ""))
            : "No connection detected, you can choose your Wi-Fi connection after the reboot, during Completing the install."

    ListModel {
        id: disks
        ListElement { name: "Samsung 990"; kind: ""; size: "2 TB"; windows: false; occupied: false; device: ""; bytes: 2000000000000.0; serial: ""; wwn: ""; games: false; part: ""; fstype: ""; uuid: ""; free: 0; hibernated: false; steam: false; libraries: ""; rotational: false; usb: false; solid: true }
        ListElement { name: "WD Black"; kind: "Windows is on this drive."; size: "1 TB"; windows: true; occupied: true; device: ""; bytes: 1000000000000.0; serial: ""; wwn: ""; games: false; part: ""; fstype: ""; uuid: ""; free: 0; hibernated: false; steam: false; libraries: ""; rotational: false; usb: false; solid: true }
    }
    property alias diskModel: disks

    ListModel { id: shownApps }
    property alias shownAppModel: shownApps

    function pickFont(choices, fallback) {
        const families = Qt.fontFamilies()
        for (let i = 0; i < choices.length; i++) {
            if (families.indexOf(choices[i]) >= 0)
                return choices[i]
        }
        return fallback
    }

    function argValue(flag) {
        const args = Qt.application.arguments
        for (let i = 0; i < args.length - 1; i++) {
            if (args[i] === flag)
                return args[i + 1]
        }
        return ""
    }

    function updateDisplayState(state) {
        displayState = state
    }

    function boot() {
        const dp = parseInt(argValue("--display-port"), 10)
        if (!isNaN(dp) && dp > 0)
            displayPort = dp
        try {
            if (typeof WasdRepo !== "undefined" && WasdRepo)
                shareRoot = WasdRepo
        } catch (e) {
        }
        try {
            if (typeof WasdBridge !== "undefined" && WasdBridge)
                bridge = WasdBridge
        } catch (e) {
        }
        if (!bridge) {
            liveSession = true
            installBlocked = true
            diskIndex = -1
            disks.clear()
            warnings = ["Reading the disks."]
        }
        try {
            if (typeof WasdFilesJson !== "undefined" && WasdFilesJson)
                files = JSON.parse(WasdFilesJson)
        } catch (e) {
        }
        titleFont = pickFont(["Noto Sans", "Liberation Sans", "Segoe UI", "DejaVu Sans"], titleFont)
        bodyFont = pickFont(["Segoe UI", "Liberation Sans", "Noto Sans", "DejaVu Sans"], bodyFont)
        const apps = {}
        for (let i = 0; i < offeredAppNames.length; i++)
            apps[offeredAppNames[i]] = hardcoreAppNames.indexOf(offeredAppNames[i]) < 0
        appOn = apps
        const games = {}
        for (let g = 0; g < gameNames.length; g++)
            games[gameNames[g]] = true
        gameOn = games
        const emulators = {}
        for (let emu = 0; emu < emulatorNames.length; emu++)
            emulators[emulatorNames[emu]] = false
        emulatorOn = emulators
        const agents = {}
        for (let j = 0; j < agentNames.length; j++) {
            const name = agentNames[j]
            agents[name] = name === "Grok Build" || name === "Grok Bot" || name === "Grok"
        }
        agentOn = agents
        const launchers = {}
        for (let k = 0; k < launcherNames.length; k++) {
            const name = launcherNames[k]
            launchers[name] = name === "Game Jolt (indie games)" || name === "Spawn (AI-generated games)"
        }
        launcherOn = launchers
        refreshShown()
        if (liveSession) {
            networkConnected = false
            networkDetail = ""
            wifiNetworks = []
            tcpDevices = []
            refreshNetwork(false)
            refreshDevices()
        }
        if (disks.count > 0)
            assignLayout()
    }

    function refreshDevices() {
        if (!liveSession)
            return
        const xhr = new XMLHttpRequest()
        xhr.timeout = 8000
        xhr.open("GET", "http://127.0.0.1:8765/devices")
        xhr.setRequestHeader("X-WASD-Token", typeof WasdHelperToken !== "undefined" && WasdHelperToken ? WasdHelperToken : "")
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE || xhr.status !== 200)
                return
            let data = {}
            try {
                data = JSON.parse(xhr.responseText || "{}")
            } catch (e) {
                return
            }
            if (data.devices)
                win.tcpDevices = data.devices
        }
        xhr.send()
    }

    function refreshNetwork(rescan) {
        const serial = ++networkSerial
        const xhr = new XMLHttpRequest()
        xhr.timeout = rescan ? 25000 : 8000
        xhr.open("GET", "http://127.0.0.1:8765" + (rescan ? "/status?rescan=1" : "/status"))
        xhr.setRequestHeader("X-WASD-Token", typeof WasdHelperToken !== "undefined" && WasdHelperToken ? WasdHelperToken : "")
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE || serial !== win.networkSerial)
                return
            if (xhr.status !== 200)
                return
            let data = {}
            try {
                data = JSON.parse(xhr.responseText || "{}")
            } catch (e) {
                return
            }
            win.networkConnected = !!data.connected
            win.networkDetail = data.detail || ""
            if (data.networks && data.networks.length)
                win.wifiNetworks = data.networks
        }
        xhr.send()
    }

    function chooseWifi(name) {
        wifiSsid = wifiSsid === name ? "" : name
    }

    function wifiChoice() {
        if (!wifiNameOk)
            return null
        const name = wifiSsid.trim()
        let security = ""
        let hidden = true
        for (let i = 0; i < wifiNetworks.length; i++) {
            if (wifiNetworks[i].ssid === name) {
                security = wifiNetworks[i].security || ""
                hidden = false
                break
            }
        }
        return { ssid: name, security: security, hidden: hidden }
    }

    function ipv4Ok(value) {
        const parts = value.split(".")
        if (parts.length !== 4)
            return false
        for (let i = 0; i < 4; i++) {
            const part = parts[i]
            if (!/^\d+$/.test(part))
                return false
            if (part.length > 1 && part.charAt(0) === "0")
                return false
            if (parseInt(part, 10) > 255)
                return false
        }
        return true
    }

    function netmaskOk(mask) {
        if (!ipv4Ok(mask))
            return false
        const parts = mask.split(".")
        let bits = ""
        for (let i = 0; i < 4; i++)
            bits += ("00000000" + parseInt(parts[i], 10).toString(2)).slice(-8)
        return bits.indexOf("01") < 0
    }

    function dnsOk(value) {
        const parts = value.trim().split(/[\s,]+/)
        if (!parts.length)
            return false
        for (let i = 0; i < parts.length; i++) {
            if (!parts[i] || !ipv4Ok(parts[i]))
                return false
        }
        return true
    }

    function adapterOk(iface, kind) {
        return /^[A-Za-z][A-Za-z0-9._-]{0,15}$/.test(iface) && (kind === "wifi" || kind === "ethernet")
    }

    function tcpFieldsProblem(address, netmask, gateway, dns, iface, kind) {
        if (!address.trim() || !netmask.trim() || !gateway.trim() || !dns.trim() || !iface)
            return "Fill in the address, netmask, gateway, DNS, and choose an adapter."
        if (!ipv4Ok(address.trim()))
            return "Use an IP address like 192.168.1.20."
        if (!netmaskOk(netmask.trim()))
            return "Use a netmask like 255.255.255.0."
        if (!ipv4Ok(gateway.trim()))
            return "Use a gateway like 192.168.1.1."
        if (!dnsOk(dns.trim()))
            return "Use a DNS address like 1.1.1.1."
        if (!adapterOk(iface, kind))
            return "Choose an adapter."
        return ""
    }

    function tcpNoteFor(mode, address, netmask, gateway, dns, iface, kind, wifiOk) {
        if (mode !== "manual")
            return ""
        const problem = tcpFieldsProblem(address, netmask, gateway, dns, iface, kind)
        if (problem)
            return problem + " These settings are not saved until then."
        if (kind === "wifi" && !wifiOk)
            return "Saved for the installed system. Choose a Wi-Fi network too, or this address is not used."
        if (kind === "wifi")
            return "Saved for the installed system. The first boot uses this address when that network connects."
        return "Saved for the installed system."
    }

    function chooseAdapter(device) {
        if (tcpInterface === device) {
            tcpInterface = ""
            tcpKind = ""
            return
        }
        let kind = ""
        for (let i = 0; i < tcpDevices.length; i++) {
            if (tcpDevices[i].device === device) {
                kind = tcpDevices[i].kind || ""
                break
            }
        }
        tcpInterface = device
        tcpKind = kind
    }

    function tcpChoice() {
        if (tcpMode !== "manual")
            return null
        if (tcpFieldsProblem(tcpAddress, tcpNetmask, tcpGateway, tcpDns, tcpInterface, tcpKind))
            return null
        return {
            mode: "manual",
            interface: tcpInterface,
            kind: tcpKind,
            address: tcpAddress.trim(),
            netmask: tcpNetmask.trim(),
            gateway: tcpGateway.trim(),
            dns: tcpDns.trim()
        }
    }

    function applyTcp() {
        if (tcpMode !== "manual") {
            networkLineOk = true
            networkLine = "Automatic uses the address the network offers."
            return
        }
        const problem = tcpFieldsProblem(tcpAddress, tcpNetmask, tcpGateway, tcpDns, tcpInterface, tcpKind)
        if (problem) {
            networkLineOk = false
            networkLine = problem
            return
        }
        if (!liveSession) {
            networkLineOk = true
            networkLine = "Saved for the installed system. This computer was not changed."
            return
        }
        const choice = tcpChoice()
        if (!choice) {
            networkLineOk = false
            networkLine = "Choose an adapter."
            return
        }
        networkBusy = true
        networkLineOk = true
        networkLine = "Saving."
        networkRequest("POST", "/tcp", JSON.stringify(choice))
    }

    function networkRequest(method, path, body) {
        const xhr = new XMLHttpRequest()
        xhr.timeout = 25000
        xhr.open(method, "http://127.0.0.1:8765" + path)
        xhr.setRequestHeader("X-WASD-Token", typeof WasdHelperToken !== "undefined" && WasdHelperToken ? WasdHelperToken : "")
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            win.networkBusy = false
            if (xhr.status === 200) {
                let data = {}
                try {
                    data = JSON.parse(xhr.responseText || "{}")
                } catch (e) {
                    win.networkLine = "The network helper is not available."
                    return
                }
                win.networkConnected = !!data.connected
                win.networkDetail = data.detail || ""
                if (data.networks && data.networks.length)
                    win.wifiNetworks = data.networks
                if (path === "/tcp") {
                    win.networkLineOk = true
                    win.networkLine = data.message || "Saved for the installed system."
                    return
                }
                if (path.indexOf("/status") !== 0)
                    win.networkLine = data.connected ? "Connected." : win.networkLine
                return
            }
            const detail = (xhr.responseText || "").trim()
            win.networkLineOk = false
            win.networkLine = detail || "The network helper is not available."
        }
        xhr.send(body)
    }

    function art(folder, fileName) {
        if (!fileName)
            return ""
        if (shareRoot)
            return "file://" + shareRoot + "/" + folder + "/" + fileName
        if (folder === "wasd-icons")
            return "file:///usr/share/wasd/icons/" + fileName
        if (folder === "wasd-loading-screens")
            return "file:///usr/share/wasd/loading/" + fileName
        if (folder === "wasd-login-screens")
            return "file:///usr/share/wasd/login/" + fileName
        if (folder === "wasd-wallpapers")
            return "file:///usr/share/wallpapers/wasd/" + fileName
        return ""
    }

    function utf8Base64(str) {
        const bytes = []
        for (let i = 0; i < str.length; i++) {
            let code = str.charCodeAt(i)
            if (code >= 0xd800 && code <= 0xdbff && i + 1 < str.length) {
                const next = str.charCodeAt(++i)
                code = 0x10000 + ((code & 0x3ff) << 10) + (next & 0x3ff)
                bytes.push(0xf0 | (code >> 18), 0x80 | ((code >> 12) & 0x3f), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f))
            } else if (code < 0x80) {
                bytes.push(code)
            } else if (code < 0x800) {
                bytes.push(0xc0 | (code >> 6), 0x80 | (code & 0x3f))
            } else {
                bytes.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f))
            }
        }
        return Qt.btoa(bytes)
    }

    function encodeChoices() {
        encodedChoices = utf8Base64(choicesJson())
    }

    function driveLabel(index) {
        if (index < 0 || index >= disks.count)
            return "the drive"
        const row = disks.get(index)
        const name = String(row.name || "").trim() || "the drive"
        const size = String(row.size || "").trim().replace(/(\d)\s+(TB|GB|MB)$/i, "$1$2")
        return size ? name + " " + size : name
    }

    function diskLine(index) {
        if (index < 0 || index >= disks.count)
            return ""
        const row = disks.get(index)
        if (index === diskIndex && row.windows)
            return "WARNING! This erases Windows."
        if (index === diskIndex)
            return "WARNING! This drive will be wiped."
        return row.kind || ""
    }

    function usableGb() {
        if (diskIndex < 0 || diskIndex >= disks.count)
            return 0
        const bytes = disks.get(diskIndex).bytes || 0
        const gib = Math.floor(bytes / (1024 * 1024 * 1024))
        return Math.max(0, gib - 4)
    }

    function splitFits() {
        return diskIndex >= 0 && usableGb() >= 96
    }

    function focusIndex() {
        if (actionIndex >= 0 && actionIndex < disks.count)
            return actionIndex
        return diskIndex
    }

    function canKeep(index) {
        if (index < 0 || index >= disks.count)
            return false
        const row = disks.get(index)
        return !!(row.part && row.uuid)
    }

    function gamesHeading() {
        let extra = ""
        if ((gamesMode === "keep" || gamesMode === "format") && gamesDiskIndex >= 0 && gamesDiskIndex < disks.count)
            extra = disks.get(gamesDiskIndex).name
        else {
            for (let i = 0; i < disks.count; i++) {
                if (i !== diskIndex && disks.get(i).games) {
                    extra = "A drive already has your games."
                    break
                }
            }
        }
        return extra ? "/games. " + extra : "/games"
    }

    function libraryList(row) {
        const text = row && row.libraries ? String(row.libraries) : ""
        if (!text)
            return []
        const parts = text.split("\n")
        const found = []
        for (let i = 0; i < parts.length; i++) {
            if (parts[i] !== "" && found.indexOf(parts[i]) < 0)
                found.push(parts[i])
        }
        return found
    }

    function libraryText(value) {
        if (!value)
            return ""
        if (typeof value === "string")
            return value
        if (value.length === undefined)
            return ""
        const parts = []
        for (let i = 0; i < value.length; i++) {
            if (typeof value[i] === "string" && value[i] !== "")
                parts.push(value[i])
        }
        return parts.join("\n")
    }

    function freeGb(index) {
        const free = disks.get(index).free || 0
        return Math.floor(free / (1024 * 1024 * 1024))
    }

    function diskSolid(index) {
        const row = disks.get(index)
        if (row.solid === false || row.rotational || row.usb)
            return false
        return true
    }

    function usableOf(index) {
        if (index < 0 || index >= disks.count)
            return 0
        const bytes = disks.get(index).bytes || 0
        return Math.max(0, Math.floor(bytes / (1024 * 1024 * 1024)) - 4)
    }

    function windowsKeepable(index) {
        if (index < 0 || index >= disks.count)
            return false
        const row = disks.get(index)
        if (!row.windows || row.hibernated || !canKeep(index))
            return false
        if (row.steam || libraryList(row).length)
            return true
        return (row.free || 0) >= 64 * 1024 * 1024 * 1024
    }

    function oneDrivePlan() {
        if (gamesMode === "off")
            return "This drive will be one partition. The whole drive is WASD."
        return "This drive will be split. WASD keeps the first part. The rest is /games."
    }

    function gamesLine(index) {
        if (index < 0 || index >= disks.count)
            return ""
        if (index === diskIndex) {
            if (!splitFits())
                return "This drive is too small to leave room for games."
            if (gamesMode === "split")
                return "WASD keeps the first part. The rest is mounted at /games."
            return "Use part of this drive for /games."
        }
        const row = disks.get(index)
        if (gamesDiskIndex === index && gamesMode === "format")
            return "This drive will be erased and used for games."
        if (row.windows && !canKeep(index))
            return "BitLocker is on. Turn it off in Windows before this drive can be used without erasing it."
        if (row.windows && row.hibernated)
            return "Windows is hibernated. Boot it once and turn off Fast Startup, then this drive can be /games."
        if (row.windows && (row.steam || libraryList(row).length))
            return "Windows, with a Steam library. WASD will use this drive and will not erase it. " + freeGb(index) + " GB free."
        if (row.windows && canKeep(index) && !windowsKeepable(index))
            return "Windows is on this drive, with " + freeGb(index) + " GB free. Wipe it to use it for games."
        if (gamesDiskIndex === index && gamesMode === "keep")
            return "WASD will use this drive and will not erase it."
        if (row.windows)
            return "Windows is on this drive."
        if (row.games)
            return "This drive has your games. WASD will use it and will not erase it."
        if (!row.occupied)
            return "Use this drive for games. This formats the drive, names it games, and mounts it at /games."
        return "Use this drive for games. WASD will use it and will not erase it."
    }

    function clearGames() {
        gamesMode = "off"
        gamesDiskIndex = -1
        gamesConfirmed = false
    }

    function wipeHas(row) {
        if (!row)
            return false
        for (let i = 0; i < wipeDrives.length; i++) {
            const item = wipeDrives[i]
            if (row.device && item.device === row.device)
                return true
            if (!row.device && item.disk === row.name)
                return true
        }
        return false
    }

    function removeWipe(row) {
        const next = []
        for (let i = 0; i < wipeDrives.length; i++) {
            const item = wipeDrives[i]
            if (row.device && item.device === row.device)
                continue
            if (!row.device && item.disk === row.name)
                continue
            next.push(item)
        }
        wipeDrives = next
    }

    function addWipe(row) {
        removeWipe(row)
        const next = wipeDrives.slice()
        next.push({
            device: row.device || "",
            disk: row.name || "",
            serial: row.serial || "",
            wwn: row.wwn || "",
            bytes: Math.round(row.bytes || 0)
        })
        wipeDrives = next
    }

    function chooseSplit() {
        if (!splitFits())
            return
        const usable = usableGb()
        const os = Math.min(128, usable - 32)
        osGb = os
        gamesGb = usable - os
        osGbText = String(os)
        gamesGbText = String(gamesGb)
        gamesMode = "split"
        gamesDiskIndex = -1
        gamesConfirmed = false
    }

    function setOsGb(value) {
        if (!splitFits())
            return
        let n = parseInt(value, 10)
        if (!isFinite(n)) {
            osGbText = String(osGb)
            return
        }
        const usable = usableGb()
        if (n < 64)
            n = 64
        if (n > usable - 32)
            n = usable - 32
        osGb = n
        gamesGb = usable - n
        osGbText = String(n)
        gamesGbText = String(gamesGb)
        gamesMode = "split"
        gamesDiskIndex = -1
    }

    function setGamesGb(value) {
        if (!splitFits())
            return
        let n = parseInt(value, 10)
        if (!isFinite(n)) {
            gamesGbText = String(gamesGb)
            return
        }
        const usable = usableGb()
        if (n < 32)
            n = 32
        if (n > usable - 64)
            n = usable - 64
        gamesGb = n
        osGb = usable - n
        gamesGbText = String(n)
        osGbText = String(osGb)
        gamesMode = "split"
        gamesDiskIndex = -1
    }

    function pickGamesDrive(index) {
        if (index < 0 || index >= disks.count || diskIndex < 0)
            return
        if (index === diskIndex) {
            if (gamesMode === "split")
                clearGames()
            else
                chooseSplit()
            return
        }
        if (gamesDiskIndex === index && (gamesMode === "keep" || gamesMode === "format")) {
            clearGames()
            return
        }
        const row = disks.get(index)
        if (row.windows && (row.hibernated || !canKeep(index)))
            return
        if (row.windows && !windowsKeepable(index)) {
            beginConfirm("gamesWipe", index, false)
            return
        }
        if (canKeep(index))
            beginConfirm("gamesKeep", index, false)
        else if (!row.occupied && !row.windows)
            beginConfirm("gamesWipe", index, false)
    }

    function pickSystemDrive(index) {
        if (index < 0 || index >= disks.count || index === diskIndex)
            return
        actionIndex = index
        if (index === gamesDiskIndex && (gamesMode === "keep" || gamesMode === "format")) {
            const oldSystem = diskIndex
            const old = oldSystem >= 0 && oldSystem < disks.count ? disks.get(oldSystem) : null
            if (old && !old.occupied && !old.windows) {
                gamesMode = "format"
                gamesDiskIndex = oldSystem
                gamesConfirmed = false
                gamesOpen = false
                diskIndex = index
                return
            }
            if (old && canKeep(oldSystem)) {
                gamesMode = "keep"
                gamesDiskIndex = oldSystem
                gamesConfirmed = false
                gamesOpen = false
                diskIndex = index
                return
            }
            clearGames()
            diskIndex = index
            return
        }
        diskIndex = index
    }

    function useOnePartition() {
        clearGames()
        gamesOpen = false
    }

    function useWholeDrive() {
        useOnePartition()
    }

    function configureGames() {
        if (disks.count !== 1 || !splitFits())
            return
        if (gamesMode !== "split")
            chooseSplit()
        gamesOpen = true
    }

    function openGamesSection() {
        if (disks.count === 1) {
            configureGames()
            return
        }
        if (diskIndex < 0 || disks.count < 1)
            return
        gamesOpen = true
    }

    function assignLayout() {
        const blanks = []
        for (let i = 0; i < disks.count; i++) {
            const row = disks.get(i)
            if (!row.occupied && !row.windows)
                blanks.push(i)
        }
        const solid = []
        for (let b = 0; b < blanks.length; b++) {
            if (diskSolid(blanks[b]))
                solid.push(blanks[b])
        }
        const pool = solid.length ? solid : blanks
        if (pool.length >= 2) {
            let games = pool[0]
            for (let i = 1; i < pool.length; i++) {
                const candidate = pool[i]
                const bytes = disks.get(candidate).bytes || 0
                const best = disks.get(games).bytes || 0
                if (bytes > best || (bytes === best && candidate > games))
                    games = candidate
            }
            let system = -1
            for (let j = 0; j < pool.length; j++) {
                const candidate = pool[j]
                if (candidate === games)
                    continue
                if (system < 0) {
                    system = candidate
                    continue
                }
                const bytes = disks.get(candidate).bytes || 0
                const best = disks.get(system).bytes || 0
                if (bytes > best || (bytes === best && candidate < system))
                    system = candidate
            }
            gamesMode = "format"
            gamesDiskIndex = games
            gamesConfirmed = false
            gamesOpen = false
            diskIndex = system
            actionIndex = system
            return
        }
        if (pool.length === 1) {
            const system = pool[0]
            for (let i = 0; i < disks.count; i++) {
                if (i === system)
                    continue
                const row = disks.get(i)
                if (row.games && !row.windows && canKeep(i)) {
                    gamesMode = "keep"
                    gamesDiskIndex = i
                    gamesConfirmed = false
                    gamesOpen = false
                    diskIndex = system
                    actionIndex = system
                    return
                }
            }
            for (let k = 0; k < disks.count; k++) {
                if (k !== system && windowsKeepable(k)) {
                    gamesMode = "keep"
                    gamesDiskIndex = k
                    gamesConfirmed = true
                    gamesOpen = false
                    diskIndex = system
                    actionIndex = system
                    return
                }
            }
            diskIndex = system
            actionIndex = system
            if (usableOf(system) >= 96)
                chooseSplit()
            else
                clearGames()
            diskIndex = system
            gamesOpen = false
            return
        }
        if (disks.count === 1) {
            diskIndex = 0
            actionIndex = 0
            if (usableOf(0) >= 96)
                chooseSplit()
            else
                clearGames()
            diskIndex = 0
            gamesOpen = false
            return
        }
        diskIndex = -1
        actionIndex = -1
        clearGames()
    }

    function toggleGamesOpen() {
        if (!gamesOpen)
            openGamesSection()
    }

    function reconcileGames() {
        if (gamesMode === "off")
            return
        if (gamesMode === "split") {
            if (!splitFits())
                clearGames()
            else if (osGb < 64 || gamesGb < 32 || osGb + gamesGb > usableGb())
                chooseSplit()
            return
        }
        if (gamesDiskIndex < 0 || gamesDiskIndex >= disks.count || gamesDiskIndex === diskIndex)
            clearGames()
    }

    function beginConfirm(action, index, startInstall) {
        const picked = parseInt(index, 10)
        if (picked < 0 || picked >= disks.count)
            return
        if (action === "gamesKeep" && !canKeep(picked))
            return
        orderRead = false
        confirmAction = action
        confirmIndex = picked
        confirmStartsInstall = !!startInstall
        confirmStep = 1
    }

    function confirmNo() {
        confirmStep = 0
        confirmAction = ""
        confirmStartsInstall = false
        orderRead = false
    }

    function chooseDrives() {
        driveListToken += 1
    }

    function installOrder() {
        if (diskIndex < 0 || diskIndex >= disks.count)
            return ""
        let text
        if (gamesMode === "split")
            text = driveLabel(diskIndex) + " will be wiped. WASD uses the first " + osGb + " GB. The rest, " + gamesGb + " GB, is wiped and used for /games."
        else
            text = driveLabel(diskIndex) + " will be wiped and used for WASD."
        if (disks.get(diskIndex).windows)
            text += " Windows is on it."
        if (gamesMode !== "format" && gamesMode !== "keep")
            return text
        if (gamesDiskIndex < 0 || gamesDiskIndex >= disks.count || gamesDiskIndex === diskIndex)
            return text
        if (gamesMode === "format")
            text += " " + driveLabel(gamesDiskIndex) + " will be wiped and used for /games."
        else
            text += " " + driveLabel(gamesDiskIndex) + " will be used for /games. It will not be wiped, and the files stay."
        if (disks.get(gamesDiskIndex).windows)
            text += " Windows is on it."
        return text
    }

    function showPage(next) {
        const index = parseInt(next, 10)
        if (index < 0 || index > 4 || erasing || installStage === "done")
            return
        if (installStage === "failed")
            installStage = ""
        if (index !== page)
            confirmNo()
        savedOffer = false
        page = index
    }

    function diskForDevice(device) {
        if (!device)
            return -1
        for (let i = 0; i < disks.count; i++) {
            if (disks.get(i).device === device)
                return i
        }
        return -1
    }

    function savedNameList(value) {
        if (!value || value.length === undefined)
            return []
        const names = []
        for (let i = 0; i < value.length; i++) {
            const item = value[i]
            const name = typeof item === "string" ? item : (item && item.name) || ""
            if (name && names.indexOf(name) < 0)
                names.push(name)
        }
        return names
    }

    function savedPicture(name, list, fallback) {
        const text = String(name || "")
        if (!/^[A-Za-z0-9._-]+$/.test(text))
            return fallback
        if (list && list.length && list.indexOf(text) < 0)
            return fallback
        return text
    }

    function savedGroups(rows) {
        const apps = []
        const games = []
        const emulators = []
        const other = []
        const list = rows || []
        for (let i = 0; i < list.length; i++) {
            const item = list[i]
            const name = item && item.name
            if (!name)
                continue
            if (offeredAppNames.indexOf(name) >= 0)
                apps.push(name)
            else if (gameNames.indexOf(name) >= 0)
                games.push(name)
            else if (emulatorNames.indexOf(name) >= 0)
                emulators.push(name)
            else
                other.push(name)
        }
        return { apps: apps, games: games, emulators: emulators, other: other }
    }

    function savedApps(rows) {
        return rows || []
    }

    function knownNames(value, allowed) {
        const names = savedNameList(value)
        const kept = []
        for (let i = 0; i < names.length; i++) {
            if (allowed.indexOf(names[i]) >= 0)
                kept.push(names[i])
        }
        return kept
    }

    function savedGamesNote(saved, osIndex) {
        const games = saved.games
        if (!games || !games.mode || games.mode === "off")
            return { ok: true, line: "Games drive: the whole drive is WASD." }
        if (games.mode === "split") {
            const osGb = parseInt(games.osGb, 10)
            const gamesGb = parseInt(games.gamesGb, 10)
            if (!isFinite(osGb) || !isFinite(gamesGb) || osGb < 64 || gamesGb < 32)
                return { ok: false, line: "The saved game sizes do not fit." }
            if (osIndex < 0)
                return { ok: false, line: "" }
            if (osGb + gamesGb > usableOf(osIndex))
                return { ok: false, line: "The saved game sizes do not fit this drive." }
            return {
                ok: true,
                line: "Games drive: WASD keeps the first " + osGb + " GB. The rest is /games. The games on this drive are erased and created again."
            }
        }
        const target = diskForDevice(String(games.device || ""))
        if (target < 0 || target === osIndex)
            return { ok: false, line: "The games drive from that install is not here." }
        const row = disks.get(target)
        if (games.mode === "keep") {
            if (row.hibernated || String(row.uuid || "") !== String(games.uuid || "") || String(row.part || "") !== String(games.part || ""))
                return { ok: false, line: "The games drive from that install is not here." }
            return { ok: true, line: "Games drive: " + driveLabel(target) + " is kept. It will not be erased." }
        }
        if (games.mode === "format") {
            if (row.windows)
                return { ok: false, line: "The games drive has Windows on it. Change something to choose it again." }
            return { ok: true, line: "Games drive: " + driveLabel(target) + " will be erased and used for /games." }
        }
        return { ok: false, line: "The games choice could not be read." }
    }

    function offerSaved(saved) {
        savedRestoreHome = false
        homeWarn = false
        if (!saved || typeof saved !== "object")
            return
        const user = String(saved.user || "").trim()
        const host = String(saved.hostname || "").trim().toLowerCase()
        if (!/^[a-z][a-z0-9-]{0,31}$/.test(user) || user === "root")
            return
        if (!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(host))
            return
        const copy = saved
        copy.user = user
        copy.hostname = host
        copy.avatar = savedPicture(saved.avatar, files.icons, "knight.jpg")
        copy.loading = savedPicture(saved.loading, files.loading, "stained-glass.jpg")
        copy.login = savedPicture(saved.login, files.login, "throne.jpg")
        copy.wallpaper = savedPicture(saved.wallpaper, files.wallpapers, "stained-glass.jpg")
        copy.launchers = knownNames(saved.launchers, launcherNames)
        copy.agents = knownNames(saved.agents, agentNames)
        copy.password = saved.password === true
        savedChoices = copy
        const lines = [
            "Username: " + user,
            "Computer name: " + host,
            copy.password ? "Password: set after the reboot." : "No password.",
            "Account picture: " + copy.avatar,
            "Loading picture: " + copy.loading,
            "Sign-in picture: " + copy.login,
            "Desktop picture: " + copy.wallpaper
        ]
        const groups = savedGroups(saved.apps)
        lines.push("Apps: " + (groups.apps.concat(groups.other).join(", ") || "None"))
        lines.push("Games: " + (groups.games.join(", ") || "None"))
        lines.push("Emulators: " + (groups.emulators.join(", ") || "None"))
        lines.push("Launchers: " + (copy.launchers.join(", ") || "None"))
        lines.push("Agents: " + (copy.agents.join(", ") || "None"))
        const index = diskForDevice(String(saved.device || ""))
        let ok = index >= 0
        if (index < 0) {
            lines.push("The drive from that install is not on this computer.")
        } else {
            let drive = "Drive: " + driveLabel(index) + ". This drive will be erased."
            if (disks.get(index).windows) {
                drive += " Windows is on it."
                ok = false
            }
            lines.push(drive)
        }
        const gamesNote = savedGamesNote(saved, index)
        if (gamesNote.line)
            lines.push(gamesNote.line)
        if (!gamesNote.ok)
            ok = false
        const gamesKept = saved.games && saved.games.mode === "keep"
        const gamesFs = String((saved.games && saved.games.fstype) || "")
        savedRestoreHome = !!(ok && gamesKept && (gamesFs === "btrfs" || gamesFs === "ext4" || gamesFs === "xfs"))
        if (savedRestoreHome) {
            lines.push("The " + user + " home directory will be restored.")
            lines.push("The Downloads folder is left out when the games drive does not have room for it.")
            lines.push("The copy on the games drive is removed after the restore.")
        }
        savedLines = lines
        savedInstallOk = ok
        savedOffer = true
        page = 0
    }

    function declineSaved() {
        if (savedRestoreHome) {
            homeWarn = true
            return
        }
        leaveSaved()
    }

    function dismissHomeWarn() {
        homeWarn = false
    }

    function leaveSaved() {
        homeWarn = false
        savedRestoreHome = false
        userName = ""
        setPassword = false
        page = 0
        savedOffer = false
    }

    function savedInstallBody() {
        if (!savedInstallOk || !savedChoices)
            return ""
        const saved = savedChoices
        const index = diskForDevice(String(saved.device || ""))
        if (index < 0)
            return ""
        const row = disks.get(index)
        if (row.windows)
            return ""
        const payload = {
            disk: row.name,
            device: row.device,
            serial: row.serial || "",
            wwn: row.wwn || "",
            bytes: Math.round(row.bytes || 0),
            hostname: saved.hostname,
            user: saved.user,
            avatar: saved.avatar || "",
            password: saved.password === true,
            loading: saved.loading,
            login: saved.login,
            theme: "We10XOS-dark",
            wallpaper: saved.wallpaper,
            apps: savedApps(saved.apps),
            agents: saved.agents || [],
            launchers: saved.launchers || []
        }
        if (savedRestoreHome)
            payload.restoreHome = true
        const games = saved.games
        if (games && games.mode === "split") {
            payload.games = {
                mode: "split",
                osGb: parseInt(games.osGb, 10),
                gamesGb: parseInt(games.gamesGb, 10),
                bytes: Math.round(row.bytes || 0)
            }
        } else if (games && (games.mode === "keep" || games.mode === "format")) {
            const target = diskForDevice(String(games.device || ""))
            if (target < 0 || target === index)
                return ""
            const grow = disks.get(target)
            const copy = {
                mode: games.mode,
                device: grow.device,
                disk: grow.name,
                serial: grow.serial || "",
                wwn: grow.wwn || "",
                bytes: Math.round(grow.bytes || 0),
                confirmed: true
            }
            if (games.mode === "keep") {
                copy.part = grow.part || ""
                copy.fstype = grow.fstype || ""
                copy.uuid = grow.uuid || ""
                if (games.libraries)
                    copy.libraries = games.libraries
            }
            payload.games = copy
        }
        return JSON.stringify(payload, null, 2)
    }

    function installSaved() {
        if (!savedInstallOk)
            return
        const body = savedInstallBody()
        if (!body)
            return
        if (bridge || !liveSession) {
            savedLine = "Saved your choices. Nothing was erased."
            savedOffer = false
            if (bridge)
                bridge.save(body)
            return
        }
        if (!liveLoader.item) {
            savedLine = "The installer is not ready. Nothing was erased."
            return
        }
        beginInstallStatus()
        liveLoader.item.erase(utf8Base64(body))
    }

    function stageRank(stage) {
        const order = ["prepare", "copy", "account", "boot", "done"]
        for (let i = 0; i < order.length; i++) {
            if (order[i] === stage)
                return i
        }
        return -1
    }

    function stageForLine(line) {
        if (line === "Preparing the disk.")
            return "prepare"
        if (line === "Copying WASD.")
            return "copy"
        if (line === "Setting up your account.")
            return "account"
        if (line === "Installing the bootloader.")
            return "boot"
        if (line === continueLine)
            return "done"
        return ""
    }

    function copyPercentOf(line) {
        const matched = /^Copying WASD\. ([0-9]{1,3})$/.exec(line)
        if (!matched)
            return -1
        const value = parseInt(matched[1], 10)
        if (value > 100)
            return -1
        return value
    }

    function installLine() {
        if (installStage === "prepare")
            return "Preparing the disk."
        if (installStage === "copy")
            return "Copying WASD."
        if (installStage === "account")
            return "Setting up your account."
        if (installStage === "boot")
            return "Installing the bootloader."
        if (installStage === "done")
            return continueLine
        if (installStage === "failed")
            return savedLine
        return ""
    }

    function applyInstallLine(text) {
        const line = String(text || "").replace(/\s+/g, " ").trim()
        const percent = copyPercentOf(line)
        if (percent >= 0) {
            if (installStage === "failed" || installStage === "done" || installStage === "account" || installStage === "boot")
                return false
            if (installStage !== "copy") {
                if (installStage !== "" && stageRank("copy") < stageRank(installStage))
                    return false
                installStage = "copy"
                if ((" " + stagesSeen + " ").indexOf(" copy ") < 0)
                    stagesSeen = stagesSeen ? stagesSeen + " copy" : "copy"
                erasing = true
                savedLine = installLine()
                syncAwake()
            }
            if (copyPercent < 0 || percent > copyPercent)
                copyPercent = percent
            return true
        }
        const next = stageForLine(line)
        if (!next || installStage === "failed" || installStage === "done")
            return false
        if (installStage !== "" && stageRank(next) < stageRank(installStage))
            return false
        installStage = next
        if ((" " + stagesSeen + " ").indexOf(" " + next + " ") < 0)
            stagesSeen = stagesSeen ? stagesSeen + " " + next : next
        erasing = true
        savedLine = installLine()
        syncAwake()
        return true
    }

    function syncAwake() {
        if (!liveSession || liveLoader.item === null)
            return
        if (installStage === "copy")
            liveLoader.item.holdAwake()
        else
            liveLoader.item.releaseAwake()
    }

    function noteInstall(text) {
        const lines = String(text || "").split("\n")
        let moved = false
        for (let i = 0; i < lines.length; i++) {
            if (applyInstallLine(lines[i]))
                moved = true
        }
        return moved
    }

    function stageSeen(stage) {
        return (" " + stagesSeen + " ").indexOf(" " + stage + " ") >= 0
    }

    function beginInstallStatus() {
        installStage = "prepare"
        copyPercent = -1
        stagesSeen = "prepare"
        erasing = true
        restartSent = false
        restartGate = false
        savedLine = installLine()
        confirmNo()
    }

    function failInstall(text) {
        if (installStage === "done")
            return
        const line = String(text || "").replace(/\s+/g, " ").trim()
        if (!line || line.indexOf("Traceback") >= 0 || line.indexOf("File \"") >= 0)
            savedLine = "Nothing was erased."
        else
            savedLine = line.length > 160 ? line.slice(0, 160) : line
        installStage = "failed"
        copyPercent = -1
        restartGate = false
        erasing = false
        syncAwake()
    }

    function restartNow() {
        // Return and Enter can both arrive for one keypress. One press restarts.
        if (!restartReady || restartSent || restartGate)
            return
        restartGate = true
        Qt.callLater(function() { restartGate = false })
        restartAsked = true
        restartSent = true
        if (!liveSession || !liveLoader.item)
            return
        liveLoader.item.restart()
    }

    function confirmYes() {
        if (confirmStep < 1)
            return
        const start = confirmStartsInstall && confirmAction === "system"
        if (start && !orderRead)
            return
        applyConfirm()
        confirmStep = 0
        confirmAction = ""
        confirmStartsInstall = false
        orderRead = false
        if (start)
            saveChoices()
    }

    function applyConfirm() {
        const index = confirmIndex
        if (index < 0 || index >= disks.count)
            return
        const row = disks.get(index)
        if (confirmAction === "system") {
            removeWipe(row)
            if (gamesDiskIndex === index)
                clearGames()
            diskIndex = index
            systemConfirmed = true
            return
        }
        if (confirmAction === "gamesWipe" || confirmAction === "gamesKeep") {
            if (confirmAction === "gamesKeep" && !canKeep(index))
                return
            removeWipe(row)
            if (diskIndex === index)
                diskIndex = -1
            gamesMode = confirmAction === "gamesKeep" ? "keep" : "format"
            gamesDiskIndex = index
            gamesConfirmed = true
            return
        }
        if (confirmAction === "leave") {
            if (diskIndex === index)
                diskIndex = -1
            if (gamesDiskIndex === index)
                clearGames()
            addWipe(row)
        }
    }

    function confirmTitle() {
        if (confirmStartsInstall)
            return "Install WASD"
        if (confirmIndex < 0 || confirmIndex >= disks.count)
            return ""
        const row = disks.get(confirmIndex)
        if (row.windows && confirmAction === "system")
            return "This erases Windows."
        if (row.windows)
            return "Windows is on this drive."
        if (confirmAction === "gamesKeep")
            return "Use this drive for games?"
        if (confirmAction === "gamesWipe")
            return "Wipe this drive and use it for games?"
        if (confirmAction === "leave")
            return "Wipe this drive and leave it empty?"
        return "This drive will be wiped."
    }

    function confirmBody() {
        if (confirmStartsInstall)
            return installOrder()
        if (confirmIndex < 0 || confirmIndex >= disks.count)
            return ""
        if (confirmAction === "gamesKeep")
            return "WASD will use this drive and will NOT wipe it. Are you sure?"
        if (confirmAction === "leave")
            return "The files will be deleted. WASD will not install here and will not use it for games. Are you sure?"
        if (confirmAction === "gamesWipe")
            return "Everything on it will be deleted. The drive is named games and mounted at /games. Are you sure?"
        return "Everything on it will be deleted. Are you sure?"
    }

    function installOrConfirm() {
        if (installBlocked || diskIndex < 0 || erasing)
            return
        beginConfirm("system", diskIndex, true)
    }

    function openLook(which) {
        lookOpen = lookOpen === which ? "" : which
    }

    function openApps(which) {
        appsOpen = appsOpen === which ? "" : which
    }

    function advanceApps() {
        const order = ["general", "games", "emulators", "launchers", "agents"]
        let index = -1
        for (let i = 0; i < order.length; i++) {
            if (appsOpen === order[i])
                index = i
        }
        if (index < order.length - 1) {
            appsOpen = order[index + 1]
            return
        }
        page = 3
    }

    function toggleApp(name, id, extra) {
        if (extra) {
            const next = []
            let found = false
            for (let i = 0; i < pickedExtras.length; i++) {
                if (pickedExtras[i].id === id) {
                    found = true
                    continue
                }
                next.push(pickedExtras[i])
            }
            if (!found)
                next.push({ name: name, id: id })
            pickedExtras = next
            return
        }
        const copy = Object.assign({}, appOn)
        copy[name] = !copy[name]
        appOn = copy
    }

    function extraPicked(id) {
        for (let i = 0; i < pickedExtras.length; i++) {
            if (pickedExtras[i].id === id)
                return true
        }
        return false
    }

    function toggleAgent(name) {
        const copy = Object.assign({}, agentOn)
        copy[name] = !copy[name]
        agentOn = copy
    }

    function selectAllApps() {
        const copy = Object.assign({}, appOn)
        for (let i = 0; i < offeredAppNames.length; i++)
            copy[offeredAppNames[i]] = true
        appOn = copy
    }

    function selectNoneApps() {
        const copy = Object.assign({}, appOn)
        for (let i = 0; i < offeredAppNames.length; i++)
            copy[offeredAppNames[i]] = false
        appOn = copy
        pickedExtras = []
    }

    function toggleGame(name) {
        const copy = Object.assign({}, gameOn)
        copy[name] = !copy[name]
        gameOn = copy
    }

    function selectAllGames() {
        const copy = {}
        for (let i = 0; i < gameNames.length; i++)
            copy[gameNames[i]] = true
        gameOn = copy
    }

    function selectNoneGames() {
        const copy = {}
        for (let i = 0; i < gameNames.length; i++)
            copy[gameNames[i]] = false
        gameOn = copy
    }

    function toggleEmulator(name) {
        const copy = Object.assign({}, emulatorOn)
        copy[name] = !copy[name]
        emulatorOn = copy
    }

    function selectAllEmulators() {
        const copy = {}
        for (let i = 0; i < emulatorNames.length; i++)
            copy[emulatorNames[i]] = true
        emulatorOn = copy
    }

    function selectNoneEmulators() {
        const copy = {}
        for (let i = 0; i < emulatorNames.length; i++)
            copy[emulatorNames[i]] = false
        emulatorOn = copy
    }

    function selectAllAgents() {
        const copy = {}
        for (let i = 0; i < agentNames.length; i++)
            copy[agentNames[i]] = true
        agentOn = copy
    }

    function selectNoneAgents() {
        const copy = {}
        for (let i = 0; i < agentNames.length; i++)
            copy[agentNames[i]] = false
        agentOn = copy
    }

    function toggleLauncher(name) {
        const battleOn = name === "Battle.net" && !launcherOn[name]
        const rockstarOn = name === "Rockstar Launcher" && !launcherOn[name]
        const starOn = name === "Star Citizen" && !launcherOn[name]
        const copy = Object.assign({}, launcherOn)
        copy[name] = !copy[name]
        launcherOn = copy
        if (battleOn)
            battleNetWarn = true
        else if (rockstarOn)
            rockstarWarn = true
        else if (starOn)
            starCitizenWarn = true
    }

    function selectAllLaunchers() {
        const battle = !launcherOn["Battle.net"]
        const rockstar = !launcherOn["Rockstar Launcher"]
        const star = !launcherOn["Star Citizen"]
        const copy = {}
        for (let i = 0; i < launcherNames.length; i++)
            copy[launcherNames[i]] = true
        launcherOn = copy
        rockstarWarnNext = battle && rockstar
        starCitizenWarnNext = star && (battle || rockstar)
        if (battle)
            battleNetWarn = true
        else if (rockstar)
            rockstarWarn = true
        else if (star)
            starCitizenWarn = true
    }

    function dismissBattleNetWarn() {
        battleNetWarn = false
        if (rockstarWarnNext) {
            rockstarWarnNext = false
            rockstarWarn = true
        } else if (starCitizenWarnNext) {
            starCitizenWarnNext = false
            starCitizenWarn = true
        }
    }

    function dismissRockstarWarn() {
        rockstarWarn = false
        rockstarWarnNext = false
        if (starCitizenWarnNext) {
            starCitizenWarnNext = false
            starCitizenWarn = true
        }
    }

    function dismissStarCitizenWarn() {
        starCitizenWarn = false
        starCitizenWarnNext = false
    }

    function selectNoneLaunchers() {
        const copy = {}
        for (let i = 0; i < launcherNames.length; i++)
            copy[launcherNames[i]] = false
        launcherOn = copy
    }

    function selectedLauncherNames() {
        const names = []
        for (let i = 0; i < launcherNames.length; i++) {
            if (launcherOn[launcherNames[i]])
                names.push(launcherNames[i])
        }
        return names
    }

    function selectedGameNames() {
        const names = []
        for (let i = 0; i < gameNames.length; i++) {
            if (gameOn[gameNames[i]])
                names.push(gameNames[i])
        }
        return names
    }

    function selectedEmulatorNames() {
        const names = []
        for (let i = 0; i < emulatorNames.length; i++) {
            if (emulatorOn[emulatorNames[i]])
                names.push(emulatorNames[i])
        }
        return names
    }

    function appCount() {
        let count = pickedExtras.length
        for (let i = 0; i < offeredAppNames.length; i++) {
            if (appOn[offeredAppNames[i]])
                count = count + 1
        }
        return count
    }

    function selectedAgentNames() {
        const names = []
        for (let i = 0; i < agentNames.length; i++) {
            if (agentOn[agentNames[i]])
                names.push(agentNames[i])
        }
        return names
    }

    function queryEdited(text) {
        appQuery = text
        searchTimer.restart()
    }

    function refreshShown() {
        const query = appQuery.trim().toLowerCase()
        shownApps.clear()
        if (!query) {
            for (let i = 0; i < offeredAppNames.length; i++)
                shownApps.append({ name: offeredAppNames[i], id: offeredAppIds[i], extra: false })
            searchShownIds = ""
            return
        }
        const seen = {}
        for (let i = 0; i < offeredAppNames.length; i++) {
            if (offeredAppNames[i].toLowerCase().indexOf(query) < 0)
                continue
            seen[offeredAppIds[i]] = true
            shownApps.append({ name: offeredAppNames[i], id: offeredAppIds[i], extra: false })
        }
        for (let j = 0; j < searchHits.length; j++) {
            const hit = searchHits[j]
            if (!hit || !hit.id || seen[hit.id])
                continue
            if (gameIds.indexOf(hit.id) >= 0 || emulatorIds.indexOf(hit.id) >= 0)
                continue
            const curated = offeredAppIds.indexOf(hit.id)
            seen[hit.id] = true
            if (curated >= 0)
                shownApps.append({ name: offeredAppNames[curated], id: offeredAppIds[curated], extra: false })
            else
                shownApps.append({ name: hit.name || hit.id, id: hit.id, extra: true })
        }
        const ids = []
        for (let n = 0; n < shownApps.count; n++)
            ids.push(shownApps.get(n).id)
        searchShownIds = ids.join(" ")
    }

    function searchFlathub(query) {
        searchSerial = searchSerial + 1
        const serial = searchSerial
        const xhr = new XMLHttpRequest()
        xhr.open("POST", "https://flathub.org/api/v2/search")
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE || serial !== win.searchSerial)
                return
            const hits = []
            if (xhr.status === 200) {
                try {
                    const data = JSON.parse(xhr.responseText)
                    const rows = data.hits || []
                    for (let i = 0; i < rows.length; i++) {
                        const hit = rows[i]
                        if (!hit || hit.type !== "desktop-application")
                            continue
                        const id = hit.app_id || ""
                        const name = hit.name || id
                        if (!id || !name)
                            continue
                        hits.push({ name: name, id: id })
                        if (hits.length >= 12)
                            break
                    }
                } catch (e) {
                }
            }
            win.searchHits = hits
            win.refreshShown()
        }
        xhr.send(JSON.stringify({ query: query }))
    }

    function choicesJson() {
        const apps = []
        for (let i = 0; i < offeredAppNames.length; i++) {
            if (appOn[offeredAppNames[i]])
                apps.push({ name: offeredAppNames[i], id: offeredAppIds[i] })
        }
        for (let g = 0; g < gameNames.length; g++) {
            if (gameOn[gameNames[g]])
                apps.push({ name: gameNames[g], id: gameIds[g] })
        }
        for (let e = 0; e < emulatorNames.length; e++) {
            if (emulatorOn[emulatorNames[e]])
                apps.push({ name: emulatorNames[e], id: emulatorIds[e] })
        }
        for (let j = 0; j < pickedExtras.length; j++)
            apps.push(pickedExtras[j])
        const agents = selectedAgentNames()
        let diskName = ""
        let device = ""
        let diskBytes = 0
        if (diskIndex >= 0 && diskIndex < disks.count) {
            diskName = disks.get(diskIndex).name
            device = disks.get(diskIndex).device || ""
            diskBytes = Math.round(disks.get(diskIndex).bytes || 0)
        }
        const payload = {
            disk: diskName,
            device: device,
            serial: diskIndex >= 0 && diskIndex < disks.count ? (disks.get(diskIndex).serial || "") : "",
            wwn: diskIndex >= 0 && diskIndex < disks.count ? (disks.get(diskIndex).wwn || "") : "",
            bytes: diskBytes,
            hostname: hostname.toLowerCase(),
            user: userName.trim(),
            avatar: avatar,
            password: setPassword,
            loading: loadingChoice,
            login: loginChoice,
            theme: themeChoice,
            wallpaper: wallpaperChoice,
            apps: apps,
            agents: agents,
            launchers: selectedLauncherNames()
        }
        if (gamesMode === "split") {
            payload.games = {
                mode: "split",
                osGb: osGb,
                gamesGb: gamesGb,
                bytes: diskBytes
            }
        } else if ((gamesMode === "keep" || gamesMode === "format") && gamesDiskIndex >= 0 && gamesDiskIndex < disks.count) {
            const grow = disks.get(gamesDiskIndex)
            const games = {
                mode: gamesMode,
                device: grow.device || "",
                disk: grow.name,
                serial: grow.serial || "",
                wwn: grow.wwn || "",
                bytes: Math.round(grow.bytes || 0)
            }
            if (gamesMode === "keep") {
                games.part = grow.part || ""
                games.fstype = grow.fstype || ""
                games.uuid = grow.uuid || ""
                const libs = libraryList(grow)
                if (libs.length)
                    games.libraries = libs
            }
            if (gamesConfirmed)
                games.confirmed = true
            payload.games = games
        }
        const wipe = []
        for (let w = 0; w < wipeDrives.length; w++) {
            const item = wipeDrives[w]
            if (/^(nvme[0-9]+n[0-9]+|sd[a-z]+|vd[a-z]+|mmcblk[0-9]+|hd[a-z]+)$/.test(item.device || ""))
                wipe.push({
                    device: item.device,
                    disk: item.disk,
                    serial: item.serial || "",
                    wwn: item.wwn || "",
                    bytes: Math.round(item.bytes || 0),
                    confirmed: true
                })
        }
        if (wipe.length)
            payload.wipe = wipe
        const savedWifi = wifiChoice()
        if (savedWifi)
            payload.wifi = savedWifi
        const savedTcp = tcpChoice()
        if (savedTcp)
            payload.tcp = savedTcp
        if (displayState && typeof displayState === "object") {
            const cleanedMons = []
            const srcMons = Array.isArray(displayState.monitors) ? displayState.monitors : []
            for (let m = 0; m < srcMons.length; m++) {
                const item = srcMons[m]
                if (!item || !item.hardware_id || !item.connector)
                    continue
                cleanedMons.push({
                    hardware_id: String(item.hardware_id),
                    connector: String(item.connector),
                    label: String(item.label || item.connector),
                    enabled: item.enabled !== false,
                    primary: !!item.primary,
                    width: Math.round(Number(item.width || 0)),
                    height: Math.round(Number(item.height || 0)),
                    refresh_hz: Math.round(Number(item.refresh_hz || 60) * 100) / 100,
                    x: Math.round(Number(item.x || 0)),
                    y: Math.round(Number(item.y || 0)),
                    rotation: Math.round(Number(item.rotation || 1)),
                    scale: Number(item.scale || 1)
                })
            }
            payload.displays = {
                lock_refresh: !!displayState.lock_refresh,
                lock_layout: !!displayState.lock_layout,
                basic_graphics: !!displayState.basic_graphics,
                monitors: cleanedMons
            }
        }
        return JSON.stringify(payload, null, 2)
    }

    function saveChoices() {
        if (installBlocked || diskIndex < 0)
            return
        if (!hostnameOk) {
            savedLine = ""
            page = 3
            return
        }
        if (userName.trim() === "") {
            savedLine = "Choose a username first."
            page = 0
            return
        }
        if (!userOk) {
            savedLine = ""
            page = 0
            return
        }
        if (bridge || !liveSession) {
            savedLine = "Saved your choices. Nothing was erased."
            if (bridge)
                bridge.save(choicesJson())
            return
        }
        const device = disks.get(diskIndex).device || ""
        if (!/^(nvme[0-9]+n[0-9]+|sd[a-z]+|vd[a-z]+|mmcblk[0-9]+|hd[a-z]+)$/.test(device)) {
            savedLine = "Choose a disk again. Nothing was erased."
            return
        }
        if (!liveLoader.item) {
            savedLine = "The installer is not ready. Nothing was erased."
            return
        }
        beginInstallStatus()
        liveLoader.item.erase(utf8Base64(choicesJson()))
    }

    function applyLive(payload) {
        const data = JSON.parse(payload)
        warnings = data.warnings || []
        installBlocked = !!data.blocked
        clearGames()
        gamesOpen = false
        diskIndex = -1
        disks.clear()
        const rows = data.disks || []
        for (let i = 0; i < rows.length; i++) {
            const row = rows[i]
            const libraries = libraryText(row.libraries)
            disks.append({
                name: row.name,
                kind: row.kind || "",
                size: row.size || "",
                windows: !!row.windows,
                occupied: !!row.occupied,
                device: row.device || "",
                bytes: row.bytes || 0,
                serial: row.serial || "",
                wwn: row.wwn || "",
                games: !!row.games,
                part: row.part || "",
                fstype: row.fstype || "",
                uuid: row.uuid || "",
                free: row.free || 0,
                hibernated: !!row.hibernated,
                steam: !!row.steam || libraries !== "",
                libraries: libraries,
                rotational: !!row.rotational,
                usb: !!row.usb,
                solid: row.solid === false || row.rotational || row.usb ? false : true
            })
        }
        if (disks.count > 0)
            assignLayout()
        if (data.saved)
            offerSaved(data.saved)
    }

    function diskSnapshot() {
        const rows = []
        for (let i = 0; i < disks.count; i++) {
            const row = disks.get(i)
            rows.push({ name: row.name, windows: !!row.windows, occupied: !!row.occupied, device: row.device || "", games: !!row.games })
        }
        return JSON.stringify({ index: diskIndex, blocked: installBlocked, rows: rows })
    }

    Timer {
        interval: 3000
        repeat: true
        running: win.liveSession && win.installStage === ""
        onTriggered: win.refreshNetwork(false)
    }

    Timer {
        id: searchTimer
        interval: 300
        onTriggered: {
            const query = win.appQuery.trim()
            if (query.length < 2) {
                win.searchSerial = win.searchSerial + 1
                win.searchHits = []
                win.refreshShown()
                return
            }
            win.searchFlathub(query)
        }
    }

    Connections {
        target: win.bridge
        enabled: win.bridge !== null
        function onFound(payload) {
            win.searchHits = JSON.parse(payload)
            win.refreshShown()
        }
    }

    onAppQueryChanged: refreshShown()
    onDiskIndexChanged: {
        systemConfirmed = false
        reconcileGames()
    }

    Component.onCompleted: boot()

    Rectangle {
        id: shell
        objectName: "shell"
        anchors.fill: parent
        color: win.bg
        border.color: Qt.rgba(1, 1, 1, 0.08)
        border.width: 1

        Rectangle {
            id: titlebar
            height: 38
            anchors.left: parent.left
            anchors.right: parent.right
            color: win.titlebar

            Text {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.leftMargin: 16
                text: "WASD Install"
                color: win.muted
                font.family: win.bodyFont
                font.pixelSize: 13
            }

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: 14
                width: 14
                height: 14
                radius: 7
                color: "transparent"
                border.color: Qt.rgba(1, 1, 1, 0.28)
                border.width: 1

                MouseArea {
                    anchors.fill: parent
                    enabled: win.installStage === "" || win.installStage === "failed" || win.installStage === "done"
                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: Qt.quit()
                }
            }

            MouseArea {
                anchors.fill: parent
                anchors.rightMargin: 40
                onPressed: win.startSystemMove()
            }
        }

        Rectangle {
            id: rail
            anchors.top: titlebar.bottom
            anchors.bottom: parent.bottom
            width: 220
            color: win.rail

            Image {
                id: logo
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.margins: 28
                width: 84
                fillMode: Image.PreserveAspectFit
                source: win.art("wasd-icons", "wasd-logo.png")
                sourceSize: Qt.size(168, 168)
                cache: true
            }

            Column {
                anchors.top: logo.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.topMargin: 28
                anchors.leftMargin: 22
                anchors.rightMargin: 22
                spacing: 6

                Repeater {
                    model: ["User", "Look", "Apps", "System", "Displays", "Disk"]
                    delegate: Rectangle {
                        id: step
                        required property string modelData
                        required property int index
                        width: parent.width
                        height: 40
                        radius: 10
                        color: win.page === index ? win.navOn : (stepArea.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent")
                        antialiasing: true

                        Text {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            verticalAlignment: Text.AlignVCenter
                            text: modelData
                            color: win.page === index ? win.ink : win.muted
                            font.family: win.bodyFont
                            font.pixelSize: 16
                            font.bold: win.page === index
                        }

                        MouseArea {
                            id: stepArea
                            anchors.fill: parent
                            enabled: !win.erasing
                            hoverEnabled: true
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: win.showPage(index)
                        }
                    }
                }
            }

            Rectangle {
                anchors.right: parent.right
                width: 1
                height: parent.height
                color: win.line
            }
        }

        Item {
            anchors.top: titlebar.bottom
            anchors.bottom: parent.bottom
            anchors.left: rail.right
            anchors.right: parent.right

            Loader {
                anchors.fill: parent
                sourceComponent: win.installStage !== "" ? statusComp : win.savedOffer ? savedComp : win.page === 0 ? userComp : win.page === 1 ? lookComp : win.page === 2 ? appsComp : win.page === 3 ? systemComp : win.page === 4 ? displaysComp : diskComp
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: win.battleNetWarn
        z: 20
        color: Qt.rgba(0, 0, 0, 0.62)

        MouseArea {
            anchors.fill: parent
        }

        Rectangle {
            objectName: "battleNetWarn"
            z: 1
            anchors.centerIn: parent
            width: Math.min(520, parent.width - 80)
            height: battleNetColumn.height + 36
            radius: 14
            color: win.card
            border.width: 1
            border.color: win.line
            antialiasing: true

            MouseArea {
                anchors.fill: parent
            }

            Column {
                id: battleNetColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 18
                spacing: 12

                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "Battle.net"
                    color: win.ink
                    font.family: win.titleFont
                    font.pixelSize: 26
                }

                Text {
                    objectName: "battleNetWarnBody"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: win.battleNetWarnBody
                    color: win.ink
                    font.family: win.bodyFont
                    font.pixelSize: 16
                }

                Rectangle {
                    objectName: "battleNetWarnOk"
                    width: battleNetOkLabel.implicitWidth + 28
                    height: 36
                    radius: 9
                    color: win.button
                    antialiasing: true

                    Text {
                        id: battleNetOkLabel
                        anchors.centerIn: parent
                        text: "OK"
                        color: win.buttonInk
                        font.family: win.bodyFont
                        font.pixelSize: 16
                        font.bold: true
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: win.dismissBattleNetWarn()
                    }
                }
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: win.rockstarWarn
        z: 21
        color: Qt.rgba(0, 0, 0, 0.62)

        MouseArea {
            anchors.fill: parent
        }

        Rectangle {
            objectName: "rockstarWarn"
            z: 1
            anchors.centerIn: parent
            width: Math.min(520, parent.width - 80)
            height: rockstarColumn.height + 36
            radius: 14
            color: win.card
            border.width: 1
            border.color: win.line
            antialiasing: true

            MouseArea {
                anchors.fill: parent
            }

            Column {
                id: rockstarColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 18
                spacing: 12

                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "Rockstar Launcher"
                    color: win.ink
                    font.family: win.titleFont
                    font.pixelSize: 26
                }

                Text {
                    objectName: "rockstarWarnBody"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: win.rockstarWarnBody
                    color: win.ink
                    font.family: win.bodyFont
                    font.pixelSize: 16
                }

                Rectangle {
                    objectName: "rockstarWarnOk"
                    width: rockstarOkLabel.implicitWidth + 28
                    height: 36
                    radius: 9
                    color: win.button
                    antialiasing: true

                    Text {
                        id: rockstarOkLabel
                        anchors.centerIn: parent
                        text: "OK"
                        color: win.buttonInk
                        font.family: win.bodyFont
                        font.pixelSize: 16
                        font.bold: true
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: win.dismissRockstarWarn()
                    }
                }
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: win.starCitizenWarn
        z: 22
        color: Qt.rgba(0, 0, 0, 0.62)

        MouseArea {
            anchors.fill: parent
        }

        Rectangle {
            objectName: "starCitizenWarn"
            z: 1
            anchors.centerIn: parent
            width: Math.min(520, parent.width - 80)
            height: starCitizenColumn.height + 36
            radius: 14
            color: win.card
            border.width: 1
            border.color: win.line
            antialiasing: true

            MouseArea {
                anchors.fill: parent
            }

            Column {
                id: starCitizenColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 18
                spacing: 12

                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "Star Citizen"
                    color: win.ink
                    font.family: win.titleFont
                    font.pixelSize: 26
                }

                Text {
                    objectName: "starCitizenWarnBody"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: win.starCitizenWarnBody
                    color: win.ink
                    font.family: win.bodyFont
                    font.pixelSize: 16
                }

                Rectangle {
                    objectName: "starCitizenWarnOk"
                    width: starCitizenOkLabel.implicitWidth + 28
                    height: 36
                    radius: 9
                    color: win.button
                    antialiasing: true

                    Text {
                        id: starCitizenOkLabel
                        anchors.centerIn: parent
                        text: "OK"
                        color: win.buttonInk
                        font.family: win.bodyFont
                        font.pixelSize: 16
                        font.bold: true
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: win.dismissStarCitizenWarn()
                    }
                }
            }
        }
    }

    Shortcut {
        sequence: "Return"
        enabled: win.restartReady
        onActivated: win.restartNow()
    }

    Shortcut {
        sequence: "Enter"
        enabled: win.restartReady
        onActivated: win.restartNow()
    }

    Component {
        id: statusComp
        InstallStatus { host: win }
    }

    Component {
        id: diskComp
        DiskPage { host: win }
    }
    Component {
        id: savedComp
        SavedPage { host: win }
    }
    Component {
        id: userComp
        UserPage { host: win }
    }
    Component {
        id: lookComp
        LookPage { host: win }
    }
    Component {
        id: appsComp
        AppsPage { host: win }
    }
    Component {
        id: systemComp
        SystemPage { host: win }
    }

    Component {
        id: displaysComp
        DisplaysPage { host: win }
    }

    Loader {
        id: liveLoader
        active: win.liveSession
        source: "LiveHost.qml"
        onLoaded: item.probe()
    }

    Connections {
        target: liveLoader.item
        enabled: liveLoader.item !== null
        function onDisks(payload) {
            if (!payload) {
                win.installBlocked = true
                win.warnings = ["The disks could not be read."]
                return
            }
            win.applyLive(payload)
        }
        function onFilesReady(payload) {
            win.files = JSON.parse(payload)
            if (win.savedOffer && win.savedChoices)
                win.offerSaved(win.savedChoices)
        }
        function onStatusLine(line) {
            if (win.installStage === "done" || win.installStage === "failed")
                return
            const text = (line || "").replace(/\s+/g, " ").trim()
            if (!text)
                return
            if (
                text.indexOf("Nothing was erased.") >= 0
                || text === "The disk was erased. The install did not finish."
                || text.indexOf("The games partition was not created.") >= 0
                || text.indexOf("The account was not set up.") >= 0
                || text.indexOf("The installed apps were not copied.") >= 0
                || text.indexOf("Later updates were not pointed at WASD.") >= 0
                || text.indexOf("The security labels were not restored.") >= 0
            ) {
                win.failInstall(text)
                return
            }
            win.noteInstall(text)
        }
        function onEraseFinished(code, line) {
            if (win.installStage === "done")
                return
            win.noteInstall(line || "")
            if (code === 0 && win.installStage === "done")
                return
            if (win.installStage === "failed")
                return
            const text = (line || "").replace(/\s+/g, " ").trim()
            if (code === 0)
                win.failInstall(text || "The installer finished.")
            else
                win.failInstall(text)
        }
    }
}
