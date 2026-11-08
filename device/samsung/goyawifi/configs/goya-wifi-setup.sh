#!/system/bin/sh
# Load the SD8777 Wi-Fi driver with this tablet's address. init prepares the directories,
# permissions and netfilter modules, and copies the address from EFS (init.framework.rc).
set -e
T=/system/bin/toybox
valid_mac() { [ -f "$1" ] && $T grep -Eq '^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$' "$1"; }
MACFILE=/data/misc/wifi/factory-mac-address
EFS=/data/misc/wifi/efs-mac-address
if ! valid_mac "$MACFILE"; then
    valid_mac "$EFS"
    $T cp "$EFS" "$MACFILE"
fi
$T rm -f "$EFS"
$T chmod 600 "$MACFILE"
MAC=$($T cat "$MACFILE")
$T insmod /system/lib/modules/mlan.ko
$T insmod /system/lib/modules/sd8xxx.ko sta_name=wlan cfg80211_wext=12 drv_mode=1 mac_addr="$MAC"
echo WIFI_SETUP_READY
