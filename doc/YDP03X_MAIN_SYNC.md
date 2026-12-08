# YDP03X 跟进主分支（2026-12-07）

本次以 `origin/YDP03X` 的 `92b154b` 为起点，合入 `origin/main` 的 `04878a7`
（PenMods 2.7.7，build 1）。共同祖先之后主分支独有 175 个提交，三代独有 13 个提交。
三代此前已有部分手动移植，因此提交数不等于缺失功能数。

同步结果已通过 `aacad4d` 合入 `YDP03X`，后续 `a07216e` 修正了布局与连续语音输入。
本文前半部分记录 12 月 7 日同步验收；12 月 8 日升级器路径变更见文末。

## 范围

| 部分 | 跟进内容 |
| --- | --- |
| 更新与启动 | 组件更新、构建号、候选版本试运行、UI 心跳确认、失败回滚、启动器降级 |
| AI 助手 | 增量会话存储、上下文预算、草稿、工具详情、Shell 模式、搜索、附件与截图通道、公式服务管理 |
| 输入与查词 | Rime 组合输入修复、语音输入与 ASR 设置、AI 翻译、追问、词句与诗词循环发音 |
| 媒体 | 在线歌词、新歌词时间轴、播放进度保存、播放器更新与兼容回退、媒体会话、耳机按键 |
| 系统 | CA 证书、字体路径与缓存、异步输入守护配置、唤醒修复、开机静音、音量限制、蓝牙电量 |

按照本次要求，**YDP03X 不启用 VPU 解锁、PP-OCR 后端替换、蓝牙持久化**。
这些模块的公共源码仍保留，供二代构建使用；三代不初始化它们，更新中心和原生更新助手也不接管
PP-OCR 文件。三代原厂 OCR 的扫描结果接口仍供键盘输入、附件等既有功能使用。

## 三代适配

- 保留三代原生的 800×254 页面、宽键盘、`BaseQml` / `common` 资源布局与字体管理器。
  新页面的源文件仍由 `qrc_qml.h` 还原，提交的是重新生成的资源头。
- 核心库和外部资源仍位于 `/userdisk/PenMods`；播放器 QML 模块位于其下的 `qml/FFmpegPlayer`。
  原生更新助手现统一放在 `/userdisk/PenMods/penmods-update`；12 月 7 日版本使用的
  `/userdata/PenMods/penmods-update` 需通过完整迁移包更新入口，验证成功后删除。
- 按三代固件保留播放器实体、下载回调、音量接口、输入结果接口、词典查询和书库接口的 ABI。
  循环发音的扫描中断调用点也按三代二进制校验，不能复用二代地址。
- 输入守护使用主分支的异步配置和重启流程，但从三代现有配置读取输入节点和唤醒命令，仅更改
  三个空闲时间；无法识别时保留现有配置，不写入二代板级模板。
