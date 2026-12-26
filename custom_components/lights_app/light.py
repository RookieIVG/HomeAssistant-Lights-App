from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode
from .entities import LightsAppLightEntity
from .const import DOMAIN
from .utils import (
    convert_device_brightness_to_ha,
    convert_ha_brightness_to_device,
    getBrightnessCommand,
    getTurnOnCommand,
    getTurnOffCommand,
    getModeCommand,
    sendCommand,
    transformModeFromHex,
    transformModeToHex,
)

async def async_setup_entry(hass, config_entry, async_add_entities):
    entry_data = hass.data[DOMAIN][config_entry.entry_id]
    entities = [LightsAppTurnOnOff(hass, config_entry, entry_data)]
    
    modes = [
        ("Stay on", "stay_on"), ("Fast twinkling", "fast_twinkling"),
        ("Fade away", "fade_away"), ("Twinkling in phase", "twinkling_in_phase"),
        ("Fade away in phase", "fade_away_in_phase"), ("Phasing", "phasing"), ("Wave", "wave")
    ]
    
    for name, mode_id in modes:
        entities.append(LightsAppModeLight(hass, config_entry, entry_data, name, mode_id))
    
    for entity in entities:
        entry_data["entities"].append(entity)
        
    async_add_entities(entities)

class LightsAppTurnOnOff(LightsAppLightEntity):
    def __init__(self, hass, config_entry, entryData):
        super().__init__(hass, config_entry, entryData, "Light")
        self._attr_translation_key = "light"
        self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
        self._attr_color_mode = ColorMode.BRIGHTNESS

    @property
    def is_on(self):
        return self._entryData.get("state")

    @property
    def brightness(self):
        val = self._entryData.get("brightness")
        return convert_device_brightness_to_ha(val) if val else None

    async def async_turn_on(self, **kwargs):
        if ATTR_BRIGHTNESS in kwargs:
            br = convert_ha_brightness_to_device(kwargs[ATTR_BRIGHTNESS])
            await sendCommand(self._entryData, self._client, self._service, getBrightnessCommand(br))
        await sendCommand(self._entryData, self._client, self._service, getTurnOnCommand())

    async def async_turn_off(self, **kwargs):
        await sendCommand(self._entryData, self._client, self._service, getTurnOffCommand())

class LightsAppModeLight(LightsAppLightEntity):
    def __init__(self, hass, config_entry, entryData, name, mode_id):
        self._mode_id = mode_id
        super().__init__(hass, config_entry, entryData, name)
        self._attr_translation_key = mode_id
        self._attr_supported_color_modes = {ColorMode.ONOFF}
        self._attr_color_mode = ColorMode.ONOFF

    @property
    def is_on(self):
        modes = self._entryData.get("mode")
        return modes.get(self._mode_id, False) if isinstance(modes, dict) else False

    async def _set_mode(self, enabled):
        # Lock: gleichzeitige Änderungen (Szenen) dürfen sich nicht überschreiben
        # Lock: concurrent changes (scenes) must not overwrite each other
        async with self._entryData["mode_lock"]:
            modes = {**(self._entryData.get("mode") or {}), self._mode_id: enabled}
            await sendCommand(self._entryData, self._client, self._service, getModeCommand(modes))
            # Status erst nach Erfolg übernehmen / only store the state after success
            self._entryData["mode"] = transformModeFromHex(transformModeToHex(modes)[0])
        for entity in self._entryData["entities"]:
            if entity.hass:
                entity.async_write_ha_state()

    async def async_turn_on(self, **kwargs):
        await self._set_mode(True)

    async def async_turn_off(self, **kwargs):
        await self._set_mode(False)
