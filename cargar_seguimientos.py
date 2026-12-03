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

def limpiar_dni(valor):
    """
    Limpia un DNI evitando corromper ceros intermedios al quitar sufijos '.0' de Excel
    (ej: '29.573.031' -> '29573031', '12345678.0' -> '12345678').
    """
    if pd.isna(valor) or valor is None:
        return None
    s = str(valor).strip()
    if not s or s.lower() == "nan":
        return None
    s = re.sub(r"\.0$", "", s)
    digits = re.sub(r"\D", "", s).lstrip("0")
    return digits if digits else None

def limpiar_telefono(valor):
    """
    Limpia un número de teléfono evitando formatos de punto flotante de Excel (ej: 1122334455.0).
    """
    if pd.isna(valor) or valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    s = str(valor).strip()
    if s.lower() == "nan" or not s:
        return None
    s = re.sub(r"\.0$", "", s)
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
    Limpia o formatea el campo ultimo_contacto (almacenado como String ISO YYYY-MM-DD en la BD
    para ser compatible con SeguimientoResponse.ultimo_contacto: Optional[date]).
    """
    if pd.isna(valor) or valor is None:
        return None
    if isinstance(valor, (datetime, pd.Timestamp)):
        return valor.strftime("%Y-%m-%d")
    if isinstance(valor, date):
        return valor.strftime("%Y-%m-%d")
    s = str(valor).strip()
    if not s or s.lower() == "nan":
        return None
    s_clean = s.replace("T", " ").replace("Z", "").split(".")[0].strip()
    for fmt in (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y",
        "%d/%m/%Y %H:%M:%S",
        "%d-%m-%Y",
        "%d-%m-%Y %H:%M:%S",
        "%d/%m/%y",
        "%d-%m-%y",
    ):
        try:
            return datetime.strptime(s_clean, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    try:
        dt = pd.to_datetime(s, dayfirst=True)
        if pd.notna(dt):
            return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    return None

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
        if "quien_cargo" not in columnas_disponibles and not ({"usuario_que_carga", "usuario"} & columnas_disponibles):
            faltantes.append("quien_cargo (o 'usuario que carga')")
        if "resultado_contacto" not in columnas_disponibles:
            faltantes.append("resultado_contacto")

        # Debe tener afiliado_id o dni
        if "afiliado_id" not in columnas_disponibles and "dni" not in columnas_disponibles:
            faltantes.append("afiliado_id (o dni)")

        # Debe tener usuario_id, usuario o 'usuario que carga'
        if not ({"usuario_id", "usuario", "usuario_que_carga"} & columnas_disponibles):
            faltantes.append("usuario_id (o usuario / 'usuario que carga')")

        if faltantes:
            msg = f"❌ Faltan columnas obligatorias en el Excel: {', '.join(faltantes)}"
            print(msg)
            raise ValueError(msg)

        print("🔍 Precargando datos de validación desde la base de datos...")
        # Precargar IDs de afiliados, mapa DNI -> afiliado_id y datos base del padrón para máxima velocidad
        afiliados_db = db.query(
            models.Afiliado.id,
            models.Afiliado.dni,
            models.Afiliado.comuna,
            models.Afiliado.organizacion,
            models.Afiliado.referencia_gremial,
            models.Afiliado.grupo,
        ).all()
        valid_afiliados_ids = {a[0] for a in afiliados_db}
        info_afiliado_db = {
            a[0]: {
                "comuna": a[2],
                "organizacion": a[3],
                "referencia_gremial": a[4],
                "grupo": a[5],
            }
            for a in afiliados_db
        }
        dni_a_afiliado_id = {}
        for a in afiliados_db:
            d_clean = limpiar_dni(a[1])
            if d_clean:
                dni_a_afiliado_id[d_clean] = a[0]

        # Precargar IDs de usuarios y mapas usuario (nombre exacto y normalizado) -> usuario_id
        usuarios_db = db.query(models.User.id, models.User.usuario).all()
        valid_usuarios_ids = {u[0] for u in usuarios_db}
        id_a_nombre_usuario = {u[0]: str(u[1]).strip() for u in usuarios_db if u[1]}
        nombre_a_usuario_id = {str(u[1]).strip(): u[0] for u in usuarios_db if u[1]}
        nombre_norm_a_usuario_id = {
            normalizar_nombre_columna(str(u[1]).strip()): u[0] for u in usuarios_db if u[1]
        }
        # Mapear también nombres de Básicas a su usuario correspondiente
        basicas_db = db.query(models.Basica.nombre, models.Basica.nombre_de_usuario).all()
        for b_nom, b_uname in basicas_db:
            if b_nom and b_uname:
                b_uid = nombre_a_usuario_id.get(b_uname.strip()) or nombre_norm_a_usuario_id.get(normalizar_nombre_columna(b_uname))
                if b_uid in valid_usuarios_ids:
                    nombre_norm_a_usuario_id.setdefault(normalizar_nombre_columna(b_nom), b_uid)

        seguimientos_a_guardar = []
        errores = []

        print("🔍 Analizando y validando filas...")
        for index, row in df.iterrows():
            nro_fila = index + 2  # Fila 1 es el encabezado en Excel

            # 1. Determinar afiliado_id (priorizar DNI porque es el identificador único inmutable entre recargas del padrón)
            afiliado_id = None
            if "dni" in columnas_disponibles and pd.notna(row.get("dni")):
                dni_limpio = limpiar_dni(row.get("dni"))
                if dni_limpio:
                    afiliado_id = dni_a_afiliado_id.get(dni_limpio)

            # Si no se encontró por DNI, probar por afiliado_id
            if afiliado_id is None and "afiliado_id" in columnas_disponibles and pd.notna(row.get("afiliado_id")):
                try:
                    raw_id = int(float(row.get("afiliado_id")))
                    if raw_id in valid_afiliados_ids:
                        afiliado_id = raw_id
                except (ValueError, TypeError):
                    pass

            if afiliado_id is None:
                id_o_dni = row.get("afiliado_id") or row.get("dni") or "desconocido"
                errores.append(f"Fila {nro_fila}: No se encontró el afiliado (afiliado_id/dni: {id_o_dni}) en el padrón.")
                continue

            af_info = info_afiliado_db.get(afiliado_id, {})

            # 2. Determinar usuario_id (soporta 'usuario_id', 'usuario que carga' y 'usuario')
            usuario_id = None
            nombre_usuario_fila = (
                limpiar_texto(row.get("usuario_que_carga"))
                or limpiar_texto(row.get("usuario"))
            )

            # Priorizar 'usuario que carga' / 'usuario' si viene explícito, o usar 'usuario_id'
            if nombre_usuario_fila:
                usuario_id = (
                    nombre_a_usuario_id.get(nombre_usuario_fila)
                    or nombre_norm_a_usuario_id.get(normalizar_nombre_columna(nombre_usuario_fila))
                )

            if usuario_id is None and "usuario_id" in columnas_disponibles and pd.notna(row.get("usuario_id")):
                try:
                    raw_u_id = int(float(row.get("usuario_id")))
                    if raw_u_id in valid_usuarios_ids:
                        usuario_id = raw_u_id
                except (ValueError, TypeError):
                    pass

            # Fallback al usuario comuna correspondiente si el usuario que carga no está informado
            if usuario_id is None and af_info.get("comuna"):
                usuario_comuna = f"comuna{af_info['comuna']}"
                usuario_id = nombre_a_usuario_id.get(usuario_comuna)

            if usuario_id is None:
                id_o_u = row.get("usuario_id") or nombre_usuario_fila or "desconocido"
                errores.append(f"Fila {nro_fila}: No se encontró el usuario (usuario_id/usuario que carga: {id_o_u}) en la base de datos.")
                continue

            # 3. Campos de texto obligatorios
            quien_cargo = (
                limpiar_texto(row.get("quien_cargo"))
                or nombre_usuario_fila
                or id_a_nombre_usuario.get(usuario_id)
            )
            if not quien_cargo:
                errores.append(f"Fila {nro_fila}: Falta el campo obligatorio 'quien_cargo'.")
                continue

            resultado_contacto = limpiar_texto(row.get("resultado_contacto"))
            if not resultado_contacto:
                errores.append(f"Fila {nro_fila}: Falta el campo obligatorio 'resultado_contacto'.")
                continue

            # 4. Campos opcionales (completando desde el padrón de BD si no vinieron en el Excel)
            fecha_val = parsear_fecha(row.get("fecha")) if "fecha" in columnas_disponibles else datetime.now()
            ultimo_contacto_val = parsear_ultimo_contacto(row.get("ultimo_contacto")) if "ultimo_contacto" in columnas_disponibles else None

            estado_carnet_val = limpiar_texto(row.get("estado_carnet")) if "estado_carnet" in columnas_disponibles else None
            organizacion_val = limpiar_texto(row.get("organizacion")) if "organizacion" in columnas_disponibles else None
            if not organizacion_val and af_info.get("organizacion"):
                organizacion_val = limpiar_texto(af_info["organizacion"])

            vinculo_val = limpiar_texto(row.get("vinculo")) if "vinculo" in columnas_disponibles else None
            referencia_gremial_val = limpiar_texto(row.get("referencia_gremial")) if "referencia_gremial" in columnas_disponibles else None
            if not referencia_gremial_val and af_info.get("referencia_gremial"):
                referencia_gremial_val = limpiar_texto(af_info["referencia_gremial"])

            quien_atendio_val = limpiar_texto(row.get("quien_atendio")) if "quien_atendio" in columnas_disponibles else None
            certificador_afiliacion_val = limpiar_texto(row.get("certificador_afiliacion")) if "certificador_afiliacion" in columnas_disponibles else None
            if not certificador_afiliacion_val and af_info.get("grupo"):
                grupo_bd = limpiar_texto(af_info["grupo"])
                if grupo_bd:
                    certificador_afiliacion_val = grupo_bd.upper() if grupo_bd.upper() in ("UC", "NEP") else "Otro"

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

        # Si hay varios seguimientos de una misma persona en el Excel, conservar únicamente el más nuevo
        duplicados_descartados = 0
        if seguimientos_a_guardar:
            por_afiliado = {}
            for orden_idx, seg in enumerate(seguimientos_a_guardar):
                por_afiliado.setdefault(seg.afiliado_id, []).append((orden_idx, seg))

            deduplicados = []
            for af_id, items in por_afiliado.items():
                if len(items) == 1:
                    deduplicados.append(items[0][1])
                else:
                    duplicados_descartados += len(items) - 1
                    items_ord = sorted(items, key=lambda par: (par[1].fecha or datetime.min, par[0]))
                    mas_nuevo = items_ord[-1][1]
                    if not mas_nuevo.ultimo_contacto:
                        fechas_previas = [
                            p.fecha.strftime("%Y-%m-%d")
                            for _, p in items_ord[:-1]
                            if p.fecha and mas_nuevo.fecha and p.fecha.date() < mas_nuevo.fecha.date()
                        ]
                        if fechas_previas:
                            mas_nuevo.ultimo_contacto = fechas_previas[-1]
                    for _, prev in reversed(items_ord[:-1]):
                        for attr in (
                            "telefono", "telefono_alt", "mail", "estado_carnet",
                            "organizacion", "vinculo", "referencia_gremial", "certificador_afiliacion"
                        ):
                            if not getattr(mas_nuevo, attr) and getattr(prev, attr):
                                setattr(mas_nuevo, attr, getattr(prev, attr))
                    deduplicados.append(mas_nuevo)
            seguimientos_a_guardar = deduplicados

        total_filas = len(df)
        total_validos = len(seguimientos_a_guardar)
        total_omitidos = len(errores)

        print(f"\n📊 Total filas procesadas: {total_filas}")
        if duplicados_descartados > 0:
            print(f"🔄 Duplicados consolidados en su versión más nueva: {duplicados_descartados}")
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
        models.asegurar_columnas_afiliados(engine)

        if limpiar:
            print("🧹 Limpiando seguimientos anteriores (--limpiar activado)...")
            db.query(models.Seguimiento).delete()
            db.commit()

        # Normalizar hora de 'fecha' a 00:00:00 para compatibilidad estricta con
        # SeguimientoResponse.fecha: Optional[date] en Pydantic v2 (evita date_from_datetime_inexact)
        for seg in seguimientos_a_guardar:
            if isinstance(seg.fecha, datetime):
                seg.fecha = seg.fecha.replace(hour=0, minute=0, second=0, microsecond=0)

        print(f"💾 Guardando {total_validos} seguimientos en la base de datos...")
        db.bulk_save_objects(seguimientos_a_guardar)

        # Actualizar afiliación efectiva y datos de contacto en Afiliado desde el seguimiento más reciente
        actualizaciones_afiliado = {}
        for seg in sorted(seguimientos_a_guardar, key=lambda s: s.fecha or datetime.min):
            if any([seg.organizacion, seg.referencia_gremial, seg.telefono, seg.telefono_alt, seg.mail]):
                actual = actualizaciones_afiliado.setdefault(seg.afiliado_id, {})
                if seg.organizacion:
                    actual["organizacion"] = seg.organizacion
                if seg.referencia_gremial:
                    actual["referencia_gremial"] = seg.referencia_gremial
                if seg.telefono:
                    actual["telefono"] = seg.telefono
                if seg.telefono_alt:
                    actual["telefono_alternativo"] = seg.telefono_alt
                if seg.mail:
                    actual["mail"] = seg.mail

        if actualizaciones_afiliado:
            ids_actualizar = list(actualizaciones_afiliado.keys())
            for i in range(0, len(ids_actualizar), 500):
                lote_ids = ids_actualizar[i : i + 500]
                afiliados_lote = db.query(models.Afiliado).filter(models.Afiliado.id.in_(lote_ids)).all()
                for af in afiliados_lote:
                    cambios = actualizaciones_afiliado.get(af.id, {})
                    if "organizacion" in cambios:
                        af.organizacion = cambios["organizacion"]
                    if "referencia_gremial" in cambios:
                        af.referencia_gremial = cambios["referencia_gremial"]
                    if "telefono" in cambios:
                        af.telefono = cambios["telefono"]
                    if "telefono_alternativo" in cambios:
                        af.telefono_alternativo = cambios["telefono_alternativo"]
                    if "mail" in cambios:
                        af.mail = cambios["mail"]
                    af.alianza = models.calcular_alianza(af.organizacion, af.referencia_gremial)

        # Asegurar que todos los afiliados con organización o referencia gremial tengan su alianza calculada
        afiliados_con_org_o_gremio = (
            db.query(models.Afiliado)
            .filter(
                (models.Afiliado.organizacion.isnot(None))
                | (models.Afiliado.referencia_gremial.isnot(None))
                | (models.Afiliado.alianza.isnot(None))
            )
            .all()
        )
        for af in afiliados_con_org_o_gremio:
            alianza_calc = models.calcular_alianza(af.organizacion, af.referencia_gremial)
            if af.alianza != alianza_calc:
                af.alianza = alianza_calc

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
        elif os.path.exists("seguimientos/seguimientos.xlsx"):
            ruta_archivo = "seguimientos/seguimientos.xlsx"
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
