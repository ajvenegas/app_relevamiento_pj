import jwt
from config import settings
from typing import Optional, List
from pydantic import BaseModel
from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI, APIRouter, Request, Depends, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response, RedirectResponse, FileResponse, StreamingResponse
import io
import pandas as pd
from passlib.context import CryptContext
from sqlalchemy import func, case, distinct, cast, String
from sqlalchemy.orm import Session, selectinload, with_loader_criteria

import models
from database import engine, SessionLocal

models.Base.metadata.create_all(bind=engine)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_db():
    db=SessionLocal()
    try:
        yield db
    finally:
        db.close()

class LoginRequest(BaseModel):
    user: str
    password: str

class SeguimientoInput(BaseModel):
    fecha: str
    quien_cargo: str
    resultado_contacto: str
    
    estado_carnet: Optional[str] = None
    organizacion: Optional[str] = None
    vinculo: Optional[str] = None
    referencia_gremial: Optional[str] = None
    quien_atendio: Optional[str] = None
    certificador_afiliacion: Optional[str] = None
    requiere_seguimiento: Optional[str] = None
    
    telefono: Optional[str] = None
    telefono_alt: Optional[str] = None
    mail: Optional[str] = None
    observaciones: Optional[str] = None

class GuardarSeguimientoRequest(BaseModel):
    dni: str
    seguimiento: SeguimientoInput

class ExportarPadronRequest(BaseModel):
    columnas: List[str] = []
    modo_seguimiento: str = "ultimo"  # "todos", "ultimo", "ninguno"

class SeguimientoResponse(BaseModel):
    id: int

    afiliado_id: int
    usuario_id: int

    fecha: Optional[date] = None
    ultimo_contacto: Optional[date] = None

    quien_cargo: Optional[str] = None
    tipo_contacto: Optional[str] = None
    resultado_contacto: Optional[str] = None

    estado_carnet: Optional[str] = None
    organizacion: Optional[str] = None
    vinculo: Optional[str] = None
    referencia_gremial: Optional[str] = None
    quien_atendio: Optional[str] = None
    certificador_afiliacion: Optional[str] = None
    requiere_seguimiento: Optional[str] = None
    telefono: Optional[str] = None
    telefono_alt: Optional[str] = None
    mail: Optional[str] = None

    # Estos campos pueden actualizarse en el seguimiento
    observaciones: Optional[str] = None

class AfiliadoResponse(BaseModel):
    id: int
    dni: Optional[str] = None
    tipo_documento: Optional[str] = None
    apellido: Optional[str] = None
    nombre: Optional[str] = None
    genero: Optional[str] = None
    fecha_nacimiento: Optional[str] = None
    fecha_afiliacion: Optional[str] = None
    profesion: Optional[str] = None
    novedad: Optional[str] = None

    comuna: Optional[int] = None
    barrio: Optional[str] = None
    circuito: Optional[int] = None
    domicilio: Optional[str] = None
    piso_dpto: Optional[str] = None
    cp: Optional[str] = None

    telefono: Optional[str] = None
    telalt: Optional[str] = None
    mail: Optional[str] = None
    seguimientos: List[SeguimientoResponse] = []

class AsignacionCircuitos(BaseModel):
    usuario_id: int
    circuitos: list[str]

    class Config:
        from_attributes = True

class MarcarMilitanteRequest(BaseModel):
    dni: str
    basica_nombre: str
    basica_comuna: int
    telefono: Optional[str] = None
    telefono_alt: Optional[str] = None
    mail: Optional[str] = None


app = FastAPI()


# ==================================== HELPERS ====================================

