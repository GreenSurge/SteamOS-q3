#!/system/bin/sh
# Quest OS, root. "check": is everything ready to start SteamOS? "go": put SteamOS's startup into boot_a, restart. SteamOS puts Quest OS's back at once.
H=/data/steamos; B=/dev/block/by-name/boot_a; U=/dev/block/by-name/userdata
no() { echo "NO $*"; exit 1; }
cool() {   # fan full and no fast charging until the battery is at 39 degrees, for 15 minutes at most
  S=${SYS:-/sys}; L=${RUN:-/dev}/q3s-cooling; f=; n=0; c=$S/class/qcom-battery/restrict_chg
  for d in $S/class/thermal/cooling_device*; do [ "$(cat $d/type 2>/dev/null)" = pwm-tach-fan0 ] && f=$d; done
  [ -n "$f" ] && mkdir $L 2>/dev/null || return 0
  trap '' HUP; was=$(cat $c 2>/dev/null); fan=$(cat $f/cur_state); top=$(cat $f/max_state); end=$(($(date +%s) + ${LIMIT:-900}))
  while [ $(date +%s) -lt $end ] && [ "$(cat $S/class/power_supply/battery/temp)" -gt 390 ]; do
    [ ! -e $c ] || echo 1 > $c
    # Quest OS's heat service sets the fan several times a second: only setting it more often gets it to full (measured: 5300 rpm)
    n=0; while [ $((n += 1)) -le 50 ]; do echo $top > $f/cur_state; sleep 0.02; done
  done
  [ -z "$was" ] || echo $was > $c; echo $fan > $f/cur_state; rmdir $L      # Quest OS decides again
}
sum() { sha256sum < "$1" | cut -c1-64; }
start() {   # the start image. With the fan always on full, "auto" in its start line is "full": $at is where, in the first block
  if [ -n "$at" ]; then head -c $at $H/start.img; printf full; tail -c +$((at + 5)) $H/start.img; else cat $H/start.img; fi
}
[ "$(id -u)" = 0 ] || no "The app has no root. Allow it in Magisk."
case "$1 $2" in   # the fan in SteamOS: always on full, or by the heat. The app and the installer ask and set it
  "fan ") [ "$(cat $H/fan 2>/dev/null)" = full ] && echo "FAN full" || echo "FAN auto"; exit 0;;
  "fan full"|"fan auto") echo $2 > $H/fan; sync; echo "OK"; exit 0;;
  fan*) no "fan full or fan auto";;
esac
[ "$1" != cool ] || { ( cool & ) < /dev/null > /dev/null 2>&1; echo "OK"; exit 0; }   # the installer on the PC asks for this
[ "$(getprop ro.boot.slot_suffix)" = _a ] || no "Quest OS runs from its other half after an update. SteamOS has to be set up again with the PC."
if [ "$1" = back ]; then   # from the PC's rescue file: Quest OS's startup returns, but only over SteamOS's
  [ "$(sum $B)" = "$(cat $H/questos.sha)" ] && { echo "OK Quest OS's startup is in place already."; exit 0; }
  dd if=$B bs=4096 count=1 2>/dev/null | grep -q q3s_rootdev=dm-0 || no "The startup is neither SteamOS's nor the known one. Nothing was changed."
  [ "$(sum $H/questos.img)" = "$(cat $H/questos.sha)" ] || no "The copy of Quest OS's startup is damaged."
  for i in 1 2 3; do dd if=$H/questos.img of=$B bs=1048576 conv=fsync 2>/dev/null; sync; echo 3 > /proc/sys/vm/drop_caches; [ "$(sum $B)" = "$(cat $H/questos.sha)" ] && { echo "OK Quest OS's startup is back. You can restart."; exit 0; }; done
  no "Could not put it back. Do not restart. Follow docs/RESCUE.md on the PC."
fi
for f in start.img start.sha questos.img questos.sha q3disk q3setup disk.map disk.img; do [ -e $H/$f ] || no "$f is missing. SteamOS has to be set up again with the PC."; done
[ "$(cat /sys/class/block/$(basename $(readlink -f $B))/size)" = 196608 ] || no "The startup partition has another size."
# the headset's own mark: started well (then it never gives up on this half), not switched off
m=$(dd if=${GPT:-/dev/block/sde} bs=128 skip=72 count=1 2>/dev/null | od -An -v -tx1 | tr -d ' \n')   # boot_a's line in the partition table
case $m in ????????????????????????????????????????????????????????????????865300000000000085b3000000000000????????????[4-7]???62006f006f0074005f00610000000000*) ;; *) no "Quest OS is not marked as started well yet. Wait a minute and try again.";; esac
[ "$(sum $B)" = "$(cat $H/questos.sha)" ] || no "Quest OS's startup has changed (update or Magisk). SteamOS has to be set up again with the PC."
[ "$(sum $H/questos.img)" = "$(cat $H/questos.sha)" ] && [ "$(sum $H/start.img)" = "$(cat $H/start.sha)" ] || no "A startup file is damaged."
$H/q3setup map $H/disk.img 2>/dev/null | cmp -s - $H/disk.map || no "SteamOS's space has moved."
$H/q3disk check $H/disk.map $U > /dev/null 2>&1 || no "SteamOS's space is damaged."
c=$(cat /sys/class/power_supply/battery/capacity); t=$(cat /sys/class/power_supply/battery/temp)
[ "$c" -ge 15 ] || no "The battery is at $c %. Charge it to 15 % first."
if [ "$t" -gt 420 ]; then ( cool & ) < /dev/null > /dev/null 2>&1; no "The headset is too warm ($((t / 10)) C). The fan is on full now. Take it off the charger and try again in a few minutes."; fi
[ "$1" = go ] || { echo "OK Ready. Battery $c %, $((t / 10)) C"; exit 0; }
[ -e $H/armed ] || no "Not switched on yet. Run the installer's last step on the PC."
at=; want=$(cat $H/start.sha)
if [ "$(cat $H/fan 2>/dev/null)" = full ]; then
  line=$(head -c 1580 $H/start.img | tail -c 1536 | tr -d '\000')      # the start line's place in every start image
  case $line in *q3s_fan=auto*) line=${line%%q3s_fan=auto*}; at=$((44 + ${#line} + 8)); want=$(start | sha256sum | cut -c1-64);; esac
  [ "$(start | wc -c)" = "$(wc -c < $H/start.img)" ] || { at=; want=$(cat $H/start.sha); }
fi
start | dd of=$B bs=1048576 conv=fsync 2>/dev/null; sync; echo 3 > /proc/sys/vm/drop_caches
if [ "$(sum $B)" != "$want" ]; then
  for i in 1 2 3; do dd if=$H/questos.img of=$B bs=1048576 conv=fsync 2>/dev/null; sync; echo 3 > /proc/sys/vm/drop_caches; [ "$(sum $B)" = "$(cat $H/questos.sha)" ] && no "Writing failed, Quest OS's startup is back in place."; done
  no "DO NOT RESTART. Writing failed and Quest OS's startup could not be put back. Keep it on and follow docs/RESCUE.md on the PC."
fi
echo "OK Starting SteamOS"; sleep 1; svc power reboot || reboot
