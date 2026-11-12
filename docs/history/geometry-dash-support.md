# Geometry Dash: requisitos observados

IPA del propietario: `C:\Users\agcar\Downloads\IPAs\Geometry_Dash_2.208_r7r5rxaj.ipa`. Inspección de solo lectura: versión2.208, bundle `com.robtop.geometryjump`, un ejecutable arm64 subtipo0 y `cryptid=0`. No se ha instalado, modificado ni reempaquetado la IPA. Informe reproducible en `artifacts/game-support/geometry-dash-inspection.json`; auditor `tools/game-support/inspect_ipa.py`.

Usa OpenGLES/EAGLContext/CAEAGLLayer y cocos2d; no se detectó Metal directo. Importa unos80 símbolos gráficos, incluidos shaders GLES2, VAO OES, mapbuffer OES, discard EXT y multisample APPLE. El campo `opengles-1` de Info.plist no representa todo lo usado. Mínimo plist10.0, LC_BUILD_VERSION12.0. iAd y AssetsLibrary son dependencias fuertes que habrá que comprobar en27. Hay3126 PNG y no se detectaron pvr/ccz/ktx/astc.

Metal del compositor no demuestra OpenGL ES acelerado para este juego. MetalANGLE estándar usa MGLContext/MGLLayer: instalarlo por sí solo no redirige EAGL de una IPA existente. Un adaptador requiere pruebas propias y preservar los binarios Apple y su validación.

Se ha escrito una sonda propia `experiments/game-support/gles_probe.mm` con constructor `tools/game-support/build_gles_probe.py`: contexto GLES2, shaders, framebuffer/readback y extensiones, informe round1500. Aún sin compilación macOS ni prueba en hardware. No asumir que su existencia implica compatibilidad del juego o buen rendimiento.
