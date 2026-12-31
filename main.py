from contextlib import asynccontextmanager
import jwt
from config import settings
from typing import Optional, List
from pydantic import BaseModel
from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI, APIRouter, Request, Depends, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response, RedirectResponse, FileResponse, StreamingResponse
from fastapi.middleware.gzip import GZipMiddleware
import io
import json
import pandas as pd
from passlib.context import CryptContext
from sqlalchemy import func, case, distinct, cast, String, and_, or_
from sqlalchemy.orm import Session, selectinload, with_loader_criteria
import unicodedata
import threading
import time

import models
from database import engine, SessionLocal

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

STATS_CACHE_TTL_SECONDS = 300
_stats_cache = {}
_stats_cache_lock = threading.Lock()


def obtener_de_cache(clave):
    ahora = time.monotonic()
    with _stats_cache_lock:
        entrada = _stats_cache.get(clave)
        if entrada and entrada[0] > ahora:
            return entrada[1]
        if entrada:
            _stats_cache.pop(clave, None)
    return None


def guardar_en_cache(clave, valor, ttl: int = STATS_CACHE_TTL_SECONDS):
    with _stats_cache_lock:
        _stats_cache[clave] = (time.monotonic() + ttl, valor)


def invalidar_cache_estadisticas():
    with _stats_cache_lock:
        _stats_cache.clear()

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
    afiliado_id: Optional[int] = None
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
    activo: Optional[bool] = True

    comuna: Optional[int] = None
    barrio: Optional[str] = None
    circuito: Optional[int] = None
    domicilio: Optional[str] = None
    piso_dpto: Optional[str] = None
    cp: Optional[str] = None

    telefono: Optional[str] = None
    telefono_alternativo: Optional[str] = None
    telalt: Optional[str] = None
    mail: Optional[str] = None

    organizacion: Optional[str] = None
    referencia_gremial: Optional[str] = None
    grupo: Optional[str] = None
    alianza: Optional[str] = None

    seguimientos: List[SeguimientoResponse] = []

class AsignacionCircuitos(BaseModel):
    usuario_id: int
    circuitos: list[str]

    class Config:
        from_attributes = True

class MarcarMilitanteRequest(BaseModel):
    dni: str
    basica_id: Optional[int] = None
    basica_nombre: str
    basica_comuna: int
    telefono: Optional[str] = None
    telefono_alt: Optional[str] = None
    mail: Optional[str] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    models.asegurar_columnas_afiliados(engine)
    yield
    engine.dispose()


# En producción deshabilitamos la documentación interactiva (/docs y /redoc) por seguridad;
# en local y staging queda habilitada para pruebas.
app = FastAPI(
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.get("/health", include_in_schema=False)
def health_check():
    return {"status": "ok"}


# ==================================== HELPERS ====================================

def crear_token_de_acceso(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    now = datetime.now(timezone.utc)

    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.access_token_expire_minutes)

    to_encode.update({
        "exp": expire,
        "iat": now
    })

    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


# Firebase Hosting solo reenvía a Cloud Run la cookie llamada "__session"
SESSION_COOKIE_NAME = "__session"


def obtener_usuario(request: Request):
    token = request.cookies.get(SESSION_COOKIE_NAME)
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


def _quitar_acentos(s: str) -> str:
    if not s:
        return ""
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def obtener_usuario_de_basica(basica: models.Basica, db: Session) -> Optional[models.User]:
    if not basica or not basica.nombre_de_usuario:
        return None
    uname = basica.nombre_de_usuario.strip()
    user = db.query(models.User).filter(models.User.usuario == uname).first()
    if user:
        return user
    uname_sin_tilde = _quitar_acentos(uname)
    if uname_sin_tilde != uname:
        user = db.query(models.User).filter(models.User.usuario == uname_sin_tilde).first()
        if user:
            return user
    return None


def obtener_basica_de_usuario(user_db: Optional[models.User], db: Session) -> Optional[models.Basica]:
    if not user_db or not user_db.usuario:
        return None
    uname = user_db.usuario.strip()
    basica = db.query(models.Basica).filter(models.Basica.nombre_de_usuario == uname).first()
    if basica:
        return basica
    uname_norm = _quitar_acentos(uname).lower()
    candidatas = db.query(models.Basica).filter(models.Basica.comuna == user_db.permiso_comuna).all()
    for b in candidatas:
        if _quitar_acentos((b.nombre_de_usuario or "").strip()).lower() == uname_norm:
            return b
    return None


def obtener_circuitos_basica(user_basica: Optional[models.User]) -> List[int]:
    """
    Devuelve la lista ordenada de circuitos asignados explícitamente a una básica.
    Si no tiene circuitos asignados, devuelve [] (sin restricción de circuito -> ve el
    mismo padrón completo de su comuna que el usuario comunal).
    """
    if not user_basica or not user_basica.permiso_circuitos:
        return []
    circs = {
        int(str(c.circuito).strip())
        for c in user_basica.permiso_circuitos
        if c.circuito is not None and str(c.circuito).strip().isdigit()
    }
    return sorted(circs)


def calcular_grafico_circuitos(
    permiso_comuna: int,
    db: Session,
    lista_circuitos: List[int] = [],
    usuario_id: Optional[int] = None
):
    cond_join = (models.Afiliado.id == models.Seguimiento.afiliado_id)
    if usuario_id is not None:
        cond_join = and_(cond_join, models.Seguimiento.usuario_id == usuario_id)

    # 1. Armamos la consulta base con conteo de afiliados y contactados únicos (solo activos)
    query = db.query(
        models.Afiliado.circuito,
        func.count(func.distinct(models.Afiliado.id)).label("total_circuito"),
        func.count(func.distinct(case((models.Seguimiento.id != None, models.Afiliado.id)))).label("contactados")
    ).outerjoin(models.Seguimiento, cond_join).filter(models.Afiliado.activo == True)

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


def aplicar_filtros_graficos_afiliado(
    query,
    genero: Optional[str] = None,
    grupo_etario: Optional[str] = None,
    tipo_contacto: Optional[str] = None,
    organizacion: Optional[str] = None,
):
    """
    Aplica filtros opcionales (género, grupo etario, tipo de contacto y organización)
    sobre una consulta SQLAlchemy que incluya models.Afiliado.
    """
    if genero:
        query = query.filter(models.Afiliado.genero == genero)

    if grupo_etario:
        año_actual = date.today().year
        mes_dia = date.today().strftime("-%m-%d")
        corte_25 = str(año_actual - 25) + mes_dia
        corte_40 = str(año_actual - 40) + mes_dia
        corte_55 = str(año_actual - 55) + mes_dia
        corte_70 = str(año_actual - 70) + mes_dia

        fecha_volteada = (
            func.substr(models.Afiliado.fecha_nacimiento, 7, 4) + "-" +
            func.substr(models.Afiliado.fecha_nacimiento, 4, 2) + "-" +
            func.substr(models.Afiliado.fecha_nacimiento, 1, 2)
        )
        if grupo_etario == "16-25":
            query = query.filter(fecha_volteada >= corte_25)
        elif grupo_etario == "26-40":
            query = query.filter(fecha_volteada >= corte_40, fecha_volteada < corte_25)
        elif grupo_etario == "41-55":
            query = query.filter(fecha_volteada >= corte_55, fecha_volteada < corte_40)
        elif grupo_etario == "56-70":
            query = query.filter(fecha_volteada >= corte_70, fecha_volteada < corte_55)
        elif grupo_etario == "71+":
            query = query.filter(fecha_volteada < corte_70)

    if tipo_contacto:
        if tipo_contacto == "sin_contacto":
            query = query.filter(~models.Afiliado.seguimientos.any())
        else:
            query = query.filter(
                models.Afiliado.seguimientos.any(models.Seguimiento.resultado_contacto == tipo_contacto)
            )

    if organizacion:
        tiene_seg_org = models.Afiliado.seguimientos.any(
            and_(models.Seguimiento.organizacion.isnot(None), models.Seguimiento.organizacion != "")
        )
        if organizacion == "sin_organizacion":
            query = query.filter(
                ~models.Afiliado.militantes.any(),
                or_(
                    models.Afiliado.organizacion.is_(None),
                    models.Afiliado.organizacion == "",
                    models.Afiliado.organizacion == "Sin organización",
                ),
                or_(
                    ~tiene_seg_org,
                    models.Afiliado.seguimientos.any(models.Seguimiento.organizacion == "Sin organización"),
                ),
            )
        elif organizacion == "La Cámpora":
            query = query.filter(
                or_(
                    models.Afiliado.militantes.any(),
                    models.Afiliado.seguimientos.any(models.Seguimiento.organizacion == "La Cámpora"),
                    and_(models.Afiliado.organizacion == "La Cámpora", ~tiene_seg_org),
                )
            )
        else:
            query = query.filter(
                ~models.Afiliado.militantes.any(),
                or_(
                    models.Afiliado.seguimientos.any(models.Seguimiento.organizacion == organizacion),
                    and_(models.Afiliado.organizacion == organizacion, ~tiene_seg_org),
                ),
            )

    return query


def calcular_grafico_edades(
    permiso_comuna: int,
    db: Session,
    lista_circuitos: List[int] = [],
    filtros: Optional[dict] = None,
):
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

    # Hacemos la consulta agrupando por el rango que inventamos y el género (solo activos)
    query_edades = db.query(
        rango_etario,
        models.Afiliado.genero,
        func.count(models.Afiliado.id)
    ).filter(models.Afiliado.activo == True)
    if permiso_comuna != 0:
        query_edades = query_edades.filter(models.Afiliado.comuna == permiso_comuna)

    if len(lista_circuitos) > 0:
        query_edades = query_edades.filter(models.Afiliado.circuito.in_(lista_circuitos))

    if filtros:
        query_edades = aplicar_filtros_graficos_afiliado(query_edades, **filtros)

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


def calcular_grafico_estado_contacto(
    permiso_comuna: int,
    db: Session,
    lista_circuitos: List[int] = [],
    usuario_id: Optional[int] = None
):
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
    ).filter(models.Afiliado.activo == True)

    if permiso_comuna != 0:
        query = query.filter(models.Afiliado.comuna == permiso_comuna)

    if lista_circuitos and len(lista_circuitos) > 0:
        query = query.filter(models.Afiliado.circuito.in_(lista_circuitos))

    if usuario_id is not None:
        query = query.filter(models.Seguimiento.usuario_id == usuario_id)

    stats_estado = query.first()

    return {
        "etiquetas": ["Contactado", "No respondió", "No vive más ahí"],
        "valores": [stats_estado[0] or 0, stats_estado[1] or 0, stats_estado[2] or 0] if stats_estado else [0, 0, 0]
    }


