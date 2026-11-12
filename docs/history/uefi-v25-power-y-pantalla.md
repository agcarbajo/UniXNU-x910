# v25: Power real de X910 y menús sin logs encima

El usuario confirma en v24 que UniXNU aparece brevemente y los logs lo borran. Power tampoco confirma en el menú nativo UEFI, donde se registra `X910 native UEFI key: scan=80 unicode=0`. Este código es hexadecimal: Power real en esta tablet es 0x80, no los códigos Right/Suspend que aceptábamos.

## Cambios

[NativeMenuKeys.h](../firmware/NativeMenuKeys.h) acepta ahora 0x80 como Enter. Se sincroniza con UniXNU, menú UEFI y la confirmación de inicio de mantenimiento USB. No modifica volumen ni Escape.

FrameBufferSerialPortLib dibujaba los diagnósticos directamente en la misma memoria que usa la interfaz gráfica. UniXNULog imprime después de dibujar el menú, y el renderer de depuración incluso puede limpiar todo el framebuffer al alcanzar su última línea. Los binarios Qualcomm también alcanzan este sink: PlatformPeiLib/ShimLoader exporta `SerialPort Lib`, cuya función Write es SerialPortWrite.

Se conserva esa salida de diagnóstico en el búfer RAM existente y se evita dibujar sobre los menús. [FrameBufferUiControl.h](../firmware/FrameBufferUiControl.h) usa un bit del campo Reserved de la cabecera FBLG versión 1, compartido por todas las copias enlazadas de la librería. BDS lo activa antes de StartImage de UniXNU o del menú UEFI y restaura el estado anterior al retornar; también lo limpia al entrar en BeforeConsole para no heredar un estado de interfaz de un arranque anterior.

SerialPortWrite sigue copiando cada byte a RAM antes de comprobar ese bit. Mientras la interfaz tiene la pantalla, retorna sin buscar, dibujar, limpiar ni hacer mantenimiento de caché del framebuffer. La salida normal ConOut y el GOP de los menús siguen disponibles. No cambia el protocolo de botones ni se suprimen fallos del hardware.

El búfer de 32 KiB en `0xA7605000` ya estaba reservado como RtData en MemoryMapLib. Sus PCD se habilitan independientemente de ENABLE_AUTONOMOUS_RECOVERY, que permanece desactivado. No se cambia el mapa de memoria ni se activa el driver de recuperación automática. Es un log en RAM, no un archivo garantizado entre reinicios.

## Verificación

Mu compila y valida 58 imágenes. Doce módulos se comprueban byte a byte en el FV. UFS y Clock nativos conservan sus hashes; los módulos fuente que enlazan SerialPortLib cambian al incorporar el nuevo sink y los PCD del log. El payload FAT local se reconstruye con el nuevo UniXNU; no se instala en UFS.

Las pruebas con ASan/UBSan pasan:

- [Teclas y política](../tests/test_boot_policy.py): 0x80, Right y Suspend se convierten en Enter, volumen y los demás códigos quedan iguales; la propiedad de pantalla se adquiere y restaura alrededor de las aplicaciones nativas.
- [Sink real](../tests/test_framebuffer_ui.py): compila las funciones SerialPortWrite y MirrorToPersistentLog del árbol real con la cabecera de control. Mientras la interfaz es propietaria no hay búsqueda/pintado/flush del framebuffer ni cambios de interrupciones, pero todos los bytes llegan al ring, incluido su wrap. Se comprueban reentrada, restauración, escritura vacía, bits ajenos de la cabecera y log deshabilitado.
- Mantenimiento y proxies RO: filtrado, cancelación, errores, reentrada y conservación de referencias siguen pasando.

```sh
python3 -m unittest discover -s tests -p 'test_boot_policy.py' -v
python3 -m unittest discover -s tests -p 'test_framebuffer_ui.py' -v
python3 -m unittest discover -s tests -p 'test_mass_storage*.py' -v
```

[Preparación](../tools/prepare_v25_power_quiet_ui.py). La fuente completa del sink y su cabecera se exportan en `artifacts/source/FrameBufferSerialPortLib`; los cambios de integración quedan también en los parches exportados.

Boot SHA256 `bee125fef83d6e722254a83e23aeb940e706dc326809eea04025a7ab5dacbe58`.

Flasheada solo `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`, firmware `X910XXS5CYG1`. La lectura completa posterior de 96 MiB coincide. Se verificó y reutilizó la imagen v24 existente, sin crear otro backup; tablet dejada en TWRP. [Registro](../artifacts/flashes/sm-x910-20261023T185556Z/record.json).

Prueba física pendiente: TWRP → Reboot → System. Dejar UniXNU visible unos segundos, navegar con volumen y pulsar Power brevemente sobre Return to firmware. El menú original UEFI debe mantenerse visible y aceptar Power. Esta iteración comprueba interfaz y botones; kernel/ADT X910, raíz iPadOS 17 y USB Function I/O siguen pendientes.

Resultado recibido: el usuario confirma que ambos menús se mantienen y Power funciona. [v26 elimina las trazas repetitivas de almacenamiento](uefi-v26-storage-sin-trazas.md), conservando errores útiles.
