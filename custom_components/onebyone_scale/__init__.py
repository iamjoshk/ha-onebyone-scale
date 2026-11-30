"""The 1byone Health Scale integration."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_DISPLAY_UNIT, DISPLAY_UNIT_KG
from .scale import OneByoneScale

type OneByoneScaleConfigEntry = ConfigEntry[OneByoneScale]

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: OneByoneScaleConfigEntry
) -> bool:
    """Set up 1byone Health Scale from a config entry."""
    address: str = entry.data[CONF_ADDRESS]
    display_unit = entry.options.get(
        CONF_DISPLAY_UNIT,
        entry.data.get(CONF_DISPLAY_UNIT, DISPLAY_UNIT_KG),
    )
    scale = OneByoneScale(hass, entry, address, entry.title, display_unit)
    entry.runtime_data = scale
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    ble_device = bluetooth.async_ble_device_from_address(
        hass, address, connectable=True
    )
    if ble_device is not None:
        scale.set_ble_device(ble_device)

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            scale.async_on_advertisement,
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Start the periodic reconnect safety net and try connecting straight away.
    scale.async_start()
    scale.async_request_connect()

    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: OneByoneScaleConfigEntry
) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_stop()
    return unload_ok


async def async_reload_entry(
    hass: HomeAssistant, entry: OneByoneScaleConfigEntry
) -> None:
    """Reload the integration when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)