def calcular_grafico_recepcion_contacto(
    permiso_comuna: int,
    db: Session,
    lista_circuitos: List[int] = [],
    usuario_id: Optional[int] = None
):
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
    ).filter(models.Afiliado.activo == True)

    if permiso_comuna != 0:
        query = query.filter(models.Afiliado.comuna == permiso_comuna)

    if lista_circuitos and len(lista_circuitos) > 0:
        query = query.filter(models.Afiliado.circuito.in_(lista_circuitos))

    if usuario_id is not None:
        query = query.filter(models.Seguimiento.usuario_id == usuario_id)

    stats_recepcion = query.first()

    return {
        "etiquetas": ["Buena", "Mala"],
        "valores": [stats_recepcion[0] or 0, stats_recepcion[1] or 0] if stats_recepcion else [0, 0]
    }


def calcular_tabla_cruzada(
    permiso_comuna: int,
    db: Session,
    lista_circuitos: List[int] = [],
    usuario_id: Optional[int] = None
):
    # 1. Hacemos una consulta rápida trayendo los datos crudos agrupados
    query = db.query(
        models.Afiliado.fecha_nacimiento,
        models.Afiliado.genero,
        models.Seguimiento.resultado_contacto,
        func.count(func.distinct(models.Afiliado.id))
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    ).filter(
        models.Afiliado.activo == True,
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

    if usuario_id is not None:
        query = query.filter(models.Seguimiento.usuario_id == usuario_id)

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

def calcular_grafico_referencia_politica(
    permiso_comuna: int,
    db: Session,
    lista_circuitos: List[int] = [],
    usuario_id: Optional[int] = None,
    basica_id: Optional[int] = None,
    filtros: Optional[dict] = None,
):
    mapeo_alianza_label = {
        "LC+Aliados": "La Cámpora + Aliados",
        "NEP+Aliados": "NEP + Aliados",
        "PxC": "PxC",
        "MDF": "MDF",
    }
    referencias_permitidas = [
        "La Cámpora + Aliados",
        "NEP + Aliados",
        "PxC",
        "MDF",
        "Sin organización",
    ]

    dict_afiliados = {}

    def obtener_eje(comuna_val, circuito_val):
        if permiso_comuna == 0:
            return f"C{comuna_val}" if comuna_val else "Sin"
        return str(circuito_val) if circuito_val else "Sin"

    # 1. Militantes (pertenecen a UB de La Cámpora -> "La Cámpora + Aliados" y tienen prioridad máxima)
    query_militantes = db.query(
        models.Afiliado.id,
        models.Afiliado.comuna,
        models.Afiliado.circuito
    ).join(
        models.Militante, models.Afiliado.id == models.Militante.afiliado_id
    ).filter(models.Afiliado.activo == True)

    if permiso_comuna != 0:
        query_militantes = query_militantes.filter(models.Afiliado.comuna == permiso_comuna)
    if lista_circuitos and len(lista_circuitos) > 0:
        query_militantes = query_militantes.filter(models.Afiliado.circuito.in_(lista_circuitos))
    if basica_id is not None:
        query_militantes = query_militantes.filter(models.Militante.basica_id == basica_id)
    if filtros:
        query_militantes = aplicar_filtros_graficos_afiliado(query_militantes, **filtros)

    for afi_id, comuna_val, circuito_val in query_militantes.all():
        dict_afiliados[afi_id] = {
            "eje": obtener_eje(comuna_val, circuito_val),
            "ref": "La Cámpora + Aliados",
            "es_militante": True,
        }

    # 2. Afiliados con campo 'alianza' o marcados explícitamente como 'Sin organización'
    query_alianza = db.query(
        models.Afiliado.id,
        models.Afiliado.comuna,
        models.Afiliado.circuito,
        models.Afiliado.alianza,
        models.Afiliado.organizacion,
    ).filter(
        models.Afiliado.activo == True,
        or_(
            and_(models.Afiliado.alianza.isnot(None), models.Afiliado.alianza != ""),
            models.Afiliado.organizacion == "Sin organización",
        ),
    )

    if permiso_comuna != 0:
        query_alianza = query_alianza.filter(models.Afiliado.comuna == permiso_comuna)
    if lista_circuitos and len(lista_circuitos) > 0:
        query_alianza = query_alianza.filter(models.Afiliado.circuito.in_(lista_circuitos))
    if filtros:
        query_alianza = aplicar_filtros_graficos_afiliado(query_alianza, **filtros)

    for afi_id, comuna_val, circuito_val, alianza_val, org_val in query_alianza.all():
        if afi_id in dict_afiliados and dict_afiliados[afi_id].get("es_militante"):
            continue
        alianza_limpia = str(alianza_val).strip() if alianza_val else ""
        ref = mapeo_alianza_label.get(alianza_limpia)
        if not ref and str(org_val or "").strip() == "Sin organización":
            ref = "Sin organización"
        if ref:
            dict_afiliados[afi_id] = {
                "eje": obtener_eje(comuna_val, circuito_val),
                "ref": ref,
            }

    # 3. Si se filtra por un usuario específico (ej. Básica en vista Comuna), superponer sus seguimientos
    if usuario_id is not None:
        query_seg = db.query(
            models.Afiliado.id,
            models.Afiliado.comuna,
            models.Afiliado.circuito,
            models.Seguimiento.organizacion,
            models.Seguimiento.referencia_gremial,
        ).join(
            models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
        ).filter(
            models.Afiliado.activo == True,
            models.Seguimiento.usuario_id == usuario_id,
            or_(
                and_(models.Seguimiento.organizacion.isnot(None), models.Seguimiento.organizacion != ""),
                and_(models.Seguimiento.referencia_gremial.isnot(None), models.Seguimiento.referencia_gremial != ""),
            ),
        ).order_by(models.Seguimiento.id.asc())

        if permiso_comuna != 0:
            query_seg = query_seg.filter(models.Afiliado.comuna == permiso_comuna)
        if lista_circuitos and len(lista_circuitos) > 0:
            query_seg = query_seg.filter(models.Afiliado.circuito.in_(lista_circuitos))
        if filtros:
            query_seg = aplicar_filtros_graficos_afiliado(query_seg, **filtros)

        for afi_id, comuna_val, circuito_val, org_seg, gremio_seg in query_seg.all():
            if afi_id in dict_afiliados and dict_afiliados[afi_id].get("es_militante"):
                continue
            alianza_seg = models.calcular_alianza(org_seg, gremio_seg)
            ref_seg = mapeo_alianza_label.get(alianza_seg) if alianza_seg else None
            if not ref_seg and str(org_seg or "").strip() == "Sin organización":
                ref_seg = "Sin organización"
            if ref_seg:
                dict_afiliados[afi_id] = {
                    "eje": obtener_eje(comuna_val, circuito_val),
                    "ref": ref_seg,
                }
            elif org_seg and str(org_seg).strip():
                dict_afiliados.pop(afi_id, None)

    # 4. Sumamos los totales finales por eje (Comuna en Admin, Circuito en Comuna)
    conteo_final = {}

    for afi_id, data in dict_afiliados.items():
        eje = data["eje"]
        ref = data["ref"]
        if ref not in referencias_permitidas:
            continue

        if eje not in conteo_final:
            conteo_final[eje] = {r: 0 for r in referencias_permitidas}

        conteo_final[eje][ref] += 1

    def orden_eje(clave: str):
        num = clave.lstrip("C")
        return (0, int(num)) if num.isdigit() else (1, clave)

    ejes_ordenados = sorted(list(conteo_final.keys()), key=orden_eje)
    datasets_org = []

    for ref in referencias_permitidas:
        serie = [conteo_final[e][ref] for e in ejes_ordenados]
        if sum(serie) > 0:
            datasets_org.append({
                "label": ref,
                "data": serie,
            })

    return {
        "etiquetas": ejes_ordenados,
        "datasets": datasets_org,
    }


def calcular_ranking_comuna(
    db: Session,
    comuna: Optional[int] = None,
    agrupar_por: str = "circuito",
    filtros: Optional[dict] = None,
):
    if comuna and comuna != 0 and agrupar_por == "basica":
        q_total_comuna = (
            db.query(func.count(distinct(models.Afiliado.id)))
            .filter(models.Afiliado.comuna == comuna, models.Afiliado.activo == True)
        )
        if filtros:
            q_total_comuna = aplicar_filtros_graficos_afiliado(q_total_comuna, **filtros)
        total_afiliados_comuna = q_total_comuna.scalar() or 0
        basicas_comuna = (
            db.query(models.Basica)
            .filter(models.Basica.comuna == comuna)
            .order_by(models.Basica.nombre)
            .all()
        )
        basica_user_map = {}
        for basica in basicas_comuna:
            user_b = obtener_usuario_de_basica(basica, db)
            basica_user_map[basica.id] = user_b.id if user_b else None

        user_ids = [uid for uid in basica_user_map.values() if uid is not None]
        contactados_por_user = {}
        if user_ids:
            q_filas_cont = (
                db.query(
                    models.Seguimiento.usuario_id,
                    func.count(distinct(models.Afiliado.id)).label("total_contactados")
                )
                .join(models.Afiliado, models.Afiliado.id == models.Seguimiento.afiliado_id)
                .filter(
                    models.Afiliado.comuna == comuna,
                    models.Afiliado.activo == True,
                    models.Seguimiento.usuario_id.in_(user_ids)
                )
            )
            if filtros:
                q_filas_cont = aplicar_filtros_graficos_afiliado(q_filas_cont, **filtros)
            filas_cont = q_filas_cont.group_by(models.Seguimiento.usuario_id).all()
            for uid, tot_c in filas_cont:
                contactados_por_user[uid] = tot_c or 0

        data = []
        for basica in basicas_comuna:
            uid = basica_user_map.get(basica.id)
            tot_contactados = contactados_por_user.get(uid, 0) if uid is not None else 0
            porcentaje = (tot_contactados / total_afiliados_comuna) * 100 if total_afiliados_comuna > 0 else 0.0
            data.append({
                "comuna": basica.nombre.strip(),
                "porcentaje": round(porcentaje, 1),
                "contactados": tot_contactados,
                "total_afiliados": total_afiliados_comuna
            })

        return sorted(data, key=lambda x: (x["porcentaje"], x["contactados"]), reverse=True)

    por_circuito = bool(comuna and comuna != 0)
    col_eje = models.Afiliado.circuito if por_circuito else models.Afiliado.comuna

    q_totales = db.query(
        col_eje.label("eje"),
        func.count(models.Afiliado.id).label("total_afiliados"),
    ).filter(models.Afiliado.activo == True)

    q_contactados = (
        db.query(
            col_eje.label("eje"),
            func.count(distinct(models.Seguimiento.afiliado_id)).label("total_contactados"),
        )
        .join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.activo == True)
    )

    if por_circuito:
        q_totales = q_totales.filter(models.Afiliado.comuna == comuna, models.Afiliado.circuito.isnot(None))
        q_contactados = q_contactados.filter(models.Afiliado.comuna == comuna, models.Afiliado.circuito.isnot(None))
    else:
        q_totales = q_totales.filter(models.Afiliado.comuna.isnot(None))
        q_contactados = q_contactados.filter(models.Afiliado.comuna.isnot(None))

    if filtros:
        q_totales = aplicar_filtros_graficos_afiliado(q_totales, **filtros)
        q_contactados = aplicar_filtros_graficos_afiliado(q_contactados, **filtros)

    totales_map = {r.eje: r.total_afiliados for r in q_totales.group_by(col_eje).all()}
    contactados_map = {r.eje: r.total_contactados for r in q_contactados.group_by(col_eje).all()}

    data = []
    for eje, total_afiliados in totales_map.items():
        if total_afiliados > 0:
            total_contactados = contactados_map.get(eje, 0)
            porcentaje = (total_contactados / total_afiliados) * 100
            data.append({
                "comuna": str(eje),
                "porcentaje": round(porcentaje, 1),
                "contactados": total_contactados,
                "total_afiliados": total_afiliados
            })

    # Ordenamos de mayor a menor para el gráfico
    return sorted(data, key=lambda x: (x["porcentaje"], x["contactados"]), reverse=True)


