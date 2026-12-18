@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py
echo 성적 자료(school.db)를 지금 바로 백업합니다. 인터넷으로 보내지 않습니다.
echo.
%PY% grade_lab\store.py backup
echo.
echo ---------------------------------------------------------------
echo  성적 상담실을 켤 때마다 하루 한 벌씩 저절로 백업됩니다.
echo  백업 위치: 성적자료\백업 폴더 (최근 30벌)
echo.
echo  USB나 학교 NAS에 한 벌 더 두려면:
echo   성적자료 폴더에 '백업_복사할_곳.txt' 파일을 만들고
echo   그 안에 폴더 경로를 한 줄 적으세요.  예: E:\  또는  \\nas\정보부
echo ---------------------------------------------------------------
pause
