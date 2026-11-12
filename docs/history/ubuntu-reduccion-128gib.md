# Reducción de linuxroot para reservar 128 GiB

23 de octubre de 2026. El usuario autoriza reducir Ubuntu y prescindir del respaldo de datos. Esta operación no crea particiones ni instala iPadOS.

Objetivo: conservar el inicio LBA 102062080, GUID `aaa88b22-4fb5-438b-9d66-b57eea06a295`, nombre `linuxroot` y UUID ext4 `edae30ff-d58c-4aa0-b238-fc97a8ac419a`. Reducir el último LBA de 249716726 a 216162294, liberando exactamente 137438953472 bytes (128 GiB) al final de LU0. El nuevo tamaño de Ubuntu será 114100215 bloques de 4096 bytes, aproximadamente 435,26 GiB.

Se verifica identidad SM-X910 / <adb-serial> / X910XXS5CYG1, partición sda35 desmontada y sin holders, bloque 4096 y batería suficiente. La comprobación previa `e2fsck -f -p -E nodiscard` termina con código 0; corrige una fecha futura del superbloque debida al reloj de TWRP, y deja sin optimizar árboles de extents válidos. No se fuerza la aceptación de errores graves ni se descartan bloques.

El orden es comprobar ext4, reducir el filesystem, volver a comprobarlo y solo después reducir su entrada GPT. Se conservan los 40 slots, posiciones originales de arrays Samsung, relleno, GUID de disco y el resto de entradas. [Herramienta de cambio GPT](../tools/shrink_x910_linuxroot.py), [pruebas de límites/CRC/preimagen/doble ejecución](../tests/test_linuxroot_gpt_shrink.py).

La modificación GPT está limitada a los ocho bytes del último LBA de la entrada 35 y los CRC correspondientes en ambas copias. Se escriben primero array/cabecera de respaldo y después array/cabecera primaria, con sincronización y lectura completa de cada bloque escrito. Se guardan únicamente esas estructuras GPT pequeñas y los logs de ejecución, sin copiar archivos Ubuntu, Android ni una nueva imagen de boot.

[Plan y registro de ejecución](../artifacts/storage-resize/x910-20261023-128gib/plan.json). La lectura posterior confirmó ambas GPT, la geometría efectiva después de reiniciar TWRP y el tamaño ext4: 467354480640 bytes. La comprobación final forzada terminó con código 0. Eso valida la reducción y sus metadatos; no valida el arranque de Ubuntu.

El 24 de octubre el propietario notificó que Ubuntu no arrancaba después de restaurar su boot. La investigación continúa por SSH a `agcar@msi-arturo`, que tiene la tablet conectada; los archivos de trabajo permanecen en este PC. Los cuatro componentes instalados (`boot`, `init_boot`, `vendor_boot`, `dtbo`) coinciden con el conjunto Ubuntu guardado en la raíz seleccionada. No se han vuelto a flashear.

La raíz activa es el slot `a2d1c2569f023e3b7412241aafbc291f`, Ubuntu 26.04.1 / kernel 7.2.9-dirty. La antigua instalación base fue retirada previamente; no se debe eliminar el selector ni restaurar su antiguo boot. La comprobación de solo lectura encontró journal pendiente, sin errores de estructura. Se reprodujo únicamente ese journal, se ejecutó preen y una nueva comprobación forzada de solo lectura terminó con código 0. El filesystem mantiene 114100215 bloques de 4096 bytes.

Los journals recuperados muestran un intento que alcanza systemd, montaje de raíz en escritura, carga de módulos, zram y volcado inicial del journal, alrededor de 4,77 segundos. El reloj se adelanta a una fecha guardada del 23 de octubre; esa fecha por sí sola no identifica cuándo ocurrió el intento. `last_kmsg` pertenece al recovery Android, no al kernel Ubuntu, y no sirve para atribuirle una causa. El reinicio de prueba tras la comprobación todavía no ha devuelto SSH; quedan pendientes la observación de pantalla y los registros posteriores. No hay todavía una causa establecida ni una reparación de arranque validada. Evidencia local: `artifacts/ubuntu-repair-20261024/`.

Actualización al cerrar la recuperación: los registros posteriores localizaron el bloqueo en el ciclo de suspensión de recuperación del panel. Un overlay que serializa sus callbacks PM recuperó la pantalla, permitió iniciar sesión y pasó un reinicio completo, confirmado por el propietario. La raíz sigue en escritura, las pruebas fsync/lectura pasan y se conservan los 128 GiB libres. La instrumentación USB temporal se retiró. Detalles, límites y pruebas: [recuperación del panel](ubuntu-pantalla-negra-20261024.md).
