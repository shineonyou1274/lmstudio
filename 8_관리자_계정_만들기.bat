@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo 관리자 계정(정보부장 등)을 만듭니다. 처음 한 번만 하면 됩니다.
%PY% grade_lab\accounts.py admin
pause
