# X910: configuración inicial de XNU

Actualizacion del 24 de octubre: ya existe kernel fuente compilado y consola/panic probados fisicamente; ver `../docs/xnu-source-build-20261024.md`. Para los nuevos builds se requiere CONFIG_XNU_DT_PANIC_REGION=y. Los argumentos actuales estan en configs/x910_bootstrap.args y el ADT con memoria enlazada requiere DarwinBootOwned.efi. Las notas siguientes describen la seleccion inicial de fuentes; todavia no existe payload iPadOS completo.

Candidato para compilar XNU 10063.141.1 / Darwin 23.6 desde la base local UniXNU `82dd277f51d5e5bb6430a51c13c3f8e5fafc5505`. No contiene kernel compilado, prelink cualificado, payload ni volúmenes iPadOS. No define userdata ni hereda los LBA de Xiaomi.

Se habilitan corecrypto, pthread, ArmDTPlatform, ArmCpu y temporizador nativo. Se deshabilitan UFS, GPU, visualización nativa, PMGR de sheng y montaje de Data. El framebuffer inicial llegará por GOP en los boot_args; el ADT publica únicamente el Cortex-A510 que ejecuta la UEFI y el GIC revisado del DTB Samsung.

Desde la raíz de este proyecto se ha verificado la selección de configuración:

```powershell
wsl -d Ubuntu -- /home/agcar/.local/bin/python3.12 sources/UniXNU/unixnu defconfig x910_bootstrap_defconfig -D device-x910 --out artifacts/xnu-bootstrap/unixnu-out
```

El Python predeterminado de Windows y el de Ubuntu son anteriores a 3.11; el CLI de UniXNU exige 3.11 o posterior. Python 3.12 ya está instalado en WSL. Esta selección no compila el kernel: el constructor actual requiere Xcode/macOS y varias dependencias que aún deben obtenerse a sus revisiones fijadas. El prebuilt de HackiOS es XNU 8796/iOS 16 y no es un sustituto de este objetivo iPadOS 17.

El ADT se genera y valida con `tools/make_x910_bootstrap_adt.py` y `tests/test_x910_bootstrap_adt.py`, desde las mediciones conservadas en `artifacts/kernel-preflight/`. La documentación completa está en `docs/xnu-preflight-20261024.md`. El generador incorpora un banco CHRP volátil basado en UniXNU-sheng; su licencia se conserva en `LICENSE.Unixnu`.

Falta compilar y cualificar el cierre de prelink antes de añadir `[kernel.prelink]` y `[payload]` al board.toml. No debe usarse `unixnu build all` como si este directorio ya describiera una imagen lista para arrancar.
