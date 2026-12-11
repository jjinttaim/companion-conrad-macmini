#!/usr/bin/env bash
# 라즈베리파이판 설치를 버리는 컨테이너 안에서 다시 해 보는 순서 (2026-12-10).
# 2026-12-09 기록(container_install.log)과 같은 순서입니다. 컨테이너에는 systemd 가 없어서
# 서비스 파일이 하는 일(역할마다 다른 사용자로 프로세스 띄우기, /run/companion 만들기)은 같은 사용자와 같은 명령으로 손으로 합니다.
set -u
export LANG=C.UTF-8 LC_ALL=C.UTF-8 PATH=/harness/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
PY=/opt/companion/venv/bin/python
CFG=/etc/companion/config.yaml
SOCK=/run/companion/bus.sock
step() { printf '\n########## %s\n' "$*"; }
sub()  { printf -- '--- %s\n' "$*"; }
perm() { stat -c '%a %U:%G %n' "$@"; }

mkdir -p /harness/bin /tmp/logs
install -m 755 /harness-ro/systemctl /harness/bin/systemctl
: > /tmp/systemctl.log
useradd -m teamop

step "0. Where this runs"
. /etc/os-release; echo "$PRETTY_NAME, $(python3 --version), no network, no systemd (a stand-in systemctl that only writes a record)"
ls -d /etc/modules-load.d /etc/sysctl.d /etc/systemd/system
install -d -m 755 /etc/modules-load.d
echo "(this image has no /etc/modules-load.d. Raspberry Pi OS has it, so it was made by hand here. Without it setup_pi.sh stops at its step 6.)"

step "A. Install script, first run (operator: teamop)"
SUDO_USER=teamop bash /src/deploy/setup_pi.sh --skip-packages > /tmp/setup1.log 2>&1
echo "setup exit=$?"
tail -24 /tmp/setup1.log

step "B. Python packages installed without internet (wheels fetched beforehand)"
/opt/companion/venv/bin/pip install -q --no-index --find-links /wheels -r /opt/companion/pi/requirements.txt > /tmp/pip.log 2>&1
echo "pip exit=$?"
$PY -c 'import numpy, starlette, uvicorn, anthropic, cryptography, yaml, serial
print("imports ok", numpy.__version__, starlette.__version__, uvicorn.__version__, anthropic.__version__, cryptography.__version__)'

step "C. What the install made"
getent passwd companion-hub companion-exec companion-audit companion-screen | awk -F: '{print $1":"$4":"$6":"$7}'
id companion-hub; id teamop
perm /opt/companion /opt/companion/pi /opt/companion/pi/companion/hub.py /etc/companion $CFG /etc/companion/exec.env /etc/companion/audit.env \
     /var/lib/companion /var/lib/companion/hub /var/lib/companion/audit
ls /etc/systemd/system | grep companion
cat /etc/modules-load.d/companion.conf /etc/sysctl.d/90-companion.conf
diff /src/pi/config.example.yaml $CFG
find /opt/companion -name .pytest_cache -o -name 'test_fake' -o -name 'test_core' -o -name judge_sim | head
echo "(empty above means no test leftovers and no built test programs were copied)"
ls -d /opt/companion/deploy/macos /opt/companion/deploy/router
echo "(the Mac mini edition's folders are copied along with the rest; nothing in them runs on a Raspberry Pi)"

step "D. Install script, second run (safe to repeat, keeps the edited settings)"
sed -i 's/^ANTHROPIC_API_KEY=.*/ANTHROPIC_API_KEY=placeholder-not-a-key/' /etc/companion/exec.env
echo '# edited-by-the-team marker' >> $CFG
SUDO_USER=teamop bash /src/deploy/setup_pi.sh --skip-packages > /tmp/setup2.log 2>&1
echo "setup2 exit=$?"
grep -c 'edited-by-the-team marker' $CFG
grep ANTHROPIC_API_KEY= /etc/companion/exec.env
perm /etc/companion/exec.env $CFG
grep -n 'already exists' /tmp/setup2.log
$PY -c 'import numpy' && echo "venv kept"

step "E. Switch to test settings (no board and no Home Assistant, so stand-ins; the MACs are made-up values)"
sed -i -e 's/mac: "00:00:00:00:00:0\([1-6]\)"/mac: "02:11:22:33:44:0\1"/' \
       -e '85s/mode: serial /mode: fake   /' \
       -e '116s/enabled: true /enabled: false/' \
       -e '128s/provider: anthropic/provider: scripted /' \
       -e '158s/poll_interval_sec: 60/poll_interval_sec: 5 /' $CFG
grep -n 'mac:\|^  mode:\|^  enabled:\|^  provider:\|^  socket:\|^  users:\|^  source:\|^data_dir\|poll_interval_sec' $CFG
( cd /opt/companion/pi && runuser -u companion-hub -- $PY -m companion check --config $CFG ); echo "check exit=$?"

step "F. Start the four processes by hand in place of systemd (same users and commands as the service files)"
grep -h '^User=\|^ExecStart=' /etc/systemd/system/companion-hub.service /etc/systemd/system/companion-exec.service \
     /etc/systemd/system/companion-audit.service /etc/systemd/system/companion-screen.service
