import pandas as pd
from database import SessionLocal, engine
import models

# 1. Aseguramos que la tabla afiliados exista
models.Base.metadata.create_all(bind=engine)

db = SessionLocal()

print("⏳ Leyendo archivos Excel (esto puede demorar unos segundos)...")

df_basicas = pd.read_excel("UB LC.xlsx")
df_basicas['Dirección'] = df_basicas['Dirección'].astype(str)

print("🔍 Analizando novedades...")

basicas_a_guardar = []
# Iteramos directamente sobre la lista de diccionarios, sin agrupar por nombre
for datos in df_basicas.to_dict('records'):    
    basica = models.Basica(
        nombre=str(datos.get('Nombre')),
        comuna=int(datos.get('Comuna')),
        direccion=str(datos.get('Dirección')).strip(),
        # Usamos str() antes del strip() por si hay celdas vacías (NaN) en Excel
        barrio=str(datos.get('Barrio')).strip() if pd.notna(datos.get('Barrio')) else "",
        nombre_de_usuario=str(datos.get('Nombre de usuario')).strip() if pd.notna(datos.get('Nombre de usuario')) else ""
    )

    basicas_a_guardar.append(basica)

print(f"💾 Guardando {len(basicas_a_guardar)} basicas en la base de datos...")

try:
    print("🧹 Limpiando base de datos anterior...")
    db.query(models.Basica).delete()
    db.commit()

    # bulk_save_objects es extremadamente rápido para bases de datos grandes
    db.bulk_save_objects(basicas_a_guardar)
    db.commit()
    print("✅ ¡Proceso finalizado con éxito!")
except Exception as e:
    db.rollback()
    print(f"❌ Error al guardar en la base de datos: {e}")
finally:
    db.close()


