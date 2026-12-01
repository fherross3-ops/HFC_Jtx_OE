"""
pipeline_unificado_hfc.py (VERSION FINAL CORREGIDA)
Un solo clic para: Extraer de SISGO + Convertir a CSVs finales + Generar sisgo_plano.csv
APP-HFC-OE (Hilandería Open End)
"""
import os
import re
import csv
import time
import json
import requests
import pandas as pd
from datetime import datetime, timedelta
from requests.auth import HTTPBasicAuth
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    print("❌ Falta pdfplumber. Instálalo con: pip install pdfplumber")
    exit(1)

# ==========================================
# 1. CONFIGURACIÓN Y FECHAS AUTOMÁTICAS
# ==========================================
load_dotenv()
USUARIO = os.getenv('USUARIO')
PASSWORD = os.getenv('PASSWORD')

if not USUARIO or not PASSWORD:
    print("❌ ERROR: Faltan credenciales. Revisa tu archivo .env")
    exit(1)

hoy = datetime.now()
ayer = hoy - timedelta(days=1)
inicio_mes = ayer.replace(day=1)

FECHA_INICIO = inicio_mes.strftime("%Y%m%d")
FECHA_FIN = ayer.strftime("%Y%m%d")

BASE_URL = "http://172.30.1.13/SISGO/produccion"
DATA_RAW = Path("data/raw")
DATA_RAW.mkdir(parents=True, exist_ok=True)

CARPETA_RAW_ACTUAL = DATA_RAW / f"hilanderia_open_completo_{FECHA_INICIO}_{FECHA_FIN}"
CARPETA_RAW_ACTUAL.mkdir(parents=True, exist_ok=True)
SALIDA_CSV = CARPETA_RAW_ACTUAL / "cvss"
SALIDA_CSV.mkdir(exist_ok=True)

auth = HTTPBasicAuth(USUARIO, PASSWORD)
session = requests.Session()

print("=" * 60)
print(f"🚀 PIPELINE UNIFICADO HFC (VERSION FINAL)")
print(f"📅 Rango automático: {FECHA_INICIO} al {FECHA_FIN}")
print(f"📁 Destino: {SALIDA_CSV.resolve()}")
print("=" * 60)


# ==========================================
# 2. FUNCIONES AUXILIARES
# ==========================================
def generar_fechas(inicio, fin):
    inicio_dt = datetime.strptime(inicio, "%Y%m%d")
    fin_dt = datetime.strptime(fin, "%Y%m%d")
    fechas = []
    current = inicio_dt
    while current <= fin_dt:
        fechas.append(current.strftime("%Y%m%d"))
        current += timedelta(days=1)
    return fechas


def num(s):
    if s is None:
        return 0.0
    s = str(s).strip().replace('%', '').strip().replace(',', '')
    try:
        return float(s)
    except ValueError:
        return 0.0


def fecha_de_texto(texto):
    m = re.search(r'Fecha:\s*(\d{2})[-/](\d{2})[-/](\d{4})', texto)
    if m:
        d, mo, y = m.groups()
        return f"{y}{mo}{d}"
    m = re.search(r'(\d{2})[-/](\d{2})[-/](\d{4})', texto)
    if m:
        d, mo, y = m.groups()
        return f"{y}{mo}{d}"
    return None


def fecha_de_nombre(nombre):
    m = re.search(r'(\d{8})', nombre)
    return m.group(1) if m else None


def es_texto_basura(texto):
    if not texto or len(texto.strip()) < 30:
        return True
    unos = re.findall(r'\b1\b', texto)
    tokens = max(len(texto.split()), 1)
    if len(unos) > 50 and len(unos) / tokens > 0.3:
        return True
    kws = ['OPEN END', 'Producción', 'Hilanderia', 'Tiempos', 'Causa', 'Item']
    return not any(k in texto for k in kws)


# ==========================================
# 3. EXTRACCIÓN DE DATOS DE SISGO
# ==========================================
def descargar_pdf(fecha, tipo_informe):
    urls = {
        'produccion': f"{BASE_URL}/hilanderia_open_informe_produccion.php?fecha={fecha}",
        'tiempos_perdidos': f"{BASE_URL}/hilanderia_open_informe_tiempos_perdidos.php?fecha={fecha}",
    }
    try:
        response = session.get(urls[tipo_informe], auth=auth, timeout=30)
        if response.status_code == 200 and response.content[:10].startswith(b'%PDF'):
            return response.content
    except:
        pass
    return None


