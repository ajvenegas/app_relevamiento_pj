##Comando de terminal para correr los scripts:

- docker compose run --rn web python3 cargar_padron.py
- docker compose run --rn web python3 cargar_bascias.py
- docker compose run --rn web python3 cargar_usuarios.py

Para actualizar la app en el futuro: cuando hagas git push de nuevos cambios, solo corrés en Cloud Shell: 
    
cd app_relevamiento_pj && git pull && gcloud run deploy app-relevamiento --source . --region southamerica-east1
