#!/usr/bin/env bash
# 성적 상담실 클라우드 설치 (Ubuntu 22.04 / 24.04 서버 한 대)
#
#   curl -fsSL https://raw.githubusercontent.com/shineonyou1274/for-teachers/main/deploy/setup.sh | sudo bash
#   curl -fsSL .../setup.sh | sudo bash -s -- --domain grade.우리학교.kr     (학교 도메인이 있을 때)
#
# 하는 일
#   1. 파이썬·git·sqlite3·Caddy(https 문지기) 설치
#   2. 프로그램을 /opt/grade-lab 에(안정 버전 main), 성적 자료는 /var/lib/grade-lab/school.db 에
#   3. 성적 상담실을 서버 관리 프로그램(systemd)에 등록: 서버가 켜지면 저절로 켜지고, 꺼지면 다시 켜진다
#   4. https 인증서를 Let's Encrypt에서 저절로 받는다(도메인이 없으면 <서버IP>.sslip.io 주소를 쓴다)
#   5. 매일 새벽 3시 30분 성적 자료를 /var/backups/grade-lab 에 백업(30일치 보관)
#   6. 방화벽: 22(관리), 80·443(웹)만 연다. 성적 상담실 프로그램(8765)은 바깥에서 직접 닿지 않는다
# 여러 번 실행해도 된다(새 버전으로 다시 맞춘다). 성적 자료는 지우지 않는다.
set -euo pipefail

REPO="https://github.com/shineonyou1274/for-teachers.git"
BRANCH="main"
DOMAIN=""
while [ $# -gt 0 ]; do
  case "$1" in
    --domain) DOMAIN="$2"; shift 2 ;;
    --branch) BRANCH="$2"; shift 2 ;;
    *) echo "모르는 옵션: $1"; exit 1 ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then echo "sudo 로 실행해 주세요."; exit 1; fi

APP=/opt/grade-lab
DATA=/var/lib/grade-lab
BACKUP=/var/backups/grade-lab
USER_=gradelab

echo "== 1. 필요한 프로그램 설치"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip git sqlite3 curl ufw \
  debian-keyring debian-archive-keyring apt-transport-https gnupg
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y
  apt-get install -y caddy
fi

echo "== 2. 프로그램 받기 ($BRANCH)"
id "$USER_" >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin "$USER_"
mkdir -p "$DATA" "$BACKUP"
if [ -d "$APP/.git" ]; then
  git -C "$APP" fetch -q origin "$BRANCH" && git -C "$APP" reset -q --hard "origin/$BRANCH"
else
  git clone -q -b "$BRANCH" "$REPO" "$APP"
fi
python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q -r "$APP/grade_lab/requirements.txt"
chown -R "$USER_":"$USER_" "$APP" "$DATA" "$BACKUP"
chmod 750 "$DATA" "$BACKUP"

echo "== 3. 서버 관리 프로그램에 등록"
cat > /etc/systemd/system/grade-lab.service <<UNIT
[Unit]
Description=성적 상담실
After=network.target

[Service]
User=$USER_
WorkingDirectory=$APP
Environment=GRADE_LAB_DB=$DATA/school.db
Environment=GRADE_LAB_CLOUD=1
Environment=GRADE_LAB_PORT=8765
Environment=PYTHONUTF8=1
ExecStart=$APP/.venv/bin/python grade_lab/app.py --cloud --no-browser
Restart=always
RestartSec=3
NoNewPrivileges=true
ProtectSystem=full
PrivateTmp=true
ReadWritePaths=$APP $DATA $BACKUP

[Install]
WantedBy=multi-user.target
UNIT

# 관리자 계정 만들기·임시 비밀번호·백업 명령
cat > /usr/local/bin/grade-lab-admin <<CMD
#!/usr/bin/env bash
# 사용: sudo grade-lab-admin            관리자 계정 만들기
#       sudo grade-lab-admin reset 아이디  임시 비밀번호
#       sudo grade-lab-admin list         계정 목록
cd $APP && exec sudo -u $USER_ env PYTHONUTF8=1 $APP/.venv/bin/python grade_lab/accounts.py "\${@:-admin}" --db $DATA/school.db
CMD
cat > /usr/local/bin/grade-lab-backup <<CMD
#!/usr/bin/env bash
set -e
[ -f $DATA/school.db ] || exit 0
sqlite3 $DATA/school.db ".backup '$BACKUP/school-\$(date +%F).db'"
find $BACKUP -name 'school-*.db' -mtime +30 -delete
CMD
chmod 755 /usr/local/bin/grade-lab-admin /usr/local/bin/grade-lab-backup

cat > /etc/systemd/system/grade-lab-backup.service <<UNIT
[Unit]
Description=성적 상담실 백업
[Service]
Type=oneshot
User=$USER_
ExecStart=/usr/local/bin/grade-lab-backup
UNIT
cat > /etc/systemd/system/grade-lab-backup.timer <<UNIT
[Unit]
Description=성적 상담실 매일 백업
[Timer]
OnCalendar=*-*-* 03:30:00
Persistent=true
[Install]
WantedBy=timers.target
UNIT

echo "== 4. https 문지기(Caddy)"
if [ -z "$DOMAIN" ]; then
  IP=$(curl -fsS https://api.ipify.org || curl -fsS https://ifconfig.me)
  DOMAIN="$(echo "$IP" | tr '.' '-').sslip.io"
fi
cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
	encode gzip
	request_body {
		max_size 45MB
	}
	reverse_proxy 127.0.0.1:8765
}
CADDY

echo "== 5. 방화벽"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null

systemctl daemon-reload
systemctl enable --now grade-lab.service grade-lab-backup.timer
systemctl restart grade-lab.service
systemctl reload caddy || systemctl restart caddy

echo
echo "================================================================"
echo " 설치 끝. 주소: https://$DOMAIN"
echo " 처음 한 번: 관리자 계정 만들기  →  sudo grade-lab-admin"
echo " 상태 보기: systemctl status grade-lab   /  기록: journalctl -u grade-lab -n 50"
echo " 백업 폴더: $BACKUP (매일 03:30, 30일 보관)"
echo "================================================================"
