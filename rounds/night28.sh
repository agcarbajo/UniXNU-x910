#!/bin/zsh
# Chain 28: addon app22 (rot-user: helper with 'orient' and com.apple.backboardd.setDeviceOrientation; rot-etc script; backboardd with
# CA_MAIN_DISPLAY_ORIENTATION=1) once app21 is built. The round itself is started by hand in the hold window after bl8 (rot1.sh).
P=~/x910-build/27/x910-payload
until /usr/bin/grep -q 'ADDON-app21' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/b83290s7v.output 2>/dev/null; do sleep 20; done
cd $P && export PATH=~/x910-build/27/bin27:~/x910-build/27/bin:$PATH
X910_JOB_ENV='{"com.apple.backboardd": {"CA_MAIN_DISPLAY_ORIENTATION": "1"}}' python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg rot-user metal1/kernel.macho.gpuaddon metal1/kernel.macho.trustcache app22 apps app1-apps etc/x910 rot-etc fw adsp1/fwdir audio audio1-stage progressui logo1/stage > rounds/addon-app22.log 2>&1; echo "ADDON-app22 rc=$?"
/usr/bin/grep -o '"job_environment"[^]]*' rounds/addon-app22.log | head -3
