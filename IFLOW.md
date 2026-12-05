# Nominatim de IFLOW

`compose.iflow.yml` despliega Nominatim 5.3.3 en Coolify desde este fork. Usa la red interna indicada por `GEO_DOCKER_NETWORK`, el alias `geo-nominatim-iflow:8080` y el volumen persistente `direcciones`. Coolify genera `SERVICE_PASSWORD_64_NOMINATIM` para la base interna. El despliegue no publica un puerto en el host.

La inicialización descarga el extracto de Argentina de Geofabrik y lo indexa. Antes de conectar un consumidor, verificar `GET /status?format=json` (estado 0) y una búsqueda directa e inversa desde la red interna.

Core consulta por separado el histórico privado de entregas efectivas de AppLog. El respaldo, la carga y el criterio de revisión se documentan en el [manual de geocodificación de IFLOW](https://github.com/mdiaz-iflow/geo-core/blob/main/docs/geocodificador-iflow.md).
