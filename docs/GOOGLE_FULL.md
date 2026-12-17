# GM8 RC3: optional Google Full extension

The base MindTheGapps Android 11 tree is unchanged. The independently staged
extension imports 12 signed APKs from the user's pinned eleven checkout.
No Google APKs are redistributed in this device repository. The archive is a
third-party mirror: signature verification is not independent proof of every
app's provenance. Google Phone's own signer is pinned to the independently
published SHA-256 certificate fingerprint, rather than comparing against the
unrelated GMS/Play Store signer. The optional --dialer-reference verifies it
against a trusted stock/Play Store APK. Use only Google apps you are authorized
to include, and compare signer identities with trusted Google/stock APKs
before release.

From the Android source root:

    python3 device/gm/GM8_sprout/tools/setup-google-full.py ~/android/gapps-full-source/pe11-gapps
    source build/envsetup.sh
    lunch lineage_GM8_sprout-userdebug
    m nothing

The helper verifies the exact git objects, package IDs, API 30 signatures,
existing Dialer support JAR and existing allowlist, and the Chrome/Trichrome
static library name, version and signer dependency. It copies presigned APK
bytes without build-time transformation. It refuses a conflicting existing
extension directory or missing dependency. Do not bypass failed checks.

When staged, the product includes Google Phone, Contacts, Messages, Gboard,
Gmail, Maps, Photos, YouTube, Drive, Calendar, Chrome and Trichrome. Keep the
existing GMS/GSF/Play Store, Setup Wizard, Launcher, Dolby, AOSP WebView,
Telephony and Telecom. Google Phone replaces AOSP Dialer; Google Contacts
replaces only Contacts UI, not the content provider. Google Messages is set
as default through framework configuration. The overlay verifies and sets
the Google Dialer exported compatibility alias (com.google.android.apps.dialer.extensions.GoogleDialtactsActivity) and direct-boot-aware InCallService names in Telecom. The alias itself need not declare ACTION_DIAL: its target must exist, and an enabled/exported activity in the same package must handle ACTION_DIAL.
The normal/emergency system dialer is thereby changed, not just the user
role. Do not ship before testing lockscreen access, ordinary incoming and
outgoing calls, in-call controls, role resolution and emergency-call routing
in an authorized test environment. Never place an unnecessary real emergency
call. Keep the known-good earlier build available for recovery.

Chrome and the other legacy APKs need updates where available; do not treat
this historical bundle as current or security-patched. Check actual built
image size against the existing 3 GiB partition. Verify final APK bytes
against vendor/gm8_google_full/SHA256SUMS before flashing.
On a dirty upgrade the old role holders may persist: inspect the actual
role and the Telecom dumpsys rather than assuming new defaults took effect.

The importer and generated XML have been checked using synthetic inputs and
Python syntax checks, not the user hardware or actual full build.
