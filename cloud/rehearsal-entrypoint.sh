#!/bin/sh
set -eu
install -d -m 700 -o paper2 -g paper2 /home/paper2/.ssh
install -m 600 -o paper2 -g paper2 /run/experiment/authorized_keys /home/paper2/.ssh/authorized_keys
exec /usr/sbin/sshd -D -e \
  -o HostKey=/run/experiment/host_ed25519 \
  -o PasswordAuthentication=no \
  -o KbdInteractiveAuthentication=no \
  -o PermitRootLogin=no \
  -o UsePAM=no \
  -o AllowUsers=paper2 \
  -o AllowAgentForwarding=no \
  -o X11Forwarding=no \
  -o AllowTcpForwarding=local \
  -o PermitOpen=127.0.0.1:*
