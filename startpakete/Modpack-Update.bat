@echo off
rem Holt die aktuellen Mods von Just Survival. Liegt im Ordner des Profils, neben dem Ordner mods.
rem Mit dem Zusatz "start" wartet das Fenster am Ende nicht, das ist fuer den Startbefehl im GDLauncher.
setlocal EnableExtensions DisableDelayedExpansion
title Just Survival: Modpack-Update
cd /d "%~dp0"
set "PACKWIZ=packwiz-installer-bootstrap.jar"
set "JAVA="
set "FEHLER=1"

if not exist "%PACKWIZ%" (
  echo Die Datei %PACKWIZ% fehlt.
  echo Starte Modpack-Update.bat direkt im Ordner des Profils, nicht aus der ZIP heraus.
  goto ende
)

rem Zuerst beim Launcher suchen, dann beim Minecraft Launcher, zuletzt im System.
rem Die Pfade stehen in Variablen, weil call Sonderzeichen wie % in Ordnernamen veraendern wuerde
set "ORT=%~dp0..\..\Install\runtime"
call :suche
set "ORT=%APPDATA%\gdlauncher_carbon"
call :suche
set "ORT=%USERPROFILE%\curseforge\minecraft\Install\runtime"
call :suche
set "ORT=%LOCALAPPDATA%\Packages\Microsoft.4297127D64EC6_8wekyb3d8bbwe\LocalCache\Local\runtime"
call :suche
set "ORT=%ProgramFiles(x86)%\Minecraft Launcher\runtime"
call :suche
set "ORT=%APPDATA%\.minecraft\runtime"
call :suche
set "KANDIDAT=%JAVA_HOME%\bin\java.exe"
call :teste
for %%J in (java.exe) do set "KANDIDAT=%%~$PATH:J"
call :teste

if not defined JAVA (
  echo Kein Java gefunden.
  echo Starte das Profil einmal im Launcher, dabei wird Java geladen.
  echo Beende dann Minecraft und starte Modpack-Update.bat noch einmal.
  goto ende
)

echo Das Modpack wird aktualisiert ...
echo.
"%JAVA%" -jar "%PACKWIZ%" {{OPTIONEN}}
set "FEHLER=%ERRORLEVEL%"
echo.
if "%FEHLER%"=="0" (
  echo Fertig, du kannst Minecraft jetzt starten.
) else (
  echo Das Update hat nicht geklappt. Ist Minecraft noch offen? Dann beende es und versuch es noch einmal.
)

:ende
if /i not "%~1"=="start" (
  echo.
  pause
)
exit /b %FEHLER%

:suche
if defined JAVA exit /b
if not exist "%ORT%\" exit /b
for /f "delims=" %%J in ('dir /b /s /a-d "%ORT%\java.exe" 2^>nul') do (
  set "KANDIDAT=%%J"
  call :teste
)
exit /b

:teste
if defined JAVA exit /b
if not defined KANDIDAT exit /b
if not exist "%KANDIDAT%" exit /b
"%KANDIDAT%" -version >nul 2>&1 && set "JAVA=%KANDIDAT%"
exit /b