def crear_token_de_acceso(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    now = datetime.now(timezone.utc)

    if expires_delta:
        expire = now + timedelta
    else:
        expire = now + timedelta(minutes=settings.access_token_expire_minutes)

    to_encode.update({
        "exp": expire,
        "iat": now
    })

    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


def obtener_usuario(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No estás logueado")
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return payload
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido o expirado")


class VerificadorDeRoles:
    def __init__(self, roles_permitidos: list):
        # roles_permitidos puede ser una lista con: "admin", "comuna", "basica"
        self.roles_permitidos = roles_permitidos

    def __call__(self, usuario: dict = Depends(obtener_usuario), db: Session = Depends(get_db)):
        # Obtenemos las variables de permisos
        permiso_comuna = usuario.get("permiso_comuna", 999) 
        es_basica = usuario.get("es_basica", False)

        # Clasificamos al usuario en algun rol
        if permiso_comuna == 0:
            rol_actual = "admin"
        elif permiso_comuna > 0 and not es_basica:
            rol_actual = "comuna"
        elif permiso_comuna > 0 and es_basica:
            rol_actual = "basica"
        else:
            rol_actual = "sin_acceso"
            
        # Verificamos el rol
        if rol_actual not in self.roles_permitidos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail="Acceso denegado: tu nivel de permisos no autoriza esta acción."
            )
            
        return usuario


def calcular_grafico_circuitos(permiso_comuna: int, db: Session, lista_circuitos: List[int] = []):
    # 1. Armamos la consulta base con conteo de afiliados y contactados únicos
    query = db.query(
        models.Afiliado.circuito,
        func.count(func.distinct(models.Afiliado.id)).label("total_circuito"),
        func.count(func.distinct(case((models.Seguimiento.id != None, models.Afiliado.id)))).label("contactados")
    ).outerjoin(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)

    # 2. Filtro territorial de comuna
    if permiso_comuna != 0:
        query = query.filter(models.Afiliado.comuna == permiso_comuna)

    # 3. Filtro de circuitos específicos (para básicas)
    if lista_circuitos and len(lista_circuitos) > 0:
        query = query.filter(models.Afiliado.circuito.in_(lista_circuitos))

    # 4. Agrupamos por circuito y ejecutamos
    stats_circuitos = query.group_by(models.Afiliado.circuito).all()

    # Formateo los datos para Chart.js
    return {
        "etiquetas": [str(c[0]) if c[0] else "Sin asignar" for c in stats_circuitos],
        "contactados": [c[2] for c in stats_circuitos],
        "no_contactados": [c[1] - c[2] for c in stats_circuitos]
    }


def calcular_grafico_edades(permiso_comuna: int, db: Session, lista_circuitos: List[int] = []):
    # 1. Armamos nuestras fechas de corte en formato YYYY-MM-DD
    año_actual = date.today().year
    mes_dia = date.today().strftime("-%m-%d")

    corte_25 = str(año_actual - 25) + mes_dia
    corte_40 = str(año_actual - 40) + mes_dia
    corte_55 = str(año_actual - 55) + mes_dia
    corte_70 = str(año_actual - 70) + mes_dia

    # 2. Desarmamos "DD-MM-YYYY" y lo rearmamos como "YYYY-MM-DD" en tiempo real
    # func.substr extrae pedacitos: (columna, posición inicial, cantidad de caracteres)
    fecha_volteada = (
        func.substr(models.Afiliado.fecha_nacimiento, 7, 4) + "-" + 
        func.substr(models.Afiliado.fecha_nacimiento, 4, 2) + "-" + 
        func.substr(models.Afiliado.fecha_nacimiento, 1, 2)
    )

    # 3. Ahora sí podemos comparar con total seguridad
    rango_etario = case(
        (fecha_volteada >= corte_25, "16-25"),
        (fecha_volteada >= corte_40, "26-40"),
        (fecha_volteada >= corte_55, "41-55"),
        (fecha_volteada >= corte_70, "56-70"),
        else_="71+"
    ).label("rango")

    # Hacemos la consulta agrupando por el rango que inventamos y el género
    query_edades = db.query(
        rango_etario,
        models.Afiliado.genero,
        func.count(models.Afiliado.id)
    )
    if permiso_comuna != 0:
        query_edades = query_edades.filter(models.Afiliado.comuna == permiso_comuna)

    if len(lista_circuitos) > 0:
        query_edades = query_edades.filter(models.Afiliado.circuito.in_(lista_circuitos))

    stats_edades = query_edades.group_by(rango_etario, models.Afiliado.genero).all()

    # Preparamos diccionarios vacíos para llenarlos
    datos_mujeres = {"16-25": 0, "26-40": 0, "41-55": 0, "56-70": 0, "71+": 0}
    datos_varones = {"16-25": 0, "26-40": 0, "41-55": 0, "56-70": 0, "71+": 0}

    # Llenamos los datos según lo que devolvió la base
    for rango, genero, cantidad in stats_edades:
        if genero == "F":
            datos_mujeres[rango] = cantidad
        elif genero == "M":
            datos_varones[rango] = cantidad

    return {
        "etiquetas": ["16-25", "26-40", "41-55", "56-70", "71+"],
        "mujeres": list(datos_mujeres.values()),
        "varones": list(datos_varones.values())
    }


def calcular_grafico_estado_contacto(permiso_comuna: int, db: Session, lista_circuitos: List[int] = []):
    query = db.query(
        # Bucket 1: Contactados (Agrupamos los casos positivos)
        func.count(func.distinct(case((
            models.Seguimiento.resultado_contacto.in_([
                'Contactado – buena recepción', 
                'Contactado – mala recepción'
            ]), models.Afiliado.id
        )))),
        # Bucket 2: No respondió
        func.count(func.distinct(case((
            models.Seguimiento.resultado_contacto.in_([
                'No respondió – dejamos carta',
                'No respondió – no dejamos nada'
            ]), models.Afiliado.id
        )))),
        # Bucket 3: No vive más ahí
        func.count(func.distinct(case((
            models.Seguimiento.resultado_contacto == 'No vive más ahí / se mudó', models.Afiliado.id
        ))))
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    )

    if permiso_comuna != 0:
        query = query.filter(models.Afiliado.comuna == permiso_comuna)

    if lista_circuitos and len(lista_circuitos) > 0:
        query = query.filter(models.Afiliado.circuito.in_(lista_circuitos))

    stats_estado = query.first()

    return {
        "etiquetas": ["Contactado", "No respondió", "No vive más ahí"],
        "valores": [stats_estado[0] or 0, stats_estado[1] or 0, stats_estado[2] or 0] if stats_estado else [0, 0, 0]
    }


def calcular_grafico_recepcion_contacto(permiso_comuna: int, db: Session, lista_circuitos: List[int] = []):
    # 2. TRADUCCIÓN PARA EL GRÁFICO DE RECEPCIÓN (Torta)
    query = db.query(
        # Bucket Buena
        func.count(func.distinct(case((
            models.Seguimiento.resultado_contacto == 'Contactado – buena recepción', models.Afiliado.id
        )))),
        # Bucket Mala
        func.count(func.distinct(case((
            models.Seguimiento.resultado_contacto == 'Contactado – mala recepción', models.Afiliado.id
        ))))
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    )

    if permiso_comuna != 0:
        query = query.filter(models.Afiliado.comuna == permiso_comuna)

    if lista_circuitos and len(lista_circuitos) > 0:
        query = query.filter(models.Afiliado.circuito.in_(lista_circuitos))

    stats_recepcion = query.first()

    return {
        "etiquetas": ["Buena", "Mala"],
        "valores": [stats_recepcion[0] or 0, stats_recepcion[1] or 0] if stats_recepcion else [0, 0]
    }


def calcular_tabla_cruzada(permiso_comuna: int, db: Session, lista_circuitos: List[int] = []):
    # 1. Hacemos una consulta rápida trayendo los datos crudos agrupados
    query = db.query(
        models.Afiliado.fecha_nacimiento,
        models.Afiliado.genero,
        models.Seguimiento.resultado_contacto,
        func.count(func.distinct(models.Afiliado.id))
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    ).filter(
        models.Seguimiento.resultado_contacto.in_([
            'No respondió – dejamos carta',
            'No respondió – no dejamos nada',
            'Contactado – buena recepción'
        ])
    )

    if permiso_comuna != 0:
        query = query.filter(models.Afiliado.comuna == permiso_comuna)

    if lista_circuitos and len(lista_circuitos) > 0:
        query = query.filter(models.Afiliado.circuito.in_(lista_circuitos))

    resultados_cruzados = query.group_by(
        models.Afiliado.fecha_nacimiento,
        models.Afiliado.genero,
        models.Seguimiento.resultado_contacto
    ).all()

    # 2. Preparamos los baldes vacíos para la tabla
    baldes_tabla = {
        "16-25": {"nr_m": 0, "nr_v": 0, "rb_m": 0, "rb_v": 0},
        "26-40": {"nr_m": 0, "nr_v": 0, "rb_m": 0, "rb_v": 0},
        "41-55": {"nr_m": 0, "nr_v": 0, "rb_m": 0, "rb_v": 0},
        "56-70": {"nr_m": 0, "nr_v": 0, "rb_m": 0, "rb_v": 0},
        "71+":   {"nr_m": 0, "nr_v": 0, "rb_m": 0, "rb_v": 0},
    }

    hoy = date.today()

    for fecha_str, genero, estado, cantidad in resultados_cruzados:
        if not fecha_str or not genero:
            continue

        # 1. Convertimos el string '14/06/1949' a un objeto fecha real de forma segura
        try:
            fecha_str_limpia = str(fecha_str).strip()
            if '/' in fecha_str_limpia:
                # Formato argentino DD/MM/AAAA
                fecha_nac = datetime.strptime(fecha_str_limpia, "%d/%m/%Y").date()
            elif '-' in fecha_str_limpia:
                # Por si algún registro viene en formato AAAA-MM-DD
                fecha_nac = datetime.strptime(fecha_str_limpia[:10], "%Y-%m-%d").date()
            else:
                continue
        except Exception:
            # Si alguna fila tiene una fecha corrupta, la salteamos sin romper el servidor
            continue

        # 2. Calculamos la edad exacta
        edad = hoy.year - fecha_nac.year - ((hoy.month, hoy.day) < (fecha_nac.month, fecha_nac.day))

        # 3. Determinamos el rango etario
        rango = None
        if 16 <= edad <= 25: rango = "16-25"
        elif 26 <= edad <= 40: rango = "26-40"
        elif 41 <= edad <= 55: rango = "41-55"
        elif 56 <= edad <= 70: rango = "56-70"
        elif edad >= 71: rango = "71+"

        if not rango:
            continue

        # 4. Normalizamos el género
        letra_gen = 'm' if str(genero).lower() in ['f', 'mujer', 'femenino'] else 'v'

        # 5. Determinamos la columna (No Respondió vs Recepción Buena)
        if estado in ['No respondió – dejamos carta', 'No respondió – no dejamos nada']:
            letra_estado = 'nr'
        else:
            letra_estado = 'rb'

        # Sumamos al casillero correspondiente
        llave_diccionario = f"{letra_estado}_{letra_gen}"
        baldes_tabla[rango][llave_diccionario] += cantidad

    # 6. Lo convertimos en la lista exacta que necesita JavaScript
    return [{"rango": k, **v} for k, v in baldes_tabla.items()]


from datetime import datetime

def calcular_grafico_referencia_politica(permiso_comuna: int, db: Session):
    dict_afiliados = {}

    # 1. Traemos a los Militantes (Son "La Cámpora" por defecto y tienen prioridad)
    query_militantes = db.query(
        models.Afiliado.id,
        models.Afiliado.circuito
    ).join(
        models.Militante, models.Afiliado.id == models.Militante.afiliado_id
    )
    
    if permiso_comuna != 0:
        query_militantes = query_militantes.filter(models.Afiliado.comuna == permiso_comuna)
        
    militantes_raw = query_militantes.all()

    for afi_id, circuito in militantes_raw:
        # Los marcamos con un flag 'es_militante' para protegerlos de ser sobreescritos
        dict_afiliados[afi_id] = {
            'circuito': circuito, 
            'org': 'La Cámpora', 
            'es_militante': True
        }

    # 2. Traemos los datos crudos de Seguimientos
    query_org = db.query(
        models.Afiliado.id,
        models.Afiliado.circuito,
        models.Seguimiento.organizacion,
        models.Seguimiento.ultimo_contacto
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    ).filter(
        models.Seguimiento.organizacion.isnot(None),
        models.Seguimiento.organizacion != ""
    )

    if permiso_comuna != 0:
        query_org = query_org.filter(models.Afiliado.comuna == permiso_comuna)

    registros_org = query_org.all()

    # 3. Desduplicamos Seguimientos
    for afi_id, circuito, org, fecha_contacto in registros_org:
        # Si la persona ya está como militante, la salteamos. ¡Cero duplicados!
        if afi_id in dict_afiliados and dict_afiliados[afi_id].get('es_militante'):
            continue

        # Intentamos parsear la fecha
        fecha_obj = datetime.min
        if fecha_contacto:
            try:
                if isinstance(fecha_contacto, str):
                    if '/' in fecha_contacto:
                        fecha_obj = datetime.strptime(fecha_contacto.strip(), "%d/%m/%Y")
                    elif '-' in fecha_contacto:
                        fecha_obj = datetime.strptime(fecha_contacto.strip()[:10], "%Y-%m-%d")
                else:
                    fecha_obj = fecha_contacto
            except Exception:
                pass

        # Si es la primera vez que lo vemos, o si esta fecha es más nueva, lo guardamos
        if afi_id not in dict_afiliados or fecha_obj > dict_afiliados[afi_id].get('fecha', datetime.min):
            dict_afiliados[afi_id] = {'circuito': circuito, 'org': org, 'fecha': fecha_obj}

    # 4. Sumamos los totales finales por circuito
    orgs_permitidas = [
        "La Cámpora", "NEP", "PxC", "Aliados", 
        "Kirchnerismo no Organizado", "El Hormiguero", 
        "Otro espacio (especificar)", "Sin organización"
    ]
    conteo_final = {}

    for afi_id, data in dict_afiliados.items():
        circ = str(data['circuito']) if data['circuito'] else "Sin"
        org_cruda = str(data['org']).strip()
        
        # Si la org no está en la lista principal, cae en "Otros"
        org = org_cruda if org_cruda in orgs_permitidas else "Otro espacio (especificar)"
        
        if circ not in conteo_final:
            conteo_final[circ] = {o: 0 for o in orgs_permitidas}
        
        conteo_final[circ][org] += 1

    # 5. Empaquetamos para el gráfico
    circuitos_ordenados = sorted(list(conteo_final.keys()))
    datasets_org = []

    for org in orgs_permitidas:
        datasets_org.append({
            "label": org,
            "data": [conteo_final[c][org] for c in circuitos_ordenados]
        })

    return {
        "etiquetas": circuitos_ordenados,
        "datasets": datasets_org
    }


def calcular_ranking_comuna(db: Session):
    resultados = (
        db.query(
            models.Afiliado.comuna,
            func.count(distinct(models.Afiliado.id)).label("total_afiliados"),
            func.count(distinct(models.Seguimiento.afiliado_id)).label("total_contactados")
        )
        .outerjoin(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.comuna.isnot(None))
        .group_by(models.Afiliado.comuna)
        .all()
    )
    
    data = []
    for r in resultados:
        if r.total_afiliados > 0:
            porcentaje = (r.total_contactados / r.total_afiliados) * 100
            data.append({
                "comuna": str(r.comuna),
                "porcentaje": round(porcentaje, 1)
            })
            
    # Ordenamos de mayor a menor para el gráfico
    return sorted(data, key=lambda x: x["porcentaje"], reverse=True)


def calcular_grafico_cantidad_afiliados(db: Session):
    resultados = (
        db.query(
            models.Afiliado.comuna,
            func.count(models.Afiliado.id).label("total")
        )
        .filter(models.Afiliado.comuna.isnot(None))
        .group_by(models.Afiliado.comuna)
        .order_by(models.Afiliado.comuna)
        .all()
    )
    
    return [{"comuna": str(r.comuna), "total": r.total} for r in resultados]


def calcular_grafico_estado_contacto_por_comuna(db: Session):
    resultados = (
        db.query(
            models.Afiliado.comuna,
            # Contamos afiliados únicos que fueron contactados
            func.count(distinct(
                case(
                    (models.Seguimiento.resultado_contacto.in_([
                        'Contactado – buena recepción',
                        'Contactado – mala recepción'
                    ]), models.Afiliado.id)
                )
            )).label("contactado"),
            
            # Contamos afiliados únicos que "No respondió"
            func.count(distinct(
                case(
                    (models.Seguimiento.resultado_contacto.in_([
                        'No respondió – dejamos carta',
                        'No respondió – no dejamos nada'
                    ]), models.Afiliado.id)
                )
            )).label("no_respondio"),
            
            # Contamos afiliados únicos que "No vive más ahí"
            func.count(distinct(
                case(
                    (models.Seguimiento.resultado_contacto == 'No vive más ahí / se mudó', models.Afiliado.id)
                )
            )).label("no_vive_mas_ahi")
        )
        .outerjoin(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.comuna.isnot(None), models.Afiliado.comuna != 0)
        .group_by(models.Afiliado.comuna)
        .order_by(models.Afiliado.comuna)
        .all()
    )
    
    # Armamos la lista de diccionarios con el formato exacto que espera Chart.js
    data = []
    for r in resultados:
        data.append({
            "comuna": str(r.comuna),
            "contactado": r.contactado or 0,
            "no_respondio": r.no_respondio or 0,
            "no_vive_mas_ahi": r.no_vive_mas_ahi or 0
        })
        
    return data


def calcular_ranking_afines(db: Session):
    # Ajustá estos strings a como estén guardados exactamente en tu DB
    organizaciones_afines = ["Cámpora", "PxC", "NEP", "Adherente"]
    
    resultados = (  
        db.query(
            models.Afiliado.comuna,
            func.count(distinct(models.Afiliado.id)).label("total_afiliados"),
            func.count(distinct(models.Seguimiento.afiliado_id)).label("total_contactados"),
            func.count(distinct(
                case(
                    (models.Seguimiento.organizacion.in_(organizaciones_afines), models.Seguimiento.afiliado_id)
                )
            )).label("total_afines")
        )
        .outerjoin(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.comuna.isnot(None))
        .group_by(models.Afiliado.comuna)
        .all()
    )
    
    data = []
    for r in resultados:
        if r.total_afiliados > 0:
            pct_contactados = (r.total_contactados / r.total_afiliados) * 100
            # Evitar división por cero si nadie fue contactado en esa comuna
            pct_afines = (r.total_afines / r.total_contactados) * 100 if r.total_contactados > 0 else 0
            
            data.append({
                "comuna": f"Comuna {r.comuna}",
                "afiliados": r.total_afiliados,
                "contactados": r.total_contactados,
                "pct_contactados": round(pct_contactados, 1),
                "pct_afines": round(pct_afines, 1)
            })
            
    # Ordenamos por porcentaje de afines de mayor a menor
    return sorted(data, key=lambda x: x["pct_afines"], reverse=True)



# ==================================== ENDPOINTS ====================================

headers = {"Cache-control": "no-cache"}
acceso_admin = VerificadorDeRoles(["admin"])
acceso_comuna = VerificadorDeRoles(["comuna"])
acceso_admin_y_comuna = VerificadorDeRoles(["admin", "comuna"])
acceso_todos = VerificadorDeRoles(["admin", "comuna", "basica"])

@app.get("/")
async def index_get(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return RedirectResponse(url="/login")

    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        permiso_comuna = payload.get("permiso_comuna")
        es_basica = payload.get("es_basica")
        if permiso_comuna == 0:
            return FileResponse("static/index_admin.html", headers=headers)
        elif permiso_comuna != 0 and not es_basica:
            return FileResponse("static/index_comuna.html", headers=headers)
        else:
            return FileResponse("static/index_basica.html", headers=headers)
        
    except jwt.ExpiredSignatureError:
        return RedirectResponse(url="/login")
    except jwt.InvalidTokenError:
        return RedirectResponse(url="/login")


@app.get("/login")
async def login_get(request: Request):
    
    token = request.cookies.get("access_token")
    if not token:
        return FileResponse("static/login.html", headers=headers)
    else:
        return RedirectResponse(url="/")


@app.post("/login")
async def login_post(credenciales: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user_db = db.query(models.User).filter(models.User.usuario == credenciales.user).first()
    if not user_db:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    if not pwd_context.verify(credenciales.password, user_db.contraseña_hasheada):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    nombre_basica = None
    if user_db.es_basica:
        # Query que trae solo la columna 'nombre' donde coincida el nombre de usuario
        nombre_basica = db.query(models.Basica.nombre)\
            .filter(models.Basica.nombre_de_usuario == user_db.usuario)\
            .scalar()
    
    token = crear_token_de_acceso(data={"sub": user_db.usuario, "rol": "coordinador", "permiso_comuna": user_db.permiso_comuna, "es_basica": user_db.es_basica, "nombre": nombre_basica})
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        max_age=3600,
        secure=True, # Cámbialo a True cuando pases a producción
        samesite="lax"
    )

    return {"message": "Login exitoso."}


@app.post("/logout")
async def logout_post(response: Response):
    response.delete_cookie(
        key="access_token",
        httponly=True,
        samesite="lax"
    )
    return {"mensaje": "Logout exitoso."}


@app.get("/afiliados", response_model=List[AfiliadoResponse])
async def afiliados_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    if not usuario: 
        return RedirectResponse(url="/login")
        
    cons_db = db.query(models.Afiliado)
    usuario_db = db.query(models.User).filter(models.User.usuario == usuario["sub"]).first()

    # Filtro de carga (quién ve qué seguimientos)   
    if usuario_db.es_basica:
        cons_db = cons_db.options(
            selectinload(models.Afiliado.seguimientos),
            with_loader_criteria(
                models.Seguimiento, 
                models.Seguimiento.usuario_id == usuario_db.id
            )

        )
    else:
        cons_db = cons_db.options(selectinload(models.Afiliado.seguimientos))

    # Filtros sobre qué AFILIADOS puede ver
    if usuario_db.permiso_comuna != 0:
        # Aseguramos que la comuna se compare como entero
        cons_db = cons_db.filter(models.Afiliado.comuna == int(usuario_db.permiso_comuna))
        
        if usuario_db.es_basica:
            # Forzamos la conversión a enteros (ignorando valores corruptos)
            lista_circuitos = [int(c.circuito) for c in usuario_db.permiso_circuitos if str(c.circuito).isdigit()]
            
            if len(lista_circuitos) > 0:
                cons_db = cons_db.filter(models.Afiliado.circuito.in_(lista_circuitos))

    afiliados_db = cons_db.all()

    return afiliados_db


@app.get("/me")
async def me_get(usuario: dict = Depends(obtener_usuario)):
    return {
        "usuario": usuario.get("sub"),
        "comuna": usuario.get("permiso_comuna"),
        "es_basica": usuario.get("es_basica"),
        "nombre": usuario.get("nombre", "")
    }


@app.post("/seguimiento")
async def seguimiento_post(request: GuardarSeguimientoRequest, db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    afiliado_db = db.query(models.Afiliado).filter(models.Afiliado.dni == request.dni).first()
    if not afiliado_db:
        raise HTTPException(status_code=404, detail="Afiliado no encontrado en la base de datos.")

    # Busco el último seguimiento del afiliado en la db
    ultimo_seg_db = db.query(models.Seguimiento)\
        .filter(models.Seguimiento.afiliado_id == afiliado_db.id)\
        .order_by(models.Seguimiento.id.desc())\
        .first()

    # Obtengo la fecha del último contacto
    fecha_anterior = ultimo_seg_db.fecha if ultimo_seg_db else None

    # Si puedo la parseo
    try:
        fecha_obj = datetime.strptime(request.seguimiento.fecha, "%d/%m/%Y").date()
    except ValueError:
        raise HTTPException(status_code=422, detail="El formato de fecha debe ser DD/MM/AAAA")

    # Busco el ID del usuario que lo cargó
    usuario_db = db.query(models.User).filter(models.User.usuario == usuario["sub"]).first()

    nuevo_seguimiento = models.Seguimiento(
        afiliado_id = afiliado_db.id,
        usuario_id = usuario_db.id,
        fecha = fecha_obj,
        ultimo_contacto = fecha_anterior,
        
        # Nuevos campos mapeados
        quien_cargo = request.seguimiento.quien_cargo,
        resultado_contacto = request.seguimiento.resultado_contacto,
        estado_carnet = request.seguimiento.estado_carnet,
        organizacion = request.seguimiento.organizacion,
        vinculo = request.seguimiento.vinculo,
        referencia_gremial = request.seguimiento.referencia_gremial,
        quien_atendio = request.seguimiento.quien_atendio,
        certificador_afiliacion = request.seguimiento.certificador_afiliacion,
        requiere_seguimiento = request.seguimiento.requiere_seguimiento,
        
        # Datos de contacto
        telefono = request.seguimiento.telefono,
        telefono_alt = request.seguimiento.telefono_alt,
        mail = request.seguimiento.mail,
        observaciones = request.seguimiento.observaciones
    )

    try:
        db.add(nuevo_seguimiento)
        db.commit()
        return {"ok": True, "mensaje": "Seguimiento guardado con éxito."}
    except Exception as e:
        db.rollback()   
        print(f"❌ Error al guardar seguimiento: {e}")
        raise HTTPException(status_code=500, detail="Error interno al guardar en la base de datos.")


@app.get("/kpis")
async def kpis_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))
    es_basica = usuario.get("es_basica", False)
    
    query_base = db.query(models.Afiliado)
    if permiso_comuna != 0:
        query_base = query_base.filter(models.Afiliado.comuna == permiso_comuna)
        if es_basica:
            usuario_db = db.query(models.User).filter(models.User.usuario == usuario.get("sub")).first()
            if usuario_db and usuario_db.permiso_circuitos:
                lista_circuitos = [int(c.circuito) for c in usuario_db.permiso_circuitos if str(c.circuito).isdigit()]
                if lista_circuitos:
                    query_base = query_base.filter(models.Afiliado.circuito.in_(lista_circuitos))

    total_afiliados = query_base.count()
    
    total_contactados = query_base.join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)\
        .with_entities(func.count(func.distinct(models.Afiliado.id))).scalar() or 0

    total_afiliacion_politica = query_base.join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)\
        .filter(models.Seguimiento.organizacion != None, models.Seguimiento.organizacion != '')\
        .with_entities(func.count(func.distinct(models.Afiliado.id))).scalar() or 0

    return {
        "total_afiliados": total_afiliados,
        "total_contactados": total_contactados,
        "porcentaje_afiliacion": round((total_afiliacion_politica / total_contactados * 100), 1) if total_contactados > 0 else 0,
        "porcentaje_contacto": round((total_contactados / total_afiliados * 100), 1) if total_afiliados > 0 else 0
    }


