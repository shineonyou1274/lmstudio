@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo 성적 상담실 새 버전을 확인합니다. (성적 자료는 그대로 둡니다)
echo 성적 상담실 창이 열려 있으면 먼저 닫아 주세요.
%PY% grade_lab\updater.py
pause
