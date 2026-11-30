"""Config flow for the 1byone Health Scale integration."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import RegistryEntryDisabler

from .const import (
    CONF_DISPLAY_UNIT,
    DEVICE_NAME,
    DISPLAY_UNIT_KG,
    DISPLAY_UNITS,
    DOMAIN,
    WEIGHT_SENSOR_KEYS,
)

_MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")


class OneByoneScaleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for the 1byone Health Scale."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, str] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OneByoneScaleOptionsFlow:
        """Get the options flow for an existing scale."""
        return OneByoneScaleOptionsFlow(config_entry)

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a flow triggered by Bluetooth discovery."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {"name": discovery_info.name}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovered device."""
        assert self._discovery_info is not None
        if user_input is not None:
            return self.async_create_entry(
                title=self._discovery_info.name,
                data={
                    CONF_ADDRESS: self._discovery_info.address,
                    CONF_DISPLAY_UNIT: user_input[CONF_DISPLAY_UNIT],
                },
            )
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DISPLAY_UNIT, default=DISPLAY_UNIT_KG
                    ): vol.In(DISPLAY_UNITS)
                }
            ),
            description_placeholders={"name": self._discovery_info.name},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors: dict[str, str] = {}

        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            if not _MAC_RE.match(address):
                errors["base"] = "invalid_address"
            else:
                await self.async_set_unique_id(address, raise_on_progress=False)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=self._discovered.get(address, DEVICE_NAME),
                    data={
                        CONF_ADDRESS: address,
                        CONF_DISPLAY_UNIT: user_input[CONF_DISPLAY_UNIT],
                    },
                )

        current_addresses = self._async_current_ids()
        name_matched: dict[str, str] = {}
        all_connectable: dict[str, str] = {}
        for info in async_discovered_service_info(self.hass, connectable=True):
            if info.address in current_addresses:
                continue
            label = f"{info.name} ({info.address})" if info.name else info.address
            all_connectable[info.address] = label
            if info.name and DEVICE_NAME.lower() in info.name.lower():
                self._discovered[info.address] = info.name
                name_matched[info.address] = label

        # Prefer devices whose name matches the scale; otherwise fall back to the
        # full list of nearby connectable devices so the user can still pick it
        # (e.g. if the advertised name differs), instead of forcing manual entry.
        candidates = name_matched or all_connectable

        if candidates:
            data_schema = vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(candidates),
                    vol.Required(
                        CONF_DISPLAY_UNIT, default=DISPLAY_UNIT_KG
                    ): vol.In(DISPLAY_UNITS),
                }
            )
        else:
            # Nothing in range at all (scale asleep / adapter idle): allow manual
            # MAC entry so it can still be added. HA connects once it advertises.
            data_schema = vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): str,
                    vol.Required(
                        CONF_DISPLAY_UNIT, default=DISPLAY_UNIT_KG
                    ): vol.In(DISPLAY_UNITS),
                }
            )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )


class OneByoneScaleOptionsFlow(OptionsFlow):
    """Handle display-unit changes for an existing scale."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize the options flow."""
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select the display unit."""
        if user_input is not None:
            selected_unit = user_input[CONF_DISPLAY_UNIT]
            current_unit = self._config_entry.options.get(
                CONF_DISPLAY_UNIT,
                self._config_entry.data.get(CONF_DISPLAY_UNIT, DISPLAY_UNIT_KG),
            )
            if selected_unit != current_unit:
                registry = er.async_get(self.hass)
                unit_by_unique_id = {
                    f"{self._config_entry.data[CONF_ADDRESS]}_{sensor_key}": unit
                    for unit, sensor_key in WEIGHT_SENSOR_KEYS.items()
                }
                for entity in er.async_entries_for_config_entry(
                    registry, self._config_entry.entry_id
                ):
                    unit = unit_by_unique_id.get(entity.unique_id)
                    if unit is not None:
                        registry.async_update_entity(
                            entity.entity_id,
                            disabled_by=(
                                None
                                if unit == selected_unit
                                else RegistryEntryDisabler.INTEGRATION
                            ),
                        )
            return self.async_create_entry(title="", data=user_input)

        current_unit = self._config_entry.options.get(
            CONF_DISPLAY_UNIT,
            self._config_entry.data.get(CONF_DISPLAY_UNIT, DISPLAY_UNIT_KG),
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DISPLAY_UNIT, default=current_unit
                    ): vol.In(DISPLAY_UNITS)
                }
            ),
        )
