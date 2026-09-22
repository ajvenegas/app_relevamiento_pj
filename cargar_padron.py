import pandas as pd
from database import SessionLocal, engine
import models

def parsear_direccion(direccion_cruda):
    """
    Toma un string de dirección sucia y devuelve una tupla con 3 valores limpios:
    (direccion_real, depto_final, cp)
    """
    if not direccion_cruda:
        return "", "", ""
        
    # Separamos todo por comas y le sacamos los espacios en blanco a los bordes
    partes = [p.strip() for p in str(direccion_cruda).split(',')]
    
    # 1. La calle y número siempre es el primer elemento
    direccion_real = partes[0] if len(partes) > 0 else ""
    
    cp = ""
    piso = ""
    depto = ""
    
    # 2. Buscamos las etiquetas en el resto de las partes
    for parte in partes[1:]:
        parte_upper = parte.upper()
        
        if parte_upper.startswith("CP:"):
            cp = parte[3:].strip() # Cortamos el "CP:" y limpiamos
        elif parte_upper.startswith("PISO:"):
            piso = parte[5:].strip() # Cortamos el "PISO:" y limpiamos
        elif parte_upper.startswith("DEPTO:"):
            depto = parte[6:].strip() # Cortamos el "DEPTO:" y limpiamos

    # 3. Armamos el string final del departamento combinando piso y depto
    depto_final_parts = []
    if piso:
        depto_final_parts.append(f"Piso {piso}")
    if depto:
        depto_final_parts.append(f"Dpto {depto}")
        
    depto_final = " ".join(depto_final_parts)
    
    return direccion_real, depto_final, cp


# 1. Aseguramos que la tabla afiliados exista
models.Base.metadata.create_all(bind=engine)

db = SessionLocal()

print("⏳ Leyendo archivos Excel (esto puede demorar unos segundos)...")

# Cargar los Excel llenando los campos vacíos (NaN) con un string vacío
df_viejo = pd.read_excel("padrones/padron_2025.xlsx").fillna("")
df_nuevo = pd.read_excel("padrones/padron_2026.xlsx").fillna("")

# Asegurar que el DNI sea texto para evitar problemas de formato (ej. 35.000.000.0)
df_viejo['Matrícula'] = df_viejo['Matrícula'].astype(str).str.strip().str.replace(".0", "")
df_nuevo['Matrícula'] = df_nuevo['Matrícula'].astype(str).str.strip().str.replace(".0", "")

# Convertir a diccionarios usando el DNI como llave maestra para búsqueda instantánea
padron_viejo = {row['Matrícula']: row for row in df_viejo.to_dict('records')}
padron_nuevo = {row['Matrícula']: row for row in df_nuevo.to_dict('records')}

afiliados_a_guardar = []

print("🔍 Analizando novedades...")

# PASO A: Analizar el padrón nuevo (detectar Nuevos, Mudados y Normales)
for dni, datos in padron_nuevo.items():

    # Con esto no leemos la linea de los headers ni comunas que no sean de Argentina.
    comuna = str(datos.get('Cod. Sección', '')).strip()
    if comuna == 'Cod. Sección' or not comuna.isdigit():
        continue

    # Le saco los 0s a la izquierda de los códigos del circuito.
    circuito_limpio = str(datos.get('Cod. Circuito', '')).strip().lstrip('0')
    if not circuito_limpio.isdigit():
        circuito_limpio = ""
    novedad = ""

    # Chequear si es nuevo o si se mudo.
    if dni not in padron_viejo:
        novedad = "Nuevo"
    elif padron_viejo[dni]['Domicilio'] != datos['Domicilio']:
        novedad = "Mudado"

    # Separo y limpio los datos del domicilio
    domicilio, piso_dpto, cp = parsear_direccion(str(datos.get('Domicilio', '')))

    # Mapeamos los datos del Excel al Modelo de SQLAlchemy
    afiliado = models.Afiliado(
        dni=dni,
        tipo_documento=str(datos.get('Tipo documento', '')),
        apellido=str(datos.get('Apellido', '')),
        nombre=str(datos.get('Nombre', '')),
        genero=str(datos.get('Género', '')),
        fecha_nacimiento=str(datos.get('Fecha nacimiento', '')),
        fecha_afiliacion=str(datos.get('Fecha afiliación', '')),
        profesion=str(datos.get('Profesión', '')),
        novedad=novedad,
        comuna=int(comuna),
        barrio=str(datos.get('Circuito', '')),
        circuito=circuito_limpio,
        domicilio=domicilio,
        piso_dpto=piso_dpto,
        cp=cp
    )

    afiliados_a_guardar.append(afiliado)

# PASO B: Analizar los que desaparecieron (Difuntos o Bajas)
for dni, datos in padron_viejo.items():
    comuna = str(datos.get('Cod. Sección', '')).strip()
    if dni not in padron_nuevo and comuna.isdigit():
        
        # 1. SOLUCIÓN: Calcular el circuito para esta persona específica
        circuito_limpio = str(datos.get('Cod. Circuito', '')).strip().lstrip('0')
        if not circuito_limpio.isdigit():
            circuito_limpio = ""
            
        # Separo y limpio los datos del domicilio
        domicilio, piso_dpto, cp = parsear_direccion(str(datos.get('Domicilio', '')))
        
        # Los agregamos a la base usando sus datos viejos, pero marcados
        afiliado = models.Afiliado(
            dni=dni,
            tipo_documento=str(datos.get('Tipo documento', '')),
            apellido=str(datos.get('Apellido', '')),
            nombre=str(datos.get('Nombre', '')),
            genero=str(datos.get('Género', '')),
            fecha_nacimiento=str(datos.get('Fecha nacimiento', '')),
            fecha_afiliacion=str(datos.get('Fecha afiliación', '')),
            profesion=str(datos.get('Profesión', '')),
            novedad="Baja",
            comuna=int(comuna),
            barrio=str(datos.get('Circuito', '')), # Nota: ¿barrio extrae de la columna 'Circuito'?
            circuito=circuito_limpio,
            domicilio=domicilio,
            piso_dpto=piso_dpto,
            cp=cp
        )
        afiliados_a_guardar.append(afiliado)

print(f"💾 Guardando {len(afiliados_a_guardar)} afiliados en la base de datos...")

try:
    print("🧹 Limpiando base de datos anterior...")
    db.query(models.Afiliado).delete()
    db.commit()

    # bulk_save_objects es extremadamente rápido para bases de datos grandes
    db.bulk_save_objects(afiliados_a_guardar)
    db.commit()
    print("✅ ¡Proceso finalizado con éxito!")
except Exception as e:
    db.rollback()
    print(f"❌ Error al guardar en la base de datos: {e}")
finally:
    db.close()