def extraer_hilanderia_open_csv(fecha):
    url = f"{BASE_URL}/hilanderia_open.php?fecha={fecha}"
    try:
        response = session.get(url, auth=auth, timeout=30)
        response.encoding = 'windows-1252'
        if response.status_code != 200:
            return []
        
        soup = BeautifulSoup(response.text, 'html.parser')
        filas = soup.find_all('tr')
        
        # Buscar la fila de header
        header_row = None
        for fila in filas:
            celdas = fila.find_all('td')
            if any(celda.find('span', class_='cabecera') for celda in celdas):
                header_row = fila
                break
        
        if not header_row:
            for fila in filas:
                texto = fila.get_text(strip=True)
                if 'ID' in texto and 'Nº' in texto and 'Maquina' in texto:
                    header_row = fila
                    break
        
        if not header_row:
            return []
        
        # Extraer nombres reales de las columnas
        celdas_header = header_row.find_all('td')
        columnas = []
        for celda in celdas_header:
            nombre = celda.get_text(strip=True)
            if nombre:
                nombre = ' '.join(nombre.split())
                columnas.append(nombre)
        
        # Extraer datos usando los nombres reales
        start_index = filas.index(header_row) + 1
        datos = []
        for fila in filas[start_index:]:
            celdas = fila.find_all('td')
            if len(celdas) < 3:
                continue
            if not celdas[0].get_text(strip=True).isdigit():
                continue
            
            registro = {'fecha': fecha}
            for i, celda in enumerate(celdas):
                if i < len(columnas):
                    registro[columnas[i]] = celda.get_text(strip=True)
            datos.append(registro)
        
        return datos
    except Exception as e:
        print(f"   ❌ Error CSV {fecha}: {e}")
        return []


# ==========================================
# 4. PARSERS DE PDF
# ==========================================
def extraer_texto_pdf(pdf_path):
    parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            parts.append(page.extract_text() or "")
    return "\n".join(parts)


def parse_produccion(texto):
    rows = []
    texto = re.sub(r'\s+', ' ', texto)
    patron_maq = re.compile(
        r'0?([1-5])\s*' r'(\d+(?:\.\d+)?)\s*' r'(Urd|Trama|SLUB)?\s*'
        r'([\d,]+\.?\d*)\s*' r'([UTV])\s*' r'(\d{1,4})\s*' r'(\d{1,4})?\s*'
        r'(\d{1,2})\s*' r'(\d+(?:\.\d+)?)\s*(\d+(?:\.\d+)?)%?\s*'
        r'(\d+(?:\.\d+)?)\s*(\d+(?:\.\d+)?)%?\s*' r'(\d+(?:\.\d+)?)\s*(\d+(?:\.\d+)?)%?\s*'
        r'(\d+(?:\.\d+)?)\s*(\d+(?:\.\d+)?)%?\s*' r'(\d{1,4})'
    )
    tipo_map = {'U': 'Urdimbre', 'T': 'Trama', 'V': 'Venta'}
    for m in patron_maq.finditer(texto):
        try:
            g = m.groups()
            if int(g[7]) > 24 or int(g[5]) > 2000 or int(g[16]) > 5000 or num(g[15]) > 200:
                continue
            rows.append({
                'Maquina': f"OPEN END 0{g[0]}", 'Ne': g[1], 'Esp': g[2] or '',
                'Esperado (mts)': num(g[3]), 'Tipo': tipo_map.get(g[4], g[4]),
                'Husos': int(g[5]), 'Velocidad (mts/m)': int(g[6]) if g[6] else 0,
                'Horas': int(g[7]), 'Kgs 1er Turno': num(g[8]), 'Efic 1er Turno (%)': num(g[9]),
                'Kgs 2do Turno': num(g[10]), 'Efic 2do Turno (%)': num(g[11]),
                'Kgs 3er Turno': num(g[12]), 'Efic 3er Turno (%)': num(g[13]),
                'Kgs Total': num(g[14]), 'Efic Total (%)': num(g[15]), 'Husos Inactivos': int(g[16]),
            })
        except Exception:
            continue
    vistas, unicas = set(), []
    for f in rows:
        k = (f['Maquina'], f['Ne'], f['Esp'], f['Tipo'])
        if k not in vistas:
            vistas.add(k)
            unicas.append(f)
    return unicas


