#!/bin/zsh
# Keeps the tablet charging from the Mac's USB while it sits in TWRP: Samsung's recovery kernel leaves the SM5714 at 100 mA input
# (VBUSCNTL 0x15 = 0x00) and ~109 mA battery current (CHGCNTL2 0x18 = 0x07), less than TWRP draws. Sets 500 mA / 500 mA (the Ubuntu
# port's SDP values) through the charger's own sysfs register node; runtime only, nothing is written to any partition.
# Stop with rounds/STOP-CHARGE-KEEPER.
R=~/x910-build/27/x910-payload/rounds
while [ ! -f $R/STOP-CHARGE-KEEPER ]; do
  if adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q .; then
    regs=$(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell 'cat /sys/class/power_supply/sm5714-charger/data' 2>/dev/null | tr ',' '\n' | grep -E '^ *0x1[58]\[' | tr -d ' \n')
    if [ -n "$regs" ] && [ "$regs" != "0x15[0x10]0x18[0x20]" ]; then
      adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell 'D=/sys/class/power_supply/sm5714-charger/data; echo "0x15 0x10" > $D; echo "0x18 0x20" > $D' 2>/dev/null
      echo "$(date +%H:%M:%S) set 500/500 mA (was $regs) battery $(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell cat /sys/class/power_supply/battery/capacity 2>/dev/null)%"
    fi
  fi
  sleep 30
done
