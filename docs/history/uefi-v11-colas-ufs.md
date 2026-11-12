# v11: espera acotada de las colas UFS antes de consultar capacidades

**Resultado físico posterior:** la consulta peer termina con `status=0`, DB=0, TMDB=0 y RSR=1/0. Las colas ocupadas no explican este intento. La investigación continúa en [v12](uefi-v12-colas-dma.md), tras la consulta de capacidades.

## Avance físico de v10

Vídeo del usuario: `C:/Users/agcar/Downloads/temp/20261023_013826.mp4`, duración 8,031 s. Capturas en `artifacts/diagnostics/20261023-v10/`.

Se completa ClockDxe, aparece la sonda posterior y continúa la carga de otros drivers hasta UFSDxe. La mitigación de pantalla permite superar el bloqueo observado en v9. Las consultas de frecuencia previas a la activación de UFS todavía devuelven Not Started; no se interpretan como medidas de frecuencia.

En la inicialización UFS, los RCG cambian respecto a la antigua configuración con stub: `AXI=103 UNI=103 ICE=503 AUX=1`. No se deducen MHz exactos solo de estos valores. El refclock sigue activo (`CFG1=1c00052c`). TX_FSM pasa de 1 a 5 y la salida de Hibern8 devuelve `status=0`, frente al error de las primeras versiones. Esto valida progreso de enlace, no la enumeración de LUNs ni lectura de bloques.

La última marca es `X910 wake: status=0 TX_FSM=5`. El intervalo siguiente incluye la consulta de capacidades peer y, si esta retorna, el código posterior de inicialización. v10 no tiene marcas suficientes para atribuir la parada a una instrucción exacta.

## Bucle encontrado y cambio

La consulta peer de capacidades llama a UIC con cmd=3. En el driver nativo, los comandos peer 3/4 esperan a que UTRLDBR y UTMRLDBR estén a cero. El bucle RVA `10408–1042c` no tiene ni límite ni pausa. Si quedan bits activos, no llega a emitir el comando UIC ni al diagnóstico de errores existente.

v11 sustituye ese bucle por un helper que registra DB, TMDB y ambos Run/Stop, hace como máximo 100000 sondeos y solicita una pausa de 1 us entre sondeos ocupados (máximo 99999 pausas). La duración real incluye el coste de ejecución y salida de consola: no se promete un límite exacto de pared de 100 ms. Si no se vacían, registra también HCS/HCE y conduce al reportero de timeout original con resultado -5. No borra doorbells, no cambia Run/Stop ni descriptores y no simula éxito.

Además, la llamada de capacidades del wrapper post-link imprime `X910 peer begin` y `X910 peer done: status=...`, preservando el resultado original. Estas marcas permitirán distinguir una espera en colas de una parada posterior a la consulta. El bloqueo en las colas sigue siendo una hipótesis hasta ver la siguiente prueba física.

El PE amplía la sección ejecutable `.extra` de 4 a 8 KiB, con el helper a RVA `26000` y el wrapper de log a `26300`. Conserva las relocaciones originales y recalcula el checksum. Mantiene ClockDxe v10 y todos los demás módulos.

## Verificación

Cinco pruebas Unicorn pasan sobre instrucciones ARM64 del binario: colas vacías continúan; cada cola ocupada se espera; vaciado diferido permite continuar; ocupación persistente termina por el reportero de timeout; wrapper peer conserva éxito/error; registros no volátiles y pila intactos; ninguna escritura MMIO del código añadido. Se verifican también reproducción exacta, PE, tamaño de imagen, checksum y relocaciones. Build Mu correcto con 56 imágenes verificadas; empaquetado Samsung v4/AVB/gzip/DTB/tar y hashes de módulos comprobados.

UFSDxe v11 SHA256: `2fbb12edbade2d18f3f1807bc4e4a87439e0bb8258999df546708930625402ce`.

Boot v11 SHA256: `3da64e2834c97faf375749d16746b63d8cec8596ba3bd78c215dba1be20f39d0`.

Flasheo completado en SM-X910 serie `<adb-serial>`, únicamente `boot` → `/dev/block/sda21`; lectura completa de 96 MiB coincide con el hash v11. [Registro](../artifacts/flashes/sm-x910-20261022T234436Z/record.json). No se crea otro backup (`backup_created: false`): el archivo v10 existente coincidía exactamente con el boot previo. Tablet dejada en TWRP, sin reinicio automático. Prueba de arranque v11 pendiente.

## Prueba siguiente

Desde TWRP, reiniciar a sistema y grabar hasta que aparezca el menú o se detenga/reinicie. Interesan `peer begin`, `peer queues`, `peer busy` y `peer done`. Si hay menú, dejarlo visible. Después volver a TWRP si falla. No se ha validado todavía almacenamiento UFS ni arranque de iPadOS.