@app.get("/estadisticas_basica")
async def estadisticas_basica_get(db: Session = Depends(get_db), usuario: dict = Depends(acceso_todos)):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))
    usuario_db = db.query(models.User).filter(models.User.usuario == usuario.get("sub")).first()
    lista_circuitos = []
    if usuario_db and usuario_db.es_basica and usuario_db.permiso_circuitos:
        lista_circuitos = [int(c.circuito) for c in usuario_db.permiso_circuitos if str(c.circuito).isdigit()]

    grafico_edades = calcular_grafico_edades(permiso_comuna, db, lista_circuitos)
    grafico_circuitos = calcular_grafico_circuitos(permiso_comuna, db, lista_circuitos)
    grafico_estado_contacto = calcular_grafico_estado_contacto(permiso_comuna, db, lista_circuitos)
    grafico_recepcion_contacto = calcular_grafico_recepcion_contacto(permiso_comuna, db, lista_circuitos)

    return {
        "grafico_edades": grafico_edades,
        "grafico_circuitos": grafico_circuitos,
        "grafico_estado_contacto": grafico_estado_contacto,
        "grafico_recepcion_contacto": grafico_recepcion_contacto
    }


@app.get("/estadisticas_comuna")
async def estadisticas_comuna_get(db: Session = Depends(get_db), usuario: dict = Depends(acceso_comuna)):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))

    # 1. Gráfico de distribución por circuito
    grafico_circuitos = calcular_grafico_circuitos(permiso_comuna, db)

    # 2. Gráfico de división demográfica
    grafico_edades = calcular_grafico_edades(permiso_comuna, db) 

    # 3. Gráfico del estado de los contactos (contactado, no contactado, no vive más aca) 
    grafico_estado_contacto = calcular_grafico_estado_contacto(permiso_comuna, db)

    # 4. Gráfico de recepción del contacto (buena o mala)
    grafico_recepcion_contacto = calcular_grafico_recepcion_contacto(permiso_comuna, db)

    # 5. Gráfico tabla no respondio / buena recepcion, separado por sexo y edad
    grafico_tabla_cruzada = calcular_tabla_cruzada(permiso_comuna, db)

    # 6. Gráfico referencia política
    grafico_referencia_politica = calcular_grafico_referencia_politica(permiso_comuna, db)

    return {
        "grafico_circuitos": grafico_circuitos,
        "grafico_edades": grafico_edades,
        "grafico_estado_contacto": grafico_estado_contacto,
        "grafico_recepcion_contacto": grafico_recepcion_contacto,
        "grafico_tabla_cruzada": grafico_tabla_cruzada,
        "grafico_referencia_politica": grafico_referencia_politica
    }


