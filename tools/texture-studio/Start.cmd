@echo off
setlocal
node "%~dp0studio.mjs"
if errorlevel 1 pause
