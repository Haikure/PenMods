# PenMods · YDP03X

PenMods 是面向网易有道词典笔经典系统的运行时扩展，为设备提供 AI 助手、文件与媒体管理、查词增强和系统设置等功能。

本分支基于 `main`，面向 **YDP03X（三代）** 适配，使用原厂 **800×254** 界面和三代宿主接口。通用功能随主分支跟进；三代差异与验证记录见[主分支同步记录](doc/YDP03X_MAIN_SYNC.md)。安装包、资源库和更新清单均须匹配 YDP03X。

## 主要功能

- **AI 助手与翻译**：支持兼容 OpenAI 格式的 API、多模型配置、图片输入、工具调用和数学公式渲染。翻译结果可带上原文和译文向 AI 追问。
- **文件与媒体**：文件管理、文本阅读、图片查看、音乐与视频播放，以及歌词和字幕支持。
- **学习工具**：查词与单词本增强、自定义词典、循环朗读和录音。
- **输入与界面**：Rime 输入法、键盘布局切换和自定义壁纸。
- **系统设置**：熄屏与休眠控制、电池信息、蓝牙耳机电量和安全锁。
- **插件扩展**：支持 QML 与原生插件，可扩展界面、系统接口和媒体控制。

部分功能需要配置外部服务或安装可选组件。

本分支保留原厂 OCR，不启用 PP-OCR 后端替换、VPU 解锁和蓝牙持久化。蓝牙耳机电量功能仍可用；播放器沿用设备已有的解码能力。

AI 助手的 PDF 附件需要模型支持。可在模型设置中为支持 PDF 输入的接口开启「PDF 附件」，或使用同一开关启用官方 `deepseek-flash` 的文件解析。

## 安装与更新

