# Prueba física v1 y candidata v2 — 22 de octubre de 2026

**Actualización:** el usuario probó v2; falló con `11/3b/55` y una aserción UFS. Véase el [análisis y la v3 de diagnóstico ya flasheada](ufs-v2-reinicio-v3-diagnostico.md).

La foto del usuario muestra `X910 UFS: gate 1770CC 00000000 -> 00000001`, seguida de `ufs_error_log: 98` y `ufs_error_log: fffffffb`. El usuario volvió a TWRP. El hash del boot instalado era el de v1: `983da792a3f12e3b85a5a6fb8d9847b6675ee95b8706e2ad534a800c126b50a8`.

## Evidencia

En el UFSDxe parcheado heredado, la función de RVA `0x1111c` gestiona Hibern8. Envía UIC `0x18` para salir o `0x17` para entrar, y espera respectivamente IS bit 5 o 6. Si expira esa espera, registra `0x98` y devuelve `-5` (`0xfffffffb`). La foto por sí sola no permite distinguir qué comando se envió ni conocer los registros completos.

El parche heredado desvía la llamada de RVA `0x12310` a `.extra` en `0x25000`. Este hook llama a esa función antes de continuar a `0x11e4c`. Su ruta de error hace `BL 0xf75c`, después `MOV x0,x1; RET` sin restaurar LR: el retorno vuelve a `0x25020` y se repite indefinidamente. Esto reproduce los dos códigos consecutivos de la foto y explica un bloqueo en esa ruta. No prueba por sí solo la causa eléctrica o de estado del timeout.

La prueba `tests/test_ufs_post_link.py` ejecuta esos bytes ARM64 con Unicorn, simulando las funciones llamadas. Reproduce el bucle cuando Hibern8 devuelve −5. Para v2 comprueba la continuación normal, la propagación de un fallo de la función original y que únicamente se modifica una instrucción del PE. **La emulación comprueba flujo de control; no simula el controlador UFS.**

TWRP, con su propio kernel que ya ha reinicializado el hardware, informa seis LUN, modelo `KLUGGARHHD-B0G1`, bloques de 4096 bytes, Gear 1 / dos lanes / Rate A y contadores PA/DL/DME/abort a cero. Estos datos no representan el estado que dejó ABL en el intento UEFI fallido. Se montó debugfs para leer los clocks; no se escribieron registros MMIO ni descriptores UFS.

Foto y captura local: `artifacts/diagnostics/20261022-ufs98/`. Los artefactos y manifest v1 se conservan en `artifacts/uefi-v1-ufs98/`.

## Cambio experimental v2

`tools/patch_ufs_post_link.py` restaura en RVA `0x12310` la instrucción original `BL 0x11e4c` (`cf fe ff 97`) en lugar del salto al hook (`3c 4b 00 14`). El PE original sin ese hook está en el mismo paquete del fabricante. El script exige el SHA-256 exacto de la preimagen y solo opera sobre la copia WSL aislada.

La hipótesis de prueba es que la salida forzada añadida en ese punto no corresponde al estado real del enlace X910. V2 elimina esa llamada adicional y su ruta de error defectuosa. No convierte errores en éxito, ni garantiza que la secuencia original pueda leer el almacenamiento. Conserva los otros cambios Samsung de sleep/wake, la implementación heredada general de Hibern8, los gates, `UEFIExitUfsSSURequired=0` y las limitaciones de ClockStub. `.extra` permanece en el PE, pero este hook ya no se alcanza desde la llamada restaurada.

UFSDxe v2: `a66334f394d9863822608c587951b6e4beff5fed5dbce7c4184e46965a08dd93`.

## Escritura y siguiente prueba

Build DEBUG correcto; 55 imágenes verificadas. Empaquetado v4/AVB NONE, módulos incorporados, roundtrip Odin y validación local correctos. Cinco pruebas ARM64 del parche correctas.

Se guardó y verificó en PC otra copia completa del boot v1 antes de escribir v2:

- Backup: `backups/sm-x910-boot-before-uefi-20261022T183138Z/boot-before.img`.
- Registro: `backups/sm-x910-boot-before-uefi-20261022T183138Z/record.json`.
- Imagen: `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261022-v2-boot.img`.
- SHA-256 del boot v2 leído completo después de escribir: `9f01e50b62a811a8118a4b8179da95486a2e450f9e3bf98c154b958132da53dd`, idéntico al archivo del PC.

La tablet queda en TWRP, sin reiniciar automáticamente. No se modificaron GPT, aprovisionamiento LUN ni otras particiones. El backup anterior a v1 sigue conservado con hash `d94fd6125cbfc428a6dfc7060208d8121d57f33f03f612bc8f5330e9ead271e9`.

Prueba siguiente: **Reboot → System**. Primero comprobar si aparece el menú UEFI; si aparece, abrir **Diagnóstico UFS** y fotografiar la detección de LUN/filesystems y el informe CPU. Si vuelve a detenerse, fotografiar la última pantalla y regresar a TWRP. Todavía no hay kernel/ADT/userland X910 de iPadOS 17 instalados: esta prueba valida el requisito UEFI/UFS previo.
