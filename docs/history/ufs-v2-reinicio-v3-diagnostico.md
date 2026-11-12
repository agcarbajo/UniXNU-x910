# Fallo v2 y prueba diagnóstica v3 — 22 de octubre de 2026

**Actualización:** v3 mostró `arg2=a` y un comando UIC completado. Véase el [análisis y candidata v4 ya flasheada](ufs-v3-resultados-v4.md).

## Lo que muestra el vídeo

Archivo del usuario: `C:/Users/agcar/Downloads/20261022_203418.mp4`, duración 5,17 s. Fotogramas y capturas TWRP guardados en `artifacts/diagnostics/20261022-v2-reboot/`. El usuario informa de un reinicio; los fotogramas visibles muestran la aserción que lo precede, sin incluir por completo el siguiente arranque.

La pantalla final muestra:

```text
X910 UFS: gate 1770CC 00000000 -> 00000001
ufs_error_log: 11
ufs_error_log: 3b
ufs_error_log: 55
ASSERT_EFI_ERROR (Status = Device Error)
ASSERT UFS.c +2035: ... RETURN_STATUS ... 0x8000000000000007
```

El SHA-256 de boot en TWRP coincide con v2: `9f01e50b62a811a8118a4b8179da95486a2e450f9e3bf98c154b958132da53dd`.

La inspección del PE sitúa la secuencia en:

- RVA `0x10390`: emisor de comandos UIC. `0x11` se registra si el byte bajo de UICARG2 devuelve error; es distinto de un timeout.
- RVA `0x11e4c`: ejecuta comando `3` (`DME_PEER_GET`) del atributo `0x0002`, selector 0. Si falla, registra `0x3b`.
- RVA `0x12314`: propaga ese fallo y registra `0x55`.

Así, v2 ya recorre la continuación original y devuelve el fallo, en lugar de quedar en el bucle del hook de v1. **La UFS aún no funciona en esta UEFI.** El vídeo no proporciona el valor de UICARG2 ni el estado completo del HBA. No permite concluir si la causa es el enlace, clocks, PHY, estado heredado u otro requisito de inicialización. Tampoco demuestra daño de GPT o de LUN.

Pstore está vacío en esta sesión TWRP. Se guardaron dmesg de recovery, propiedades de motivo de arranque y `/proc/last_kmsg`. Un reinicio que ya ha pasado por recovery no garantiza conservar el estado del fallo UEFI.

## Candidata v3: diagnóstico, sin corrección funcional adicional

`firmware/UfsUicTrace.S` intercepta únicamente la llamada al registrador de error de la rutina UIC en RVA `0x10514`. Añade dos líneas:

```text
X910 UIC fail: cmd=... arg1=... arg2=... arg3=...
X910 HBA: HCS=... IS=... HCE=...
```

Lee los registros que la rutina ya utiliza. Después restaura x0–x18, LR y SP, y continúa con el registrador original. No modifica registros del controlador, comandos, códigos devueltos ni la aserción. Se mantiene la secuencia de v2: cabe esperar el mismo fallo, ahora con datos para elegir una corrección. La instrumentación solo se ejecuta en la ruta de error UIC cubierta; no todos los posibles errores del driver pasan por ella.

`tools/patch_ufs_uic_trace.py` exige el hash v2 exacto, comprueba espacio ejecutable vacío y compila el ensamblador con destinos de enlace explícitos. El PE v3 resultante tiene SHA-256 `e33aae931800615655508660f6591084c04dac89663cb3592796e7d4eadb5eea`.

Pruebas: ocho casos ARM64 locales entre post-link y diagnóstico. Unicorn ejecuta el código real de la instrumentación con registros HBA simulados y funciones de formato/log simuladas; comprueba lectura de campos, preservación de registros y retorno al registrador original. No constituye prueba de acceso MMIO en hardware. Build DEBUG correcto; 55 imágenes verificadas; empaquetado v4, AVB NONE y hashes de entrega correctos.

## Flasheo verificado

- Backup completo de v2: `backups/sm-x910-boot-before-uefi-20261022T184007Z/boot-before.img`.
- Registro: `backups/sm-x910-boot-before-uefi-20261022T184007Z/record.json`.
- Imagen v3: `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261022-v3-diagnostic-boot.img`.
- SHA-256 v3 leído completo desde boot después de escribir: `f8e4638dd1ae6cc98c7259ef55757cbc37eb4a678c62c0c49613c93629d73f4d`, idéntico al PC.

Tablet seleccionada exclusivamente por serial `<adb-serial>`, identidad SM-X910 y firmware X910XXS5CYG1 comprobados. No se modificaron GPT, aprovisionamiento LUN ni otras particiones. Los backups anteriores se conservan. V2 se conserva también en `artifacts/uefi-v2-reboot/`.

Estado final: TWRP, sin reiniciar automáticamente. Siguiente paso: **Reboot → System**, grabar desde antes de pulsarlo hasta que desaparezca el texto o reinicie, intentando que se lean las dos líneas `X910 UIC fail` y `X910 HBA`; después volver a TWRP.