def parse_tiempos(texto):
    rows = []
    texto = re.sub(r'\s+', ' ', texto)
    secciones = re.split(r'(OPEN END 0\d)', texto)
    maquina_actual = None
    for bloque in secciones:
        if re.match(r'OPEN END 0\d', bloque):
            maquina_actual = bloque.strip()
            continue
        if not maquina_actual or 'Resumen por Causa' in bloque:
            continue
        patron = re.compile(r'(\d{1,2})\s+(\d{1,4})\s+([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9\s,\.\(\)\-/]*?)\s+(\d+[.,]\d{1,3})\s+(\d+[.,]\d{1,3})')
        for m in patron.finditer(bloque):
            try:
                item, codigo, causa, horas, pct = m.groups()
                if len(causa.strip()) >= 4:
                    rows.append({
                        'Maquina': maquina_actual, 'Item': int(item), 'Codigo': int(codigo),
                        'Causa': causa.strip().rstrip('.').upper(),
                        'Horas': num(horas), '% Tiempo Perdido': num(pct),
                    })
            except Exception:
                continue
    vistos, unicos = set(), []
    for r in rows:
        k = (r['Maquina'], r['Item'], r['Codigo'], r['Causa'])
        if k not in vistos:
            vistos.add(k)
            unicos.append(r)
    return unicos


# ==========================================
# 5. PROCESAMIENTO DE PDFs A CSVs
# ==========================================
def procesar_pdfs_produccion():
    carpeta_prod = CARPETA_RAW_ACTUAL / "pdfs_produccion"
    fechas_procesadas = set()
    for pdf in sorted(carpeta_prod.glob('produccion_*.pdf')):
        texto = extraer_texto_pdf(pdf)
        if es_texto_basura(texto):
            continue
        fecha = fecha_de_texto(texto) or fecha_de_nombre(pdf.name) or datetime.now().strftime("%Y%m%d")
        fechas_procesadas.add(fecha)
        rows = parse_produccion(texto)
        if not rows:
            continue
        df = pd.DataFrame(rows)
        df.insert(0, 'fecha', fecha)
        df.insert(1, '#', range(1, len(df) + 1))
        cols = ['fecha', '#', 'Maquina', 'Ne', 'Esp', 'Esperado (mts)', 'Tipo', 'Husos',
                'Velocidad (mts/m)', 'Horas', 'Kgs 1er Turno', 'Efic 1er Turno (%)',
                'Kgs 2do Turno', 'Efic 2do Turno (%)', 'Kgs 3er Turno', 'Efic 3er Turno (%)',
                'Kgs Total', 'Efic Total (%)', 'Husos Inactivos']
        df = df[[c for c in cols if c in df.columns]]
        out = SALIDA_CSV / f"produccion_hfc_{fecha}.csv"
        df.to_csv(out, sep=',', index=False, encoding='utf-8-sig', quoting=1)
        print(f"  ✅ produccion_hfc_{fecha}.csv ({len(df)} filas)")
    return fechas_procesadas


def procesar_pdfs_tiempos():
    carpeta_tiempos = CARPETA_RAW_ACTUAL / "pdfs_tiempos_perdidos"
    fechas_procesadas = set()
    for pdf in sorted(carpeta_tiempos.glob('tiempos_perdidos_*.pdf')):
        texto = extraer_texto_pdf(pdf)
        if es_texto_basura(texto):
            continue
        fecha = fecha_de_texto(texto) or fecha_de_nombre(pdf.name) or datetime.now().strftime("%Y%m%d")
        fechas_procesadas.add(fecha)
        rows = parse_tiempos(texto)
        if not rows:
            continue
        df = pd.DataFrame(rows)
        df.insert(0, 'Fecha', fecha)
        cols = ['Fecha', 'Maquina', 'Item', 'Codigo', 'Causa', 'Horas', '% Tiempo Perdido']
        df = df[[c for c in cols if c in df.columns]]
        out = SALIDA_CSV / f"tiempos_perdidos_hfc_{fecha}.csv"
        df.to_csv(out, sep=';', index=False, encoding='utf-8-sig')
        print(f"  ✅ tiempos_perdidos_hfc_{fecha}.csv ({len(df)} filas)")
    return fechas_procesadas


