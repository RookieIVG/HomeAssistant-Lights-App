import asyncio
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN, WRITE_CHARACTERISTIC, LOGGER, NOTIFY_CHARACTERISTIC

def getTurnOnCommand(): return bytearray.fromhex("01 01 01 01")
def getTurnOffCommand(): return bytearray.fromhex("01 01 01 00")
def getLightStateCommand(): return bytearray.fromhex("00 00 03 11 26 11")
def getModeStateCommand(): return bytearray.fromhex("02 00 00")

def getWriteCharacteristic(service):
    if service is None: return None
    try: return service.get_characteristic(WRITE_CHARACTERISTIC)
    except: return None

def getNotifyCharacteristic(service):
    if service is None: return None
    try: return service.get_characteristic(NOTIFY_CHARACTERISTIC)
    except: return None

def getBrightnessCommand(brightness):
    clamped = max(10, min(99, brightness))
    return bytearray.fromhex(f"03 01 01 {clamped:02x}")

def getModeCommand(mode):
    hex_string = transformModeToHex(mode).hex()
    return bytearray.fromhex("05 01 02 03 " + hex_string)

# Bitmaske des Geräts / device bitmask: 7 Modi in Bit 6..0, Bit 7 ist unbenutzt / unused
MODE_BITS = {
    "stay_on": 0x40,
    "fast_twinkling": 0x20,
    "fade_away": 0x10,
    "twinkling_in_phase": 0x08,
    "fade_away_in_phase": 0x04,
    "phasing": 0x02,
    "wave": 0x01,
}

def transformModeToHex(currentMode):
    value = sum(bit for key, bit in MODE_BITS.items() if currentMode.get(key, False))
    # Kein Modus gewählt -> Dauerlicht / no mode selected -> stay on
    return bytearray([value or MODE_BITS["stay_on"]])

def transformModeFromHex(hexByte):
    # 0 bedeutet beim Gerät "alle Modi" / the device reports 0 for "all modes"
    value = (hexByte & 0x7F) or 0x7F
    return {key: bool(value & bit) for key, bit in MODE_BITS.items()}

def convert_device_brightness_to_ha(b): return round((max(10, min(99, b)) - 10) / 89 * 255)
def convert_ha_brightness_to_device(b): return round(max(0, min(255, b)) / 255 * 89) + 10

async def sendCommand(entryData, client, service, command):
    """Befehl senden, Fehler als HomeAssistantError melden / send a command, raise on failure."""
    char = getWriteCharacteristic(service)
    if client is None or not client.is_connected or char is None:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="not_connected"
        )
    try:
        async with asyncio.timeout(5.0):
            await client.write_gatt_char(char, command, True)
    except Exception as err:
        LOGGER.debug("Command failed for %s: %r", entryData.get("address"), err)
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="command_failed"
        ) from err

async def requestState(entryData):
    """Licht- und Modusstatus anfordern / request light and mode state."""
    connection = entryData["connection"]
    try:
        for command in (getLightStateCommand(), getModeStateCommand()):
            await sendCommand(entryData, connection["client"], connection["service"], command)
    except HomeAssistantError:
        LOGGER.warning("Could not request state from %s", entryData.get("address"))

def disconnect_handler(entryData):
    def handle(client):
        LOGGER.warning("Bluetooth connection lost for %s", entryData.get("address"))
        entryData["connection"]["connected"] = False
        entryData["connection"]["client"] = None
        entryData["connection"]["service"] = None
        for e in entryData.get("entities", []):
            if e.hass: e.async_write_ha_state()
    return handle

def notification_handler(entryData):
    async def handler(characteristic, data):
        if b"\x00\x00\x02" in data and len(data) == 5:
            entryData["state"] = (data[3] == 0x01)
        if data.startswith(b"\x02\x00") and len(data) == 18:
            entryData["mode"] = transformModeFromHex(data[-1])
            entryData["brightness"] = data[3]
        for e in entryData.get("entities", []):
            if e.hass: e.async_write_ha_state()
    return handler
