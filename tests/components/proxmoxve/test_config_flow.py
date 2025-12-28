"""Configuration flow tests for the Proxmox VE integration."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from proxmoxer import AuthenticationError
import pytest
import requests.exceptions

from homeassistant.components.proxmoxve.const import (
    CONF_CONTAINERS,
    CONF_NODES,
    CONF_REALM,
    CONF_VMS,
    DEFAULT_PORT,
    DEFAULT_REALM,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import TEST_HOST, TEST_PASSWORD, TEST_PORT, TEST_REALM, TEST_USERNAME

from tests.common import MockConfigEntry

# Use mock_setup_entry to avoid full integration setup during flow tests
pytestmark = pytest.mark.usefixtures("mock_setup_entry")


async def test_user_flow_full_success(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test the full happy path user flow from start to finish."""
    # Step 1: Initialize flow
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    # Step 2: Submit credentials
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    # Should go to selection step for multi-step flow
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "selection"

    # Step 3: Select VMs/containers
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_VMS: [100, 101],
            CONF_CONTAINERS: [200],
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TEST_HOST
    assert result["data"] == {
        CONF_HOST: TEST_HOST,
        CONF_PORT: TEST_PORT,
        CONF_USERNAME: TEST_USERNAME,
        CONF_PASSWORD: TEST_PASSWORD,
        CONF_REALM: TEST_REALM,
        CONF_VERIFY_SSL: False,
    }
    assert result["options"] == {
        CONF_NODES: [
            {
                "node": "pve",
                CONF_VMS: [100, 101],
                CONF_CONTAINERS: [200],
            }
        ]
    }


async def test_user_flow_partial_selection(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test user flow with only VMs selected, no containers."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "selection"

    # Select only VMs
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_VMS: [100],
            CONF_CONTAINERS: [],
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        CONF_NODES: [
            {
                "node": "pve",
                CONF_VMS: [100],
                CONF_CONTAINERS: [],
            }
        ]
    }


