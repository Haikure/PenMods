#!/usr/bin/env python3
"""Check volume caps, headset status and chat geometry in committed YDP03X QML."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from unpack_qrc import extract

root = Path(__file__).resolve().parents[1]
bundled = {p: b for p, b, _ in extract(
    (root / "resource/models/YDP03X/qrc_qml.h").read_text()
)}
resources = {p: b.decode() for p, b in bundled.items() if p.endswith(".qml")}

test = r'''
import QtQuick 2.15
import QtTest 1.2
import BaseQml 1.0
Item {
    width: 800; height: 254
    property var fontManager: ({fontFamily: "sans-serif"})
    property var antiEmbs: ({fastMute: false})
    property var blueToothManager: ({link: false, onoff: false, addr: "aa:bb"})
    property var systemBase: ({digHeadset: false})
    property var wifiManager: ({onoff: false, link: false})
    property var bluetoothBattery: ({percentages: {}})
    QtObject {
        id: volumeGuard
        property int currentLimit: 10
        signal settingsChanged()
        signal outputChanged()
    }
    QtObject {
        id: settingManager
        property int spkVolume: 0
        function setSpkVolume(v) { spkVolume = Math.min(v, volumeGuard.currentLimit) }
    }
    YVolmueAdjustor { id: quick; y: 40 }
    YVolumeSlider {
        id: slider; x: 350; y: 40; width: 400
        inputLimit: volumeGuard.currentLimit
    }
    YConnectionIndicators { id: connections }
    ChatBubble {
        id: userBubble
        isUser: true
        isComplete: true
        maxBubbleWidth: 400
        visible: false
    }
    ListModel { id: draftFiles }
    DraftComposerBar {
        id: composer
        width: parent.width - 72
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12
        filesModel: draftFiles
        draftText: "draft"
        visible: false
    }
    TestCase {
        name: "Ydp03xControls"
        when: windowShown
        function init() {
            composer.visible = false;
            draftFiles.clear();
            volumeGuard.currentLimit = 10;
            settingManager.spkVolume = 0;
            quick.rebinding(); slider.value = 0;
            blueToothManager = {link: false, onoff: false, addr: "aa:bb"};
            bluetoothBattery = {percentages: {}};
        }
        function test_quickCapKeepsPaintAtAcceptedVolume() {
            mouseClick(quick, 280, 46);
            compare(settingManager.spkVolume, 10);
            compare(quick.value, 10);
            compare(findChild(quick, "VolumeProgressClip").width, 32);
            mouseClick(quick, 310, 46);
            compare(findChild(quick, "VolumeProgressClip").width, 32);
        }
        function test_lowerLimitAndExternalReadback() {
            volumeGuard.currentLimit = 70;
            settingManager.spkVolume = 60;
            compare(quick.value, 60);
            volumeGuard.currentLimit = 10;
            volumeGuard.settingsChanged();
            compare(settingManager.spkVolume, 10);
            compare(findChild(quick, "VolumeProgressClip").width, 32);
            settingManager.spkVolume = 5;
            compare(quick.value, 5);
            compare(findChild(quick, "VolumeProgressClip").width, 16);
        }
        function test_sliderDragCapsThumbAndProgress() {
            mousePress(slider, 5, 50);
            mouseMove(slider, 390, 50, 50);
            mouseRelease(slider, 390, 50);
            compare(slider.value, 10);
            compare(findChild(slider, "VolumeSliderProgress").width, 40);
            compare(findChild(slider, "VolumeSliderThumb").x, 18);
            slider.incrementTenValue();
            compare(slider.value, 10);
            slider.decrementTenValue();
            compare(slider.value, 0);
        }
        function test_disabledLimitAllowsFullScale() {
            volumeGuard.currentLimit = 100;
            volumeGuard.settingsChanged();
            mouseClick(quick, 320, 46);
            compare(quick.value, 100);
            compare(findChild(quick, "VolumeProgressClip").width, 320);
        }
        function test_headsetBatteryConnectionAndUnknown() {
            var battery = findChild(connections, "BluetoothHeadsetBattery");
            var fill = findChild(connections, "BluetoothHeadsetBatteryFill");
            compare(battery.visible, false);
            blueToothManager = {link: true, onoff: true, addr: "aa:bb"};
            compare(battery.visible, true);
            compare(fill.height, 0);
            bluetoothBattery = {percentages: {"AA:BB": 50}};
            compare(fill.height, 6);
            bluetoothBattery = {percentages: {"AA:BB": 10}};
            compare(String(fill.color).toLowerCase(), String(YColors.red).toLowerCase());
            blueToothManager = {link: false, onoff: true, addr: "aa:bb"};
            compare(battery.visible, false);
        }
        function test_composerContainsInputAndAttachments() {
            composer.visible = true;
            var input = findChild(composer, "DraftComposerInputRow");
            var chips = findChild(composer, "DraftComposerAttachments");
            wait(0);
            verify(input.mapToItem(composer, 0, input.height).y <= composer.height);
            verify(composer.y + composer.height <= composer.parent.height - 12);
            draftFiles.append({name: "preview.txt", locked: false});
            wait(0);
            verify(chips.visible);
            verify(chips.height >= chips.implicitHeight);
            tryVerify(function() { return input.mapToItem(composer, 0, 0).y >= chips.height; });
            verify(input.mapToItem(composer, 0, input.height).y <= composer.height);
            verify(composer.y >= 0);
        }
        function test_userBubbleFitsShortTextAndWrapsAtLimit() {
            var text = findChild(userBubble, "ChatBubbleText");
            userBubble.text = "Hello";
            tryCompare(text, "lineCount", 1);
            verify(userBubble.width < 400);
            verify(text.width >= Math.ceil(text.implicitWidth));
            verify(userBubble.height >= text.contentHeight + userBubble.verticalPadding * 2);
            var shortWidth = userBubble.width;
            userBubble.text = "A longer message that must wrap within half of the screen. ".repeat(8);
            tryCompare(userBubble, "width", 400);
            verify(text.lineCount > 1);
            userBubble.text = "Hello";
            tryCompare(userBubble, "width", shortWidth);
            compare(text.lineCount, 1);
        }
    }
}
'''

with tempfile.TemporaryDirectory(prefix="penmods-controls-") as directory:
    path = Path(directory)
    base = path / "BaseQml"
    base.mkdir()
    types = ("YMouseArea", "YLoader", "YText", "YTextBase", "YColors")
    (base / "qmldir").write_text("module BaseQml\n" + "".join(
        ("singleton " if t == "YColors" else "") + f"{t} 1.0 {t}.qml\n" for t in types
    ) + "YImage 1.0 YImage.qml\n")
    for name in types:
        source = resources[f"qml/common/{name}.qml"]
        source = source.replace('import "../utils/utils.js" as Script\n', '')
        (base / f"{name}.qml").write_text(source)
    # The host image provider is absent; keep icon sizing without fetching images.
    (base / "YImage.qml").write_text('import QtQuick 2.12\nItem { property string imageName; '
                                   'property size sourceSize; width: sourceSize.width; height: sourceSize.height }')
    for name in ("YVolmueAdjustor", "YQuickSettingTouchRegulator", "YVolumeSlider", "YConnectionIndicators"):
        source = resources[f"qml/components/{name}.qml"].replace("import com.youdao.pen 1.0\n", "")
        (path / f"{name}.qml").write_text(source)
    icon = path / "suffix-txt.png"
    icon.write_bytes(bundled["images/format/suffix-txt.png"])
    for name in ("DraftComposerBar", "AttachmentChipsBar"):
        source = resources[f"qml/assistant/components/{name}.qml"].replace("import com.youdao.pen 1.0\n", "")
        source = source.replace("qrc:/images/format/suffix-txt.png", icon.as_uri())
        (path / f"{name}.qml").write_text(source)
    (path / "ChatBubble.qml").write_text(resources["qml/assistant/messages/ChatBubble.qml"]
                                       .replace("import com.youdao.pen 1.0\n", ""))
    (path / "tst_controls.qml").write_text(test)
    subprocess.run([shutil.which("qmltestrunner"), "-import", directory, "-input", directory], check=True,
                   env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software"})
