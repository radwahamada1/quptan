// Quptan herself, drawn by the GPU. Each body part is an Image whose transform Python sets every
// frame from the bone rig; face patches ride on the head bone. No frame-swapping of whole pictures.
import QtQuick

Item {
    id: root
    property string partsDir: ""
    property string faceDir: ""
    property string assetsDir: ""
}
