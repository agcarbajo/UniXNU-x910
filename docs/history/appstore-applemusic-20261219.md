# Informe Técnico: App Store, Apple Music, Rendimiento y Rotación en SM-X910 (iPadOS 27.0.1)

**Fecha:** 2026-12-19 · **Dispositivo:** Samsung Galaxy Tab S9 Ultra Wi-Fi (`SM-X910`, SM8550) · **SO:** iPadOS 27.0.1 (`24A446`, `iPad17,3` / `J820AP`, `chip-id 0x8142`) · **Arranque:** GalaxyBoot (`EFI/GalaxyBoot/xnu.toml`, plantilla [galaxyboot-xnu-ipados27-round4.toml](../../menus/galaxyboot-xnu-ipados27-round4.toml), `sheng-data-persist=2`)

> Este documento separa compilación en host, cualificación con tests unitarios y observaciones en hardware físico SM-X910. No contiene credenciales, identificadores de dispositivo ni binarios propietarios de Apple.

---

## 1. Resumen de Resultados Verificados en Hardware

| Área | Estado | Evidencia / Notas |
|---|---|---|
| **Inicio de sesión Apple ID (2FA)** | **Verificado** | Inicio de sesión nativo completado con 2FA; sesión persistente intacta en `sheng-data-persist=2` a lo largo de las rondas `4A`–`4I`. |
| **Rendimiento, glitches y rotación automática** | **Resuelto** | `com.apple.locationd` habilitado en `storage/BootWatchdogPolicy.c` y `MESA_SHADER_CACHE_DIR` redirigido al contenedor sandbox de cada app en `tools/x910-apple-compat/x910_apple_compat.mm`. |
| **Descarga e instalación en App Store** | **Verificado (primer toque)** | **ChatGPT** (`374,1 MB`, Ronda 4F) y **TikTok** (`1,17 GB`, Ronda 4G al primer toque: `buyResp http=200 failType=none songs=1 kb=1`, `appstored_respawn=0`), ambos persistentes tras reinicios. |
| **Lanzamiento de apps cifradas (`cryptid=1`)** | **Límite DRM hardware** | `posix_spawn` devuelve `NSPOSIXErrorDomain Code=85` (`EBADEXEC`, XNU `mach_loader.c` `text_crypter_create`). Sin bypass DRM. |
| **Apple Music (catálogo, biblioteca, suscripción, estabilidad)** | **Funcional, 0 crashes** | Catálogo, biblioteca y estado de suscripción cargados; firma SAP 200 operativa (`ICSAPSession sign OK in=418 sig=501`); crash `SIGSEGV` corregido (`ips_prev=7 -> ips_after=7`). |
| **Reproducción cifrada en Apple Music** | **Límite DRM hardware** | Detenida en `subPlaybackDispatch` (`ICStoreServerError:5116` `MZFairplay.guidMidMismatch_message` / `5115`) y en `FairPlayIOKit.kext` (`FairPlayUtilities.cpp:44 status == -42651`, `AVFoundationErrorDomain:-11800`). Sin bypass DRM. |

---

## 2. Componentes Añadidos

- **`tools/x910-apple-compat/`**: librería dinámica `arm64e` (`libx910-apple-compat.dylib`) con hooks de AuthKit/AMS/Store (`x910_compat_auth.mm`, `x910_compat_store.mm`) y caché de shaders Mesa dentro del sandbox (`x910_apple_compat.mm`).
- **`tools/x910-anisetted/`**: demonio nativo `arm64e` en loopback (`127.0.0.1:6969`) que provee Anisette / Store AMD (12-hex para App Store y `/store?hw=<40-hex>` experimental para diagnóstico de Music) compilado contra `apple-auth` + MbedTLS externos.
- **`tools/x910-sapd/`**: firmante nativo `arm64e` en loopback (`127.0.0.1:8099`) para firmas HTTP SAP 200 (sin emulación Unicorn) compilado contra `apple-auth` + MbedTLS externos.
- **`patches/xnu-12377/`**:
  - `zzzzzzzzzzzzzzzz-x910-vmm-user.patch`: lista ampliada `x910_vmm_hide[]` (44 procesos).
  - `zzzzzzzzzzzzzzzzzzzzzzzzzz-x910-apple-compat-inject.patch`: inyección selectiva de `libx910-apple-compat.dylib` (desactivable con `x910-no-apple-compat=1`) y hook AMFI call-90 acotado a binarios de plataforma inyectados.
- **`storage/BootWatchdogPolicy.c`**: mantiene `com.apple.locationd` y daemons de App Store / AuthKit / APNs activos con entradas explícitas `<false/>` para migrar raíces persistentes antiguas.
- **`tools/host/gb_runner.py`** y **`rounds/apple-services/build_round4.py`**: despliegue seguro sobre GalaxyBoot (`EFI/GalaxyBoot/xnu.toml`), verificación SHA-256 y parametrización mediante `X910_ADB_SERIAL` y `X910_DEVICE_SERIAL`.

---

## 3. Límites FairPlay Hardware (Sin Bypass DRM)

Se ha preservado íntegramente la autorización legítima de Apple y no se ha implementado descifrado de ejecutables `cryptid=1` ni elusión de claves FairPlay Streaming:

1. **Apps de App Store (`cryptid=1`):** aunque el `.ipa` legítimo se descarga, verifica e instala correctamente en `/private/var/containers/Bundle/Application/`, XNU (`mach_loader.c` -> `text_crypter_create`) carece de claves hardware FairPlay en SM8550 y falla en `posix_spawn` con `EBADEXEC` (`error=85`).
2. **Audio cifrado de Apple Music:**
   - **Lease (`subPlaybackDispatch`):** `ICADIUtilities` nativo devuelve `ICFairPlayError:-45061`. Con `guid` de 40 hex el servidor responde `ICStoreServerError:5116` (`MZFairplay.guidMidMismatch_message`) incluso enviando `/store?hw=<40-hex>` (`apple-auth` `ProfileKind::store` usa `ProfilePlatform::windows = 2`); con `guid` de 12 hex se evita `5116` pero devuelve `ICStoreServerError:5115` por discrepancia con el `sbsync` de 724 bytes generado por `fairplayd.A2`.
   - **FairPlay Streaming HLS (`skd://`):** `FairPlayIOKit.kext` (`FairPlayUtilities.cpp:44`) registra `Assertion failure: status == -42651`, propagando `AVFoundationErrorDomain:-11800` / `NSOSStatusErrorDomain:-42651`.

---

## 4. Verificación en Host y Dispositivo

- **Host:** `python3 -m unittest discover -s scripts/tests -p "test_*.py"` — **190/190 tests OK** (incluyendo `storage/tests/test_seed_owners.c` con ASan/UBSan y `test_x910_platform_query.py`).
- **Hardware SM-X910:** Rondas `4F`–`4I` completadas con retorno autónomo a TWRP (`RB_QUICK`, `MOUNTED=0`), arranque de SpringBoard en `~101 s` en Ronda `4I` y `0` nuevos informes `.ips` en `Music`.
