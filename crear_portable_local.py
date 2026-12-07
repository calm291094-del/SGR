"""
crear_portable_local.py
Crea una versión portable del proyecto SIN descargar nada de internet.
Copia el entorno de Python actual y el código fuente.
"""
import os
import sys
import shutil

def main():
    print("="*60)
    print("🚀 CREANDO ENTORNO PORTABLE LOCAL (SIN INTERNET)")
    print("="*60)
    
    project_dir = os.path.dirname(os.path.abspath(__file__))
    project_name = os.path.basename(project_dir)
    portable_dir = os.path.join(os.path.dirname(project_dir), f"{project_name}_Portable")
    
    print(f"📁 Proyecto detectado: {project_dir}")
    print(f"📦 Destino portable: {portable_dir}")
    
    # Detectar si estamos en un entorno virtual para copiar solo lo necesario
    if sys.prefix != sys.base_prefix:
        python_env_dir = sys.prefix
        print("✅ Entorno virtual detectado. Se copiará el venv (más ligero).")
    else:
        python_env_dir = sys.base_prefix
        print("⚠️  No hay entorno virtual activo. Se copiará Python global (puede ser grande).")
        print("   💡 Recomendación: Activa tu venv antes de ejecutar este script.")
    
    env_dest = os.path.join(portable_dir, "python_env")
    project_dest = os.path.join(portable_dir, project_name)
    
    if os.path.exists(portable_dir):
        print("🗑️  Eliminando versión portable anterior...")
        shutil.rmtree(portable_dir)
        
    os.makedirs(portable_dir, exist_ok=True)
    
    print(f"📦 Copiando entorno de Python... (Esto puede tardar unos minutos)")
    try:
        def ignore_patterns(path, names):
            return [n for n in names if n in ['__pycache__', '*.pyc', '.git', '.idea', '.vscode', 'tmp']]
        shutil.copytree(python_env_dir, env_dest, ignore=ignore_patterns, dirs_exist_ok=True)
        print("✅ Entorno de Python copiado exitosamente.")
    except Exception as e:
        print(f"❌ Error copiando Python: {e}")
        return

    print(f"📂 Copiando código del proyecto...")
    try:
        def ignore_project(path, names):
            return [n for n in names if n in ['__pycache__', '.git', 'venv', 'env', 'node_modules', 'crear_portable_local.py']]
        shutil.copytree(project_dir, project_dest, ignore=ignore_project, dirs_exist_ok=True)
        print("✅ Código del proyecto copiado exitosamente.")
    except Exception as e:
        print(f"❌ Error copiando proyecto: {e}")
        return

    bat_content = f"""@echo off
title {project_name} - Sistema Portable
color 0A
echo ============================================================
echo  INICIANDO SISTEMA PORTABLE
echo ============================================================
echo.

REM Establecer el PATH para usar SOLO este Python portable
set PATH=%~dp0python_env\\Scripts;%~dp0python_env;%PATH%

echo [1/2] Verificando dependencias de Python...
python -c "import django; import pyodbc" >nul 2>&1
if errorlevel 1 (
    echo.
    echo [ERROR] Faltan librerias o el entorno no se copio correctamente.
    pause
    exit /b 1
)
echo [OK] Dependencias verificadas.
echo.

echo [2/2] Iniciando servidor de desarrollo...
echo ============================================================
echo  ACCEDA AL SISTEMA EN: http://127.0.0.1:5000/
echo  (Presione Ctrl+C en esta ventana para detener el servidor)
echo ============================================================
echo.

cd {project_name}
python manage.py runserver 0.0.0.0:5000

pause
"""
    with open(os.path.join(portable_dir, "Iniciar_Sistema.bat"), "w", encoding="utf-8") as f:
        f.write(bat_content)
        
    readme = f"""INSTRUCCIONES DE USO DEL SISTEMA PORTABLE
============================================================
1. Esta carpeta contiene TODO lo necesario: Python, librerías y código.
2. NO requiere instalación de Python ni conexión a internet.

PASOS PARA EJECUTAR:
1. Copie esta carpeta completa a la computadora de destino (ej: C:\\ o D:\\).
2. Abra la carpeta y haga DOBLE CLIC en: "Iniciar_Sistema.bat"
3. Abra su navegador en: http://127.0.0.1:5000/

NOTA: Si usa SQL Server local, asegúrese de que el servicio esté activo en la PC de destino.
"""
    with open(os.path.join(portable_dir, "LEEME.txt"), "w", encoding="utf-8") as f:
        f.write(readme)

    print("="*60)
    print("🎉 ¡ENTORNO PORTABLE CREADO CON ÉXITO!")
    print(f"📁 Ubicación: {portable_dir}")
    print("="*60)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ ERROR CRÍTICO: {e}")
        input("Presione Enter para salir...")