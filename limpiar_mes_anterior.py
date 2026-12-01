"""
limpiar_mes_anterior.py (Adaptado para APP-HFC-OE)
"""
import os, re, shutil
from datetime import datetime
from pathlib import Path

DATA_DIR = Path("data")
HISTORICOS_DIR = DATA_DIR / "historicos"

def extraer_fecha(nombre_archivo):
    m = re.search(r'(\d{8})', nombre_archivo)
    if m:
        try: return datetime.strptime(m.group(1), "%Y%m%d")
        except ValueError: return None
    return None

def es_archivo_valido(archivo):
    nombre = archivo.name.lower()
    return (nombre.startswith("produccion_hfc_") or nombre.startswith("tiempos_perdidos_hfc_")) and nombre.endswith(".csv")

def limpiar_repositorio():
    print("=" * 70)
    print("🧹 LIMPIEZA DEL REPOSITORIO HFC OE - VENTANA DESLIZANTE")
    print("=" * 70)
    if not DATA_DIR.exists(): return False
    
    HISTORICOS_DIR.mkdir(exist_ok=True)
    año_actual, mes_actual = datetime.now().year, datetime.now().month
    
    archivos_viejos = []
    for archivo in DATA_DIR.iterdir():
        if archivo.is_file() and es_archivo_valido(archivo):
            fecha = extraer_fecha(archivo.name)
            if fecha and not (fecha.year == año_actual and fecha.month == mes_actual):
                archivos_viejos.append((archivo, fecha))
    
    if not archivos_viejos:
        print("✨ No hay archivos de meses anteriores para mover.")
        return True
    
    print(f"📦 Moviendo {len(archivos_viejos)} archivos a carpeta de archivo...")
    for archivo, fecha in sorted(archivos_viejos, key=lambda x: x[1]):
        mes_carpeta = HISTORICOS_DIR / f"{fecha.year}-{fecha.month:02d}"
        mes_carpeta.mkdir(exist_ok=True)
        destino = mes_carpeta / archivo.name
        if not destino.exists():
            shutil.move(str(archivo), str(destino))
            print(f"   ✅ {archivo.name} → historicos/{fecha.year}-{fecha.month:02d}/")
    
    print("💡 PRÓXIMO PASO: Ejecuta 'ejecutar.bat' para sincronizar los borrados con GitHub.")
    print("=" * 70)
    return True

if __name__ == '__main__':
    try: limpiar_repositorio()
    except Exception as e: print(f"\n❌ ERROR: {e}")