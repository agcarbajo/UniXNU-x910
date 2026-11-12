# Preparación de iPadOS 27 — 4 de noviembre de 2026

Autorización del propietario: preparar y probar iPadOS 27 con identidad de iPad Pro reciente de 13 pulgadas; reemplazar iPadOS 17 cuando la prueba esté preparada. Prioridad: táctil, WiFi, GPU, botones y después los demás dispositivos y rendimiento. No se ha reemplazado todavía la instalación17.

## Inputs y código

Checkout separado `sources/UniXNU-ipados27`, HEAD observado `82b847c`. Perfil upstream `ipados-27.0.1-24A446`, identidad iPad17,3 / j820ap. Manifiesto obtenido de CDN Apple y guardado en `artifacts/ipados27-inputs/ipsw/24A446/BuildManifest.plist`; metadatos y hashes en `inputs.json` de ese directorio. Herramienta reproducible: `tools/ipados27/fetch_inputs.py`.

Kernelcache descomprimido: arm64e, MH_FILESET, 80035840 bytes; SHA-256 `38e6d9fa5f789b8228f4617ef4c6d2a3fd8ab564abdc9b62920f1db53fc1780a`, coincide con el pin del perfil. También se han obtenido DeviceTree y las trust caches. No se han descargado aún OS/SystemOS completos: 8,254 GB y 2,349 GB respectivamente, AEA. La IPSW completa tiene 11654176243 bytes. Para los inputs grandes se ha elegido `F:\Codex\X910-iPadOS27`, con espacio disponible, en lugar de ocupar C:.

## PAC pendiente

Generador `tools/ipados27/make_pac_probe.py`, salida `artifacts/ipados27-pac/X910PacProbe.inc` y assembly asociado. Código preparado, no integrado ni ejecutado. Requiere revisar el hook de recuperación de excepciones y la difusión por CPU antes de compilarlo. La sonda distingue EL1 de EL0, y no demuestra aún claves nuevas ni PAC en EL0. Nunca debe declararse compatibilidad27 basándose únicamente en los flags paca/pacg de Linux.

## Integración pendiente

El upstream actual separa SoC/componentes y usa Adreno740/AdrenoMetal/GopFramebuffer, además de WiFi mainline. No existe todavía candidato X91027 ensamblado, kernel27 cualificado ni prueba de hardware27. Faltan perfil X910 aislado, integración UFS/retorno, ABI de los componentes Apple27 y arranque mínimo antes de los controladores prioritarios.

Safari17 aporta una lección reutilizable: publicar las rutas canónicas Cryptex además de la unión raíz. Upstream27 ya tiene `patches/xnu-12377/zzyb-native-cryptex-os-view.patch`; revisar su implementación separada de System/usr antes de portar la variante17.

Los agentes de preparación y de juegos se detuvieron por límite de uso del servicio. Sus archivos locales se conservan; su trabajo incompleto no equivale a un build verificado.

## Volúmenes grandes

`tools/ipados27/fetch_volumes.py` descarga los miembros seleccionados a F:, sin acceso a la tablet. SystemOS AEA descargado: 2348810240bytes, SHA-256 `ece368c2ad4c625abaa3b0e7afdcd6543d3863e06d9ad0fb717be8a09661bf36`; registro en `F:\Codex\X910-iPadOS27\volume-inputs.json`. OS AEA8254390272bytes continúa descargándose. Falta descomprimir AEA con el procedimiento upstream (requiere macOS/aea e ipsw); ningún volumen se considera imagen APFS utilizable hasta verificar el resultado. El registro de descarga contiene origen, miembro, tamaño y hash; no se han subido imágenes Apple al repositorio.

Descarga completada de ambos miembros: OS AEA8254390272bytes, SHA-256 `ada8410520eefa0b4dfda5f8881a7a3a6c908f7705c734837b6a9c1ef267ebdd`. El registro `volume-inputs.json` conserva ambos componentes completos. Continúa pendiente el paso AEA/APFS y el candidato de arranque27.

Actualización verificada por root: las imágenes extraídas enF existen y sus hashes calculados completos coinciden con el perfil: OS9613344768bytes SHA256 `8a12cdad43f8f0d33dadcf01a800a560222baf40c05f71374c460ba57ba3a739`; SystemOS6016729088bytes SHA256 `d5b4873d35c85f96eaafaa31c59602b485afe33b5067eff1af67ba31204cdb4a`. Evidencia `artifacts/ipados27-inputs/plain-volume-verification.json`. La extracción dejó de ser pendiente; quedan perfil/controladores, sonda PAC y construcción del candidato X91027. No se ha desplegado27.
