# v23: conectar exclusivamente los drivers de almacenamiento UFS

## Resultado de v22

Vídeo `20261023_201123.mp4`, duración 10,303833 s, SHA256 `b72fe43b09239e9ada570faf3680e04f5ac16a15d6896358f0155dd21cb11261`. [Secuencia](../artifacts/diagnostics/20261023-v22/contact.png), [último fotograma](../artifacts/diagnostics/20261023-v22/end.png).

Se ve `X910 normal boot: automatic UFS loader`, `launch app=0 report=0`, `normal UFS path, report-only=0` y la instalación de dos filesystems FAT. Después aparece `UsbConfigPortTestSimulate` y llamadas Clock; los últimos mensajes son `retimer_platform: 80000` y `ssusb_phy_init_success lane: 0`. No se ve el retorno de descubrimiento UFS ni el menú en este vídeo. No se atribuye un reinicio al clip: no lo muestra. La tablet estaba después accesible en TWRP.

La conexión de v22 no aislaba correctamente los drivers: `CoreConnectSingleController` en Mu añade todos los DriverBinding restantes, incluso si se especifica una lista DriverImageHandle. Esa lista solo fija prioridad. Por tanto, cambiar NULL por una lista de imágenes tampoco habría garantizado aislar USB.

## Cambio

Se elimina ConnectController de la ruta UFS. [UfsStorageConnect.h](../firmware/UfsStorageConnect.h) busca DriverBinding cuya imagen LoadedImage/FilePath tiene exactamente el GUID FV de estos tres módulos:

| Driver | GUID FV |
|---|---|
| DiskIoDxe | 6B38F7B4-AD98-40E9-9093-ACA2B5A253C4 |
| PartitionDxe | 1FA1F39E-FEFF-4AAE-BD7B-38A070A3B609 |
| Fat | 961578FE-B6B7-44C3-AF35-6BC705CD2B1F |

Solo llama a sus Supported/Start, en cuatro pasadas limitadas: Disk I/O, particiones, Disk I/O en los nuevos hijos y FAT. Cada pasada vuelve a enumerar Block I/O para recoger los handles creados por la anterior. Solo considera dispositivos con prefijo UFS conocido y medio presente; PartitionDxe se aplica únicamente al medio completo con device path de un nodo. Los drivers ausentes o con identidad ambigua se rechazan antes de sondear discos. Se respetan Unsupported y Already Started; los demás errores se propagan. Cada entrada/retorno tiene marcadores para localizar la próxima detención.

Los binarios UFS, Clock, PartitionDxe y BDS no cambian respecto a v22. El arranque normal sigue intentando cargar UniXNU desde UFS; Mass Storage e informe GPT solo se ejecutan por selección manual. También se retira un UnloadImage redundante del cargador: CoreStartImage descarga automáticamente la aplicación que retorna.

## Verificación

Mu compila y valida 57 imágenes. [Pruebas](../tests/test_boot_policy.py) con ASan/UBSan: la política solo inicia UFS automáticamente; seleccionar sin Enter no inicia MSD; el conector solo llama a tres bindings exactos, excluye SD y medios ausentes, respeta las dependencias, recoge hijos nuevos y maneja reentrada, drivers ausentes/ambiguos y fallos de Start. Un cuarto binding USB en el mock provoca una aserción si se sondea; nunca se llama. Estas pruebas verifican la selección y el orden, no el comportamiento físico de los drivers.

```sh
python3 -m unittest discover -s tests -p 'test_boot_policy.py' -v
```

Empaquetado: once módulos comprobados byte a byte en el FV; contenedor Android v4, AVB NONE, boot de 96 MiB y tar Odin con solo boot.img. Boot SHA256 `a87353e02f6dc54a0a6ec79185f905c7cb72cebf9098d6958320971a6229b088`.

Flasheada solo `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`, referencia `X910XXS5CYG1`. La lectura posterior completa de 96 MiB coincide. Se reutilizó la imagen v22 existente tras verificar su coincidencia con boot, sin crear backup adicional. Tablet dejada en TWRP. [Registro](../artifacts/flashes/sm-x910-20261023T181952Z/record.json).

No se instala un sistema Apple ni se modifica el particionado. Kernel/ADT X910, payload iPadOS 17, ESP dedicada y RSC siguen pendientes. El fallo de USB Function I/O de Mass Storage se mantiene como trabajo del modo manual.

Para probar: TWRP → Reboot → System, grabar hasta la última pantalla sin elegir Mass Storage. Se esperan los marcadores `X910 storage: pass=...`, el resultado de la búsqueda del cargador y, si retorna, el menú.

Resultado recibido: retorna al menú provisional y volumen funciona, pero Power no confirma. El usuario solicita usar las interfaces existentes. [v24 arranca el gestor nativo UniXNU y devuelve el mantenimiento al menú original de la UEFI](uefi-v24-menus-nativos.md).
