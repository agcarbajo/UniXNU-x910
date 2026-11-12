# UEFI UFS candidata para SM-X910

22 de octubre de 2026. **Compilada y verificada estructuralmente; hardware pendiente.**

**Resultado físico posterior:** v1 se bloqueó con `98/-5`; [v2 restaura la llamada original posterior al inicio del enlace y ya está flasheada](ufs-fallo98-v2.md), pendiente de reiniciar y probar. La descripción siguiente documenta el overlay base.

## Base

El usuario confirma que WinPE arrancó desde microSD. Los README de Windows ARM todavía conservaban información anterior al primer flasheo. El árbol WSL más reciente y sus scripts del 31 de agosto son la referencia elegida: ocho CPU, ACPI Kailua, IORT mínimo para USB, pila QRD8550 y piezas Type-C específicas X910. Se ha trabajado sobre una copia, conservando la base WinPE.

## Cambios

| Área | Implementación | Límite actual |
|---|---|---|
| UFS | UFSDxe exacto X910/dm2q vuelve al FV y APRIORI, después de los proveedores Qualcomm | Antes se retiró por error `-5`; la nueva variante todavía necesita prueba física |
| ClockStub | Nueve gates SM8550 UFS se reconocen y activan realmente, con readback y comprobación de dominios encendidos | Frecuencias y resets conservan el comportamiento heredado de ABL; no es un framework Clock completo |
| Diagnóstico | GDSC/gates y, con prerrequisitos válidos, HCE/HCS/IS; lectura de ambas cabeceras GPT | Leer la firma no comprueba CRC; el analizador del PC sí |
| CPU/macOS | CurrentEL, CNTFRQ, MMFR0/MMFR2/ISAR1 y campos de granule/NV mostrados en bruto | Debe registrarse en la prueba física antes de evaluar la ruta Snapintosh |
| Arranque | `X910UfsBoot` busca cargadores exclusivamente en filesystems cuyo padre es UFS | Un arranque desde microSD no se acepta como prueba de éxito UFS |
| Menú | Diagnóstico UFS, UniXNU y mantenimiento USB visibles | Selección manual del modo USB |
| Darwin | UniXNU y DarwinBoot incorporados en el FV | Sin kernel, ADT ni raíz X910 todavía |
| GPT | PartitionDxe fuente, sin reparación automática; puede leer la copia secundaria válida en RAM | La reparación persistente se decide con la captura y evidencia del host |

Se conserva `UEFIExitUfsSSURequired=0` con el binario UFS parcheado correspondiente y la política local de preservar dominios SMMU heredados. No se ha añadido una desactivación global de IOMMU. `BootProbe` y los parches Windows anteriores siguen en la base; no se consideran requisitos de Darwin.

## LUN0–LUN7

El código original solo exponía LU0; LU1–LU7 estaban comentadas. Ahora se recorren **LU0–LU7** y solo se asignan las presentes, a slots USB consecutivos. No se cambian descriptores UFS, capacidades, Boot LUN ni aprovisionamiento del chip.

La captura anterior contiene seis unidades: 1.022.839.750.656; 20.971.520; 20.971.520; 33.554.432; 671.088.640; 33.554.432 bytes, compatible con LU0–LU5. Los nombres `sda`–`sdf` son observaciones, no identidades permanentes. Como varias unidades comparten tamaño, el tamaño no basta para identificarlas.

Si existen LU0–LU5, el mapeo será LU0→USB0 ... LU5→USB5. Si falta una intermedia, se muestra el mapeo real y los slots USB siguen siendo consecutivos. LU6/7 ausentes no crean discos ficticios.

Se exportan únicamente BlockIo de **disco completo**, media presente y device path vendor UFS exacto. Particiones GPT, SD, eMMC y discos USB externos quedan fuera de la aplicación de mantenimiento. La escritura depende del atributo ReadOnly publicado por cada controlador; se muestra en pantalla.

