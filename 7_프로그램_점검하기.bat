@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo 프로그램이 이 컴퓨터에서 제대로 계산하는지 점검합니다. 1분쯤 걸립니다. (가상 자료만 씁니다)
%PY% -m unittest discover -s grade_lab\tests
echo.
echo 맨 아래에 OK 가 보이면 모두 통과입니다. FAILED 가 보이면 이 창을 사진으로 찍어 보내 주세요.
pause
