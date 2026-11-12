# Bloqueo visible en ClockDxe y candidata v7

23 de octubre de 2026. El usuario autorizó continuar desde TWRP después de utilizar temporalmente el boot de Ubuntu e indicó expresamente que ya existía backup y no hacía falta otro.

## Resultado v6

Vídeo `C:/Users/agcar/Downloads/temp/20261022_211328.mp4`, duración 8,45 s. Fotogramas en `artifacts/diagnostics/20261022-v6/`. La última línea visible carga ClockDxe; no aparece el probe posterior `X910 v6`. El usuario informa de reinicio.

Esto acota el fallo a la inicialización de Clock o a una pérdida de salida durante ella; no prueba por sí solo una función exacta ni el mecanismo del reset. No se alcanza una detección UFS visible y no hay evidencia para modificar GPT o LUN.

Se guardaron `/proc/reset_reason`, `reset_history`, `reset_summary` y `reset_tzlog`. La captura inicial daba RWC 364 con resúmenes SMMU_FAULT y WDT históricos. El resumen menciona firmware X910XXS5DZA1, distinto de la referencia actual declarada por el bootloader, X910XXS5CYG1; por tanto no se atribuye automáticamente ese dump al intento v6. Después de la sesión Ubuntu/TWRP, `/proc/reset_rwc` era 0 y el motivo NPON. No se usa esa evidencia para desactivar SMMU ni para asumir una dirección de fallo.

## Instrumentación v7

`tools/trace_native_clock.py` parte únicamente del ClockDxe parcheado upstream con SHA `46a5fe726e6c31177a99a17c40ccbcfbf15db038a633e262a331251c6a41dd01`. Añade una sección PE `.trace` de lectura/ejecución y desvía 36 llamadas seleccionadas a pequeños stubs. Cada uno:

1. Guarda argumentos/registros generales x0–x18, LR y flags NZCV.
2. Emite `X910 CLK > <RVA de llamada> <destino original>` mediante el DebugPrint existente.
3. Restaura los registros y la pila y salta al destino original. La función original retorna directamente a la continuación original.

La instrumentación cubre constructores de bibliotecas posteriores a la inicialización de gBS, el cuerpo principal de ClockDxe y puntos de su inicialización nativa. Conserva argumentos en pila y destinos de llamadas directas/indirectas. No elimina esperas, omite funciones, cambia errores a éxito ni introduce ajustes de clock/voltaje. El controlador OEM mantiene su secuencia; la salida añade tiempo y puede alterar la observación del problema.

Una marca indica que se iba a ejecutar la llamada asociada, no prueba que nunca haya retornado. Si no aparece ninguna, también habrá que considerar un fallo anterior a los puntos cubiertos o pérdida del logger/display. Los destinos exactos se exportan en `artifacts/source/ClockTrace.json`, junto con `ClockTrace.S` y `ClockTrace.bin` para reproducir el PE.

ClockDxe v7: `962fa6fe4699a2e613a00c0493099b6376299a468989eb0b3a150eea1b5bc636`. El probe posterior de v6 y el UFS instrumentado de v5 se conservan. No se cambia la política SMMU, el display thread, la memoria, el DTB ni el resto de configuración respecto a v6.

## Validación

Las pruebas de `tests/test_native_clock_trace.py` ejecutan los 36 stubs ARM64 con un logger simulado que altera registros y flags: comprueban destino original, LR, argumentos, SP, contenido de argumentos en pila y flags restaurados. También verifican checksum/layout PE, relocaciones originales y rechazo de preimagen desconocida. Son tres pruebas con subcasos por llamada; no simulan la inicialización real del hardware.

Build DEBUG correcto y 56 imágenes fuente verificadas. ClockDxe trazado y demás módulos presentes byte a byte en FV. Empaquetado Samsung v4 de 96 MiB, DTB X910, AVB NONE, hashes y roundtrip Odin correctos. El stub Clock anterior no figura en el FV.

## Escritura sin repetir backup

El hash del boot de Ubuntu que dejó el usuario era `d94fd6125cbfc428a6dfc7060208d8121d57f33f03f612bc8f5330e9ead271e9`, idéntico al backup completo ya existente en `backups/sm-x910-boot-before-uefi-20261022T181202Z/boot-before.img`.

Se añadió `register-existing-backup` a `tools/flash_from_twrp.py`: verifica tamaño/hash del archivo existente contra el boot actual y crea solo un registro de operación; no copia la partición ni crea otra imagen de backup. El registro indica `backup_created: false`.

- Registro de la escritura: `artifacts/flashes/sm-x910-20261022T230810Z/record.json`.
- Imagen instalada: `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261022-v7-clock-trace-boot.img`.
- Lectura completa de boot después de escribir: `e69c608c41209ee0be3c949b57965c9da8afe442d0276653de203c6c5f3d5ce1`, coincidente con la imagen del PC.
- Identidad: SM-X910, serial <adb-serial>; firmware X910XXS5CYG1, TWRP 3.7.1_12-0.

Solo se escribió boot; GPT, aprovisionamiento LUN y otras particiones no se modificaron. La tablet permanece en TWRP, sin reinicio automático. Los registros UTC conservan la fecha de máquina; la operación corresponde al 23 de octubre en Europe/Madrid. Los nombres de artefacto mantienen el prefijo 20261022 de esta serie.

Prueba siguiente: Reboot → System y grabar el arranque completo hasta el reinicio. Interesa conservar todas las líneas `X910 CLK >` y especialmente la última. Después volver a TWRP. Si alcanza el menú, abrir `X910 UFS diagnostic and boot`. V7 es una candidata de diagnóstico; la causa del fallo aún no está corregida ni el arranque UFS validado.
