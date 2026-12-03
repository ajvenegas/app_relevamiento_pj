import os
import argparse
from collections import Counter
import openpyxl
from database import SessionLocal, engine
import models


# Equivalencias hacia los nombres estándar de organizaciones políticas usados en la aplicación
ORGANIZACIONES_NORM = {
    "LC": "La Cámpora",
    "LA CAMPORA": "La Cámpora",
    "LA CÁMPORA": "La Cámpora",
    "PXC": "PxC",
    "HORMIGUERO": "El Hormiguero",
    "EL HORMIGUERO": "El Hormiguero",
    "NEP": "NEP",
    "KELLY": "NEP",
    "UC": "UC",
    "UYO": "UyO",
    "FSP": "FSP",
    "PM": "PM",
    "MDF": "MDF",
    "LPO": "LPO",
    "KM0": "KM0",
    "KM 0": "KM0",
}

# Sindicatos / referencias gremiales presentes en la columna ORGANIZACION del padrón
SINDICATOS_NORM = {
    "UPCN": "UPCN",
    "ATE": "ATE",
    "TAXISTAS": "Taxistas",
    "SUTERH": "SUTERH",
    "AFIP": "AFIP",
    "UTE": "UTE",
    "SITRAJU": "SITRAJU",
    "VIALIDAD": "VIALIDAD",
    "SANIDAD": "SANIDAD",
    "BANCARIA": "BANCARIA",
    "UNION FERROVIARIA": "UNION FERROVIARIA",
    "UNIÓN FERROVIARIA": "UNION FERROVIARIA",
    "SECASFPI": "SECASFPI",
    "PASTELEROS": "PASTELEROS",
    "APSEE": "APSEE",
    "GREMIOS": "GREMIOS",
}


def limpiar_dni(valor) -> str:
    if valor is None:
        return ""
    s = str(valor).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s.replace(".", "").strip()


def limpiar_texto(valor) -> str:
    if valor is None:
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y")
    s = str(valor).strip()
    return "" if s.lower() == "nan" else s


def parsear_direccion(direccion_cruda: str):
    """
    Toma un string de dirección cruda del padrón y devuelve (direccion_real, piso_dpto, cp).
    """
    if not direccion_cruda:
        return "", "", ""

    partes = [p.strip() for p in str(direccion_cruda).split(",")]
    direccion_real = partes[0] if len(partes) > 0 else ""

    cp = ""
    piso = ""
    depto = ""

    for parte in partes[1:]:
        parte_upper = parte.upper()
        if parte_upper.startswith("CP:"):
            cp = parte[3:].strip()
        elif parte_upper.startswith("PISO:"):
            piso = parte[5:].strip()
        elif parte_upper.startswith("DEPTO:"):
            depto = parte[6:].strip()

    depto_final_parts = []
    if piso:
        depto_final_parts.append(f"Piso {piso}")
    if depto:
        depto_final_parts.append(f"Dpto {depto}")

    return direccion_real, " ".join(depto_final_parts), cp


