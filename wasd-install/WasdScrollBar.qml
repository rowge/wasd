import QtQuick

// Shared thicker vertical scrollbar (12 px) for all WASD scrollable views.
Item {
    id: bar
    required property Flickable flickable
    property color thumbColor: "#7aa2ff"
    property color thumbHoverColor: "#9ab9ff"
    property color trackColor: Qt.rgba(1, 1, 1, 0.10)
    property string thumbObjectName: ""

    readonly property bool scrollable: flickable !== null && flickable.contentHeight > flickable.height + 1
    visible: scrollable
    width: 12

    Rectangle {
        id: track
        anchors.fill: parent
        radius: width / 2
        color: bar.trackColor

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: function(mouse) {
                if (!bar.scrollable)
                    return
                const span = Math.max(1, bar.height - thumb.height)
                const maxY = Math.max(1, bar.flickable.contentHeight - bar.flickable.height)
                const targetY = Math.max(0, Math.min(span, mouse.y - thumb.height / 2))
                bar.flickable.cancelFlick()
                bar.flickable.contentY = (targetY / span) * maxY
            }
        }
    }

    Rectangle {
        id: thumb
        objectName: bar.thumbObjectName
        width: bar.width
        radius: width / 2
        color: (thumbMouse.containsMouse || thumbMouse.drag.active) ? bar.thumbHoverColor : bar.thumbColor
        height: bar.scrollable
            ? Math.min(bar.height, Math.max(40, bar.flickable.visibleArea.heightRatio * bar.height))
            : bar.height

        Binding on y {
            when: !thumbMouse.drag.active
            value: {
                if (!bar.scrollable)
                    return 0
                const span = bar.height - thumb.height
                const maxY = bar.flickable.contentHeight - bar.flickable.height
                if (span <= 0 || maxY <= 0)
                    return 0
                return Math.max(0, Math.min(span, (bar.flickable.contentY / maxY) * span))
            }
        }

        MouseArea {
            id: thumbMouse
            anchors.fill: parent
            hoverEnabled: true
            drag.target: parent
            drag.axis: Drag.YAxis
            drag.minimumY: 0
            drag.maximumY: Math.max(0, bar.height - thumb.height)
            cursorShape: Qt.PointingHandCursor
            onPositionChanged: {
                if (!drag.active || !bar.scrollable)
                    return
                const span = bar.height - thumb.height
                const maxY = bar.flickable.contentHeight - bar.flickable.height
                if (span <= 0 || maxY <= 0)
                    return
                bar.flickable.cancelFlick()
                bar.flickable.contentY = Math.max(0, Math.min(maxY, (thumb.y / span) * maxY))
            }
        }
    }
}