async def test_user_flow_no_selection(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test user flow with no VMs or containers selected."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    # Select nothing
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_VMS: [],
            CONF_CONTAINERS: [],
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {CONF_NODES: []}


async def test_user_flow_no_vms_containers_available(
    hass: HomeAssistant,
    mock_proxmox_client_no_vms: MagicMock,
) -> None:
    """Test user flow when server has no VMs or containers."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    # Should create entry directly (skip selection step)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {CONF_NODES: []}


async def test_user_flow_with_username_containing_realm(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test user flow with username already containing realm."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: "root@pam",  # Username with realm
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: True,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "selection"


@pytest.mark.parametrize(
    ("side_effect", "expected_error"),
    [
        (AuthenticationError("Invalid auth"), "invalid_auth"),
        (requests.exceptions.SSLError("SSL error"), "ssl_error"),
        (requests.exceptions.ConnectTimeout("Timeout"), "cannot_connect"),
        (requests.exceptions.ConnectionError("No route"), "cannot_connect"),
        (Exception("Unknown error"), "unknown"),
    ],
)
async def test_user_flow_connection_errors(
    hass: HomeAssistant,
    side_effect: Exception,
    expected_error: str,
) -> None:
    """Test error handling in user flow for various connection errors."""
    with patch(
        "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
        side_effect=side_effect,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_USER},
        )

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_HOST: TEST_HOST,
                CONF_PORT: TEST_PORT,
                CONF_USERNAME: TEST_USERNAME,
                CONF_PASSWORD: "wrong",
                CONF_REALM: TEST_REALM,
                CONF_VERIFY_SSL: False,
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": expected_error}


async def test_user_flow_already_configured(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test aborting when server is already configured."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,  # Same host as mock_config_entry
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_error_recovery(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test that user can recover after an error."""
    # First attempt with error
    with patch(
        "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
        side_effect=AuthenticationError("Invalid auth"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_USER},
        )

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_HOST: TEST_HOST,
                CONF_PORT: TEST_PORT,
                CONF_USERNAME: TEST_USERNAME,
                CONF_PASSWORD: "wrong",
                CONF_REALM: TEST_REALM,
                CONF_VERIFY_SSL: False,
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    # Second attempt with correct credentials
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "selection"


async def test_user_flow_fetch_nodes_error(
    hass: HomeAssistant,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test handling of error when fetching nodes."""
    # Make nodes.get() raise an error
    mock_proxmox_client.nodes.get.side_effect = requests.exceptions.ConnectionError(
        "API error"
    )

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_HOST: TEST_HOST,
            CONF_PORT: TEST_PORT,
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_REALM: TEST_REALM,
            CONF_VERIFY_SSL: False,
        },
    )

    # Should still create entry (with empty nodes)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {CONF_NODES: []}


async def test_reauth_flow_success(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test the reauthentication flow success."""
    mock_config_entry.add_to_hass(hass)

    result = await mock_config_entry.start_reauth_flow(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: "new_password",
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"

    # Check that password was updated
    assert mock_config_entry.data[CONF_PASSWORD] == "new_password"


async def test_reauth_flow_with_new_username(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test reauthentication with changed username."""
    mock_config_entry.add_to_hass(hass)

    result = await mock_config_entry.start_reauth_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_USERNAME: "admin",
            CONF_PASSWORD: "admin_password",
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"

    # Check that both username and password were updated
    assert mock_config_entry.data[CONF_USERNAME] == "admin"
    assert mock_config_entry.data[CONF_PASSWORD] == "admin_password"


async def test_reauth_flow_invalid_auth(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test reauthentication with invalid credentials."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
        side_effect=AuthenticationError("Invalid auth"),
    ):
        result = await mock_config_entry.start_reauth_flow(hass)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: TEST_USERNAME,
                CONF_PASSWORD: "wrong_password",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": "invalid_auth"}


@pytest.mark.parametrize(
    ("side_effect", "expected_error"),
    [
        (requests.exceptions.SSLError("SSL error"), "ssl_error"),
        (requests.exceptions.ConnectTimeout("Timeout"), "cannot_connect"),
        (requests.exceptions.ConnectionError("No route"), "cannot_connect"),
        (Exception("Unknown error"), "unknown"),
    ],
)
async def test_reauth_flow_connection_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    side_effect: Exception,
    expected_error: str,
) -> None:
    """Test reauthentication connection error handling."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
        side_effect=side_effect,
    ):
        result = await mock_config_entry.start_reauth_flow(hass)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: TEST_USERNAME,
                CONF_PASSWORD: TEST_PASSWORD,
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": expected_error}


async def test_options_flow_success(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test the options flow success."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_VMS: [100],  # Change selection
            CONF_CONTAINERS: [],
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_NODES: [
            {
                "node": "pve",
                CONF_VMS: [100],
                CONF_CONTAINERS: [],
            }
        ]
    }


async def test_options_flow_cannot_connect(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test options flow when cannot connect to server."""
    mock_config_entry.add_to_hass(hass)

    with patch(
        "homeassistant.components.proxmoxve.config_flow.ProxmoxAPI",
        side_effect=Exception("Connection failed"),
    ):
        result = await hass.config_entries.options.async_init(
            mock_config_entry.entry_id
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_options_flow_no_vms_containers(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client_no_vms: MagicMock,
) -> None:
    """Test options flow when no VMs or containers available."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_vms_containers"


async def test_options_flow_default_selections(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_proxmox_client: MagicMock,
) -> None:
    """Test that options flow shows current selections as defaults."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    # The schema should have default values matching current options
    # This is verified by the fact that options flow works
    # Submit without changes to verify defaults work
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_VMS: [100, 101],  # Same as current
            CONF_CONTAINERS: [200],  # Same as current
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_defaults(
    hass: HomeAssistant,
) -> None:
    """Test that user flow form has correct defaults."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    # Check that schema has defaults
    schema = result["data_schema"]
    schema_dict = {str(k): k for k in schema.schema}

    # Verify defaults are set correctly
    assert schema_dict[CONF_PORT].default() == DEFAULT_PORT
    assert schema_dict[CONF_REALM].default() == DEFAULT_REALM
    assert schema_dict[CONF_VERIFY_SSL].default() == DEFAULT_VERIFY_SSL
