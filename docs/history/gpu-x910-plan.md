# GPU (Adreno 740) en la X910: port desde sheng

Estado (30 oct. 2026): kernel C33, userland Metal, addon y trust cache propia compilados y preparados. **Nada probado todavía en hardware.**

## Qué tiene sheng

Sheng es la Xiaomi Pad 6S Pro, con el **mismo SM8550 y la misma Adreno 740**. Su README declara la GPU como funcional: Metal nativo, composición de la interfaz en GPU, dispositivos Metal por proceso y cachés de pipelines exportadas. El driver es `UniXNU/drivers/NativeAdreno`, que gestiona el arranque de la GMU, el anillo CP, los BO, los contextos SMMU de 4 KiB, las fences y la caché. Su README avisa de que la compilación de shaders es lenta.

## Decisiones del propietario

1. **Trust cache propia: aprobada** (30 oct.). Se añade un módulo del propietario con los CDHash del plugin Metal, Turnip y `adrenoprobed`. Los dos módulos originales de Apple se copian byte a byte.
2. **Correcciones de texto de sheng** (`text_fixups`, por ejemplo la del bloqueo ABBA de SpringBoard). **Sin decidir; no se aplican.**

## Etapa A: kernel (C33, CI run 41035846172, commit 312be99)

Commit 08090ec en la rama `sheng-security-trustcache`.

- **Driver.** NativeAdreno fijado en 5cf11357, la revisión de UniXNU 82dd277 contra la que está escrito `GpuPowerProbe.cpp` de sheng d92e7996. Se compila con su kit GMU (`ShengGmu*.c`, AdrenoFirmware, ArmSmmu4K, AdrenoPM4). `CONFIG_XNU_NATIVE_ADRENO=y`. No instala personalidad: nada se ejecuta sin `sheng-gpu-power`.
- **Cabeceras generadas.** `ci/gpu/ShengGmu{,Votes,CommandDb}Source.h` se generaron en WSL con los scripts de sheng (`prepare-sheng-gmu*.py`), a partir de las fuentes Linux fijadas en UniXNU y del DT de sheng. Hashes en `ci/x910-gpu-inputs.json`. Solo contienen valores del SoC:
  - ventanas GMU/GPU;
  - secuencia RSC/PDC;
  - OPP;
  - cmd-db en **0x81c60000**, la misma dirección leída en la X910 para el táctil.
- **Firmware.**
  - `gmu_gen70200.bin` y `a740_sqe.fw` se descargan del árbol fijado de sheng-firmware (2c1e2729) y se comprueban por hash.
  - El GMU es **idéntico byte a byte** al de la partición vendor de la X910 (1a2a419c…).
  - El SQE es el que usa sheng (75380 bytes). El de Samsung es otra revisión (76724 bytes, 96fee336…).
- **Sonda.** `GpuPowerProbe.cpp` de sheng se compila **sin cambios**. Escribe sus resultados en las filas `boot_progress_ext` que sheng dibuja en pantalla. Aquí esas filas las define `X910LegacyDisplayProbe.cpp`, y van:
  - al informe de Data cada 2 s durante 4 min, si cambian;
  - a cada ronda del informe normal.
  La sonda arranca **60 s después de Data** (lección del táctil en C24) y espera además 10 s propios.
- **Zap shader.**
  - La entrada 1e pasa `sheng-gpu-zap=0`; la 1g usa el zap.
  - El kernel lleva un hueco vacío de 16 KiB (`X910ZAPCARRIER01`). Se rellena localmente con `tools/fill_x910_zap_carrier.py`, que se ejecuta desde `build_ufs_root_candidate.sh` con `X910_ZAP=1`.
  - El zap es el de Samsung (`a740_zap.mbn`, 803d0f79…, firmado para su TrustZone). Se guarda solo en local, en `artifacts/gpu-inputs/`, y nunca va al repo público.
  - Su ELF pasa las mismas comprobaciones que hace la sonda: 3 cabeceras, segmento de hash y 4 KiB cargables dentro de `gpu_micro_code_mem` 0x9b09a000. El DT del port Ubuntu de la X910 no mueve esa reserva.

### Menú preparado (`config/x910-ufs-root.toml` 9fa9e153…, copia anterior en `-before-c33`; entradas 5, 6 y 7)

| Entrada | Argumentos añadidos a 1b | Qué hace |
| --- | --- | --- |
| 1e | `sheng-gpu-power=9 sheng-gpu-zap=0` | Cadena completa, con cada paso condicionado al anterior: relojes, CX, contexto SMMU de la GMU, arranque en frío de la GMU, GX, inicialización del CP y escritura de prueba, IRQ y publicación |
| 1f | `sheng-gpu-power=3` | Solo enciende CX y lee el SMMU de la GPU. Es la alternativa si 1e se cuelga pronto |
| 1g | `sheng-gpu-power=9` | Como 1e, con el zap de Samsung (`sheng-gpu-zap` por defecto, 4) y salida del modo seguro del CP |

Lectura del resultado: `tools/scan_x910_report_file.py OUT.json` desde TWRP. Hay que buscar las líneas `GPU mode=… stage=…` y `GPU4`…`GPU7`, que son las filas de sheng. Su formato está descrito en la cabecera de `GpuPowerProbe.cpp`.

## Etapa B: userland Metal (compilado en CI)

`ci/x910-metal-userland.py` se activa en la rama `x910-metal-userland` con `ci/x910-metal-userland.request`. Ejecuta en el runner macOS los scripts de UniXNU sin cambios, con el árbol de sheng superpuesto como hace UniXNU al montar un dispositivo:

