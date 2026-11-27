@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo [성적 상담실] 처음 한 번만 하는 설치입니다.
%PY% --version
if errorlevel 1 (
  echo.
  echo 파이썬이 설치되어 있지 않습니다. python.org 에서 내려받아 설치하세요.
  echo 설치 첫 화면에서 "Add python.exe to PATH" 를 꼭 체크하세요.
  pause
  exit /b
)
%PY% -m pip install -r grade_lab\requirements.txt
echo.
echo 설치가 끝났습니다. 이 창을 닫아도 됩니다.
pause
