# v16: reducir el registro repetitivo conservando el control UFS

## Resultado físico v15

Vídeo `C:/Users/agcar/Downloads/temp/20261023_023509.mp4`, duración 12,33 s, SHA256 `2c5c0236ba80f0018e82fc91651dea952ebd130ce5340b8c6a491cec2883b4e2`. [Fotograma con advertencia](../artifacts/diagnostics/20261023-v15/partition-config.png), [secuencia](../artifacts/diagnostics/20261023-v15/contact.png).

La v15 muestra `SMR0 invalid; SMR8 retained; DMA allowed` y múltiples llegadas a `11a24`, después de la escritura original UTRLDBR. Los contadores avanzan desde unos 11,5 a 25,1 millones en la captura; no se ve vuelta al logo Samsung o al comienzo de UEFI durante el vídeo. Por tanto se supera la frontera que detenía v13; las líneas repetidas no demuestran por sí mismas reinicios. El usuario informa de bucle; no se descarta un reinicio posterior al intervalo grabado ni una repetición interna posterior.

Las llamadas trazadas de espera y parseo continúan y GFSR permanece cero en las capturas visibles. Esto no valida todavía todas las respuestas, los datos de bloques, la integridad GPT ni el arranque de un filesystem.

Se lee `Failed to load SecParti.cfg! Status = (0xE)` y `Failed to initialize Partition config, Status 0x0000000E`. El literal existe en los binarios originales UFSDxe y SdccDxe. Después de la advertencia se ven más operaciones UFS. No se interpreta como prueba de GPT dañada ni se usa para justificar reparaciones o escrituras en LUNs.

## Cambio v16

- Restaura exactamente las 24 llamadas originales interceptadas por v13, excepto la frontera `11a10`, donde conserva el control SMMU v15.
- Ejecuta las mismas comprobaciones de ID0/ID1/CR0, colas, SMR/S2CR, coincidencias y lectura posterior en cada envío.
- Imprime preflight y éxito solamente en la llamada que retira el duplicado SMR0. Los rechazos siguen registrándose siempre.
- Conserva los mensajes nativos de error, diagnóstico inicial de Clock/UFS, control de colas y comportamiento original de las llamadas restauradas.

El objetivo es observar el siguiente paso de DXE/BDS y evitar que el registro por transferencia oculte los mensajes y prolongue el recorrido. No se omiten esperas, no se fuerza éxito de comandos, no se cambian GPT/LUNs ni se añade bypass SMMU. El funcionamiento completo sigue pendiente de prueba física.

Fuentes: [gate con opción QUIET_LOGS](../firmware/UfsSmmuUniqueStream.S), [parche](../tools/quiet_ufs_trace.py), [pruebas](../tests/test_ufs_quiet_trace.py).

## Validación

Siete pruebas específicas pasan, incluidas las guardas negativas heredadas, envío original después de la retirada, envíos sucesivos sin mensajes de éxito ni escritura SMMU, error de lectura posterior, preservación de registros/NZCV/pila, restauración de cada destino original y límites exactos de los bytes modificados, checksum y relocaciones. El comando también ejecuta las seis pruebas de referencia v15 importadas. Mu compila con 56 imágenes verificadas. Se comprueba el paquete Samsung v4/AVB/gzip/DTB y nueve módulos.

UFSDxe SHA256 `1b0e8eedd9dcb0003e6ad3cc04e235607bb30bd2898da6f91204df4f790e066a`.

Boot SHA256 `1a9e0415c908b24a90fceb37c2cdb29603d9da38d2c1a1918975c91a267679f7`. Validación de entrega PASS. Flasheada únicamente `boot` de SM-X910 `<adb-serial>`, `/dev/block/sda21`; lectura completa de 96 MiB coincide con el hash. Se reutiliza la imagen v15 existente como copia exacta del boot previo, sin crear otro backup. [Registro](../artifacts/flashes/sm-x910-20261023T004106Z/record.json). Tablet dejada en TWRP, sin reinicio automático; resultado físico v16 pendiente.

Prueba: reiniciar desde TWRP a sistema y grabar desde el inicio hasta el menú, un error estable o un reinicio completo, dejando unos 45 segundos si no aparece ninguno. Si aparece un menú, usar primero la opción de diagnóstico UFS.

## Resultado físico

La captura `20261023_024212.mp4` llega a controladores USB y RscDxe, con un rechazo SMMU previo. [Análisis y candidata v17](uefi-v17-colas-concurrentes-rsc.md).
