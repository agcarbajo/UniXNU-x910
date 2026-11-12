# v21: exposición USB de LUNs en solo lectura

## Resultado físico v20

Vídeo `5969809678773788353.mp4`, 18,30 s, SHA256 `e6f8f51b810a00098c1c902877730d9af31b9f06f6a6b4677616c7ea0e692915`. [Informe ampliado](../artifacts/diagnostics/20261023-v20/report-detail.png), [comparación registrada](../artifacts/diagnostics/20261023-v20/verification.json).

Aparece `X910 UFS REPORT COMPLETE`, con seis LUNs presentes y lecturas primarias/de respaldo `Success`, firma `EFI PART`. Los doce CRC32 transcritos visualmente del fotograma coinciden con los obtenidos independientemente desde TWRP. También coinciden los tamaños de bloque y los últimos LBAs. Se verifica la lectura de esos doce bloques, no toda la superficie de los discos ni el arranque de un sistema operativo. La permanencia del informe en pantalla era deliberada.

## Aplicación USB de diagnóstico

La v21 conserva los binarios UFS y Clock de v20. Añade una aplicación FV independiente `X910MassStorageReadOnly`, GUID `31CA2BD5-5EC4-46A3-AAD4-AA21A445E4F8`, y BDS la inicia directamente con `LoadImage`/`StartImage`. Evita el recorrido del menú y sus conexiones generales. La opción habitual de mantenimiento con escritura conserva su selección y pulsación de inicio; no es la aplicación que arranca esta candidata.

La aplicación de prueba:

- Busca LUNs 0..7 y asigna únicamente medios UFS completos presentes, con slots USB densos. Los seis LUNs detectados deben ocupar USB LUN0..5.
- Entrega al controlador MSD proxies Block I/O, con copias de Media marcadas ReadOnly y función WriteBlocks que devuelve siempre `EFI_WRITE_PROTECTED`, sin llamar al controlador UFS. La protección no depende solo del bit anunciado al host.
- Propaga las lecturas y sus estados, actualiza los metadatos ante cambios de medio manteniendo ReadOnly, y no envía flush al origen porque no admite escrituras pendientes.
- Inicia el dispositivo automáticamente sin exigir entrada de teclado. Conserva los mensajes de entrada/retorno de StartDevice y el manejo de errores/eventos.
- Conserva la imagen de la aplicación cargada si retorna o falla. Es necesario porque una asignación no limpiada puede seguir apuntando a proxies estáticos dentro de esa imagen; no se libera esa memoria.

Fuentes: [proxy](../firmware/ReadOnlyBlockIo.h), [aplicación común](../firmware/MassStorage.c), [variante RO](../firmware/MassStorageReadOnly.c), [preparación](../tools/prepare_v21_readonly_usb.py).

## Verificación

El proxy real se compila y ejecuta con las cabeceras UEFI de Mu y ABI de host: diecisiete intentos de escritura quedan bloqueados, ninguna escritura/flush llega al origen, y lecturas, errores, reset y cambios de medio conservan su semántica. [Prueba C](../tests/readonly_block_io.c).

Las pruebas de integración compilan el C real de asignación/lifecycle contra un mock UEFI con AddressSanitizer y UndefinedBehaviorSanitizer. Comprueban seis proxies RO entregados al MSD, arranque automático sin ConIn, fallos de asignación/eventos/parada, persistencia de protección y reentrada. La prueba anterior de mantenimiento con escritura sigue pasando, incluyendo LUNs dispersos, filtrado de particiones, capacidad y cancelación. [Prueba RO](../tests/test_mass_storage_readonly.py), [prueba de mantenimiento](../tests/test_mass_storage.py).

La ejecución del proxy real se reconstruye con:

```sh
gcc -std=c11 -fshort-wchar -Wall -Wextra -Werror \
  -I /home/agcar/unixnu-gts9u-20261022/Mu_Basecore/MdePkg/Include \
  -I /home/agcar/unixnu-gts9u-20261022/Mu_Basecore/MdePkg/Include/X64 \
  -I firmware tests/readonly_block_io.c -o /tmp/x910-readonly-block-io-test
/tmp/x910-readonly-block-io-test
python3 -m unittest discover -s tests -p 'test_mass_storage*.py' -v
```

## Prueba física

Mu compila con 57 imágenes verificadas; paquete y validación de entrega PASS, once módulos exactos. Boot SHA256 `a44935e311845877b067632c7555ba3a8ac12a5a08bdd576b4e8f027e7b3b8d9`. Flasheada únicamente `boot` → `/dev/block/sda21`, SM-X910 `<adb-serial>`, firmware `X910XXS5CYG1`; lectura completa de 96 MiB coincide. Se verificó y reutilizó la imagen v20 existente, sin crear otro backup. [Registro](../artifacts/flashes/sm-x910-20261023T173315Z/record.json). Tablet dejada en TWRP, sin reinicio automático.

Resultado recibido: se asignan los seis LUNs, pero StartDevice devuelve Not Found porque falta USB Function I/O. No hay enumeración USB demostrada. La [v22](uefi-v22-arranque-normal.md) restaura el arranque UFS por defecto y deja Mass Storage manual. También corrige la permanencia de los proxies tras error de limpieza: omitir UnloadImage explícito no bastaba, pues CoreStartImage descarga automáticamente las aplicaciones que retornan.
