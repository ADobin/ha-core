"""Tests for the Proxmox VE binary sensor platform."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from homeassistant.components.proxmoxve.const import DOMAIN
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from tests.common import MockConfigEntry


@pytest.mark.usefixtures("init_integration")
async def test_binary_sensor_running_vm(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test binary sensor for a running VM."""
    state = hass.states.get("binary_sensor.test_vm_1_running")
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes.get("device_class") == "running"


@pytest.mark.usefixtures("init_integration")
async def test_binary_sensor_stopped_vm(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test binary sensor for a stopped VM."""
    state = hass.states.get("binary_sensor.test_vm_2_running")
    assert state is not None
    assert state.state == STATE_OFF


@pytest.mark.usefixtures("init_integration")
async def test_binary_sensor_running_container(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test binary sensor for a running container."""
    state = hass.states.get("binary_sensor.test_container_running")
    assert state is not None
    assert state.state == STATE_ON


@pytest.mark.usefixtures("init_integration")
async def test_binary_sensor_device_info(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Test binary sensor device info."""
    device_entry = device_registry.async_get_device(
        identifiers={(DOMAIN, "192.168.1.100_pve_100")}
    )
    assert device_entry is not None
    assert device_entry.name == "test-vm-1"
    assert device_entry.manufacturer == "Proxmox"
    assert device_entry.model == "Virtual Machine / Container"


@pytest.mark.usefixtures("init_integration")
async def test_binary_sensor_entity_registry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test binary sensor entity registry entries."""
    entity_entries = er.async_entries_for_config_entry(
        entity_registry, mock_config_entry.entry_id
    )
    # Should have 3 entities (2 VMs + 1 container)
    assert len(entity_entries) == 3

    # Check unique IDs
    unique_ids = {entry.unique_id for entry in entity_entries}
    assert "192.168.1.100_pve_100_running" in unique_ids
    assert "192.168.1.100_pve_101_running" in unique_ids
    assert "192.168.1.100_pve_200_running" in unique_ids


@pytest.mark.usefixtures("init_integration")
async def test_binary_sensor_unavailable_when_no_data(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test binary sensor becomes unavailable when coordinator has no data."""
    # Get the coordinator and set data to None
    coordinator = mock_config_entry.runtime_data.coordinators["pve"][100]
    coordinator.data = None

    # Trigger entity update
    coordinator.async_set_updated_data(None)
    await hass.async_block_till_done()

    state = hass.states.get("binary_sensor.test_vm_1_running")
    assert state is not None
    assert state.state == STATE_UNAVAILABLE


async def test_no_sensors_when_no_vms_selected(
    hass: HomeAssistant,
    mock_config_entry_no_vms: MockConfigEntry,
    mock_proxmox_client: MagicMock,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test no sensors are created when no VMs/containers are selected."""
    mock_config_entry_no_vms.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry_no_vms.entry_id)
    await hass.async_block_till_done()

    entity_entries = er.async_entries_for_config_entry(
        entity_registry, mock_config_entry_no_vms.entry_id
    )
    assert len(entity_entries) == 0
