# v8: identificar la dependencia de reloj que bloquea ClockDxe

## Evidencia de v7

Vídeo del usuario: `C:/Users/agcar/Downloads/temp/20261023_012004.mp4`, duración 4,848 s. Fotograma a 4 s: `../artifacts/diagnostics/20261023-v7/late.png`. Última marca visible: `X910 CLK > c4f0 #0x5528`. Los constructores y las fases anteriores de inicialización sí producen trazas.

Esto acota el fallo al intervalo entre la consulta `ClockDCDEnableDependencies` y la marca `c53c`. No demuestra que la consulta se bloquee: entre ambas marcas también está el bucle que busca y activa cada dependencia. No se observa todavía la sonda posterior a ClockDxe ni se valida UFS.

En el binario de referencia, `5528` salta a `bff4`, que compara el nombre de propiedad y devuelve su tabla. La propiedad pedida en `c4f0` apunta a `2e448`. Contiene, en orden:

- `gcc_camera_xo_clk`
- `gcc_camera_ahb_clk`
- `gcc_video_xo_clk`
- `gcc_video_ahb_clk`
- `disp_cc_mdss_rscc_ahb_clk`

La lista procede del análisis estático; todavía no sabemos qué entrada alcanza la tablet.

## Cambio y validación

v8 mantiene los 36 puntos anteriores y añade nueve: `c510`, `c524`, `c578`, `31d4`, `32a8`, `32cc`, `4f24`, `4f38`, `4bf4`. Las búsquedas `c510/c578` imprimen el nombre ASCII; las demás trazas imprimen los valores originales de x0/x1. En `c524`, x1 es el identificador de reloj que recibirá el código de activación. Las marcas interiores distinguen bloqueo en exclusión mutua, dependencias y activación del hardware.

Cada stub guarda/restaura x0–x18, LR, NZCV y SP; conserva el destino original y su continuación. No se elimina ninguna dependencia ni se simula éxito. Es diagnóstico adicional, todavía no una solución funcional. Añade tiempo de salida de consola y puede afectar a los tiempos del arranque.

Pruebas Unicorn: 3 pruebas con los 45 stubs ejecutados, comprobando argumentos de log, registros, flags, pila y destino de llamada; todas pasan. Cabecera PE, checksum y relocaciones verificados. Compilación Mu correcta: 56 imágenes verificadas. Empaquetado verifica inclusión de los módulos, gzip/DTB, Samsung v4, AVB y tar Odin.

ClockDxe v8 SHA256: `a75caf8d308e5e8ded70d480e992716a6e5c60f000daeb09eca58a6ac344cb50`.

Boot v8 SHA256: `44b8e9937747f7b2d8d59b581cdd190d7bbcaba88013c9681bd6cf0992500fe3`.

## Prueba siguiente

Reiniciar a sistema desde TWRP y grabar las últimas líneas, especialmente `c510 ... name=`, `c524 ... x1=` y las marcas posteriores. Si vuelve a bloquearse, regresar a TWRP para continuar. El objetivo inmediato sigue siendo completar ClockDxe y recuperar UFS; esta imagen no incluye un kernel XNU ni un sistema iPadOS 17 para SM-X910.

El flasheo y su lectura completa se registran por separado en `artifacts/flashes/`. Se reutiliza el archivo v7 existente cuando su hash coincide con el boot instalado, sin crear otra copia de seguridad, según la instrucción del usuario.

Flasheo completado en SM-X910, serie `<adb-serial>`: [registro](../artifacts/flashes/sm-x910-20261022T232436Z/record.json). El hash de lectura completa de los 96 MiB coincide con el boot v8 indicado arriba. `backup_created: false`; se utilizó la imagen v7 ya existente como copia exacta del estado anterior. Solo se escribió `/dev/block/by-name/boot` → `/dev/block/sda21`. Tablet dejada en TWRP, sin reinicio automático; falta la prueba de arranque del usuario.