@app.get("/estadisticas_admin")
async def estadisticas_admin_get(db: Session = Depends(get_db), usuario: dict = Depends(acceso_admin)):
    # 1. Gráfico de ranking por comunas
    grafico_ranking_comuna = calcular_ranking_comuna(db)

    # 2. Gráfico de cantidad de afiliados por comuna
    grafico_cantidad_afiliados = calcular_grafico_cantidad_afiliados(db)

    # 3. Gráfico de división demográfica
    grafico_edades = calcular_grafico_edades(0, db)

    # 4. Gráfico del estado de los contactos (contactado, no contactado, no vive más aca)
    grafico_estado_contacto = calcular_grafico_estado_contacto_por_comuna(db)

    # 5. Gráfico referencia política
    grafico_referencia_politica = calcular_grafico_referencia_politica(0, db)

    # 6. Gráfico ranking afines
    grafico_ranking_afines = calcular_ranking_afines(db)

    return {
        "grafico_ranking_comuna": grafico_ranking_comuna,
        "grafico_cantidad_afiliados": grafico_cantidad_afiliados,
        "grafico_edades": grafico_edades,
        "grafico_estado_contacto": grafico_estado_contacto,
        "grafico_referencia_politica": grafico_referencia_politica,
        "grafico_ranking_afines": grafico_ranking_afines
    }


