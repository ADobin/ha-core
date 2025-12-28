"""Fixtures for the Proxmox VE integration tests."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from homeassistant.components.proxmoxve.const import (
    CONF_CONTAINERS,
    CONF_NODES,
    CONF_REALM,
    CONF_VMS,
    DEFAULT_PORT,
    DEFAULT_REALM,
    DOMAIN,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant

from tests.common import MockConfigEntry

# Test constants
TEST_HOST = "192.168.1.100"
TEST_PORT = DEFAULT_PORT
TEST_USERNAME = "root"
TEST_PASSWORD = "password"
TEST_REALM = DEFAULT_REALM


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return the default mocked config entry."""
    return MockConfigEntry(
        title=TEST_HOST,
        domain=DOMAIN,
        data={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
        options={
            CONF_NODES: [
                {
                    "node": "pve",
                    CONF_VMS: [100, 101],
                    CONF_CONTAINERS: [200],
                }
            ]
        },
        unique_id=TEST_HOST,
    )


@pytest.fixture
def mock_config_entry_no_vms() -> MockConfigEntry:
    """Return a mocked config entry with no VMs or containers."""
    return MockConfigEntry(
        title=TEST_HOST,
        domain=DOMAIN,
        data={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
        options={CONF_NODES: []},
        unique_id=TEST_HOST,
    )


@pytest.fixture
def mock_setup_entry() -> Generator[None]:
    """Mock setting up a config entry."""
    with patch(
        "homeassistant.components.proxmoxve.async_setup_entry", return_value=True
    ):
        yield


def create_mock_proxmox_client() -> MagicMock:
    """Create a fully configured mock Proxmox client."""
    client = MagicMock()

    # Mock nodes.get() for listing nodes
    client.nodes.get.return_value = [
        {"node": "pve", "status": "online"},
    ]

    # Create node mock for nodes(node_name) calls
    node_mock = MagicMock()
    client.nodes.return_value = node_mock

    # Mock qemu.get() for listing VMs
    node_mock.qemu.get.return_value = [
        {"vmid": 100, "name": "test-vm-1", "status": "running"},
        {"vmid": 101, "name": "test-vm-2", "status": "stopped"},
    ]

    # Mock lxc.get() for listing containers
    node_mock.lxc.get.return_value = [
        {"vmid": 200, "name": "test-container", "status": "running"},
    ]

    # Mock individual VM status calls - nodes(node).qemu(vm_id).status.current.get()
    def qemu_side_effect(vm_id: int) -> MagicMock:
        vm_mock = MagicMock()
        vm_data: dict[int, dict[str, Any]] = {
            100: {"status": "running", "name": "test-vm-1"},
            101: {"status": "stopped", "name": "test-vm-2"},
        }
        vm_mock.status.current.get.return_value = vm_data.get(
            vm_id, {"status": "unknown", "name": f"VM {vm_id}"}
        )
        return vm_mock

    node_mock.qemu.side_effect = qemu_side_effect

    # Mock individual container status calls - nodes(node).lxc(ct_id).status.current.get()
    def lxc_side_effect(container_id: int) -> MagicMock:
        container_mock = MagicMock()
        container_data: dict[int, dict[str, Any]] = {
            200: {"status": "running", "name": "test-container"},
        }
        container_mock.status.current.get.return_value = container_data.get(
            container_id, {"status": "unknown", "name": f"CT {container_id}"}
        )
        return container_mock

    node_mock.lxc.side_effect = lxc_side_effect

    return client


def create_mock_proxmox_client_no_vms() -> MagicMock:
    """Create a mock Proxmox client with no VMs or containers."""
    client = MagicMock()

    # Mock nodes.get() for listing nodes
    client.nodes.get.return_value = [
        {"node": "pve", "status": "online"},
    ]

    # Create node mock for nodes(node_name) calls
    node_mock = MagicMock()
    client.nodes.return_value = node_mock

    # Empty lists for VMs and containers
    node_mock.qemu.get.return_value = []
    node_mock.lxc.get.return_value = []

    return client


@pytest.fixture
def mock_proxmox_client() -> Generator[MagicMock]:
    """Return a mocked Proxmox client."""
    client = create_mock_proxmox_client()

    with (
        patch(
            "homeassistant.components.proxmoxve.ProxmoxAPI",
            return_value=client,
        ),
        patch(
            "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
            return_value=client,
        ),
    ):
        yield client


@pytest.fixture
def mock_proxmox_client_no_vms() -> Generator[MagicMock]:
    """Return a mocked Proxmox client with no VMs or containers."""
    client = create_mock_proxmox_client_no_vms()

    with (
        patch(
            "homeassistant.components.proxmoxve.ProxmoxAPI",
            return_value=client,
        ),
        patch(
            "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
            return_value=client,
        ),
    ):
        yield client


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> MockConfigEntry:
    """Set up the Proxmox VE integration for testing."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    return mock_config_entry
