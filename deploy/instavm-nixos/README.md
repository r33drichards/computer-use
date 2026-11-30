# Computer Use + MCP-JS on a headless NixOS guest

The flake pins the Computer Use browser/runtime and the same MCP-JS source
revision used by the upstream release. No Dockerfile and no OCI registry are
needed. It builds a local layered image, streams it to Docker, and manages the
container as a NixOS service.

The host has no desktop. The container runs XFCE, Xvnc, Chromium, the browser
and desktop MCP tools, and mcp-exec. MCP-JS starts on demand over stdio in the
same container, so exec sees the desktop's display and data. Chromium and exec
do not get the host Docker socket or host filesystem. This setup does not include the hosted control plane, hosted authentication,
or snapshot orchestration. Grant the stdio endpoint only to trusted operators:
exec in the desktop can access its browser profile and mounted data.

## Before deployment

Use an x86-64 guest for the full desktop tool set. The flake also evaluates
on ARM64, but the upstream nut.js addon for MCP mouse and keyboard control
is x86-64 only. In the target guest, verify NixOS activation privileges, cgroups,
disk headroom and the provider's build/cache egress. Both image derivations can
be evaluated without building them. A NixOS module and Docker service still
require a kernel/runtime that supports containers. InstaVM may need to fix
provider-side NixOS image availability first.

Add the deployment flake to the guest's existing flake:
```nix
inputs.computer-use.url = "github:r33drichards/computer-use?dir=deploy/instavm-nixos";
```

Add `inputs.computer-use.nixosModules.default` to the guest's module list.
Use a commit or branch ref when testing before this configuration lands on main.
Preserve its existing boot, networking and SSH settings. Use a test activation
before making it the boot configuration, and wait for `docker-computer-use.service`.
For profiles that expire, `/var/lib/computer-use` survives container restarts
only; attach a durable volume or take an approved snapshot before assuming
state survives the VM.

## Private access

MCP-JS has no network listener. Run the full x86-64 smoke test from inside the guest:

    python3 smoke.py

For a live development profile on Hermes, configure a stdio MCP command using
SSH. First verify the guest SSH server's host key independently and configure
the authenticated target as an SSH alias on node2, then test the same command
without changing the existing Hermes IRC gateway:

    ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes instavm-cuse \
      sudo -n docker exec -i computer-use /bin/computer-use-mcp-js

For production, prefer a dedicated per-guest SSH identity with a forced
command that allows only the shown Docker exec entrypoint. Avoid adding
Hermes to the guest Docker group or giving it provider-account-wide SSH
access just to manage this container. The script is a probe, not evidence
that the provider supports this specific SSH arrangement.

For optional visual inspection, forward the loopback-only viewer:

    ssh -NT -L 16080:127.0.0.1:6080 instavm-cuse

Then open http://127.0.0.1:16080/vnc.html through that tunnel. Do not publish
6080 or the browser/exec MCP ports through InstaVM. Leave original production
traffic on its existing endpoint until the test profile has passed the smoke
check.
