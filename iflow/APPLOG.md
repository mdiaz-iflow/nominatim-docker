# Índice privado de entregas efectivas

El archivo se genera con `export-applog-osm.psql` a partir del respaldo restaurado de IFLOW en PostgreSQL. Es un proceso de preparación del índice. El Nominatim que responde consultas utiliza su propia base y no necesita conexión a PostgreSQL de Core.

## Exportación

Conectar psql al PostgreSQL que contiene `core.applog_delivered_address`. Usar el rol autorizado para leer IFLOW y escribir el archivo en almacenamiento privado:

```sh
umask 077
psql -XqAt -v tenant_id="$IFLOW_TENANT_ID" \
  -f iflow/export-applog-osm.psql > applog-iflow.osm.partial &&
mv applog-iflow.osm.partial applog-iflow.osm
```

El exportador extrae calle y altura del primer tramo de la dirección, separado por coma o guion con espacios. Excluye las filas que no puede interpretar e ignora grupos con coordenadas contradictorias. Los IDs de nodo se generan de forma determinista en un rango alto privado y el exportador comprueba su unicidad dentro del archivo. Antes de importar, verificar también que esos IDs estén libres en el índice base o pertenezcan a la revisión anterior de IFLOW. Conservar el archivo exacto, su SHA-256, número de nodos, versión del exportador y snapshot de origen juntos. Los datos quedan fuera de Git.

## Carga y restauración

1. Usar un proyecto de Nominatim 5.3.3 aislado con el extracto de Argentina y su estilo vigentes. Probar primero una muestra de direcciones incluidas, ambiguas y externas al histórico.
2. Coordinar la carga con la replicación de OSM. Ejecutar desde el directorio del proyecto con el usuario de Nominatim y un solo proceso de indexación.

   ```sh
   nominatim add-data --file /ruta/privada/applog-iflow.osm
   nominatim refresh --postcodes
   nominatim index -j 1
   ```

3. Validar `/search` con puntos que solo existan en AppLog, revisar la precisión del resultado y comprobar `/reverse` y búsquedas OSM de control. Verificar que los puntos de AppLog sigan disponibles después de un ciclo de replicación.
4. Respaldar la base de Nominatim y el directorio del proyecto, además del archivo de importación. Para una reconstrucción desde OSM, reaplicar el archivo y repetir las comprobaciones antes de habilitar tráfico. El archivo permite regenerar el índice incluso ante pérdida del volumen.
5. En una actualización, comparar el manifiesto anterior con el nuevo. Una carga aditiva no elimina por sí sola nodos que ya no estén en el histórico. Para reemplazar el conjunto completo, reconstruirlo en un índice aislado y cambiar al volumen validado.
6. Deshabilitar `GEO_GEOCODING_APPLOG_HISTORY_ENABLED` en Core solo después de verificar que Envíos Ecommerce obtiene los puntos a través de Nominatim. Conservar en Core el respaldo original.

Referencia del motor: [importación adicional y replicación](https://nominatim.org/release-docs/5.3/admin/Advanced-Installations/).
