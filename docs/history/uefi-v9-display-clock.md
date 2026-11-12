# v9: inicialización de la fuente AHB de pantalla

Vídeo v8 del usuario: `C:/Users/agcar/Downloads/temp/20261023_012521.mp4`, 5,739 s. Fotogramas locales: `artifacts/diagnostics/20261023-v8/end.png` (5 s) y `final.png` (5,6 s). Ambos muestran la misma última marca.

## Resultado físico v8

La búsqueda `c510` identifica `disp_cc_mdss_rscc_ahb_clk`. `c524` recibe ID `0x10060`, `31d4` llama a la exclusión mutua y después aparece `32a8`, antes de llamar a `2dd8` con x1=`BDAED678`. No aparece `32cc`. Las dependencias anteriores de cámara y vídeo sí pasan por ambas marcas. Esto acota el bloqueo a la inicialización de la fuente/dependencias del reloj AHB de pantalla. No prueba aún qué acceso o petición falla.

La dirección de x1 concuerda con el descriptor estático RVA `27678` del PE cargado en `BDAC6000`. Este contiene la base RCG física `0AF082E8` en `27698`, una tabla de tres configuraciones en `2BF10` y operaciones HAL en `2EC68`. El helper `2dd8` puede llamar a `2b34` para identificar la configuración heredada antes de activar dependencias. Esa ruta incluye votos de alimentación y una lectura HAL del RCG, además de selección de fuente y posible configuración dinámica.

El mapa actual ya cubre `0x0AA00000–0x0AFFFFFF` como MMIO, incluida esa dirección. No se amplía ese mapa ni se presupone que esto sea un fallo de traducción. En [Linux SM8550](https://raw.githubusercontent.com/torvalds/linux/master/drivers/clk/qcom/dispcc-sm8550.c), la fuente AHB usa el desplazamiento `0x82e8`; el probe también prepara runtime PM antes de acceder al controlador. Es contexto para investigar la secuencia, no prueba del estado de alimentación bajo esta UEFI.

En TWRP, boot conserva exactamente el hash v8. `reset_reason=NPON`, `reset_rwc=0`, sin ficheros en pstore. No aportan una dirección de excepción del intento UEFI.

## Cambio v9

Se mantienen las 45 marcas de v8 y se añaden 15 en las rutas de `2dd8/2b34`: `2e94`, `2b98`, `2ba4`, `2bc8`, `2bd8`, `2bf4`, `2c44`, `e49c`, `2e58`, `2eb8`, `2f08`, `2ca8`, `2cb8`, `2d10`, `2d24`. Cubren los votos de alimentación, detección HAL, selección de configuración/fuente y asociación del estado. `e49c` precede a la función HAL de lectura del RCG.

No se omite el reloj ni se cambia el resultado de una operación. La sección RX de trazas pasa de 12 a 16 KiB para alojar los 60 stubs; el FD sigue siendo de 3 MiB. Sigue siendo diagnóstico, no una solución funcional demostrada.

Pruebas: 3 pruebas Unicorn, con ejecución de los 60 stubs; argumentos de log, registros, flags, pila, LR y destinos verificados. PE/checksum/relocaciones correctos. Build Mu correcto, 56 imágenes verificadas. El empaquetado valida Samsung v4, gzip/DTB, AVB, tar y módulos exactos. Los módulos ajenos a ClockDxe conservan los hashes de v8.

ClockDxe SHA256: `1adfceba780276df023175286651a3399717586ddc58d627dcaa2b9c88a0280b`.

Boot SHA256: `2d69f50a8ff2c006948b9daded66824f44c3567165a2425f42e295c636a08ecf`.

Flasheo completado y lectura completa de los 96 MiB verificada: [registro](../artifacts/flashes/sm-x910-20261022T232935Z/record.json). Solo `boot` en la SM-X910 serie `<adb-serial>`; `backup_created: false`, reutilizando la imagen v8 cuyo hash coincidía exactamente con la partición antes de escribir. Tablet dejada en TWRP, sin reinicio automático.

## Próxima prueba

Reiniciar a sistema desde TWRP y grabar las últimas líneas. Interesan las marcas nuevas posteriores a `32a8`, en especial `2b98`, `2ba4`, `e49c`, `2bc8` y las siguientes. Tras detenerse o reiniciarse, regresar a TWRP. No se ha validado todavía el arranque desde UFS ni iPadOS.