@app.get("/basicas_circuitos")
def basicas_circuitos_get(db: Session = Depends(get_db), usuario: dict = Depends(acceso_admin_y_comuna)):
    permiso_comuna = int(usuario.get('permiso_comuna'))
    es_basica = bool(usuario.get('es_basica'))


    # Unimos Basica con User a través del nombre de usuario
    query = db.query(models.Basica, models.User).join(
        models.User, models.Basica.nombre_de_usuario == models.User.usuario
    ).filter(models.User.es_basica == True)

    if permiso_comuna != 0 and not es_basica:
        query = query.filter(models.Basica.comuna == permiso_comuna)

    query = query.all()

    resultado = []
    for basica, user in query:
        circuitos = [c.circuito for c in user.permiso_circuitos]
        resultado.append({
            "basica_id": basica.id,
            "nombre": basica.nombre,
            "barrio": basica.barrio,
            "comuna": basica.comuna,
            "usuario_id": user.id,
            "circuitos": circuitos
        })
    return resultado


@app.post("/basicas_circuitos")
def asignar_circuitos(data: AsignacionCircuitos, db: Session = Depends(get_db), usuario: dict = Depends(acceso_admin_y_comuna)):
    # 1. Borrar asignaciones anteriores
    db.query(models.CircuitoPermitido).filter(
        models.CircuitoPermitido.usuario_id == data.usuario_id
    ).delete()
    
    # 2. Insertar las nuevas
    nuevos_circuitos = [
        models.CircuitoPermitido(usuario_id=data.usuario_id, circuito=c) 
        for c in data.circuitos
    ]
    
    if nuevos_circuitos:
        db.add_all(nuevos_circuitos)
        
    db.commit()
    return {"status": "ok", "message": "Circuitos actualizados"}

