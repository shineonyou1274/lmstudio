@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
if "%~1"=="" (
  echo 모의고사 성적통지표 PDF나 내신 전과목 성적 일람표 엑셀을 이 아이콘 위로 끌어다 놓으세요. 여러 개를 한꺼번에 놓아도 됩니다.
  pause
  exit /b
)
%PY% grade_lab\store.py import %*
pause
