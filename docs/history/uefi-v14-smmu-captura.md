# v14: captura SMMU antes del primer envío DMA

**Imagen exclusivamente diagnóstica:** v14 captura registros y devuelve -5 antes de activar la primera transferencia. No puede enumerar UFS ni arrancar un sistema desde UFS. El error posterior es esperado; no equivale a una nueva prueba fallida del enlace.

## Evidencia v13

Vídeo `C:/Users/agcar/Downloads/temp/20261023_020508.mp4`, 9,280 s. El usuario confirma reinicio después. Capturas y registros en `artifacts/diagnostics/20261023-v13/`.

Las últimas marcas son `119a8 -> 19154`, `119bc -> 19154` y `11a10 -> 19214`. La última función es únicamente `dmb sy; ret`. Después están la carga de máscara y la escritura UTRLDBR en `11a20`. No aparece `11a24`, posterior a esa escritura. Por tanto, la frontera de fallo está entre la barrera anterior y la posterior al primer doorbell, no en la consulta peer ni en la inicialización HBA. Se activa un NOP mediante DMA: no se está escribiendo contenido de LUNs.

El historial guardado al inicio de la sesión tenía RWC máximo 364; la captura actual llega a 373 y las entradas recientes contienen `TZBSP_ERR_FATAL_SMMU_FAULT`. Los datos binarios actuales de historia/TZ difieren de los de v6. Esto refuerza la investigación de SMMU/DMA, pero todavía no asigna una dirección FAR ni un SID al intento v13. `/proc/reset_reason` actual devuelve NPON y `/proc/reset_rwc` devuelve 0: describen el arranque actual de recovery, no invalidan el contenido persistente de la historia. El resumen conserva la etiqueta DZA1, distinta del bootloader CYG1; se mantiene esa limitación de atribución.

## Estado heredado que falta comprobar

La plataforma local conserva los dominios SMMU de Samsung. El controlador UFS nativo reserva nuevas listas/descriptores en el heap de Mu. No se ha demostrado que el dominio heredado traduzca estas direcciones, ni que sus antiguas tablas continúen válidas. Esta es una hipótesis consistente con la frontera DMA; todavía no prueba la causa exacta.

El DTB fijado por el paquete (SHA256 `613b3bb7729d55d1c60aaeda348a098163b79aed1efbf24cdcc582ff0d58ccc4`) declara `/soc@0/ufshc@1d84000` con `iommus = <0x3a 0x60 0>`, y el proveedor `iommu@15000000` tiene `reg = <0 0x15000000 0 0x100000>`, compatible MMU-500. Se usa SID `0x60` y límite de lectura de 1 MiB. No se copia un SID de otro dispositivo.

## Cambio diagnóstico

Se sustituye la llamada previa al primer doorbell por una captura que:

- Muestra las mitades alta/baja de UTRL y del descriptor de transferencia.
- Lee ID0/ID1 y CR0; rechaza lecturas inválidas, modo extendido no implementado o ausencia de stream matching.
- Examina como máximo el número de SMR declarado por ID0 y registra hasta cuatro entradas válidas que coincidan con SID `0x60`, considerando la máscara.
- Registra SMR/S2CR. Solo para entradas de traducción lee registros del context bank, comprobando índice, tamaño de página y que el bloque completo quepa en el MiB declarado por el DTB.
- Muestra SCTLR, CBAR, TTBR0, TCR, FSR, FAR y FSYNR. No sigue punteros TTBR a tablas de memoria.
- Regresa con -5 por la salida original de error de envío, sin escribir el doorbell.

No hay escrituras SMMU, limpieza de fallos, bypass, detach ni modificación de tablas. La disposición de registros se contrasta con la biblioteca local de Mu y las [definiciones primarias de Linux para SMMU v2](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/arm/arm-smmu/arm-smmu.h). La captura permite decidir después si se necesita un dominio propio, mapas para los nuevos buffers o una entrega específica del stream UFS.

## Verificación

Ocho pruebas Unicorn pasan: lectura de entradas traducidas, páginas de registros 4/64 KiB, layouts inválidos, streams ajenos y máscaras, bypass/fault sin leer CB, bancos fuera de límites sin accederlos, búsqueda acotada y PE/relocaciones. Se ejecuta la rama real desde `11a10` hasta la salida original de error; no hay escrituras fuera de pila ni se alcanza el doorbell. Se preservan los registros no volátiles y la pila. Build Mu correcto con 56 imágenes verificadas. Empaquetado Samsung v4/AVB/gzip/DTB/tar y módulos comprobados.

UFSDxe SHA256: `6c9ffe476efd270301bf3f1339c10ef045230894a663011b96b68887ec97e6c6`.

Boot SHA256: `d229331fd3bbf31e5f9daa71751fefbf4a3935263b982e5f4df3398041d1d5bb`.

Flasheo completado en SM-X910 serie `<adb-serial>`, únicamente `boot` → `/dev/block/sda21`; lectura completa de 96 MiB coincide con el hash v14. [Registro](../artifacts/flashes/sm-x910-20261023T001819Z/record.json). Se reutiliza el archivo v13 existente como copia exacta del boot previo; `backup_created: false`. Tablet dejada en TWRP, sin reinicio automático. Captura física v14 pendiente.

## Resultado físico

El vídeo `20261023_022059.mp4` confirma dos entradas exactas para SID `0x60`, SMR0/S2CR0 y SMR8/S2CR8, seguido del bloqueo DMA deliberado y ASSERT esperado. [Lecturas y prueba v15](uefi-v15-stream-unico.md). Los FAR/FSYNR no se atribuyen al reinicio anterior.

## Prueba siguiente (histórica, sustituida por v15)

Desde TWRP, reiniciar a sistema y grabar las líneas `X910 SMMU` y `DMA blocked`. Esta versión terminará con error de almacenamiento deliberadamente; no se espera llegar al menú con UFS. Después dejar la tablet en TWRP. Las próximas modificaciones del dominio dependen de esta captura.
