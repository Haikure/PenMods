# PenMods YDP03X 更新日志

## YDP03X-v2.7.8-b5

适用于 **YDP03X（三代经典系统）/ aarch64 / dev**，主程序版本 `2.7.8`，构建号 `5`。
不适用于二代、P5/X5 或词典笔 OS。

### 原厂系统全新安装

本 Release 补充了 [PenMods-YDP03X-2.7.8-build5-install.zip](https://github.com/Haikure/PenMods/releases/download/YDP03X-v2.7.8-b5/PenMods-YDP03X-2.7.8-build5-install.zip)，包含主库、资源库、升级器、加载入口安装与原厂恢复脚本。已有 PenMods 的设备使用下方更新方式。

**适配范围**：已验证原厂程序的 YDP03X 经典固件，参考版本为 YDP031 CHN STD 2.7.3。安装器检查原厂程序 SHA-256，不匹配或已有安装时停止。电脑需要 ADB，词典笔需已开启 root ADB（`adb shell id` 显示 `uid=0`），安装期间保持供电。

下载后在电脑的下载目录执行：

```sh
adb shell "mkdir -p /userdisk/PenMods/install-2.7.8-build5"
adb push PenMods-YDP03X-2.7.8-build5-install.zip /userdisk/PenMods/install-2.7.8-build5/
adb shell "cd /userdisk/PenMods/install-2.7.8-build5 && unzip -o PenMods-YDP03X-2.7.8-build5-install.zip && sh install.sh"
```

看到「安装完成」后正常关机再开机，等待首次启动验证完成。检查状态：

```sh
adb shell "/userdisk/PenMods/penmods-update status"
```

应看到 `launcher_ready: true`，core 为 `2.7.8` / build `5`，`pending`、`trial` 均为 `null`，`last_error` 为空。首次启动验证失败会回到原厂功能。包内 `README.md` 提供兼容性、校验及原厂入口恢复步骤，也可阅读[首次安装说明](https://github.com/Haikure/PenMods/blob/YDP03X/tools/first_install/README.md)。

### 已安装设备更新

- **更新中心正常**：在「更多设置 → 软件更新」下载主程序，暂存成功后重启应用。
- **旧版 PenMods，或提示「更新启动器尚未安装」**：执行本 Release 的 `bootstrap.zip` 完整更新包一次，步骤见[旧版更新说明](https://github.com/Haikure/PenMods/blob/YDP03X/doc/UPDATE_SYSTEM.md#手动安装迁移包)。
- **播放器与 MathJax**：在更新中心独立安装，不包含在 core、bootstrap 或首次安装包中。自定义 Rime 输入方案另行导入。

更新设置中清空自定义地址可恢复默认源；旧版需要手动填写时使用：

```text
https://github.com/Haikure/PenMods/releases/latest/download/updates-YDP03X.json
```

### 更新内容

- tag 推送后自动构建发布主程序、资源库、升级器、完整更新包和更新目录；Release 正文来自 `CHANGELOG.md`。
- 发布时比较组件版本与构建号，仅构建有变化的播放器、MathJax，未变化的组件保留原下载地址。本次提供播放器 `1.0.6 / build 1`、MathJax `1.0.0 / build 1`。
- 主程序与资源库成对更新，暂存后重启应用生效，启动验证失败时回退。
- 自动检查默认开启，自动下载默认关闭；主程序和升级器统一安装到 `/userdisk/PenMods`。

### 下载选择

| 文件 | 用途 |
| --- | --- |
| `*-install.zip` | 原厂系统首次安装，手动补充的安装包 |
| `*-install.zip.sha256` | 首次安装包的独立 SHA-256 校验值 |
| `*-bootstrap.zip` | 已有 PenMods 的完整更新包，补装升级器与启动保护 |
| `*-core.zip` | 更新中心使用的成对运行库 |
| `*-player-*.zip` / `*-mathjax-*.zip` | 独立扩展组件 |
| `SHA256SUMS` | 原自动发布资产的校验值；补充的安装包使用同名 `.sha256` |
| `*.json` | 程序读取的包描述与更新目录，无需手动放到设备目录 |

首次安装包使用本 Release 已发布的运行库，额外提供 patchelf 0.18.0 官方 ARM64 静态工具及其源码、许可证。安装器在隔离目录验证安装、版本暂存、启动确认、失败回退和原厂入口恢复；未对原厂真机执行首次安装与冷启动验收。
