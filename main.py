import jwt
from config import settings
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime, timedelta, timezone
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

class SeguimientoResponse(BaseModel):
    id: int
    afiliado_id: int
    fecha: str
    operador: str
    tipo_contacto: str
    
    # Estos campos pueden actualizarse en el seguimiento
    organizacion_observada: Optional[str] = None
    quiere_carnet_actualizado: Optional[str] = None
    telefono_actualizado = Optional[str] = None
    observaciones = Optional[str] = None

class AfiliadoResponse(BaseModel):
    id: int
    dni: str
    tipo_documento: str
    apellido: str
    nombre: str
    genero: str
    fecha_nacimiento: str
    fecha_afiliacion: Optional[str] = None
    profesion: Optional[str] = None
    barrio: str
    circuito: int
    comuna: str
    domicilio: Optional[str] = None
    piso_dpto: Optional[str] = None
    telefono: Optional[str] = None
    telalt: Optional[str] = None
    mail: Optional[str] = None
    novedad: Optional[str] = None
    seguimientos: List[SeguimientoResponse] = []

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
async def logn_get():
    return FileResponse("static/login.html")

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

    token = crear_token_de_acceso(data={"sub": credenciales.user, "rol": "coordinador"})
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        max_age=3600,
        samesite="lax"
    )

    return {"message": "Login exitoso."}

@app.get("/afiliados", response_model=List[AfiliadoResponse])
async def afiliados_get(db: Session = Depends(get_db), usuario: dict = Depends(obtener_usuario)):
    permiso_usuario = usuario.get("permiso")
    cons_db = db.query(models.Afiliado).options(joinedload(models.Afiliado.seguimientos))
    if permiso_usuario == 0:
        afiliados_db = cons_db.all()
    else:
        afiliados_db = cons_db.filter(models.Afiliado.comuna == str(permiso_usuario))
    return afiliados_db

app.mount("/css", StaticFiles(directory="static/css"), name="css")
app.mount("/js", StaticFiles(directory="static/js"), name="js")