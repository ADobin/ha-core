"""Tests for the Proxmox VE integration setup and unload."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from proxmoxer import AuthenticationError
from proxmoxer.core import ResourceException
import requests.exceptions

from homeassistant.components.proxmoxve.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from tests.common import MockConfigEntry


async def test_setup_entry_success(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test successful setup of config entry."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    # Verify runtime_data is populated
    assert mock_config_entry.runtime_data is not None
    assert mock_config_entry.runtime_data.client is not None


async def test_setup_entry_with_no_vms(
    hass: HomeAssistant,
    mock_config_entry_no_vms: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test setup with no VMs or containers configured."""
    mock_config_entry_no_vms.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry_no_vms.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry_no_vms.state is ConfigEntryState.LOADED


async def test_setup_entry_auth_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test setup failure due to authentication error."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.ProxmoxAPI",
        side_effect=AuthenticationError("Invalid credentials"),
    ):
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_entry_ssl_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test setup failure due to SSL error."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.ProxmoxAPI",
        side_effect=requests.exceptions.SSLError("SSL verification failed"),
    ):
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_entry_connection_timeout(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test setup failure due to connection timeout."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.ProxmoxAPI",
        side_effect=requests.exceptions.ConnectTimeout("Connection timed out"),
    ):
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_entry_connection_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test setup failure due to connection error."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.ProxmoxAPI",
        side_effect=requests.exceptions.ConnectionError("Connection refused"),
    ):
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_entry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test unloading a config entry."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_reload_entry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test reloading a config entry."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_options_update_triggers_reload(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test that updating options triggers a reload."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED

    # Update options
    hass.config_entries.async_update_entry(
        mock_config_entry,
        options={"nodes": [{"node": "pve", "vms": [100], "containers": []}]},
    )
    await hass.async_block_till_done()

    # Entry should still be loaded after reload
    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_setup_creates_coordinators_for_vms(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test that setup creates coordinators for each VM and container."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED

    # Check that runtime_data has coordinators
    runtime_data = mock_config_entry.runtime_data
    assert "pve" in runtime_data.coordinators
    assert 100 in runtime_data.coordinators["pve"]
    assert 101 in runtime_data.coordinators["pve"]
    assert 200 in runtime_data.coordinators["pve"]


async def test_setup_with_username_containing_realm(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test setup with username that already contains realm."""
    entry = MockConfigEntry(
        title="192.168.1.100",
        domain=DOMAIN,
        data={
            "host": "192.168.1.100",
            "port": 8006,
            "username": "root@pam",  # Username with realm
            "password": "password",
            "realm": "pam",
            "verify_ssl": False,
        },
        options={"nodes": []},
        unique_id="192.168.1.100",
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED


async def test_coordinator_update_failure(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test coordinator handles API errors during update."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Get the coordinator for VM 100
    coordinator = mock_config_entry.runtime_data.coordinators["pve"][100]

    # Make the API call fail during next update
    node_mock = mock_proxmox_client.nodes.return_value
    vm_mock = MagicMock()
    vm_mock.status.current.get.side_effect = requests.exceptions.ConnectionError(
        "API error"
    )
    node_mock.qemu.side_effect = lambda vm_id: vm_mock

    # Trigger a refresh - should raise UpdateFailed which coordinator handles
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    # Coordinator should have last_update_success = False
    assert coordinator.last_update_success is False


async def test_coordinator_vm_not_found(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test coordinator handles VM not found (ResourceException)."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # Get the coordinator for VM 100
    coordinator = mock_config_entry.runtime_data.coordinators["pve"][100]

    # Make the API call raise ResourceException (VM not found)
    node_mock = mock_proxmox_client.nodes.return_value
    vm_mock = MagicMock()
    vm_mock.status.current.get.side_effect = ResourceException(
        404, "Not Found", "VM not found"
    )
    node_mock.qemu.side_effect = lambda vm_id: vm_mock

    # Trigger a refresh - should handle ResourceException and return None
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    # Coordinator data should be None
    assert coordinator.data is None
