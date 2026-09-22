from sqlalchemy import Column, Integer, Boolean, String, Text, DateTime, ForeignKey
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
    dni = Column(String, unique=True, index=True, nullable=False)
    tipo_documento = Column(String, nullable=False)
    apellido = Column(String, nullable=False)
    nombre = Column(String, nullable=False)
    genero = Column(String, nullable=True)
    fecha_nacimiento = Column(String, nullable=True)
    fecha_afiliacion = Column(String, nullable=True)
    profesion = Column(String, nullable=True)
    novedad = Column(String, nullable=True)
    
    # Datos de locación
    comuna = Column(Integer, nullable=True)
    barrio = Column(String, index=True, nullable=True)
    circuito = Column(Integer, index=True, nullable=True)
    domicilio = Column(String, nullable=True)
    piso_dpto = Column(String, nullable=True)
    cp = Column(String, nullable=True)
    
    # Datos de contacto
    telefono = Column(String, nullable=True)
    telefono_alternativo = Column(String, nullable=True)
    mail = Column(String, nullable=True)    
    
    # Relación: Un afiliado tiene muchos seguimientos
    seguimientos = relationship("Seguimiento", back_populates="afiliado", cascade="all, delete-orphan")
    militantes = relationship("Militante", back_populates="afiliado", cascade="all, delete-orphan")

# 4. Tabla de Seguimientos (Historial de contactos)
class Seguimiento(Base):
    __tablename__ = "seguimientos"

    id = Column(Integer, primary_key=True, index=True)
    
    # Clave foránea que conecta con el afiliado
    afiliado_id = Column(Integer, ForeignKey("afiliados.id"), nullable=False)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)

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

    afiliado_id = Column(Integer, ForeignKey("afiliados.id"), nullable=False)
    basica_id = Column(Integer, ForeignKey("basicas.id"), nullable=False)

    afiliado = relationship("Afiliado", back_populates="militantes")
    basica = relationship("Basica", back_populates="militantes")

    
    