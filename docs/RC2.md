# GM8 LineageOS 18.1 RC2

RC2 is a test candidate on top of the pinned RC1 source, not a release build.
Kernel changes: CPUSETS and MEMCG (keep kernel LMK), FT8006 gesture IRQ wake ownership
and checked I2C reads, TCP_INFO byte/segment accounting adapted from upstream Linux
0df48c26d841, bdd1f9edacb5, 2efd055c53c0, a9d99ce28ed3, 784f8344de75 and
e858faf556d4. The added TCP_INFO fields retain the existing ABI prefix.
Device changes: create /persist link at build time; remove six optional services
whose executables are absent in the pinned vendor tree and RC1 runtime.
No change to SELinux enforcement, verity, encryption policy, radio, Wi-Fi, Dolby,
fingerprint or thermal configuration.

Validate after installing: boot completion; /proc/cgroups contains cpuset and memory;
mounts contain /dev/cpuset and /dev/memcg; /dev/cpuset/cpus and /dev/cpuset/top-app/tasks
exist; /persist resolves to /mnt/vendor/persist; check FPC/Sunwave fingerprint, cameras,
calls/mobile data (both SIMs), Wi-Fi, Bluetooth, Dolby, charging, thermal and suspend.
Test double-tap-to-wake on/off and repeat screen-off/on at least 20 times.
Capture adb logcat -b all -d and root dmesg; verify no unbalanced IRQ wake warning,
short TCP_INFO or malformed socket parsing; compare idle drain and memory pressure
against RC1. Check new memory controller overhead and kernel lowmemorykiller.
Use a known-good RC1 image and a recovery backup for rollback.
Do not relock the bootloader or format /data during these tests.

Outstanding: investigate DM status probes and actual verified boot, app data encryption,
thermal policy, old SELinux init paths, lmkd oom_score_adj warnings, missing services
that may be tied to sensors/audio/fingerprint/GNSS, and hardware validation.
Do not treat a quiet log as proof of correct functionality.
