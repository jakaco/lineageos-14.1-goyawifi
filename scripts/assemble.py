# SPDX-License-Identifier: Apache-2.0
"""Assemble the full source-built tablet system with the verified SM-T110 hardware payload."""
from pathlib import Path
import gzip,hashlib,json,os,re,shutil,struct,subprocess
NL=chr(10)
R=Path(os.environ.get('ANDROID7_BUILD_ROOT','/mnt/android7-jbuild'));W=Path(os.environ.get('GOYAWIFI_WORK_DIR','/path/to/local-work-overlays'));
assert W.is_dir(), 'Set GOYAWIFI_WORK_DIR to the locally prepared hardware overlays'
P=R/'src/out/target/product/goyawifi';A=P/'goya-full-assembly';S=A/'system';O=W/'full-lineage';O.mkdir(exist_ok=True)
assert (P/'system.img').is_file(),'Full systemimage has not finished'
assert not S.exists(),'Use a fresh assembly directory; preserve the existing candidate'
A.mkdir(exist_ok=True)
shutil.copytree(P/'system',S,symlinks=True)
# framework-res: config_animateScreenLights=true (r5, plain fade at screen off) and the
# SM-T110 power profile (r6, Settings > Battery usage).
assert hashlib.sha256((S/'framework/framework-res.apk').read_bytes()).hexdigest().startswith('d10bcaacbcb2c237')
# This is a Wi-Fi-only tablet. Keep Android's shared telephony framework
# libraries, but omit the phone UI/service packages that surface SIM alerts.
for app in ('Phone','TeleService'):
 for parent in ('app','priv-app'):
  shutil.rmtree(S/parent/app,ignore_errors=True)
# r4: no update server exists for this port, and Email/Exchange only log errors on this tablet.
for rel in ('priv-app/Updater','app/Email','app/Exchange2'):
 assert (S/rel).is_dir(),rel;shutil.rmtree(S/rel)
F=W/'framework-runtime/system';overlay={}
def place(src,rel):
 dst=S/rel;dst.parent.mkdir(parents=True,exist_ok=True)
 if dst.is_symlink():dst.unlink()
 shutil.copy2(src,dst);os.chmod(dst,0o755 if rel.startswith(('bin/','xbin/')) else 0o644)
 overlay[rel]=hashlib.sha256(dst.read_bytes()).hexdigest()
for x in json.loads((W/'graphics-vendor-runtime-manifest.json').read_text()):
 rel=x['path'].lstrip('/');place(F/rel,rel)
for rel in ('lib/libshim_goyawifi_binder.so','usr/keylayout/gpio-keys.kl','usr/idc/sec_touchscreen.idc'):
 if (F/rel).is_file():place(F/rel,rel)
place(W/'framework-runtime/tmp/galcore.ko','lib/modules/galcore.ko')
# healthd goes into the ramdisk (sbin/healthd), see below.
# r6: core feature list (tablet_core_hardware without compass/managed users). Without it
# there is no backup service and the Play Store hides apps that need a touchscreen.
place(Path(__file__).resolve().parents[1]/'device/samsung/goyawifi/configs/permissions/goyawifi-core-hardware.xml','etc/permissions/goyawifi-core-hardware.xml')
# Keep only hardware-specific changes to the full platform libraries and apps.
for kind in ('wifi','audio','bluetooth','camera','hw-video','brightness','gps','sensors'):
 srcroot=W/(kind+'-runtime')/'system'
 for src in sorted(srcroot.rglob('*')):
  if not src.is_file():continue
  rel=src.relative_to(srcroot).as_posix()
  # r7: GoyaCamera, the bring-up test app, is gone: the stock Camera app works.
  if rel.startswith(('app/LatinIME/','etc/security/cacerts/','app/GoyaCamera/')):continue
  if kind=='camera' and rel in ('lib/libcameraservice.so','bin/cameraserver','lib/hw/camera.mrvl.so','app/GoyaCamera/GoyaCamera.apk') and (S/rel).is_file():continue
  if kind=='bluetooth' and rel in ('lib/libblas.so','lib/libclcore_neon.bc','lib/libclcore.bc','lib/libevent.so','lib/libchrome.so','lib/libprotobuf-cpp-full.so','lib/libRSCpuRef.so','lib/libRSDriver.so','framework/javax.obex.jar') and (S/rel).is_file():continue
  place(src,rel)
# Use the AOSP software codec registry on the downstream board.
md=R/'src/frameworks/av/media/libstagefright/data'
for p in sorted(md.glob('media_codecs_google_*.xml')):place(p,'etc/'+p.name)
if not (S/'etc/media_codecs.xml').exists():
 inc=[p.name for p in md.glob('media_codecs_google_*.xml') if p.name in ('media_codecs_google_audio.xml','media_codecs_google_video.xml')]
 assert len(inc)==2
 (S/'etc/media_codecs.xml').write_text('<?xml version="1.0" encoding="utf-8"?>\n<MediaCodecs>\n'+''.join(f'    <Include href="{n}"/>\n' for n in sorted(inc))+'</MediaCodecs>\n')
