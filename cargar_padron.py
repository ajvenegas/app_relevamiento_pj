import pandas as pd
from database import SessionLocal, engine
import models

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
    novedad = ""
    
    if dni not in padron_viejo:
        novedad = "Nuevo"
    elif padron_viejo[dni]['Domicilio'] != datos['Domicilio']:
        novedad = "Mudado"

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
        barrio=str(datos.get('Circuito', '')),
        circuito=str(datos.get('CircuitoCod.', '')),
        comuna=str(datos.get('Cod. Sección', '')),
        domicilio=str(datos.get('Domicilio', '')),
        novedad=novedad
    )

    afiliados_a_guardar.append(afiliado)

# PASO B: Analizar los que desaparecieron (Difuntos o Bajas)
for dni, datos in padron_viejo.items():
    if dni not in padron_nuevo:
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
            barrio=str(datos.get('Circuito', '')),
            circuito=str(datos.get('CircuitoCod.', '')),
            comuna=str(datos.get('Sección', '')),
            domicilio=str(datos.get('Domicilio', '')),
            novedad="Baja"
        )
        afiliados_a_guardar.append(afiliado)

print(f"💾 Guardando {len(afiliados_a_guardar)} afiliados en la base de datos...")

try:
    # bulk_save_objects es extremadamente rápido para bases de datos grandes
    db.bulk_save_objects(afiliados_a_guardar)
    db.commit()
    print("✅ ¡Proceso finalizado con éxito!")
except Exception as e:
    db.rollback()
    print(f"❌ Error al guardar en la base de datos: {e}")
finally:
    db.close()