install -d -o companion-hub -g companion -m 750 /run/companion          # RuntimeDirectory=companion, RuntimeDirectoryMode=0750
cd /opt/companion/pi                                                     # WorkingDirectory=
umask 0027                                                               # UMask=0027
envfile() { grep -v '^[[:space:]]*#' "$1" | grep '=' || true; }          # EnvironmentFile=: root 가 읽어서 환경 변수로 넘겨 준다
start() {  # 역할, 사용자, 환경 파일(없으면 -)
  local role=$1 user=$2 file=$3
  (
    if [ "$file" != - ]; then while IFS= read -r line; do export "$line"; done < <(envfile "$file"); fi
    exec runuser -u "$user" -- $PY -m companion "$role" --config $CFG > /tmp/logs/$role.log 2>&1
  ) &
}
start hub companion-hub -
for i in $(seq 1 50); do [ -S $SOCK ] && break; sleep 0.2; done
start audit companion-audit /etc/companion/audit.env
start exec companion-exec /etc/companion/exec.env
start screen companion-screen -
sleep 4
ps -eo user:24,pid,args | sed -n '2,$p' | grep -v 'ps -eo\|grep -v\|sed -n\|cut -c\|sleep' | cut -c1-110

step "G. Install check script"
bash /opt/companion/deploy/check_install.sh > /tmp/check.log 2>&1
echo "check_install exit=$?"
cat /tmp/check.log

step "H. A person (teamop, tool role) speaks and watches"
runuser -u teamop -- $PY -m companion say --config $CFG --wait 5 "Turn on the desk lamp."; echo "say exit=$?"
runuser -u teamop -- $PY tools/role_probe.py --socket $SOCK --role tool
runuser -u teamop -- $PY tools/role_probe.py --socket $SOCK --role exec
runuser -u teamop -- $PY tools/role_probe.py --socket $SOCK --role audit
sub "a new user who is not in the group"
useradd -m stranger
runuser -u stranger -- $PY tools/role_probe.py --socket $SOCK --role tool
runuser -u stranger -- ls /etc/companion
runuser -u stranger -- cat /var/lib/companion/hub/judge_lines.log

step "H2. Judge chip commands sent as the real users (nobody can send approve or restore, only the audit can cut)"
send() { local user=$1; shift; runuser -u "$user" -- env PYTHONPATH=/opt/companion/pi $PY /harness-ro/send_as.py $SOCK "$@"; }
send companion-exec   exec   judge.cmd '{"verb": "approve", "device": "living"}'
send companion-exec   exec   judge.cmd '{"verb": "restore", "device": "living"}'
send companion-exec   audit  judge.cmd '{"verb": "cut", "device": "living"}'
send companion-screen screen judge.cmd '{"verb": "cut", "device": "living"}'
send teamop           tool   judge.cmd '{"verb": "cut", "device": "living"}'
send teamop           tool   exec.intent '{"device": "living", "action": "remote_view"}'
send companion-exec   exec   audit.verdict '{"device": "living", "verdict": "normal"}'
send companion-audit  audit  judge.cmd '{"verb": "cut", "device": "door", "reason": "container_test"}'
wc -l < /var/lib/companion/hub/cases.jsonl
ls /var/lib/companion/hub

step "I. Files written by each role"
ls -la /var/lib/companion/audit /var/lib/companion/hub | sed 's/ [A-Z][a-z][a-z] [ 0-9][0-9] [0-9:]\{5\} / DATE /'
sub "the executive tries to write in the audit folder, the audit in the hub folder"
runuser -u companion-exec -- touch /var/lib/companion/audit/x
runuser -u companion-audit -- touch /var/lib/companion/hub/x
runuser -u companion-exec -- touch /opt/companion/pi/companion/x
runuser -u companion-exec -- cat /etc/companion/audit.env

step "K. Experiment helper script (no systemd here, so with the stand-in systemctl that only writes a record)"
: > /tmp/systemctl.log
D=/run/systemd/system/companion-audit.service.d
sub "wrong option (nothing may be written)"
bash /opt/companion/deploy/audit_experiment.sh on --standin number=sleepy; echo "exit=$?"
ls $D
sub "dry-run"
bash /opt/companion/deploy/audit_experiment.sh --dry-run on --standin llm_a=normal --standin number=blind; echo "exit=$?"
ls $D
sub "on"
bash /opt/companion/deploy/audit_experiment.sh on --standin llm_a=normal --standin number=blind; echo "exit=$?"
perm $D/experiment.conf
cat $D/experiment.conf
sub "is the command in the drop-in accepted as it is by the installed Python (as the audit service user, for 3 s)"
cmd=$(sed -n 's/^ExecStart=\(..*\)$/\1/p' $D/experiment.conf)
timeout 3 runuser -u companion-audit -- $cmd > /tmp/logs/standin.log 2>&1
echo "standin audit exit=$? (124 = ran for 3 s and was stopped by the time limit)"
cat /tmp/logs/standin.log
sub "status"
bash /opt/companion/deploy/audit_experiment.sh status
sub "install check while the drop-in is applied"
bash /opt/companion/deploy/check_install.sh > /tmp/check2.log 2>&1; echo "check exit=$?"
sed -n '/^== 9/,$p' /tmp/check2.log
sub "off"
bash /opt/companion/deploy/audit_experiment.sh off; echo "exit=$?"
ls $D
cat /tmp/systemctl.log
bash /opt/companion/deploy/check_install.sh > /tmp/check3.log 2>&1
sed -n '/^== 9/,$p' /tmp/check3.log

step "J. Shut down"
for u in companion-screen companion-exec companion-audit companion-hub; do pkill -TERM -u $u; done
sleep 2
ps -eo user:24,pid,args | sed -n '2,$p' | grep -v 'ps -eo\|grep -v\|sed -n\|cut -c\|sleep' | cut -c1-110
echo "(only this script's own shell above means no process is left)"
ls -la /run/companion | sed 's/ [A-Z][a-z][a-z] [ 0-9][0-9] [0-9:]\{5\} / DATE /'
for r in hub audit exec screen; do sub "$r.log (last 6 lines)"; tail -6 /tmp/logs/$r.log; done
