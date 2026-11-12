# v20: informe UFS directo desde el firmware

## Resultado físico v19

Vídeo `5969809678773788335.mp4`, 18,92 s, enviado desde la carpeta local de Unigram, SHA256 `2f476e64cca675ea6a0678dce50044ef6fafbc000b5354b0c71de7c5e0f32440`. [Fotograma del gestor](../artifacts/diagnostics/20261023-v19/menu.png), [último fotograma](../artifacts/diagnostics/20261023-v19/end.png), [secuencia](../artifacts/diagnostics/20261023-v19/contact.png).

En el vídeo no se ve el anterior rechazo SMMU. Se imprime `Installed Fat filesystem` en dos handles; eso no identifica el medio ni confirma que sean ESP en UFS. Después de abrir BootManagerMenuApp se ejecutan más peticiones Clock y la última línea visible es `ssusb_phy_init_success lane: 0`, precedida por `retimer, platform: 80000`. No se atribuye la detención a una instrucción concreta ni se considera USB validado.

## Prueba directa

La v20 conserva UFS/Clock/SMMU de v19 y la exclusión temporal de RscDxe y del sondeo periódico. Sustituye el arranque automático del menú gráfico por el informe UFS ya incluido en el FV.

La biblioteca propia de BDS busca la opción cuyo nodo FV contiene el GUID exacto de X910UfsBoot. La carga directamente con `LoadImage`/`StartImage`, pasando la cadena exacta `X910-REPORT-ONLY`. No utiliza el recorrido de BootManagerMenuApp ni `EfiBootManagerBoot`, que en una opción normal señaliza PreReadyToBoot/ReadyToBoot. Si la aplicación falta o retorna error, se imprime el estado y se mantiene la pantalla, sin continuar por otras opciones.

El modo report-only de X910UfsBoot enumera exclusivamente medios UFS completos presentes, lee LBA1 y el último LBA, e imprime estado, firma GPT y CRC32 del bloque completo. A continuación indica `X910 UFS REPORT COMPLETE`, desactiva el watchdog UEFI de esa espera diagnóstica y conserva la pantalla. No carga imágenes EFI desde filesystems ni selecciona mantenimiento USB. La espera después del informe es deliberada.

Fuentes: [preparación BDS](../tools/prepare_v20_direct_report.py), [aplicación](../firmware/UfsBoot.c).

## Referencia de lectura TWRP

Se han leído únicamente los dos bloques indicados de cada uno de los seis discos UFS desde TWRP, validando serial, modelo y firmware; no hay escrituras ni se guardan copias de los bloques. [Metadatos y hashes](../artifacts/diagnostics/20261023-v19/twrp-lun-header-crcs.json).

| LUN | Disco | Último LBA | CRC32 LBA1 | CRC32 último LBA |
|---|---|---|---|---|
| 0 | sda | ee25fff | 619d5641 | baf6e4d0 |
| 1 | sdb | 13ff | f87241a1 | a5035cb0 |
| 2 | sdc | 13ff | 19ff647a | 448e796b |
| 3 | sdd | 1fff | 0b8ab5a8 | e6beb432 |
| 4 | sde | 27fff | 1ed643c9 | fef37b98 |
| 5 | sdf | 1fff | 843178b8 | 69057922 |

Comparar estos valores con la captura UEFI permitirá verificar esos doce bloques y las capacidades, no la integridad completa de los LUNs ni todos los CRC internos de GPT.

## Verificación y prueba

Compilación Mu y comprobación del paquete Samsung v4/AVB/gzip/DTB, módulos exactos, exclusión de los dos controladores y presencia del modo report-only en BDS y aplicación. Esta modificación del flujo de diagnóstico se verifica por compilación, inspección de código y empaquetado; la ejecución requiere la tablet. No hay cambios en los parches binarios de UFS/Clock.

Validación de entrega PASS. Boot SHA256 `d3d05718a3cdc56827f68f87ab8fc0871fdea24356e9059f36d3f37058185fe9`. Flasheada únicamente `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`; lectura completa de 96 MiB coincide. Se verificó y reutilizó la imagen v19 existente como copia exacta del boot anterior, sin crear otro backup. [Registro](../artifacts/flashes/sm-x910-20261023T171321Z/record.json). Tablet dejada en TWRP, sin reinicio automático.

Prueba física pendiente: reiniciar a sistema y grabar el informe. No seleccionar ninguna opción; el diagnóstico debería ejecutarse automáticamente y permanecer en pantalla. Si se queda antes de `X910 UFS REPORT COMPLETE`, grabar la última marca y dejarla después en TWRP. Menú normal, USB, RSC y arranque de iPadOS 17 siguen pendientes.

Resultado físico: el vídeo `5969809678773788353.mp4` alcanza el informe completo de seis LUNs, con capacidades y doce CRC de bloques GPT coincidentes con TWRP. [Registro de comparación](../artifacts/diagnostics/20261023-v20/verification.json). [Siguiente candidata USB RO](uefi-v21-usb-solo-lectura.md).
