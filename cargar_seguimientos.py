import sys
import os
import argparse
import unicodedata
import re
from datetime import datetime, date
import pandas as pd
from database import SessionLocal, engine
import models

# 1. Asegurar que las tablas existan en la base de datos
models.Base.metadata.create_all(bind=engine)

def normalizar_nombre_columna(nombre: str) -> str:
    """
    Normaliza el nombre de una columna:
    - Pasa a minúsculas y quita espacios en los extremos
    - Remueve tildes / acentos (ej: organización -> organizacion)
    - Reemplaza espacios y guiones por guión bajo
    """
    if not isinstance(nombre, str):
        nombre = str(nombre)
    s = nombre.strip().lower()
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    s = re.sub(r'[\s\-]+', '_', s)
    return s

def limpiar_texto(valor):
    """
    Limpia un campo de texto. Si está vacío o es NaN, retorna None.
    """
    if pd.isna(valor) or valor is None:
        return None
    s = str(valor).strip()
    if not s or s.lower() == "nan":
        return None
    return s

def limpiar_telefono(valor):
    """
    Limpia un número de teléfono evitando formatos de punto flotante de Excel (ej: 1122334455.0).
    """
    if pd.isna(valor) or valor is None:
        return None
    s = str(valor).strip()
    if s.lower() == "nan" or not s:
        return None
    if s.endswith(".0"):
        s = s[:-2]
    return s

def parsear_fecha(valor):
    """
    Parsea una fecha de Excel a objeto datetime.
    Soporta Timestamp de pandas, strings con varios formatos y fechas nativas.
    Si está vacía, devuelve la fecha/hora actual.
    """
    if pd.isna(valor) or valor is None or str(valor).strip().lower() in ("", "nan"):
        return datetime.now()

    if isinstance(valor, (datetime, pd.Timestamp)):
        return valor.to_pydatetime() if hasattr(valor, 'to_pydatetime') else valor

    if isinstance(valor, date):
        return datetime.combine(valor, datetime.min.time())

    valor_str = str(valor).strip()
    formatos = [
        "%d/%m/%Y",
        "%d/%m/%Y %H:%M:%S",
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y",
        "%d-%m-%Y %H:%M:%S",
        "%d/%m/%y",
        "%d-%m-%y"
    ]
    for fmt in formatos:
        try:
            return datetime.strptime(valor_str, fmt)
        except ValueError:
            pass

    # Fallback con pandas to_datetime
    try:
        dt = pd.to_datetime(valor_str, dayfirst=True)
        return dt.to_pydatetime()
    except Exception:
        return datetime.now()

def parsear_ultimo_contacto(valor):
    """
    Limpia o formatea el campo ultimo_contacto (almacenado como String en la BD).
    """
    if pd.isna(valor) or valor is None:
        return None
    if isinstance(valor, (datetime, pd.Timestamp, date)):
        return valor.strftime("%d/%m/%Y")
    s = str(valor).strip()
    return s if s and s.lower() != "nan" else None

