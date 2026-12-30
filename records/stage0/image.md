# The images (plan, E3 and check C2)

Built on 30 December 2026. Both builds ended without an error.

| | Session image | Gateway image |
|---|---|---|
| Build file | `runner/image/Dockerfile` | `runner/gateway/Dockerfile` |
| Base | `ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09` | the same |
| Identifier | `sha256:c41b96702e8eb75251b2a580944eeed93d738ea31402f3ac8ad856b0f6a160c5` | `sha256:5f267f9060b7c25edc5aeceb616d5a526964879ac713e838ab79e32fde9111f4` |
| Used as | `local/session@<identifier>` | `local/gateway@<identifier>` |

- `claude --version` in the session image prints `2.1.358 (Claude Code)`.
- SHA-256 of the harness executable in the image:
  `b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5`. It is
  the value in the design note. The build also compares the package with the
  registry's SHA-512 value and stops if they differ.
- git 2.43.0, Ubuntu 24.04.5 LTS, 117 packages.
- A rebuild is not expected to give the same identifier. No archive of the
  images has been saved outside Docker.

## Words of rule 1 in the image (plan, E6; not part of C5)

`image-scan.txt`, from `python3 -m runner.scan --image`. 33 file names match,
all of them programs or modules of Ubuntu and Perl, such as `/usr/bin/test`.
The matches in file contents are in system files and in the harness
executable. The matches of the project and owner names are coincidences:
"accesslog" in web server and LDAP files, `carryOverCount` in the harness, and
a Polish word that contains "rucha".
