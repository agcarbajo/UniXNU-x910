# Resultado v3 y candidata v4 — 22 de octubre de 2026

**Actualización:** v4 mostró TX_FSM 1→5, salida sin confirmación y tres fallos peer persistentes. Véase el [análisis y candidata v5 de reloj de referencia](ufs-v4-resultados-v5-refclk.md).

## Evidencia física

Vídeo del usuario `C:/Users/agcar/Downloads/temp/20261022_204157.mp4`, duración 5,03 s. La pantalla final se extrajo en `artifacts/diagnostics/20261022-v3/final.png`. Transcripción:

```text
X910 UIC fail: cmd=3 arg1=20000 arg2=a arg3=2
X910 HBA: HCS=10f IS=400 HCE=1
ufs_error_log: 11
ufs_error_log: 3b
ufs_error_log: 55
ASSERT_EFI_ERROR (Status = Device Error)
```

El comando `3` es DME_PEER_GET, atributo `0x0002`, selector TX lane 0. `arg2=0x0a` es DME_FAILURE, según las [definiciones UFSHCI de Linux v6.12](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v6.12/include/ufs/ufshci.h). HCE bit 0 está activo; HCS indica presencia y disponibilidad de colas/UIC; IS bit 10 indica comando terminado. El valor de `arg3` tras un comando fallido **no es una lectura válida de capacidad**.

El resultado es un fallo DME completado; no permite identificar por sí solo su causa física. Todavía no se conocen el estado real TX_FSM en UEFI, los clocks efectivos ni todos los prerrequisitos del enlace heredado. No aporta evidencia de un problema GPT y no justifica modificar particiones o aprovisionamiento LUN.

Antes de escribir v4 se comprobó TWRP 3.7.1_12-0, firmware X910XXS5CYG1, batería 56 % y boot v3 con hash coincidente `f8e4638dd1ae6cc98c7259ef55757cbc37eb4a678c62c0c49613c93629d73f4d`.

## Cambio experimental v4

`firmware/UfsLinkResume.S` sustituye únicamente la llamada posterior al inicio del enlace por un wrapper:

1. Lee `MPHY_TX_FSM_STATE` (`0x41`, selector TX lane 0) mediante DME_GET local. Qualcomm Linux usa esa lectura y `TX_FSM_HIBERN8=1`; véase [ufs-qcom.c v6.12](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v6.12/drivers/ufs/host/ufs-qcom.c).
2. Registra `X910 link: TX_FSM=...`. Si falla la lectura, propaga el fallo; si el estado es 0, falla con −5.
3. Solo si TX_FSM es 1 solicita Hibern8 exit mediante la rutina existente. Relee el estado y registra `X910 wake: status=... TX_FSM=...`. Si la lectura falla o el estado sigue siendo 0/1, falla. Si faltó la confirmación de salida pero el estado cambió, todavía exige que la consulta remota posterior termine con éxito; no declara éxito solo por el nuevo estado local.
4. Llama a la función original de consulta de capacidad. Ante error UIC completado 8/9/10 permite hasta tres intentos, con 1 ms entre ellos. No reintenta un timeout ni atributos inválidos. Conserva el último error si se agotan. Linux también [reintenta las consultas de atributos peer](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v6.12/drivers/ufs/core/ufshcd.c); esta adaptación usa un subconjunto de fallos y mantiene las funciones vendor del proyecto.

La hipótesis a probar es una transición Hibern8 no gestionada según el estado real o un fallo transitorio de acceso remoto. **No se ha demostrado que sea la causa de v3.** No se cambia la configuración de energía a FASTAUTO ni se aplica un quirk de otro host sin verificarlo. Se mantienen los diagnósticos de v3 y las limitaciones de ClockStub en frecuencias/resets. No se añaden escrituras GPT, cambios de LUN ni parámetros de PHY adivinados.

`tools/patch_ufs_link_resume.py` exige el SHA v3 exacto y espacio ejecutable vacío. UFSDxe v4: `7f8876c9e8c260dba6cfba9859e7fd3f3142682e5aa6ea51b9dc6ac543160d67`.

## Validación y flasheo

Once pruebas nuevas ejecutan el wrapper ARM64 con Unicorn y respuestas simuladas: enlace despierto, Hibern8, salida sin confirmación, estado que no cambia, estado desactivado, fallo de lectura local, recuperación transitoria, tres fallos, atributo inválido, timeout y alcance exacto del parche. Comprueban también registros preservados y retorno. Las 19 pruebas UFS de esta serie pasan. Esto valida el código de control; no el hardware real.

Build DEBUG correcto, 55 imágenes verificadas; UFSDxe v4 incluido byte a byte en FV; empaquetado/AVB NONE, hashes, Odin y validación de entrega correctos.

- Backup v3 completo: `backups/sm-x910-boot-before-uefi-20261022T184832Z/boot-before.img`.
- Registro: `backups/sm-x910-boot-before-uefi-20261022T184832Z/record.json`.
- Imagen: `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261022-v4-link-resume-boot.img`.
- Lectura completa de boot después de escribir v4: `add61b143ee30387fee70ec876feaf32abcf932574fd26a2a54e1075e78b379c`, coincidente con el PC.

Solo se escribió boot de SM-X910, serial <adb-serial>. La tablet queda en TWRP sin reiniciar automáticamente; los backups y versiones anteriores se conservan. El arranque UFS y la detección de LUN siguen pendientes de prueba física de v4.

Siguiente prueba: Reboot → System, grabar el arranque. Si aparece el menú, abrir `X910 UFS diagnostic and boot`. Si falla, registrar las líneas `X910 link`, `X910 wake` (solo si se solicitó salida) y `X910 UIC fail`, y volver a TWRP.
