// SPDX-License-Identifier: GPL-3.0-only
/*
 * Copyright (C) 2022-present, PenUniverse.
 * This file is part of the PenMods open source project.
 */

#include "tweaker/TouchCalibration.h"

#include "common/Event.h"
#include "common/Utils.h"

#include <QDir>
#include <QFile>
#include <QQmlContext>
#include <QSaveFile>
#include <fcntl.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <unistd.h>

namespace mod {
namespace {

constexpr auto RULE_DIR  = "/etc/udev/rules.d";
constexpr auto RULE_PATH = "/etc/udev/rules.d/99-penmods-touch-calibration.rules";
constexpr int  YDP03X_HORIZONTAL_OFFSET_PIXELS = 8;

bool supportedController(const QByteArray& name) {
#if PL_BUILD_YDP03X
    return name == "SITRONIX";
#else
    return name == "hyn_ts" || name == "ft3427_ts";
#endif
}

} // namespace

TouchCalibration::TouchCalibration() : Logger("TouchCalibration") {
    connect(&Event::getInstance(), &Event::beforeUiInitialization, [this](QQuickView&, QQmlContext* context) {
        refresh();
        context->setContextProperty("touchCalibration", this);
    });
}

bool TouchCalibration::enabled() const { return QFile::exists(RULE_PATH); }

void TouchCalibration::refresh() {
    mRule.clear();
    for (const auto& file : QDir("/dev/input").entryInfoList({"event*"}, QDir::System | QDir::Files)) {
        const auto path = file.absoluteFilePath().toLocal8Bit();
        const int  fd   = ::open(path.constData(), O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;

        char name[256] = {};
        unsigned long properties = 0;
        input_absinfo x{}, y{};
        const bool readable = ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) > 0;
        const bool direct = ioctl(fd, EVIOCGPROP(sizeof(properties)), &properties) >= 0
                         && (properties & (1UL << INPUT_PROP_DIRECT));
        const bool hasTouchAxes = ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &x) == 0
                               && ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &y) == 0;
        ::close(fd);

        if (!readable || !direct || !hasTouchAxes || x.maximum <= x.minimum || y.maximum <= y.minimum)
            continue;

        const QByteArray device(name);
        if (!supportedController(device) || device.contains('"') || device.contains('\\')
            || device.contains('\n'))
            continue;

#if PL_BUILD_YDP03X
        // Weston rotates the 480x800 SITRONIX axes onto its 800x480 output.
        // Output X is derived from the controller's Y axis, so horizontal
        // calibration belongs in the final (Y-offset) matrix term.
        const double offsetValue = -static_cast<double>(YDP03X_HORIZONTAL_OFFSET_PIXELS)
                                 / (y.maximum - y.minimum + 1);
        const QByteArray offset = QByteArray::number(offsetValue, 'g', 10);
        mRule = "ATTRS{name}==\"" + device
              + "\", ENV{LIBINPUT_CALIBRATION_MATRIX}=\"1 0 0 0 1 " + offset + "\"\n";
#else
        // Keep the second-generation edge compensation and target only the
        // controller that was actually found; udev rule patterns are globs.
        const double onePixel = 1.0 / (y.maximum - y.minimum);
        const QByteArray offset = QByteArray::number(onePixel, 'g', 10);
        mRule = "ATTRS{name}==\"" + device
              + "\", ENV{LIBINPUT_CALIBRATION_MATRIX}=\"1 0 0 0 1 " + offset + "\"\n";
#endif
        info("已检测到触摸屏 {}，ABS X={}..{} Y={}..{}", name, x.minimum, x.maximum, y.minimum, y.maximum);
        break;
    }

    const bool changed = mSupported != !mRule.isEmpty();
    mSupported = !mRule.isEmpty();
    if (changed) emit stateChanged();
}

void TouchCalibration::setEnabled(bool value) {
    if (!value && !enabled()) return;
    if (value && enabled()) {
        QFile existing(RULE_PATH);
        if (existing.open(QIODevice::ReadOnly) && existing.readAll() == mRule) return;
    }
    if (value) {
        refresh();
        if (!supported()) {
            showToast("未检测到支持的触摸屏", "#E9900C");
            return;
        }

        // The root filesystem is read-only on a normal boot. Remount it before
        // creating the udev directory, then atomically replace the rule.
        exec("mount -o remount,rw /");
        if (!QDir().mkpath(RULE_DIR)) {
            showToast("无法创建触摸校准规则目录", "#E9900C");
            return;
        }
        QSaveFile file(RULE_PATH);
        if (!file.open(QIODevice::WriteOnly) || file.write(mRule) != mRule.size() || !file.commit()) {
            file.cancelWriting();
            showToast("无法保存触摸校准设置", "#E9900C");
            return;
        }
    } else if (!QFile::remove(RULE_PATH)) {
        showToast("无法关闭触摸校准", "#E9900C");
        return;
    }

    emit stateChanged();
    exec("sync; (sleep 1; reboot) >/dev/null 2>&1 &");
}

} // namespace mod
