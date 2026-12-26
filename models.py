import unicodedata
from sqlalchemy import Column, Integer, Boolean, String, Text, DateTime, ForeignKey, inspect, text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

# 1. Tabla de Usuarios
class User(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    usuario = Column(String, unique=True, index=True, nullable=False)
    contraseña_hasheada = Column(String, nullable=False)
    permiso_comuna = Column(Integer, nullable=False)
    es_basica = Column (Boolean, nullable=False)
    
    permiso_circuitos = relationship("CircuitoPermitido", back_populates="usuario")


# 2. Tabla de Permisos de las Básicas
class CircuitoPermitido(Base):
    __tablename__ = "circuitos_permitidos"
    
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"))
    circuito = Column(Integer)  # Se guarda como texto, ej: "15"

    usuario = relationship("User", back_populates="permiso_circuitos")

# 3. Tabla de Padrón (Afiliados)
class Afiliado(Base):
    __tablename__ = "afiliados"

    id = Column(Integer, primary_key=True, index=True)
    dni = Column(String, index=True, nullable=False)
    tipo_documento = Column(String, nullable=False)
    apellido = Column(String, nullable=False)
    nombre = Column(String, nullable=False)
    genero = Column(String, nullable=True)
    fecha_nacimiento = Column(String, nullable=True)
    fecha_afiliacion = Column(String, nullable=True)
    profesion = Column(String, nullable=True)
    novedad = Column(String, nullable=True)
    activo = Column(Boolean, default=True, nullable=False, index=True)
    
    # Datos de locación
    comuna = Column(Integer, index=True, nullable=True)
    barrio = Column(String, index=True, nullable=True)
    circuito = Column(Integer, index=True, nullable=True)
    domicilio = Column(String, nullable=True)
    piso_dpto = Column(String, nullable=True)
    cp = Column(String, nullable=True)
    
    # Datos de contacto
    telefono = Column(String, nullable=True)
    telefono_alternativo = Column(String, nullable=True)
    mail = Column(String, nullable=True)

    # Datos de afiliación política y sindical (provenientes de padrón y actualizables desde seguimientos)
    organizacion = Column(String, index=True, nullable=True)
    referencia_gremial = Column(String, index=True, nullable=True)
    grupo = Column(String, nullable=True)
    alianza = Column(String, index=True, nullable=True)
    
    # Relación: Un afiliado tiene muchos seguimientos
    seguimientos = relationship("Seguimiento", back_populates="afiliado", cascade="all, delete-orphan")
    militantes = relationship("Militante", back_populates="afiliado", cascade="all, delete-orphan")

# 4. Tabla de Seguimientos (Historial de contactos)
class Seguimiento(Base):
    __tablename__ = "seguimientos"

    id = Column(Integer, primary_key=True, index=True)
    
    # Clave foránea que conecta con el afiliado
    afiliado_id = Column(Integer, ForeignKey("afiliados.id"), index=True, nullable=False)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), index=True, nullable=False)

    # Datos temporales
    fecha = Column(DateTime, default=datetime.utcnow)   # Fecha de carga
    ultimo_contacto = Column(String, nullable=True) # Fecha del último contacto

    # Datos obligatorios
    quien_cargo = Column(String, nullable=False) # Quién cargó el dato
    resultado_contacto = Column(String, nullable=False)  # Categoria abierta para que carguen una descripción del contacto

    # Datos no obligatorios en la base de datos (luego Pydantic obliga a cargar estos datos)
    estado_carnet = Column(String, nullable=True)
    organizacion = Column(String, nullable=True)
    vinculo = Column(String, nullable=True)
    referencia_gremial = Column(String, nullable=True)
    quien_atendio = Column(String, nullable=True)
    certificador_afiliacion = Column(String, nullable=True)
    requiere_seguimiento = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    telefono_alt = Column(String, nullable=True)
    mail = Column(String, nullable=True)

    # Última sección para cargar un comentario
    observaciones = Column(Text, nullable=True)    

    # Relación inversa
    afiliado = relationship("Afiliado", back_populates="seguimientos")

class Basica(Base):
    __tablename__ = "basicas"

    id = Column(Integer, primary_key=True, index=True)

    nombre = Column(String, nullable=False)
    comuna = Column(Integer, nullable=False)
    direccion = Column(String, nullable=False)
    barrio = Column(String, nullable=False)
    nombre_de_usuario = Column(String, unique=True, nullable=False)

    militantes = relationship("Militante", back_populates="basica", cascade="all, delete-orphan")

class Militante(Base):
    __tablename__ = "militantes"

    id = Column(Integer, primary_key=True, index=True)

    afiliado_id = Column(Integer, ForeignKey("afiliados.id"), index=True, nullable=False)
    basica_id = Column(Integer, ForeignKey("basicas.id"), index=True, nullable=False)

    afiliado = relationship("Afiliado", back_populates="militantes")
    basica = relationship("Basica", back_populates="militantes")


