import QtQuick

// Fast, consistent mouse-wheel and touchpad scrolling for WASD Flickables.
// Uses target: null so Flickable does not double-scroll, and prefers the larger
// of angleDelta-based notch distance (140 px/notch) or touchpad pixelDelta so
// Wayland's small mouse-wheel pixelDelta never slows scrolling down.
WheelHandler {
    required property Flickable flickable
    property real pixelsPerNotch: 140
    property real touchpadScale: 2.5

    target: null
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad

    onWheel: function(event) {
        if (!flickable)
            return
        const maxY = Math.max(0, flickable.contentHeight - flickable.height)
        if (maxY <= 0)
            return
        const anglePx = event.angleDelta.y !== 0 ? (event.angleDelta.y / 120.0) * pixelsPerNotch : 0
        const pixelPx = event.pixelDelta.y !== 0 ? event.pixelDelta.y * touchpadScale : 0
        let pixels = 0
        if (anglePx !== 0 && pixelPx !== 0) {
            pixels = Math.abs(anglePx) >= Math.abs(pixelPx) ? anglePx : pixelPx
        } else if (anglePx !== 0) {
            pixels = anglePx
        } else if (pixelPx !== 0) {
            pixels = pixelPx
        } else {
            return
        }
        flickable.cancelFlick()
        flickable.contentY = Math.max(0, Math.min(maxY, flickable.contentY - pixels))
        event.accepted = true
    }
}
