# v18: menú de arranque con RSC pendiente

## Resultado físico v17

Vídeo `5967509028002079657.mp4`, 29,18 s, SHA256 `74585960fdf13276f37bdded65a887d5b61b37976cbac40d99d2dffeedb79d52`. [Fotograma final](../artifacts/diagnostics/20261023-v17/end.png), [secuencia](../artifacts/diagnostics/20261023-v17/contact.png).

UEFI enumera 92 handles Block I/O de medios presentes con bloques de 4096 bytes. Son dispositivos y particiones, no 92 LUNs físicos. El sondeo informa `SimpleFS: 0 (status Not Found)` y `BOOTAA64.EFI NOT FOUND`; por sí solo no valida la integridad de todos los datos ni identifica qué partición preparar como ESP.

La última marca de Clock es `4c94 -> aa14`, después de entrar en la ruta de dominio de alimentación que solicitó RscDxe. El sondeo periódico continúa durante esa espera y acaba indicando 13 intentos aunque estaba previsto un máximo de 12. `aa14` es un despachador HAL; la llamada indirecta exacta y la causa de la espera siguen pendientes. Las trazas adicionales y el progreso observado no prueban que la inicialización RSC esté resuelta.

## Candidata v18

- Se excluye el RscDxe nativo de Qualcomm de esta candidata de arranque. Su operación de alimentación queda pendiente; no se fuerza una respuesta de éxito ni se parchea Clock para ignorarla.
- Se excluye el StorageProbeDxe periódico antiguo para evitar las enumeraciones repetidas y sus callbacks durante la inicialización.
- Se copia PlatformBootManagerLib a una biblioteca propia de gts9u y se configura la apertura directa del menú. Se conserva intacta la biblioteca compartida. La copia incluye marcas de entrada y retorno del menú.
- UFSDxe y ClockDxe son idénticos a v17. Se mantienen el control de coincidencia SMMU, el soporte de envíos concurrentes y los diez módulos verificados en el paquete, incluido el BdsDxe modificado.

Fuentes: [preparación de la candidata](../tools/prepare_v18_menu.py), [biblioteca exportada](../artifacts/source/gts9uPkg/Library/BringupBootManagerLib/BootManager.c).

## Validación y flasheo

Mu compila correctamente. El empaquetador comprueba la ausencia efectiva de los binarios RscDxe y StorageProbeDxe en FV, la presencia exacta de los diez módulos y que BdsDxe contiene la marca de la biblioteca propia. Samsung v4, AVB, gzip, DTB, Odin tar, hashes y validación de entrega PASS. No se añade otra suite de pruebas para este cambio de selección de controladores y política de menú; la prueba de progreso depende de la tablet.

Boot SHA256 `e2c306daa167a99723e07b03238906a5e7eafd41d5a5ea23a8fdcba92cfc92d1`.

Flasheo completado únicamente sobre `boot` → `/dev/block/sda21`, SM-X910 `<adb-serial>`, firmware `X910XXS5CYG1`. Lectura completa de 96 MiB verificada. El boot Ubuntu actual coincidía exactamente con la copia ya existente de la primera sesión (`d94fd612…271e9`); se verificó y reutilizó ese archivo, sin copiar la partición ni crear otro backup, conforme a la instrucción del usuario. [Registro](../artifacts/flashes/sm-x910-20261023T153601Z/record.json). Tablet dejada en TWRP, sin reinicio automático.

Prueba física v18 pendiente: reiniciar a sistema y grabar el resultado. Si aparece el menú, seleccionar `X910 UFS diagnostic and boot` para obtener el inventario de LUNs y las lecturas GPT primarias/de respaldo de solo lectura. UFS boot, USB dispositivo, RSC y un sistema iPadOS 17 funcional siguen pendientes.

Resultado físico: `5969809678773788291.mp4` alcanza la carga del gestor de arranque, pero nuestra guarda rechaza S2CR0=9 repetidamente. [Análisis y corrección v19](uefi-v19-reutilizacion-smmu.md).
