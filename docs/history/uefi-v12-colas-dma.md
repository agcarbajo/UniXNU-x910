# v12: adopción de colas DMA heredadas

**Resultado físico posterior:** las bases se instalan, se completan las tres consultas UIC siguientes y aparece `hba_init done: status=0`. La investigación continúa después de inicializar HBA en [v13](uefi-v13-primer-io.md).

## Resultado físico v11

Vídeo `C:/Users/agcar/Downloads/temp/20261023_014621.mp4`, 6,769 s. Último fotograma en `artifacts/diagnostics/20261023-v11/end.png`.

Se observan `peer begin`, `peer queues: DB=0 TMDB=0 RSR=1/0` y `peer done: status=0`, después de Hibern8 exit correcto. Las colas no estaban ocupadas: la hipótesis de parada dentro del bucle de espera de colas queda descartada para este intento. Se conserva el límite de v11 como corrección de una espera potencialmente indefinida.

La consulta de capacidades retorna éxito. La última marca precede al retorno del wrapper post-link y al bloque que sustituye las direcciones de listas DMA. No demuestra todavía dónde se detiene después.

## Secuencia de adopción

El bloque nativo `12324–12368` escribe las bases UTRL/UTMRL directamente. El estado observado tiene UTRLRSR=1, aunque ambos doorbells están vacíos. v12 evita sustituir esas bases con una cola heredada marcada RUN: comprueba que no hay tareas pendientes, detiene las colas que estén activas y verifica la parada antes de instalar sus propias direcciones.

Como referencia de orden, [Linux configura las bases UTRL/UTMRL y después habilita Run/Stop](https://raw.githubusercontent.com/torvalds/linux/master/drivers/ufs/core/ufshcd.c), dentro de `ufshcd_make_hba_operational`. Esto ayuda a revisar la secuencia; no demuestra que la escritura con RSR=1 sea la causa del bloqueo v11 ni valida esta adaptación bajo la UEFI de Samsung.

El helper:

- Rechaza direcciones nulas o no alineadas a 1 KiB para las listas que esta misma implementación reserva alineadas a 1 KiB.
- Rechaza doorbells activos antes de detener nada.
- Desactiva solo el bit RUN de los Run/Stop activos, preservando sus demás bits; usa barrera y un máximo de 10000 sondeos con pausa solicitada de 1 us entre sondeos ocupados.
- Vuelve a comprobar los doorbells después de parar.
- Instala las cuatro mitades de las direcciones DMA de 64 bits y verifica su lectura.
- Devuelve un error si falla cualquier comprobación. No borra doorbells, no aborta tareas y no reinicia HCE ni el enlace.

El arranque de la cola UTRL permanece en la instrucción nativa `12484`, tras las consultas UIC originales. Se conservan el contador y la dirección HCS del bucle original posterior a la instalación. Si falla el helper, se propaga -5 por la salida de inicialización sin continuar con las nuevas bases.

## Diagnóstico y pruebas

Nuevas marcas: `DMA handoff`, `DMA bases`, `DMA bases installed` o `DMA handoff refused: reason=...`. Razones: 1=colas ocupadas, 2=dirección/alineación inválida, 3=no se detienen, 4=lectura de bases distinta.

Hay wrappers de entrada/retorno para la inicialización HBA (`12054`) y la configuración de potencia/enlace (`10838`). Esta última no es un NOP UPIU. Tres stubs registran las consultas UIC posteriores a instalar las bases (`123d0`, `123fc`, `12444`), conservando argumentos, registros y flags antes de llamar al método original.

Siete pruebas Unicorn pasan: secuencia stop→bases con direcciones superiores a 4 GiB; colas ya paradas; rechazo de tareas pendientes y direcciones inválidas sin escrituras; timeout de parada y actividad detectada tras parar sin instalar bases; fallo de lectura propagado; estado/argumentos de los wrappers y stubs; registros/pila; instrucciones nativas de reinicio y relocaciones intactas. PE/checksum y reproducción exacta verificados. Build Mu correcto con 56 imágenes verificadas; empaquetado comprueba módulos, Samsung v4, AVB, gzip/DTB y tar Odin.

UFSDXe v12 SHA256: `b3cc782b255bfd8e0f0d17ef6da2737010283c6cf73bbfd6cd8b4da33f642c5e`.

Boot v12 SHA256: `b2ddbf6ac9f07e950da9bb26d1e3cc65b72af11a2a2d9c2ecc530374f10ebd6b`.

Flasheo completado en SM-X910 serie `<adb-serial>`, solo `boot` → `/dev/block/sda21`, con lectura completa de los 96 MiB coincidente. [Registro](../artifacts/flashes/sm-x910-20261022T235426Z/record.json). Se reutiliza la imagen v11 existente, verificada contra el boot previo; `backup_created: false`. Tablet dejada en TWRP, sin reinicio automático; prueba de arranque v12 pendiente.

Sigue pendiente validar físicamente esta secuencia, la accesibilidad DMA/IOMMU, las transferencias y la enumeración de LUNs. No hay evidencia para desactivar SMMU ni se cambia su política. ClockDxe v10 y los otros módulos conservan sus hashes.

## Prueba siguiente

Reiniciar a sistema desde TWRP y grabar las últimas líneas. Si llega al menú, dejarlo visible. Si se detiene o reinicia, volver a TWRP. Las nuevas marcas distinguirán rechazo de adopción, bases instaladas, consultas UIC y retorno de inicialización HBA. No se ha validado todavía el arranque UFS ni iPadOS.