def mapear_afiliacion_padron(org_raw, grupo_raw):
    """
    Recibe los valores crudos de las columnas ORGANIZACION y GRUPO de nuevo_padron_2026.xlsx
    y devuelve una tupla (organizacion_politica, referencia_gremial, grupo).

    Reglas:
    - Si ORGANIZACION corresponde a un sindicato, pasa a referencia_gremial.
    - Si ORGANIZACION corresponde a un espacio político, se normalizan las abreviaturas
      equivalentes (LC -> La Cámpora, PXC -> PxC, HORMIGUERO -> El Hormiguero, UYO -> UyO)
      y se conservan tal cual el resto de los espacios (MOV. EVITA, PJ, PM, etc.).
    - Si ORGANIZACION está vacía (o era un sindicato como UPCN) y GRUPO es NEP, UC o PXC,
      se utiliza GRUPO (normalizado) como afiliación política.
    - Si GRUPO es GREMIOS y aún no había referencia_gremial, se asigna 'GREMIOS'.
    - GRUPO también se conserva en su propio campo 'grupo'.
    """
    org_str = limpiar_texto(org_raw)
    grp_str = limpiar_texto(grupo_raw)

    org_upper = org_str.upper()
    grp_upper = grp_str.upper()

    organizacion = None
    referencia_gremial = None
    grupo = grp_str if grp_str else None

    if org_upper in SINDICATOS_NORM:
        referencia_gremial = SINDICATOS_NORM[org_upper]
    elif org_str:
        organizacion = ORGANIZACIONES_NORM.get(org_upper, org_str)

    # Si aún no hay afiliación política y GRUPO indica un espacio político (NEP, UC, PXC, MDF)
    if organizacion is None and grp_upper in ("NEP", "UC", "PXC", "MDF"):
        organizacion = ORGANIZACIONES_NORM.get(grp_upper, grp_upper)

    # Si GRUPO es GREMIOS y no había un sindicato específico en ORGANIZACION
    if referencia_gremial is None and grp_upper == "GREMIOS":
        referencia_gremial = "GREMIOS"

    return organizacion, referencia_gremial, grupo


def leer_afiliaciones_excel(ruta_excel: str = "padrones/nuevo_padron_2026.xlsx", hoja: str = "Afiliados") -> dict:
    """
    Lee nuevo_padron_2026.xlsx en modo streaming (read_only) y retorna un diccionario:
    { dni: {"organizacion": ..., "referencia_gremial": ..., "grupo": ...} }
    únicamente para los afiliados que tengan al menos uno de esos datos.
    """
    if not os.path.exists(ruta_excel):
        raise FileNotFoundError(f"No se encontró el archivo Excel en: {ruta_excel}")

    wb = openpyxl.load_workbook(ruta_excel, read_only=True, data_only=True)
    try:
        ws = wb[hoja] if hoja in wb.sheetnames else wb[wb.sheetnames[-1]]
        rows = ws.iter_rows(values_only=True)
        headers = [str(h).strip() if h is not None else "" for h in next(rows)]
        headers_upper = [h.upper() for h in headers]

        def buscar_idx(posibles):
            for nombre in posibles:
                if nombre.upper() in headers_upper:
                    return headers_upper.index(nombre.upper())
            return None

        idx_dni = buscar_idx(["Matrícula", "Matricula", "DNI"])
        idx_org = buscar_idx(["ORGANIZACION", "ORGANIZACIÓN", "ORGA"])
        idx_grp = buscar_idx(["GRUPO"])

        if idx_dni is None:
            raise ValueError(f"No se encontró la columna 'Matrícula' o 'DNI' en {ruta_excel}. Columnas: {headers}")

        resultado = {}
        for row in rows:
            dni = limpiar_dni(row[idx_dni] if idx_dni < len(row) else None)
            if not dni or not dni.isdigit():
                continue

            org_raw = row[idx_org] if (idx_org is not None and idx_org < len(row)) else None
            grp_raw = row[idx_grp] if (idx_grp is not None and idx_grp < len(row)) else None

            organizacion, referencia_gremial, grupo = mapear_afiliacion_padron(org_raw, grp_raw)
            alianza = models.calcular_alianza(organizacion, referencia_gremial)
            if organizacion or referencia_gremial or grupo or alianza:
                resultado[dni] = {
                    "organizacion": organizacion,
                    "referencia_gremial": referencia_gremial,
                    "grupo": grupo,
                    "alianza": alianza,
                }
        return resultado
    finally:
        wb.close()