1. Turnip, es decir Mesa freedreno con backend Darwin, en la revisión 85fda3b3 y con sus 8 parches registrados. Se compila para el host y para iOS.
2. El puente Rust metal2vulkan (toolchain 1.98.0).
3. `build-adreno-metal-plugin.py`.

El userland usa NativeAdreno 5cf11357, NativeMetal ff0c70d7 y NativeMobileDisplay c031d882, la misma ABI que el kernel.

**Resultado: run 41039828837, BUILT** (artefacto q2q-xnu-source-78, copia en `artifacts/gpu-userland-c1/built`).

| Pieza | Tamaño | CDHash |
| --- | --- | --- |
| `NativeAdrenoMetal` | 21,7 MB | 69550bba… |
| `libvulkan_freedreno.dylib` | 17,3 MB | d5d0f0bb… |
| `adrenoprobed` | 142 KB | 1d85d1d8… |

Los tres llevan firma ad hoc con páginas de 4 KiB. `tools/make_x910_gpu_addon.py` recalcula los CDHash desde la firma real de cada fichero y coinciden con `trust.json`.

Las pruebas de host de UniXNU pasan, salvo:
- Dos cualificaciones de caché que necesitan `default.metallib` de QuartzCore de Apple y no se ejecutan, porque ese fichero no puede ir al runner público.
- El test de muestreo del watchdog con un `BoAlloc` bloqueado 17 s, que falla en el runner. La secuencia del plugin en sí (relleno, pipeline de cómputo, render pass) pasa.

**Productos locales** (en `artifacts/gpu-userland-c1`):
- `x910.gpuaddon` **02f2a5df…** (12,1 MB, NGPUADD2, 8 ficheros, sin `--publish`).
- `owner-trust.bundle` **1cd9853d…**: módulo del propietario con los 3 CDHash más los dos módulos originales de 7416ca4f… byte a byte.

## Herramientas locales preparadas

- `tools/make_x910_owner_trust.py <trustcache original> <trust.json> <salida>` crea el módulo del propietario y le añade los dos módulos originales sin cambios. Usa las mismas comprobaciones que `ValidTrustCaches` de DarwinBoot. Probado con CDHash ficticios: acepta el paquete y rechaza uno con un byte original alterado.
- `tools/update_ufs_root.py … --owner-trust <bundle>` instala ese paquete en lugar del original. Antes comprueba que los módulos originales del candidato están byte a byte, y lo deja anotado en el registro.
- `tools/prepare_ufs_root_adt.py --gpu-addon` añade el marcador `GpuAddon`. Nuestro DarwinBootUfsDma **ya** lee `kernel-ufs-root.macho.gpuaddon` (formato `NGPUADD2`). Si el marcador existe y falta el fichero, rechaza el arranque, así que van siempre juntos.

## Candidato de la etapa Metal (preparado, sin instalar)

`artifacts/xnu-ufs-root-c33-gpu`:
- Mismo kernel de CI que C33, con zap y políticas: **39775bbb…**.
- Además prelinka **IOGPUFamily e IOSurface** (`X910_GPU=1`). El conjunto de kexts queda como el de sheng.
- ADT **bac83e43…**, con el marcador `GpuAddon` (`--gpu-addon`).
- Auditorías de display y pila: PASS.
- La ABI del acelerador se comprobó de nuevo en este kernel final: hash del texto de IOGPUFamily y las 4 entradas.
- Sin QEMU: el ADT exige el addon.

Instalación, solo después de las pruebas del táctil y de la GPU en el kernel:

```
python tools/update_ufs_root.py artifacts/xnu-ufs-root-c33-gpu --previous <registro del despliegue de C33> --owner-trust artifacts/gpu-userland-c1/owner-trust.bundle --gpu-addon artifacts/gpu-userland-c1/x910.gpuaddon
X910_MENU=config/x910-ufs-root-metal.toml python tools/update_ufs_config.py 9fa9e153d5d381562cc40150bef2fe2fc11b4b476c3aa3e1a1497bcbc040e5e3
```

El menú Metal **69b0b185…** es el de C33 más la entrada **8 (1h)**: `sheng-gpu-power=9 sheng-gpu-metal=1 sheng-gpu-addon=1 sheng-fb-gpu=1`. En este paso el addon va sin `--publish`: el plugin está disponible, pero backboardd no compone el sistema con él. El siguiente paso sería generar el addon con `--publish`.

## Pendiente (en hardware, por este orden)

1. **Táctil (entrada 4) con C33.** Lo pidió el propietario antes que la GPU.
2. **GPU en el kernel con C33.**
   - Entrada 5 (1e): objetivo `C10 ok` en la fila 7, la escritura de prueba del CP.
   - Entrada 6 (1f): solo si la 5 se cuelga pronto.
   - Entrada 7 (1g): zap de Samsung, `Z4` en la fila 2.
3. **Metal.** Instalar `xnu-ufs-root-c33-gpu` con addon y trust cache, y el menú Metal (entrada 8). Qué comprobar en el informe:
   - montaje del addon: `native_gpu_addon*_stage`;
   - publicación del acelerador;
   - ejecución de `adrenoprobed`, según el observador de exec de la sonda.
4. **Composición del sistema por Metal.** Addon con `--publish` (y `--clients` si hace falta). Ese addon necesita una trust cache nueva solo si cambian los binarios.
5. **Nota.** Sheng ofrece `adrenoprobed` también con el nombre de los trabajos `com.apple.bluetoothd` y `com.apple.iomfb_fdr_loader`, a través de la superposición de solo lectura sobre `/System/Library/LaunchDaemons`. Ningún binario de Apple cambia, pero esos dos trabajos dejan de ejecutar su programa original mientras `sheng-gpu-addon=1` esté activo.
