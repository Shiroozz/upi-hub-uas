@echo off
setlocal
cd /d "%~dp0"
set VS=C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe

if not exist "%VS%" (
  echo vswhere tidak menemukan Visual Studio Installer.
  exit /b 1
)

for /f "usebackq tokens=*" %%i in (`"%VS%" -latest -products * -property installationPath`) do set VSROOT=%%i
if not defined VSROOT (
  echo Visual Studio / Build Tools C++ tidak ditemukan.
  exit /b 1
)

if exist "%VSROOT%\VC\Tools\MSVC\14.44.35207" (
  call "%VSROOT%\VC\Auxiliary\Build\vcvarsall.bat" x64 -vcvars_ver=14.44.35207 >nul
) else (
  call "%VSROOT%\VC\Auxiliary\Build\vcvarsall.bat" x64 >nul
)

cl /nologo /utf-8 /EHsc /std:c++17 /O2 /W3 engine.cpp /Fe:engine.exe
if errorlevel 1 exit /b 1
echo OK: engine.exe