def leer_afiliados_completos_excel(ruta_excel: str = "padrones/nuevo_padron_2026.xlsx", hoja: str = "Afiliados") -> tuple:
    """
    Lee todas las filas válidas de CABA (Comunas 1..15) desde nuevo_padron_2026.xlsx en modo streaming
    y devuelve (lista_dict_campos_afiliado, omitidos_exterior), conservando personas con DNI repetido.
    """
    if not os.path.exists(ruta_excel):
        raise FileNotFoundError(f"No se encontró el archivo Excel en: {ruta_excel}")

    wb = openpyxl.load_workbook(ruta_excel, read_only=True, data_only=True)
    try:
        ws = wb[hoja] if hoja in wb.sheetnames else wb[wb.sheetnames[-1]]
        rows = ws.iter_rows(values_only=True)
        headers = [str(h).strip() if h is not None else "" for h in next(rows)]
        headers_upper = [h.upper() for h in headers]

        def buscar_idx(posibles):
            for nombre in posibles:
                if nombre.upper() in headers_upper:
                    return headers_upper.index(nombre.upper())
            return None

        idx_dni = buscar_idx(["Matrícula", "Matricula", "DNI"])
        idx_comuna = buscar_idx(["Cod. Sección", "Cod. Seccion", "COMUNA"])
        idx_barrio = buscar_idx(["Circuito", "BARRIO"])
        idx_circuito = buscar_idx(["Cod. Circuito", "CIRCUITO ELECTORAL"])
        idx_apellido = buscar_idx(["Apellido"])
        idx_nombre = buscar_idx(["Nombre"])
        idx_genero = buscar_idx(["Género", "Genero"])
        idx_tipo_doc = buscar_idx(["Tipo documento"])
        idx_fecha_nac = buscar_idx(["Fecha nacimiento", "Fecha de nacimiento"])
        idx_fecha_afil = buscar_idx(["Fecha afiliación", "Fecha afiliacion"])
        idx_profesion = buscar_idx(["Profesión", "Profesion"])
        idx_domicilio = buscar_idx(["Domicilio"])
        idx_org = buscar_idx(["ORGANIZACION", "ORGANIZACIÓN", "ORGA"])
        idx_grp = buscar_idx(["GRUPO"])

        if idx_dni is None:
            raise ValueError(f"No se encontró la columna 'Matrícula' o 'DNI' en {ruta_excel}.")

        def celda(row, idx):
            return row[idx] if (idx is not None and idx < len(row)) else None

        afiliados = []
        vistos = set()
        omitidos_exterior = 0

        for row in rows:
            dni = limpiar_dni(celda(row, idx_dni))
            if not dni or not dni.isdigit():
                continue

            apellido = limpiar_texto(celda(row, idx_apellido))
            nombre = limpiar_texto(celda(row, idx_nombre))
            clave_persona = (dni, apellido.upper(), nombre.upper())
            if clave_persona in vistos:
                continue

            comuna_str = limpiar_texto(celda(row, idx_comuna))
            if not comuna_str.isdigit():
                omitidos_exterior += 1
                continue

            vistos.add(clave_persona)
            circuito_str = limpiar_texto(celda(row, idx_circuito)).lstrip("0")
            circuito_val = int(circuito_str) if circuito_str.isdigit() else None

            domicilio, piso_dpto, cp = parsear_direccion(limpiar_texto(celda(row, idx_domicilio)))
            organizacion, referencia_gremial, grupo = mapear_afiliacion_padron(
                celda(row, idx_org), celda(row, idx_grp)
            )
            alianza = models.calcular_alianza(organizacion, referencia_gremial)

            afiliados.append({
                "dni": dni,
                "tipo_documento": limpiar_texto(celda(row, idx_tipo_doc)),
                "apellido": apellido,
                "nombre": nombre,
                "genero": limpiar_texto(celda(row, idx_genero)),
                "fecha_nacimiento": limpiar_texto(celda(row, idx_fecha_nac)),
                "fecha_afiliacion": limpiar_texto(celda(row, idx_fecha_afil)),
                "profesion": limpiar_texto(celda(row, idx_profesion)),
                "novedad": "Nuevo",
                "activo": True,
                "comuna": int(comuna_str),
                "barrio": limpiar_texto(celda(row, idx_barrio)),
                "circuito": circuito_val,
                "domicilio": domicilio,
                "piso_dpto": piso_dpto,
                "cp": cp,
                "organizacion": organizacion,
                "referencia_gremial": referencia_gremial,
                "grupo": grupo,
                "alianza": alianza,
            })

        return afiliados, omitidos_exterior
    finally:
        wb.close()


