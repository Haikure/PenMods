# PenMods YDP03X 更新日志

## YDP03X-v2.7.8-b5

适用于 **YDP03X（三代经典系统）/ aarch64 / dev**，主程序版本 `2.7.8`，构建号 `5`。不适用于二代、P5/X5 或词典笔 OS。

### 安装与更新方式

| 当前设备状态 | 操作 |
| --- | --- |
| 已安装 PenMods，且升级器已在 `/userdisk/PenMods` | 在「更多设置 → 软件更新」更新主程序，暂存成功后重启应用 |
| 旧版 PenMods、提示「更新启动器尚未安装」，或升级器仍在 `/userdata` | 按下方步骤执行 **bootstrap 迁移包**一次 |
| 原厂系统，从未安装过 PenMods | 本次 Release **尚不提供全新安装包**；bootstrap 需要已有三代 PenMods 底座，不能用于原厂首次安装 |

### 旧版迁移及升级器路径修复

先在电脑安装 ADB、连接已开启 ADB 的词典笔，确认 `adb devices` 能看到设备、`adb shell id` 显示 `uid=0`。下载本 Release 的 [PenMods-YDP03X-2.7.8-build5-bootstrap.zip](https://github.com/Haikure/PenMods/releases/download/YDP03X-v2.7.8-b5/PenMods-YDP03X-2.7.8-build5-bootstrap.zip)，在下载目录运行：

```sh
adb shell "mkdir -p /userdisk/PenMods/install-2.7.8-build5"
adb push PenMods-YDP03X-2.7.8-build5-bootstrap.zip /userdisk/PenMods/install-2.7.8-build5/
adb shell "cd /userdisk/PenMods/install-2.7.8-build5 && unzip -o PenMods-YDP03X-2.7.8-build5-bootstrap.zip && sh _do_update.sh && test -f INSTALL_SUCCESSFULLY"
```

**最后一条命令成功后**，在更新页面重启应用；旧版没有此按钮时正常关机再开机。安装脚本会保存当前版本、暂存新版本，并将启动入口指向 `/userdisk/PenMods/penmods-update`。不要直接覆盖正在运行的 `.so`。

设备重新进入主界面后，检查：

```sh
adb shell "/userdisk/PenMods/penmods-update status"
```

应看到 `launcher_ready: true`、core 版本 `2.7.8` / build `5`，且 `pending`、`trial` 均为 `null`、`last_error` 为空。若原升级器在 `/userdata`，确认这些条件后再删除旧文件，具体命令见[迁移验收与清理](https://github.com/Haikure/PenMods/blob/YDP03X/doc/UPDATE_SYSTEM.md#手动安装迁移包)。配置和已有扩展继续保留。

更新设置中有自定义地址的，确认它指向三代更新清单；新版可清空地址恢复默认源。尚未内置默认源的旧版可填写：

```text
https://github.com/Haikure/PenMods/releases/latest/download/updates-YDP03X.json
```

### 原厂首次安装

这次自动发布补齐了已有 PenMods 设备的更新流程，**还没有补齐从原厂系统安装 PenMods 的底座**。`core.zip` 和 `bootstrap.zip` 都不能承担这一步，也不能先安装 Lyrecoul/PenMods 的二代包。

需要独立的三代首次安装方案，完成机型与固件检查、原厂程序备份、加载入口配置和成对运行库安装，再接入本更新系统。目前没有已核验的公开底座下载可推荐；请勿将历史归档的 Installer 当作本分支的安装器。首次安装支持情况见[安装说明](https://github.com/Haikure/PenMods/blob/YDP03X/doc/UPDATE_SYSTEM.md#原厂系统首次安装)。

### 在线更新

- 新增 tag 自动发布：主程序与完整更新包由 GitHub Actions 构建并上传，更新目录随 Release 发布。
- 默认使用本仓库的 YDP03X 更新源，更新设置中可填写自定义清单；清空地址恢复默认源。
- 更新目录保留主程序历史版本和播放器、MathJax 的独立发布记录。自动检查默认开启，自动下载默认关闭。
- 发布时比较各组件版本和构建号，仅构建有更新的播放器、MathJax；未变化的组件继续使用已有下载地址。首次发布提供播放器 `1.0.6 / build 1` 和 MathJax `1.0.0 / build 1`。
- 主程序与资源库成对更新，暂存后重启应用生效，启动验证失败时自动回退。

### 升级器与文档

- 独立升级器统一安装到 `/userdisk/PenMods/penmods-update`，避免随 `/userdata` 恢复而丢失。
- 完整更新包支持修正旧升级器启动入口；系统恢复后若原厂程序的 PenMods 加载入口也被还原，还需修复底座。
- 更新三代安装、构建、发布及设备验证说明，统一 YDP03X 路径和机型要求。

### 下载选择

- **core.zip**：供已安装新版升级器的设备更新主程序，包含匹配的主库与资源库。
- **bootstrap.zip**：完整更新包（迁移包），额外包含升级器和启动入口安装脚本，适合旧版迁移或修复更新入口；需要已有 PenMods 底座，不是原厂全新安装包。
- **player / mathjax ZIP**：播放器和公式渲染服务的独立组件包，不包含在上述两个包内；可在更新中心按需安装。
- **SHA256SUMS**：本次所有发布资产的 SHA-256 校验值；**JSON** 是程序读取的包描述与更新目录，无需手动放到设备目录。

安装与更新步骤见[更新系统说明](https://github.com/Haikure/PenMods/blob/YDP03X/doc/UPDATE_SYSTEM.md)。
