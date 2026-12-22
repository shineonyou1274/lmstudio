@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
if "%~1"=="" (
  echo 명부 파일을 이 아이콘 위로 끌어다 놓으세요. 나이스 학년이력 PDF 또는 CSV.
  echo CSV 열: 학번, 이름   ^(선택: 이전학번^)
  pause
  exit /b
)
set /p YEAR=몇 학년도 명부인가요? (예: 2026) :
%PY% grade_lab\store.py roster %YEAR% "%~1"
pause