def actualizar_afiliaciones_en_db(
    ruta_excel: str = "padrones/nuevo_padron_2026.xlsx",
    forzar: bool = False,
    agregar_faltantes: bool = True,
):
    """
    Enriquece los afiliados ya cargados en la base de datos con la afiliación política,
    sindical y grupo provenientes de nuevo_padron_2026.xlsx, y opcionalmente agrega
    los afiliados de CABA que estén en nuevo_padron_2026.xlsx pero aún no figuren en la BD,
    sin borrar afiliados, seguimientos ni militantes existentes.
    """
    models.Base.metadata.create_all(bind=engine)
    models.asegurar_columnas_afiliados(engine)

    print(f"⏳ Leyendo padrón y afiliaciones desde {ruta_excel}...")
    afiliados_excel, omitidos_exterior = leer_afiliados_completos_excel(ruta_excel)
    mapa_excel_persona = {}
    mapa_excel_dni = {}
    dnis_con_afiliacion = set()
    for datos in afiliados_excel:
        if datos["organizacion"] or datos["referencia_gremial"] or datos["grupo"]:
            info = {
                "organizacion": datos["organizacion"],
                "referencia_gremial": datos["referencia_gremial"],
                "grupo": datos["grupo"],
            }
            clave = (datos["dni"], (datos["apellido"] or "").upper(), (datos["nombre"] or "").upper())
            mapa_excel_persona[clave] = info
            mapa_excel_dni[datos["dni"]] = info
            dnis_con_afiliacion.add(datos["dni"])
    print(f"📋 Afiliados de CABA leídos en {ruta_excel}: {len(afiliados_excel)} (omitidos del exterior: {omitidos_exterior})")
    print(f"📋 Registros con afiliación/grupo detectados: {len(mapa_excel_persona)}")

    db = SessionLocal()
    try:
        # Detectar afiliados que ya tienen afiliación modificada mediante un seguimiento
        segs_org = {}
        segs_gremio = {}
        if not forzar:
            segs = (
                db.query(
                    models.Seguimiento.afiliado_id,
                    models.Seguimiento.organizacion,
                    models.Seguimiento.referencia_gremial,
                )
                .order_by(models.Seguimiento.id.asc())
                .all()
            )
            for af_id, org_s, grem_s in segs:
                if org_s and str(org_s).strip():
                    segs_org[af_id] = str(org_s).strip()
                if grem_s and str(grem_s).strip():
                    segs_gremio[af_id] = str(grem_s).strip()

        lista_dnis = list(dnis_con_afiliacion)
        afiliados_db = []
        for i in range(0, len(lista_dnis), 500):
            lote_dnis = lista_dnis[i : i + 500]
            afiliados_db.extend(
                db.query(models.Afiliado).filter(models.Afiliado.dni.in_(lote_dnis)).all()
            )

        actualizados = 0
        conteo_org = Counter()
        conteo_gremio = Counter()
        conteo_grupo = Counter()

        for af in afiliados_db:
            clave_af = (str(af.dni).strip(), (af.apellido or "").strip().upper(), (af.nombre or "").strip().upper())
            info = mapa_excel_persona.get(clave_af) or mapa_excel_dni.get(str(af.dni).strip())
            if not info:
                continue

            if info["grupo"] and (forzar or not (af.grupo and str(af.grupo).strip())):
                af.grupo = info["grupo"]
                conteo_grupo[info["grupo"]] += 1

            if af.id in segs_org and not forzar:
                af.organizacion = segs_org[af.id]
            elif info["organizacion"] and (forzar or not (af.organizacion and str(af.organizacion).strip())):
                af.organizacion = info["organizacion"]
                conteo_org[info["organizacion"]] += 1

            if af.id in segs_gremio and not forzar:
                af.referencia_gremial = segs_gremio[af.id]
            elif info["referencia_gremial"] and (forzar or not (af.referencia_gremial and str(af.referencia_gremial).strip())):
                af.referencia_gremial = info["referencia_gremial"]
                conteo_gremio[info["referencia_gremial"]] += 1

            af.alianza = models.calcular_alianza(af.organizacion, af.referencia_gremial)
            actualizados += 1

        # Sincronizar 'alianza' en cualquier otro afiliado de la BD con organización o gremio
        afiliados_con_afiliacion = (
            db.query(models.Afiliado)
            .filter(
                (models.Afiliado.organizacion.isnot(None))
                | (models.Afiliado.referencia_gremial.isnot(None))
                | (models.Afiliado.alianza.isnot(None))
            )
            .all()
        )
        for af in afiliados_con_afiliacion:
            alianza_calc = models.calcular_alianza(af.organizacion, af.referencia_gremial)
            if af.alianza != alianza_calc:
                af.alianza = alianza_calc

        nuevos_insertados = 0
        conteo_nuevos_comuna = Counter()
        conteo_nuevos_org = Counter()
        conteo_nuevos_gremio = Counter()

        if agregar_faltantes:
            personas_existentes = {
                (str(r[0]).strip(), (r[1] or "").strip().upper(), (r[2] or "").strip().upper())
                for r in db.query(models.Afiliado.dni, models.Afiliado.apellido, models.Afiliado.nombre).all()
            }
            objetos_nuevos = []
            for datos in afiliados_excel:
                clave = (datos["dni"], (datos["apellido"] or "").upper(), (datos["nombre"] or "").upper())
                if clave not in personas_existentes:
                    objetos_nuevos.append(models.Afiliado(**datos))
                    personas_existentes.add(clave)
                    conteo_nuevos_comuna[f"Comuna {datos['comuna']}"] += 1
                    if datos["organizacion"]:
                        conteo_nuevos_org[datos["organizacion"]] += 1
                    if datos["referencia_gremial"]:
                        conteo_nuevos_gremio[datos["referencia_gremial"]] += 1

            if objetos_nuevos:
                db.bulk_save_objects(objetos_nuevos)
                nuevos_insertados = len(objetos_nuevos)

        db.commit()
        print(f"✅ ¡Proceso completado!")
        print(f"   • Afiliados existentes enriquecidos: {actualizados}")
        print(f"   • Afiliados nuevos agregados a la BD: {nuevos_insertados}")
        if nuevos_insertados > 0:
            print(f"     - Nuevos con organización política: {sum(conteo_nuevos_org.values())} ({dict(conteo_nuevos_org.most_common(10))})")
            print(f"     - Nuevos con referencia gremial:    {sum(conteo_nuevos_gremio.values())} ({dict(conteo_nuevos_gremio.most_common(10))})")
            print(f"     - Distribución por comuna (top 5):  {dict(conteo_nuevos_comuna.most_common(5))}")

        return {
            "en_excel_caba": len(afiliados_excel),
            "omitidos_exterior": omitidos_exterior,
            "actualizados_en_db": actualizados,
            "nuevos_insertados": nuevos_insertados,
            "organizaciones_nuevos": dict(conteo_nuevos_org),
            "gremios_nuevos": dict(conteo_nuevos_gremio),
        }
    except Exception as e:
        db.rollback()
        print(f"❌ Error al actualizar/insertar afiliados en la base de datos: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Enriquece el padrón existente e inserta afiliados faltantes desde nuevo_padron_2026.xlsx."
    )
    parser.add_argument(
        "archivo",
        nargs="?",
        default="padrones/nuevo_padron_2026.xlsx",
        help="Ruta al archivo Excel (por defecto: padrones/nuevo_padron_2026.xlsx)",
    )
    parser.add_argument(
        "--forzar",
        action="store_true",
        help="Sobrescribe incluso si el afiliado ya tenía afiliación modificada por un seguimiento",
    )
    parser.add_argument(
        "--solo-enriquecer",
        action="store_true",
        help="Solo actualiza afiliaciones de afiliados existentes sin insertar nuevos afiliados",
    )
    args = parser.parse_args()
    actualizar_afiliaciones_en_db(
        ruta_excel=args.archivo,
        forzar=args.forzar,
        agregar_faltantes=not args.solo_enriquecer,
    )
