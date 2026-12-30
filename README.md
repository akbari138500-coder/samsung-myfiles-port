# Samsung My Files port (latest beta 15.6.10.9 target)
Port for non-Samsung arm64 Android 16 (CMF Phone 1). Latest build found
2026-12-30: 15.6.10.9 (2026-12-02, One UI 9.5 beta era, minSdk 36,
targetSdk 37, 66.18 MB). Galaxy Store stub API serves only stable
15.6.03.3 (many device/csc/sdk combos checked); fetch tries APKMirror
beta first, Galaxy official as labelled fallback (source.txt).
Patches: targetSdk 34 / minSdk 28, Samsung uses-library/feature
optional, sharedUserId/coreApp removed, generated stubs with
contract-safe defaults, sem* methods/fields neutralised, SEM=160000,
extractNativeLibs + legacy storage + largeHeap, locale shrink fa/en,
dex/.so deflate-9 repack (resources.arsc stored), v2/v3 signing.
Emulator smoke gate in CI. Public repo: CI signing key effectively public.
Samsung Cloud / Storage Share / Galaxy AI features need Samsung
account/hardware and will not work on CMF.
