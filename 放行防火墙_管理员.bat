@echo off
setlocal
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
netsh advfirewall firewall delete rule name="lan-share-10001" >nul 2>&1
netsh advfirewall firewall add rule name="lan-share-10001" dir=in action=allow protocol=TCP localport=10001 remoteip=192.168.2.0/24
for /f "delims=" %%p in ('where python 2^>nul') do netsh advfirewall firewall delete rule name="python.exe" dir=in profile=public program="%%p" >nul 2>&1
echo.
pause