def calcular_grafico_cantidad_afiliados(
    db: Session,
    comuna: Optional[int] = None,
    filtros: Optional[dict] = None,
):
    col_mujeres = func.sum(case((models.Afiliado.genero == 'F', 1), else_=0)).label("mujeres")
    col_varones = func.sum(case((models.Afiliado.genero == 'M', 1), else_=0)).label("varones")

    if comuna and comuna != 0:
        q = (
            db.query(
                models.Afiliado.circuito.label("eje"),
                func.count(models.Afiliado.id).label("total"),
                col_mujeres,
                col_varones,
            )
            .filter(models.Afiliado.comuna == comuna, models.Afiliado.circuito.isnot(None), models.Afiliado.activo == True)
        )
        if filtros:
            q = aplicar_filtros_graficos_afiliado(q, **filtros)
        resultados = q.group_by(models.Afiliado.circuito).order_by(models.Afiliado.circuito).all()
    else:
        q = (
            db.query(
                models.Afiliado.comuna.label("eje"),
                func.count(models.Afiliado.id).label("total"),
                col_mujeres,
                col_varones,
            )
            .filter(models.Afiliado.comuna.isnot(None), models.Afiliado.activo == True)
        )
        if filtros:
            q = aplicar_filtros_graficos_afiliado(q, **filtros)
        resultados = q.group_by(models.Afiliado.comuna).order_by(models.Afiliado.comuna).all()

    return [
        {
            "comuna": str(r.eje),
            "total": r.total,
            "mujeres": int(r.mujeres or 0),
            "varones": int(r.varones or 0),
        }
        for r in resultados
    ]


