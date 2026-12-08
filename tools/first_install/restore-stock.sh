#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
prefix=
if [ "$#" != 0 ]; then
    [ "$#" = 2 ] && [ "$1" = --rootfs-prefix ] || exit 1
    case "$2" in /*) ;; *) exit 1 ;; esac
    [ "$2" != / ] || exit 1
    prefix=$(CDPATH= cd -- "$2" && pwd)
fi
mod=$prefix/userdisk/PenMods
backup=$mod/first-install-backup
app=$prefix/oem/YoudaoDictPen/output/YoudaoDictPen
launcher=$prefix/usr/bin/runDictPen
[ -d "$backup" ] && [ ! -L "$backup" ]
cd "$backup"
sha256sum -c SHA256SUMS
[ "$(sha256sum YoudaoDictPen | awk '{print $1}')" = 373cebd9749db5677c71525863eebadd6a7d3b3300d754cda1988d2341a71255 ]
for pair in "YoudaoDictPen:$app" "runDictPen:$launcher"; do
    name=${pair%%:*}
    target=${pair#*:}
    [ -f "$target" ] && [ ! -L "$target" ]
    if ! cmp -s "$name" "$target" && ! cmp -s "$name.patched" "$target"; then
        echo "拒绝覆盖安装后被其他工具修改的文件：$target" >&2
        exit 1
    fi
done
if [ -z "$prefix" ]; then
    [ "$(id -u)" = 0 ]
    mount -o remount,rw /
fi
if [ -d "$mod/update-system" ]; then
    printf 'restored stock\n' > "$mod/update-system/disabled"
fi
cp -p YoudaoDictPen "$app.penmods-restore.$$"
cp -p runDictPen "$launcher.penmods-restore.$$"
sync
mv "$app.penmods-restore.$$" "$app"
mv "$launcher.penmods-restore.$$" "$launcher"
sync
echo "原厂程序和启动入口已恢复，请正常关机再开机。个人数据与安装文件保留。"