ALIANZA_POR_ORGANIZACION_O_GREMIO = {
    # LC+Aliados
    "UYO": "LC+Aliados",
    "PM": "LC+Aliados",
    "EL HORMIGUERO": "LC+Aliados",
    "HORMIGUERO": "LC+Aliados",
    "LA CAMPORA": "LC+Aliados",
    "CAMPORA": "LC+Aliados",
    "LC": "LC+Aliados",
    "ATE": "LC+Aliados",
    "TAXISTAS": "LC+Aliados",
    "AFIP": "LC+Aliados",
    "UTE": "LC+Aliados",
    "SITRAJU": "LC+Aliados",
    "VIALIDAD": "LC+Aliados",
    "SANIDAD": "LC+Aliados",
    "BANCARIA": "LC+Aliados",
    "UNION FERROVIARIA": "LC+Aliados",
    "SECASFPI": "LC+Aliados",
    "PASTELEROS": "LC+Aliados",
    "APSEE": "LC+Aliados",
    # NEP+Aliados
    "NEP": "NEP+Aliados",
    "KELLY": "NEP+Aliados",
    "UPCN": "NEP+Aliados",
    # PxC
    "PXC": "PxC",
    "SUTERH": "PxC",
    # MDF
    "MDF": "MDF",
    "LPO": "MDF",
    "KM0": "MDF",
    "KM 0": "MDF",
}


def _normalizar_clave_alianza(valor) -> str:
    if not valor:
        return ""
    s = str(valor).strip()
    if not s:
        return ""
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return " ".join(s.upper().split())


def calcular_alianza(organizacion=None, referencia_gremial=None):
    """
    Calcula la alianza a la que pertenece un afiliado en base a su organización
    o referencia gremial.
    Valores posibles: 'LC+Aliados', 'NEP+Aliados', 'PxC', 'MDF' o None.
    """
    for valor in (organizacion, referencia_gremial):
        clave = _normalizar_clave_alianza(valor)
        if clave in ALIANZA_POR_ORGANIZACION_O_GREMIO:
            return ALIANZA_POR_ORGANIZACION_O_GREMIO[clave]
    return None


def asegurar_columnas_afiliados(engine):
    """
    Asegura que la tabla 'afiliados' tenga las columnas organizacion,
    referencia_gremial, grupo, alianza y activo, además de los índices necesarios en la base de datos.
    Solo abre una transacción de escritura si falta alguna columna o índice (evita escrituras
    innecesarias en arranques en frío sobre Cloud Storage FUSE).
    """
    inspector = inspect(engine)
    tablas_existentes = set(inspector.get_table_names())
    if "afiliados" not in tablas_existentes:
        return

    columnas_existentes = {col["name"] for col in inspector.get_columns("afiliados")}
    nuevas_columnas = [
        ("organizacion", "VARCHAR(255)"),
        ("referencia_gremial", "VARCHAR(255)"),
        ("grupo", "VARCHAR(255)"),
        ("alianza", "VARCHAR(255)"),
        ("activo", "BOOLEAN DEFAULT 1 NOT NULL"),
    ]
    columnas_faltantes = [
        (nombre_col, tipo_sql)
        for nombre_col, tipo_sql in nuevas_columnas
        if nombre_col not in columnas_existentes
    ]

    indices_existentes = set()
    for tabla in ("afiliados", "seguimientos", "militantes"):
        if tabla in tablas_existentes:
            indices_existentes.update(idx["name"] for idx in inspector.get_indexes(tabla))

    indices_definidos = [
        ("ix_afiliados_comuna", "CREATE INDEX IF NOT EXISTS ix_afiliados_comuna ON afiliados (comuna)"),
        ("ix_afiliados_activo", "CREATE INDEX IF NOT EXISTS ix_afiliados_activo ON afiliados (activo)"),
        ("ix_afiliados_activo_comuna_circuito", "CREATE INDEX IF NOT EXISTS ix_afiliados_activo_comuna_circuito ON afiliados (activo, comuna, circuito)"),
        ("ix_afiliados_activo_org", "CREATE INDEX IF NOT EXISTS ix_afiliados_activo_org ON afiliados (activo, organizacion)"),
        ("ix_afiliados_alianza", "CREATE INDEX IF NOT EXISTS ix_afiliados_alianza ON afiliados (alianza)"),
        ("ix_afiliados_activo_alianza", "CREATE INDEX IF NOT EXISTS ix_afiliados_activo_alianza ON afiliados (activo, alianza)"),
        ("ix_seguimientos_afiliado_id", "CREATE INDEX IF NOT EXISTS ix_seguimientos_afiliado_id ON seguimientos (afiliado_id)"),
        ("ix_seguimientos_usuario_id", "CREATE INDEX IF NOT EXISTS ix_seguimientos_usuario_id ON seguimientos (usuario_id)"),
        ("ix_seguimientos_afiliado_resultado", "CREATE INDEX IF NOT EXISTS ix_seguimientos_afiliado_resultado ON seguimientos (afiliado_id, resultado_contacto)"),
        ("ix_militantes_afiliado_id", "CREATE INDEX IF NOT EXISTS ix_militantes_afiliado_id ON militantes (afiliado_id)"),
        ("ix_militantes_basica_id", "CREATE INDEX IF NOT EXISTS ix_militantes_basica_id ON militantes (basica_id)"),
    ]
    indices_faltantes = [
        sql_idx
        for nombre_idx, sql_idx in indices_definidos
        if nombre_idx not in indices_existentes
    ]

    if not columnas_faltantes and not indices_faltantes:
        return

    with engine.begin() as conn:
        for nombre_col, tipo_sql in columnas_faltantes:
            conn.execute(text(f"ALTER TABLE afiliados ADD COLUMN {nombre_col} {tipo_sql}"))
        for sql_idx in indices_faltantes:
            conn.execute(text(sql_idx))