apps={p.name.lower() for p in S.rglob('*.apk')}
shutil.rmtree(S/'app/GoyaCamera',ignore_errors=True)
required={'mediaprovider.apk','downloadprovider.apk','documentsui.apk','externalstorageprovider.apk','gallery2.apk','jelly.apk','webview.apk','latinime.apk','exactcalculator.apk','deskclock.apk','trebuchet.apk','settings.apk','systemui.apk','camera2.apk','lineagesetupwizard.apk','eleven.apk','recorder.apk','audiofx.apk'}
assert not (required-apps),sorted(required-apps)
# SystemServer only starts UsbService and AppWidgetService when these features are declared.
for n in ('android.hardware.usb.accessory.xml','android.software.app_widgets.xml'):place(R/'src/frameworks/native/data/etc'/n,'etc/permissions/'+n)
# r4: replace the 2017-era root store with a current Mozilla one.
shutil.rmtree(S/'etc/security/cacerts')
for c in sorted((W/'cacerts-r4').iterdir()):place(c,'etc/security/cacerts/'+c.name)
# r4: Bromite 81 SystemWebView replaces the 2016 Chromium 52 build. It keeps the
# com.android.webview package name, and system apps need their native libraries unpacked.
import zipfile
wv=W/'webview-bromite-81/arm_SystemWebView.apk';assert hashlib.sha256(wv.read_bytes()).hexdigest()=='306e7c95ed348e13deb3e247eca4fc9595a29b77452ee54996ab7d7dda25805f'
place(wv,'app/webview/webview.apk')
with zipfile.ZipFile(wv) as z:
 for i in z.infolist():
  if i.filename.startswith('lib/armeabi-v7a/') and i.filename.endswith('.so'):
   rel='app/webview/lib/arm/'+i.filename.rsplit('/',1)[1];(S/rel).parent.mkdir(parents=True,exist_ok=True);(S/rel).write_bytes(z.read(i));os.chmod(S/rel,0o644);overlay[rel]=hashlib.sha256((S/rel).read_bytes()).hexdigest()
