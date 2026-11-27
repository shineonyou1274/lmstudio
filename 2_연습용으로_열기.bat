@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo 연습용 가상 자료로 성적 상담실을 엽니다. 끝내려면 이 창을 닫으세요.
%PY% grade_lab\app.py --demo
pause
