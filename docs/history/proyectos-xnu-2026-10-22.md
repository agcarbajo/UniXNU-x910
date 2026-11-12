# Proyectos XNU recientes y utilidad para la Galaxy Tab S9 Ultra

Revisión: **22 de octubre de 2026**. Objetivo: iPadOS con buen rendimiento y soporte de hardware en **SM-X910/SM8550-AC/Adreno 740**; macOS después. Se han inspeccionado repositorios y código, no solo vídeos. Los estados de hardware de otros proyectos son los que documentan sus autores: no son pruebas realizadas en esta Tab.

Las versiones completas están fijadas en [sources-2026-10-22.json](sources-2026-10-22.json). Las fechas de commit son las declaradas por Git, no una certificación independiente de la fecha de publicación. La revisión cubre las familias principales localizadas y los ports relevantes; no presupone que todos los forks recientes sean ports funcionales.

## Decisión

**Mantener UniXNU/sheng como base de iPadOS.** Es la coincidencia más cercana: SM8550 y A740, raíz UFS y stack Metal nativo. **HackiOS pasa a ser referencia prioritaria para táctil Goodix, comunicaciones Qualcomm, audio y herramientas de diagnóstico. Snapintosh/q1n1 pasa a ser referencia principal para la investigación macOS.**

No se han mezclado sus kernels o controladores en la candidata UEFI. Se han separado tres arquitecturas:

| Familia | Ejecución | Consecuencia |
|---|---|---|
| UniXNU/sheng | XNU fuente adaptado a 4 KiB + drivers nativos de placa | Encaja con SM8550/A740 y la prioridad de rendimiento |
| HackiOS | XNU 8796/iOS 16.5 modificado + replacements de drivers y librerías propias | Mucho código reutilizable, pero ABI de otro kernel/OS y hardware redwood |
| Snapintosh | Kernelcache macOS 27 con monitor EL2, contratos SPTM/TXM y shadow paging | Ruta real de investigación macOS; necesita capacidades CPU/EL2 y un port de backend completo |

## Inventario y estado comprobable

