"""Proxmox VE base entity."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import DOMAIN


class ProxmoxEntity(CoordinatorEntity[DataUpdateCoordinator[dict[str, Any] | None]]):
    """Base class for Proxmox VE entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[dict[str, Any] | None],
        host: str,
        node_name: str,
        vm_id: int,
        vm_name: str,
    ) -> None:
        """Initialize the Proxmox entity."""
        super().__init__(coordinator)

        self._host = host
        self._node_name = node_name
        self._vm_id = vm_id

        # Create device info for grouping entities
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{host}_{node_name}_{vm_id}")},
            name=vm_name,
            manufacturer="Proxmox",
            model="Virtual Machine / Container",
        )

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        return (
            self.coordinator.last_update_success and self.coordinator.data is not None
        )