def cargar_seguimientos_desde_excel(ruta_excel: str, limpiar: bool = False, db = None):
    """
    Lee un archivo Excel y carga los seguimientos en la base de datos.
    - Soporta columnas en cualquier orden.
    - Campos opcionales pueden estar o faltar en el Excel.
    - Valida que existan los campos obligatorios.
    - Mapea afiliado por 'afiliado_id' o 'dni'.
    - Mapea usuario por 'usuario_id' o 'usuario'.
    """
    if not os.path.exists(ruta_excel):
        raise FileNotFoundError(f"No se encontró el archivo Excel en: {ruta_excel}")

    cerrar_db = False
    if db is None:
        db = SessionLocal()
        cerrar_db = True

    try:
        print(f"⏳ Leyendo archivo Excel: {ruta_excel}...")
        df = pd.read_excel(ruta_excel)

        if df.empty:
            print("⚠️ El archivo Excel está vacío. No hay datos para procesar.")
            return {"total_filas": 0, "guardados": 0, "omitidos": 0, "errores": []}

        # Normalizamos los nombres de las columnas del DataFrame
        col_map = {col: normalizar_nombre_columna(col) for col in df.columns}
        df = df.rename(columns=col_map)
        columnas_disponibles = set(df.columns)

        print(f"📋 Columnas detectadas ({len(columnas_disponibles)}): {', '.join(df.columns)}")

        # Validar presencia de columnas obligatorias
        faltantes = []
        if "quien_cargo" not in columnas_disponibles:
            faltantes.append("quien_cargo")
        if "resultado_contacto" not in columnas_disponibles:
            faltantes.append("resultado_contacto")

        # Debe tener afiliado_id o dni
        if "afiliado_id" not in columnas_disponibles and "dni" not in columnas_disponibles:
            faltantes.append("afiliado_id (o dni)")

        # Debe tener usuario_id o usuario
        if "usuario_id" not in columnas_disponibles and "usuario" not in columnas_disponibles:
            faltantes.append("usuario_id (o usuario)")

        if faltantes:
            msg = f"❌ Faltan columnas obligatorias en el Excel: {', '.join(faltantes)}"
            print(msg)
            raise ValueError(msg)

        print("🔍 Precargando datos de validación desde la base de datos...")
        # Precargar IDs de afiliados y mapa DNI -> afiliado_id para máxima velocidad
        afiliados_db = db.query(models.Afiliado.id, models.Afiliado.dni).all()
        valid_afiliados_ids = {a[0] for a in afiliados_db}
        dni_a_afiliado_id = {str(a[1]).strip().replace(".0", ""): a[0] for a in afiliados_db if a[1]}

        # Precargar IDs de usuarios y mapa usuario (nombre) -> usuario_id
        usuarios_db = db.query(models.User.id, models.User.usuario).all()
        valid_usuarios_ids = {u[0] for u in usuarios_db}
        nombre_a_usuario_id = {str(u[1]).strip(): u[0] for u in usuarios_db if u[1]}

        seguimientos_a_guardar = []
        errores = []

        print("🔍 Analizando y validando filas...")
        for index, row in df.iterrows():
            nro_fila = index + 2  # Fila 1 es el encabezado en Excel

            # 1. Determinar afiliado_id
            afiliado_id = None
            if "afiliado_id" in columnas_disponibles and pd.notna(row.get("afiliado_id")):
                try:
                    raw_id = int(float(row.get("afiliado_id")))
                    if raw_id in valid_afiliados_ids:
                        afiliado_id = raw_id
                except (ValueError, TypeError):
                    pass

            # Si no se encontró por afiliado_id, probar por DNI
            if afiliado_id is None and "dni" in columnas_disponibles and pd.notna(row.get("dni")):
                dni_limpio = str(row.get("dni")).strip().replace(".0", "").replace(".", "")
                afiliado_id = dni_a_afiliado_id.get(dni_limpio)

            if afiliado_id is None:
                id_o_dni = row.get("afiliado_id") or row.get("dni") or "desconocido"
                errores.append(f"Fila {nro_fila}: No se encontró el afiliado (afiliado_id/dni: {id_o_dni}) en el padrón.")
                continue

            # 2. Determinar usuario_id
            usuario_id = None
            if "usuario_id" in columnas_disponibles and pd.notna(row.get("usuario_id")):
                try:
                    raw_u_id = int(float(row.get("usuario_id")))
                    if raw_u_id in valid_usuarios_ids:
                        usuario_id = raw_u_id
                except (ValueError, TypeError):
                    pass

            # Si no se encontró por usuario_id, probar por nombre de usuario
            if usuario_id is None and "usuario" in columnas_disponibles and pd.notna(row.get("usuario")):
                nombre_u = str(row.get("usuario")).strip()
                usuario_id = nombre_a_usuario_id.get(nombre_u)

            if usuario_id is None:
                id_o_u = row.get("usuario_id") or row.get("usuario") or "desconocido"
                errores.append(f"Fila {nro_fila}: No se encontró el usuario (usuario_id/usuario: {id_o_u}) en la base de datos.")
                continue

            # 3. Campos de texto obligatorios
            quien_cargo = limpiar_texto(row.get("quien_cargo"))
            if not quien_cargo:
                errores.append(f"Fila {nro_fila}: Falta el campo obligatorio 'quien_cargo'.")
                continue

            resultado_contacto = limpiar_texto(row.get("resultado_contacto"))
            if not resultado_contacto:
                errores.append(f"Fila {nro_fila}: Falta el campo obligatorio 'resultado_contacto'.")
                continue

            # 4. Campos opcionales (si la columna no existe o está vacía, quedan en None)
            fecha_val = parsear_fecha(row.get("fecha")) if "fecha" in columnas_disponibles else datetime.now()
            ultimo_contacto_val = parsear_ultimo_contacto(row.get("ultimo_contacto")) if "ultimo_contacto" in columnas_disponibles else None

            estado_carnet_val = limpiar_texto(row.get("estado_carnet")) if "estado_carnet" in columnas_disponibles else None
            organizacion_val = limpiar_texto(row.get("organizacion")) if "organizacion" in columnas_disponibles else None
            vinculo_val = limpiar_texto(row.get("vinculo")) if "vinculo" in columnas_disponibles else None
            referencia_gremial_val = limpiar_texto(row.get("referencia_gremial")) if "referencia_gremial" in columnas_disponibles else None
            quien_atendio_val = limpiar_texto(row.get("quien_atendio")) if "quien_atendio" in columnas_disponibles else None
            certificador_afiliacion_val = limpiar_texto(row.get("certificador_afiliacion")) if "certificador_afiliacion" in columnas_disponibles else None
            requiere_seguimiento_val = limpiar_texto(row.get("requiere_seguimiento")) if "requiere_seguimiento" in columnas_disponibles else None

            telefono_val = limpiar_telefono(row.get("telefono")) if "telefono" in columnas_disponibles else None
            telefono_alt_val = limpiar_telefono(row.get("telefono_alt")) if "telefono_alt" in columnas_disponibles else None
            mail_val = limpiar_texto(row.get("mail")) if "mail" in columnas_disponibles else None
            if mail_val:
                mail_val = mail_val.lower()

            observaciones_val = limpiar_texto(row.get("observaciones")) if "observaciones" in columnas_disponibles else None

            # Construir el objeto Seguimiento
            nuevo_seguimiento = models.Seguimiento(
                afiliado_id=afiliado_id,
                usuario_id=usuario_id,
                fecha=fecha_val,
                ultimo_contacto=ultimo_contacto_val,
                quien_cargo=quien_cargo,
                resultado_contacto=resultado_contacto,
                estado_carnet=estado_carnet_val,
                organizacion=organizacion_val,
                vinculo=vinculo_val,
                referencia_gremial=referencia_gremial_val,
                quien_atendio=quien_atendio_val,
                certificador_afiliacion=certificador_afiliacion_val,
                requiere_seguimiento=requiere_seguimiento_val,
                telefono=telefono_val,
                telefono_alt=telefono_alt_val,
                mail=mail_val,
                observaciones=observaciones_val
            )

            seguimientos_a_guardar.append(nuevo_seguimiento)

        total_filas = len(df)
        total_validos = len(seguimientos_a_guardar)
        total_omitidos = len(errores)

        print(f"\n📊 Total filas procesadas: {total_filas}")
        print(f"✅ Filas válidas a guardar: {total_validos}")
        if total_omitidos > 0:
            print(f"⚠️ Filas omitidas: {total_omitidos}")
            print("Primeras advertencias/errores:")
            for err in errores[:10]:
                print(f"   - {err}")
            if total_omitidos > 10:
                print(f"   ... y {total_omitidos - 10} más.")

        if total_validos == 0:
            print("❌ No se encontraron filas válidas para guardar.")
            return {
                "total_filas": total_filas,
                "guardados": 0,
                "omitidos": total_omitidos,
                "errores": errores
            }

        # Guardado en base de datos
        if limpiar:
            print("🧹 Limpiando seguimientos anteriores (--limpiar activado)...")
            db.query(models.Seguimiento).delete()
            db.commit()

        print(f"💾 Guardando {total_validos} seguimientos en la base de datos...")
        db.bulk_save_objects(seguimientos_a_guardar)
        db.commit()
        print("✅ ¡Seguimientos guardados con éxito!")

        return {
            "total_filas": total_filas,
            "guardados": total_validos,
            "omitidos": total_omitidos,
            "errores": errores
        }

    except Exception as e:
        db.rollback()
        print(f"❌ Error durante el proceso: {e}")
        raise e
    finally:
        if cerrar_db:
            db.close()


