#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
package_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$package_dir"
prefix=
check_only=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --check) check_only=1; shift ;;
        --rootfs-prefix)
            [ "$#" -ge 2 ] || exit 1
            prefix=$2
            case "$prefix" in /*) ;; *) echo "test prefix must be absolute" >&2; exit 1 ;; esac
            [ "$prefix" != / ] && [ -d "$prefix" ] || exit 1
            prefix=$(CDPATH= cd -- "$prefix" && pwd)
            shift 2 ;;
        *) echo "usage: sh install.sh [--check] [--rootfs-prefix TEST_DIR]" >&2; exit 1 ;;
    esac
done
fail() { echo "安装停止：$*" >&2; exit 1; }
regular() { [ -f "$1" ] && [ ! -L "$1" ]; }
absent() { [ ! -e "$1" ] && [ ! -L "$1" ]; }
digest() { sha256sum "$1" | awk '{print $1}'; }
stock_hash=373cebd9749db5677c71525863eebadd6a7d3b3300d754cda1988d2341a71255
app=$prefix/oem/YoudaoDictPen/output/YoudaoDictPen
launcher=$prefix/usr/bin/runDictPen
mod=$prefix/userdisk/PenMods
backup=$mod/first-install-backup
work=
published=0
complete=0
cleanup() {
    result=$?
    trap - EXIT HUP INT TERM
    if [ "$published" = 1 ] && [ "$complete" = 0 ]; then
        echo "安装中断，恢复原厂启动入口；安装文件保留供排查。" >&2
        if [ -n "$prefix" ]; then
            sh "$package_dir/restore-stock.sh" --rootfs-prefix "$prefix" || result=1
        else
            sh "$package_dir/restore-stock.sh" || result=1
        fi
    fi
    [ -z "$work" ] || rm -rf "$work"
    exit "$result"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

# The package is downloaded on the computer; installation needs no network.
sha256sum -c INSTALL-SHA256SUMS >/dev/null || fail "安装包校验失败，请重新解压。"
if [ -z "$prefix" ]; then
    [ "$(id -u)" = 0 ] || fail "需要 root ADB。"
    [ "$(uname -m)" = aarch64 ] || fail "仅支持 aarch64 的 YDP03X。"
fi
regular "$app" && [ -x "$app" ] || fail "找不到原厂主程序。"
[ "$(digest "$app")" = "$stock_hash" ] || fail "原厂程序不匹配，或已安装 PenMods；不要使用全新安装包。"
regular "$launcher" || fail "启动脚本不是普通文件。"
for directory in "$prefix/userdisk" "$prefix/oem/YoudaoDictPen/output" "$prefix/usr/bin"; do
    [ -d "$directory" ] && [ ! -L "$directory" ] || fail "目录布局不匹配：$directory"
done
if ! absent "$mod"; then
    [ -d "$mod" ] && [ ! -L "$mod" ] || fail "PenMods 目录不匹配。"
fi
for name in libPenMods.so libPenModsResources.so penmods-update update-system first-install-backup; do
    absent "$mod/$name" || fail "已有安装文件 $name；请使用更新包。"
done
for path in "$app.original_bak" "$app.bak"; do
    if ! absent "$path"; then
        regular "$path" && [ "$(digest "$path")" = "$stock_hash" ] || fail "现有原厂备份不匹配：$path"
    fi
done
if ! absent "$launcher.pre-penmods-update"; then
    regular "$launcher.pre-penmods-update" && cmp -s "$launcher" "$launcher.pre-penmods-update" || fail "已有不同的启动脚本备份。"
fi
# Reject a customized launcher before making any changes to the live system.
[ "$(awk '$0 == "stdbuf -o0 ./YoudaoDictPen -platform wayland > $LOG_FILE 2>&1" { n++ } END { print n+0 }' "$launcher")" = 1 ] || fail "无法识别原厂启动命令。"
if grep -Eq 'PenMods|LD_PRELOAD|try_inject' "$launcher"; then
    fail "启动脚本已有注入配置。"
fi
for volume in "$prefix/userdisk" "$prefix/oem/YoudaoDictPen/output"; do
    available=$(df -Pk "$volume" | awk 'END {print $4}')
    case "$available" in ''|*[!0-9]*) fail "无法读取剩余空间。" ;; esac
    [ "$available" -ge 131072 ] || fail "$volume 至少需要 128 MiB 剩余空间。"
done
chmod 755 patchelf penmods-update
[ "$(./patchelf --version)" = 'patchelf 0.18.0' ] || fail "patchelf 无法运行。"
echo "机型、原厂程序、启动脚本、空间与安装包检查通过。"
[ "$check_only" = 0 ] || exit 0
rm -f INSTALL_SUCCESSFULLY

# Everything is prepared in a disposable directory on userdisk. Store metadata
# uses relative object/generation links, so the prepared store can be moved.
work=$(mktemp -d "$prefix/userdisk/.penmods-install.XXXXXX")
staged=$work/root
staged_mod=$staged/userdisk/PenMods
mkdir -p "$staged_mod" "$staged/usr/bin" "$work/core"
unzip -q core-package.zip -d "$work/core"
if [ -z "$prefix" ]; then
    # --list resolves dependencies without running the Mod's constructors.
    /lib/ld-linux-aarch64.so.1 --library-path /oem/YoudaoDictPen/output/libs \
        --list "$work/core/libPenMods.so" > "$work/dependencies.txt" 2>&1 || {
        cat "$work/dependencies.txt" >&2; fail "设备缺少所需运行库。"
    }
fi
cp stock-baseline.so "$staged_mod/libPenMods.so"
cp penmods-update "$staged_mod/penmods-update"
chmod 755 "$staged_mod/penmods-update"
cp -p "$launcher" "$staged/usr/bin/runDictPen"
"$staged_mod/penmods-update" --root "$staged_mod/update-system" --prefix "$staged" --core-version 0.0.0 init --snapshot-only
"$staged_mod/penmods-update" --root "$staged_mod/update-system" --prefix "$staged" stage "$package_dir/core-descriptor.json" "$package_dir/core-package.zip"
sh install-launcher.sh --model YDP03X --rootfs-prefix "$staged"
cp -p "$app" "$work/YoudaoDictPen"
./patchelf --add-needed /userdisk/PenMods/libPenMods.so "$work/YoudaoDictPen"
./patchelf --print-needed "$work/YoudaoDictPen" | grep -Fxq /userdisk/PenMods/libPenMods.so || fail "加载入口校验失败。"

# Back up before publishing anything. Never overwrite a mapped inode or a
# pre-existing backup, and keep the vendor executable for guarded safe mode.
[ "$(digest "$app")" = "$stock_hash" ] && cmp -s "$launcher" "$staged/usr/bin/runDictPen.pre-penmods-update" || fail "安装期间原厂文件发生变化。"
mkdir -p "$mod"
mkdir "$backup" || fail "已有安装正在进行，或之前安装尚未完成。"
cp -p "$app" "$backup/YoudaoDictPen"
cp -p "$launcher" "$backup/runDictPen"
cp -p "$work/YoudaoDictPen" "$backup/YoudaoDictPen.patched"
cp -p "$staged/usr/bin/runDictPen" "$backup/runDictPen.patched"
(cd "$backup" && sha256sum YoudaoDictPen runDictPen YoudaoDictPen.patched runDictPen.patched > SHA256SUMS)
sync
[ -n "$prefix" ] || mount -o remount,rw /
# Rootfs scratch files are on the destination filesystem for atomic rename.
for target in "$app.penmods-install" "$launcher.penmods-install"; do
    absent "$target" || fail "存在上次未完成的临时文件：$target"
done
published=1
if absent "$app.original_bak"; then
    cp -p "$backup/YoudaoDictPen" "$app.penmods-install"
    sync
    mv "$app.penmods-install" "$app.original_bak"
fi
if absent "$launcher.pre-penmods-update"; then
    cp -p "$backup/runDictPen" "$launcher.penmods-install"
    sync
    mv "$launcher.penmods-install" "$launcher.pre-penmods-update"
fi
mv "$staged_mod/libPenMods.so" "$mod/libPenMods.so"
mv "$staged_mod/penmods-update" "$mod/penmods-update"
mv "$staged_mod/update-system" "$mod/update-system"
cp -p "$backup/runDictPen.patched" "$launcher.penmods-install"
cp -p "$backup/YoudaoDictPen.patched" "$app.penmods-install"
sync
mv "$launcher.penmods-install" "$launcher"
mv "$app.penmods-install" "$app"
sync
complete=1
touch "$package_dir/INSTALL_SUCCESSFULLY"
echo "安装完成。请正常关机再开机，首次启动会验证并启用 PenMods。"
echo "播放器与 MathJax 可在 更多设置 → 软件更新 中另行安装。"
