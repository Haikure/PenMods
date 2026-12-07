// SPDX-License-Identifier: GPL-3.0-only
/*
 * Copyright (C) 2022-present, PenUniverse.
 * This file is part of the PenMods open source project.
 */

#pragma once

#include "common/service/Logger.h"

#include <QByteArray>

namespace mod {

/**
 * @brief 触摸校准开关
 *
 * 按当前机型检测触摸控制器，并往 /etc/udev/rules.d 写入对应的
 * LIBINPUT_CALIBRATION_MATRIX 规则。
 *
 * udevd 只在开机时解析规则、libinput 只在设备打开时读取该属性，因此切换后需要重启整机。
 * 写入失败时会弹出提示并让开关回到磁盘上的真实状态。
 */
class TouchCalibration : public QObject, public Singleton<TouchCalibration>, private Logger {
    Q_OBJECT

    Q_PROPERTY(bool enabled READ enabled WRITE setEnabled NOTIFY stateChanged)
    Q_PROPERTY(bool supported READ supported NOTIFY stateChanged)

public:
    /// 校准规则是否存在
    [[nodiscard]] bool enabled() const;
    [[nodiscard]] bool supported() const { return mSupported; }

    void setEnabled(bool value);
    Q_INVOKABLE void refresh();

signals:

    void stateChanged();

private:
    friend Singleton<TouchCalibration>;
    explicit TouchCalibration();

    bool mSupported = false;
    QByteArray mRule;
};

} // namespace mod