def calcular_grafico_estado_contacto_por_comuna(
    db: Session,
    comuna: Optional[int] = None,
    filtros: Optional[dict] = None,
):
    por_circuito = bool(comuna and comuna != 0)
    col_eje = models.Afiliado.circuito if por_circuito else models.Afiliado.comuna

    q_ejes = db.query(col_eje).filter(models.Afiliado.activo == True)
    query = (
        db.query(
            col_eje.label("eje"),
            # Contamos afiliados únicos que fueron contactados
            func.count(distinct(
                case(
                    (models.Seguimiento.resultado_contacto.in_([
                        'Contactado – buena recepción',
                        'Contactado – mala recepción'
                    ]), models.Seguimiento.afiliado_id)
                )
            )).label("contactado"),

            # Contamos afiliados únicos que "No respondió"
            func.count(distinct(
                case(
                    (models.Seguimiento.resultado_contacto.in_([
                        'No respondió – dejamos carta',
                        'No respondió – no dejamos nada'
                    ]), models.Seguimiento.afiliado_id)
                )
            )).label("no_respondio"),

            # Contamos afiliados únicos que "No vive más ahí"
            func.count(distinct(
                case(
                    (models.Seguimiento.resultado_contacto == 'No vive más ahí / se mudó', models.Seguimiento.afiliado_id)
                )
            )).label("no_vive_mas_ahi")
        )
        .join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.activo == True)
    )

    if por_circuito:
        q_ejes = q_ejes.filter(models.Afiliado.comuna == comuna, models.Afiliado.circuito.isnot(None))
        query = query.filter(models.Afiliado.comuna == comuna, models.Afiliado.circuito.isnot(None))
    else:
        q_ejes = q_ejes.filter(models.Afiliado.comuna.isnot(None), models.Afiliado.comuna != 0)
        query = query.filter(models.Afiliado.comuna.isnot(None), models.Afiliado.comuna != 0)

    if filtros:
        q_ejes = aplicar_filtros_graficos_afiliado(q_ejes, **filtros)
        query = aplicar_filtros_graficos_afiliado(query, **filtros)

    ejes = sorted([r[0] for r in q_ejes.distinct().all()])
    resultados_map = {
        r.eje: r for r in query.group_by(col_eje).all()
    }

    # Armamos la lista de diccionarios con el formato exacto que espera Chart.js
    data = []
    for eje in ejes:
        r = resultados_map.get(eje)
        data.append({
            "comuna": str(eje),
            "contactado": (r.contactado or 0) if r else 0,
            "no_respondio": (r.no_respondio or 0) if r else 0,
            "no_vive_mas_ahi": (r.no_vive_mas_ahi or 0) if r else 0
        })

    return data


def calcular_ranking_afines(
    db: Session,
    comuna: Optional[int] = None,
    filtros: Optional[dict] = None,
):
    organizaciones_afines = {"La Cámpora", "Cámpora", "LC", "PxC", "PXC", "NEP"}
    por_circuito = bool(comuna and comuna != 0)
    col_eje = models.Afiliado.circuito if por_circuito else models.Afiliado.comuna

    def _aplicar_filtro_eje(q):
        if por_circuito:
            q = q.filter(models.Afiliado.comuna == comuna, models.Afiliado.circuito.isnot(None))
        else:
            q = q.filter(models.Afiliado.comuna.isnot(None), models.Afiliado.comuna != 0)
        if filtros:
            q = aplicar_filtros_graficos_afiliado(q, **filtros)
        return q

    # 1. Totales de afiliados y contactados reales (en 2 consultas rápidas sin outerjoin masivo)
    q_totales = _aplicar_filtro_eje(
        db.query(col_eje.label("eje"), func.count(models.Afiliado.id).label("total"))
        .filter(models.Afiliado.activo == True)
    )
    totales_map = {r.eje: r.total for r in q_totales.group_by(col_eje).all()}

    q_contactados = _aplicar_filtro_eje(
        db.query(col_eje.label("eje"), func.count(distinct(models.Seguimiento.afiliado_id)).label("total"))
        .join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.activo == True)
    )
    contactados_map = {r.eje: r.total for r in q_contactados.group_by(col_eje).all()}

    # 2. Conteo base de afines según Padrón directo en SQL
    q_afines_padron = _aplicar_filtro_eje(
        db.query(col_eje.label("eje"), func.count(models.Afiliado.id).label("total"))
        .filter(models.Afiliado.activo == True, models.Afiliado.organizacion.in_(organizaciones_afines))
    )
    afines_por_eje = {r.eje: r.total for r in q_afines_padron.group_by(col_eje).all()}

    # 3. Ajustes por Militantes y Seguimientos (solo sobre los IDs involucrados)
    militantes_ids = {m[0] for m in db.query(models.Militante.afiliado_id).all()}

    seg_org_por_afiliado = {}
    seg_adherentes_ids = set()
    segs_raw = (
        db.query(
            models.Seguimiento.afiliado_id,
            models.Seguimiento.organizacion,
            models.Seguimiento.vinculo,
        )
        .order_by(models.Seguimiento.id.asc())
        .all()
    )
    for af_id, org_s, vinc_s in segs_raw:
        if org_s and str(org_s).strip():
            seg_org_por_afiliado[af_id] = str(org_s).strip()
        if vinc_s and str(vinc_s).strip() == "Adherente":
            seg_adherentes_ids.add(af_id)

    ids_especiales = list(militantes_ids | seg_adherentes_ids | set(seg_org_por_afiliado.keys()))
    for i in range(0, len(ids_especiales), 500):
        lote_ids = ids_especiales[i:i + 500]
        q_lote = _aplicar_filtro_eje(
            db.query(models.Afiliado.id, col_eje, models.Afiliado.organizacion)
            .filter(models.Afiliado.activo == True, models.Afiliado.id.in_(lote_ids))
        )
        for af_id, eje_val, org_padron in q_lote.all():
            padron_str = str(org_padron).strip() if org_padron else ""
            estaba_en_padron_afin = padron_str in organizaciones_afines
            org_efectiva = seg_org_por_afiliado.get(af_id) or padron_str
            es_afin_ahora = (
                (af_id in militantes_ids)
                or (af_id in seg_adherentes_ids)
                or (org_efectiva in organizaciones_afines)
            )
            if es_afin_ahora and not estaba_en_padron_afin:
                afines_por_eje[eje_val] = afines_por_eje.get(eje_val, 0) + 1
            elif estaba_en_padron_afin and not es_afin_ahora:
                afines_por_eje[eje_val] = afines_por_eje.get(eje_val, 0) - 1

    prefijo = "Circuito" if por_circuito else "Comuna"
    data = []
    for eje, total_afiliados in totales_map.items():
        if total_afiliados > 0:
            total_contactados = contactados_map.get(eje, 0)
            total_afines = afines_por_eje.get(eje, 0)
            pct_contactados = (total_contactados / total_afiliados) * 100
            pct_afines = (total_afines / total_afiliados) * 100

            data.append({
                "comuna": f"{prefijo} {eje}",
                "afiliados": total_afiliados,
                "contactados": total_contactados,
                "afines": total_afines,
                "pct_contactados": round(pct_contactados, 1),
                "pct_afines": round(pct_afines, 1)
            })

    return sorted(data, key=lambda x: x["pct_afines"], reverse=True)



