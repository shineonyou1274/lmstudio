@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
if "%~1"=="" (
  echo 교사 명단 CSV 파일을 이 아이콘 위로 끌어다 놓으세요. 양식: 교사명단_양식.csv
  echo 열: 아이디, 이름, 학년도, 구분^(담임/교과/학년^), 학년, 반, 과목
  echo 한 줄에 맡은 일 하나. 교과는 반 칸에 1,2,3 처럼 여러 반을 적을 수 있습니다.
  pause
  exit /b
)
%PY% grade_lab\accounts.py teachers "%~1"
pause
