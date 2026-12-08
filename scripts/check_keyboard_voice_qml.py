#!/usr/bin/env python3
"""Exercise keyboard voice sessions against asynchronous native/custom ASR signals."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from unpack_qrc import extract

root = Path(__file__).resolve().parents[1]
resources = {p: b for p, b, _ in extract(
    (root / "resource/models/YDP03X/qrc_qml.h").read_text()
)}

test = r'''
import QtQuick 2.12
import QtTest 1.2
Item {
    id: harness
    property var keyboardObject: keyboard
    property var speechObject: speech
    property var serviceObject: service
    QtObject {
        id: speech
        property int recognizing: 0
        property string asrResult: ""
    }
    QtObject {
        id: service
        property bool voiceActive: false
        property bool useCustom: false
        signal voiceChanged()
        function cancelVoiceCapture() { voiceActive = false; voiceChanged(); }
    }
    QtObject {
        id: keyboard
        property int starts: 0
        property int stops: 0
        property bool allowStart: true
        function startVoiceInput(manager) {
            starts++;
            manager.asrResult = "";
            manager.recognizing = 0;
            if (allowStart) {
                if (service.useCustom) {
                    service.voiceActive = true;
                    service.voiceChanged();
                } else {
                    manager.recognizing = 1;
                }
            }
            // Native start returns no success flag even when it cannot start.
            return true;
        }
        function stopVoiceInput(manager) {
            stops++;
            if (!service.voiceActive) manager.recognizing = 2;
            return true;
        }
    }
    VoiceInputController {
        id: voice
        keyboard: harness.keyboardObject
        speech: harness.speechObject
        service: harness.serviceObject
    }
    SignalSpy { id: results; target: voice; signalName: "recognized" }
    SignalSpy { id: errors; target: voice; signalName: "failed" }
    TestCase {
        name: "KeyboardVoice"
        when: windowShown
        function init() {
            voice.cancel();
            speech.recognizing = 0;
            speech.asrResult = "";
            service.voiceActive = false;
            service.useCustom = false;
            keyboard.starts = 0;
            keyboard.stops = 0;
            keyboard.allowStart = true;
            results.clear(); errors.clear();
        }
        function test_partialAndFinalResultsKeepListeningUntilUserStops() {
            voice.toggle();
            speech.asrResult = "测试";
            wait(20);
            verify(voice.active);
            compare(results.count, 0);
            speech.asrResult = "测试完整语音";
            speech.recognizing = 3;
            speech.recognizing = 2;
            tryCompare(results, "count", 1, 2500);
            compare(results.signalArguments[0][0], "测试完整语音");
            verify(voice.active);
            compare(keyboard.starts, 2);
            speech.asrResult = "第二句话";
            voice.toggle();
            tryCompare(results, "count", 2, 2500);
            compare(results.signalArguments[1][0], "第二句话");
            compare(voice.active, false);
        }
        function test_manualStopWaitsForLateResult() {
            voice.toggle();
            speech.asrResult = "原始草稿";
            voice.toggle();
            wait(100);
            verify(voice.active);
            voice.toggle();
            compare(keyboard.starts, 1);
            compare(keyboard.stops, 1);
            speech.asrResult = "最终识别文字";
            tryCompare(results, "count", 1, 2500);
            compare(results.signalArguments[0][0], "最终识别文字");
        }
        function test_finishSignalCanPrecedeFinalText() {
            voice.toggle();
            speech.recognizing = 3;
            speech.asrResult = "同一回调里的最终结果";
            tryCompare(results, "count", 1);
            compare(results.signalArguments[0][0], "同一回调里的最终结果");
        }
        function test_cancelDropsLateResultAndDoesNotStopOtherSession() {
            voice.toggle();
            voice.cancel();
            speech.asrResult = "已取消";
            speech.recognizing = 3;
            wait(30);
            compare(results.count, 0);
            compare(errors.count, 0);
            voice.cancel();
            compare(keyboard.stops, 1);
        }
        function test_silenceRestartsWithoutExtinguishingMicrophone() {
            voice.toggle();
            speech.recognizing = 0;
            tryCompare(keyboard, "starts", 2);
            compare(keyboard.stops, 1);
            verify(voice.active);
            compare(errors.count, 0);
            voice.toggle();
            tryCompare(voice, "active", false, 2500);
        }
        function test_nativeResumeCancelsPendingRestart() {
            voice.toggle();
            speech.recognizing = 0;
            speech.recognizing = 1;
            wait(600);
            compare(keyboard.starts, 1);
            compare(keyboard.stops, 0);
            verify(voice.active);
        }
        function test_failedStartAndNetworkLossShowError() {
            keyboard.allowStart = false;
            voice.toggle();
            compare(errors.count, 1);
            compare(voice.active, false);
            keyboard.allowStart = true;
            voice.toggle();
            speech.recognizing = 5;
            compare(errors.count, 2);
            compare(voice.active, false);
            compare(results.count, 0);
        }
        function test_repeatedTextInSeparateSessionsIsAccepted() {
            for (var i = 0; i < 2; ++i) {
                voice.toggle();
                speech.asrResult = "重复输入";
                voice.toggle();
                tryCompare(results, "count", i + 1, 2500);
            }
            compare(errors.count, 0);
        }
        function test_customAsrWaitsForUploadAndAcceptsResultBeforeIdle() {
            service.useCustom = true;
            voice.toggle();
            voice.toggle();
            wait(1600);
            verify(voice.active);
            compare(results.count, 0);
            speech.asrResult = "自定义服务结果";
            service.voiceActive = false;
            service.voiceChanged();
            tryCompare(results, "count", 1);
            compare(results.signalArguments[0][0], "自定义服务结果");
            compare(voice.active, false);
        }
        function test_customAsrContinuesAfterAutomaticRecordingLimit() {
            service.useCustom = true;
            voice.toggle();
            speech.asrResult = "第一段";
            service.voiceActive = false;
            service.voiceChanged();
            tryCompare(results, "count", 1);
            compare(keyboard.starts, 2);
            verify(voice.active);
            verify(service.voiceActive);
        }
    }
}
'''

with tempfile.TemporaryDirectory(prefix="penmods-voice-") as directory:
    path = Path(directory)
    module = path / "com/youdao/pen"
    module.mkdir(parents=True)
    (module / "qmldir").write_text("module com.youdao.pen\nsingleton YEnum 1.0 YEnum.qml\n")
    (module / "YEnum.qml").write_text(
        "pragma Singleton\nimport QtQuick 2.12\nQtObject { enum States { "
        "AS_ASTip, AS_ASRBegin, AS_ASREnd, AS_QueryBeign, AS_QueryEnd, AS_InternetErr } }\n"
    )
    (path / "VoiceInputController.qml").write_bytes(resources["qml/input/VoiceInputController.qml"])
    (path / "tst_voice.qml").write_text(test)
    subprocess.run([shutil.which("qmltestrunner"), "-import", directory, "-input", directory], check=True,
                   env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software"})