# ==================================== ENDPOINTS ====================================

headers = {"Cache-Control": "private, no-cache, no-store"}
acceso_admin = VerificadorDeRoles(["admin"])
acceso_comuna = VerificadorDeRoles(["comuna"])
acceso_admin_y_comuna = VerificadorDeRoles(["admin", "comuna"])
acceso_todos = VerificadorDeRoles(["admin", "comuna", "basica"])

@app.get("/")
async def index_get(request: Request):
    token = request.cookies.get(SESSION_COOKIE_NAME)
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
    
    token = request.cookies.get(SESSION_COOKIE_NAME)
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
        basica_db = obtener_basica_de_usuario(user_db, db)
        nombre_basica = basica_db.nombre.strip() if basica_db and basica_db.nombre else None
    
    token = crear_token_de_acceso(data={"sub": user_db.usuario, "rol": "coordinador", "permiso_comuna": user_db.permiso_comuna, "es_basica": user_db.es_basica, "nombre": nombre_basica})
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=3600,
        secure=settings.use_secure_cookie,
        samesite="lax"
    )

    return {"message": "Login exitoso."}


@app.post("/logout")
async def logout_post(response: Response):
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.use_secure_cookie,
        samesite="lax"
    )
    return {"mensaje": "Logout exitoso."}


@app.get("/afiliados")
def afiliados_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    if not usuario:
        return RedirectResponse(url="/login")

    usuario_db = db.query(models.User).filter(models.User.usuario == usuario["sub"]).first()
    if not usuario_db:
        raise HTTPException(status_code=401, detail="Usuario no encontrado")

    cache_key = (
        "afiliados",
        int(usuario_db.permiso_comuna),
        bool(usuario_db.es_basica),
        usuario_db.id if usuario_db.es_basica else None,
    )
    cached_json = obtener_de_cache(cache_key)
    if cached_json is not None:
        return Response(content=cached_json, media_type="application/json")

    lista_circuitos = []
    if usuario_db.permiso_comuna != 0 and usuario_db.es_basica:
        lista_circuitos = obtener_circuitos_basica(usuario_db)

    # 1. Traer seguimientos como tuplas (mucho más rápido que hidratar objetos ORM)
    q_seg = db.query(
        models.Seguimiento.id,
        models.Seguimiento.afiliado_id,
        models.Seguimiento.usuario_id,
        models.Seguimiento.fecha,
        models.Seguimiento.ultimo_contacto,
        models.Seguimiento.quien_cargo,
        models.Seguimiento.resultado_contacto,
        models.Seguimiento.estado_carnet,
        models.Seguimiento.organizacion,
        models.Seguimiento.vinculo,
        models.Seguimiento.referencia_gremial,
        models.Seguimiento.quien_atendio,
        models.Seguimiento.certificador_afiliacion,
        models.Seguimiento.requiere_seguimiento,
        models.Seguimiento.telefono,
        models.Seguimiento.telefono_alt,
        models.Seguimiento.mail,
        models.Seguimiento.observaciones,
    )
    if usuario_db.es_basica:
        q_seg = q_seg.filter(models.Seguimiento.usuario_id == usuario_db.id)
    elif usuario_db.permiso_comuna != 0:
        q_seg = q_seg.join(models.Afiliado, models.Afiliado.id == models.Seguimiento.afiliado_id).filter(
            models.Afiliado.comuna == int(usuario_db.permiso_comuna)
        )

    segs_por_afiliado = {}
    for s in q_seg.order_by(models.Seguimiento.id.asc()).all():
        fecha_val = s[3].strftime("%Y-%m-%d") if hasattr(s[3], "strftime") else s[3]
        af_id = s[1]
        segs_por_afiliado.setdefault(af_id, []).append({
            "id": s[0],
            "afiliado_id": af_id,
            "usuario_id": s[2],
            "fecha": fecha_val,
            "ultimo_contacto": s[4],
            "quien_cargo": s[5],
            "resultado_contacto": s[6],
            "estado_carnet": s[7],
            "organizacion": s[8],
            "vinculo": s[9],
            "referencia_gremial": s[10],
            "quien_atendio": s[11],
            "certificador_afiliacion": s[12],
            "requiere_seguimiento": s[13],
            "telefono": s[14],
            "telefono_alt": s[15],
            "mail": s[16],
            "observaciones": s[17],
        })

    # 1b. Traer militantes con su básica asignada
    militante_por_afiliado = {}
    q_mil = db.query(
        models.Militante.afiliado_id,
        models.Basica.id,
        models.Basica.nombre,
        models.Basica.comuna,
    ).join(models.Basica, models.Militante.basica_id == models.Basica.id)
    for af_id, basica_id, basica_nombre, basica_comuna in q_mil.all():
        militante_por_afiliado[af_id] = {
            "id": basica_id,
            "nombre": basica_nombre,
            "comuna": basica_comuna,
        }

    # 2. Traer afiliados como tuplas
    q_af = db.query(
        models.Afiliado.id,
        models.Afiliado.dni,
        models.Afiliado.tipo_documento,
        models.Afiliado.apellido,
        models.Afiliado.nombre,
        models.Afiliado.genero,
        models.Afiliado.fecha_nacimiento,
        models.Afiliado.fecha_afiliacion,
        models.Afiliado.profesion,
        models.Afiliado.novedad,
        models.Afiliado.activo,
        models.Afiliado.comuna,
        models.Afiliado.barrio,
        models.Afiliado.circuito,
        models.Afiliado.domicilio,
        models.Afiliado.piso_dpto,
        models.Afiliado.cp,
        models.Afiliado.telefono,
        models.Afiliado.telefono_alternativo,
        models.Afiliado.mail,
        models.Afiliado.organizacion,
        models.Afiliado.referencia_gremial,
        models.Afiliado.grupo,
        models.Afiliado.alianza,
    )
    if usuario_db.permiso_comuna != 0:
        q_af = q_af.filter(models.Afiliado.comuna == int(usuario_db.permiso_comuna))
        if usuario_db.es_basica and len(lista_circuitos) > 0:
            q_af = q_af.filter(models.Afiliado.circuito.in_(lista_circuitos))

    q_af = q_af.order_by(models.Afiliado.id.asc())

    resultado = [
        {
            "id": r[0],
            "dni": r[1],
            "tipo_documento": r[2],
            "apellido": r[3],
            "nombre": r[4],
            "genero": r[5],
            "fecha_nacimiento": r[6],
            "fecha_afiliacion": r[7],
            "profesion": r[8],
            "novedad": r[9],
            "activo": r[10],
            "comuna": r[11],
            "barrio": r[12],
            "circuito": r[13],
            "domicilio": r[14],
            "piso_dpto": r[15],
            "cp": r[16],
            "telefono": r[17],
            "telefono_alternativo": r[18],
            "mail": r[19],
            "organizacion": r[20],
            "referencia_gremial": r[21],
            "grupo": r[22],
            "alianza": r[23],
            "basica_militante": militante_por_afiliado.get(r[0]),
            "seguimientos": segs_por_afiliado.get(r[0], []),
        }
        for r in q_af.all()
    ]

    json_bytes = json.dumps(resultado, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    guardar_en_cache(cache_key, json_bytes)
    return Response(content=json_bytes, media_type="application/json")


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
    if request.afiliado_id is not None:
        afiliado_db = db.query(models.Afiliado).filter(models.Afiliado.id == request.afiliado_id).first()
    else:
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

    # Si el seguimiento informa una nueva organización o referencia gremial, actualizamos también la ficha del afiliado y su alianza
    if request.seguimiento.organizacion and request.seguimiento.organizacion.strip():
        afiliado_db.organizacion = request.seguimiento.organizacion.strip()
    if request.seguimiento.referencia_gremial and request.seguimiento.referencia_gremial.strip():
        afiliado_db.referencia_gremial = request.seguimiento.referencia_gremial.strip()
    afiliado_db.alianza = models.calcular_alianza(
        afiliado_db.organizacion,
        afiliado_db.referencia_gremial,
    )

    try:
        db.add(nuevo_seguimiento)
        db.commit()
        invalidar_cache_estadisticas()
        return {"ok": True, "mensaje": "Seguimiento guardado con éxito."}
    except Exception as e:
        db.rollback()   
        print(f"❌ Error al guardar seguimiento: {e}")
        raise HTTPException(status_code=500, detail="Error interno al guardar en la base de datos.")


@app.get("/kpis")
def kpis_get(
    comuna: Optional[int] = None,
    basica_id: Optional[int] = None,
    db: Session = Depends(get_db),
    usuario: dict = Depends(obtener_usuario)
):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))
    es_basica = bool(usuario.get("es_basica", False))
    cache_key = ("kpis", permiso_comuna, es_basica, usuario.get("sub") if es_basica else None, comuna, basica_id)
    cached = obtener_de_cache(cache_key)
    if cached is not None:
        return cached

    effective_comuna = permiso_comuna
    lista_circuitos = []
    usuario_filtro_id = None
    basica_filtro_id = None

    if permiso_comuna == 0:
        if comuna is not None and int(comuna) > 0:
            effective_comuna = int(comuna)
    elif permiso_comuna > 0 and not es_basica:
        if basica_id is not None and int(basica_id) > 0:
            basica = db.query(models.Basica).filter(
                models.Basica.id == int(basica_id),
                models.Basica.comuna == permiso_comuna
            ).first()
            if basica:
                basica_filtro_id = basica.id
                user_basica = obtener_usuario_de_basica(basica, db)
                usuario_filtro_id = user_basica.id if user_basica else -1
                lista_circuitos = obtener_circuitos_basica(user_basica)
    elif permiso_comuna > 0 and es_basica:
        usuario_db = db.query(models.User).filter(models.User.usuario == usuario.get("sub")).first()
        usuario_filtro_id = usuario_db.id if usuario_db else -1
        lista_circuitos = obtener_circuitos_basica(usuario_db)

    query_base = db.query(models.Afiliado).filter(models.Afiliado.activo == True)
    if effective_comuna != 0:
        query_base = query_base.filter(models.Afiliado.comuna == effective_comuna)
    if lista_circuitos and len(lista_circuitos) > 0:
        query_base = query_base.filter(models.Afiliado.circuito.in_(lista_circuitos))

    total_afiliados = query_base.count()
    
    # Cobertura: exclusivamente afiliados con al menos un Seguimiento real registrado
    query_contactados = query_base.join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
    if usuario_filtro_id is not None:
        query_contactados = query_contactados.filter(models.Seguimiento.usuario_id == usuario_filtro_id)
    total_contactados = query_contactados.with_entities(func.count(func.distinct(models.Afiliado.id))).scalar() or 0

    # Afiliación política: afiliados con organización política (en Padrón, Seguimiento o Militantes), excluyendo 'Sin organización'
    ids_padron_org = {
        r[0] for r in query_base.filter(
            models.Afiliado.organizacion.isnot(None),
            models.Afiliado.organizacion != '',
            models.Afiliado.organizacion != 'Sin organización'
        ).with_entities(models.Afiliado.id).all()
    }
    ids_seg_org = {}
    query_seg_org = (
        query_base.join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Seguimiento.organizacion.isnot(None), models.Seguimiento.organizacion != '')
    )
    if usuario_filtro_id is not None:
        query_seg_org = query_seg_org.filter(models.Seguimiento.usuario_id == usuario_filtro_id)

    for af_id, org_s in (
        query_seg_org
        .order_by(models.Seguimiento.id.asc())
        .with_entities(models.Afiliado.id, models.Seguimiento.organizacion)
        .all()
    ):
        ids_seg_org[af_id] = str(org_s).strip()

    query_militantes_kpi = query_base.join(models.Militante, models.Afiliado.id == models.Militante.afiliado_id)
    if basica_filtro_id is not None:
        query_militantes_kpi = query_militantes_kpi.filter(models.Militante.basica_id == basica_filtro_id)

    ids_militantes = {
        r[0] for r in query_militantes_kpi.with_entities(models.Afiliado.id).all()
    }

    ids_con_afiliacion = set(ids_padron_org) | set(ids_militantes)
    for af_id, org_final in ids_seg_org.items():
        if org_final == "Sin organización" and af_id not in ids_militantes:
            ids_con_afiliacion.discard(af_id)
        else:
            ids_con_afiliacion.add(af_id)

    total_afiliacion_politica = len(ids_con_afiliacion)

    resultado = {
        "total_afiliados": total_afiliados,
        "total_contactados": total_contactados,
        "total_afiliacion_politica": total_afiliacion_politica,
        "porcentaje_afiliacion": round((total_afiliacion_politica / total_afiliados * 100), 1) if total_afiliados > 0 else 0,
        "porcentaje_contacto": round((total_contactados / total_afiliados * 100), 1) if total_afiliados > 0 else 0
    }
    guardar_en_cache(cache_key, resultado)
    return resultado


