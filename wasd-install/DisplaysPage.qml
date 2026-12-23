import QtQuick

Item {
    id: page
    required property var host

    property bool loading: false
    property bool busy: false
    property bool basicGraphics: false
    property bool lockRefresh: true
    property bool lockLayout: true
    property bool dirtyLive: false
    property string statusLine: ""
    property string errorLine: ""
    property var monitors: []
    property int openRateIndex: -1

    property bool revertActive: false
    property string pendingRevertId: ""
    property int revertSecondsLeft: 0

    function helperPort() {
        return host && host.displayPort ? host.displayPort : 0
    }

    function helperToken() {
        try {
            if (typeof WasdHelperToken !== "undefined" && WasdHelperToken)
                return WasdHelperToken
        } catch (e) {
        }
        return ""
    }

    function formatHz(hz) {
        const num = Number(hz || 0)
        if (!num || isNaN(num))
            return "60 Hz"
        const rounded = Math.round(num)
        if (Math.abs(num - rounded) <= 0.15)
            return rounded + " Hz"
        return num.toFixed(2) + " Hz"
    }

    function recomputePositions(list) {
        let x = 0
        const out = []
        for (let i = 0; i < list.length; i++) {
            const m = Object.assign({}, list[i])
            m.x = x
            m.y = 0
            x += Math.max(640, Number(m.width || 1920))
            out.push(m)
        }
        return out
    }

    function syncHost() {
        if (host && typeof host.updateDisplayState === "function") {
            host.updateDisplayState({
                lock_refresh: lockRefresh,
                lock_layout: lockLayout,
                basic_graphics: basicGraphics,
                monitors: monitors
            })
        }
    }

    function applyStatePayload(data) {
        if (!data || typeof data !== "object")
            return
        basicGraphics = !!data.basicGraphics
        lockRefresh = !!data.lockRefresh
        lockLayout = !!data.lockLayout
        monitors = Array.isArray(data.monitors) ? data.monitors : []
        dirtyLive = false
        openRateIndex = -1
        if (data.pendingRevert && data.pendingRevert.id) {
            revertActive = true
            pendingRevertId = data.pendingRevert.id
            revertSecondsLeft = Number(data.pendingRevert.secondsLeft || 15)
        } else {
            revertActive = false
            pendingRevertId = ""
            revertSecondsLeft = 0
        }
        syncHost()
    }

    function fetchState() {
        const port = helperPort()
        if (!port) {
            if (host && host.displayState && Array.isArray(host.displayState.monitors) && host.displayState.monitors.length > 0) {
                basicGraphics = !!host.displayState.basic_graphics
                lockRefresh = host.displayState.lock_refresh !== undefined ? !!host.displayState.lock_refresh : !basicGraphics
                lockLayout = host.displayState.lock_layout !== undefined ? !!host.displayState.lock_layout : !basicGraphics
                monitors = host.displayState.monitors
                syncHost()
            } else {
                monitors = []
                statusLine = "No display helper connected."
                syncHost()
            }
            return
        }
        loading = true
        errorLine = ""
        const xhr = new XMLHttpRequest()
        xhr.open("GET", "http://127.0.0.1:" + port + "/displays/state")
        xhr.setRequestHeader("X-WASD-Token", helperToken())
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            loading = false
            if (xhr.status !== 200) {
                errorLine = "Could not read display information."
                return
            }
            try {
                applyStatePayload(JSON.parse(xhr.responseText))
            } catch (e) {
                errorLine = "Display data could not be parsed."
            }
        }
        xhr.send()
    }

    function postJson(path, body, onDone) {
        const port = helperPort()
        if (!port) {
            syncHost()
            statusLine = "Saved your choices."
            if (onDone)
                onDone(true, null)
            return
        }
        busy = true
        errorLine = ""
        const xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:" + port + path)
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.setRequestHeader("X-WASD-Token", helperToken())
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            busy = false
            let data = null
            try {
                data = JSON.parse(xhr.responseText || "{}")
            } catch (e) {
                data = null
            }
            if (xhr.status !== 200 || !data || data.ok === false) {
                errorLine = (data && data.error) ? data.error : "Could not update displays."
                if (onDone)
                    onDone(false, data)
                return
            }
            if (data.state)
                applyStatePayload(data.state)
            if (data.message)
                statusLine = data.message
            if (onDone)
                onDone(true, data)
        }
        xhr.send(JSON.stringify(body || {}))
    }

    function setPrimary(index) {
        const copy = []
        for (let i = 0; i < monitors.length; i++) {
            const m = Object.assign({}, monitors[i])
            m.primary = (i === index)
            copy.push(m)
        }
        monitors = copy
        dirtyLive = true
        statusLine = ""
        syncHost()
    }

    function moveMonitor(index, delta) {
        const target = index + delta
        if (target < 0 || target >= monitors.length)
            return
        const copy = monitors.slice()
        const tmp = copy[index]
        copy[index] = copy[target]
        copy[target] = tmp
        monitors = recomputePositions(copy)
        dirtyLive = true
        openRateIndex = -1
        statusLine = ""
        syncHost()
    }

    function setRefreshRate(index, rateObj) {
        const copy = monitors.slice()
        const m = Object.assign({}, copy[index])
        m.refresh_hz = rateObj.refresh_hz
        m.mode_id = rateObj.mode_id
        copy[index] = m
        monitors = copy
        openRateIndex = -1
        dirtyLive = true
        statusLine = ""
        syncHost()
    }

    function applyChanges() {
        openRateIndex = -1
        postJson("/displays/apply", {
            monitors: monitors,
            lockRefresh: lockRefresh,
            lockLayout: lockLayout,
            persist: !!host.tool
        }, function(ok, data) {
            if (ok && data && data.needsConfirm) {
                revertActive = true
                pendingRevertId = data.pendingId || ""
                revertSecondsLeft = Number(data.secondsLeft || 15)
            }
        })
    }

    function confirmKeep() {
        postJson("/displays/confirm", { pendingId: pendingRevertId }, function(ok) {
            if (ok) {
                revertActive = false
                pendingRevertId = ""
                revertSecondsLeft = 0
                dirtyLive = false
            }
        })
    }

    function revertNow() {
        postJson("/displays/revert", { pendingId: pendingRevertId }, function() {
            revertActive = false
            pendingRevertId = ""
            revertSecondsLeft = 0
            dirtyLive = false
            fetchState()
        })
    }

    Timer {
        id: revertCountdown
        interval: 1000
        repeat: true
        running: page.revertActive && page.revertSecondsLeft > 0
        onTriggered: {
            if (page.revertSecondsLeft > 1) {
                page.revertSecondsLeft -= 1
            } else {
                page.revertSecondsLeft = 0
                page.revertActive = false
                page.pendingRevertId = ""
                page.statusLine = "Reverted to previous display settings."
                page.fetchState()
            }
        }
    }

    Component.onCompleted: fetchState()

    Column {
        id: headerCol
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: 28
        anchors.leftMargin: 36
        anchors.rightMargin: 36
        spacing: 6

        Row {
            width: parent.width
            spacing: 12

            Text {
                text: "Displays"
                color: host.ink
                font.family: host.titleFont
                font.pixelSize: 28
                font.weight: Font.DemiBold
            }

            Item { width: 1; height: 1 }

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 84
                height: 28
                radius: 7
                color: refreshArea.containsMouse ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(1, 1, 1, 0.08)
                border.color: host.line
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: page.loading ? "Checking..." : "Refresh"
                    color: host.ink
                    font.family: host.bodyFont
                    font.pixelSize: 12
                }

                MouseArea {
                    id: refreshArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    enabled: !page.loading && !page.busy
                    onClicked: page.fetchState()
                }
            }
        }

        Text {
            width: parent.width
            wrapMode: Text.WordWrap
            text: "Check your monitors, refresh rates, and left-to-right order. Locked settings are restored automatically after sleep or screen wake."
            color: host.muted
            font.family: host.bodyFont
            font.pixelSize: 13
        }
    }

    // 15-second auto-revert confirmation banner
    Rectangle {
        id: revertBanner
        visible: page.revertActive
        anchors.top: headerCol.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: 12
        anchors.leftMargin: 36
        anchors.rightMargin: 36
        height: visible ? 58 : 0
        radius: 10
        color: Qt.rgba(122 / 255, 162 / 255, 255 / 255, 0.16)
        border.color: host.brass
        border.width: 1

        Row {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            spacing: 12

            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - 230
                wrapMode: Text.WordWrap
                text: "Keep these display settings? Reverting in " + page.revertSecondsLeft + "s..."
                color: host.ink
                font.family: host.bodyFont
                font.pixelSize: 14
                font.bold: true
            }

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 112
                height: 34
                radius: 8
                color: host.button

                Text {
                    anchors.centerIn: parent
                    text: "Keep settings"
                    color: host.buttonInk
                    font.family: host.bodyFont
                    font.pixelSize: 13
                    font.bold: true
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    enabled: !page.busy
                    onClicked: page.confirmKeep()
                }
            }

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 96
                height: 34
                radius: 8
                color: Qt.rgba(1, 1, 1, 0.08)
                border.color: host.line
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: "Revert now"
                    color: host.ink
                    font.family: host.bodyFont
                    font.pixelSize: 13
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    enabled: !page.busy
                    onClicked: page.revertNow()
                }
            }
        }
    }

    // Main scrollable body
    Flickable {
        id: bodyFlick
        anchors.top: revertBanner.visible ? revertBanner.bottom : headerCol.bottom
        anchors.bottom: footer.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: 14
        anchors.bottomMargin: 12
        anchors.leftMargin: 36
        anchors.rightMargin: 44
        clip: true
        contentWidth: width
        contentHeight: bodyCol.height + 16
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        interactive: contentHeight > height

        WasdWheel { flickable: bodyFlick }

        Column {
            id: bodyCol
            width: bodyFlick.width
            spacing: 14

            // Basic graphics notice (nomodeset / simpledrm / llvmpipe)
            Rectangle {
                visible: page.basicGraphics
                width: parent.width
                height: visible ? basicText.implicitHeight + 22 : 0
                radius: 10
                color: Qt.rgba(255 / 255, 196 / 255, 92 / 255, 0.14)
                border.color: Qt.rgba(255 / 255, 196 / 255, 92 / 255, 0.5)
                border.width: 1

                Text {
                    id: basicText
                    anchors.fill: parent
                    anchors.margins: 11
                    wrapMode: Text.WordWrap
                    text: "Basic graphics mode detected (nomodeset or software rendering). Display locks are turned off by default so a 60 Hz fallback mode is not locked."
                    color: host.ink
                    font.family: host.bodyFont
                    font.pixelSize: 13
                }
            }

            // Visual left-to-right arrangement strip
            Rectangle {
                width: parent.width
                height: page.monitors.length > 0 ? 114 : 74
                radius: 12
                color: host.card
                border.color: host.line
                border.width: 1

                Text {
                    visible: page.monitors.length === 0
                    anchors.centerIn: parent
                    text: page.loading ? "Detecting displays..." : "No connected monitors reported by KDE Plasma."
                    color: host.muted
                    font.family: host.bodyFont
                    font.pixelSize: 14
                }

                Column {
                    visible: page.monitors.length > 0
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 8

                    Text {
                        text: page.monitors.length > 1 ? "Left-to-right layout" : "Connected display"
                        color: host.muted
                        font.family: host.bodyFont
                        font.pixelSize: 12
                    }

                    Row {
                        width: parent.width
                        height: 64
                        spacing: 10

                        Repeater {
                            model: page.monitors
                            delegate: Rectangle {
                                readonly property var mon: modelData
                                width: Math.max(120, (parent.width - Math.max(0, page.monitors.length - 1) * 10) / Math.max(1, page.monitors.length))
                                height: 64
                                radius: 8
                                color: mon.primary ? Qt.rgba(122 / 255, 162 / 255, 255 / 255, 0.2) : Qt.rgba(1, 1, 1, 0.05)
                                border.color: mon.primary ? host.brass : host.line
                                border.width: mon.primary ? 2 : 1

                                Column {
                                    anchors.centerIn: parent
                                    width: parent.width - 16
                                    spacing: 2

                                    Text {
                                        width: parent.width
                                        horizontalAlignment: Text.AlignHCenter
                                        elide: Text.ElideRight
                                        text: (index + 1) + ". " + (mon.label || mon.connector)
                                        color: host.ink
                                        font.family: host.bodyFont
                                        font.pixelSize: 13
                                        font.bold: true
                                    }

                                    Text {
                                        width: parent.width
                                        horizontalAlignment: Text.AlignHCenter
                                        elide: Text.ElideRight
                                        text: mon.width + "×" + mon.height + " · " + page.formatHz(mon.refresh_hz) + (mon.primary ? " · Primary" : "")
                                        color: host.muted
                                        font.family: host.bodyFont
                                        font.pixelSize: 11
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Per-monitor controls
            Repeater {
                model: page.monitors
                delegate: Rectangle {
                    id: monCard
                    readonly property var mon: modelData
                    readonly property int monIdx: index
                    readonly property bool dropdownOpen: page.openRateIndex === monIdx
                    width: bodyCol.width
                    height: 68 + (dropdownOpen ? Math.min(180, (mon.available_rates ? mon.available_rates.length : 1) * 32 + 12) : 0)
                    radius: 12
                    color: host.card
                    border.color: mon.primary ? Qt.rgba(122 / 255, 162 / 255, 255 / 255, 0.45) : host.line
                    border.width: 1
                    z: dropdownOpen ? 10 : 1

                    Row {
                        id: topRow
                        anchors.top: parent.top
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        height: 68
                        spacing: 10

                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.max(150, parent.width - 375)
                            spacing: 3

                            Text {
                                width: parent.width
                                elide: Text.ElideRight
                                text: mon.label || mon.connector
                                color: host.ink
                                font.family: host.bodyFont
                                font.pixelSize: 15
                                font.bold: true
                            }

                            Text {
                                width: parent.width
                                elide: Text.ElideRight
                                text: mon.connector + " · " + mon.width + "×" + mon.height + " · pos (" + mon.x + ", " + mon.y + ")"
                                color: host.muted
                                font.family: host.bodyFont
                                font.pixelSize: 12
                            }
                        }

                        // Move left / right buttons when multi-monitor
                        Row {
                            visible: page.monitors.length > 1
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6

                            Rectangle {
                                width: 30
                                height: 30
                                radius: 7
                                color: monIdx > 0 ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.03)
                                border.color: host.line
                                border.width: 1

                                Text {
                                    anchors.centerIn: parent
                                    text: "←"
                                    color: monIdx > 0 ? host.ink : Qt.rgba(1, 1, 1, 0.25)
                                    font.pixelSize: 14
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    enabled: monIdx > 0 && !page.busy && !page.revertActive
                                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                    onClicked: page.moveMonitor(monIdx, -1)
                                }
                            }

                            Rectangle {
                                width: 30
                                height: 30
                                radius: 7
                                color: monIdx < page.monitors.length - 1 ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.03)
                                border.color: host.line
                                border.width: 1

                                Text {
                                    anchors.centerIn: parent
                                    text: "→"
                                    color: monIdx < page.monitors.length - 1 ? host.ink : Qt.rgba(1, 1, 1, 0.25)
                                    font.pixelSize: 14
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    enabled: monIdx < page.monitors.length - 1 && !page.busy && !page.revertActive
                                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                    onClicked: page.moveMonitor(monIdx, 1)
                                }
                            }
                        }

                        // Primary button / badge
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 96
                            height: 32
                            radius: 8
                            color: mon.primary ? Qt.rgba(122 / 255, 162 / 255, 255 / 255, 0.22) : Qt.rgba(1, 1, 1, 0.06)
                            border.color: mon.primary ? host.brass : host.line
                            border.width: 1

                            Text {
                                anchors.centerIn: parent
                                text: mon.primary ? "Primary" : "Set primary"
                                color: mon.primary ? host.ink : host.muted
                                font.family: host.bodyFont
                                font.pixelSize: 12
                                font.bold: mon.primary
                            }

                            MouseArea {
                                anchors.fill: parent
                                enabled: !mon.primary && !page.busy && !page.revertActive
                                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                onClicked: page.setPrimary(monIdx)
                            }
                        }

                        // Refresh rate dropdown button
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 118
                            height: 32
                            radius: 8
                            color: Qt.rgba(1, 1, 1, 0.08)
                            border.color: dropdownOpen ? host.brass : host.line
                            border.width: 1

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.leftMargin: 10
                                text: page.formatHz(mon.refresh_hz)
                                color: host.ink
                                font.family: host.bodyFont
                                font.pixelSize: 13
                                font.bold: true
                            }

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.right: parent.right
                                anchors.rightMargin: 10
                                text: dropdownOpen ? "▴" : "▾"
                                color: host.muted
                                font.pixelSize: 12
                            }

                            MouseArea {
                                anchors.fill: parent
                                enabled: !page.busy && !page.revertActive
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.openRateIndex = dropdownOpen ? -1 : monIdx
                            }
                        }
                    }

                    // Dropdown list of ONLY real available refresh rates for this monitor
                    Flickable {
                        visible: dropdownOpen
                        anchors.top: topRow.bottom
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.bottomMargin: 8
                        clip: true
                        contentWidth: width
                        contentHeight: rateListCol.height

                        Column {
                            id: rateListCol
                            width: parent.width
                            spacing: 4

                            Repeater {
                                model: mon.available_rates || []
                                delegate: Rectangle {
                                    width: rateListCol.width
                                    height: 28
                                    radius: 6
                                    readonly property bool selected: Math.abs(Number(modelData.refresh_hz) - Number(mon.refresh_hz)) <= 0.2
                                    color: selected ? Qt.rgba(122 / 255, 162 / 255, 255 / 255, 0.25) : (rateArea.containsMouse ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.03))

                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        anchors.left: parent.left
                                        anchors.leftMargin: 10
                                        text: modelData.label + (selected ? " (current)" : "")
                                        color: host.ink
                                        font.family: host.bodyFont
                                        font.pixelSize: 12
                                        font.bold: selected
                                    }

                                    MouseArea {
                                        id: rateArea
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: page.setRefreshRate(monIdx, modelData)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Two independent checkboxes: Lock refresh rates, Lock layout
            Rectangle {
                width: parent.width
                height: 112
                radius: 12
                color: host.card
                border.color: host.line
                border.width: 1

                Column {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 12

                    Row {
                        width: parent.width
                        spacing: 12

                        Rectangle {
                            width: 20
                            height: 20
                            radius: 5
                            anchors.verticalCenter: parent.verticalCenter
                            color: page.lockRefresh ? host.brass : "transparent"
                            border.color: page.lockRefresh ? host.brass : host.muted
                            border.width: 1.5

                            Text {
                                visible: page.lockRefresh
                                anchors.centerIn: parent
                                text: "✓"
                                color: "#101114"
                                font.pixelSize: 13
                                font.bold: true
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    page.lockRefresh = !page.lockRefresh
                                    page.syncHost()
                                }
                            }
                        }

                        Column {
                            width: parent.width - 36
                            spacing: 1

                            Text {
                                text: "Lock refresh rates"
                                color: host.ink
                                font.family: host.bodyFont
                                font.pixelSize: 14
                                font.bold: true
                            }

                            Text {
                                text: "Restore these refresh rates if sleep or wake resets them to 60 Hz."
                                color: host.muted
                                font.family: host.bodyFont
                                font.pixelSize: 12
                            }

                            // A TapHandler, not a MouseArea: anchors.fill on a direct
                            // child makes the Column stop laying out, which hid this label.
                            TapHandler {
                                cursorShape: Qt.PointingHandCursor
                                onTapped: {
                                    page.lockRefresh = !page.lockRefresh
                                    page.syncHost()
                                }
                            }
                        }
                    }

                    Row {
                        width: parent.width
                        spacing: 12

                        Rectangle {
                            width: 20
                            height: 20
                            radius: 5
                            anchors.verticalCenter: parent.verticalCenter
                            color: page.lockLayout ? host.brass : "transparent"
                            border.color: page.lockLayout ? host.brass : host.muted
                            border.width: 1.5

                            Text {
                                visible: page.lockLayout
                                anchors.centerIn: parent
                                text: "✓"
                                color: "#101114"
                                font.pixelSize: 13
                                font.bold: true
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    page.lockLayout = !page.lockLayout
                                    page.syncHost()
                                }
                            }
                        }

                        Column {
                            width: parent.width - 36
                            spacing: 1

                            Text {
                                text: "Lock layout"
                                color: host.ink
                                font.family: host.bodyFont
                                font.pixelSize: 14
                                font.bold: true
                            }

                            Text {
                                text: "Restore monitor order and primary display after wake. Steps aside if you swap monitors or plug in a TV."
                                color: host.muted
                                font.family: host.bodyFont
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                width: parent.width
                            }

                            // A TapHandler, not a MouseArea: anchors.fill on a direct
                            // child makes the Column stop laying out, which hid this label.
                            TapHandler {
                                cursorShape: Qt.PointingHandCursor
                                onTapped: {
                                    page.lockLayout = !page.lockLayout
                                    page.syncHost()
                                }
                            }
                        }
                    }
                }
            }

            // Live Apply button (when live changes exist in installer or settings)
            Row {
                visible: page.monitors.length > 0 && !page.revertActive && (page.dirtyLive || !host.tool)
                spacing: 12

                Rectangle {
                    visible: page.dirtyLive
                    width: 148
                    height: 36
                    radius: 9
                    color: host.button

                    Text {
                        anchors.centerIn: parent
                        text: page.busy ? "Applying..." : "Apply changes"
                        color: host.buttonInk
                        font.family: host.bodyFont
                        font.pixelSize: 13
                        font.bold: true
                    }

                    MouseArea {
                        anchors.fill: parent
                        enabled: !page.busy
                        cursorShape: Qt.PointingHandCursor
                        onClicked: page.applyChanges()
                    }
                }

                Text {
                    visible: page.dirtyLive
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Applies live with a 15-second auto-revert safety timer."
                    color: host.muted
                    font.family: host.bodyFont
                    font.pixelSize: 12
                }
            }
        }
    }

    WasdScrollBar {
        flickable: bodyFlick
        thumbColor: host.brass
        anchors.top: bodyFlick.top
        anchors.bottom: bodyFlick.bottom
        anchors.right: parent.right
        anchors.rightMargin: 16
    }

    PageFooter {
        id: footer
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 36
        anchors.rightMargin: 36
        anchors.bottomMargin: 16
        host: page.host
        showBack: !host.tool
        nextText: host.tool ? (page.dirtyLive ? "Apply" : "Save") : "Next"
        nextEnabled: !page.busy && !page.revertActive
        note: page.errorLine || page.statusLine
        onBack: host.page = 3
        onGo: {
            if (host.tool) {
                page.applyChanges()
            } else {
                page.syncHost()
                host.page = 5
            }
        }
    }
}
