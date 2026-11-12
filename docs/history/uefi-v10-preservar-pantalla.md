# v10: conservar el estado heredado de pantalla al iniciar ClockDxe

## Evidencia física de v9

Vídeo: `C:/Users/agcar/Downloads/temp/20261023_013151.mp4`, 4,864 s. Capturas: `artifacts/diagnostics/20261023-v9/end.png` y `contact.png`.

Para `disp_cc_mdss_rscc_ahb_clk`, ID `0x10060`, aparecen en orden `32a8`, `2e94`, `2b98`, `2ba4`, `e49c`, `2bc8`, `2bd8`, `2e58`, `2eb8`. La última marca precede a `7e3c`, con máscara de rails x0=`4`. No aparece `32cc` ni `2f08`.

Esto demuestra que la detección HAL del RCG retorna: no se debe atribuir el bloqueo al primer acceso al registro AHB de pantalla. La configuración heredada coincide con una de la tabla estática, sin necesitar la ruta de configuración dinámica. El intervalo pendiente abarca la actualización de voto de alimentación y el código posterior antes de la siguiente marca. No se ha observado el interior de NPA/VCS y no se afirma una causa exacta dentro de esos componentes.

La tabla estática contiene 19,2 / 37,5 / 75 MHz con sus niveles requeridos. El estado elegido en vivo no se deduce solo de los punteros de la foto. No se cambian frecuencias ni niveles de alimentación basándose en esa tabla.

## Mitigación acotada

El cargador Samsung deja la pantalla funcionando antes de entrar en Mu. v10 elimina únicamente `disp_cc_mdss_rscc_ahb_clk`, última entrada de `ClockDCDEnableDependencies`, de la lista de activación inicial. Las cuatro entradas anteriores de cámara/vídeo permanecen y la tabla independiente de desactivación se conserva; su llamada de desactivación sigue anulada por el parche upstream original.

Así se evita que esta activación inicial tome el control del voto de alimentación de esa dependencia de pantalla. No se sustituye ClockDxe por el stub, no se parchea ningún método EnableClock, no se simula éxito de una solicitud y no se cambia el código de gestión UFS. UFS seguirá solicitando sus relojes al controlador nativo. La lógica DCD posterior sigue ejecutándose: necesita prueba física para comprobar si el estado heredado basta.

Es una mitigación para este arranque con framebuffer heredado; no corrige el problema subyacente de la ruta de voto. Una solicitud posterior explícita del reloj de pantalla puede volver a encontrarlo. El soporte futuro completo de pantalla requiere resolver esa ruta.

## Implementación y pruebas

`tools/preserve_display_clock.py` acepta exclusivamente el PE v9 con SHA256 `1adfceba780276df023175286651a3399717586ddc58d627dcaa2b9c88a0280b`. Comprueba la tabla y el nombre exactos, pone a cero el puntero RVA `2e468` y transforma su relocación DIR64 en ABSOLUTE. Esta segunda operación es necesaria: dejar DIR64 sobre un puntero nulo lo convertiría en una dirección no nula al cargar el PE.

Tres pruebas pasan: cambios limitados al puntero, relocación y checksum; secciones ejecutables idénticas a v9; tabla correcta al relocalizar a `BDAC6000` y a una dirección superior a 4 GiB; tabla de desactivación intacta; rechazo de binarios desconocidos. Se conservan los 60 stubs previamente probados. Build Mu correcto, 56 imágenes verificadas. Empaquetado valida PE/módulos exactos, Samsung v4, AVB, gzip/DTB y tar Odin. Los módulos ajenos a ClockDxe mantienen los hashes de v9.

ClockDxe v10 SHA256: `56fd878b62c3ee7fa72dab20cbafb80e6e343ed102aeb92741ddadad145a57f9`.

Boot v10 SHA256: `7fa46df3ae35fbff531b1d278e24f85b85049cd0cb46999839d2f2510f8e31c3`.

Flasheo completado en la SM-X910 serie `<adb-serial>`, únicamente `/dev/block/by-name/boot` → `/dev/block/sda21`. Lectura completa de 96 MiB coincide con el hash v10. [Registro](../artifacts/flashes/sm-x910-20261022T233616Z/record.json): `backup_created: false`; se reutiliza la imagen v9 existente, verificada contra el boot anterior. Tablet dejada en TWRP, sin reinicio automático. Prueba de arranque v10 pendiente.

## Siguiente prueba

Reiniciar a sistema desde TWRP y grabar el resultado. El primer criterio de progreso es ver `c53c` y la sonda `reached probe after native ClockDxe, before ICBDxe`; después, comprobar las marcas UFS. Si aparece un menú, grabarlo también antes de seleccionar mantenimiento USB. No modificar GPT ni LUNs durante esta prueba. iPadOS aún no está incluido ni validado.
