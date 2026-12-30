# The host (plan, E1)

30 December 2026. Printed by `records/design/host_diag.py`; full output in
`records/design/host-diag-output.txt`.

| Item | Value |
|---|---|
| Kernel | 7.0.0-44-generic |
| Operating system | Ubuntu 24.04.4 LTS |
| cgroup | version 2, systemd driver |
| Docker | client and server 29.6.1 |
| Storage driver | overlayfs, containerd snapshotter |
| File system of `/home`, `/srv`, `/var/lib/docker` | ext4 |
| Commit of this repository | the commit that holds this file |
