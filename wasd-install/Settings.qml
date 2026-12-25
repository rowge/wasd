import QtQuick
import QtQuick.Window

Window {
    id: settings
    objectName: "settingsWindow"
    width: 1040
    height: 760
    visible: true
    title: "WASD Settings"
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

    function initialFiles() {
        try {
            if (typeof WasdFilesJson !== "undefined" && WasdFilesJson)
                return JSON.parse(WasdFilesJson)
        } catch (e) {
        }
        return ({})
    }

    function argValue(flag) {
        const args = Qt.application.arguments
        for (let i = 0; i < args.length - 1; i++) {
            if (args[i] === flag)
                return args[i + 1]
        }
        return ""
    }

    function hasFlag(flag) {
        const args = Qt.application.arguments
        for (let i = 0; i < args.length; i++) {
            if (args[i] === flag)
                return true
        }
        return false
    }

    property bool tool: true
    property bool preview: false
    property int launchersPort: 0
    property int displayPort: 0
    property var displayState: null
    property string shareRoot: initialRoot()
    property var bridge: null
    property string titleFont: "Liberation Sans"
    property string bodyFont: "Liberation Sans"
    // 0 = Look, 1 = Displays, 2 = Launchers
    property int page: 0
    property string lookOpen: ""
    property string loadingChoice: "stained-glass.jpg"
    property string loginChoice: "throne.jpg"
    property string wallpaperChoice: "stained-glass.jpg"
    property string avatarChoice: "knight.jpg"
    property bool avatarTouched: false
    property bool choicesHeld: false
    property bool loadingDirty: false
    property bool loginDirty: false
    property string appliedLoading: "stained-glass.jpg"
    property string appliedLogin: "throne.jpg"
    property bool avatarReady: false
    property string savedLine: ""
    property bool applying: false
    property var files: initialFiles()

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
    readonly property var iconFiles: files.icons || []
    readonly property var loadingFiles: files.loading || []
    readonly property var loginFiles: files.login || []
    readonly property var wallpaperFiles: files.wallpapers || []

    function pickFont(choices, fallback) {
        const families = Qt.fontFamilies()
        for (let i = 0; i < choices.length; i++) {
            if (families.indexOf(choices[i]) >= 0)
                return choices[i]
        }
        return fallback
    }

    function updateDisplayState(state) {
        displayState = state
    }

    function boot() {
        try {
            if (typeof WasdRepo !== "undefined" && WasdRepo)
                shareRoot = WasdRepo
        } catch (e) {
        }
        try {
            if (typeof WasdBridge !== "undefined")
                bridge = WasdBridge
        } catch (e) {
        }
        try {
            if (typeof WasdFilesJson !== "undefined" && WasdFilesJson)
                files = JSON.parse(WasdFilesJson)
        } catch (e) {
        }
        titleFont = pickFont(["Noto Sans", "Liberation Sans", "Segoe UI", "DejaVu Sans"], titleFont)
        bodyFont = pickFont(["Segoe UI", "Liberation Sans", "Noto Sans", "DejaVu Sans"], bodyFont)
        preview = hasFlag("--preview")
        const lp = parseInt(argValue("--launchers-port") || "0", 10)
        launchersPort = isNaN(lp) ? 0 : lp
        const dp = parseInt(argValue("--display-port") || "0", 10)
        displayPort = isNaN(dp) ? 0 : dp
        const initialPage = (argValue("--page") || "").toLowerCase()
        if (initialPage === "displays" || initialPage === "display")
            page = 1
        else if (initialPage === "launchers" || initialPage === "launcher")
            page = 2
        else
            page = 0

        if (bridge) {
            avatarReady = true
        } else {
            avatarChoice = ""
            avatarProbe.active = true
            chosenProbe.active = true
        }
        if (!files.loading)
            lister.active = true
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

    function openLook(which) {
        lookOpen = lookOpen === which ? "" : which
    }

    function safeName(name) {
        return /^[A-Za-z0-9._-]+$/.test(name)
    }

    function needsSystem() {
        if (avatarTouched)
            return true
        if (loadingDirty && loadingChoice !== appliedLoading)
            return true
        if (loginDirty && loginChoice !== appliedLogin)
            return true
        return false
    }

    function rememberApplied() {
        appliedLoading = loadingChoice
        appliedLogin = loginChoice
        loadingDirty = false
        loginDirty = false
        avatarTouched = false
    }

    function applyLook() {
        if (applying)
            return
        if (!safeName(loadingChoice) || !safeName(loginChoice) || !safeName(wallpaperChoice)) {
            savedLine = "Use a picture from the list."
            return
        }
        if (avatarChoice && !safeName(avatarChoice)) {
            savedLine = "Use a picture from the list."
            return
        }
        const payload = {
            loading: loadingChoice,
            login: loginChoice,
            wallpaper: wallpaperChoice
        }
        if (avatarTouched)
            payload.avatar = avatarChoice
        const encoded = JSON.stringify(payload)
        if (bridge) {
            bridge.applyLook(encoded)
            savedLine = "Saved your choices. This computer was not changed."
            return
        }
        applying = true
        savedLine = "Applying."
        applyLoader.active = true
        if (applyLoader.item)
            applyLoader.item.start(wallpaperChoice, loginChoice, loadingChoice, avatarTouched ? avatarChoice : null, needsSystem())
    }

    function listsReady(icons, loading, login, wallpapers) {
        files = {
            icons: icons,
            loading: loading,
            login: login,
            wallpapers: wallpapers
        }
    }

    function avatarFound(name) {
        avatarChoice = /^[A-Za-z0-9._-]+$/.test(name) ? name : ""
        avatarReady = true
    }

    function choicesFound(payload) {
        let data = {}
        try {
            data = JSON.parse(payload || "")
        } catch (e) {
            return
        }
        if (!data || typeof data !== "object")
            return
        if (safeName(data.loading || ""))
            appliedLoading = data.loading
        if (safeName(data.login || ""))
            appliedLogin = data.login
        if (choicesHeld)
            return
        if (safeName(data.loading || ""))
            loadingChoice = data.loading
        if (safeName(data.login || ""))
            loginChoice = data.login
        if (safeName(data.wallpaper || ""))
            wallpaperChoice = data.wallpaper
    }

    Loader {
        id: lister
        active: false
        source: "Lister.qml"
        onLoaded: {
            item.provide.connect(settings.listsReady)
            item.publish()
        }
    }

    Loader {
        id: avatarProbe
        active: false
        source: "AvatarProbe.qml"
        onLoaded: item.current.connect(settings.avatarFound)
    }

    Loader {
        id: chosenProbe
        active: false
        source: "ChosenProbe.qml"
        onLoaded: item.chosen.connect(settings.choicesFound)
    }

    Loader {
        id: applyLoader
        active: false
        source: "ApplyHost.qml"
        onLoaded: {
            if (settings.applying)
                item.start(settings.wallpaperChoice, settings.loginChoice, settings.loadingChoice, settings.avatarTouched ? settings.avatarChoice : null, settings.needsSystem())
        }
    }

    Connections {
        target: applyLoader.item
        enabled: applyLoader.item !== null
        function onFinished(line, ok) {
            settings.applying = false
            settings.savedLine = line
            if (ok)
                settings.rememberApplied()
        }
    }

    Component.onCompleted: boot()

    Rectangle {
        id: shell
        anchors.fill: parent
        color: settings.bg
        border.color: Qt.rgba(1, 1, 1, 0.08)
        border.width: 1

        Rectangle {
            id: titlebar
            height: 38
            anchors.left: parent.left
            anchors.right: parent.right
            color: settings.titlebar

            Text {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.leftMargin: 16
                text: "WASD Settings"
                color: settings.muted
                font.family: settings.bodyFont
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
                    cursorShape: Qt.PointingHandCursor
                    onClicked: Qt.quit()
                }
            }

            MouseArea {
                anchors.fill: parent
                anchors.rightMargin: 40
                onPressed: settings.startSystemMove()
            }
        }

        Rectangle {
            id: rail
            anchors.top: titlebar.bottom
            anchors.bottom: parent.bottom
            width: 220
            color: settings.rail

            Image {
                id: logo
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.margins: 28
                width: 84
                fillMode: Image.PreserveAspectFit
                source: settings.shareRoot.length >= 0 ? settings.art("wasd-icons", "wasd-logo.png") : ""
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
                    model: ["Look", "Displays", "Launchers"]
                    delegate: Rectangle {
                        width: parent.width
                        height: 40
                        radius: 10
                        color: settings.page === index ? settings.navOn : (navArea.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent")
                        antialiasing: true

                        Text {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            verticalAlignment: Text.AlignVCenter
                            text: modelData
                            color: settings.page === index ? settings.ink : settings.muted
                            font.family: settings.bodyFont
                            font.pixelSize: 16
                            font.bold: settings.page === index
                        }

                        MouseArea {
                            id: navArea
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: settings.page = index
                        }
                    }
                }
            }

            Rectangle {
                anchors.right: parent.right
                width: 1
                height: parent.height
                color: settings.line
            }
        }

        Item {
            anchors.top: titlebar.bottom
            anchors.bottom: parent.bottom
            anchors.left: rail.right
            anchors.right: parent.right

            Loader {
                id: contentLoader
                anchors.fill: parent
                sourceComponent: settings.page === 0 ? lookComp : settings.page === 1 ? displaysComp : launchersComp
            }
        }
    }

    Component {
        id: lookComp
        LookPage { host: settings }
    }

    Component {
        id: displaysComp
        DisplaysPage { host: settings }
    }

    Component {
        id: launchersComp
        LaunchersPage { host: settings }
    }
}
