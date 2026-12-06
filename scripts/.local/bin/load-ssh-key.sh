#!/usr/bin/env bash
export SSH_ASKPASS=/usr/bin/ksshaskpass
ssh-add ~/.ssh/id_ed25519 < /dev/null