# ==========================================
# 6. TRANSFORMAR CSV CRUDO A FORMATO DASHBOARD (sisgo_plano.csv)
# ==========================================
def procesar_csv_operadores(archivo_csv_raw):
    """
    Copia el CSV crudo de SISGO como sisgo_plano.csv
    Mantiene la columna 'Persona' que el dashboard espera.
    """
    print("\n👥 Procesando CSV de operadores (copiando CSV crudo)...")
    
    try:
        import shutil
        
        # Copiar el CSV crudo como sisgo_plano.csv (sin renombrar nada)
        out = SALIDA_CSV / "sisgo_plano.csv"
        shutil.copy2(archivo_csv_raw, out)
        
        # Contar registros
        with open(out, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            registros = list(reader)
        
        print(f"  ✅ sisgo_plano.csv ({len(registros)} registros totales)")
        
        # Extraer fechas únicas
        fechas_con_datos = set()
        for r in registros:
            fecha = r.get('fecha', '').strip()
            if fecha and len(fecha) == 8:
                fechas_con_datos.add(fecha)
        
        return fechas_con_datos
    
    except Exception as e:
        print(f"  ❌ Error procesando operadores: {e}")
        return set()


# ==========================================
# 7. GENERAR index.json
# ==========================================
def generar_index_json(fechas_prod, fechas_tiempos, fechas_operadores):
    index_data = {
        "version": 2,
        "generado": datetime.now().isoformat(timespec="seconds"),
        "carpetas": [{
            "nombre": CARPETA_RAW_ACTUAL.name,
            "rango": f"{FECHA_INICIO}_{FECHA_FIN}",
            "sisgo_csv": "cvss/sisgo_plano.csv",
            "produccion": sorted(list(fechas_prod), reverse=True),
            "tiempos_perdidos": sorted(list(fechas_tiempos), reverse=True),
            "operadores": sorted(list(fechas_operadores), reverse=True),
        }]
    }
    out = DATA_RAW / "index.json"
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(index_data, f, indent=2, ensure_ascii=False)
    print(f"  ✅ index.json generado en {out}")


# ==========================================
# 8. EJECUCIÓN DEL PIPELINE
# ==========================================
def main():
    print("\n📥 PASO 1: Descargando datos de SISGO...")
    fechas = generar_fechas(FECHA_INICIO, FECHA_FIN)

    print("  • Descargando CSV crudo consolidado...")
    todos_datos = []
    for fecha in fechas:
        todos_datos.extend(extraer_hilanderia_open_csv(fecha))
        time.sleep(0.3)

    csv_raw_path = CARPETA_RAW_ACTUAL / f'hilanderia_open_{FECHA_INICIO}_{FECHA_FIN}.csv'
    if todos_datos:
        fieldnames = ['fecha'] + [col for col in todos_datos[0].keys() if col != 'fecha']
        with open(csv_raw_path, 'w', newline='', encoding='utf-8-sig') as archivo:
            writer = csv.DictWriter(archivo, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(todos_datos)
        print(f"  ✅ CSV crudo guardado en: {csv_raw_path}")

    print("  • Descargando PDFs...")
    for tipo in ['produccion', 'tiempos_perdidos']:
        carpeta_pdf = CARPETA_RAW_ACTUAL / f"pdfs_{tipo}"
        carpeta_pdf.mkdir(exist_ok=True)
        for fecha in fechas:
            pdf_data = descargar_pdf(fecha, tipo)
            if pdf_data:
                with open(carpeta_pdf / f'{tipo}_{fecha}.pdf', 'wb') as f:
                    f.write(pdf_data)
            time.sleep(0.3)
    print("  ✅ Descarga de PDFs completada.")

    print("\n⚙️ PASO 2: Convirtiendo PDFs a CSVs finales...")
    fechas_prod = procesar_pdfs_produccion()
    fechas_tiempos = procesar_pdfs_tiempos()

    print("\n👥 PASO 3: Transformando CSV crudo a sisgo_plano.csv...")
    fechas_operadores = procesar_csv_operadores(csv_raw_path)

    print("\n📇 PASO 4: Generando index.json...")
    generar_index_json(fechas_prod, fechas_tiempos, fechas_operadores)

    print("\n" + "=" * 60)
    print("✨ ¡PROCESO COMPLETADO CON ÉXITO!")
    print(f"📁 Los archivos están listos en: {SALIDA_CSV.resolve()}")
    print("=" * 60)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Proceso interrumpido por el usuario.")
    except Exception as e:
        print(f"\n\n❌ ERROR CRÍTICO: {e}")