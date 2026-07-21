# Local Smith build

This Compose configuration runs Gentium's supported Smith toolchain using the
official SIL container image. It mounts only this repository at `/smith`; it
does not require Anvil or any files under `~/bin` or `~/repos`. The `/smith`
target also matches the image's login directory, so its startup script cannot
move the build outside the checkout.

The official image is currently published for `linux/amd64`. The explicit
platform setting lets Docker Desktop, OrbStack, or another compatible Docker
engine run it on an Apple-silicon Mac through emulation.

From the repository root, pull the image and configure the project with:

```sh
docker compose -f tools/smith/compose.yaml pull
docker compose -f tools/smith/compose.yaml run --rm smith smith configure
```

Build GentiRumi from the Gentium sources with:

```sh
docker compose -f tools/smith/compose.yaml run --rm smith smith build
```

Smith may not notice edits to individual files inside a UFO package. After
changing GLIF outlines, force a real rebuild by cleaning its generated outputs
first:

```sh
docker compose -f tools/smith/compose.yaml run --rm smith smith clean
docker compose -f tools/smith/compose.yaml run --rm smith smith build
```

The source designspaces already give compiled fonts OFL-compliant `GentiRumi`
and `GentiRumi Book` internal names. Package those fonts with installable
filenames, the OFL, and build notes using:

```sh
docker compose -f tools/smith/compose.yaml run --rm smith \
  python3 tools/rumi/package_build.py --write
docker compose -f tools/smith/compose.yaml run --rm smith \
  python3 tools/rumi/package_build.py --check
```

The renamed fonts and a copy of the OFL are written to
`results/gentirumi/`. The original Smith artifacts remain unchanged.

Build results are written into the repository's ignored `results/` directory.
For an interactive shell in the same environment, run:

```sh
docker compose -f tools/smith/compose.yaml run --rm smith bash -l
```

The container is ephemeral: `run --rm` removes it after each command. Docker's
downloaded Smith image remains cached for subsequent builds.