El UsbMsdDxe.patched.efi realmente incluido tiene SHA-256 `f98168a0ffdac285610f9a63ef9320e1c1025c195849e45b262eb00f080a7020`. Su QueryMaxLun, inspeccionada en RVA `0x170c`, devuelve **conteo 16**. Se elimina el corte `Assigned+1==Capacity`. La salida limpia las asignaciones y la reentrada no sobrescribe slots que quedaron activos tras un fallo de StopDevice.

## Samsung sin fastboot

La imagen conserva el contenedor **Android header v4**, ramdisk genérico vacía y campo kernel formado por gzip de BootShim+FD seguido del DTB exacto de las pruebas anteriores. No se ha copiado el procedimiento Xiaomi basado en una ramdisk temporal.

Para una futura prueba hay dos vías:

- TWRP instalado: imagen a `/dev/block/by-name/boot`, tras capturar y verificar el boot vigente, con comprobación de lectura posterior. Los scripts de agosto contienen hashes de estados antiguos y necesitan entradas nuevas antes de usarlos.
- Download/Odin: AP tar preparado con **solo boot.img**. Aceptación por este firmware todavía no probada. No incluye PIT ni solicita repartición; la recuperación del boot se prepara desde TWRP.

`fastbootd` en recovery no implica que Samsung ABL acepte `fastboot boot`. La partición Samsung `uefi` es firmware del fabricante, no el destino de UniXNU.

## Qué reparan las guías de mu

La [guía Samsung](https://github.com/Project-Silicium/Guides/blob/main/Vendors/Samsung/Modding-UFS/README.md) describe una interacción entre el estado Offline de Windows y GPT. La [guía Qualcomm](https://github.com/Project-Silicium/Guides/blob/main/SoCs/Snapdragon/Fixing-UFS-LUNs/README.md) usa gdisk para reconstruir GPT y corregir huecos reservados. Son metadatos de disco, distintos de crear/eliminar LUN físicas.

Son guías antiguas: muestran un selector de una LUN que el código actual ya no ofrece. La candidata expone simultáneamente todas las detectadas. Todavía no hay evidencia de qué corrección necesita esta Tab, ni de que haya que poner todas las unidades Online. La decisión depende de ambas GPT y de una copia independiente.

`collect_ufs_readonly.sh` está preparado para una futura sesión TWRP. Copia a RAM primeros/últimos 4 MiB por disco UFS, identidad sysfs, by-name y boot vigente. **No se ha ejecutado en la tablet.** Ejemplo de auditoría posterior en el PC:

```text
python tools/inspect_gpt.py --head sda.head.bin --tail sda.tail.bin --total-bytes 1022839750656 --block-bytes 4096
```

El analizador valida CRC de cabeceras y arrays, posiciones de copias, límites y solapamientos; distingue copia dañada, copias válidas que discrepan y geometría reservada incorrecta. No modifica archivos ni discos.

## Validación

- DEBUG AARCH64/CLANGPDB final: éxito; 55 imágenes fuente verificadas por el build.
- UFSDxe, UsbMsdDxe, MassStorage, X910UfsBoot, UniXNU, DarwinBoot y PartitionDxe presentes byte por byte en el FV sin comprimir.
- FD de 3.145.728 bytes y header ARM64 de BootShim.
- Roundtrip gzip→BootShim+FD y DTB exacto; v4, ramdisk vacía y 100.663.296 bytes finales.
- `avbtool verify_image`: footer, vbmeta NONE y SHA-256 correctos. NONE no es firma OEM ni prueba de aceptación por ABL.
- AP tar ustar con una sola entrada boot.img, extraída con hash idéntico.
- Siete pruebas locales: seis escenarios GPT y harness del C real de mass storage, con múltiples casos bajo ASan/UBSan.
- FAT de prueba: extracción de archivos y hashes iguales a los originales.

**Pendiente:** boot físico, enumeración UFS, lectura EFI desde UFS, rol USB dispositivo, reparación GPT, XNU y rendimiento. Los hashes finales están en el manifiesto; los binarios intermedios fueron reemplazados.
