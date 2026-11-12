# Port upstream Tab S9 Wi-Fi y candidata X910 v6

**Actualización:** v6 se detuvo visualmente al cargar ClockDxe y el usuario informó de un reinicio. Se ha [preparado y flasheado v7 con diagnóstico dentro de Clock](uefi-v6-fallo-v7-diagnostico.md), pendiente de prueba.

22 de octubre de 2026. La pista del usuario se comprobó contra repositorios nuevos, sin actualizar ni sobrescribir los árboles antiguos de Windows ARM o la base WSL de trabajo.

## Fuentes exactas

- Mu-Silicium: `42fe563791e51bf5500c2e470ed294ca0c94b97c`, 21 de octubre de 2026. [Plataforma gts9wifi](https://github.com/Project-Silicium/Mu-Silicium/tree/42fe563791e51bf5500c2e470ed294ca0c94b97c/Platforms/Samsung/gts9wifiPkg).
- Submódulo Device-Binaries exigido por ese commit: `a1501e0c2e642d6ac0d8f52c85af2a67b75a7799`, 4 de octubre, asunto `gts9wifi: Initial support (#202)`. [Binarios gts9wifi](https://github.com/Project-Silicium/Device-Binaries/tree/a1501e0c2e642d6ac0d8f52c85af2a67b75a7799/gts9wifi).
- La [tabla de estado de esa revisión](https://github.com/Project-Silicium/Mu-Silicium/blob/42fe563791e51bf5500c2e470ed294ca0c94b97c/Status.md#samsung-galaxy-tab-s9-wi-fi) marca display, almacenamiento interno, botones, USB dispositivo y mass storage como funcionales. USB host/PD y arranque Windows/Linux figuran no funcionales; SD no verificada. Es la declaración del proyecto para SM-X710, no una validación nuestra de SM-X910 ni soporte iPadOS.

Se exportaron 57 archivos relevantes a `sources/mu-gts9wifi-reference/`, con hashes en su `manifest.json`. Las copias Git se conservan en `sources/Mu-Silicium-upstream-20261022` y `sources/Device-Binaries-upstream-20261022`. Se usó exportación por objetos Git tras problemas de checkout parcial en Windows. El script `tools/audit_mu_gts9wifi.py` reproduce el informe [de comparación](mu-gts9wifi-audit.json).

## Qué aporta

Los 16 PE exportados —incluidas variantes stock/parcheadas de Clock y UFS, NPA, VCS, RPMh, ICB, CmdDb, Env, PwrUtils, ChipInfo, PlatformInfo, DAL, HWIO y SMEM— son idénticos byte a byte a los binarios de la base dm2q que ya teníamos. No aparece un ClockDxe nuevo que por sí solo corrija el bloqueo anterior.

| Área | Upstream gts9wifi | X910 hasta v5 | Acción v6 |
|---|---|---|---|
| Clock | ClockDxe completo parcheado | ClockStubDxe; aceptaba frecuencias sin programarlas | Usar ClockDxe completo |
| Hilo display | EnableDisplayThread=1 | 0 por experimentos previos de scanout | Probar 1 con Clock nativo |
| Multithreading | 1; ocho CPU | Igual | Conservar |
| UFS base | Mismo UFSDxe parcheado heredado | Base idéntica con instrumentación v2–v5 | Mantener la instrumentación para observar el nuevo estado |
| USB/placa/memoria | Específicos de la Tab S9 | Específicos de la Ultra | Conservar los de X910 |

El resto de entradas de ConfigurationMap coinciden. ClockDxe parcheado tiene hash `46a5fe726e6c31177a99a17c40ccbcfbf15db038a633e262a331251c6a41dd01`; su única modificación respecto al stock sigue siendo el NOP en RVA `0xc58c` que evita desactivar dependencias DCD. El UFSDxe upstream base tiene hash `f8c331b8a544f9422628186b480da5eb4fbfb3ffc0682213601692289469cc9a`; el incluido en nuestra v6 conserva los cambios v2–v5 y tiene otro hash, `caae7cdec867274940f35722ab92048bd1aa84a24ed4078718f9dc7b31095f35`.

La integración nativa deja la gestión de frecuencias, ramas, PLL y peticiones de alimentación al controlador OEM completo, en lugar de intentar reconstruir parcialmente sus votos de VCS/NPA con valores no calificados. **Que esa integración funcione en X910 sigue pendiente de prueba física.** En ensayos anteriores el mismo driver se detenía cerca de Clock/ICB o afectaba al scanout; por eso se añade una comprobación de frontera.

## Resultado físico v5 que motiva el cambio

Foto del usuario conservada en `artifacts/diagnostics/20261022-v5/failure.png`:

```text
X910 refclk: HW=50000000 CFG1=1c00052c -> 1c00052c
X910 RCG: AXI=1 UNI=1 ICE=1 AUX=1
X910 link: TX_FSM=1
ufs_error_log: 98
X910 wake: status=fffffffb TX_FSM=5
... tres DME_PEER_GET con arg2=a, HCS=10f, IS=404, HCE=1 ...
ufs_error_log: 55
ASSERT_EFI_ERROR (Status = Device Error)
```

El bit 26 de CFG1 ya estaba habilitado; esa hipótesis no resolvió el fallo. Los CFG RCG tienen selector XO y divisor /1, según el mapa SM8550, incluso después de las peticiones y enables UFS del stub. Esto prueba una carencia del stub; no es una medición física de frecuencia ni demuestra que sea la única causa del fallo.

## Implementación v6

`tools/apply_native_clock_reference.py` verifica la identidad exacta de ClockDxe con el upstream exportado, sustituye el stub en DSC/FDF/APRIORI y activa el hilo display. Añade `NativeClockProbe` inmediatamente después de Clock y antes de ICB:

```text
X910 v6: reached probe after native ClockDxe, before ICBDxe
X910 v6: native Clock protocol version=...
X910 v6: native Clock query ...
X910 v6: ... frequency=... status=...
X910 v6: after native Clock probe; next driver ICBDxe
```

El probe solo localiza y consulta el protocolo. Sus frecuencias son las reportadas por el controlador antes de que UFSDxe solicite su plan; no son medidas con contador externo. Si no aparece el primer mensaje, no se puede concluir automáticamente que ClockDxe esté bloqueado: también hay que considerar pérdida de salida de pantalla. El siguiente vídeo permitirá distinguir mejor esas rutas.

Se conservan memoria, framebuffer/panel Ultra, DTB, ocho CPU, política SMMU local, pila USB, protección de GPT y todas las LUN detectadas del proyecto. No se copian la imagen de arranque, memoria ni controladores de placa completos de SM-X710.

## Validación y flasheo

Build DEBUG correcto, 56 imágenes verificadas; PE AARCH64 del probe correcto. FV contiene byte a byte ClockDxe nativo y el probe. Se comprueba que el stub no figure en DSC/APRIORI/FDF ni su PE completo en FV. UFSDxe instrumentado, MassStorage, UniXNU y demás módulos conservan sus hashes. Empaquetado Samsung v4/96 MiB, DTB exacto X910, AVB NONE y Odin correctos.

- Backup v5: `backups/sm-x910-boot-before-uefi-20261022T191059Z/boot-before.img`.
- SHA backup: `651fb90727fdfc06078dc74221aae24f7dce325b409e50c307e1fe8da36de7e5`.
- Registro: `backups/sm-x910-boot-before-uefi-20261022T191059Z/record.json`.
- Imagen v6: `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261022-v6-native-clock-boot.img`.
- Hash leído completo desde boot después de escribir: `899b85765f9443f40a698d835b7d3e901cc5d53c35f915ba53a3e9096c24ec8c`, idéntico al PC.

Solo se escribió boot de SM-X910, serial <adb-serial>, después de comprobar identidad, firmware, tamaño y backup. GPT/LUN y otras particiones no se modificaron. Queda en TWRP, sin reinicio automático; v6 no está probada físicamente. Los backups y versiones anteriores se conservan.

Prueba siguiente: Reboot → System y grabar desde antes de reiniciar. Interesa ver si ClockDxe da paso a `X910 v6`, si el probe termina y qué muestra UFS después. Si aparece el menú, abrir `X910 UFS diagnostic and boot`; si se detiene, volver a TWRP tras registrar la última pantalla.
