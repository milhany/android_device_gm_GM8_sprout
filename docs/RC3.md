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

Pending evidence before final RC3 build: actual BT firmware target, thermal
sysfs readings (legacy HAL reported ready but no temperatures), root device
major/minor and root mount handling, GMS package placement and allowlist.
Do not change fstab verification, thermal limits, Google permissions, or
SELinux enforcement without checking their actual requirements.
