@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo 교내 공유로 성적 상담실을 엽니다. 다른 선생님은 아래에 나오는 주소로 접속합니다.
echo 이 창을 닫으면 모든 선생님의 접속이 끊깁니다.
%PY% grade_lab\app.py --share --no-browser
pause