@app.get("/estadisticas_basica")
def estadisticas_basica_get(db: Session = Depends(get_db), usuario: dict = Depends(acceso_todos)):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))
    cache_key = ("estadisticas_basica", permiso_comuna, usuario.get("sub") if usuario.get("es_basica") else None)
    cached = obtener_de_cache(cache_key)
    if cached is not None:
        return cached

    usuario_db = db.query(models.User).filter(models.User.usuario == usuario.get("sub")).first()
    lista_circuitos = []
    usuario_filtro_id = None
    if usuario_db and usuario_db.es_basica:
        usuario_filtro_id = usuario_db.id
        lista_circuitos = obtener_circuitos_basica(usuario_db)

    grafico_edades = calcular_grafico_edades(permiso_comuna, db, lista_circuitos)
    grafico_circuitos = calcular_grafico_circuitos(permiso_comuna, db, lista_circuitos, usuario_filtro_id)
    grafico_estado_contacto = calcular_grafico_estado_contacto(permiso_comuna, db, lista_circuitos, usuario_filtro_id)
    grafico_recepcion_contacto = calcular_grafico_recepcion_contacto(permiso_comuna, db, lista_circuitos, usuario_filtro_id)

    resultado = {
        "grafico_edades": grafico_edades,
        "grafico_circuitos": grafico_circuitos,
        "grafico_estado_contacto": grafico_estado_contacto,
        "grafico_recepcion_contacto": grafico_recepcion_contacto
    }
    guardar_en_cache(cache_key, resultado)
    return resultado


