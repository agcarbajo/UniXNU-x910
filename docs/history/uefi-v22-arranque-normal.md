# v22: arranque normal desde UFS y mantenimiento manual

El objetivo principal sigue siendo iPadOS 17. La exposición de todos los LUNs corresponde al modo Mass Storage, no al arranque normal.

## Resultado de la v21

El vídeo `5969809678773788374.mp4` muestra seis asignaciones LU0..5 a USB LUN0..5. `StartDevice` devuelve `Not Found`: falta el protocolo USB Function I/O. No demuestra enumeración USB ni acceso desde Windows. [Último fotograma](../artifacts/diagnostics/20261023-v21/end.png).

El driver `UsbfnDwc3Dxe` de QRD8550 tiene un DriverBinding; su Supported abre el protocolo `e722b03f-b250-42ce-8ebd-5bd51812d037` y acepta core <=3 y modo 4 (offsets 0x88/0x8c). El próximo trabajo de Mass Storage es comprobar y conectar ese driver a un controlador compatible. No se han modificado esos campos opacos ni los binarios USB. Este problema queda separado de la ruta normal de arranque.

## Comportamiento de la v22

1. BDS ejecuta `X910UfsBoot` con `X910-NORMAL-BOOT`, sin iniciar aplicaciones MSD.
2. Conecta recursivamente solo los handles Block I/O de medios UFS completos presentes, para descubrir particiones/FAT. Evita la conexión general de todos los controladores que antes alcanzaba USB/PHY.
3. Busca exclusivamente en filesystems UFS `\EFI\UniXNU\UniXNU.efi` y después `\EFI\BOOT\BOOTAA64.EFI`. Ejecuta la EFI encontrada.
4. Si no hay cargador o retorna, presenta el estado y un menú manual: reintentar UFS, abrir UniXNU del FV, Mass Storage RO, mantenimiento USB con escritura e informe UFS. El informe de LUNs/GPT deja de ejecutarse automáticamente.
5. Flechas/volumen seleccionan y Enter/Power ejecuta; los dígitos 1..5 solo seleccionan. No hay temporizador que entre en MSD. La entrada de consola requiere prueba física; si no existe, se indica y espera.

El UniXNU del FV se inicia como aplicación, sin el marcador `unixnu:firmware` que ejecutaría ConnectAll antes de leer su configuración. Una configuración externa de UniXNU conserva sus propias políticas y puede cargar drivers adicionales.

Se corrige además la duración de los proxies RO: CoreStartImage descarga automáticamente las aplicaciones que retornan. Quitar solamente UnloadImage explícito, como hacía v21, no bastaba. Ahora la envoltura RO mantiene la aplicación ejecutándose si falló la limpieza y quedan asignaciones; no devuelve memoria que el MSD todavía pueda referenciar. Si limpia todos los slots puede retornar normalmente. Las imágenes que retornan se cargan de nuevo en cada selección, porque sus handles ya no son válidos.

Fuentes: [política BDS](../firmware/NormalBoot.h), [arranque UFS](../firmware/UfsBoot.c), [envoltura RO](../firmware/MassStorageReadOnly.c), [preparación](../tools/prepare_v22_normal_boot.py).

## Validación y alcance

Mu: 57 imágenes verificadas. La [prueba de política BDS](../tests/normal_boot_policy.c), ejecutada con ASan/UBSan, comprueba que el único inicio automático es UFS, que seleccionar sin Enter nunca inicia MSD, que cada selección abre solo su FV y que el informe recibe su modo explícito. Las pruebas C reales de mantenimiento y RO pasan, incluyendo errores, reentrada y la nueva espera que conserva proxies vivos. El paquete valida once módulos exactos, contenedor Android v4/AVB NONE de 96 MiB y tar Odin con solo boot.img.

No se instala una raíz Apple ni se crea una ESP en esta iteración. No hay todavía kernel/ADT X910 ni userland iPadOS 17 preparados; esta candidata prepara la ruta de arranque y no equivale a un port funcional. La [preparación de UFS](ufs-ipados-macos.md) sigue pendiente. El menú normal, el descubrimiento de filesystems y la carga EFI requieren prueba física; RSC continúa excluido.

Boot SHA256: `7a5b4f485b8d5ecf22626541238866fd98bc74e7ef195bc9cc673dad65db4f3c`.

Flasheada exclusivamente `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`, referencia `X910XXS5CYG1`. La lectura posterior completa de 96 MiB coincide con el hash anterior. Se verificó y reutilizó la imagen v21 ya existente, sin crear otro backup; tablet dejada en TWRP. [Registro](../artifacts/flashes/sm-x910-20261023T180634Z/record.json).

Para probar: reiniciar desde TWRP a System y grabar hasta la última pantalla. Debe aparecer `X910 normal boot: automatic UFS loader`, seguido de los resultados de descubrimiento UFS y carga de EFI o el menú. No seleccionar Mass Storage para esta prueba.

Resultado recibido: se descubren dos FAT y después se entra en USB/PHY sin ver más progreso en el vídeo. La conexión UFS de esta versión también sondeaba bindings ajenos. [v23 sustituye ConnectController por tres bindings de almacenamiento explícitos](uefi-v23-solo-almacenamiento.md).