@app.get("/consulta")
def consulta_get(dni: int, db: Session = Depends(get_db)):
    resultado = db.query(models.Militante, models.Afiliado, models.Basica)\
        .join(models.Afiliado, models.Militante.afiliado_id == models.Afiliado.id)\
        .join(models.Basica, models.Militante.basica_id == models.Basica.id)\
        .filter(models.Afiliado.dni == dni)\
        .first()

    # Si no hay resultado en el JOIN, puede que sea afiliado pero no militante
    if not resultado:
        
        afiliado_solo = db.query(models.Afiliado).filter(models.Afiliado.dni == dni).first()
        if not afiliado_solo:
            raise HTTPException(status_code=404, detail="Persona no encontrada en el padrón de afiliados.")
        return {"es_militante": False, "afiliado": afiliado_solo}

    # Desempaquetamos la tupla que nos devuelve el JOIN
    militante, afiliado, basica = resultado

    return {
        "es_militante": True,
        "militante_id": militante.id,
        "afiliado": afiliado, # FastAPI serializará automáticamente tu modelo Afiliado
        "basica": {
            "id": basica.id,
            "nombre": basica.nombre,
            "comuna": basica.comuna,
            "barrio": basica.barrio,
            "direccion": basica.direccion
        }
    }

@app.post("/consulta")
def consulta_post(request: MarcarMilitanteRequest, db: Session = Depends(get_db)):
    
    # 1. Buscar afiliado
    afiliado = db.query(models.Afiliado).filter(models.Afiliado.dni == request.dni).first()
    if not afiliado:
        raise HTTPException(status_code=404, detail="Afiliado no encontrado en el padrón.")
        
    # 2. Buscar la básica por su nombre y comuna
    basica = db.query(models.Basica).filter(
        models.Basica.nombre == request.basica_nombre,
        models.Basica.comuna == request.basica_comuna
    ).first()
    
    if not basica:
        raise HTTPException(status_code=404, detail=f"No se encontró la básica '{request.basica_nombre}' en la Comuna {request.basica_comuna}.")

    # 3. Actualizar datos de contacto del Afiliado
    if request.telefono is not None:
        afiliado.telefono = request.telefono
    if request.telefono_alt is not None:
        afiliado.telefono_alt = request.telefono_alt
    if request.mail is not None:
        afiliado.mail = request.mail

    # 4. Chequear si ya es militante
    militante = db.query(models.Militante).filter(models.Militante.afiliado_id == afiliado.id).first()
    
    if militante:
        # Si ya era militante, simplemente lo mudamos a la nueva básica
        militante.basica_id = basica.id
        mensaje = "Se actualizaron los datos de contacto y la básica del militante."
    else:
        # Si no lo era, creamos el vínculo
        nuevo_militante = models.Militante(
            afiliado_id=afiliado.id,
            basica_id=basica.id
        )
        db.add(nuevo_militante)
        mensaje = "Afiliado marcado como militante y datos actualizados con éxito."
    
    try:
        db.commit()
        return {"ok": True, "mensaje": mensaje}
    except Exception as e:
        db.rollback()
        print(f"❌ Error al guardar militante: {e}")
        raise HTTPException(status_code=500, detail="Error interno al guardar en la base de datos.")


