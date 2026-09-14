import jwt
from config import settings
from typing import Optional, List
from pydantic import BaseModel
from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI, APIRouter, Request, Depends, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response, RedirectResponse, FileResponse 
from passlib.context import CryptContext
from sqlalchemy import func, case, distinct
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


app = FastAPI()

# -- HELPERS --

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

def calcular_grafico_circuitos(permiso_comuna: int, db: Session):
    stats_circuitos = db.query(
        models.Afiliado.circuito,
        func.count(models.Afiliado.id).label("total_circuito"),
        func.count(models.Seguimiento.id).label("contactados")
    ).outerjoin(models.Seguimiento)\
        .filter(models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True)\
        .group_by(models.Afiliado.circuito)\
        .all()

    # Formateamos los datos para que Chart.js los entienda fácil
    return {
        "etiquetas": [str(c[0]) for c in stats_circuitos], # Ej: ["15", "16", "17"]
        "contactados": [c[2] for c in stats_circuitos],
        "no_contactados": [c[1] - c[2] for c in stats_circuitos]
    }

def calcular_grafico_edades(permiso_comuna: int, db: Session):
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
    stats_edades = db.query(
        rango_etario,
        models.Afiliado.genero,
        func.count(models.Afiliado.id)
    ).filter(models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True)\
    .group_by(rango_etario, models.Afiliado.genero).all()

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

def calcular_grafico_estado_contacto(permiso_comuna: int, db: Session):
    stats_estado = db.query(
        # Bucket 1: Contactados (Agrupamos los 3 casos positivos)
        func.count(func.distinct(case((
            models.Seguimiento.tipo_contacto.in_([
                'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)', 
                'PUDIMOS CONTACTAR (MALA RECEPCIÓN)', 
                'ENTREGAMOS CARNET'
            ]), models.Afiliado.id
        )))),
        # Bucket 2: No respondió
        func.count(func.distinct(case((
            models.Seguimiento.tipo_contacto == 'NO RESPONDIÓ PERO DEJAMOS LA CARTA', models.Afiliado.id
        )))),
        # Bucket 3: No vive más ahí
        func.count(func.distinct(case((
            models.Seguimiento.tipo_contacto == 'NO VIVE MÁS ACÁ', models.Afiliado.id
        ))))
        ).join(
            models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
        ).filter(
            models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True
        ).first() # Usamos first() porque devuelve una sola fila con los 3 totales

    return {
        "etiquetas": ["Contactado", "No respondió", "No vive más ahí"],
        "valores": [stats_estado[0], stats_estado[1], stats_estado[2]]
    }

def calcular_grafico_recepcion_contacto(permiso_comuna: int, db: Session):
    # 2. TRADUCCIÓN PARA EL GRÁFICO DE RECEPCIÓN (Torta)
    stats_recepcion = db.query(
        # Bucket Buena
        func.count(func.distinct(case((
            models.Seguimiento.tipo_contacto.in_([
                'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)', 
                'ENTREGAMOS CARNET'
            ]), models.Afiliado.id
        )))),
        # Bucket Mala
        func.count(func.distinct(case((
            models.Seguimiento.tipo_contacto == 'PUDIMOS CONTACTAR (MALA RECEPCIÓN)', models.Afiliado.id
        ))))
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    ).filter(
        models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True
    ).first()

    return {
        "etiquetas": ["Buena", "Mala"],
        "valores": [stats_recepcion[0], stats_recepcion[1]]
    }

