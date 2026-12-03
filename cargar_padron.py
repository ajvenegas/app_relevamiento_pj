import os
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


# 1. Aseguramos que la tabla afiliados y sus columnas de afiliación y activo existan
models.Base.metadata.create_all(bind=engine)
models.asegurar_columnas_afiliados(engine)

db = SessionLocal()

print("⏳ Leyendo archivos Excel (esto puede demorar unos segundos)...")

# Cargar los padrones anteriores llenando los campos vacíos (NaN) con un string vacío
df_2025 = pd.read_excel("padrones/padron_2025.xlsx").fillna("")
df_2026 = pd.read_excel("padrones/padron_2026.xlsx").fillna("")

# Asegurar que el DNI sea texto limpio para evitar problemas de formato (ej. 35.000.000.0)
df_2025['Matrícula'] = (
    df_2025['Matrícula'].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.replace(".", "", regex=False)
)
df_2026['Matrícula'] = (
    df_2026['Matrícula'].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.replace(".", "", regex=False)
)

padron_2025 = {row['Matrícula']: row for row in df_2025.to_dict('records') if row['Matrícula'].isdigit()}
padron_2026 = {row['Matrícula']: row for row in df_2026.to_dict('records') if row['Matrícula'].isdigit()}

# Cargar el padrón nuevo oficial (nuevo_padron_2026.xlsx) con afiliaciones políticas/sindicales
ruta_nuevo_padron = "padrones/nuevo_padron_2026.xlsx"
from actualizar_afiliaciones_padron import leer_afiliados_completos_excel, actualizar_afiliaciones_en_db
print(f"⏳ Leyendo padrón nuevo y afiliaciones desde {ruta_nuevo_padron}...")
padron_nuevo_actual, _ = leer_afiliados_completos_excel(ruta_nuevo_padron)
print(f"📋 Afiliados activos en el padrón nuevo ({ruta_nuevo_padron}): {len(padron_nuevo_actual)}")

afiliados_a_guardar = []
dnis_guardados = set()
activos_count = 0
inactivos_count = 0

print("🔍 Analizando padrón nuevo (activos) y padrones anteriores (inactivos)...")

# PASO A: Cargar todos los afiliados del padrón nuevo como ACTIVOS (activo=True),
# incluyendo personas distintas que comparten el mismo DNI.
personas_guardadas = set()
for datos_nuevo in padron_nuevo_actual:
    dni = datos_nuevo["dni"]
    clave_persona = (dni, (datos_nuevo.get("apellido") or "").upper(), (datos_nuevo.get("nombre") or "").upper())
    if clave_persona in personas_guardadas:
        continue

    ref_viejo = padron_2025.get(dni) or padron_2026.get(dni)
    if ref_viejo is None:
        novedad = "Nuevo"
    else:
        dom_viejo, _, _ = parsear_direccion(str(ref_viejo.get('Domicilio', '')))
        novedad = "Mudado" if dom_viejo != datos_nuevo.get("domicilio", "") else ""

    datos_afiliado = dict(datos_nuevo)
    datos_afiliado["novedad"] = novedad
    datos_afiliado["activo"] = True
    datos_afiliado["alianza"] = models.calcular_alianza(
        datos_afiliado.get("organizacion"),
        datos_afiliado.get("referencia_gremial"),
    )

    afiliados_a_guardar.append(models.Afiliado(**datos_afiliado))
    personas_guardadas.add(clave_persona)
    dnis_guardados.add(dni)
    activos_count += 1

# PASO B: Cargar las personas que estaban en padrones viejos (2026 anterior o 2025)
# pero que YA NO están en el padrón nuevo, marcadas como INACTIVAS (activo=False)
for fuente_vieja in (padron_2026, padron_2025):
    for dni, datos in fuente_vieja.items():
        if dni in dnis_guardados:
            continue

        comuna = str(datos.get('Cod. Sección', '')).strip().replace(".0", "")
        if not comuna.isdigit():
            continue

        circuito_limpio = str(datos.get('Cod. Circuito', '')).strip().replace(".0", "").lstrip('0')
        circuito_val = int(circuito_limpio) if circuito_limpio.isdigit() else None

        domicilio, piso_dpto, cp = parsear_direccion(str(datos.get('Domicilio', '')))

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
            activo=False,
            comuna=int(comuna),
            barrio=str(datos.get('Circuito', '')),
            circuito=circuito_val,
            domicilio=domicilio,
            piso_dpto=piso_dpto,
            cp=cp,
            organizacion=None,
            referencia_gremial=None,
            grupo=None,
            alianza=None,
        )
        afiliados_a_guardar.append(afiliado)
        dnis_guardados.add(dni)
        inactivos_count += 1

print(f"💾 Guardando {len(afiliados_a_guardar)} afiliados en la base de datos ({activos_count} activos, {inactivos_count} inactivos)...")

try:
    print("🧹 Limpiando base de datos anterior...")
    db.query(models.Afiliado).delete()
    db.commit()

    # bulk_save_objects es extremadamente rápido para bases de datos grandes
    db.bulk_save_objects(afiliados_a_guardar)
    db.commit()
    print("✅ Padrón base guardado con éxito.")
except Exception as e:
    db.rollback()
    print(f"❌ Error al guardar en la base de datos: {e}")
    raise
finally:
    db.close()

# Enriquecer afiliaciones complementarias desde planillas adicionales si están disponibles
padrones_complementarios = [
    ("padrones/padron_2026_solo_organizaciones.xlsx", False),
    ("seguimientos/comuna 3/comuna 3 /PADRON JUSTICIALISTA para distrito c3.xlsx", True),
]
for ruta_extra, forzar_extra in padrones_complementarios:
    if os.path.exists(ruta_extra):
        print(f"🔄 Enriqueciendo afiliaciones y alianzas desde {ruta_extra}...")
        actualizar_afiliaciones_en_db(
            ruta_excel=ruta_extra,
            forzar=forzar_extra,
            agregar_faltantes=False,
        )

print("✅ ¡Carga completa del padrón y cálculo de alianzas finalizados con éxito!")