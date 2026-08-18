from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

# 1. Tabla de Usuarios
class User(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    permits = Column(Integer, default=1)

# 2. Tabla de Padrón (Afiliados)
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
    comuna = Column(String, nullable=True)  # TODO: comuna como string? no me conviene como número? adaptar la base de datos para que sea un número
    barrio = Column(String, index=True, nullable=True)
    circuito = Column(String, index=True, nullable=True)
    comuna = Column(String, nullable=False)
    domicilio = Column(String, nullable=True)
    piso_dpto = Column(String, nullable=True)
    cp = Column(String, nullable=True)
    
    # Datos de contacto
    telefono = Column(String, nullable=True)
    telefono_alternativo = Column(String, nullable=True)
    mail = Column(String, nullable=True)
    
    # Datos políticos
    organizacion = Column(String, nullable=True)
    quiere_carnet = Column(String, nullable=True)
    
    # Relación: Un afiliado tiene muchos seguimientos
    seguimientos = relationship("Seguimiento", back_populates="afiliado", cascade="all, delete-orphan")

# 3. Tabla de Seguimientos (Historial de contactos)
class Seguimiento(Base):
    __tablename__ = "seguimientos"

    id = Column(Integer, primary_key=True, index=True)
    
    # Clave foránea que conecta con el afiliado
    afiliado_id = Column(Integer, ForeignKey("afiliados.id"), nullable=False)
    
    # Datos del registro
    fecha = Column(DateTime, default=datetime.utcnow)
    operador = Column(String, nullable=False) # Quién cargó el dato
    tipo_contacto = Column(String, nullable=False)
    
    # Estos campos pueden actualizarse en el seguimiento
    ultimo_contacto = Column(String, nullable=True)
    organizacion_observada = Column(String, nullable=True)
    quiere_carnet_actualizado = Column(String, nullable=True)
    telefono_actualizado = Column(String, nullable=True)
    observaciones = Column(Text, nullable=True)

    # Relación inversa
    afiliado = relationship("Afiliado", back_populates="seguimientos")