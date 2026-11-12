# Prueba de transición de DarwinBoot en X910

24 de octubre de 2026. Se ha instalado una prueba ejecutable desde el menú nativo, con el ADT X910 medido, para verificar la transición que precede a XNU. **El payload es un Mach-O sintético propio, no un kernel XNU compilado ni iPadOS.**

La prueba anterior era una aplicación EFI que reservaba/liberaba memoria y guardaba un informe antes de salir de los servicios UEFI. Esta prueba utiliza el protocolo de carga de DarwinBoot, sus segmentos Mach-O, boot_args y ADT, y ejecuta código **después de ExitBootServices**, con pila propia dentro de la ventana de memoria que reserva el cargador. No usa servicios de firmware ni almacenamiento después de esa transición.

**Validación física recibida:** el propietario envió una fotografía con los cuatro PASS y confirmó regreso a TWRP. La ventana asignada fue `0x88ba04000`, boot_args `0x88ba18000`, frecuencia `0x124f800` (19,2 MHz). Se conserva la foto y su hash en `artifacts/handoff-probe/physical-20261024/`. Quedan comprobadas la ejecución del payload en RAM alta, el framebuffer posterior a ExitBootServices y las condiciones de entrada. Sigue sin ejecutarse un kernel XNU ni userland iPadOS.

## Qué comprobar en la tablet

El menú nativo muestra **Galaxy Tab S9 Ultra - DarwinBoot handoff test**, con la entrada **Test DarwinBoot entry - NOT XNU or iPadOS** seleccionada. No se ejecuta automáticamente; Power inicia la prueba. El resultado esperado es una pantalla estable con:

- `PASS: EXECUTING AFTER EXITBOOTSERVICES`
- `PASS: EL1 - MMU AND CACHES OFF`
- `PASS: 512 MIB WINDOW AND X910 ADT`
- `PASS: ARCHITECTURAL COUNTER ADVANCES`

También muestra las direcciones de la ventana y boot_args, la frecuencia del contador y un contador vivo. En la X910 se exige el framebuffer medido `0xb8000000`, 2960 × 1848, stride 11840 bytes y 32 bits por píxel. Se comprueban límites del ADT y boot_args dentro de la ventana, versión/revisión del ABI, nodos esenciales del ADT, CPU0 Cortex-A510 y contador de 19,2 MHz.

Fotografiar el resultado y volver manualmente a TWRP. La prueba permanece en pantalla: después de ExitBootServices no quedan los botones/menú de UEFI. No guarda un segundo informe en disco. Un retorno al menú, error, barra verde sin pantalla propia o reinicio constituyen resultados distintos y deben documentarse. La barra verde pertenece al trampolín DarwinEnter; por sí sola no demuestra ejecución del payload.

## Cambios en la tablet

Solo se escribieron y verificaron por SHA-256:

- `EFI/UniXNU/X910/handoff-probe.macho`, SHA-256 `30b74ca110747da3c46e1d95e53025c667ce16c97b719ce13fb71f8f73f76b02`.
- `EFI/UniXNU/X910/handoff-probe.macho.adt`, SHA-256 `202fe4346acdf88307a26622bd69eb1f5744ad653513a23d83bdfbd1162ea792`.
- `EFI/UniXNU/unixnu.toml`, SHA-256 `06a965c82656848607f7c7854ca714a612e319924a17839cbd9c33463736dad9`.

La configuración inicia explícitamente DarwinBoot del FV con GUID `1B64AF87-8415-4B57-9B16-680D70913B9F`; no depende de que el despachador haya arrancado previamente un UEFI_DRIVER. La UEFI v26, su boot.img, GPT, linuxroot y Android userdata se conservan. Se validaron identidad de tablet/firmware, geometría de ESP, hash del array GPT y hash de boot antes del despliegue.

Todo el acceso a la tablet se hizo por `ssh agcar@msi-arturo`; los archivos persistentes y registros están aquí. Registro: `artifacts/handoff-probe/deploy-20261024T012039Z/record.json`, actualizado con la validación física. Tras la fotografía se comprobó que ADB vuelve a indicar recovery en el MSI. No se ha solicitado otro reinicio ni modificado boot durante la preparación del compilador.

