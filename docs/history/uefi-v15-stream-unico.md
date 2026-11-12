# v15: entrega del stream UFS sin entrada duplicada

## Evidencia física v14

Vídeo `C:/Users/agcar/Downloads/temp/20261023_022059.mp4`, SHA256 `86b581fb7454b7151e546956109ff4bd4ec0ba7e0eccef6a57bb1285c3f0e75f`. Fotograma a 6,25 s: [captura ampliada](../artifacts/diagnostics/20261023-v14/smmu-detail.png).

Lecturas visibles:

```
UTRL=0:bda63000 UTRD=0:bda63000
ID0=4c017e69 ID1=60000046 CR0=250406 SID=60
match=0 SMR=80000060 S2CR=0
CB=0 base=15080000 SCTLR=a9f00e0 CBAR=1f000
TTBR0=0:0 TCR=0 FSR=400
match=8 SMR=80000060 S2CR=8
CB=8 base=15088000 SCTLR=a9f00e0 CBAR=1f000
TTBR0=0:0 TCR=0 FSR=400
DMA blocked for mapping review; matches=2
```

El ASSERT final es la salida deliberada de v14. No demuestra otro fallo al emitir DMA: v14 no lo emitió. FAR/FSYNR muestran valores cuya validez no está establecida; no se interpretan como dirección del fallo anterior. TTBR cero tampoco demuestra un dominio utilizable.

La [especificación ARM SMMUv2, sección 2.3.7](https://documentation-service.arm.com/static/5f900d34f86e16515cdc08fb) exige evitar coincidencias simultáneas para streams activos; el comportamiento del conflicto depende de la implementación y configuración. Dos coincidencias exactas son una anomalía demostrada, pero su responsabilidad en los reinicios sigue siendo una hipótesis. No está demostrado en qué fase se creó cada entrada.

## Cambio de alcance limitado

La v15 reemplaza por completo el bloqueo diagnóstico de v14. Conserva los parches anteriores de Clock/UFS y reanuda la secuencia original `11a14` → escritura UTRLDBR `11a20` únicamente después de:

- Verificar los ID0/ID1/CR0 exactos anteriores y colas UTRL/UTMR vacías.
- Verificar SMR8 `80000060`, S2CR8 `8`, S2CR0 `0` y SMR0 `80000060` o `00000060`.
- Examinar las 105 entradas anunciadas por ID0; rechazar cualquier otra coincidencia, incluyendo máscaras.
- Limpiar únicamente VALID de SMR0: `0x15000800`, `80000060` → `00000060`, con barreras y lectura posterior. Si ya está invalidada, no repetir la escritura.
- Comprobar la lectura de SMR0 y que SMR8/S2CR8 sigan iguales.

Se registra GFSR y sus tres síndromes antes del cambio, sin limpiarlos. Cualquier rechazo retorna -5 por la salida de error original y no emite DMA. No se modifican S2CR, bancos de contexto, tablas, control global ni otros streams. Retener la entrada 8 es una elección experimental que requiere validación física; podría ser necesario reconstruir su dominio después.

Fuentes: [gate ARM64](../firmware/UfsSmmuUniqueStream.S), [empaquetador del parche](../tools/patch_ufs_unique_stream.py), [pruebas](../tests/test_ufs_unique_stream.py).

## Verificación y prueba física

Seis pruebas Unicorn ejecutan la rama real desde `11a10`: preservación de registros generales, NZCV y pila hasta la continuación; única escritura SMMU antes del doorbell original; segunda transferencia sin reescribir SMMU; rechazo de layouts, colas y entradas no revisadas; coincidencia adicional exacta o enmascarada en la última entrada; escritura ignorada por el firmware; reproducibilidad PE/checksum y conservación de los parches anteriores. Son pruebas del host, no de funcionamiento de UFS.

UFSDxe SHA256 `1e45000b6b7880ffbf456c004de0d52c4517fec730e2da256f1646d14eb0643f`.

Compilación Mu correcta: 56 imágenes verificadas. Empaquetado Samsung v4/AVB/gzip/DTB y nueve módulos comprobados; validación de entrega PASS. Boot SHA256 `eabd2593f30f17e3d676deae3013338073f2ff3620b27071a785b4cd7bd5c9f2`.

Flasheada únicamente `boot` → `/dev/block/sda21` de SM-X910 `<adb-serial>`; lectura completa de 96 MiB coincide con el hash. Se verificó y reutilizó la imagen v14 existente como copia exacta del estado previo, sin crear otro backup. [Registro](../artifacts/flashes/sm-x910-20261023T003029Z/record.json). Tablet dejada en TWRP, sin reinicio automático. Resultado físico v15 pendiente.

Resultado físico: el vídeo `20261023_023509.mp4` supera repetidamente la escritura del doorbell y continúa con otras operaciones. El registro repetitivo oculta el avance posterior; no se ve reinicio completo dentro de ese vídeo. [Análisis y candidata v16](uefi-v16-traza-reducida.md). Menú, datos LUN y arranque de un filesystem siguen pendientes. No se ha preparado ni instalado un sistema iPadOS 17.
