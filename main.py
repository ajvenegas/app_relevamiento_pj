import jwt
from config import settings
from typing import Optional, List
from pydantic import BaseModel
from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI, Request, Depends, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response, RedirectResponse, FileResponse 
from passlib.context import CryptContext
from sqlalchemy.orm import Session, joinedload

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
    operador: str
    tipo: str
    organizacion: str
    carnet: str
    telefono: str
    observaciones: str

class SeguimientoResponse(BaseModel):
    id: int
    afiliado_id: Optional[int] = None
    fecha: Optional[date] = None
    operador: Optional[str] = None
    tipo_contacto: Optional[str] = None
    
    # Estos campos pueden actualizarse en el seguimiento
    ultimo_contacto: Optional[date] = None
    organizacion_observada: Optional[str] = None
    quiere_carnet_actualizado: Optional[str] = None
    telefono_actualizado: Optional[str] = None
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
    circuito: Optional[str] = None
    domicilio: Optional[str] = None
    piso_dpto: Optional[str] = None
    cp: Optional[str] = None

    telefono: Optional[str] = None
    telalt: Optional[str] = None
    mail: Optional[str] = None
    seguimientos: List[SeguimientoResponse] = []

    class Config:
        from_attributes = True

class GuardarSeguimientoRequest(BaseModel):
    action: Optional[str] = None  # Lo dejamos opcional para que no moleste
    dni: str
    seguimiento: SeguimientoInput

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

# -- ENDPOINTS --

@app.get("/")
async def index_get(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return RedirectResponse(url="/login")

    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return FileResponse("static/index.html")
    except jwt.ExpiredSignatureError:
        return RedirectResponse(url="/login")
    except jwt.InvalidTokenError:
        return RedirectResponse(url="/login")

@app.get("/login")
async def login_get(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return FileResponse("static/login.html")
    else:
        return RedirectResponse(url="/")

@app.post("/login")
async def login_post(credenciales: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user_db = db.query(models.User).filter(models.User.username == credenciales.user).first()
    if not user_db:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    if not pwd_context.verify(credenciales.password, user_db.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    token = crear_token_de_acceso(data={"sub": user_db.username, "rol": "coordinador", "permiso": user_db.permits})
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        max_age=3600,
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
    permiso_usuario = usuario.get("permiso")
    cons_db = db.query(models.Afiliado).options(joinedload(models.Afiliado.seguimientos))
    if permiso_usuario == 0:
        afiliados_db = cons_db.all()
    else:
        afiliados_db = cons_db.filter(models.Afiliado.comuna == str(permiso_usuario)).all()
    return afiliados_db

@app.get("/me")
async def me_get(usuario: dict = Depends(obtener_usuario)):
    return {
        "usuario": usuario.get("sub"),
        "comuna": usuario.get("permiso")
    }

@app.post("/seguimiento")
async def seguimiento_post(request: GuardarSeguimientoRequest, db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    afiliado_db = db.query(models.Afiliado).filter(models.Afiliado.dni == request.dni).first()
    if not afiliado_db:
        raise HTTPException(status_code=404, detail="Afiliado no encontrado en la base de datos.")

    ultimo_seg_db = db.query(models.Seguimiento)\
        .filter(models.Seguimiento.afiliado_id == afiliado_db.id)\
        .order_by(models.Seguimiento.id.desc())\
        .first()
        
    fecha_anterior = ultimo_seg_db.fecha if ultimo_seg_db else None

    try:
        fecha_obj = datetime.strptime(request.seguimiento.fecha, "%d/%m/%Y").date()
    except ValueError:
        # Por si el frontend llega a mandar una fecha mal formateada
        raise HTTPException(status_code=422, detail="El formato de fecha debe ser DD/MM/AAAA")

    nuevo_seguimiento = models.Seguimiento(
        afiliado_id = afiliado_db.id,
        fecha = fecha_obj,
        operador = request.seguimiento.operador,
        tipo_contacto = request.seguimiento.tipo,
        ultimo_contacto = fecha_anterior,
        organizacion_observada = request.seguimiento.organizacion,
        quiere_carnet_actualizado = request.seguimiento.carnet,
        telefono_actualizado = request.seguimiento.telefono,
        observaciones = request.seguimiento.observaciones
    )

    try:
        db.add(nuevo_seguimiento)
        db.commit()
        return {"ok": True, "mensaje": "Seguimiento guardado con exito."}
    except Exception as e:
        db.rollback()
        print(f"❌ Error al guardar seguimiento: {e}")
        raise HTTPException(status_code=500, detail="Error interno al guardar en la base de datos.")

app.mount("/css", StaticFiles(directory="static/css"), name="css")
app.mount("/js", StaticFiles(directory="static/js"), name="js")