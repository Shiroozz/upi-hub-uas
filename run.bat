@echo off
rem Jalankan UPI-Hub: server Python + host C++ (host otomatis start server
rem kalau belum jalan, jadi script ini hanya pembuka praktis).
rem Server lama dari sesi sebelumnya dimatikan dulu supaya token segar.
taskkill /IM host.exe /F >nul 2>&1
taskkill /IM pythonw.exe /F >nul 2>&1
cd /d "%~dp0"
start "" /min pythonw server.py
timeout /t 1 >nul
start "" host.exe
