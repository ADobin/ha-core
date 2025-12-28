"""Support for Proxmox VE."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from proxmoxer import AuthenticationError, ProxmoxAPI
from proxmoxer.core import ResourceException
import requests.exceptions

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_CONTAINERS,
    CONF_NODES,
    CONF_REALM,
    CONF_VMS,
    LOGGER,
    TYPE_CONTAINER,
    TYPE_VM,
    UPDATE_INTERVAL,
)

PLATFORMS = [Platform.BINARY_SENSOR]


@dataclass
class ProxmoxVEData:
    """Runtime data for Proxmox VE integration."""

    client: ProxmoxAPI
    coordinators: dict[str, dict[int, DataUpdateCoordinator[dict[str, Any] | None]]] = (
        field(default_factory=dict)
    )


type ProxmoxVEConfigEntry = ConfigEntry[ProxmoxVEData]


async def async_setup_entry(hass: HomeAssistant, entry: ProxmoxVEConfigEntry) -> bool:
    """Set up Proxmox VE from a config entry."""
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    username = entry.data[CONF_USERNAME]
    realm = entry.data[CONF_REALM]
    password = entry.data[CONF_PASSWORD]
    verify_ssl = entry.data.get(CONF_VERIFY_SSL, True)

    # Build the API client
    try:
        client = await hass.async_add_executor_job(
            _build_client, host, port, username, realm, password, verify_ssl
        )
    except AuthenticationError as err:
        raise ConfigEntryAuthFailed("Invalid credentials") from err
    except requests.exceptions.SSLError as err:
        raise ConfigEntryNotReady(
            f"SSL error connecting to Proxmox VE at {host}"
        ) from err
    except (
        requests.exceptions.ConnectTimeout,
        requests.exceptions.ConnectionError,
    ) as err:
        raise ConfigEntryNotReady(f"Cannot connect to Proxmox VE at {host}") from err

    # Store runtime data
    runtime_data = ProxmoxVEData(client=client)
    entry.runtime_data = runtime_data

    # Create coordinators for each VM/container in options
    nodes_config = entry.options.get(CONF_NODES, [])
    for node_config in nodes_config:
        node_name = node_config.get("node", "")
        if node_name not in runtime_data.coordinators:
            runtime_data.coordinators[node_name] = {}

        # Create coordinators for VMs
        for vm_id in node_config.get(CONF_VMS, []):
            coordinator = _create_coordinator(
                hass, client, entry, host, node_name, vm_id, TYPE_VM
            )
            await coordinator.async_config_entry_first_refresh()
            runtime_data.coordinators[node_name][vm_id] = coordinator

        # Create coordinators for containers
        for container_id in node_config.get(CONF_CONTAINERS, []):
            coordinator = _create_coordinator(
                hass, client, entry, host, node_name, container_id, TYPE_CONTAINER
            )
            await coordinator.async_config_entry_first_refresh()
            runtime_data.coordinators[node_name][container_id] = coordinator

    # Set up platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register update listener for options changes
    entry.async_on_unload(entry.add_update_listener(async_update_options))

    return True


async def async_update_options(
    hass: HomeAssistant, entry: ProxmoxVEConfigEntry
) -> None:
    """Handle options update."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ProxmoxVEConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _build_client(
    host: str,
    port: int,
    username: str,
    realm: str,
    password: str,
    verify_ssl: bool,
) -> ProxmoxAPI:
    """Build the Proxmox API client (blocking)."""
    user_id = username if "@" in username else f"{username}@{realm}"
    return ProxmoxAPI(
        host,
        port=port,
        user=user_id,
        password=password,
        verify_ssl=verify_ssl,
    )


def _create_coordinator(
    hass: HomeAssistant,
    client: ProxmoxAPI,
    config_entry: ConfigEntry,
    host: str,
    node_name: str,
    vm_id: int,
    vm_type: int,
) -> DataUpdateCoordinator[dict[str, Any] | None]:
    """Create a DataUpdateCoordinator for a VM or container."""

    async def async_update_data() -> dict[str, Any] | None:
        """Fetch data from API."""
        try:
            result = await hass.async_add_executor_job(
                _call_api, client, node_name, vm_id, vm_type
            )
        except (ResourceException, requests.exceptions.ConnectionError) as err:
            raise UpdateFailed(f"Error communicating with Proxmox VE: {err}") from err

        if result is None:
            LOGGER.warning("VM/Container %s not found on node %s", vm_id, node_name)
            return None

        return {"status": result["status"], "name": result["name"]}

    return DataUpdateCoordinator(
        hass,
        LOGGER,
        config_entry=config_entry,
        name=f"proxmox_{host}_{node_name}_{vm_id}",
        update_method=async_update_data,
        update_interval=timedelta(seconds=UPDATE_INTERVAL),
    )


def _call_api(
    client: ProxmoxAPI,
    node_name: str,
    vm_id: int,
    vm_type: int,
) -> dict[str, Any] | None:
    """Call the Proxmox API (blocking)."""
    try:
        if vm_type == TYPE_VM:
            return client.nodes(node_name).qemu(vm_id).status.current.get()
        if vm_type == TYPE_CONTAINER:
            return client.nodes(node_name).lxc(vm_id).status.current.get()
    except ResourceException:
        return None
    return None
