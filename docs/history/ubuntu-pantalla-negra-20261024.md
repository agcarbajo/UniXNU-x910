# Recuperación de Ubuntu tras reducir linuxroot

La tablet SM-X910, serie <adb-serial>, se atiende a través de `ssh agcar@msi-arturo`. Las fuentes y capturas se conservan en este PC. No se ha flasheado ninguna partición de arranque durante esta recuperación ni modificado la reserva de 128 GiB.

## Observaciones

- Los hashes completos de boot, init_boot, vendor_boot y dtbo coinciden con el conjunto Ubuntu del slot seleccionado. La raíz seleccionada es Ubuntu 26.04.1 / Linux 7.2.9-dirty, conservada bajo `.gts9u-root/slots/a2d1c2569f023e3b7412241aafbc291f/root`.
- La geometría sigue siendo 114100215 bloques de 4096 bytes. Se recuperó el journal pendiente de los apagados, se repararon los contadores/bitmap que e2fsck indicó y se pasó una comprobación forzada completa de solo lectura. La ejecución con `-y -E journal_only` en esta versión de e2fsck también recorrió las fases completas y optimizó árboles de extents; no debe describirse como una ejecución exclusivamente de journal.
- Los intentos automáticos llegan a la raíz en escritura y se cortan al ejecutar `ubuntu-gts9u-panel-coldboot-recover`, cuyo test de plataforma suspende/reanuda los dispositivos. Existe historial local de fallos intermitentes UFS durante suspensión. Esto identifica la ruta del fallo, pero no demuestra todavía el callback responsable ni que la reducción de tamaño lo cause.
- Un ajuste temporal vacío, producido por un fallo de heredoc del shell de TWRP, no omitió la recuperación del panel. Las primeras pruebas también mezclaron montajes `ro,noload` y posterior escritura. Se corrigió la secuencia: comprobar/reproducir el journal desmontado, montar normalmente, escribir, sincronizar, desmontar y verificar por un montaje nuevo. No remonte una raíz `noload` en escritura para aplicar ajustes.
- Con el helper omitido, se obtuvo SSH por una red RNDIS temporal y el servidor SSH habitual de Ubuntu. Fue necesario reconectar el cable USB para que MSI enumerase el dispositivo. El intento de servidor SSH alternativo en 2222 no aceptó la clave de root; no se usó para la reparación.
- Se ejecutó el helper original con GDM detenido y `pm_async=0` durante ese ciclo. Terminó con código 0 en 22,54 s y recuperó el identificador físico del panel de `00 00 00` a `80 00 04`. `pm_async` volvió a 1 y `pm_test` a none. Una vez iniciado GDM, el propietario confirmó que pudo iniciar sesión.
- La raíz permaneció `rw,noatime`. Una prueba de 1 MiB de escritura/fsync/lectura/borrado pasó. No aparecieron errores UFS/ext4 de lectura/escritura en ese ciclo.

## Ajuste local conservado

La fuente es [ubuntu-panel-serialized.sh](../firmware/ubuntu-panel-serialized.sh), SHA-256 `543d2245af8f0355fc3eb32023be87de31240a8f2932ef42fe05c7e1584f5b0b`. Se instala como `/usr/local/libexec/x910-panel-serialized` y un drop-in `99-x910-serialized-panel.conf` sustituye solamente ExecStart del servicio de recuperación del panel. Se conserva el ExecStartPost original que actualiza Plymouth.

El wrapper guarda `pm_async`, lo pone a cero durante el helper empaquetado y lo restaura incluso si este devuelve error o recibe TERM. No desactiva la suspensión habitual ni conserva el nivel de printk de la prueba. Las seis combinaciones de valor inicial (0/1) y salida (éxito/error/TERM) pasan en WSL. Es un overlay local, no una nueva versión del paquete Ubuntu. No se ha modificado el repositorio Ubuntu, que ya contiene cambios ajenos en su documentación.

El reinicio de validación terminó con boot ID `ce9c14a0-0d0e-4883-b456-b270c8a966ef`. En el orden real anterior a GDM, el overlay recuperó el panel a `80 00 04` alrededor del segundo 18,35; el servicio acabó con `Result=success`, y el propietario confirmó que reapareció el inicio de sesión. GDM y SSH están activos, la raíz sigue en escritura y la prueba de 1 MiB volvió a pasar después del reinicio. `pm_async=1`, `pm_test=none`, printk `4 4 1 7`, sin nuevos errores de almacenamiento en ese arranque. El tamaño de linuxroot permanece en 467354480640 bytes.

La instrumentación persistente USB (servicio, script y clave pública) y el inhibidor de suspensión se retiran tras las comprobaciones. El gadget se desconecta mediante una tarea transitoria para permitir que termine la sesión SSH normal. La pantalla y GDM no se reinician durante la limpieza. Véanse `final-check.txt` y `cleanup.txt`. La recuperación del arranque está validada; esto no establece una corrección general de la suspensión profunda ni identifica su causa exacta en el kernel.

Evidencias: `artifacts/ubuntu-repair-20261024/desktop-check.txt`, `live-inspect.txt`, `pre-reboot.txt`, journals de cada prueba y scripts de instalación. `last_kmsg` de TWRP corresponde al kernel Android y no se cita como el registro del fallo mainline.
