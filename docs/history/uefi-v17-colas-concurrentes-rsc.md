# v17: colas concurrentes UFS y diagnóstico de RSC/Clock

## Resultado físico v16

Vídeo `C:/Users/agcar/Downloads/temp/20261023_024212.mp4`, duración 14,31 s, SHA256 `6b7bc5af86a1037600b385e107d0ba025d7a0c13fea526596e6986b66c3c50dc`. [Fotograma final](../artifacts/diagnostics/20261023-v16/end.png), [secuencia](../artifacts/diagnostics/20261023-v16/contact.png).

La reducción de trazas permite ver que DXE continúa después de UFS hasta controladores USB, Buttons, Tsens, Limits, Gpi, UIC, RNG y RscDxe. El vídeo termina con dos marcas Clock, `31d4 -> ade4` y `4bf4 -> ade4`, la última con ID `0x20008`, tras cargar `RscDxe`. No permite concluir que `ade4` sea la función bloqueada: es una marca previa y hay llamadas posteriores todavía sin traza. En el binario, `ade4` delega en la entrada de sincronización DAL; después de la segunda llamada existen rutas de voto, operación de dominio de alimentación y liberación del bloqueo.

También se ven errores USB de SPMI/repeater/Type-C y un rechazo de nuestra guarda SMMU, seguido de `UFS READ ... -5` y `fload = ERR - fail!`. DXE continúa después. La v16 no imprime cuál condición rechazó; todavía no se atribuye ese rechazo concreto a colas ocupadas ni se da por resuelto USB.

## Corrección de la guarda

Revisar las colas antes de retirar una entrada SMMU duplicada es necesario para esa transición. Exigirlas vacías en cada envío posterior impide usar correctamente la concurrencia del controlador nativo. La v15, con más esperas debidas al registro, podía ocultar este defecto de nuestra guarda.

La v17 conserva la revisión de ID0/ID1/CR0, SMR/S2CR, todas las coincidencias y lectura posterior. Si SMR0 ya está invalidada, permite continuar sin exigir DB/TMDB cero y sin escribir SMMU. Si sigue válida y hay que retirarla, exige ambas colas vacías como antes. El doorbell y la gestión de operaciones pendientes siguen siendo los originales del controlador; no se limpian bits de colas ni se saltan esperas o resultados.

Los rechazos imprimen `stage` y el valor leído. Etapas: 1 ID0, 2 ID1, 3 CR0, 4 DB, 5 TMDB, 6 SMR8, 7 S2CR8, 8 S2CR0, 9 SMR0, 10 coincidencia adicional, 11 lectura posterior. Los números se imprimen en hexadecimal.

## Clock: diagnóstico sin omitir operaciones

Cinco nuevas llamadas conservan argumentos, registros generales, NZCV y pila: `4c3c -> 4d54`, `4c74 -> 7e3c`, `4c94 -> aa14`, `4cdc -> 4d54` y `4d2c -> adf4`. Esto distingue la entrada de sincronización, rutas de voto, operación HAL del dominio y salida de sincronización. No se modifica la petición RSC, sus referencias, voltajes, resultados ni bloqueos; tampoco se elimina RscDxe. Se mantiene la preservación de pantalla v10, incluida la eliminación de la relocación de su puntero nulo.

Fuentes: [guarda v17](../firmware/UfsSmmuConcurrentStream.S), [parche](../tools/patch_v17_storage_clock.py), [pruebas](../tests/test_v17_storage_clock.py).

## Validación y prueba

Nueve pruebas de la candidata pasan, además de seis pruebas v15 importadas. Incluyen envíos con DB/TMDB ocupados después de la transición sin escritura SMMU, rechazo con colas ocupadas antes de la transición, layouts y coincidencias no revisados, lectura posterior ignorada, integridad PE, conservación de la retirada inicial y cinco stubs Clock ejecutados en Unicorn con registros generales/NZCV/pila/retorno preservados. La concurrencia física y el progreso de RSC todavía requieren la tablet.

UFSDxe SHA256 `fd918b53c7f8583baa70f7aaf96cbf3ae6e2a911dcac819e3aac1aae14c3fc61`.

ClockDxe SHA256 `21e47f32b4c9bcc8db4cdbcac9fa3e0cfe29a40a94dec9fa855e3670c4a20cbd`.

Mu compila correctamente con 56 imágenes verificadas; validación del paquete y entrega PASS. Boot SHA256 `6abc8c24c600234050a7a7cac6f3bbad87d3ea00e5814b17dd45c345142d241c`. Flasheada únicamente `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`; lectura completa de 96 MiB coincide. Se reutiliza la imagen v16 existente, comprobada como copia exacta del boot previo, sin crear otro backup. [Registro](../artifacts/flashes/sm-x910-20261023T004908Z/record.json). Tablet dejada en TWRP, sin reinicio automático. Resultado físico v17 pendiente.

Prueba: reiniciar a sistema y grabar hasta el menú, reinicio o pantalla estable, dejando unos 45 segundos para observar el avance. Interesan `guard failure: stage=... value=...` y las últimas líneas `X910 CLK`. Sigue pendiente validar datos de LUNs, arranque UFS, mantenimiento USB e iPadOS 17.

Resultado físico: el vídeo `5967509028002079657.mp4` enumera 92 Block I/O, no encuentra SimpleFS y deja como última marca Clock `4c94 -> aa14`. [Candidata v18 para alcanzar el menú](uefi-v18-menu-sin-rsc.md).
