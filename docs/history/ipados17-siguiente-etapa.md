# iPadOS 17 en X910: siguiente etapa tras los menús

23 de octubre de 2026. El usuario confirma que v25 mantiene UniXNU y el menú UEFI visibles, y Power funciona en ambos. Esto valida las interfaces y botones; no demuestra que un kernel XNU haya arrancado.

**Actualización del 24 de octubre:** la reducción de linuxroot y su recuperación de arranque ya están verificadas. Se ha creado la [ESP UFS de 512 MiB](esp-ufs-20261024.md), GPT 36, LBA 216162304..216293375, conservando el resto de particiones. La evidencia histórica de ausencia de espacio que sigue debajo queda sustituida por este despliegue. Quedan aproximadamente 127,5 GiB libres para definir los volúmenes Apple. La configuración UFS está desplegada; aún falta el kernel/ADT X910 y adaptar NativeUfs para que no seleccione Android userdata.

## Evidencia nueva de la tablet

Se ha ejecutado [collect_x910_port_evidence.py](../tools/collect_x910_port_evidence.py) en TWRP, con identidad SM-X910, firmware X910XXS5CYG1 y serial fijado. Lee únicamente metadatos GPT, DT de TWRP y CPU/memoria; no lee una nueva copia de boot ni escribe bloques del dispositivo. [Captura y auditoría](../artifacts/port/x910-evidence-20261023T190256762267Z/evidence.json).

- Las GPT primaria y secundaria de los seis LUNs validan cabeceras y arrays, coinciden y no presentan solapamientos. No hay reparación de LUNs indicada por esta auditoría.
- No aparece una partición con GUID de tipo ESP. Los huecos sin asignar son pequeños: LU0 tiene 1.01171875 MiB; el mayor hueco de los otros LUNs es 4.25 MiB. No hay espacio libre contiguo para la ESP de prueba de 512 MiB sin modificar el particionado existente.
- `userdata` es sda34, LBA 3626496..102062079, 403192152064 bytes; `linuxroot` es sda35, LBA 102062080..249716726, 604793434112 bytes. Son particiones ocupadas/asignadas, no espacios disponibles para sobrescribir. El contenido usado dentro de sus filesystems no se ha medido.
- TWRP declara CPU nodes `cpu@0`..`cpu@700`; el MIDR se registra para los ocho CPUs. Esto no sustituye la comprobación de MPIDR y PSCI para el kernel.
- Se comparó el GIC del DT de TWRP con el DTB fijado de la UEFI: distribuidor 0x17100000/0x10000 y redistribuidor 0x17180000/0x200000 coinciden. El formato reg difiere en número de celdas, por lo que se interpretó según cada árbol.
- El DT de TWRP declara UFS HC 0x1d84000/0x3000 y un stream IOMMU 0x60, coherentes con el trabajo UEFI. El ADT todavía debe describir memoria/carveouts, alimentación y recursos X910 correctamente; no se copia el DT en ejecución sin contrastarlo con el firmware original.

## Entregable siguiente

Preparar un repositorio de dispositivo X910 separado del port UEFI, con board.toml, configuración de kernel y generador ADT propios. La base de referencia fijada es UniXNU-sheng, por SM8550/Adreno 740 y su objetivo iPadOS 17.7.11 / iPad7,1 / build 21H461. Los LBA, geometría de pantalla, táctil y políticas Samsung no se heredan de Xiaomi.

Orden de las pruebas:

1. **Entrada de XNU:** DarwinBoot carga un kernel Mach-O 4 KiB con ADT X910. Primer objetivo observable: mensaje/checkpoint propio del kernel en GOP y temporizador/interrupciones operativos. Aún no es SpringBoard ni un sistema utilizable.
2. **Plataforma y almacenamiento del kernel:** CPU/GIC/timer/PSCI, memoria y un driver NativeUfs para X910. Los arreglos de UFSDxe pertenecen a la UEFI; no proporcionan almacenamiento a XNU después de ExitBootServices.
3. **Raíz iPadOS:** IPSW exacto, trust caches y volúmenes OS/SystemOS/Data compatibles. Definir una ESP y destino de volúmenes que preserve las instalaciones actuales antes de escribir. Como paso inicial puede estudiarse un payload en la FAT de la microSD para no reparticionar mientras se prueba el kernel; esto no valida arranque desde UFS.
4. **Hardware utilizable:** llevar el stack A740 de sheng a alimentación/GMU/SMMU/presentación X910 y adaptar Goodix/I²C. Mantener GOP/CPU como primer framebuffer permite aislar errores de arranque antes de encender el stack gráfico completo. Wi-Fi/audio/cámaras vendrán después.

La guía oficial distingue [firmware, payload, entrada de kernel, plataforma, almacenamiento, raíz y userland](https://unixnu.com/porting/). [DarwinBoot necesita kernel.macho y su ADT](https://unixnu.com/guide/boot); no basta con copiar un IPSW o añadir una entrada al menú.

## Compilación disponiendo solo de Windows/WSL

El usuario confirma que no dispone de Mac. El port, su auditoría, las herramientas y la UEFI se pueden preparar aquí. La cadena UniXNU actual usa Xcode para XNU y hdiutil/diskutil para los volúmenes; no se considera resuelto ese paso con el GCC/Clang que compila la UEFI.

La [documentación actual del runner macOS](https://unixnu.com/building#macos-runner) ofrece CI sin un Mac local. Sin embargo, el flujo publicado actualmente es una comprobación de compilación que exporta logs redactados y elimina los artefactos de sistema; no entrega imágenes de kernel/payload listas para flashear. Para usarlo como constructor del port habrá que adaptar de forma controlada la entrega de los artefactos necesarios, o disponer de otro host macOS remoto. No se ha publicado ningún repositorio ni enviado código, identificadores o archivos Apple a un servicio externo.

El checkout local fijado contiene una versión anterior del workflow (`macos-latest`, con distintos inputs), mientras la guía actual describe macos-26/Xcode. Antes de configurar CI se debe fijar una revisión coherente del código y su workflow; no mezclar instrucciones nuevas con un checkout antiguo sin revisarlo.

No hay aún un kernel X910 ni un ADT generado/validado para ejecutar. No se ha creado un board.toml copiado con direcciones o LBA de sheng que aparentase un port terminado. La próxima modificación de placa debe partir de la evidencia anterior y pasar las comprobaciones de memoria y recursos antes de generar una imagen de prueba.
