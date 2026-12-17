# GM8 RC3 staging (not yet validated)

Starting from RC2 plus its persist file_contexts fix.
Runtime evidence: cpuset and memory controllers mounted, legacy persist alias
has rootfs label, physical modem and DSP partitions mounted in slot B.
The SIM was intentionally absent; no radio changes are proposed.

- Install the legacy firmware/DSP symlinks in the system-as-root image with
  exact symlink labels. Do not alter the actual partition mounts or file labels.
- Remove redundant root mountpoint creation and writes to the persist symlink.
- Create the camera cpuset during init before class main services; retain 0-3.
- Allow the vendor poweroffalarm app to traverse the parent of its existing
  persist_alarm_file directory, without additional read/list or write grants.

Runtime checks confirm /vendor/bt_firmware exists; include its legacy alias.
The kernel exposes live temperatures (mixed degrees C and millidegrees C),
thermal-engine is running but its stock configuration is empty, and HAL 1.0
reports no temperature entries. Root mountinfo reports major:minor 179:26.
GMS is installed in system/product/priv-app and requests WRITE_DEVICE_CONFIG;
verify the allowlist package and loaded permission before changing privileges.
Pending: thermal HAL reporting, root mount resolution and GApps profile.
Do not change fstab verification, thermal limits, Google permissions, or
SELinux enforcement without checking their actual requirements.
