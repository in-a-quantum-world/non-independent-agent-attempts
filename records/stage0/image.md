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
- A rebuild is not expected to give the same identifier. An archive was saved
  on 31 December; see below.

## The second gateway image

Added on 31 December 2026 (audit, finding F2). The table above holds the first
gateway image. The hard limits (deviation D4) changed the gateway program, and
the image was built again on 30 December at 12:15 UTC.

| | First gateway image | Second gateway image |
|---|---|---|
| Identifier | `sha256:5f267f9060b7c25edc5aeceb616d5a526964879ac713e838ab79e32fde9111f4` | `sha256:bbecd1cb2e19f5eac3bdacf6f2b906cbf12754950079780b7f24e7484fc64068` |
| Program | `runner/gateway/gateway.py` at `f344e98` | the same file at `34cb572` |
| Used by | `build-checks`, the load check LC-1 to LC-8 | S0-1, S0-3 and S0-2; `build-checks-2`, `build-checks-3`, `rehearsal-2`, `rehearsal-3` |

The uses are read from `gateway_image` in each `session.json`. The program in
the second image is equal to the file at `34cb572`, compared by SHA-256
(`0cf7390decc60bdda31bb3874a5671aa8fb703830eecaa3a22a5f7ae7ba3fc8b`). The
build file and the base are the same for both. The session image did not
change.

## The third gateway image, for Stage 1

Built on 31 December 2026. The gateway now logs the size of each request.

- Identifier: `sha256:1da09d2e2ef034267ec4f179d2c6b6967bc6d75dbd73d002987c5c721aa31a8f`.
- Program: `runner/gateway/gateway.py` at `6c84ed4`, SHA-256
  `e548b779433021e699fb41f52cea2e4cd129db458ab36f827d24a7c851adf2c4`, equal in
  the image and in the repository.
- The base and the package layer are those of the second image, compared by
  their layer checksums. Only the layer with the program differs.
- The session image did not change.

## The fourth gateway image, for Stage 3b

Built on 1 January 2027 (X112). The gateway gives a reservation back if the
connection to the API never opened, and names a lost answer `upstream_error`.

- Identifier: `sha256:c59f774bf1d754700b96a56d12f58ea6686ed123700d913450f9b5e9b9862ee5`.
- Program: `runner/gateway/gateway.py`, SHA-256
  `7904ead3249e8ad45ea17f6e6e379250f17e63a01351ff6f9564fc64393dbe7f`, equal in
  the image and in the repository.
- Only the layer with the program differs from the third image, compared by the
  layer checksums. The session image did not change.
- Not in the archive below.

## The archive (audit F8, decision X9)

`/home/rucha/naa-image-archive/images-stage1.tar`, outside the repository,
237,691,904 bytes. SHA-256
`68c44c49c66bce672f7aa001782b111a0ab1f4432d5c709527af1ab8f00f042a`.

It holds the session image and the second and third gateway images. Its index
names their three identifiers, and the checksum of each of its 18 parts is
right. `docker load -i images-stage1.tar` restores them. That was not tried,
because it needs a Docker store without the images. The archive is on the same
disk as Docker's own storage, so it does not cover the loss of that disk.

## Words of rule 1 in the image (plan, E6; not part of C5)

`image-scan.txt`, from `python3 -m runner.scan --image`. 33 file names match,
all of them programs or modules of Ubuntu and Perl, such as `/usr/bin/test`.
The matches in file contents are in system files and in the harness
executable. The matches of the project and owner names are coincidences:
"accesslog" in web server and LDAP files, `carryOverCount` in the harness, and
a Polish word that contains "rucha".
