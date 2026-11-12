# Resultado v4 y candidata v5 — 22 de octubre de 2026

**Actualización:** v5 mostró refclk ya habilitado y RCG en XO, con fallo peer persistente. Se ha [revisado el port upstream gts9wifi y preparado/flasheado v6 con ClockDxe completo](mu-gts9wifi-v6.md).

## Prueba v4

Vídeo `C:/Users/agcar/Downloads/temp/20261022_205314.mp4`, 9,60 s. Fotogramas, hash del vídeo y estado TWRP anterior a v5 en `artifacts/diagnostics/20261022-v4/`. Transcripción de la pantalla final:

```text
X910 link: TX_FSM=1
ufs_error_log: 98
X910 wake: status=fffffffb TX_FSM=5
X910 UIC fail: cmd=3 arg1=20000 arg2=a arg3=5
X910 HBA: HCS=10f IS=404 HCE=1
ufs_error_log: 11
ufs_error_log: 3b
... tres intentos peer fallidos ...
ufs_error_log: 55
ASSERT_EFI_ERROR (Status = Device Error)
```

Confirma estado inicial Hibern8 y un cambio de estado local tras solicitar salida. **No demuestra una salida correcta del enlace completo**: falta la confirmación que espera el controlador y las tres consultas peer posteriores fallan con DME_FAILURE. En este vídeo IS=`0x404` contiene también UIC_ERROR, además del comando completado; en v3 se observó `0x400`. No es suficiente para atribuir el fallo a una capa concreta sin sus registros de error. La lectura de GPT/LUN todavía no se alcanza.

## Hipótesis y cambio v5

El [controlador Qualcomm de Linux v6.12](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v6.12/drivers/ufs/host/ufs-qcom.c) usa `REG_UFS_CFG1` bit 26 para habilitar el reloj de referencia **del dispositivo** y lee de vuelta antes de esperar al menos 1 µs para poder salir de Hibern8. Este control es distinto de las nueve ramas GCC que ya habilita nuestro ClockStub. La secuencia añadida v4 no lo comprobaba. No se conoce aún el valor de ese bit durante el fallo; **que estuviera apagado y causara el fallo sigue siendo una hipótesis**.

`firmware/UfsRefClockResume.S` añade antes de la secuencia v4:

1. Lee versión HW en HCI+`0xe4`. Solo acepta major 4/5; otra versión produce un mensaje y fallo sin escribir el gate.
2. Lee CFG1 en HCI+`0xdc` y, solo si bit 26 estaba a cero, escribe el valor anterior OR bit 26. Conserva el resto de bits, ordena el acceso y lee de vuelta.
3. Registra `X910 refclk: HW=... CFG1=... -> ...`. Si no se confirmó el bit, falla antes de enviar UIC. Si lo acaba de habilitar, espera 10 µs antes de continuar.
4. Registra, solo mediante lecturas, los CFG RCG heredados: AXI `GCC+0x77034`, UniPro `+0x7709c`, ICE `+0x77084`, AUX `+0x770b8`.
5. Ejecuta la comprobación TX_FSM, salida condicional y reintentos limitados de v4, manteniendo sus errores y los diagnósticos de v3.

Las direcciones de clocks se contrastaron con [gcc-sm8550.c v6.12](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v6.12/drivers/clk/qcom/gcc-sm8550.c), guardado como referencia en la captura. No se cambian RCG, PLL, frecuencias, rails, resets de PHY ni descriptores UFS. ClockStub sigue sin ser una implementación completa de frecuencias/resets; si refclk ya estaba habilitado o no resuelve la comunicación, habrá que continuar por los clocks efectivos, temporizadores y errores UIC de capa.

`tools/patch_ufs_refclk.py` exige el PE v4 exacto y espacio `.extra` vacío. Cambia una llamada y añade el wrapper. UFSDxe v5: `caae7cdec867274940f35722ab92048bd1aa84a24ed4078718f9dc7b31095f35`.

## Validación y estado instalado

28 pruebas ARM64 locales pasan. Los casos nuevos ejecutan la instrumentación real con MMIO simulado: activación de un solo bit y preservación de los demás, reloj ya habilitado, HW4/HW5, HW desconocido sin escritura, readback fallido sin UIC, espera antes de UIC, persistencia del fallo v4, Hibern8 que no cambia y alcance exacto del parche. La simulación no acredita el comportamiento del hardware físico.

Build DEBUG y validación de las 55 imágenes correctos; UFSDxe v5 presente byte a byte en FV; contenedor Samsung v4/96 MiB, AVB NONE y roundtrip Odin verificados.

- Backup v4: `backups/sm-x910-boot-before-uefi-20261022T185950Z/boot-before.img`.
- Hash backup: `add61b143ee30387fee70ec876feaf32abcf932574fd26a2a54e1075e78b379c`.
- Registro: `backups/sm-x910-boot-before-uefi-20261022T185950Z/record.json`.
- Imagen: `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261022-v5-refclk-boot.img`.
- Hash v5 leído completo desde boot después de escribir: `651fb90727fdfc06078dc74221aae24f7dce325b409e50c307e1fe8da36de7e5`, idéntico al PC.

Solo se escribió boot de SM-X910, serial <adb-serial>, con identidad/firmware/tamaño comprobados. Batería antes de la operación: 55 %. No se modificaron GPT, LUN ni otras particiones. Se conservan backups y versiones anteriores. Queda en TWRP, sin reiniciar automáticamente; v5 requiere prueba física.

Prueba: Reboot → System y grabar completo. Si aparece el menú, abrir `X910 UFS diagnostic and boot`. Si falla, capturar especialmente `X910 refclk`, `X910 RCG`, `X910 link`, `X910 wake` y las últimas líneas UIC, y volver a TWRP.