| Proyecto / versión inspeccionada | Estado que documenta | Qué nos sirve |
|---|---|---|
| [UniXNU](https://github.com/UniXNU/UniXNU) `82dd277` + [sheng](https://github.com/UniXNU/UniXNU-sheng) `d92e799` | iPadOS 17.7.11, escritorio, táctil, UFS y Metal A740 en Pad 6S Pro; Wi-Fi/audio/cámaras aún sin soporte allí | Base de kernel/payload/firmware, NativeUfs, NativeAdreno/NativeMetal y handoff GOP |
| [HackiOS kernel](https://github.com/oosexgang/hackios-xnu-kernel) `8e61187` | Código público: XNU 8796.121.2, loader/UEFI/QEMU, drivers redwood. El README informa GUI, GL A642L, Wi-Fi WCN6750, audio/cámara | Goodix GT9916, GLINK/SMEM/QRTR/QMI, LinuxKPI y laboratorio en Linux |
| [HackiOS userland](https://github.com/oosexgang/hackios-xnu-userland) `906425b` | Init, inyección en procesos, imagen APFS, Mesa, frontend AIR en desarrollo | Herramientas APFS/jobs, instrumentación y pruebas diferenciales de shaders |
| [Snapintosh](https://github.com/Acelogic/Snapintosh) `28663c3` | Publicación reciente: macOS 27/26A428 en ASUS A16, GPU Adreno X2-90; NVMe. Audio/cámaras/BT/suspend no soportados | Contratos macOS, AuxKC/IOGPU, compilador AIR→NIR→IR3 y caché de pipelines |
| [q1n1](https://github.com/Acelogic/q1n1) `b72bace` | Aplicación UEFI y proxy EL2 para A16, USB propio después de ExitBootServices | Método de depuración, lectura/transferencia y ciclos rápidos; necesita port USB/placa X910 |
| [ios-sweet](https://github.com/dipa-studio/ios-sweet) `425b251` | README fecha 18/10: iOS 16.7.16 en SM7150, GUI/táctil/botones/UFS; CPU rendering | GENI I²C y Goodix, ejemplo de bring-up, lectura de logs, extracción de raíz |
| [ios-topaz](https://github.com/MakrSas/ios-topaz/tree/topaz) `89451b8` | README fecha 20/10: GUI, táctil y Wi-Fi en SM6225; render CPU en el repo. Distingue GPU externa aún no incorporada | Ejemplo de ABL v4 que no pasa la ramdisk y payload dentro del kernel; secuencia Qualcomm de Wi-Fi |
| [UniXNU-qemu](https://github.com/xVanTuring/UniXNU-qemu) `97b75b1` | iPadOS 17 GUI/Settings; backend Metal que envía trabajo al GPU del Mac por memoria compartida | Laboratorio de userland, trust/OS/SystemOS/Data y frontend Metal antes de disponer de tablet |
| [UniXNU-droidvm](https://github.com/Droid-VM/UniXNU-droidvm/tree/wip/hackintosh) `bf7fc44` | iPadOS 17 en crosvm/Gunyah sobre SM8650/SM8850; GUI, Data y input virtio; sin GPU en el guest | Contratos de persistencia e input. No valida UFS/panel/A740 nativos |
| [UniXNU-guacamole](https://github.com/wochgn/UniXNU-guacamole) | Catálogo UniXNU registra iOS 16.7.16 en SM8150 con DarwinBoot; GPU bloqueada | Prueba de integración de kernel derivado de ios-sweet con el boot manager UniXNU |
| [UniXNU-giulia](https://github.com/jasper2863/UniXNU-giulia) y [Ace5](https://github.com/tycykp/UniXNU-OnePlus-Ace5) | UFS/HFSX/launchd y USB CDC; una rama llega a Hello/Setup. No equivalen a escritorio con hardware completo | Registro USB y bring-up de un Qualcomm reciente |
| [Samsung q2q](https://github.com/agcarbajo/UniXNU-q2q), [gta4l](https://github.com/NoNameBuilder/UniXNU-gta4l) | Según catálogo: q2q es harness fuente; gta4l compila firmware/ADT, sin boot UniXNU demostrado | Referencia organizativa Samsung; no evidencia de un iPadOS ya funcional sin fastboot |

El [catálogo de dispositivos](https://unixnu.com/devices/) registra también fuxi y vermeer (SM8550), nabu, pipa y otras incorporaciones. La semejanza de SoC no convierte sus entradas en soporte para X910. Se ha conservado su documentación local, pero no se ha auditado cada fork ni ejecutado sus imágenes.

## HackiOS: piezas concretas

### Goodix: la coincidencia más útil

`xnu/files/bsd/dev/redwood_goodix.c` implementa el **GT9916 Berlin-D**: lectura de versión e información del IC, descubrimiento de la dirección del reporte, checksums, contactos y secuencias DOWN/MOVE/UP. Es una referencia mucho más cercana al táctil X910 que el Novatek de sheng.

La diferencia es decisiva: redwood usa **SPI/GENI o bitbang**, y la Tab usa **I²C4, dirección 0x5d**, IRQ TLMM25 y reset TLMM24. El DT X910 indica L14B/L12B y transformación de ejes. Plan de adaptación:

1. Usar transporte GENI I²C del hardware X910 y su driver Linux validado para alimentación, reset y firmware.
2. Separar del código HackiOS el protocolo Berlin-D y sus checksums; no copiar sus pines, motores SPI ni RPMh del SM7325.
3. Comparar versión/IC-info/formato de reporte con el firmware Samsung antes de asumir compatibilidad exacta.
4. Alimentar NativeHidInput de UniXNU con IDs, contacto, presión si existe y liberaciones correctas. Ensayar cancelación, varios dedos, rotación y borde de gestos.

`ios-sweet/xnu/patches/0060-*`, `0062-*` y `0063-*` aportan GENI I²C y empaquetado de lecturas, pero su Goodix GT9896 no es el mismo protocolo. También merece comparar el GENI I²C de `Snapintosh/drivers/snap-i2c-hid/`; su contrato HID-over-I²C no se debe atribuir automáticamente al Berlin-D.

### Wi-Fi: infraestructura sí; driver directo no

HackiOS publica `redwood_wifi.c`, `redwood_qmi.c`, QRTR/SMEM/SMP2P/GLINK y `wifi/lx/`. La capa LinuxKPI adapta código Linux/FreeBSD y el backend `lx_bus.c` está especializado para **WCN6750/ath11k** y ventanas de aquella placa.

El proyecto Linux X910 confirma **WCN7850/ath12k por PCIe**. La ruta exige PCIe, DMA/SMMU, MSI, MHI, firmware y board data de esa radio. No basta sustituir un device ID en ath11k. Reutilizar primero los conceptos y helpers de protocolos, luego definir un backend ath12k/PCIe y la integración de red del kernel UniXNU. No se importan tablas de alimentación, SMEM ni firmware de redwood.

Se han ejecutado en un checkout Linux limpio del commit fijado:

- QMI: **58 comprobaciones, 0 fallos**, bajo ASan/UBSan. Se ejecutó el subconjunto sin tablas externas ath11k.
- WPA2: **195 comprobaciones, 0 fallos**, con vectores sintéticos y sanitizers.

El informe exacto está en [hackios-host-tests.json](hackios-host-tests.json). La primera ejecución sobre el checkout Windows encontró CRLF; el resultado válido procede del checkout LF en WSL. Estas pruebas no arrancan firmware de radio ni prueban conexión Wi-Fi real, ath12k o la UI de red iPadOS.

### Audio y cámaras

`redwood_adsp.c`, `redwood_audio.c`, `redwood_camera.c` y `userland/src/audio_plugin.c` enseñan cómo enlazar firmware/DSP, buffers y contratos de CoreAudio/cámara. Son referencias de arquitectura y del ABI iOS 16.5. X910 usa DSP SM8550 y cuatro amplificadores CS35L45, con rutas y alimentación documentadas en su Linux; las tablas y perfiles del POCO no son transportables directamente. Se atienden después de boot/UFS/GPU/táctil.

### Userland y compilación Linux

`userland/build.sh`, `mkjobs.py`, `jobinfo.py`, `tools/apfs/` e `ios165/fetch-from-ipsw.py` son útiles para montar escenarios mínimos, entender dependencias de launchd y extraer miembros de IPSW. El downloader inspeccionado fija iPhone X **16.5**: no se usa como generador genérico de una raíz iPadOS 17 sin parametrizarlo.

Su toolchain de kernel funciona en Linux con Theos/cctools/SDK compatible y XNU **8796**. Puede orientar una futura compilación desde WSL, pero no prueba que el XNU más reciente usado por UniXNU compile con esos mismos wrappers. Tampoco se mezclan sus replacements permissivos y políticas con la cadena de raíz/trust de UniXNU sin definir el ABI y la política resultante.

## GPU y rendimiento

| Stack | Camino principal | Valor para X910 |
|---|---|---|
| UniXNU A740 | NativeMetal → metal2vulkan/AIR→SPIR-V → Turnip/NIR→IR3; NativeAdreno/GMU/SMMU y presenter. También existe AirNir offline | Prioridad: mismo GPU y SoC; ya documenta composición UI y clientes Metal |
| HackiOS A642L | Mesa/freedreno y puente OpenGL ES para CoreAnimation; frontend AIR→NIR→IR3 en desarrollo | Pruebas de precisión, sampler/texture, diagnósticos de shader y posible referencia alternativa de compilación |
| Snapintosh X2-90 | Metal plug-in/IOGPU + AIR→NIR→IR3, reflexión y cachés de pipelines WindowServer | Comparar frontend, formatos XR, constantes y formato de caché; no usar comandos/registers A8xx en A740 |
| UniXNU-qemu | Frontend Metal del guest con backend que ejecuta en el Metal del Mac | Validación offline del frontend/userland; no es aceleración Adreno en Android |

La documentación de GPU UniXNU registra avances del **20/10** y costes importantes de compilación en frío. Para rendimiento interesa medir tiempo hasta primer frame, tiempo por pipeline, hit rate de caché, latencia de presentación, carga CPU y temperatura en X910. Comparar compilación directa con la ruta SPIR-V puede ser útil; no se concluye que sea más rápida sin medir el mismo corpus.

Hay divergencias dentro de HackiOS: el README kernel menciona 293/456 shaders, mientras `docs/air.md` distingue 321 entry points compilados, funciones de librería y un subconjunto ejecutado/completado en GPU. **Compilar un shader no demuestra que Metal completo o las aplicaciones funcionen.** Se priorizan las tablas detalladas y resultados del código sobre un único contador promocional.

Fuentes: [GPU UniXNU](https://unixnu.com/drivers/native-adreno), [AIR HackiOS](https://github.com/oosexgang/hackios-xnu-userland/blob/main/docs/air.md), [air2ir3 Snapintosh](https://github.com/Acelogic/Snapintosh/tree/main/gpu/air2ir3).

## Snapintosh y macOS

La publicación sí incluye código de monitor, shadow tables, kext y compilador. El target fijado es **ASUS UX3607OA, X2E-96-100, macOS 27 build 26A428/J700**. Emula contratos Apple mediante SPTM/TXM, AIC/DART/ANS y un backend NVMe; el usuario necesita un Mac host y q1n1/USB para el flujo actual. No es todavía un instalador standalone genérico de ARM.

Su [compatibilidad](https://github.com/Acelogic/Snapintosh/blob/main/docs/COMPATIBILITY.md) exige comprobar nivel EL y capacidades CPU, entre ellas el uso de NV2 en la ruta actual. Que ambos sean Snapdragon ARM64 no prueba que el SM8550 implemente esos requisitos, ni que Samsung permita EL2 después de ABL. Primero se recogerán CurrentEL y los registros arquitectónicos de capacidades en el diagnóstico UEFI. Si falta un requisito, habrá que rediseñar esa ruta, no solo cambiar el nombre del SoC.

Reutilización probable: organización de perfiles de guest/host, auditoría de ABI por build, modelos de dispositivos y frontend de shaders. Reutilización difícil: backend CPU/interrupts/USB propio, ANS respaldado por UFS en vez de NVMe, A740 en lugar de X2-90 y pantalla DSI Samsung en lugar de eDP. Su kext de I²C y sus caches son referencias, no binarios instalables para esta Tab.

## Samsung y otros puertos

Ni HackiOS redwood ni las imágenes temporales ios-sweet/topaz eliminan la necesidad de adaptar Samsung. Topaz aporta un caso especialmente útil: su ABL v4 no entrega la ramdisk esperada y por eso coloca el payload detrás de la imagen del kernel. La UEFI candidata X910 conserva el contenedor Samsung y usa UFS para el payload; no asume una ramdisk Xiaomi.

Los ports Samsung q2q/gta4l tienen valor de preparación, pero sus estados publicados no demuestran un escritorio iPadOS funcional sobre Samsung. Las guías Mu de LUN/GPT son otra pieza distinta del port XNU. Guacamole prueba que es posible integrar familias de código distintas bajo UniXNU, no que sus kernels sean intercambiables.

DroidVM requiere un hipervisor disponible y su README actual recomienda SM8650 o posterior para Gunyah. No se asume disponibilidad en SM8550 Samsung. Su root virtio y GPU virtual son un laboratorio, no una solución a UFS/DSI/A740 nativas. MacSubsystemForAndroid apareció en las búsquedas recientes pero ejecuta Android sobre macOS, dirección inversa; no aporta por sí mismo el backend XNU buscado.

## Orden de incorporación

1. Probar la candidata UEFI, confirmar lecturas UFS/GPT y todas las LUN exportadas. Medir EL/capacidades y conservar logs del fallo `-5` si persiste.
2. Boot de payload FAT mínimo desde UFS; fijar geometría y decidir destino de raíz sin asumir la distribución Xiaomi.
3. Kernel/ADT X910 mínimo, consola y NativeUfs; usar QEMU para separar errores de userland de errores de placa.
4. Portar el stack A740 de sheng y medir presentación/cachés antes de optimizaciones nuevas.
5. Goodix Berlin-D con backend I²C X910 y NativeHidInput. Preparar comparación de paquetes en host.
6. Red QMI/LinuxKPI y nuevo backend ath12k; después audio, batería/carga, sensores y suspensión.
7. Evaluar macOS con la evidencia de CPU/EL y los contratos Snapintosh; mantener separado su experimento del primer port iPadOS.

## Procedencia y licencias al reutilizar

Los clones locales conservan sus LICENSE y commits. HackiOS kernel declara APSL-2.0; userland declara MIT, con excepciones de terceros. Snapintosh declara MIT con componentes GPL específicos; q1n1 conserva MIT y avisos de m1n1. UniXNU incluye módulos con sus propios avisos. ios-sweet/topaz no tienen una licencia global en la raíz inspeccionada: antes de copiar cambios propios hay que comprobar la cabecera y procedencia del archivo concreto. Tener un repositorio público no identifica por sí solo la licencia de cada pieza.

En esta entrega se han usado como **referencia**, sin transplantar sus drivers, sustituir kernels ni ejecutar sus flasheadores. Solo los dos tests de protocolos HackiOS descritos arriba se han ejecutado; no se han descargado IPSW ni preparado imágenes de Apple de esos proyectos.
