#!/system/bin/sh
# Load the SD8777 Bluetooth driver with this tablet's address. init prepares the directories and
# permissions, and copies the address from EFS (init.framework.rc).
set -e
T=/system/bin/toybox
MACFILE=/data/misc/bluedroid/factory-address
EFS=/data/misc/bluedroid/efs-bt-address
valid_mac() { [ -f "$1" ] && $T grep -Eq '^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$' "$1"; }
# Retry until a valid address is saved: an empty or bad file must never stop Bluetooth for good.
if ! valid_mac "$MACFILE"; then
    NEW=$MACFILE.new
    if valid_mac "$EFS"; then
        $T cp "$EFS" "$NEW"
    else
        # EFS has no usable address: derive a stable, locally administered one from the serial number.
        SERIAL=$($T grep -o 'androidboot.serialno=[^ ]*' /proc/cmdline | $T cut -d= -f2)
        H=$(echo -n "goya-bt-$SERIAL" | $T md5sum | $T cut -c1-10)
        echo "02:$(echo $H | $T cut -c1-2):$(echo $H | $T cut -c3-4):$(echo $H | $T cut -c5-6):$(echo $H | $T cut -c7-8):$(echo $H | $T cut -c9-10)" > "$NEW"
        echo GOYA_BT_GENERATED_ADDRESS
    fi
    valid_mac "$NEW"
    $T mv "$NEW" "$MACFILE"
fi
$T rm -f "$EFS"
$T chown 1002:1002 "$MACFILE"
$T chmod 600 "$MACFILE"
MAC=$($T cat "$MACFILE")
$T insmod /system/lib/modules/mbt8xxx.ko drv_mode=1 bt_mac="$MAC"
for node in /sys/class/rfkill/rfkill*; do
    if [ "$($T cat "$node/type")" = bluetooth ]; then
        $T chown 1002:1000 "$node/state"
        $T chmod 660 "$node/state"
    fi
done
echo BLUETOOTH_SETUP_READY
