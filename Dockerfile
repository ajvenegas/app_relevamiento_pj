# Usamos una versión ligera y oficial de Python
FROM python:3.11-slim

# Evita que Python escriba archivos .pyc en disco y fuerza logs en tiempo real
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Establecemos el directorio de trabajo dentro del contenedor
WORKDIR /app

# Creamos un grupo y un usuario del sistema sin privilegios de root (UID/GID 1000)
RUN groupadd --system --gid 1000 appgroup && \
    useradd --system --uid 1000 --gid appgroup --no-create-home --shell /usr/sbin/nologin appuser

# Copiamos primero los requerimientos para aprovechar la caché de Docker
COPY requirements.txt .

# Instalamos las dependencias como root y limpiamos la caché de pip
RUN pip install --no-cache-dir -r requirements.txt

# Copiamos el código de la aplicación asignando la propiedad al usuario sin privilegios
COPY --chown=appuser:appgroup . .

# Creamos el directorio de datos y aseguramos permisos para el usuario sin privilegios
RUN mkdir -p /app/data && chown -R appuser:appgroup /app

# Cambiamos al usuario sin privilegios antes de iniciar el contenedor
USER appuser

# Puerto por defecto para Cloud Run (Cloud Run inyecta PORT automáticamente)
ENV PORT=8080
EXPOSE 8080

# Usamos exec para que uvicorn sea PID 1 y reciba SIGTERM limpiamente en Cloud Run
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