def main():
    parser = argparse.ArgumentParser(
        description="Script para cargar seguimientos desde un archivo Excel a la base de datos."
    )
    parser.add_argument(
        "archivo",
        nargs="?",
        default=None,
        help="Ruta al archivo Excel (.xlsx / .xls). Si se omite, buscará 'seguimientos.xlsx' o solicitará la ruta."
    )
    parser.add_argument(
        "--limpiar",
        "-l",
        action="store_true",
        help="Elimina todos los seguimientos existentes antes de importar los nuevos."
    )

    args = parser.parse_args()

    ruta_archivo = args.archivo
    if not ruta_archivo:
        if os.path.exists("seguimientos.xlsx"):
            ruta_archivo = "seguimientos.xlsx"
            print(f"ℹ️ Usando archivo por defecto: '{ruta_archivo}'")
        elif os.path.exists("padrones/seguimientos.xlsx"):
            ruta_archivo = "padrones/seguimientos.xlsx"
            print(f"ℹ️ Usando archivo por defecto: '{ruta_archivo}'")
        else:
            try:
                ruta_archivo = input("📁 Ingresá la ruta del archivo Excel: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nOperación cancelada.")
                sys.exit(1)

    if not ruta_archivo:
        print("❌ Error: No se especificó ninguna ruta de archivo.")
        sys.exit(1)

    if not os.path.exists(ruta_archivo):
        print(f"❌ Error: El archivo '{ruta_archivo}' no existe.")
        sys.exit(1)

    try:
        cargar_seguimientos_desde_excel(ruta_archivo, limpiar=args.limpiar)
    except Exception as e:
        print(f"\n❌ Finalizado con error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