@app.get("/estadisticas_comuna")
def estadisticas_comuna_get(
    basica_id: Optional[int] = None,
    db: Session = Depends(get_db),
    usuario: dict = Depends(acceso_comuna)
):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))
    cache_key = ("estadisticas_comuna", permiso_comuna, basica_id)
    cached = obtener_de_cache(cache_key)
    if cached is not None:
        return cached

    lista_circuitos = []
    usuario_filtro_id = None
    basica_filtro_id = None

    if basica_id is not None and int(basica_id) > 0:
        basica = db.query(models.Basica).filter(
            models.Basica.id == int(basica_id),
            models.Basica.comuna == permiso_comuna
        ).first()
        if basica:
            basica_filtro_id = basica.id
            user_basica = obtener_usuario_de_basica(basica, db)
            usuario_filtro_id = user_basica.id if user_basica else -1
            lista_circuitos = obtener_circuitos_basica(user_basica)

    # 1. Gráfico de distribución por circuito
    grafico_circuitos = calcular_grafico_circuitos(permiso_comuna, db, lista_circuitos, usuario_filtro_id)

    # 2. Gráfico de división demográfica
    grafico_edades = calcular_grafico_edades(permiso_comuna, db, lista_circuitos) 

    # 3. Gráfico del estado de los contactos (contactado, no contactado, no vive más aca) 
    grafico_estado_contacto = calcular_grafico_estado_contacto(permiso_comuna, db, lista_circuitos, usuario_filtro_id)

    # 4. Gráfico de recepción del contacto (buena o mala)
    grafico_recepcion_contacto = calcular_grafico_recepcion_contacto(permiso_comuna, db, lista_circuitos, usuario_filtro_id)

    # 5. Gráfico tabla no respondio / buena recepcion, separado por sexo y edad
    grafico_tabla_cruzada = calcular_tabla_cruzada(permiso_comuna, db, lista_circuitos, usuario_filtro_id)

    # 6. Gráfico referencia política
    grafico_referencia_politica = calcular_grafico_referencia_politica(
        permiso_comuna, db, lista_circuitos, usuario_filtro_id, basica_filtro_id
    )

    resultado = {
        "grafico_circuitos": grafico_circuitos,
        "grafico_edades": grafico_edades,
        "grafico_estado_contacto": grafico_estado_contacto,
        "grafico_recepcion_contacto": grafico_recepcion_contacto,
        "grafico_tabla_cruzada": grafico_tabla_cruzada,
        "grafico_referencia_politica": grafico_referencia_politica
    }
    guardar_en_cache(cache_key, resultado)
    return resultado


@app.get("/estadisticas_admin")
def estadisticas_admin_get(
    comuna: Optional[int] = None,
    agrupar_ranking: Optional[str] = "circuito",
    genero: Optional[str] = None,
    grupo_etario: Optional[str] = None,
    tipo_contacto: Optional[str] = None,
    organizacion: Optional[str] = None,
    db: Session = Depends(get_db),
    usuario: dict = Depends(acceso_admin)
):
    comuna_filtro = int(comuna) if (comuna is not None and int(comuna) > 0) else 0
    agrupar_modo = "basica" if (comuna_filtro > 0 and agrupar_ranking == "basica") else "circuito"
    filtros = {
        "genero": genero.strip() or None if genero else None,
        "grupo_etario": grupo_etario.strip() or None if grupo_etario else None,
        "tipo_contacto": tipo_contacto.strip() or None if tipo_contacto else None,
        "organizacion": organizacion.strip() or None if organizacion else None,
    }
    cache_key = (
        "estadisticas_admin",
        comuna_filtro,
        agrupar_modo,
        filtros["genero"],
        filtros["grupo_etario"],
        filtros["tipo_contacto"],
        filtros["organizacion"],
    )
    cached = obtener_de_cache(cache_key)
    if cached is not None:
        return cached

    # 1. Gráfico de ranking por comunas (o por circuitos / básicas si comuna_filtro > 0)
    grafico_ranking_comuna = calcular_ranking_comuna(db, comuna_filtro, agrupar_modo, filtros)

    # 2. Gráfico de cantidad de afiliados por comuna (o por circuito si comuna_filtro > 0)
    grafico_cantidad_afiliados = calcular_grafico_cantidad_afiliados(db, comuna_filtro, filtros)

    # 3. Gráfico de división demográfica
    grafico_edades = calcular_grafico_edades(comuna_filtro, db, filtros=filtros)

    # 4. Gráfico del estado de los contactos (por comuna o por circuito)
    grafico_estado_contacto = calcular_grafico_estado_contacto_por_comuna(db, comuna_filtro, filtros)

    # 5. Gráfico referencia política
    grafico_referencia_politica = calcular_grafico_referencia_politica(comuna_filtro, db, filtros=filtros)

    # 6. Gráfico ranking afines
    grafico_ranking_afines = calcular_ranking_afines(db, comuna_filtro, filtros)

    # Lista de organizaciones disponibles para poblar el filtro de gráficos
    organizaciones_disponibles = [
        "La Cámpora",
        "NEP",
        "PxC",
        "MOV. EVITA",
        "UC",
        "El Hormiguero",
        "PM",
        "Aliados",
        "Kirchnerismo no Organizado",
    ]

    resultado = {
        "grafico_ranking_comuna": grafico_ranking_comuna,
        "grafico_cantidad_afiliados": grafico_cantidad_afiliados,
        "grafico_edades": grafico_edades,
        "grafico_estado_contacto": grafico_estado_contacto,
        "grafico_referencia_politica": grafico_referencia_politica,
        "grafico_ranking_afines": grafico_ranking_afines,
        "organizaciones_disponibles": organizaciones_disponibles,
    }
    guardar_en_cache(cache_key, resultado)
    return resultado


@app.get("/basicas_circuitos")
def basicas_circuitos_get(db: Session = Depends(get_db), usuario: dict = Depends(acceso_admin_y_comuna)):
    permiso_comuna = int(usuario.get('permiso_comuna'))
    es_basica = bool(usuario.get('es_basica'))

    query_basicas = db.query(models.Basica)
    if permiso_comuna != 0 and not es_basica:
        query_basicas = query_basicas.filter(models.Basica.comuna == permiso_comuna)

    basicas_db = query_basicas.order_by(models.Basica.comuna, models.Basica.nombre).all()

    # Circuitos válidos existentes por comuna en el padrón
    q_circs_comuna = db.query(models.Afiliado.comuna, models.Afiliado.circuito).filter(
        models.Afiliado.comuna.isnot(None),
        models.Afiliado.circuito.isnot(None),
    )
    if permiso_comuna != 0 and not es_basica:
        q_circs_comuna = q_circs_comuna.filter(models.Afiliado.comuna == permiso_comuna)
    circuitos_por_comuna = {}
    for com_val, circ_val in q_circs_comuna.distinct().all():
        circuitos_por_comuna.setdefault(int(com_val), []).append(int(circ_val))
    for com_val in circuitos_por_comuna:
        circuitos_por_comuna[com_val].sort()

    resultado = []
    for basica in basicas_db:
        user = obtener_usuario_de_basica(basica, db)
        if not user or not user.es_basica:
            continue
        circuitos = obtener_circuitos_basica(user)
        resultado.append({
            "basica_id": basica.id,
            "nombre": basica.nombre.strip(),
            "barrio": basica.barrio,
            "comuna": basica.comuna,
            "usuario_id": user.id,
            "circuitos": circuitos,
            "circuitos_disponibles": circuitos_por_comuna.get(int(basica.comuna), []),
        })
    return resultado


@app.post("/basicas_circuitos")
def asignar_circuitos(data: AsignacionCircuitos, db: Session = Depends(get_db), usuario: dict = Depends(acceso_admin_y_comuna)):
    permiso_comuna = int(usuario.get("permiso_comuna", -1))

    user_basica = db.query(models.User).filter(
        models.User.id == data.usuario_id,
        models.User.es_basica == True
    ).first()
    if not user_basica:
        raise HTTPException(status_code=404, detail="Usuario de básica no encontrado.")

    if permiso_comuna != 0 and int(user_basica.permiso_comuna) != permiso_comuna:
        raise HTTPException(status_code=403, detail="No tenés permiso para modificar circuitos de otra comuna.")

    circuitos_limpios = []
    vistos = set()
    for c in data.circuitos:
        c_str = str(c).strip()
        if not c_str:
            continue
        if not c_str.isdigit():
            raise HTTPException(status_code=400, detail=f"Circuito inválido: {c!r}")
        c_int = int(c_str)
        if c_int not in vistos:
            vistos.add(c_int)
            circuitos_limpios.append(c_int)

    if circuitos_limpios:
        circuitos_validos = {
            int(r[0]) for r in db.query(distinct(models.Afiliado.circuito)).filter(
                models.Afiliado.comuna == int(user_basica.permiso_comuna),
                models.Afiliado.circuito.isnot(None),
            ).all()
        }
        invalidos = [c for c in circuitos_limpios if c not in circuitos_validos]
        if invalidos:
            raise HTTPException(
                status_code=400,
                detail=f"Los siguientes circuitos no pertenecen a la Comuna {user_basica.permiso_comuna}: {', '.join(map(str, invalidos))}"
            )

    # 1. Borrar asignaciones anteriores
    db.query(models.CircuitoPermitido).filter(
        models.CircuitoPermitido.usuario_id == data.usuario_id
    ).delete()
    
    # 2. Insertar las nuevas
    nuevos_circuitos = [
        models.CircuitoPermitido(usuario_id=data.usuario_id, circuito=c) 
        for c in sorted(circuitos_limpios)
    ]
    
    if nuevos_circuitos:
        db.add_all(nuevos_circuitos)
        
    db.commit()
    invalidar_cache_estadisticas()
    return {"status": "ok", "message": "Circuitos actualizados"}

