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

rem Ist ein Mod noch geoeffnet, kann packwiz die alte Datei nicht loeschen und meldet das auch nicht.
rem Umbenennen auf denselben Namen aendert nichts, geht aber nur, wenn kein Programm die Datei festhaelt
set "VERSUCHE=5"
:pruefe
set "BLOCKIERT="
for %%M in (mods\*.jar) do ren "%%M" "%%~nxM" >nul 2>&1 || set "BLOCKIERT=%%~nxM"
if defined BLOCKIERT (
  set /a VERSUCHE-=1
  ping -n 2 127.0.0.1 >nul
)
if defined BLOCKIERT if not "%VERSUCHE%"=="0" goto pruefe
if defined BLOCKIERT (
  echo Ein anderes Programm benutzt gerade deine Mods, deshalb wurde nichts aktualisiert.
  echo Beende Minecraft und deinen Launcher und starte Modpack-Update.bat dann noch einmal.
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
if "%FEHLER%"=="0" call :doppelte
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

rem Hat ein Launcher einen Mod aus dem Modpack aktualisiert, liegt er danach doppelt in mods.
rem packwiz.json nennt die Dateien aus dem Modpack. Andere Dateien mit derselben Mod-ID kommen in den
rem Ordner doppelte-mods. Eigene Mods haben eine andere ID und bleiben liegen.
rem Volle Pfade, weil PowerShell in Ordnern mit eckigen Klammern sonst woanders sucht
:doppelte
set "PROFIL=%CD%"
set "PS=$ErrorActionPreference = 'Stop'; Add-Type -AssemblyName System.IO.Compression.FileSystem;"
set "PS=%PS% function Get-ModId($Datei) { try { $zip = [IO.Compression.ZipFile]::OpenRead($Datei.FullName);"
set "PS=%PS% try { $text = (New-Object IO.StreamReader($zip.GetEntry('fabric.mod.json').Open())).ReadToEnd() } finally { $zip.Dispose() };"
set "PS=%PS% ($text | ConvertFrom-Json).id } catch { } };"
set "PS=%PS% $liste = (Get-Content -LiteralPath ($env:PROFIL + '\packwiz.json') -Raw -Encoding UTF8 | ConvertFrom-Json).cachedFiles.PSObject.Properties;"
set "PS=%PS% $pack = @($liste | ForEach-Object { $_.Value.cachedLocation } | Where-Object { $_ } | ForEach-Object { ($_ -split '[\\/]')[-1] });"
set "PS=%PS% $mods = @(Get-ChildItem -LiteralPath ($env:PROFIL + '\mods') -File | Where-Object { $_.Extension -eq '.jar' });"
set "PS=%PS% $ids = @($mods | Where-Object { $pack -contains $_.Name } | ForEach-Object { Get-ModId $_ });"
set "PS=%PS% foreach ($mod in $mods) { if ($pack -contains $mod.Name) { continue }; $id = Get-ModId $mod;"
set "PS=%PS% if ($id -and $ids -contains $id) { $ziel = [IO.Directory]::CreateDirectory($env:PROFIL + '\doppelte-mods').FullName + '\' + $mod.Name;"
set "PS=%PS% [IO.File]::Delete($ziel); [IO.File]::Move($mod.FullName, $ziel);"
set "PS=%PS% Write-Host ('Doppelter Mod, liegt jetzt im Ordner doppelte-mods: ' + $mod.Name) } }"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "%PS%" <nul
if errorlevel 1 echo Doppelte Mods liessen sich nicht aufraeumen. Starte Modpack-Update.bat noch einmal.
exit /b
