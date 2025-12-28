"""Binary sensor platform for Proxmox VE."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import ProxmoxVEConfigEntry
from .const import CONF_CONTAINERS, CONF_NODES, CONF_VMS
from .entity import ProxmoxEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ProxmoxVEConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors from a config entry."""
    host = entry.data[CONF_HOST]
    runtime_data = entry.runtime_data
    sensors: list[ProxmoxBinarySensor] = []

    for node_config in entry.options.get(CONF_NODES, []):
        node_name = node_config.get("node", "")
        node_coordinators = runtime_data.coordinators.get(node_name, {})

        # Add sensors for VMs
        for vm_id in node_config.get(CONF_VMS, []):
            if (coordinator := node_coordinators.get(vm_id)) is not None:
                if (data := coordinator.data) is not None:
                    sensors.append(
                        ProxmoxBinarySensor(
                            coordinator=coordinator,
                            host=host,
                            node_name=node_name,
                            vm_id=vm_id,
                            vm_name=data.get("name", f"VM {vm_id}"),
                        )
                    )

        # Add sensors for containers
        for container_id in node_config.get(CONF_CONTAINERS, []):
            if (coordinator := node_coordinators.get(container_id)) is not None:
                if (data := coordinator.data) is not None:
                    sensors.append(
                        ProxmoxBinarySensor(
                            coordinator=coordinator,
                            host=host,
                            node_name=node_name,
                            vm_id=container_id,
                            vm_name=data.get("name", f"CT {container_id}"),
                        )
                    )

    async_add_entities(sensors)


class ProxmoxBinarySensor(ProxmoxEntity, BinarySensorEntity):
    """Binary sensor for Proxmox VE VM/container running status."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = "running"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[dict[str, Any] | None],
        host: str,
        node_name: str,
        vm_id: int,
        vm_name: str,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(
            coordinator=coordinator,
            host=host,
            node_name=node_name,
            vm_id=vm_id,
            vm_name=vm_name,
        )

        self._attr_unique_id = f"{host}_{node_name}_{vm_id}_running"

    @property
    def is_on(self) -> bool | None:
        """Return true if the VM/container is running."""
        if (data := self.coordinator.data) is None:
            return None
        return data.get("status") == "running"
