# v24: UniXNU nativo al arrancar, mantenimiento en la UEFI

La captura de v23 demuestra retorno al menú provisional y navegación con volumen. Power no confirmaba y cada cambio volvía a imprimir la lista. Esa interfaz ya no forma parte del BDS compilado en v24.

## Ruta de arranque

El BDS ejecuta X910UfsBoot con `X910-DISCOVER-ONLY`: conecta los tres bindings de almacenamiento UFS de v23 y retorna, sin informe GPT ni carga de otro sistema. Después inicia la aplicación nativa UniXNU del FV, con LoadOptions vacío para evitar su ConnectAll de modo firmware. UniXNU conserva su interfaz, redibujado, búsqueda de configuración y entradas de sistema; no se añade una imitación de su menú.

Al elegir Return to firmware, BDS abre el BootManagerMenuApp original de Mu. Sus opciones registradas contienen mantenimiento USB; la configuración de prueba UniXNU ya no duplica Mass Storage. El atajo de mantenimiento existente del firmware también se respeta si su flag fue establecido; no se considera probado físicamente.

La copia del menú UEFI en `gts9uPkg/Applications/NativeUefiMenu` conserva la interfaz/HII original. Omite ConnectAll y RefreshAllBootOption, y mantiene la consola heredada para no desconectar/reconectar drivers al cambiar de resolución. Las utilidades FV se cargan directamente, evitando el sondeo general y ReadyToBoot; las demás entradas conservan la ruta de arranque original. La copia base de Mu se mantiene compatible con Boot-Manager.patch del build; los includes FDF/DSC del árbol aislado seleccionan la copia de la placa.

## Power y navegación

La lista provisional solo aceptaba CR. UniXNU ya acepta CR, LF, espacio, SCAN_RIGHT y SCAN_SUSPEND para seleccionar. Ahora [NativeMenuKeys.h](../firmware/NativeMenuKeys.h) normaliza Right/Suspend a Enter en el menú UEFI, las confirmaciones UniXNU y el inicio manual de Mass Storage con escritura. Volumen, Escape y otros códigos permanecen iguales. Se registran scan/unicode reales en UniXNU y el menú UEFI para diagnosticar Power si la señal de esta tablet fuera distinta. No se afirma todavía que el botón físico esté validado.

La configuración nativa de reserva espera sin temporizador ni selección rotatoria cuando no hay payload. Conserva sus acciones de firmware/reinicio/apagado. La configuración externa elegida por UniXNU mantiene sus propias políticas. La configuración FAT de prueba local usa connect_all=false y solo sus acciones de prueba; no incluye un kernel ni una entrada ficticia iPadOS.

## Verificación

- Mu compila con 58 imágenes verificadas. El paquete verifica doce módulos exactos, incluido BootManagerMenuApp; comprueba que BDS contiene los marcadores nativos y no contiene el título de la lista provisional.
- [Pruebas de política](../tests/test_boot_policy.py), ASan/UBSan: descubrimiento antes de UniXNU, sin marcador de firmware, salida a menú UEFI original, atajo de mantenimiento, errores de descubrimiento/menú, selección exacta de drivers y normalización de teclas. La prueba del menú provisional se conserva como regresión histórica y no describe la ruta activa.
- Pruebas de mantenimiento/RO pasan: filtrado de LUNs, errores, cancelación, reentrada y permanencia de proxies ante fallo de limpieza. Se reconstruye el payload FAT local con el nuevo UniXNU y se verifica su contenido; no se instala en la tablet.
- [NativeBoot.h](../firmware/NativeBoot.h), [preparación reproducible](../tools/prepare_v24_native_menus.py). Se exportan Config.c, Menu.c y la cabecera de teclas en `artifacts/source/UniXNU-native-menu`, porque el árbol importado UniXNU no está seguido por Git.

Boot SHA256 `883a7a5ef81c7a136a494a74f8cede71f463445adb49a4207a4d211105bab2fa`.

Flasheada exclusivamente `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`, firmware `X910XXS5CYG1`. La lectura completa posterior de 96 MiB coincide con ese hash. Se reutilizó y verificó la imagen v23 existente, sin crear un nuevo backup; tablet dejada en TWRP. [Registro](../artifacts/flashes/sm-x910-20261023T183907Z/record.json).

Quedan por validar físicamente ambas interfaces y Power. El MSD sigue sin protocolo USB Function I/O demostrado; quitar la interfaz provisional no resuelve ese controlador. El objetivo directo sigue siendo iPadOS 17: aún faltan kernel/ADT X910, raíz Apple y destino ESP dedicado, por lo que el menú nativo puede indicar que no encuentra una entrada de arranque. No se escribe ninguna partición de sistema Apple ni GPT en esta iteración.

Para probar: TWRP → Reboot → System. Debe abrir UniXNU directamente. Probar volumen y pulsación corta de Power sobre Return to firmware para comprobar el menú original de la UEFI, y grabar el resultado. No seleccionar mantenimiento con escritura para esta comprobación.

Resultado recibido: UniXNU sí aparece, pero los logs pisan su framebuffer. El menú UEFI registra Power como `scan=80 unicode=0`. [v25 acepta ese código y conserva los logs en RAM mientras la interfaz usa la pantalla](uefi-v25-power-y-pantalla.md).