@app.get("/basicas")
def basicas_list_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    if not usuario:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No autorizado")

    basicas_db = db.query(models.Basica).order_by(models.Basica.nombre.asc(), models.Basica.comuna.asc()).all()
    return [
        {
            "id": b.id,
            "nombre": b.nombre,
            "comuna": b.comuna,
            "barrio": b.barrio,
        }
        for b in basicas_db
    ]


@app.get("/consulta")
def consulta_get(dni: str, db: Session = Depends(get_db)):
    dni_limpio = "".join(ch for ch in str(dni).strip() if ch.isdigit()).lstrip("0")
    if not dni_limpio:
        raise HTTPException(status_code=400, detail="DNI inválido.")

    resultado = db.query(models.Militante, models.Afiliado, models.Basica)\
        .join(models.Afiliado, models.Militante.afiliado_id == models.Afiliado.id)\
        .join(models.Basica, models.Militante.basica_id == models.Basica.id)\
        .filter(models.Afiliado.dni == dni_limpio)\
        .order_by(models.Afiliado.activo.desc())\
        .first()

    # Si no hay resultado en el JOIN, puede que sea afiliado pero no militante
    if not resultado:
        
        afiliado_solo = db.query(models.Afiliado)\
            .filter(models.Afiliado.dni == dni_limpio)\
            .order_by(models.Afiliado.activo.desc())\
            .first()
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
    dni_limpio = "".join(ch for ch in str(request.dni).strip() if ch.isdigit()).lstrip("0")
    if not dni_limpio:
        raise HTTPException(status_code=400, detail="DNI inválido.")

    # 1. Buscar afiliado (priorizando activo, igual que GET /consulta)
    afiliado = (
        db.query(models.Afiliado)
        .filter(models.Afiliado.dni == dni_limpio)
        .order_by(models.Afiliado.activo.desc())
        .first()
    )
    if not afiliado:
        raise HTTPException(status_code=404, detail="Afiliado no encontrado en el padrón.")

    # 2. Buscar la básica por ID si vino seleccionada del buscador, o por nombre y comuna
    basica = None
    if request.basica_id is not None:
        basica = db.query(models.Basica).filter(models.Basica.id == request.basica_id).first()
    if not basica:
        nombre_buscado = request.basica_nombre.strip()
        basica = db.query(models.Basica).filter(
            func.trim(models.Basica.nombre) == nombre_buscado,
            models.Basica.comuna == request.basica_comuna
        ).first()
    if not basica:
        nombre_buscado = request.basica_nombre.strip()
        basica = db.query(models.Basica).filter(
            func.lower(func.trim(models.Basica.nombre)) == nombre_buscado.lower(),
            models.Basica.comuna == request.basica_comuna
        ).first()

    if not basica:
        raise HTTPException(status_code=404, detail=f"No se encontró la básica '{request.basica_nombre}' en la Comuna {request.basica_comuna}.")

    # 3. Actualizar datos de contacto del Afiliado
    if request.telefono is not None:
        afiliado.telefono = request.telefono
    if request.telefono_alt is not None:
        afiliado.telefono_alternativo = request.telefono_alt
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
        invalidar_cache_estadisticas()
        return {
            "ok": True,
            "mensaje": mensaje,
            "basica": {
                "id": basica.id,
                "nombre": basica.nombre,
                "comuna": basica.comuna,
            },
            "afiliado": {
                "id": afiliado.id,
                "dni": afiliado.dni,
                "telefono": afiliado.telefono,
                "telefono_alternativo": afiliado.telefono_alternativo,
                "mail": afiliado.mail,
            },
        }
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
            lista_circuitos = obtener_circuitos_basica(usuario_db)
            if len(lista_circuitos) > 0:
                cons_db = cons_db.filter(models.Afiliado.circuito.in_(lista_circuitos))

    afiliados_db = cons_db.order_by(models.Afiliado.id.asc()).all()

    # Columnas obligatorias (siempre presentes, excepto ID que ahora es opcional)
    mandatory_cols = ["dni", "apellido", "nombre", "comuna", "barrio", "domicilio", "piso_dpto"]
    
    all_possible_cols = [
        "id", "dni", "apellido", "nombre", "genero", "fecha_nacimiento",
        "fecha_afiliacion", "profesion", "comuna", "barrio", "circuito",
        "domicilio", "piso_dpto", "cp", "telefono", "telefono_alternativo",
        "mail", "organizacion", "referencia_gremial", "grupo", "alianza",
        "tipo_documento", "novedad", "activo"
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
        "organizacion": "Organización",
        "referencia_gremial": "Referencia Gremial",
        "grupo": "Grupo",
        "alianza": "Alianza",
        "tipo_documento": "Tipo Documento",
        "novedad": "Novedad",
        "activo": "Estado Padrón"
    }

    seg_fields = [
        ("fecha", "Fecha Contacto"),
        ("ultimo_contacto", "Fecha Contacto Previo"),
        ("quien_cargo", "Operador / Quién Cargó"),
        ("resultado_contacto", "Resultado Contacto"),
        ("estado_carnet", "Estado Carnet"),
        ("organizacion", "Organización (Contacto)"),
        ("vinculo", "Vínculo"),
        ("referencia_gremial", "Ref. Gremial (Contacto)"),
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
        segs_ord = sorted(a.seguimientos, key=lambda s: (s.id or 0), reverse=True) if a.seguimientos else []
        org_seg = next((s.organizacion.strip() for s in segs_ord if s.organizacion and s.organizacion.strip()), None)
        gremio_seg = next((s.referencia_gremial.strip() for s in segs_ord if s.referencia_gremial and s.referencia_gremial.strip()), None)

        row = {}
        for c in active_cols:
            if c == "organizacion":
                val = org_seg if org_seg else (a.organizacion or "")
            elif c == "referencia_gremial":
                val = gremio_seg if gremio_seg else (a.referencia_gremial or "")
            elif c == "alianza":
                org_ef = org_seg if org_seg else a.organizacion
                gremio_ef = gremio_seg if gremio_seg else a.referencia_gremial
                val = models.calcular_alianza(org_ef, gremio_ef) or getattr(a, "alianza", "") or ""
            elif c == "activo":
                val = "Activo" if getattr(a, "activo", True) else "Inactivo"
            else:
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


@app.middleware("http")
async def no_cache_static_assets(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/js/") or path.startswith("/css/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    elif path in (
        "/afiliados",
        "/me",
        "/kpis",
        "/estadisticas_basica",
        "/estadisticas_comuna",
        "/estadisticas_admin",
        "/basicas_circuitos",
        "/consulta",
    ):
        response.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Vary"] = "Cookie"
    return response

app.mount("/css", StaticFiles(directory="static/css"), name="css")
app.mount("/js", StaticFiles(directory="static/js"), name="js")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )