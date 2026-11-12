#!/bin/sh
# SM-X910 local recovery overlay. Serialize device PM callbacks only while
# the packaged ANA38407 cold-boot recovery performs its platform test.
# This does not disable ordinary suspend or change its persistent policy.
set -eu

control=/sys/power/pm_async
[ -r "$control" ] && [ -w "$control" ]
previous=$(cat "$control")
case "$previous" in 0|1) ;; *) exit 1 ;; esac

restore() {
    printf '%s\n' "$previous" > "$control"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo 'SM-X910 panel recovery: using synchronous PM callbacks for this cycle'
printf '0\n' > "$control"
/usr/libexec/ubuntu-gts9u-panel-coldboot-recover
