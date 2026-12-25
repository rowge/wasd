import QtQuick

Item {
    id: page
    required property var host

    Flickable {
        id: scroller
        anchors.fill: parent
        anchors.leftMargin: 40
        anchors.rightMargin: 40
        anchors.topMargin: 32
        anchors.bottomMargin: 96
        contentWidth: width
        contentHeight: column.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        interactive: contentHeight > height

        WasdWheel { flickable: scroller }

        Column {
            id: column
            width: scroller.width
            spacing: 0

            Text {
                objectName: "savedChoicesTitle"
                width: parent.width
                wrapMode: Text.WordWrap
                text: "I found these choices from another install."
                color: host.ink
                font.family: host.titleFont
                font.pixelSize: 28
                font.weight: Font.DemiBold
            }

            Item {
                width: 1
                height: 16
            }

            Repeater {
                model: host.savedLines
                delegate: Text {
                    required property string modelData
                    width: column.width
                    topPadding: 8
                    wrapMode: Text.WordWrap
                    text: modelData
                    color: host.ink
                    font.family: host.bodyFont
                    font.pixelSize: 16
                }
            }
        }
    }

    Item {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 40
        anchors.rightMargin: 40
        anchors.bottomMargin: 20
        height: 44

        Rectangle {
            anchors.left: parent.left
            width: changeLabel.implicitWidth + 28
            height: 44
            radius: 9
            color: "transparent"
            border.width: 1
            border.color: host.line
            antialiasing: true

            Text {
                id: changeLabel
                objectName: "savedChangeLabel"
                anchors.centerIn: parent
                text: "I want to change something"
                color: host.ink
                font.family: host.bodyFont
                font.pixelSize: 16
            }

            MouseArea {
                objectName: "savedChangeButton"
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: host.declineSaved()
            }
        }

        Rectangle {
            anchors.right: parent.right
            width: installLabel.implicitWidth + 36
            height: 44
            radius: 9
            color: host.savedInstallOk ? host.button : Qt.rgba(244 / 255, 242 / 255, 238 / 255, 0.35)
            antialiasing: true

            Text {
                id: installLabel
                objectName: "savedInstallLabel"
                anchors.centerIn: parent
                text: "Use these settings and install right now"
                color: host.buttonInk
                font.family: host.bodyFont
                font.pixelSize: 16
                font.bold: true
            }

            MouseArea {
                objectName: "savedInstallButton"
                anchors.fill: parent
                enabled: host.savedInstallOk
                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: host.installSaved()
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: host.homeWarn
        color: Qt.rgba(0, 0, 0, 0.62)

        MouseArea {
            anchors.fill: parent
        }

        Rectangle {
            z: 1
            anchors.centerIn: parent
            width: Math.min(560, parent.width - 80)
            height: warnColumn.height + 36
            radius: 14
            color: host.card
            border.width: 1
            border.color: host.line
            antialiasing: true

            Column {
                id: warnColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 18
                spacing: 14

                Text {
                    objectName: "homeWarnBody"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "The " + (host.savedChoices ? host.savedChoices.user : "") + " home directory on this disk will be wiped if you do not restore the previous install. Save anything you want from it manually before reinstalling."
                    color: host.ink
                    font.family: host.bodyFont
                    font.pixelSize: 16
                }

                Row {
                    spacing: 22

                    Text {
                        text: "Go back"
                        color: host.muted
                        font.family: host.bodyFont
                        font.pixelSize: 16

                        MouseArea {
                            objectName: "homeBackButton"
                            anchors.fill: parent
                            anchors.margins: -8
                            cursorShape: Qt.PointingHandCursor
                            onClicked: host.dismissHomeWarn()
                        }
                    }

                    Text {
                        text: "Continue"
                        color: host.ink
                        font.family: host.bodyFont
                        font.pixelSize: 16
                        font.bold: true

                        MouseArea {
                            objectName: "homeLeaveButton"
                            anchors.fill: parent
                            anchors.margins: -8
                            cursorShape: Qt.PointingHandCursor
                            onClicked: host.leaveSaved()
                        }
                    }
                }
            }
        }
    }

    WasdScrollBar {
        flickable: scroller
        thumbColor: host.brass
        anchors.top: scroller.top
        anchors.bottom: scroller.bottom
        anchors.right: parent.right
        anchors.rightMargin: 12
    }
}