## Validación en QEMU y sus límites

La integración pasó en QEMU AArch64/GICv3 con 2 GiB de RAM, cargando UniXNU, DarwinBoot, el Mach-O y el ADT X910. Se observaron los cuatro PASS, el contador y la salida posterior a ExitBootServices en `artifacts/handoff-probe/qemu/serial.log`.

Primero se probó el binario DarwinBoot de v26 sin cambios. Antes de llamar a ExitBootServices, su biblioteca de depuración Samsung escribió gráficos usando la dirección física propia de X910; en QEMU esa dirección ocupaba memoria con protección y causó Data Abort. No era evidencia de un fallo de transición en la tablet. El registro y la traza se conservan bajo `artifacts/handoff-probe/portable-loader/native-debug-failure-*`.

Para QEMU se compiló el mismo código de DarwinBoot con UefiDebugLibStdErr en vez del registro gráfico Samsung. Los 148 bytes completos de DarwinEnter son idénticos a v26, SHA-256 `2ce57cfcc58acdf9ff7ebc8071cd1c3a873bb9b8f2fdbfb0de922ed9b4217463`. Esa variante portable se usa solo en QEMU y **no se instaló en la tablet**. La pantalla y la ejecución en RAM alta de Samsung aún deben probarse físicamente. La variante QEMU del payload usa PL011 para comunicar el resultado y acepta su frecuencia de contador; la variante X910 no accede a PL011 y exige la frecuencia medida.

## Fuentes, reconstrucción y avance de la compilación

Código: `firmware/HandoffProbe/`; constructor `tools/build_handoff_probe.py`; prueba `tools/test_handoff_qemu.py`; despliegue `tools/deploy_handoff_probe.py`. El constructor compila ARM64 freestanding con LLVM 22 y empaqueta explícitamente un Mach-O de prueba con LC_UNIXTHREAD, siguiendo el formato que valida DarwinBoot. Reutiliza el ABI BootArgs.h y la fuente tipográfica con su licencia conservada en DiagFont.h del checkout fijado.

El workspace se montó en WSL en `/mnt/x910-ipados` mediante un bind mount para evitar espacios en las rutas de compilación. Los archivos siguen físicamente en este proyecto de Windows; no se copian al MSI. Reconstrucción:

```powershell
wsl -d Ubuntu -- /home/agcar/.local/bin/python3.12 /mnt/x910-ipados/tools/build_handoff_probe.py
wsl -d Ubuntu -- bash /mnt/x910-ipados/tools/build_darwinboot_portable.sh
wsl -d Ubuntu -- /home/agcar/.local/bin/python3.12 /mnt/x910-ipados/tools/build_handoff_probe.py --qemu
wsl -d Ubuntu -- /home/agcar/.local/bin/python3.12 /mnt/x910-ipados/tools/test_handoff_qemu.py
```

El test QEMU exige el manifiesto de comparación del trampolín junto al loader portable; tras una reconstrucción nueva se debe volver a verificar esa comparación antes de actualizar el manifiesto.

Se descargó el XNU exacto `xnu-10063.141.1`, commit `d8b80295118ef25ac3a784134bcf95cd8e88109f`, a `artifacts/xnu-linux/xnu-original`. También se obtuvo el SDK público de Theos en commit `0222fd5413cf4b9af096f37b4621afa2688572f7`: su SDK más reciente es **iPhoneOS16.5.sdk**, no un SDK 17 cualificado. Las fuentes XNU son las de Darwin 23/iPadOS 17; todavía no se han compilado. Se inicializaron ArmCpu y NativePrelink a los commits fijados por el checkout UniXNU. No hay binarios publicados en releases de UniXNU/UniXNU-sheng que sustituyan ese paso.

La ruta Linux de HackiOS aporta herramientas de host, wrappers y compatibilidad de clang, pero necesita adaptación a XNU 10063 y revisión de sus encabezados/ABI. No se ha aplicado su parche de dispositivo redwood ni se ha reutilizado su kernel iOS 16. El siguiente paso tras observar la transición física es completar esa cadena de compilación y el kernel/prelink X910; esta prueba no resuelve almacenamiento de XNU, GPU, arranque de userland ni volúmenes Apple.