- 迁移旧 `updater.ydp03x_source` 至公共 `manifest_url`，已设置的新键优先。
  未自定义地址时读取本仓库最新 Release 的 `updates-YDP03X.json`，不会使用二代更新源。
  `YDP03X-v*` tag 自动发布主程序与完整更新包，并按独立版本号选择构建播放器、MathJax；
  未变化组件保留上一版目录记录，首次发布全部构建。
  具体规则见[自动发布说明](UPDATE_SYSTEM.md#tag-自动发布)。

## 防止连续崩溃进入 recovery

移除三代额外的软重启处理及插件 `attach_engine` 标记方案，使用主分支的插件加载标记、手动重启
计数检查、独立 supervisor 和 guarded launcher。启动脚本先处理厂商开机看门狗，失败退出有
16 秒冷却，连续三次快速失败后本次开机切回原厂程序。候选版本只有收到子进程的 UI 心跳后才确认；
超时、崩溃或中断交给父进程回滚。

12 月 7 日的恢复设计中，首次迁移额外将旧核心库及资源库复制到
`/userdata/PenMods/ydp03x-backup`；它们不依赖 userdisk 内的版本仓库。此处只是路径和备份介质适配，
恢复流程与主分支共用。这些基线备份目前仍保留；升级器移到 userdisk 后，若整个 userdisk 不可用，
升级器自身也无法执行，不能再将 userdata 备份视为该场景的独立救援保证。

**只替换两个 `.so` 不会安装启动保护。** 首次迁移必须使用包含 `penmods-update`、
`install-launcher.sh` 和核心包的 bootstrap，成功后重启应用；后续才使用普通组件包。
现有启动脚本若已被额外修改，安装器会拒绝盲目覆盖，需对照保存的原厂脚本处理。

## 构建与模拟

本机 Qt 在 `/home/haiku/program/qt`，当前 xmake 的 Zig C/C++ 工具链名为 `zigcc`：

```sh
xmake f --qt=/home/haiku/program/qt --arch=arm64-v8a \
  --build-platform=YDP03X --target-channel=dev --toolchain=zigcc \
  --cross=aarch64-linux-gnu.2.27 -m release --qemu=n \
  --builddir=build/ydp03x --force-debug-log=false -c -y
xmake build PenMods
xmake build PenModsResources
xmake build PenModsUpdate
```

播放器单独构建：配置时加上环境变量 `PENMODS_WITH_PLAYER=1`，然后运行
`PENMODS_WITH_PLAYER=1 xmake build ffmpegplayerplugin`。

QML 修改后先运行 `sh scripts/gen_qt_res.sh YDP03X`。不运行 `xmake run`。
模拟器使用单独的 `build/ydp03x-qemu` 目录和 `--qemu=y`；模拟器库不能部署到真机。
本次同时修复了 qemu 选项没有绑定至构建目标的问题。

`tools/test_ydp03x_qemu.py` 使用 `../pen` 的三代原程序和 qemu-user，在 bubblewrap 私有文件系统中
运行，宿主和原始固件只读，userdata/userdisk 均为临时副本。页面探针必须全部完成且程序持续运行，
且探针期间不能出现 QML 绑定错误，否则测试失败。默认 VNC 后端在私有网络中运行，并保存每页截图；
`--platform offscreen` 可仅检查实例化。它不模拟 SoC 外设；录音、扫描头、耳机音量路由、蓝牙连接和
物理按键需要真机验收。

```sh
python3 tools/test_ydp03x_qemu.py \
  --libraries build/ydp03x-qemu/linux/arm64-v8a/release \
  --player build/ydp03x/linux/arm64-v8a/release/qml/FFmpegPlayer \
  --seconds 55
```

## 已验证的回归

- 原生更新助手：二代 24 项，三代 15 项；包含心跳确认、超时回滚、中断恢复、损坏包、独立备份、
  错误机型拒绝和三代 OCR 文件不被接管。
- 启动脚本 8 项；组件/bootstrap 打包 12 项（包含原生助手集成）。另外使用 `../pen` 中的三代
  实际 `runDictPen` 副本验证启动器安装、原文件备份与重复安装，均通过。
- 三代聊天 QML 12 项；循环发音 8 组；输入守护与唤醒在三代、二代 Exam/V4 三种配置上通过。
- 会话增量保存用 30 个会话、3000 条消息验证，包括只重写变化会话和写入失败处理。
- 公共调色板校验、内嵌 CA 证书校验通过。
- Rime 会话/组合输入与管理后端、蓝牙电量和 HFP 的主机回归通过。
- 三代原程序在 QEMU 中运行 55 秒，20 个页面均完成实例化，包括加载实际 ARM64 插件的内嵌播放器；
  探针期间无 QML 绑定错误。
  VNC 软件渲染输出 800×254 截图，已检查聊天、输入、更新、设置和文件管理页面。
- 设备版核心库、资源库、更新助手和播放器均构建成功。核心库及播放器的 GLIBC 符号版本上限为
  2.27，更新助手为 2.17；均为 ARM64 产物。
- 设备版更新助手在 QEMU 下读取真实核心 ZIP，完成基线快照、暂存候选版本、状态查询和取消，
  暂存期间活动版本及现有文件不变。

## 本地验收产物

产物位于 `build/ydp03x/packages/`：

- `PenMods-YDP03X-2.7.7-bootstrap.zip`：首次迁移包，包含启动器安装脚本、更新助手和核心组件。
- `PenMods-YDP03X-2.7.7-core.zip`：核心组件，供已经安装新启动器的环境使用。
- `PenMods-YDP03X-player-1.0.6.zip`：播放器组件。
- `SHA256SUMS`：上述文件的校验值。

这些是本地 dev 验收包，尚未发布。描述文件中的 `https://example.invalid/ydp03x/…` 仅为打包占位地址，
不能作为在线更新源；正式发布时需生成含真实下载地址的描述文件和清单。
页面截图和 QEMU 日志保存于 `build/ydp03x/review/`。

12 月 7 日同步验收时没有连接 ADB 设备，以上不等同于真机完整验收。

## 2026-12-08：统一升级器路径

- 升级器改为 `/userdisk/PenMods/penmods-update`，与三代核心库和版本仓库保持在同一分区，
  使可执行文件在系统恢复后仍能保留。二代路径不变。
- 更新中心、启动入口检测与 bootstrap 打包均按机型选择路径。安装器通过 `--model YDP03X`
  迁移精确匹配的旧 v3 入口，保留原厂启动脚本备份，拒绝覆盖被额外修改的入口。
- 系统恢复仍可能还原 rootfs 上的应用与启动入口。文件保留不等于自动重新加载 PenMods。

验证：两份 ARM64 目标（PenMods、PenModsUpdate）构建通过；三代原生回归 16 项、二代 24 项、
启动脚本 8 项、两种机型的打包回归各 12 项及 Qt 启动入口检测均通过。ADB 设备已完成旧路径迁移，
新 core 通过心跳确认，主库、资源库和 helper 哈希匹配；旧 helper 已删除。

本地迁移包：`build/ydp03x/updater-path-migration/PenMods-YDP03X-userdisk-bootstrap.zip`。
该包为 2.7.7 / build 3 的 dev 验收产物，未发布；正式发布须递增构建号并换成真实下载地址。