从 [Releases](https://github.com/Haikure/PenMods/releases) 选择明确标注 **YDP03X** 的发布包，并阅读对应版本说明。本分支默认读取最新 Release 附带的 `updates-YDP03X.json`，也可在更新设置中覆盖清单地址；清空地址恢复默认源。

- **已使用新版更新中心**：在「更多设置 → 软件更新」中管理主程序、视频播放器和 MathJax。更新暂存后，在下次启动应用时生效；启动验证失败会自动回退。
- **从旧版升级，或提示更新启动器未安装**：按[旧版更新说明](doc/UPDATE_SYSTEM.md#手动安装迁移包)执行 `bootstrap.zip` 完整更新包一次。
- **在原厂系统首次安装时**，请下载 [build 5 的首次安装包](https://github.com/Haikure/PenMods/releases/download/YDP03X-v2.7.8-b5/PenMods-YDP03X-2.7.8-build5-install.zip)，按[首次安装说明](tools/first_install/README.md)通过 root ADB 安装。安装器会检查三代经典固件的兼容性并保存原厂备份。首次启动验证通过后，在更新中心升级到最新构建。

### 三代设备路径

| 内容 | 路径 |
| --- | --- |
| 主库 | `/userdisk/PenMods/libPenMods.so` |
| 资源库 | `/userdisk/PenMods/libPenModsResources.so` |
| 独立升级器 | `/userdisk/PenMods/penmods-update` |
| 更新版本仓库 | `/userdisk/PenMods/update-system/` |
| 播放器 QML 模块 | `/userdisk/PenMods/qml/FFmpegPlayer/` |
| 插件 | `/userdisk/PenMods/plugins/` |
| 配置文件 | `/userdisk/PenModsconfig.json`（`PenMods` 后没有斜杠） |

升级器与主库统一放在 `/userdisk`，该分区在系统恢复时保留。系统恢复仍可能还原 `/usr/bin/runDictPen` 和原厂程序，保留文件不等于自动恢复加载入口：只有升级器入口丢失时可重跑迁移包；原厂程序的 PenMods 加载入口也丢失时，还需[底座修复](doc/UPDATE_SYSTEM.md#原厂系统首次安装)。

## 使用须知

- 安装前请备份个人数据，并确认设备型号、系统版本与发布包匹配。
- PenMods 会拦截原系统更新；更新原系统前请先卸载 PenMods。
- 安装可能影响官方保修。修改系统存在风险，请自行评估并承担使用后果。

## 开发与维护

### 代码入口

- [`src/mod/Mod.cpp`](src/mod/Mod.cpp)：进程初始化与各模块的启动顺序。
- [`src/mod/Engine.cpp`](src/mod/Engine.cpp)：QML 上下文注册和资源加载；[`src/common/Event.h`](src/common/Event.h) 提供生命周期事件。
- [`src/base/`](src/base/)：Hook、符号解析与宿主类型；其他功能按模块放在 `src/` 下。
- [`src/mod/Config.cpp`](src/mod/Config.cpp)：配置默认值与迁移。三代配置文件为 `/userdisk/PenModsconfig.json`。

### 构建

需要 Linux、Git、xmake、Zig、AArch64 交叉工具链（glibc 2.27）、目标端 Qt 5.15.2 SDK，以及主机可运行的 Qt 工具（如 `moc`、`rcc`）。依赖安装和工具链版本可参考 [CI 配置](.github/workflows/build.yaml)。如需安装器源码，先运行 `git submodule update --init --recursive`。

以下以 YDP03X / dev 为例，在仓库根目录执行，并将 `--qt` 改为本机 SDK 路径。本机 xmake 的 Zig 工具链名为 `zigcc`；CI 使用其安装版本提供的 `zig` 工具链。

```sh
xmake f \
  --qt="$HOME/program/qt" \
  --arch=arm64-v8a \
  --build-platform=YDP03X \
  --target-channel=dev \
  --toolchain=zigcc \
  -m release \
  --cross=aarch64-linux-gnu.2.27 \
  --builddir=build/ydp03x \
  --qemu=n \
  --force-debug-log=false \
  -c

xmake build PenMods          # 主库 libPenMods.so
xmake build PenModsResources # 资源库 libPenModsResources.so
xmake build PenModsUpdate    # 独立更新启动器 penmods-update
```

- `--cross=aarch64-linux-gnu.2.27` 用于保持设备 glibc 兼容性，不要省略。
- xmake 默认机型仍是 YDP02X，必须显式设置 `--build-platform=YDP03X`。
- 调试时可启用 `--force-debug-log=true`；发布构建应关闭。若缓存的 `/tmp` Zig 编译器包装器丢失，重新执行配置命令。
- 上述配置的产物位于 `build/ydp03x/linux/arm64-v8a/release/`。不要直接执行 `xmake run`，其部署脚本含有开发者本机路径。
- FFmpeg 播放器需在配置和构建时设置 `PENMODS_WITH_PLAYER=1`，单独构建 `ffmpegplayerplugin`；MathJax 也有独立构建流程。播放器依赖和完整重编要求见[集成说明](external/ffmpeg-player/UPSTREAM.md)。

### 修改 QML 资源

YDP03X 的可编辑源码位于 `resource/models/YDP03X/qml/`，界面需适配 **800×254**，保留三代 `BaseQml`、`common` 资源布局和原生字体管理器。源码树未随仓库跟踪，新克隆需先从已提交的资源头还原：

```sh
scripts/unpack_qt_res.sh YDP03X
```

拉取或合并包含资源头的更新后，先运行 `scripts/unpack_qt_res.sh YDP03X --check` 检查本地源码是否同步；无待保留的本地 QML 修改时，可用 `scripts/unpack_qt_res.sh YDP03X -f` 同步。若有本地修改，先备份并合并后再生成，避免将旧源码重新打包、覆盖已合并功能。

修改后重新生成资源，并将生成的 `resource/models/YDP03X/qrc_qml.h` 随改动提交；不要手工编辑该文件：

```sh
sh scripts/gen_qt_res.sh YDP03X
xmake build PenModsResources
```

设备优先加载外置资源库。只更新主库会留下旧界面，发布或制作 core 包时必须包含匹配的主库和资源库。

### 本地验证与部署

- 先完成受影响目标的构建，再运行相关模块的主机检查；例如更新打包工具使用 `python3 tools/test_package_update.py`，启动器检查见 [`tools/update/README.md`](tools/update/README.md#host-checks)。
- 已安装更新启动器的设备应将成对运行库打包，通过 `penmods-update stage` 暂存后重启应用。测试前保存原版本的可恢复包，完成后可重新暂存原包恢复；具体打包方式见[更新系统说明](doc/UPDATE_SYSTEM.md#制作数据包)。
- 不要覆盖正在运行的动态库，也不要直接修改受管版本目录或 `active` 指针。没有受管更新系统的手动部署也应先上传临时文件，再重命名并重启应用。
- 重启后检查 `/userdata/applog/DictPen_*.log` 中的 QML 错误，并验证实际界面；设备截图方法见[截图通道](doc/SCREENSHOT_CHANNEL.md)。启动健康检查通过不代表功能验证通过。
- 三代进程有时需要两次 TERM 才退出。记录原 PID，只向仍存活的原进程补发信号；启动入口有 16 秒冷却，勿连续杀掉新进程。
- QEMU 使用单独的 `build/ydp03x-qemu` 目录和 `--qemu=y`，通过 `tools/test_ydp03x_qemu.py` 检查三代原程序与页面。模拟器产物不能部署真机；外设行为仍需实机验证，详见[构建与模拟](doc/YDP03X_MAIN_SYNC.md#构建与模拟)。

### CI 与发布

[构建工作流](.github/workflows/build.yaml) 支持分支构建、手动构建和 tag 发布。仅改文档、`mathjax-server/` 或无关工具不会触发分支构建；更新打包和发布脚本属于构建输入。新增输入时需同步更新 `push` 与 `pull_request` 的路径过滤。普通构建默认不编播放器，手动触发时可选择启用；tag 发布根据组件版本自动决定。

向 `YDP03X` 分支推送或提交 PR 时，CI 自动选择 YDP03X；手动触发时必须将 `build_platform` 改为 `YDP03X`，该输入默认仍为 `YDP02X`。

CI 将对象文件、依赖记录、生成头和链接产物一起缓存，并按工具链版本、型号、渠道、模式和播放器开关隔离。`scripts/ci_source_mtimes.py` 只为内容 SHA-256 未变的跟踪文件恢复上次构建的时间戳，避免新 checkout 触发全量重编；改动文件仍正常重编。Zig 使用固定路径包装器，并缓存 Zig 与 xmake 的编译结果。首次构建、工具链或构建定义变化仍需完整构建；日志中的编译条目和缓存统计用于判断实际复用情况。

CI 的编译器参数使用 `build/ci-zig/zig-cc` 和 `zig-c++` 的绝对路径，xmake 根据文件名识别 Zig。不要在全局 `--cc` / `--cxx` 等参数中使用 `zig_cc@…` 一类标记：依赖包构建会将它原样传给 CMake，导致编译器路径无效。

主程序版本号和构建号维护在 [`xmake.lua`](xmake.lua) 的 `set_version(...)` 与 `UPDATE_BUILD`。递增构建号、提交到 `YDP03X` 分支后，推送匹配的 tag（例如 `YDP03X-v2.7.8-b5`）会触发[发布工作流](.github/workflows/build.yaml)，自动构建主程序、成对资源库和升级器，发布 core ZIP、完整更新包（bootstrap）、描述文件、校验和及 `updates-YDP03X.json`。普通分支构建仍只上传 CI 产物。

Release 正文直接使用 [`CHANGELOG.md`](CHANGELOG.md) 的全文；每次发布先更新该文件，第一条二级标题须与 tag 一致（例如 `## YDP03X-v2.7.8-b5`）。发布流程会拒绝缺失或版本不匹配的说明。

当前发布渠道保持 `dev`。播放器版本维护在 [`external/ffmpeg-player/release.json`](external/ffmpeg-player/release.json)，MathJax 使用 [`package.json`](mathjax-server/package.json) 的 `version` 与 `penmods.updateBuild`。tag 发布先与最新 Release 的目录比较，只构建并上传有新版本或新构建号的组件，未变化的记录原样保留；首次发布全部构建。完整更新包用于已有 PenMods 底座的安装或修复，不负责原厂系统首次安装。详细规则见[自动发布说明](doc/UPDATE_SYSTEM.md#tag-自动发布)。

## 文档

- [YDP03X 适配与验证记录](doc/YDP03X_MAIN_SYNC.md)
- [YDP03X 内嵌播放器](doc/FFMPEG_PLAYER.md)
- [更新中心与迁移](doc/UPDATE_SYSTEM.md)
- [自定义词典](doc/CUSTOM_DICT_GUIDE.md)
- [插件开发](doc/PLUGIN_DEV_GUIDE.md)
- [原生插件 Hook API](doc/PLUGIN_HOOK_DEV_GUIDE.md)
- [项目架构与逆向分析](doc/REVERSE_ENGINEERING.md)

## 问题反馈

请在 [Issues](https://github.com/Lyrecoul/PenMods/issues) 提交问题，并附上设备型号、系统版本、PenMods 版本、复现步骤及相关日志。

## 许可与致谢

本项目采用 [GNU GPL v3](LICENSE) 许可。感谢 [Qt](https://www.qt.io/)、[Dobby](https://github.com/jmpews/Dobby) 等开源项目及所有贡献者。
