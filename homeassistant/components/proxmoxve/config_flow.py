"""Config flow for Proxmox VE integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from proxmoxer import AuthenticationError, ProxmoxAPI
from proxmoxer.core import ResourceException
import requests.exceptions
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_CONTAINERS,
    CONF_NODES,
    CONF_REALM,
    CONF_VMS,
    DEFAULT_PORT,
    DEFAULT_REALM,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    LOGGER,
)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Required(CONF_REALM, default=DEFAULT_REALM): str,
        vol.Optional(CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL): bool,
    }
)


class ProxmoxVEConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Proxmox VE."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._host: str = ""
        self._port: int = DEFAULT_PORT
        self._username: str = ""
        self._password: str = ""
        self._realm: str = DEFAULT_REALM
        self._verify_ssl: bool = DEFAULT_VERIFY_SSL
        self._proxmox: ProxmoxAPI | None = None
        self._nodes: dict[str, dict[str, Any]] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ProxmoxVEOptionsFlow:
        """Get the options flow for this handler."""
        return ProxmoxVEOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._host = user_input[CONF_HOST]
            self._port = user_input[CONF_PORT]
            self._username = user_input[CONF_USERNAME]
            self._password = user_input[CONF_PASSWORD]
            self._realm = user_input[CONF_REALM]
            self._verify_ssl = user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)

            error = await self._test_connection()
            if error:
                errors["base"] = error
            else:
                # Check for existing entry with same host
                await self.async_set_unique_id(self._host)
                self._abort_if_unique_id_configured()

                # Fetch available nodes and VMs/containers
                await self._fetch_nodes()
                return await self.async_step_selection()

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_selection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the node/VM/container selection step."""
        if user_input is not None:
            # Parse the selected VMs and containers back to node structure
            selected_vms = user_input.get(CONF_VMS, [])
            selected_containers = user_input.get(CONF_CONTAINERS, [])

            # Group selections by node
            selected_nodes = []
            for node_name, node_data in self._nodes.items():
                node_vm_ids = {vm["vmid"] for vm in node_data["vms"]}
                node_container_ids = {ct["vmid"] for ct in node_data["containers"]}

                node_selected_vms = [
                    vmid for vmid in selected_vms if vmid in node_vm_ids
                ]
                node_selected_containers = [
                    ctid for ctid in selected_containers if ctid in node_container_ids
                ]

                if node_selected_vms or node_selected_containers:
                    selected_nodes.append(
                        {
                            "node": node_name,
                            CONF_VMS: node_selected_vms,
                            CONF_CONTAINERS: node_selected_containers,
                        }
                    )

            return self.async_create_entry(
                title=self._host,
                data={
                    CONF_HOST: self._host,
                    CONF_PORT: self._port,
                    CONF_USERNAME: self._username,
                    CONF_PASSWORD: self._password,
                    CONF_REALM: self._realm,
                    CONF_VERIFY_SSL: self._verify_ssl,
                },
                options={CONF_NODES: selected_nodes},
            )

        # Build the selection schema with fixed keys
        schema_dict: dict[vol.Marker, Any] = {}

        # Combine all VMs from all nodes
        all_vms: dict[int, str] = {}
        for node_name, node_data in self._nodes.items():
            for vm in node_data["vms"]:
                all_vms[vm["vmid"]] = f"{vm['name']} ({vm['vmid']}) [{node_name}]"

        # Combine all containers from all nodes
        all_containers: dict[int, str] = {}
        for node_name, node_data in self._nodes.items():
            for ct in node_data["containers"]:
                all_containers[ct["vmid"]] = (
                    f"{ct['name']} ({ct['vmid']}) [{node_name}]"
                )

        if all_vms:
            schema_dict[vol.Optional(CONF_VMS, default=[])] = cv.multi_select(all_vms)

        if all_containers:
            schema_dict[vol.Optional(CONF_CONTAINERS, default=[])] = cv.multi_select(
                all_containers
            )

        if not schema_dict:
            # No VMs or containers found, create entry anyway
            return self.async_create_entry(
                title=self._host,
                data={
                    CONF_HOST: self._host,
                    CONF_PORT: self._port,
                    CONF_USERNAME: self._username,
                    CONF_PASSWORD: self._password,
                    CONF_REALM: self._realm,
                    CONF_VERIFY_SSL: self._verify_ssl,
                },
                options={CONF_NODES: []},
            )

        return self.async_show_form(
            step_id="selection",
            data_schema=vol.Schema(schema_dict),
            description_placeholders={"nodes": ", ".join(self._nodes.keys())},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle reauthentication."""
        self._host = entry_data[CONF_HOST]
        self._port = entry_data[CONF_PORT]
        self._username = entry_data[CONF_USERNAME]
        self._realm = entry_data[CONF_REALM]
        self._verify_ssl = entry_data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reauthentication confirmation."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._password = user_input[CONF_PASSWORD]
            self._username = user_input.get(CONF_USERNAME, self._username)

            error = await self._test_connection()
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(),
                    data_updates={
                        CONF_USERNAME: self._username,
                        CONF_PASSWORD: self._password,
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME, default=self._username): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            description_placeholders={"host": self._host},
            errors=errors,
        )

    async def _test_connection(self) -> str | None:
        """Test if we can connect to the Proxmox server."""
        try:
            self._proxmox = await self.hass.async_add_executor_job(self._build_client)
        except AuthenticationError:
            return "invalid_auth"
        except requests.exceptions.SSLError:
            return "ssl_error"
        except requests.exceptions.ConnectTimeout:
            return "cannot_connect"
        except requests.exceptions.ConnectionError:
            return "cannot_connect"
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unexpected error connecting to Proxmox")
            return "unknown"
        return None

    def _build_client(self) -> ProxmoxAPI:
        """Build the Proxmox client (blocking)."""
        user_id = (
            self._username
            if "@" in self._username
            else f"{self._username}@{self._realm}"
        )
        return ProxmoxAPI(
            self._host,
            port=self._port,
            user=user_id,
            password=self._password,
            verify_ssl=self._verify_ssl,
        )

    async def _fetch_nodes(self) -> None:
        """Fetch available nodes and their VMs/containers."""
        if not self._proxmox:
            return

        self._nodes = await self.hass.async_add_executor_job(self._fetch_nodes_sync)

    def _fetch_nodes_sync(self) -> dict[str, dict[str, Any]]:
        """Fetch nodes synchronously (blocking)."""
        nodes: dict[str, dict[str, Any]] = {}

        if not self._proxmox:
            return nodes

        try:
            node_list = self._proxmox.nodes.get()
        except (ResourceException, requests.exceptions.ConnectionError):
            return nodes

        for node in node_list:
            node_name = node["node"]
            nodes[node_name] = {"vms": [], "containers": []}

            # Fetch VMs (QEMU)
            try:
                vms = self._proxmox.nodes(node_name).qemu.get()
                nodes[node_name]["vms"] = [
                    {"vmid": vm["vmid"], "name": vm.get("name", f"VM {vm['vmid']}")}
                    for vm in vms
                ]
            except (ResourceException, requests.exceptions.ConnectionError):
                pass

            # Fetch LXC containers
            try:
                containers = self._proxmox.nodes(node_name).lxc.get()
                nodes[node_name]["containers"] = [
                    {"vmid": ct["vmid"], "name": ct.get("name", f"CT {ct['vmid']}")}
                    for ct in containers
                ]
            except (ResourceException, requests.exceptions.ConnectionError):
                pass

        return nodes


class ProxmoxVEOptionsFlow(OptionsFlow):
    """Handle Proxmox VE options."""

    def __init__(self) -> None:
        """Initialize options flow."""
        self._nodes: dict[str, dict[str, Any]] = {}
        self._proxmox: ProxmoxAPI | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        # Connect to Proxmox and fetch current state
        try:
            self._proxmox = await self.hass.async_add_executor_job(self._build_client)
            self._nodes = await self.hass.async_add_executor_job(self._fetch_nodes_sync)
        except Exception:  # noqa: BLE001
            LOGGER.exception("Error connecting to Proxmox for options flow")
            return self.async_abort(reason="cannot_connect")

        if user_input is not None:
            # Parse the selected VMs and containers back to node structure
            selected_vms = user_input.get(CONF_VMS, [])
            selected_containers = user_input.get(CONF_CONTAINERS, [])

            # Group selections by node
            selected_nodes = []
            for node_name, node_data in self._nodes.items():
                node_vm_ids = {vm["vmid"] for vm in node_data["vms"]}
                node_container_ids = {ct["vmid"] for ct in node_data["containers"]}

                node_selected_vms = [
                    vmid for vmid in selected_vms if vmid in node_vm_ids
                ]
                node_selected_containers = [
                    ctid for ctid in selected_containers if ctid in node_container_ids
                ]

                if node_selected_vms or node_selected_containers:
                    selected_nodes.append(
                        {
                            "node": node_name,
                            CONF_VMS: node_selected_vms,
                            CONF_CONTAINERS: node_selected_containers,
                        }
                    )

            return self.async_create_entry(
                title="",
                data={CONF_NODES: selected_nodes},
            )

        # Get current selections from options (flatten to list of vmids)
        current_nodes = self.config_entry.options.get(CONF_NODES, [])
        current_vm_ids: list[int] = []
        current_container_ids: list[int] = []

        for node_config in current_nodes:
            current_vm_ids.extend(node_config.get(CONF_VMS, []))
            current_container_ids.extend(node_config.get(CONF_CONTAINERS, []))

        # Build the selection schema with fixed keys
        schema_dict: dict[vol.Marker, Any] = {}

        # Combine all VMs from all nodes
        all_vms: dict[int, str] = {}
        for node_name, node_data in self._nodes.items():
            for vm in node_data["vms"]:
                all_vms[vm["vmid"]] = f"{vm['name']} ({vm['vmid']}) [{node_name}]"

        # Combine all containers from all nodes
        all_containers: dict[int, str] = {}
        for node_name, node_data in self._nodes.items():
            for ct in node_data["containers"]:
                all_containers[ct["vmid"]] = (
                    f"{ct['name']} ({ct['vmid']}) [{node_name}]"
                )

        if all_vms:
            # Filter current selections to only include valid VM IDs
            default_vms = [vmid for vmid in current_vm_ids if vmid in all_vms]
            schema_dict[vol.Optional(CONF_VMS, default=default_vms)] = cv.multi_select(
                all_vms
            )

        if all_containers:
            # Filter current selections to only include valid container IDs
            default_containers = [
                ctid for ctid in current_container_ids if ctid in all_containers
            ]
            schema_dict[vol.Optional(CONF_CONTAINERS, default=default_containers)] = (
                cv.multi_select(all_containers)
            )

        if not schema_dict:
            return self.async_abort(reason="no_vms_containers")

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            description_placeholders={"nodes": ", ".join(self._nodes.keys())},
        )

    def _build_client(self) -> ProxmoxAPI:
        """Build the Proxmox client (blocking)."""
        data = self.config_entry.data
        username = data[CONF_USERNAME]
        realm = data[CONF_REALM]
        user_id = username if "@" in username else f"{username}@{realm}"

        return ProxmoxAPI(
            data[CONF_HOST],
            port=data[CONF_PORT],
            user=user_id,
            password=data[CONF_PASSWORD],
            verify_ssl=data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
        )

    def _fetch_nodes_sync(self) -> dict[str, dict[str, Any]]:
        """Fetch nodes synchronously (blocking)."""
        nodes: dict[str, dict[str, Any]] = {}

        if not self._proxmox:
            return nodes

        try:
            node_list = self._proxmox.nodes.get()
        except (ResourceException, requests.exceptions.ConnectionError):
            return nodes

        for node in node_list:
            node_name = node["node"]
            nodes[node_name] = {"vms": [], "containers": []}

            # Fetch VMs (QEMU)
            try:
                vms = self._proxmox.nodes(node_name).qemu.get()
                nodes[node_name]["vms"] = [
                    {"vmid": vm["vmid"], "name": vm.get("name", f"VM {vm['vmid']}")}
                    for vm in vms
                ]
            except (ResourceException, requests.exceptions.ConnectionError):
                pass

            # Fetch LXC containers
            try:
                containers = self._proxmox.nodes(node_name).lxc.get()
                nodes[node_name]["containers"] = [
                    {"vmid": ct["vmid"], "name": ct.get("name", f"CT {ct['vmid']}")}
                    for ct in containers
                ]
            except (ResourceException, requests.exceptions.ConnectionError):
                pass

        return nodes
