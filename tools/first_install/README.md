# PenMods YDP03X 2.7.8（build 5）全新安装包

用于尚未安装 PenMods 的 **YDP03X 三代经典系统**。原厂程序必须与本分支验证的固件一致；
安装器通过 SHA-256 检查，不符合时停止。参考固件为 YDP031 CHN STD 2.7.3，其他三代固件
只有原厂程序相同时才接受。不支持二代、P5/X5 或词典笔 OS。

这是手动补充的首次安装包。主库、资源库和升级器直接取自 `YDP03X-v2.7.8-b5` 的发布资产。
播放器和 MathJax 安装后在「更多设置 → 软件更新」中按需下载。自定义 Rime 方案可导入
`/userdisk/Music/Rime`；本包不包含输入法词库。

## 安装

电脑需要 ADB；词典笔开启 ADB、通过认证并连接后，`adb devices` 应显示设备，
`adb shell id` 应显示 `uid=0`。安装期间保持供电，确保 `/userdisk` 和系统分区各有 128 MiB 空间。
如果设备尚未开放 root ADB，需要先完成该固件的 ADB 开启步骤，本包不修改固件解锁机制。

下载 `PenMods-YDP03X-2.7.8-build5-install.zip`，可对照同名 `.zip.sha256` 校验。
在电脑的下载目录执行：

```sh
adb shell "mkdir -p /userdisk/PenMods/install-2.7.8-build5"
adb push PenMods-YDP03X-2.7.8-build5-install.zip /userdisk/PenMods/install-2.7.8-build5/
adb shell "cd /userdisk/PenMods/install-2.7.8-build5 && unzip -o PenMods-YDP03X-2.7.8-build5-install.zip && sh install.sh"
```

看到「安装完成」后，正常关机再开机。首次启动有验证过程，保持供电等待进入主界面，
随后检查：

```sh
adb shell "/userdisk/PenMods/penmods-update status"
```

`launcher_ready` 应为 `true`，`components.core` 为 `2.7.8` / build `5`，
`pending` 和 `trial` 均为 `null`，`last_error` 为空。首次验证失败时退回原厂功能；
此时 core 可能显示 `0.0.0`，不要当作安装成功。

已有 PenMods 的设备使用更新中心或 `bootstrap.zip`，不要执行本包的 `install.sh`。
安装器拒绝覆盖已有运行库和更新仓库。

## 恢复原厂入口

本包保存原厂程序、启动脚本及其校验值在 `/userdisk/PenMods/first-install-backup/`，
并保留 `/oem/YoudaoDictPen/output/YoudaoDictPen.original_bak` 供启动保护使用。
安装报错或需要恢复原厂入口时执行：

```sh
adb shell "cd /userdisk/PenMods/install-2.7.8-build5 && sh restore-stock.sh"
```

脚本验证备份，停用更新仓库并原子恢复原厂程序与启动脚本，然后正常关机再开机。
个人数据、插件和安装文件均保留。备份损坏或启动文件又被其他工具修改时会停止。
这只还原 PenMods 加载入口，不是系统刷机，也不应在系统固件升级后使用旧备份。

## 内容与来源

- `core-package.zip`、`core-descriptor.json`、`penmods-update`、`install-launcher.sh`：
  https://github.com/Haikure/PenMods/releases/tag/YDP03X-v2.7.8-b5
- `patchelf`：NixOS patchelf 0.18.0 官方 ARM64 静态程序；对应源码和许可证随包提供。
  https://github.com/NixOS/patchelf/releases/tag/0.18.0
- `stock-baseline.so`：无功能的回退库，让首次安装失败时恢复原厂界面；源码随包提供。
- `INSTALL-SHA256SUMS`：包内文件校验表，安装前自动检查。

支持的原厂 `YoudaoDictPen` SHA-256：

```text
373cebd9749db5677c71525863eebadd6a7d3b3300d754cda1988d2341a71255
```

维护者手动打包（需要 Zig 和 Python 3，不改 tag 发布工作流）：

```sh
python3 tools/first_install/package.py \
  --bootstrap PenMods-YDP03X-2.7.8-build5-bootstrap.zip \
  --patchelf-archive patchelf-0.18.0-aarch64.tar.gz \
  --patchelf-source patchelf-0.18.0.tar.gz \
  --output PenMods-YDP03X-2.7.8-build5-install.zip
```

原厂文件写入前，安装器先在临时目录构建受管版本仓库、验证目标包并准备启动脚本。
更新仓库以无功能库为初始版本，以发布版为待验证版本，首次启动仍执行正常的健康确认。
`--rootfs-prefix DIR` 仅供隔离目录测试；真实安装不要设置。
