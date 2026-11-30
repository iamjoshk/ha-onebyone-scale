"""Sensor platform for the 1byone Health Scale."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfMass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import OneByoneScaleConfigEntry
from .const import (
    DISPLAY_UNIT_KG,
    DISPLAY_UNIT_LB,
    DISPLAY_UNIT_ST,
    DOMAIN,
)
from .scale import OneByoneScale


def _convert_weight(scale: OneByoneScale, factor: float) -> float | None:
    """Convert the latest kilogram reading into another mass unit."""
    if scale.weight is None:
        return None
    return round(scale.weight * factor, 2)


@dataclass(frozen=True, kw_only=True)
class OneByoneSensorDescription(SensorEntityDescription):
    """Describe a 1byone scale sensor."""

    value_fn: Callable[[OneByoneScale], float | datetime | None]


SENSORS: tuple[OneByoneSensorDescription, ...] = (
    OneByoneSensorDescription(
        key="weight",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda scale: scale.weight,
    ),
    OneByoneSensorDescription(
        key="weight_lb",
        translation_key="weight_lb",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.POUNDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda scale: _convert_weight(scale, 2.2046226218487757),
    ),
    OneByoneSensorDescription(
        key="weight_st",
        translation_key="weight_st",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.STONES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda scale: _convert_weight(scale, 1 / 6.35029318),
    ),
    OneByoneSensorDescription(
        key="impedance",
        translation_key="impedance",
        native_unit_of_measurement="Ω",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda scale: scale.impedance,
    ),
    OneByoneSensorDescription(
        key="last_measured",
        translation_key="last_measured",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda scale: scale.last_measured,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OneByoneScaleConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the scale sensors."""
    scale = entry.runtime_data
    async_add_entities(
        OneByoneScaleSensor(scale, description) for description in SENSORS
    )


class OneByoneScaleSensor(RestoreSensor):
    """Representation of a 1byone Health Scale sensor."""

    _attr_has_entity_name = True
    entity_description: OneByoneSensorDescription

    def __init__(
        self, scale: OneByoneScale, description: OneByoneSensorDescription
    ) -> None:
        """Initialize the sensor."""
        self._scale = scale
        self._restored_value: float | datetime | None = None
        self.entity_description = description
        self._attr_unique_id = f"{scale.address}_{description.key}"
        self._attr_entity_registry_enabled_default = description.key == {
            DISPLAY_UNIT_KG: "weight",
            DISPLAY_UNIT_LB: "weight_lb",
            DISPLAY_UNIT_ST: "weight_st",
        }[scale.display_unit]
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, scale.address)},
            identifiers={(DOMAIN, scale.address)},
            name=scale.name,
            manufacturer="1byone",
            model="Health Scale",
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last value and register for updates from the scale."""
        await super().async_added_to_hass()
        if (last_data := await self.async_get_last_sensor_data()) is not None:
            self._restored_value = last_data.native_value
        self.async_on_remove(self._scale.register_callback(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | datetime | None:
        """Return the current value, or the last restored one."""
        value = self.entity_description.value_fn(self._scale)
        return value if value is not None else self._restored_value
