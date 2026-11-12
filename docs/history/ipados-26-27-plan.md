# iPadOS 26/27 en la Tab S9 Ultra: qué haría falta

Investigación del 2026-11-02, a partir de la documentación y el código actuales de UniXNU y UniXNU-sheng. No se ha compilado ni probado nada de esto en la tablet.

## Conclusión

Es viable y el camino ya está abierto: **upstream ya mantiene iPadOS 27.0.1 (24A446) en el SM8550 de la Xiaomi Pad 6S Pro**, con la IPSW de `iPad17,3` (`j820ap`), el iPad Pro de 13" que pedías. Su documentación dice que el perfil 27 es el mantenido activamente. Siguen marcándolo "en desarrollo". La mayor parte de nuestro trabajo específico de la X910 se reaprovecha, pero **no es una actualización: hay que reconstruir el kernel, la raíz y los datos**.

## Por qué cambia tanto

| Tema | iPadOS 17 (ahora) | iPadOS 26/27 |
| --- | --- | --- |
| Arquitectura | arm64 | **Solo arm64e**, con PAC. iPadOS 18 es el último arm64 |
| Kernel | `xnu-10063.141.1` | `xnu-12377.121.6` más las llamadas de Darwin 26, porque no hay fuente pública de Darwin 26 |
| Enlazado con kexts de Apple | Prelink actual | Kernelcache `MH_FILESET`, sin símbolos, con ramas directas al kernel. El prelink de iPadOS 17 no sirve |
| Trust caches | Una estática | `StaticTrustCache`, `Cryptex1,SystemTrustCache`, `Cryptex1,AppTrustCache` |
| Plugin Metal | arm64 | Mismo código, compilado para arm64e |

## Requisitos comprobados en esta tablet

- **PAC:** el kernel de TWRP anuncia `paca` y `pacg` en `/proc/cpuinfo`, y el núcleo es de la familia Cortex-X/A7xx. Es condición necesaria, no suficiente: falta comprobar en la tablet que XNU escriba las claves desde EL1 sin trampa y que `PACIA`/`AUTIA` funcionen en todos los núcleos, que es lo que pide upstream. Samsung podría interceptarlo desde su hipervisor. **Es la primera prueba, y puede tumbar todo el plan.**
- **Sin SME:** SM8550 no tiene SME. Upstream cree que el código SME de la dyld cache se elige en tiempo de ejecución, pero lo tiene como pregunta abierta.
- **Memoria:** 15,5 GB reales. Hoy le damos 6 GiB y sheng 4864 MiB, así que no es un límite.

## Qué se aprovecha

- **Tal cual o casi:** la vuelta a TWRP por `misc`, el diagnóstico por informes y el arranque por ESP. También la raíz en `ipadosroot`, que hay que regenerar con las nuevas imágenes.
- **Drivers:** upstream exige que cada driver funcione en 17 y 27 cambiando solo el objetivo, así que Adreno740, AdrenoMetal, GopFramebuffer y UFS deberían compilarse. Los ABI se vuelven a comprobar contra los kexts de 27.
- **Específico de la X910, a portar:** táctil, UFS con su arranque, parches de display y ADT.
- **Parches propios a revisar:** el almacenamiento de formatos de códigos ya está en el traductor nuevo; el aperture y las lecturas contiguas ya están en el driver nuevo.

## Ventajas esperadas

- **Identidad:** `iPad17,3` es 13", con layout grande y ProMotion, más parecido a la tablet. Su resolución no coincide con los 2960x1848 de la tablet, así que el escalado se ajusta a mano.
- **Drivers y GPU:** al moverse al perfil mantenido, los arreglos de upstream dejan de requerir portes a mano.
- **120 Hz:** sheng pide 120 Hz con `sheng-vsync=120`. El punto débil es el mismo que hoy: hay que aguantar la composición.

## Riesgos

1. **PAC bloqueado por el hipervisor de Samsung.** Sin solución conocida.
2. **La línea U/N de esta noche:** con los drivers y plugin más nuevos sobre iPadOS 17 salió pantalla negra con muy pocos fotogramas, y no sé por qué. Es probable que reaparezca, porque el perfil 27 usa esos mismos drivers.
3. **Estado de upstream:** "en desarrollo"; algunos registros describen piezas sin cualificar.
4. **Disco:** imágenes mayores y más datos; regenerar Data **borra lo instalado**. Conviene una partición o ventana paralela para no perder iPadOS 17.
5. **ESP:** quedan 51 MB libres al 91 %, y un kernel más grande podría no caber junto al respaldo.

## Pasos propuestos

1. **Sonda PAC (una ronda):** kernel de iPadOS 17 con una comprobación de claves y `PACIA`/`AUTIA` en cada núcleo, sin cambiar nada más. Decide si se sigue.
2. **Minimal:** perfil `ipados-27.0.1-24A446` con `--os 27`, DarwinBoot, UFS y UEFI actuales, con la vuelta a TWRP activa desde el principio.
3. **Raíz y Data paralelas**, sin tocar la instalación de iPadOS 17.
4. **Hasta launchd y SpringBoard**, con la pantalla por GOP.
5. **Táctil, GPU, apps** (`staged_system_apps`) y al final widgets.
6. **Wifi, batería y audio**, ya con los nombres de 27.

Antes de empezar, resolvería la causa de la línea U/N: ahorra rondas después.

## Fuentes

- UniXNU: `docs/porting/arm64e.md`, `profiles/os/ipados-27.0.1-24A446/profile.toml`.
- UniXNU-sheng: `board.toml`, `README.md`; v1-727/UniXNU-sheng: `porting.toml`.
