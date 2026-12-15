@echo off
setlocal
cd /d "%~dp0"
set "VS=C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
set "VSROOT="

if not exist "%VS%" goto :try_gpp

for /f "usebackq tokens=*" %%i in (`"%VS%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%i"
if not defined VSROOT (
  for /f "usebackq tokens=*" %%i in (`"%VS%" -latest -products * -property installationPath`) do set "VSROOT=%%i"
)

if not defined VSROOT goto :try_gpp
if not exist "%VSROOT%\VC\Auxiliary\Build\vcvarsall.bat" goto :try_gpp

if exist "%VSROOT%\VC\Tools\MSVC\14.44.35207" (
  call "%VSROOT%\VC\Auxiliary\Build\vcvarsall.bat" x64 -vcvars_ver=14.44.35207 >nul
) else (
  call "%VSROOT%\VC\Auxiliary\Build\vcvarsall.bat" x64 >nul
)

cl /nologo /utf-8 /EHsc /std:c++17 /O2 /W3 engine.cpp /Fe:engine.exe
if errorlevel 1 exit /b 1
if exist engine.obj del /q engine.obj
echo OK: engine.exe [MSVC]
exit /b 0

:try_gpp
where g++ >nul 2>&1
if errorlevel 1 goto :no_compiler
echo MSVC tidak ditemukan, memakai fallback g++...
g++ -std=c++17 -O2 engine.cpp -o engine.exe
if errorlevel 1 exit /b 1
if exist engine.obj del /q engine.obj
echo OK: engine.exe [g++]
exit /b 0

:no_compiler
echo Error: Visual Studio C++ Build Tools (MSVC) maupun g++ tidak ditemukan.
exit /b 1
