# v13: localizar la parada después de inicializar HBA

**Resultado físico posterior:** se llega a `11a10`, barrera previa al primer doorbell DMA; no aparece la marca posterior. El usuario confirma reinicio. El historial persistente ha avanzado y contiene nuevas entradas SMMU_FAULT; se investiga el dominio en [v14](uefi-v14-smmu-captura.md).

## Resultado físico v12

Vídeo `C:/Users/agcar/Downloads/temp/20261023_015747.mp4`, duración 7,842 s. Captura: `artifacts/diagnostics/20261023-v12/end.png`.

Se observan `peer done: status=0`, la parada de colas heredadas inicialmente en RSR=1/0, las bases instaladas y verificadas, tres consultas UIC posteriores (`cmd=1 attr=15610000`, `cmd=1 attr=90000000`, `cmd=2 attr=90000000`) y finalmente `UFS hba_init done: status=0`. La secuencia v12 llega a retornar éxito de `12054`. No demuestra que el primer NOP o una lectura de almacenamiento hayan funcionado, ni demuestra que el cambio de colas corrigiera la parada anterior: v11 no tenía todas estas marcas.

El punto pendiente está después de inicializar HBA, en la apertura e inicialización del dispositivo y sus operaciones UTP. No se ha observado aún una dirección de excepción DMA/SMMU actual.

## Diagnóstico v13

Se añaden 25 stubs antes de llamadas directas existentes. Cada uno imprime `X910 IO > <RVA llamada> <RVA destino> x0=... x1=...`, restaura registros, NZCV, SP y LR, y salta al destino original con la misma pila. El destino retorna a la continuación original. No hay nuevos atajos ni cambios de resultados o política DMA.

Los campos x0/x1 de estas marcas usan `%x` y muestran los 32 bits bajos; no deben interpretarse como una dirección completa si futuras asignaciones superan 4 GiB. Las marcas DMA v12 mantienen sus mitades alta/baja para las bases.

| Puntos | Etapa |
|---|---|
| `a7d8`, `a724`, `a754`, `e2e0` | Apertura, contexto HBA y consulta de atributos |
| `a818`, `a780` | Inicialización posterior del dispositivo |
| `d028` | Llamada al NOP (`1022c`) |
| `10274`, `102b8`, `102c8`, `102e8`, `1035c` | Preparación, envío, espera, respuesta y limpieza del NOP |
| `118ec` | Serialización del UPIU |
| `119a8`, `119bc` | Mantenimiento de caché de listas y descriptores |
| `11a10`, `11a24` | Barreras antes y después de escribir el doorbell |
| `a8a0`, `a8ac`, `a8b8` | Selección de unidad e inicialización posterior/configuración de enlace |
| `baf8`, `fb2c`, `fba4`, `fbb4`, `fbe4` | Consulta de descriptor: preparación, envío, espera y respuesta |

La última marca acota un intervalo; no prueba por sí sola que el destino de esa llamada se quede bloqueado. Si retorna y no hay otra marca inmediata, también puede detenerse en el código entre ambas.

## Validación

Tres pruebas pasan con 25 ejecuciones ARM64 en Unicorn. Se verifica que los dos helpers de salida pueden alterar todos los registros volátiles y flags sin cambiar lo que recibe el destino original; LR, pila y argumentos en pila se conservan. Los registros de prueba incluyen valores superiores a 4 GiB. El código añadido solo escribe en su pila en esta simulación. Se comprueban checksum, relocaciones, reproducción exacta y preservación de los parches v11/v12. La sección `.extra` se amplía en 16 KiB para los stubs; FD conserva 3 MiB.

Build Mu correcto, 56 imágenes verificadas. Empaquetado valida los módulos exactos y Samsung v4/AVB/gzip/DTB/tar. Todos los módulos ajenos a UFSDxe conservan los hashes de v12.

UFSDxe SHA256: `9f3bb60468e740952d9ef62ff51d13702d1999ba2695aa3bc1b8440798d0bf05`.

Boot SHA256: `361079d4ef7eae7b7a62ba9a94b7e511c25469da9ac05b3b8b214eede01fb78e`.

Flasheo completado en SM-X910 serie `<adb-serial>`, únicamente `boot` → `/dev/block/sda21`; lectura completa de 96 MiB coincide con el hash v13. [Registro](../artifacts/flashes/sm-x910-20261023T000416Z/record.json). Se reutiliza la imagen v12 existente, verificada contra el boot previo; `backup_created: false`. Tablet dejada en TWRP, sin reinicio automático; prueba de arranque v13 pendiente.

## Prueba siguiente

Reiniciar a sistema desde TWRP y grabar las nuevas marcas `X910 IO >`. Si queda fijo, dejarlo unos 15 s para capturar un posible timeout o reinicio antes de regresar a TWRP. Si llega al menú, dejarlo visible. Continúan pendientes el primer intercambio DMA completo, los LUNs y el arranque de iPadOS.