# r4: Bluetooth setup that retries a bad saved address and falls back to a stable generated one.
# r7: init does the rest of the hardware setup (init.framework.rc); the audio and camera scripts
# and the storage helper are no longer used.
place(Path(__file__).resolve().parents[1]/'device/samsung/goyawifi/configs/goya-wifi-setup.sh','etc/goya-wifi-setup.sh')
for rel in ('etc/goya-audio-setup.sh','etc/goya-camera-setup.sh','bin/goya_storage_setup'):assert (S/rel).is_file(),rel;(S/rel).unlink()
place(Path(__file__).resolve().parents[1]/'device/samsung/goyawifi/configs/goya-bluetooth-setup.sh','etc/goya-bluetooth-setup.sh')
# Pack the known-good boot template with the full platform properties and services.
b=(W/'full-lineage-rollback/boot-internal.img').read_bytes();assert b[:8]==b'ANDROID!'
k,ka,r,ra,ss,sa,tags,page=struct.unpack_from('<8I',b,8);off=page+((k+page-1)//page)*page
assert hashlib.sha256(b[page:page+k]).hexdigest()=='233e4f8e224cfa776d38c72fc82d1538353f14319c2acc5dfa04b9638576f502'
# r5 kernel: Linux 3.4.113 tree from kernel/source.json (r3 MTP config kept), built into kernel-out-r5.
# r7: SELinux enforcing (androidboot.selinux=enforcing on the built-in command line).
KO=R/'kernel-out-r5';z=(KO/'arch/arm/boot/zImage').read_bytes();assert hashlib.sha256(z).hexdigest()=='4f9d80e358f5418949d987fcca413be288e3049685a1103bf32149091d7ac11c'
# Modules must match the r5 kernel's vermagic.
for m in ('drivers/marvell/graphics/galcore_src/galcore.ko','drivers/marvell/sd8787/wlan_src/mlan.ko','drivers/marvell/sd8787/wlan_src/sd8xxx.ko','drivers/marvell/sd8787/mbtc_src/mbt8xxx.ko','net/netfilter/xt_mark.ko','net/netfilter/xt_connmark.ko','net/netfilter/xt_IDLETIMER.ko','net/netfilter/xt_conntrack.ko'):
 assert (S/'lib/modules'/Path(m).name).is_file(),m;place(KO/m,'lib/modules/'+Path(m).name)
arc=gzip.decompress(b[off:off+r]);q=0;entries={}
while True:
 assert arc[q:q+6]==b'070701'
 f=[int(arc[q+6+i*8:q+14+i*8],16) for i in range(13)];q+=110;n=arc[q:q+f[11]-1].decode();q=(q+f[11]+3)&~3
 d=arc[q:q+f[6]];q=(q+f[6]+3)&~3
 if n=='TRAILER!!!':break
 entries[n]=(f[1],f[2],f[3],d)
# init: same source and product as the template's, plus shell access to sys.powerctl so adb reboot works on user builds
# (r3), and services with an SELinux label start with SELinux disabled (r6, needed for Magisk).
# r7: init checks at runtime whether the kernel has SELinux (selinux=0 on the command line) and
# only then skips policy setup, so the same init boots with SELinux disabled or permissive.
ini=(R/'src/out/target/product/goyawifi-init/root/init').read_bytes();assert hashlib.sha256(ini).hexdigest()=='b0f3b8fa99b95586831f9f70f6009243476f0fcd736909cf3afa3eaa8b7b4e1a'
assert hashlib.sha256(entries['init'][3]).hexdigest()=='ad0633c9e77e23483ce6db96b4b28eb132dff5d9cd82d17cba1ea20d8887248d'
entries['init']=entries['init'][:3]+(ini,)
def get(n):return entries[n][3].decode()
def settext(n,s):m,u,g,_=entries[n];entries[n]=(m,u,g,s.encode())
def props(s):return dict(l.split('=',1) for l in s.splitlines() if '=' in l and not l.lstrip().startswith('#'))
old=props(get('default.prop'));new=props((S/'build.prop').read_text());assert new.get('ro.cm.build.version')=='14.1',new.get('ro.cm.version')
old.update(new);old.update({'ro.product.model':'SM-T110','ro.product.device':'goyawifi','ro.cm.device':'goyawifi','ro.adb.secure':'1','ro.secure':'1','ro.debuggable':'1','ro.build.selinux':'1','ro.goya.full_lineage':'1','ro.goya.internal_install':'1','ro.goya.legacy_egl_queue':'true','ro.goya.no_gpu_color':'true','debug.goya.fb_retire':'true','debug.goya.hwc_full':'false','ro.bt.bdaddr_path':'/data/misc/bluedroid/factory-address','config.disable_bluetooth':'false','persist.sys.usb.config':'mtp,adb','pm.dexopt.install':'speed','pm.dexopt.bg-dexopt':'speed','ro.radio.noril':'true'})
assert all(len(v.encode())<=91 for v in old.values()),[(n,len(v)) for n,v in old.items() if len(v.encode())>91]
settext('default.prop',''.join(f'{k}={v}\n' for k,v in old.items()))
rc=get('init.framework.rc')
sensor_nodes='''on boot
    # AOSP init.rc sets this; without it fork fails for any process with a large private mapping.
    write /proc/sys/vm/overcommit_memory 1
    # The kernel default pins the CPU at its top frequency.
    write /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor interactive
    # Other AOSP init.rc values.
    write /proc/sys/kernel/randomize_va_space 2
    write /proc/sys/vm/mmap_min_addr 32768
    write /proc/sys/net/unix/max_dgram_qlen 600
    write /proc/sys/kernel/sched_tunable_scaling 0
    write /proc/sys/kernel/sched_latency_ns 10000000
    write /proc/sys/kernel/hung_task_timeout_secs 0
    write /proc/sys/vm/min_free_order_shift 4
    write /proc/sys/vm/dirty_expire_centisecs 200
    write /proc/sys/vm/dirty_background_ratio 5
    write /proc/sys/kernel/sysrq 0
    write /proc/sys/kernel/kptr_restrict 2
    write /proc/sys/net/ipv4/conf/all/accept_redirects 0
    write /proc/sys/net/ipv6/conf/all/accept_redirects 0
    write /proc/sys/net/ipv4/ping_group_range "0 2147483647"
    chown system system /sys/class/input/input4/enable
    chmod 0660 /sys/class/input/input4/enable
    chown system system /sys/class/input/input4/poll_delay
    chmod 0660 /sys/class/input/input4/poll_delay
    write /sys/class/input/input4/poll_delay 66

'''
assert 'sys/class/input/input4/enable' not in rc
U='/sys/class/android_usb/android0/'
usb_rc='''on property:goyawifi.framework.ready=1
    # The 156 MHz floor drops the GPU mid-animation and caused most launcher jank.
    write /sys/devices/platform/galcore/gpu/gpu0/gpufreq/scaling_min_freq 312000
    setprop sys.usb.config ${persist.sys.usb.config}

on property:sys.usb.config=none
    stop adbd
    write '''+U+'''enable 0
    setprop sys.usb.state ${sys.usb.config}

'''
# Stock T110 IDs: 6860 for MTP and 6866 for PTP. ADB-only keeps 6860, which this tablet already enumerates with.
for cfg,pid in (('adb','6860'),('mtp','6860'),('mtp,adb','6860'),('ptp','6866'),('ptp,adb','6866')):
 usb_rc+=''.join(l+'\n' for l in ('on property:sys.usb.config='+cfg,'    write '+U+'enable 0','    write '+U+'idVendor 04e8','    write '+U+'idProduct '+pid,'    write '+U+'functions ${sys.usb.config}','    write '+U+'enable 1')+(('    start adbd',) if 'adb' in cfg else ())+('    setprop sys.usb.state ${sys.usb.config}','')) 
assert 'sys.usb.config=' not in rc
rc=sensor_nodes+usb_rc+rc
ue=get('ueventd.rc');assert 'mtp_usb' not in ue
# r4: mount microSD through vold. The encryptable flag marks it adoptable, which makes it visible to apps.
sd_entry='/devices/platform/sdhci-pxav3.0/mmc_host* auto auto defaults voldmanaged=sdcard1:auto,encryptable=userdata\n'
for n in ('fstab.pxa988','fstab.unknown'):
 f=get(n);assert 'voldmanaged' not in f;settext(n,f.rstrip()+'\n'+sd_entry)
# r6: /dev/fuse 0666 as in AOSP ueventd.rc; MTP's document provider mounts appfuse through it.
settext('ueventd.rc',ue.replace('/dev/android_adb 0660','/dev/mtp_usb 0660 root mtp\n/dev/usb_accessory 0660 root usb\n/dev/fuse 0666 root root\n/dev/android_adb 0660',1))
ir=get('init.rc');assert 'iProduct goyawifi-Nougat-init' in ir
ir=ir.replace('iProduct goyawifi-Nougat-init','iProduct SM-T110',1)
# r7: SELinux domains for the ramdisk services, as in AOSP
# init.rc; the boot scripts get goya_setup (device/samsung/goyawifi/sepolicy).
for svc,label in (('service ueventd /sbin/ueventd\n','ueventd'),('service adbd /sbin/adbd\n','adbd'),
                  ('service internalsetup /sbin/busybox sh /sbin/internal-setup.sh\n','goya_setup')):
 assert ir.count(svc)==1,svc;ir=ir.replace(svc,svc+'    seclabel u:r:'+label+':s0\n',1)
# r7: the ramdisk's diagnostic script only repeated init.rc's chmods; drop it.
for a in ('    start diagsetup\n','service diagsetup /sbin/busybox sh /sbin/diag-setup.sh\n    class core\n    user root\n    group root\n    disabled\n    oneshot\n\n'):
 assert ir.count(a)==1,a;ir=ir.replace(a,'',1)
del entries['sbin/diag-setup.sh']
settext('init.rc',ir)
# r7: healthd lives in the ramdisk, as in AOSP: SELinux only lets it start from there.
assert 'sbin/healthd' not in entries
entries['sbin/healthd']=(0o100750,0,0,(W/'framework-runtime/sbin/healthd').read_bytes())
rc=rc.replace('service media /system/bin/mediaserver\n', 'service media /system/bin/mediaserver\n    setenv LD_PRELOAD /system/lib/libshim_goyawifi_binder.so\n', 1)
for name,user,groups in [('mediaextractor','mediaex','drmrpc mediadrm'),('mediacodec','mediacodec','camera drmrpc mediadrm'),('drmserver','drm','drmrpc mediadrm')]:
 assert (S/'bin'/name).is_file(),name
 assert not re.search(r'^service '+name+r'\b',rc,re.M)
 rc=rc.replace('    start media\n',f'    start {name}\n    start media\n',1)
 rc+=f'\nservice {name} /system/bin/{name}\n    class main\n    user {user}\n    group {groups}\n    disabled\n'
# r7: boot setup in init, as in AOSP. internal-setup.sh used to mount the partitions, prepare /data
# and /mnt, load modules and set device permissions; with SELinux enabled only init may do that
# (Android 7 neverallow rules), so init does it now and the script keeps only what needs a shell:
# off-mode charging, and loading the Wi-Fi and Bluetooth drivers with this tablet's MAC addresses.
# The script can start before ueventd creates /dev/kmsg: wait for the device (up to 5 s) and never
# create a regular file in its place.
KMSG_EXEC=('for i in $(/sbin/busybox seq 1 50); do\n    [ -c /dev/kmsg ] && break\n    /sbin/busybox sleep 0.1\ndone\n'
           'if [ -c /dev/kmsg ]; then exec >/dev/kmsg 2>&1; else exec >/dev/null 2>&1; fi\n')
setup=('#!/sbin/busybox sh\n'
       '# Hardware setup that needs a shell; init does the rest (init.framework.rc). Output goes to the kernel log.\n'
       +KMSG_EXEC+
       'T=/system/bin/toybox\n'
       'echo INTERNAL_SETUP_START\n'
       '# Off-mode charging: the bootloader reports a plug-in while powered off.\n'
       'if /sbin/busybox grep -q lpcharge=1 /proc/cmdline; then\n'
       '    echo OFF_MODE_CHARGING\n'
       '    $T setprop goyawifi.charger 1\n'
       '    exit 0\n'
       'fi\n'
       'if /system/bin/sh /system/etc/goya-wifi-setup.sh; then echo WIFI_SETUP_READY; else echo WIFI_SETUP_FAILED; fi\n'
       'if /system/bin/sh /system/etc/goya-bluetooth-setup.sh; then echo BLUETOOTH_SETUP_READY; else echo BLUETOOTH_SETUP_FAILED; fi\n'
       'echo INTERNAL_SETUP_READY\n'
       '$T setprop goyawifi.runtime.ready 1\n'
       '/sbin/busybox sleep 2\n'
       '$T setprop goyawifi.framework.ready 1\n')

DATA_DIRS=[  # path, mode, owner, group: what internal-setup.sh and the hardware scripts created
 ('/data/system','0775','system','system'),('/data/system/users','0775','system','system'),('/data/system/users/0','0775','system','system'),
 ('/data/system_ce','0770','system','system'),('/data/system_de','0770','system','system'),
 ('/data/system_ce/0','0771','system','system'),('/data/system_de/0','0771','system','system'),
 ('/data/misc_ce','01771','system','misc'),('/data/misc_de','01771','system','misc'),('/data/misc','0771','system','misc'),
 ('/data/misc/profiles','0775','system','system'),('/data/misc/profiles/cur','0771','system','system'),
 ('/data/misc/profiles/cur/0','0771','system','system'),('/data/misc/profiles/ref','0770','system','system'),
 ('/data/misc/keystore','0700','keystore','keystore'),('/data/misc/keychain','0771','system','system'),
 ('/data/misc/user','0700','root','root'),('/data/misc/gatekeeper','0700','system','system'),
 ('/data/misc/media','0770','media','media'),('/data/misc/audioserver','0770','audioserver','audio'),
 ('/data/misc/mediadrm','0770','mediadrm','mediadrm'),('/data/misc/shared_relro','0771','shared_relro','shared_relro'),
 ('/data/misc/adb','02750','system','shell'),('/data/misc/net','0750','root','shell'),
 ('/data/misc/wifi','0770','wifi','system'),('/data/misc/wifi/sockets','0771','wifi','wifi'),
 ('/data/misc/bluedroid','0770','bluetooth','bluetooth'),('/data/misc/bluetooth','0770','bluetooth','bluetooth'),
 ('/data/misc/bluetooth/logs','0770','bluetooth','bluetooth'),
 ('/data/app','0771','system','system'),('/data/app-private','0771','system','system'),('/data/app-asec','0700','root','root'),
 ('/data/app-lib','0771','system','system'),('/data/cache','0771','system','cache'),
 ('/data/dalvik-cache','0771','root','root'),('/data/dalvik-cache/arm','0771','root','root'),
 ('/data/resource-cache','0771','system','system'),('/data/user','0711','system','system'),
 ('/data/user_de','0711','system','system'),('/data/user_de/0','0771','system','system'),('/data/data','0771','system','system'),
 ('/data/local','0751','root','root'),('/data/local/tmp','0771','shell','shell'),('/data/anr','0775','system','system'),
 ('/data/tombstones','0771','system','system'),('/data/media','0770','media_rw','media_rw'),('/data/media/0','0770','media_rw','media_rw'),
 ('/data/unencrypted','0700','root','root'),('/data/property','0700','root','root'),('/data/drm','0770','drm','drm'),
 ('/data/system/gps','0770','system','system'),('/data/system/gps/mrvlgps','0770','system','system')]
MNT_DIRS=[('/mnt/secure','0700','root','root'),('/mnt/secure/asec','0700','root','root'),('/mnt/asec','0755','root','system'),
 ('/mnt/obb','0755','root','system'),('/mnt/media_rw','0750','root','media_rw'),('/mnt/user','0755','root','root'),
 ('/mnt/user/0','0755','root','root'),('/mnt/appfuse','0711','root','root'),('/mnt/runtime','0700','root','root'),
 ('/mnt/runtime/default','0755','root','root'),('/mnt/runtime/default/self','0755','root','root'),
 ('/mnt/runtime/read','0755','root','root'),('/mnt/runtime/read/self','0755','root','root'),
 ('/mnt/runtime/write','0755','root','root'),('/mnt/runtime/write/self','0755','root','root')]
mk=lambda dirs:[f'    mkdir {p} {m} {o} {g}' for p,m,o,g in dirs]
boot_rc=NL.join(['','# Storage and device setup, as AOSP init.rc does it.','on init',
 '    mkdir /efs 0771 system system',
 '    mkdir /cache 0770 system cache',
 '    mount tmpfs tmpfs /cache nosuid nodev mode=0770,uid=1000,gid=2001,size=16m',
 '    mkdir /mnt 0755 root system',
 '    mount tmpfs tmpfs /mnt mode=0755,uid=0,gid=1000']+mk(MNT_DIRS)+[
 '    symlink /storage/self/primary /mnt/sdcard',
 '    symlink /mnt/user/0/primary /mnt/runtime/default/self/primary',
 '    mkdir /storage 0751 root sdcard_r',
 '    # Mount shared so changes propagate into app namespaces, and the default storage view on /storage.',
 '    mount rootfs rootfs / shared rec',
 '    mount none /mnt/runtime/default /storage slave bind rec',
 '','# init runs charger instead of late-init when the bootloader passes androidboot.mode=charger.',
 'on charger','    mount ext4 /dev/block/mmcblk0p15 /system wait ro noatime',
 '','on late-init',
 '    mount ext4 /dev/block/mmcblk0p15 /system wait ro noatime',
 '    mount ext4 /dev/block/mmcblk0p16 /data wait nosuid nodev noatime user_xattr',
 '    chown system system /data','    chmod 0771 /data']+mk(DATA_DIRS)+[
 '    symlink /data/data /data/user/0',
 '    # Lock the Wi-Fi and Bluetooth HALs share (SD8777 combo chip).',
 '    write /data/misc/goya-radio.lock 0','    chown system bluetooth /data/misc/goya-radio.lock','    chmod 0660 /data/misc/goya-radio.lock',
 '    # This tablet\'s Wi-Fi and Bluetooth addresses, from the EFS partition (mounted read-only, without journal replay).',
 '    mount ext4 /dev/block/mmcblk0p4 /efs ro noload',
 '    copy /efs/wifi/.mac.info /data/misc/wifi/efs-mac-address',
 '    copy /efs/bluetooth/bt_addr /data/misc/bluedroid/efs-bt-address',
 '    umount /efs',
 '    # Left by the first Wi-Fi bring-up; Nougat uses the global control socket.',
 '    rm /data/system/wpa_supplicant/wlan0','    rmdir /data/system/wpa_supplicant',
 '    insmod /system/lib/modules/galcore.ko',
 '    wait /dev/graphics/galcore 15']+[f'    insmod /system/lib/modules/{m}.ko' for m in ('xt_mark','xt_connmark','xt_IDLETIMER','xt_conntrack')]+[
 '','on boot',
 '    setprop sys.usb.state adb','    setprop wifi.interface wlan0',
 '    # zram swap (fstab) and the deadline I/O scheduler.',
 '    swapon_all /fstab.pxa988','    write /proc/sys/vm/swappiness 100',
 '    write /sys/block/mmcblk0/queue/scheduler deadline',
 '    # Audio: AP is SSP master, codec slave (stock board configuration).',
 '    write /proc/driver/ssp_master 1','    write /proc/driver/gssp_master 1',
 '    chown system wakelock /sys/power/wake_lock','    chown system wakelock /sys/power/wake_unlock',
 '    chmod 0660 /sys/power/wake_lock','    chmod 0660 /sys/power/wake_unlock',
 '    chown system system /sys/power/state','    chmod 0660 /sys/power/state',
 '    chown system system /sys/power/wakeup_count','    chmod 0660 /sys/power/wakeup_count',
 '    chown system system /proc/driver/sirf','    chmod 0660 /proc/driver/sirf',
 '    chown system system /sys/class/backlight/panel/brightness','    chmod 0660 /sys/class/backlight/panel/brightness',
 '    chown system system /sys/class/rfkill/rfkill0/state','    chmod 0660 /sys/class/rfkill/rfkill0/state',
 '    chown root net_bw_acct /proc/net/xt_qtaguid/ctrl','    chown root net_bw_stats /proc/net/xt_qtaguid/stats']+[
 f'    chown system system /sys/kernel/ipv4/tcp_{d}mem_{k}' for d in 'rw' for k in ('min','def','max')]+[
 '','# Off-mode charging (internal-setup.sh sees lpcharge=1).',
 'service charger /sbin/healthd -c','    seclabel u:r:healthd:s0','    group root system wakelock','    disabled','',
 'on property:goyawifi.charger=1','    start charger',''])
assert 'service charger' not in rc
rc+=boot_rc
# Device node permissions that the scripts used to set, as ueventd.rc entries.
UEVENT_EXTRA=('/dev/binder 0666 root root\n/dev/ashmem 0666 root root\n/dev/graphics/galcore 0666 root root\n'
 '/dev/graphics/fb0 0660 root graphics\n/dev/alarm 0660 system system\n/dev/input/event* 0660 root input\n'
 '/dev/snd/* 0660 root audio\n/dev/video0 0660 cameraserver camera\n/dev/ion 0660 mediacodec graphics\n'
 '/dev/uio0 0660 mediacodec mediacodec\n/dev/ttyS2 0660 system system\n/dev/xt_qtaguid 0644 root root\n')
# zram swap for swapon_all.
ZRAM_FSTAB='/dev/block/zram0 none swap defaults zramsize=268435456\n'
settext('ueventd.rc',get('ueventd.rc').rstrip('\n')+'\n'+UEVENT_EXTRA)
for n in ('fstab.pxa988','fstab.unknown'):settext(n,get(n)+ZRAM_FSTAB)
for d in ('res','res/images','res/images/charger'):entries[d]=(0o40755,0,0,b'')
for n in ('battery_scale.png','battery_fail.png'):entries['res/images/charger/'+n]=(0o100644,0,0,(W/'charger-res'/n).read_bytes())
# r7: LineageOS's charger (healthd_board_cm) draws its own battery image and percentage font;
# without them off-mode charging showed a black screen.
entries['res/images/charger/cm_battery_scale.png']=(0o100644,0,0,(W/'charger-res/cm_battery_scale.png').read_bytes())
entries['res/images/font_log.png']=(0o100644,0,0,(W/'charger-res/font_log.png').read_bytes())
old_hdr=("# RAM-only framework bring-up. Services stay disabled until files, permissions"+NL
         +"# and volatile data directories have been staged and checked through root ADB."+NL+"on init"+NL)
assert rc.count(old_hdr)==1
rc=rc.replace(old_hdr,"# Core services start once internal-setup.sh has prepared storage and devices."+NL+"on init"+NL
    +"    # RLIMIT_NICE 40, as in AOSP init.rc, so apps can raise thread priority."+NL+"    setrlimit 13 40 40"+NL
    # r6: the Marvell gralloc HAL needs the binder shim. Services get it through LD_PRELOAD;
    # this makes the linker add it for any process that loads gralloc (adb shell screencap crashed).
    +"    export LD_SHIM_LIBS /system/lib/hw/gralloc.mrvl.so|libshim_goyawifi_binder.so"+NL
    # r6: debugfs, as vendor init scripts mount it, and the AOSP /d link. Battery stats read
    # kernel wakelocks from /d/wakeup_sources, and tracing writes to its trace_marker.
    +"    mount debugfs debugfs /sys/kernel/debug"+NL
    +"    chmod 0755 /sys/kernel/debug"+NL
    +"    symlink /sys/kernel/debug /d"+NL
    # r6: per-app process groups, as in AOSP init.rc, so Android can kill an app together
    # with every process it started. The kernel has cgroups for cpuacct only: Android 7.1
    # no longer uses the cpu cgroup, and cpusets lose CPUs on hotplug in this kernel.
    +"    mkdir /acct"+NL
    +"    mount cgroup none /acct cpuacct"+NL
    +"    mkdir /acct/uid"+NL,1)
# LineageOS root (addonsu): this init does not read /system/etc/init, so the su
# daemon from superuser.rc lives here. It runs only when /system/xbin/su exists and
# Root access is set to Apps or Apps and ADB in Developer options.
su_rc=NL.join(['','service su_daemon /system/xbin/su --daemon','    user root','    group root','    disabled','',
    'on property:persist.sys.root_access=0','    stop su_daemon','',
    'on property:persist.sys.root_access=2','    stop su_daemon','',
    'on property:persist.sys.root_access=1','    start su_daemon','',
    'on property:persist.sys.root_access=3','    start su_daemon',''])
assert 'su_daemon' not in rc
rc=rc+su_rc
# r7: Magisk support with SELinux enabled. This rc starts its services one by one, so the
# late_start class (Magisk's service.d and module service scripts) needs starting, as AOSP
# does on nonencrypted. Magisk runs its boot-complete and zygote-restart stages with a plain
# init exec, which Android 7 policy forbids (init may not run system_file without a domain
# change); run them as services in Magisk's own domain instead. Without Magisk installed there
# is no /sbin/magisk and these do nothing.
assert 'late_start' not in rc and 'goya_magisk' not in rc
rc+=NL.join(['','on nonencrypted','    class_start late_start','',
    'service goya_magisk_bc /sbin/magisk --boot-complete','    user root','    seclabel u:r:magisk:s0','    disabled','    oneshot','',
    'service goya_magisk_zr /sbin/magisk --zygote-restart','    user root','    seclabel u:r:magisk:s0','    disabled','    oneshot','',
    'on property:sys.boot_completed=1','    start goya_magisk_bc','',
    'on property:init.svc.zygote=restarting','    start goya_magisk_zr',''])
# r6: fire the standard boot triggers at the matching points of this boot sequence, so
# rc hooks that rely on them (Magisk's post-fs-data and late-start steps) run.
# r7: label /data for SELinux before any service starts (AOSP does it at post-fs-data). It does
# nothing while SELinux is disabled, and only relabels files whose labels are out of date.
a=NL.join(['on property:goyawifi.runtime.ready=1','    load_persist_props',''])
assert rc.count(a)==1;rc=rc.replace(a,NL.join(['on property:goyawifi.runtime.ready=1','    restorecon_recursive /data',
    # Label the vsync file, which the framebuffer driver creates after ueventd's coldboot.
    '    restorecon_recursive /mnt','    restorecon_recursive /storage','    restorecon_recursive /cache',
    '    restorecon /sys/devices/platform/pxa168-fb.0/vsync',
    '    trigger post-fs-data','    load_persist_props','']),1)
# r7: healthd from the ramdisk with its SELinux domain; the first-boot script gets goya_setup.
a='service healthd /system/bin/healthd\n'
assert rc.count(a)==1;rc=rc.replace(a,'service healthd /sbin/healthd\n    seclabel u:r:healthd:s0\n',1)
a='service goyafirstboot /sbin/busybox sh /sbin/internal-firstboot.sh\n'
assert rc.count(a)==1;rc=rc.replace(a,a+'    seclabel u:r:goya_setup:s0\n',1)
a=NL.join(['on property:goyawifi.framework.ready=1','    start bootanim',''])
assert rc.count(a)==1;rc=rc.replace(a,NL.join(['on property:goyawifi.framework.ready=1','    trigger nonencrypted','    start bootanim','']),1)
settext('sbin/internal-setup.sh',setup);settext('init.framework.rc',rc)
# First-boot script. r5: the bring-up version marked setup complete, set a 10-minute screen
# timeout and forced the launcher, which skipped or broke the setup wizard; only the one-time
# precompile of the UI apps is kept. r6: it also disables Settings screens that need a modem
# (they crash on this Wi-Fi-only tablet). r7: it uses only native tools, which SELinux allows for
# goya_setup (pm starts a Java runtime): cmd package compile, and the package service's
# setComponentEnabledSetting (IPackageManager transaction 86 in 7.1) called with service call.
# r7: it compiles every app ahead of time, not only the UI apps. Android leaves most system apps
# interpreted until its background job compiles them, which needs the tablet idle and charging and
# rarely happens; compiled apps start about 20% faster (2.5 minutes and about 90 MB once). It runs
# once per build (the marker holds ro.build.date.utc), since an update replaces the compiled code.
# The marker is a persistent property; r6 and older left a file in /data/system.
assert 'cmd package compile -m speed' in get('sbin/internal-firstboot.sh')
fb=('#!/sbin/busybox sh\n'+KMSG_EXEC+
 'T=/system/bin/toybox\n'
 'BUILD=$(/system/bin/getprop ro.build.date.utc)\n'
 '[ "$(/system/bin/getprop persist.goyawifi.provisioned)" != "$BUILD" ] || exit 0\n'
 '/system/bin/cmd package compile -m speed -a </dev/null >/dev/null 2>&1\n'
 'for c in RadioInfo BandMode CarrierSelection DateTimeSettingsSetupWizard Settings\\$ApnSettingsActivity \\\n'
 '         Settings\\$ApnEditorActivity Settings\\$IccLockSettingsActivity Settings\\$ImeiInformationActivity sim.SimDialogActivity; do\n'
 '    # COMPONENT_ENABLED_STATE_DISABLED (2), no flags, user 0.\n'
 '    /system/bin/service call package 86 i32 1 s16 com.android.settings s16 "com.android.settings.$c" i32 2 i32 0 i32 0 >/dev/null\n'
 'done\n'
 '$T setprop persist.goyawifi.provisioned "$BUILD"\n'
 'echo GOYA_FIRSTBOOT_DONE\n')
settext('sbin/internal-firstboot.sh',fb)
for cp in ('BOOTCLASSPATH','SYSTEMSERVERCLASSPATH'):
 for j in re.search(r'^    export '+cp+r' (.*)$',rc,re.M)[1].split(':'):assert (S/j.removeprefix('/system/')).is_file(),j
for p in re.findall(r'^service \S+ (/system/\S+)',rc,re.M):assert p=='/system/xbin/su' or (S/p.removeprefix('/system/')).is_file(),p
# r7: the device SELinux policy (device/samsung/goyawifi/sepolicy), loaded by init and enforced.
sp=(P/'root/sepolicy').read_bytes();assert hashlib.sha256(sp).hexdigest()=='924de9bfc9e239d327a1d6c7f3d357e221fa958220795534c98c591ca47b4251'
assert 'sepolicy' not in entries
entries['sepolicy']=(0o100644,0,0,sp)
# r7: the context files from the same build as /sepolicy (the template ramdisk carries older
# ones): file labels (also used to label system.ext4), property, app and service contexts.
for n in ('file_contexts.bin','property_contexts','seapp_contexts','service_contexts'):
 entries[n]=(0o100644,0,0,(P/'root'/n).read_bytes())
cpio=bytearray()
for i,(n,(m,u,g,d)) in enumerate(list(entries.items())+[('TRAILER!!!',(0,0,0,b''))],1):
 name=n.encode()+b'\0';f=[i,m,u,g,2 if m&0o170000==0o040000 else 1,0,len(d),0,0,0,0,len(name),0]
 cpio+=b'070701'+''.join(f'{v:08x}' for v in f).encode()+name;cpio+=bytes(-len(cpio)%4);cpio+=d;cpio+=bytes(-len(cpio)%4)
# r6 kernel boots any ramdisk size, so the header carries the real size (standard boot
# image; Magisk and other tools can unpack it). r5 and older padded it to a fixed span.
cpio+=bytes(-len(cpio)%512);rd=gzip.compress(cpio,compresslevel=9,mtime=0);r=len(rd)
header=bytearray(b[:page]);struct.pack_into('<I',header,8,len(z));struct.pack_into('<I',header,16,r);header[48:64]=b'goyawifi'.ljust(16,bytes(1));header[576:608]=hashlib.sha1(z+struct.pack('<I',len(z))+rd+struct.pack('<I',r)+struct.pack('<I',0)).digest().ljust(32,b'\0')
boot=bytes(header)+z+bytes(-len(z)%page)+rd+bytes(-len(rd)%page)
assert len(boot)<16777216
(O/'boot-lineage.img').write_bytes(boot);(O/'kernel-partition.img').write_bytes(boot.ljust(16777216,b'\0'));(O/'init.framework.rc').write_text(rc);(O/'internal-setup.sh').write_text(setup)
# Audit runtime ELF architecture and dependency names without mutating the source tree.
elfs=[];provided={p.name for p in S.rglob('*') if p.is_file()};missing=[]
for p in sorted(S.rglob('*')):
 if not p.is_file() or p.is_symlink():continue
 with p.open('rb')as f:h=f.read(20)
 if h[:4]!=b'\x7fELF':continue
 assert h[4]==1 and struct.unpack_from('<H',h,18)[0]==40,p
 needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',subprocess.check_output(['readelf','-dW',str(p)],text=True));elfs.append(p.relative_to(S).as_posix())
 missing.extend((elfs[-1],n) for n in needed if Path(n).name not in provided)
assert not missing,missing
report=dict(lineage_version=new['ro.cm.version'],kernel_sha256=hashlib.sha256(z).hexdigest(),boot_sha256=hashlib.sha256(boot).hexdigest(),kernel_partition_sha256=hashlib.sha256((O/'kernel-partition.img').read_bytes()).hexdigest(),ramdisk_span=r,apps=sorted(apps),arm_elfs=len(elfs),device_overlay=overlay,system_files=sum(p.is_file() for p in S.rglob('*')))
(O/'assembly.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k not in ('apps','device_overlay')},indent=2))
