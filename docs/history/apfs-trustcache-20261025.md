# Kernel sheng-security con trust cache y gate de launchd

25 de octubre de 2026. Siguiendo la metodología de la Xiaomi Pad 6S Pro (sheng),
se deja de parchear con *code-caves* la infraestructura de firma y se **compila
el kernel con ella activada**. Objetivo: que la validación de código de iOS
funcione de verdad en la Tab S9 Ultra (SM-X910). No ejecuta aún launchd/EL0 en
hardware; el bloqueo restante queda identificado con precisión.

## Kernel nuevo (CI como runner macOS)

El repo `agcarbajo/UniXNU-q2q` se usa **solo** por su runner macOS
(xcodebuild/xcrun/iig, inexistentes en WSL). Rama `sheng-security-trustcache`,
run 40147577495. El defconfig es el genérico CPU/plataforma (hardware
Qualcomm/q2q **apagado**) más tres opciones sheng:

- `CONFIG_XNU_TRUST_CACHE_RUNTIME=y` — compila `trust_cache_runtime_init()` +
  `load_static_trust_cache()` en `kernel_bootstrap_thread` (antes se eliminaban
  en builds BCM2837, dejando `trust_cache_rt_lock` sin inicializar → el panic
  del lock que bloqueaba el exec).
- `CONFIG_XNU_NATIVE_CS_HASH_CACHE=y` — deriva autenticadores de 4 KiB desde los
  bloques de 16 KiB verificados del CodeDirectory original (binarios iOS firmados
  a 16 KiB sobre un kernel de 4 KiB).
- `CONFIG_XNU_DT_PANIC_REGION=y` — respeta la región de pánico del ADT y evita el
  acceso al buffer BCM2837, sustituyendo el parche binario frágil.

Kernel fuente: SHA-256 `1fbc44d822dd7e7069b11225b53d2742fcf2a3e7b776863b06b228546444857d`.
Símbolos confirmados: `cs_native4k_prepare`, `trust_cache_runtime_init`,
`load_static_trust_cache`, `query_trust_cache`.

## Entrega del trust cache (como sheng)

`tools/build_trustcache_sidecar.py` empaqueta la **StaticTrustCache v2 real** del
IPSW 21H461 (`044-76040-038.dmg.trustcache`, versión 2, 2478 entradas, binarios
del sistema) en el *bundle* que DarwinBoot valida (`ValidTrustCaches`) y copia a
`/chosen/memory-map/TrustCache`. El ADT añade ese placeholder
(`add_memory_map_placeholder`). El loader en la ESP es idéntico
(`ac5637d6…`) al usado en QEMU, con soporte de sidecar `<kernel>.trustcache`.

## Resultado en QEMU

`tools/prepare_apfs_trustcache_candidate.py` + `observe_apfs_trustcache_exec_qemu.py`.

- **Con `--qemu-vmm-present`:** se alcanzan todos los hitos —
  `trust_cache_runtime_init`, `load_static_trust_cache`, `vfs_mountroot`,
  `exec_mach_imgact`, `query_trust_cache`— y **launchd llega a EL0** (backtrace:
  `fleh_dispatch64_common → sleh_synchronous → mach_syscall →
  __kernelrpc_mach_vm_allocate_trap`, es decir dyld pidiendo memoria desde
  espacio de usuario). Sin panic.
- **Sin `--qemu-vmm-present`** (representativo de hardware): panic
  **"AMFI: No PMGR?"** desde el latch asíncrono de developer-mode de AMFI, que
  busca el servicio `ApplePMGRNub` inexistente en el ADT Samsung. La declaración
  de VM era lo que hacía a AMFI saltarse ese requisito.

**Conclusión:** el bloqueo real en hardware es AMFI ⇒ `ApplePMGRNub`. La solución
sheng es `CONFIG_XNU_SHENG_PMGR` + `ShengPlatformPower.cpp` (publica el nub Apple
original con un proveedor que devuelve `0xffffffff`/no-op, sin power management
real). Pendiente: su archivo tiene dependencias de CI (necesita el kernelcache
para `audit-amfi-pmgr-contract.py`).

## Candidato físico con gate (para probar YA)

`tools/prepare_apfs_trustcache_gated_candidate.py` instala un gate en el sitio
`bl _load_init_program` de `bsdinit_task`: si el trust cache estático está
cargado y crypto/PRNG listos (APFS ya montado en ese punto), espera 6 s y pide
PSCI SYSTEM_RESET; si no, ejecuta la llamada original y sigue el flujo normal.
No se altera ningún byte ejecutable de Apple.

Cualificación QEMU (`tools/verify_trustcache_gate_qemu.py`, sin vmm-present):
`gate_smc_reached=true`, `fell_through=false`, `panicked_before_gate=false`,
`trust_cache_static_loaded=true` → **passed**. Es decir, el gate se alcanza por
la ruta de éxito con la trust cache de 2478 entradas efectivamente cargada,
antes de cualquier panic de PMGR.

Candidato: kernel SHA-256
`d19ebbd024a6fbfbdfe92c80462cfbaa39af74a0b21993af6540e2ebb0233dc2`, ADT
`12ab6f053a11900b864a9922f0e0866496266ed441d4ad533ab7900a5f13127e`, sidecar
`c9e50d678793ecaf8329ce022856c23c27775333181becb130c73ea93f376d17`.

## Qué significará la prueba física

Menú **"APFS + trust cache launchd gate (6s reset)"** (default). Reutiliza el
`restore-apfs.img` ya verificado en la ESP; no se reescribe boot ni GPT. La
entrada previa de montaje se conserva como control.

- **Reinicio a los ~6 s** ⇒ en hardware real: el kernel sheng-security arranca,
  `trust_cache_runtime_init` + `load_static_trust_cache` cargan la trust cache,
  APFS monta el volumen y se llega al lanzamiento de launchd. Hito nuevo sobre la
  prueba anterior (que solo montaba).
- **Panic legible** (render de pánico por DT panic region) ⇒ el bloqueo de AMFI/
  PMGR esperado; diagnóstico, no cuelgue.

Etapas: montaje APFS ✅ · runtime de trust cache + carga ✅ (QEMU; a confirmar en
hardware) · preparación de exec ✅ · **exec de launchd a EL0** ✅ solo en QEMU con
VM · EL0 en hardware ❌ (pendiente PMGR). Siguiente paso: `SHENG_PMGR` +
`ShengPlatformPower` para publicar `ApplePMGRNub` y completar launchd en la Tab.
