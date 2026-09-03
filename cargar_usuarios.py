import json
from passlib.context import CryptContext
from database import SessionLocal, engine
import models

models.Base.metadata.create_all(bind=engine)

db = SessionLocal()

# Llevamos la cuenta para saber cuántos cargamos
agregados = 0
omitidos = 0

try:
    # Abrimos el archivo de texto en modo lectura
    with open("scripts/credentials.txt", 'r', encoding='utf-8') as archivo:
        for linea in archivo:
            # Ignoramos líneas vacías
            linea = linea.strip()
            if not linea:
                continue
            
            # Convertimos el string de la línea en un diccionario de Python
            datos = json.loads(linea)
            
            # Extraemos los datos (ajustá "usuario" y "clave" según cómo se llamen en tu JSON)
            username = datos.get("usuario")
            contraseña = datos.get("contrasenia")
            password_hasheada = datos.get("contrasenia_hasheada")
            permiso_comuna = datos.get("permiso_comuna")
            es_basica = datos.get("es_basica")

            # Verificamos si el usuario ya existe en SQL para no duplicarlo
            usuario_existente = db.query(models.User).filter(models.User.usuario == username).first()
            if usuario_existente:
                omitidos += 1
                continue

            # Creamos el objeto del modelo User
            nuevo_usuario = models.User(
                usuario=username,
                contraseña_hasheada=password_hasheada,
                permiso_comuna=permiso_comuna,
                es_basica=es_basica
            )

            print(f"DATABASE: Se agrego {username} con password {contraseña} exitosamente.")

            # Lo agregamos a la sesión
            db.add(nuevo_usuario)
            agregados += 1

    # Hacemos el COMMIT final para guardar todos los cambios juntos en la base de datos
    db.commit()
    
except FileNotFoundError:
    print(f"❌ Error: No se encontró el archivo scripts/credentials.txt.")
except json.JSONDecodeError as e:
    print(f"❌ Error: Hay una línea que no es un JSON válido. Detalle: {e}")
except Exception as e:
    print(f"❌ Ocurrió un error inesperado: {e}")
    # Si algo falla fuerte, deshacemos los cambios para no dejar la base de datos a medias
    db.rollback() 
finally:
    # Siempre cerramos la sesión al terminar
    db.close()

