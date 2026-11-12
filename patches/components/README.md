# Shared component changes

These series preserve local commits and working-tree changes from the X910
workspace. Check out each base, apply `series/*.patch` in order with `git am`,
then apply `zz-working-tree.patch` with `git apply`. UniXNU gitlink updates
reference local component commits; recreate those commits or update the pins.
The snapshot has not been tested as a clean rebuild.

| Repository | Base | Local commits | Working-tree patch |
| --- | --- | ---: | --- |
| [Adreno740](https://github.com/UniXNU/Adreno740) | `6fa7bae2a5b3b523e790eb3e0348af4d98969e4d` | 2 | yes |
| [AdrenoMetal](https://github.com/UniXNU/AdrenoMetal) | `243d63c` | 13 | yes |
| [AppleKeyStoreState](https://github.com/UniXNU/AppleKeyStoreState) | `42ff83e08b2265fe741d4adaf084bebe003452ba` | 0 | yes |
| [ArmCpu](https://github.com/UniXNU/ArmCpu) | `93a5030c5d983d0ef90f0fca93879d6e36ad1ba8` | 0 | yes |
| [GopFramebuffer](https://github.com/UniXNU/GopFramebuffer) | `e47c1b8de169cd2bd0b885c7d85e433010e3cdf2` | 3 | yes |
| [XnuPrelink](https://github.com/UniXNU/XnuPrelink) | `b1888c12456c46a2226d63c794465dfcee08d465` | 0 | yes |
| [UniXNU](https://github.com/UniXNU/UniXNU) | `82b847c4ac3f68a57024b3082ffa3a03442defd9` | 17 | yes |
| [UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng) | `965460a9ac1715636c769634fd0d69f58b2bd0f9` | 1 | yes (unixnu.lock) |
| [UniXNU-sm8550-common](https://github.com/UniXNU/UniXNU-sm8550-common) | `a9f45dc60c035084b95463781538380f4c3606c9` | 0 | no |
