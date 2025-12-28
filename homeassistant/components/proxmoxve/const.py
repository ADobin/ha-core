"""Constants for Proxmox VE."""

from __future__ import annotations

import logging
from typing import Final

DOMAIN: Final = "proxmoxve"

LOGGER = logging.getLogger(__package__)

# Configuration keys
CONF_REALM: Final = "realm"
CONF_NODE: Final = "node"
CONF_NODES: Final = "nodes"
CONF_VMS: Final = "vms"
CONF_CONTAINERS: Final = "containers"

# Defaults
DEFAULT_PORT: Final = 8006
DEFAULT_REALM: Final = "pam"
DEFAULT_VERIFY_SSL: Final = True

# Types
TYPE_VM: Final = 0
TYPE_CONTAINER: Final = 1

# Update interval in seconds
UPDATE_INTERVAL: Final = 60
