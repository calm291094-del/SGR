@echo off
title SIGEDE - Verificación del Sistema
echo ============================================
echo   VERIFICANDO SISTEMA SIGEDE
echo ============================================
echo.

python --version
echo.

echo [1/3] Django check...
python manage.py check
if errorlevel 1 (
    echo ERROR: fallo en manage.py check
    pause
    exit /b
)

echo.
echo [2/3] Migraciones pendientes...
python manage.py showmigrations | findstr "[ ]"
if errorlevel 1 (
    echo OK: no hay migraciones pendientes
)

echo.
echo [3/3] Verificando dependencias críticas...
python -c "import django, crispy_forms, crispy_bootstrap5, captcha, ranged_response, axes, django_otp, two_factor, formtools, csp, django_permissions_policy, argon2, APScheduler, pyodbc, openpyxl; print('TODAS OK')"

echo.
echo ============================================
echo   VERIFICACION COMPLETADA
echo ============================================
pause