def calcular_tabla_cruzada(permiso_comuna: int, db: Session):
    # 1. Hacemos una consulta rápida trayendo los datos crudos agrupados
    resultados_cruzados = db.query(
        models.Afiliado.fecha_nacimiento,
        models.Afiliado.genero,
        models.Seguimiento.tipo_contacto,
        func.count(func.distinct(models.Afiliado.id))
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    ).filter(
        models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True,
        models.Seguimiento.tipo_contacto.in_([
            'NO RESPONDIÓ PERO DEJAMOS LA CARTA',    # Para la columna "No respondió"
            'PUDIMOS CONTACTAR (BUENA RECEPCIÓN)',   # Para la columna "Recepción buena"
            'ENTREGAMOS CARNET'                      # Para la columna "Recepción buena"
        ])
    ).group_by(
        models.Afiliado.fecha_nacimiento,
        models.Afiliado.genero,
        models.Seguimiento.tipo_contacto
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
        if estado == 'NO RESPONDIÓ PERO DEJAMOS LA CARTA':
            letra_estado = 'nr'
        else:
            letra_estado = 'rb'

        # Sumamos al casillero correspondiente
        llave_diccionario = f"{letra_estado}_{letra_gen}"
        baldes_tabla[rango][llave_diccionario] += cantidad

    # 6. Lo convertimos en la lista exacta que necesita JavaScript
    return [{"rango": k, **v} for k, v in baldes_tabla.items()]

def calcular_grafico_referencia_politica(permiso_comuna:int, db: Session):
    # 1. Traemos los datos crudos (ID, circuito, org, fecha)
    registros_org = db.query(
        models.Afiliado.id,
        models.Afiliado.circuito,
        models.Seguimiento.organizacion,
        models.Seguimiento.ultimo_contacto
    ).join(
        models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id
    ).filter(
        models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True,
        models.Seguimiento.organizacion.isnot(None),
        models.Seguimiento.organizacion != ""
    ).all()

    # 2. Desduplicamos: nos quedamos solo con el registro más reciente por Afiliado
    dict_afiliados = {}
    for afi_id, circuito, org, fecha_contacto in registros_org:
        # Intentamos parsear la fecha (por si es string DD/MM/YYYY o datetime)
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
        if afi_id not in dict_afiliados or fecha_obj > dict_afiliados[afi_id]['fecha']:
            dict_afiliados[afi_id] = {'circuito': circuito, 'org': org, 'fecha': fecha_obj}

    # 3. Sumamos los totales finales por circuito
    orgs_permitidas = ["La Cámpora - Adherente", "La Cámpora", "Kirchnerismo no Organizado", "NEP", "Otros", "PxC", "Aliados"]
    conteo_final = {}

    for afi_id, data in dict_afiliados.items():
        circ = str(data['circuito']) if data['circuito'] else "Sin"
        org_cruda = str(data['org']).strip()
        
        # Si la org no está en la lista principal, cae en "Otros"
        org = org_cruda if org_cruda in orgs_permitidas else "Otros"
        
        if circ not in conteo_final:
            conteo_final[circ] = {o: 0 for o in orgs_permitidas}
        
        conteo_final[circ][org] += 1

    # 4. Empaquetamos para el gráfico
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
            # Contamos afiliados únicos cuyo último contacto fue "Contactado"
            func.count(distinct(
                case(
                    (models.Seguimiento.ultimo_contacto == "Contactado", models.Afiliado.id)
                )
            )).label("contactado"),
            
            # Contamos afiliados únicos que "No respondió"
            func.count(distinct(
                case(
                    (models.Seguimiento.ultimo_contacto == "No respondió", models.Afiliado.id)
                )
            )).label("no_respondio"),
            
            # Contamos afiliados únicos que "No vive más ahí"
            func.count(distinct(
                case(
                    (models.Seguimiento.ultimo_contacto == "No vive más ahí", models.Afiliado.id)
                )
            )).label("no_vive_mas_ahi")
        )
        .join(models.Seguimiento, models.Afiliado.id == models.Seguimiento.afiliado_id)
        .filter(models.Afiliado.comuna.isnot(None))
        .group_by(models.Afiliado.comuna)
        .order_by(models.Afiliado.comuna)
        .all()
    )
    
    # Armamos la lista de diccionarios con el formato exacto que espera Chart.js
    data = []
    for r in resultados:
        data.append({
            "comuna": str(r.comuna),
            "contactado": r.contactado,
            "no_respondio": r.no_respondio,
            "no_vive_mas_ahi": r.no_vive_mas_ahi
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


# -- ENDPOINTS --

headers = {"Cache-control": "no-cache"}

@app.get("/")
async def index_get(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return RedirectResponse(url="/login")

    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        permiso_comuna = payload.get("permiso_comuna")
        es_basica = payload.get("es_basica")
        print(permiso_comuna)
        print(es_basica)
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

    token = crear_token_de_acceso(data={"sub": user_db.usuario, "rol": "coordinador", "permiso_comuna": user_db.permiso_comuna, "es_basica": user_db.es_basica})
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        max_age=3600,
        secure=False, # Cámbialo a True cuando pases a producción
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

    # Filtro para que vea solo los seguimientos que cargó    
    if usuario_db.es_basica:
        cons_db = cons_db.options(
            selectinload(models.Afiliado.seguimientos),
            with_loader_criteria(
                models.Seguimiento, 
                models.Seguimiento.usuario_id == usuario_db.id
            )
        )
    else:
        # Los administradores y encargados de comuna cargan TODOS los seguimientos
        cons_db = cons_db.options(selectinload(models.Afiliado.seguimientos))

    # 3. Filtros sobre qué AFILIADOS puede ver
    if usuario_db.permiso_comuna != 0:
        cons_db = cons_db.filter(models.Afiliado.comuna == str(usuario_db.permiso_comuna))
        
        if usuario_db.es_basica:
            lista_circuitos = [c.circuito for c in usuario_db.permiso_circuitos]
            if len(lista_circuitos) > 0:
                cons_db = cons_db.filter(models.Afiliado.circuito.in_(lista_circuitos))

    afiliados_db = cons_db.all()

    return afiliados_db

@app.get("/me")
async def me_get(usuario: dict = Depends(obtener_usuario)):
    print(usuario.get("sub"))
    print(usuario.get("permiso_comuna"))
    print(usuario.get("es_basica"))
    return {
        "usuario": usuario.get("sub"),
        "comuna": usuario.get("permiso_comuna"),
        "es_basica": usuario.get("es_basica")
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
    # 1. Aplicamos los permisos territoriales
    query_base = db.query(models.Afiliado)
    
    permiso_comuna = usuario.get("permiso_comuna", -1)
    query_base = query_base.filter(models.Afiliado.comuna == str(permiso_comuna) if permiso_comuna != 0 else True)
        
    # 2. KPI: Totales Generales
    total_afiliados = query_base.count()
    
    # Contamos cuántos tienen el campo 'ultimo_contacto' distinto de nulo/vacío
    total_contactados = query_base.join(models.Seguimiento, isouter=True)\
        .filter(models.Seguimiento.id != None).distinct().count()

    # Porcentaje de afiliación
    total_afiliacion_politica = query_base.join(models.Seguimiento, isouter=True)\
        .filter(models.Seguimiento.organizacion != None).count()

    return  {
            "total_afiliados": total_afiliados,
            "total_contactados": total_contactados,
            "porcentaje_afiliacion": round((total_afiliacion_politica / total_afiliados * 100), 1) if total_afiliados > 0 else 0,
            "porcentaje_contacto": round((total_contactados / total_afiliados * 100), 1) if total_afiliados > 0 else 0
            }


@app.get("/estadisticas_comuna")
async def estadisticas_comuna_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)): # TODO: agregar validación de que el usuario que llama a este endpoint tiene permisos
    permiso_comuna = usuario.get("permiso_comuna", -1)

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
async def estadisticas_admin_get(db: Session = Depends(get_db)):    # TODO: agregar validación de que el usuario que llama a este endpoint tiene permiso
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
def basicas_circuitos_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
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
def asignar_circuitos(data: AsignacionCircuitos, db: Session = Depends(get_db)):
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

app.mount("/css", StaticFiles(directory="static/css"), name="css")
app.mount("/js", StaticFiles(directory="static/js"), name="js")