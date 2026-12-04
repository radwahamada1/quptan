// Quptan's screen-space effects, drawn by the GPU (Qt Quick particles + items).
// Two copies run: layer "back" (behind her) and layer "front" (in front of her).
// Python sets the properties below; nothing here is attached to her body.
import QtQuick
import QtQuick.Particles

Item {
    id: root
    property string fxLayer: "front"
    property string assets: ""
    property real u: 5
    property real floorY: height - 40
    property bool isBack: fxLayer === "back"
    property bool isFront: fxLayer === "front"

    // levels 0..1 (Python fades them in and out)
    property real rainLevel: 0
    property bool rainHeavy: false
    property real cloudsLevel: 0
    property real tintLevel: 0
    property color tintColor: "#4a6eb4"
    property real tintAlpha: 0.1
    property real glowLevel: 0
    property color glowColor: "#ff96c8"
    property real raysLevel: 0
    property real raysX: width / 2
    property real confettiLevel: 0
    property real heartsLevel: 0
    property real sparkLevel: 0
    property real sparkX: width / 2
    property real sparkY: height / 2
    property real sparkR: 200
    property real motesLevel: 0
    property real motesX: width / 2
    property real motesR: 400
    property color motesColor: "#ffd9a0"
    property real zzzLevel: 0
    property real zzzX: 0
    property real zzzY: 0
    property real notesLevel: 0
    property real notesX: 0
    property real notesY: 0
    property real smokeLevel: 0
    property real smokeX: width / 2
    property real smokeR: 300
    property real discoLevel: 0
    property real discoX: width / 2
    property real discoT: 0          // seconds since the ball started dropping

    function img(n) { return assets + "/" + n + ".png" }

    // ------------------------------------------------------------------ back layer
    Rectangle { visible: isBack && tintLevel > 0.01; anchors.fill: parent; color: tintColor; opacity: tintAlpha * tintLevel }
    Image {
        visible: isBack && glowLevel > 0.01; anchors.centerIn: parent; width: parent.width * 1.1; height: parent.height * 1.3
        source: img("glow"); opacity: 0.9 * glowLevel; smooth: true
    }
    Repeater {
        model: isBack ? 6 : 0
        Image {
            source: img("ray"); x: root.raysX - width / 2; y: 0; width: root.u * 24; height: root.floorY * 1.15
            transformOrigin: Item.Top; opacity: 0.55 * root.raysLevel; visible: root.raysLevel > 0.01
            property real base: -55 + index * 22
            NumberAnimation on rotation { from: base - 8; to: base + 8; duration: 5200 + index * 700; loops: Animation.Infinite; running: root.visible; easing.type: Easing.InOutSine }
        }
    }
    Repeater {
        model: isBack ? 4 : 0
        Image {
            source: img("cloud"); width: root.u * (42 + index * 9); height: width * 0.5
            property real drift: 0
            x: root.width * [0.1, 0.42, 0.7, 0.88][index] - width / 2 + drift; y: root.height * [0.04, 0.02, 0.06, 0.03][index]
            opacity: 0.9 * root.cloudsLevel; visible: root.cloudsLevel > 0.01
            SequentialAnimation on drift {
                loops: Animation.Infinite; running: root.visible
                NumberAnimation { from: -40; to: 40; duration: 7000 + index * 900; easing.type: Easing.InOutSine }
                NumberAnimation { from: 40; to: -40; duration: 7000 + index * 900; easing.type: Easing.InOutSine }
            }
        }
    }
    // disco beams and lasers (back), coming from the ball
    Item {
        visible: isBack && discoLevel > 0.01
        opacity: discoLevel * Math.min(1, discoT / 1.6)
        x: root.discoX; y: Math.min(1, discoT / 1.6) * 170 - 60
        Repeater {
            model: 5
            Image {
                source: img("beam" + index); width: root.u * 30; height: root.floorY * 1.1
                x: -width / 2; transformOrigin: Item.Top
                NumberAnimation on rotation { from: -55 + index * 7; to: 55 - index * 9; duration: 2600 + index * 530; loops: Animation.Infinite; running: root.visible; easing.type: Easing.InOutSine }
            }
        }
        Repeater {
            model: 4
            Rectangle {
                width: 2; height: root.floorY * 1.2; color: ["#ff3b6b", "#3bff9a", "#3bb6ff", "#ffe23b"][index]; opacity: 0.6
                transformOrigin: Item.Top
                SequentialAnimation on rotation {
                    loops: Animation.Infinite; running: root.visible
                    NumberAnimation { from: -70 + index * 20; to: 60 - index * 15; duration: 1700 + index * 300; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 60 - index * 15; to: -70 + index * 20; duration: 1700 + index * 300; easing.type: Easing.InOutSine }
                }
            }
        }
    }

    ParticleSystem { id: backSys; running: isBack && root.visible; paused: !isBack || !root.visible }
    ImageParticle { system: backSys; groups: ["heart"]; source: img("heart"); color: "#ff6fa5"; colorVariation: 0.12; alpha: 0.85; entryEffect: ImageParticle.Fade }
    ImageParticle { system: backSys; groups: ["pinkdot"]; source: img("dot"); color: "#ffb0d0"; alpha: 0.7; entryEffect: ImageParticle.Fade }
    ImageParticle { system: backSys; groups: ["mote"]; source: img("dot"); color: root.motesColor; alpha: 0.75; entryEffect: ImageParticle.Fade }
    ImageParticle { system: backSys; groups: ["note"]; source: img("note"); alpha: 0.9; entryEffect: ImageParticle.Fade }
    ImageParticle { system: backSys; groups: ["smoke"]; source: img("smoke"); alpha: 0.5; entryEffect: ImageParticle.Fade }
    Emitter {
        system: backSys; group: "heart"; enabled: isBack && heartsLevel > 0.01
        x: 0; y: root.floorY - 10; width: root.width; height: 10
        emitRate: 10 * heartsLevel; lifeSpan: 9000; lifeSpanVariation: 2000
        size: root.u * 4.5; sizeVariation: root.u * 2
        velocity: PointDirection { y: -60; yVariation: 20; xVariation: 12 }
    }
    Emitter {
        system: backSys; group: "pinkdot"; enabled: isBack && heartsLevel > 0.01
        anchors.fill: parent; emitRate: 16 * heartsLevel; lifeSpan: 3000; size: 6; sizeVariation: 3
        velocity: PointDirection { y: -8; xVariation: 6 }
    }
    Emitter {
        system: backSys; group: "mote"; enabled: isBack && motesLevel > 0.01
        x: root.motesX - root.motesR; y: root.floorY - root.motesR * 1.2; width: root.motesR * 2; height: root.motesR * 1.2
        emitRate: 12 * motesLevel; lifeSpan: 6000; size: 5; sizeVariation: 2.5
        velocity: PointDirection { y: -8; xVariation: 6; yVariation: 4 }
    }
    Emitter {
        system: backSys; group: "note"; enabled: isBack && notesLevel > 0.01
        x: root.notesX - 60; y: root.notesY; width: 120; height: 10
        emitRate: 1.3 * notesLevel; lifeSpan: 3000; size: root.u * 5
        velocity: PointDirection { y: -40; xVariation: 10 }
    }
    Emitter {
        system: backSys; group: "smoke"; enabled: isBack && smokeLevel > 0.01
        x: root.smokeX - root.smokeR; y: root.floorY - 80; width: root.smokeR * 2; height: 80
        emitRate: 4 * smokeLevel; lifeSpan: 6000; size: root.u * 9; sizeVariation: root.u * 4; endSize: root.u * 18
        velocity: PointDirection { y: -14; xVariation: 8 }
    }

    // props (teddy, pillow, gift, flowers, balloons): positioned by Python
    ListModel { id: propModel }
    Repeater {
        model: isBack ? propModel : null
        Image {
            source: model.src; x: model.px - width / 2; y: model.py - height; width: model.pw; height: model.ph
            rotation: model.rot; opacity: model.alpha; transformOrigin: Item.Bottom; smooth: true; visible: model.alpha > 0.01
        }
    }
    function setProp(key, src, px, py, pw, ph, rot, alpha) {
        for (var i = 0; i < propModel.count; i++) {
            if (propModel.get(i).key === key) { propModel.set(i, {src: src, px: px, py: py, pw: pw, ph: ph, rot: rot, alpha: alpha}); return }
        }
        propModel.append({key: key, src: src, px: px, py: py, pw: pw, ph: ph, rot: rot, alpha: alpha})
    }
    function removeProp(key) {
        for (var i = 0; i < propModel.count; i++) { if (propModel.get(i).key === key) { propModel.remove(i); return } }
    }

    // ------------------------------------------------------------------ front layer
    ParticleSystem { id: frontSys; running: isFront && root.visible; paused: !isFront || !root.visible }
    ImageParticle { system: frontSys; groups: ["rain"]; source: img("rain"); alpha: 0.75 }
    ImageParticle { system: frontSys; groups: ["confetti", "pop"]; source: img("confetti"); color: "#ff6fa5"; colorVariation: 1.0
                    rotationVariation: 180; rotationVelocityVariation: 360; entryEffect: ImageParticle.None }
    ImageParticle { system: frontSys; groups: ["sparkle"]; source: img("star"); color: "#fff0c8"; alpha: 0.95; entryEffect: ImageParticle.Scale }
    ImageParticle { system: frontSys; groups: ["spark"]; source: img("dot"); color: "#ffcc66"; colorVariation: 0.8; entryEffect: ImageParticle.None }
    ImageParticle { system: frontSys; groups: ["rocket"]; source: img("rain"); color: "#ffe9a8"; alpha: 0.9 }
    ImageParticle { system: frontSys; groups: ["z"]; source: img("z"); alpha: 0.95; entryEffect: ImageParticle.Fade }
    Emitter {
        system: frontSys; group: "rain"; enabled: isFront && rainLevel > 0.01
        x: 0; y: -40; width: root.width + 80; height: 10
        emitRate: (rainHeavy ? 900 : 450) * rainLevel; lifeSpan: (root.floorY + 40) / 0.78; lifeSpanVariation: 120
        size: root.u * 6; velocity: PointDirection { y: 780; yVariation: 60; x: -50 }
    }
    Emitter {
        system: frontSys; group: "confetti"; enabled: isFront && confettiLevel > 0.01
        x: 0; y: -20; width: root.width; height: 10
        emitRate: 60 * confettiLevel; lifeSpan: 9000; size: root.u * 1.5; sizeVariation: root.u * 0.4
        velocity: PointDirection { y: 150; yVariation: 40; xVariation: 40 }
    }
    Emitter {
        id: sparkEmitter; system: frontSys; group: "sparkle"; enabled: isFront && sparkLevel > 0.01
        x: root.sparkX - root.sparkR; y: root.sparkY - root.sparkR; width: root.sparkR * 2; height: root.sparkR * 1.4
        emitRate: 9 * sparkLevel; lifeSpan: 1100; size: root.u * 3; sizeVariation: root.u * 1.5
    }
    Emitter {
        system: frontSys; group: "z"; enabled: isFront && zzzLevel > 0.01
        x: root.zzzX; y: root.zzzY; width: 10; height: 10
        emitRate: 0.9 * zzzLevel; lifeSpan: 3200; size: root.u * 4; endSize: root.u * 7
        velocity: PointDirection { x: 16; y: -28; xVariation: 6 }
    }
    // party poppers and fireworks
    Gravity { system: frontSys; groups: ["pop", "spark"]; magnitude: 380; angle: 90 }
    Emitter { id: popL; system: frontSys; group: "pop"; enabled: false; x: 40; y: root.floorY; lifeSpan: 4500; size: root.u * 1.5
              velocity: AngleDirection { angle: -62; angleVariation: 14; magnitude: 760; magnitudeVariation: 220 } }
    Emitter { id: popR; system: frontSys; group: "pop"; enabled: false; x: root.width - 40; y: root.floorY; lifeSpan: 4500; size: root.u * 1.5
              velocity: AngleDirection { angle: -118; angleVariation: 14; magnitude: 760; magnitudeVariation: 220 } }
    Emitter { id: boom; system: frontSys; group: "spark"; enabled: false; lifeSpan: 1600; lifeSpanVariation: 300; size: root.u * 2.6; sizeVariation: root.u
              velocity: AngleDirection { angle: 0; angleVariation: 180; magnitude: root.u * 70; magnitudeVariation: root.u * 18 } }
    Emitter { id: rocketEm; system: frontSys; group: "rocket"; enabled: false; lifeSpan: 900; size: root.u * 5
              velocity: PointDirection { id: rocketDir; y: -600 } }
    function poppers() { popL.burst(90); popR.burst(90) }
    function rocket(x, y) {
        rocketEm.x = x; rocketEm.y = root.floorY
        rocketDir.y = -(root.floorY - y) / 0.9
        rocketEm.burst(1)
    }
    function burstAt(x, y) { boom.x = x; boom.y = y; boom.burst(110) }

    // disco ball (front): drops from the top edge and spins
    Item {
        visible: isFront && discoLevel > 0.01; opacity: discoLevel
        x: root.discoX; y: -60 + 170 * (1 - Math.pow(1 - Math.min(1, discoT / 1.6), 3))
        Rectangle { x: -1; y: -400; width: 2; height: 400; color: "#cfd3da" }
        Image { source: img("disco"); width: root.u * 9; height: width; x: -width / 2; y: -width / 2; smooth: true
                NumberAnimation on rotation { from: 0; to: 360; duration: 6000; loops: Animation.Infinite; running: root.visible } }
        Image { source: img("star"); width: root.u * 3; height: width; x: root.u * 1.2; y: -root.u * 3.5
                SequentialAnimation on opacity { loops: Animation.Infinite; running: root.visible; NumberAnimation { from: 0.2; to: 1; duration: 300 } NumberAnimation { from: 1; to: 0.2; duration: 400 } } }
    }

    // flash and the heart that flies toward you
    Rectangle { id: flashRect; anchors.fill: parent; color: "white"; opacity: 0; visible: isFront && opacity > 0.01 }
    NumberAnimation { id: flashAnim; target: flashRect; property: "opacity"; from: 0.45; to: 0; duration: 380 }
    function flash() { flashAnim.restart() }
    Image {
        id: flyHeart; source: img("heart_red"); visible: isFront && opacity > 0.01; opacity: 0; width: root.u * 3; height: width
        x: 0; y: 0; transformOrigin: Item.Center
    }
    ParallelAnimation {
        id: flyAnim
        property real sx: 0
        property real sy: 0
        NumberAnimation { target: flyHeart; property: "x"; from: flyAnim.sx; to: root.width / 2 - flyHeart.width / 2; duration: 2000; easing.type: Easing.OutQuad }
        NumberAnimation { target: flyHeart; property: "y"; from: flyAnim.sy; to: root.height / 2 - flyHeart.height / 2; duration: 2000; easing.type: Easing.OutQuad }
        NumberAnimation { target: flyHeart; property: "scale"; from: 1; to: 22; duration: 2200; easing.type: Easing.InQuad }
        SequentialAnimation {
            NumberAnimation { target: flyHeart; property: "opacity"; from: 0; to: 0.95; duration: 150 }
            PauseAnimation { duration: 1550 }
            NumberAnimation { target: flyHeart; property: "opacity"; to: 0; duration: 600 }
        }
    }
    function flyingHeart(x, y) { flyAnim.sx = x; flyAnim.sy = y; flyAnim.restart() }
}