@app.post("/exportar/xlsx")
async def exportar_xlsx_post(
    request: ExportarPadronRequest,
    db: Session = Depends(get_db),
    usuario: dict = Depends(obtener_usuario)
):
    if not usuario:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No autorizado")

    usuario_db = db.query(models.User).filter(models.User.usuario == usuario["sub"]).first()
    if not usuario_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    cons_db = db.query(models.Afiliado)

    # 1. Filtro de carga (quién ve qué seguimientos)
    if usuario_db.es_basica:
        cons_db = cons_db.options(
            selectinload(models.Afiliado.seguimientos),
            with_loader_criteria(
                models.Seguimiento,
                models.Seguimiento.usuario_id == usuario_db.id
            )
        )
    else:
        cons_db = cons_db.options(selectinload(models.Afiliado.seguimientos))

    # 2. Filtros sobre qué AFILIADOS puede ver
    if usuario_db.permiso_comuna != 0:
        cons_db = cons_db.filter(models.Afiliado.comuna == int(usuario_db.permiso_comuna))

        if usuario_db.es_basica:
            lista_circuitos = [int(c.circuito) for c in usuario_db.permiso_circuitos if str(c.circuito).isdigit()]
            if len(lista_circuitos) > 0:
                cons_db = cons_db.filter(models.Afiliado.circuito.in_(lista_circuitos))

    afiliados_db = cons_db.all()

    # Columnas obligatorias (siempre presentes, excepto ID que ahora es opcional)
    mandatory_cols = ["dni", "apellido", "nombre", "comuna", "barrio", "domicilio", "piso_dpto"]
    
    all_possible_cols = [
        "id", "dni", "apellido", "nombre", "genero", "fecha_nacimiento",
        "fecha_afiliacion", "profesion", "comuna", "barrio", "circuito",
        "domicilio", "piso_dpto", "cp", "telefono", "telefono_alternativo",
        "mail", "tipo_documento", "novedad"
    ]

    selected_set = set(request.columnas).union(mandatory_cols)
    active_cols = [c for c in all_possible_cols if c in selected_set]

    col_labels = {
        "id": "ID",
        "dni": "DNI",
        "apellido": "Apellido",
        "nombre": "Nombre",
        "genero": "Género",
        "fecha_nacimiento": "Fecha Nacimiento",
        "fecha_afiliacion": "Fecha Afiliación",
        "profesion": "Profesión",
        "comuna": "Comuna",
        "barrio": "Barrio",
        "circuito": "Circuito",
        "domicilio": "Domicilio",
        "piso_dpto": "Piso / Dpto",
        "cp": "Código Postal",
        "telefono": "Teléfono",
        "telefono_alternativo": "Teléfono Alternativo",
        "mail": "Correo Electrónico",
        "tipo_documento": "Tipo Documento",
        "novedad": "Novedad"
    }

    seg_fields = [
        ("fecha", "Fecha Contacto"),
        ("ultimo_contacto", "Fecha Contacto Previo"),
        ("quien_cargo", "Operador / Quién Cargó"),
        ("resultado_contacto", "Resultado Contacto"),
        ("estado_carnet", "Estado Carnet"),
        ("organizacion", "Organización"),
        ("vinculo", "Vínculo"),
        ("referencia_gremial", "Referencia Gremial"),
        ("quien_atendio", "Quién Atendió"),
        ("certificador_afiliacion", "Certificador Afiliación"),
        ("requiere_seguimiento", "Requiere Seguimiento"),
        ("telefono", "Teléfono Contacto"),
        ("telefono_alt", "Tel. Alt. Contacto"),
        ("mail", "Mail Contacto"),
        ("observaciones", "Observaciones")
    ]

    def format_val(v):
        if v is None:
            return ""
        if hasattr(v, "strftime"):
            return v.strftime("%d/%m/%Y")
        return str(v)

    def extract_afiliado(a):
        row = {}
        for c in active_cols:
            val = getattr(a, c, "")
            row[col_labels.get(c, c)] = format_val(val)
        return row

    def extract_seg(s):
        if not s:
            return {label: "" for _, label in seg_fields}
        row = {}
        for field, label in seg_fields:
            val = getattr(s, field, "")
            row[label] = format_val(val)
        return row

    modo = request.modo_seguimiento
    rows_padron = []
    rows_historial = []

    if modo == "ninguno":
        for a in afiliados_db:
            rows_padron.append(extract_afiliado(a))
    elif modo == "ultimo":
        for a in afiliados_db:
            row = extract_afiliado(a)
            segs = a.seguimientos
            if segs:
                latest = max(segs, key=lambda s: (s.id or 0))
                row.update(extract_seg(latest))
            else:
                row.update(extract_seg(None))
            rows_padron.append(row)
    else:  # "todos"
        for a in afiliados_db:
            af_dict = extract_afiliado(a)
            segs = a.seguimientos
            if not segs:
                row = dict(af_dict)
                row.update(extract_seg(None))
                rows_padron.append(row)
            else:
                for s in segs:
                    row = dict(af_dict)
                    row.update(extract_seg(s))
                    rows_padron.append(row)

                    s_hist = {
                        "DNI": a.dni,
                        "Apellido": a.apellido,
                        "Nombre": a.nombre
                    }
                    if "id" in active_cols:
                        s_hist = {"ID Afiliado": a.id, **s_hist}
                    s_hist.update(extract_seg(s))
                    rows_historial.append(s_hist)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_padron = pd.DataFrame(rows_padron)
        expected_cols = [col_labels.get(c, c) for c in active_cols]
        if modo in ["ultimo", "todos"]:
            expected_cols += [lbl for _, lbl in seg_fields]

        if df_padron.empty:
            df_padron = pd.DataFrame(columns=expected_cols)
        else:
            cols_to_use = [col for col in expected_cols if col in df_padron.columns]
            df_padron = df_padron[cols_to_use]

        df_padron.to_excel(writer, sheet_name="Padrón", index=False)

        if modo == "todos":
            hist_cols = ["DNI", "Apellido", "Nombre"]
            if "id" in active_cols:
                hist_cols = ["ID Afiliado"] + hist_cols
            hist_cols += [lbl for _, lbl in seg_fields]
            if rows_historial:
                df_hist = pd.DataFrame(rows_historial)
                cols_to_use_hist = [col for col in hist_cols if col in df_hist.columns]
                df_hist = df_hist[cols_to_use_hist]
            else:
                df_hist = pd.DataFrame(columns=hist_cols)
            df_hist.to_excel(writer, sheet_name="Historial Seguimientos", index=False)

    output.seek(0)
    filename = f"padron_relevamiento_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


app.mount("/css", StaticFiles(directory="static/css"), name="css")
app.mount("/js", StaticFiles(directory="static/js"), name="js")