# Exec de launchd: AMFI y trust cache (diagnóstico QEMU)

25 de octubre de 2026. Partiendo del montaje APFS físico ya confirmado
(`docs/apfs-mount-20261025.md`), se observa en QEMU la preparación del `exec`
del primer proceso. **No hay ejecución EL0 ni launchd corriendo todavía**;
esto es diagnóstico de emulador, sin instalación física.

## Candidato observado

`artifacts/xnu-apfs-amfi-candidate/` (kernel SHA-256
`1e9da6c10d50719e8594659afb3ab238ecd16be642645ab7eb84a11ee4199f89`),
preenlazado con APFS + compresión Apple + `AppleMobileFileIntegrity` y el
inicializador temprano AMFI del contrato upstream. Observador:
`tools/observe_apfs_amfi_exec_qemu.py`, con dos opciones nuevas `--qemu-vmm-present`
y `--timeout`, breakpoints hardware y lectura de registros/pila sin modificar el
guest. La evidencia nueva vive en `qemu-exec-trace-vmm/` (gdb.log, result.json).

## Contrato ADT de la política AMFI

El DeviceTree Apple original de j120ap declara `/chosen/amfi-only-platform-code`
(uint32). El generador QEMU upstream `make-dt.py` ya expone `--amfi-platform-only`;
se añade al observador. Efecto comprobado:

- **Sin** la propiedad: panic `AMFI: No PMGR?` (`ConfigurationSettings.cpp`). El
  desensamblado del código Apple inalterado confirma que, fuera de la política
  *platform-only*, AMFI busca el servicio `ApplePMGRNub` — energía Samsung
  inexistente. La propiedad lo evita por contrato real, sin quitar asserts.
- **Con** la propiedad (+ `--qemu-vmm-present`, verdad sobre el entorno QEMU, no
  dato Samsung): AMFI supera su init temprano.

El recurso Samsung equivalente de `ShengPlatformPower.cpp`/`audit-amfi-pmgr-contract.py`
queda como alternativa a nivel de hardware; la política por ADT es la vía mínima
y es la que publica la propiedad real del dispositivo objetivo.

## Progreso del exec y panic actual

Con la política aplicada, en orden observado para `/sbin/launchd`
(`/usr/appleinternal/sbin/launchd.development` da ENOENT 2, normal):
`namei=0`, `getattr=0`, `mac_check_exec=0`, `authorize=0`, `read_header=0`,
y **`exec_mach_imgact` entra**. El nuevo panic, más avanzado:

```
"Taking non-sleepable RW lock with preemption enabled"  (lock_rw.c:0x578)
_lck_rw_lock_shared → _query_trust_cache → AppleMobileFileIntegrity
 → _mac_vnode_check_signature → _ubc_cs_blob_add → _load_code_signature
 → _parse_machfile → _exec_mach_imgact
```

Es decir, AMFI valida la firma de launchd y consulta el trust cache
(`query_trust_cache` type=1, cdhash `1d52c697 47df fc4b 1937 d241 bdbc 9cee 3b22 df18`).

## Causa raíz

El defconfig CI (`artifacts/xnu-macos/q2q_ci_defconfig`) compila **sin**
`XNU_TRUST_CACHE_RUNTIME`. En build `BCM2837` eso elimina del
`kernel_bootstrap_thread` (entre `dtrace_early_init` y el lockdown) las llamadas a
`trust_cache_runtime_init()` y `load_static_trust_cache()`. Ambas funciones siguen
en el binario (`_trust_cache_runtime_init` `0xfffffff007721344`,
`_load_static_trust_cache` `0xfffffff007721adc`), pero su `trust_cache_rt_lock`
(`0xfffffff007b1af58`) nunca recibe `lck_rw_init`. Al validar launchd, AMFI toma ese
rw lock sin inicializar → panic.

## Entrada que falta suministrar

La cdhash consultada está en la **RestoreTrustCache** real del IPSW,
`044-75545-038.dmg.trustcache` (verificada:
`377229a6742e4cbe0f91375c31ce23a7045428a5098ce1a7253d279862aae66b`). Formato
**versión 1, 267 entradas de 22 bytes** (caché legacy de restore). Las otras dos del
IPSW son versión 2 (StaticTrustCache 2478, Cryptex SystemTrustCache 76) y **no**
contienen la cdhash de este launchd. Hoy ninguna se entrega al kernel.

Decisión real a resolver antes de un candidato físico: `ValidTrustCaches` de
DarwinBoot y `load_static_trust_cache` esperan **versión 2** por módulo, mientras la
RestoreTrustCache es **versión 1**. La ruta correcta es la de caché *legacy* de XNU
(`load_legacy_trust_cache`), hoy condicionada por plataforma. No se debe falsear la
versión ni desactivar la comprobación de firma.

## Estado por etapas

- Montaje APFS: ✅ físico.
- Preparación de exec (namei/firma hasta `exec_mach_imgact`): ✅ QEMU.
- Exec exitoso de launchd: ❌ (bloqueado en trust cache / lock no inicializado).
- Ejecución real EL0 / launchd: ❌.

Nada instalado en la tablet; conserva la prueba de montaje. Siguiente paso:
candidato que inicialice el runtime de trust cache y entregue la RestoreTrustCache
real por la ruta legacy correcta, verificado primero en QEMU.
