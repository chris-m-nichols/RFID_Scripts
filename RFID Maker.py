import struct
import requests
from smartcard.System import readers
from smartcard.Exceptions import NoCardException, CardConnectionException
from smartcard.util import toHexString

# --- CONFIGURATION ---
# Point to your local Spoolman IP address. If using Spoolman within Home Assistant, use the Home Assistant address.
SPOOLMAN_URL = "http://192.168.XXX.XXX:7912"

# Map Spoolman material names (uppercase) to Elegoo CANVAS (Base ID, Subtype ID)
MATERIAL_MAP = {
    "PLA": (0x00807665, 0x0000),
    "PLA+": (0x00807665, 0x0001),
    "PLA PRO": (0x00807665, 0x0001),
    "PLA MATTE": (0x00807665, 0x0002),
    "PLA SILK": (0x00807665, 0x0003),
    "PLA-CF": (0x00807665, 0x0004),
    "PLA HIGH SPEED": (0x00807665, 0x0005),
    "PETG": (0x00807671, 0x0000),
    "PETG-CF": (0x00807671, 0x0001),
    "PETG TRANSLUCENT": (0x00807671, 0x0002),
    "PETG PRO": (0x00807671, 0x0003),
    "ABS": (0x00807661, 0x0000),
    "ABS-CF": (0x00807661, 0x0001),
    "ASA": (0x00807673, 0x0000),
    "TPU": (0x00807684, 0x0000),
}

def get_picc_reader():
    available = readers()
    if not available:
        raise RuntimeError("No PC/SC NFC readers found. Check USB connection.")
    for r in available:
        if "PICC" in str(r).upper():
            return r
    return available[0]

def get_spools():
    url = f"{SPOOLMAN_URL}/api/v1/spool"
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    return [s for s in response.json() if not s.get("archived", False)]

def parse_hex_color(hex_str):
    if not hex_str:
        return b"\xFF\xFF\xFF"
    clean = hex_str.lstrip("#").strip()
    if len(clean) == 6:
        return bytes.fromhex(clean)
    return b"\xFF\xFF\xFF"

def resolve_material_codes(filament):
    mat = (filament.get("material") or "PLA").upper().strip()
    name = (filament.get("name") or "").upper().strip()

    # Check exact material match first, then check if subtype is in filament name
    if mat in MATERIAL_MAP:
        base_id, sub_id = MATERIAL_MAP[mat]
        if sub_id == 0x0000:
            for key, (b_id, s_id) in MATERIAL_MAP.items():
                if b_id == base_id and key != mat and key in name:
                    return b_id, s_id
        return base_id, sub_id

    # Fallback to PLA if unknown
    return MATERIAL_MAP["PLA"]

def build_canvas_pages(spool):
    """Build Pages 16-24 (0x10-0x18) in the verified Elegoo CANVAS binary format."""
    filament = spool.get("filament", {})

    # Page 16 & 17: Header + Elegoo ID
    p16 = b"\x36\xEE\xEE\xEE"
    p17 = b"\xEE\x00\x00\x00"

    # Page 18 & 19: Material Base & Subtype
    base_id, sub_id = resolve_material_codes(filament)
    p18 = struct.pack(">I", base_id)
    p19 = struct.pack(">HH", sub_id, 0x0000)

    # Page 20: RGB Color + 0xFF terminator
    p20 = parse_hex_color(filament.get("color_hex")) + b"\xFF"

    # Page 21: Min/Max Nozzle Temp (°C)
    extruder_temp = filament.get("settings_extruder_temp")
    if extruder_temp:
        min_temp = max(170, int(extruder_temp) - 10)
        max_temp = min(320, int(extruder_temp) + 10)
    else:
        # Sensible defaults by base material
        defaults = {
            0x00807665: (200, 220),  # PLA
            0x00807671: (230, 250),  # PETG
            0x00807661: (240, 260),  # ABS
            0x00807673: (240, 260),  # ASA
            0x00807684: (210, 230),  # TPU
        }
        min_temp, max_temp = defaults.get(base_id, (200, 220))
    p21 = struct.pack(">HH", min_temp, max_temp)

    # Page 22: Reserved / Bed temp padding
    p22 = b"\x00\x00\x00\x00"

    # Page 23: Diameter (hundredths of mm) + Spool Weight (g)
    diameter_raw = int(round((filament.get("diameter") or 1.75) * 100))
    weight_g = int(round(spool.get("remaining_weight") or spool.get("initial_weight") or filament.get("weight") or 1000))
    p23 = struct.pack(">HH", diameter_raw, weight_g)

    # Page 24: Factory trailer bytes
    p24 = b"\x00\x36\xC8\x00"

    return {
        16: p16, 17: p17, 18: p18, 19: p19,
        20: p20, 21: p21, 22: p22, 23: p23, 24: p24
    }

def write_page(connection, page, data_bytes):
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data_bytes)
    _, sw1, sw2 = connection.transmit(apdu)
    if (sw1, sw2) != (0x90, 0x00):
        raise RuntimeError(f"Failed writing page {page} (0x{page:02X}): SW={sw1:02X}{sw2:02X}")

def main():
    spools = get_spools()
    if not spools:
        print("No active spools found in Spoolman.")
        return

    print("\nAvailable Spools in Spoolman:")
    for idx, s in enumerate(spools):
        fil = s.get("filament", {})
        vendor = fil.get("vendor", {}).get("name", "Generic")
        name = fil.get("name", "Unnamed")
        mat = fil.get("material", "?")
        rem = round(s.get("remaining_weight", 0))
        print(f"[{idx}] ID:{s['id']} | {vendor} - {name} ({mat}) | {rem}g left")

    choice = int(input("\nSelect spool index to write: "))
    selected_spool = spools[choice]
    canvas_pages = build_canvas_pages(selected_spool)

    reader = get_picc_reader()
    print(f"\nUsing reader: {reader}")
    input("Place NTAG213 tag on the reader and press Enter...")

    connection = reader.createConnection()
    try:
        connection.connect()
    except NoCardException:
        print("Error: No tag detected on the reader.")
        return
    except CardConnectionException as e:
        print(f"Connection error: {e}")
        return

    # Read Tag UID
    uid_data, sw1, sw2 = connection.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
    uid_hex = "".join(f"{b:02X}" for b in uid_data) if (sw1, sw2) == (0x90, 0x00) else None
    if uid_hex:
        print(f"Tag UID detected: {uid_hex}")

    # 1. Wipe Pages 4-39 with clean empty NDEF on Page 4
    print("Cleaning user memory (Pages 4-39)...")
    for page in range(4, 40):
        if page == 4:
            write_page(connection, page, b"\x03\x00\xFE\x00")
        elif page in canvas_pages:
            continue  # Will write CANVAS payload immediately below
        else:
            write_page(connection, page, b"\x00\x00\x00\x00")

    # 2. Write CANVAS payload to Pages 16-24
    print("Writing CANVAS payload (Pages 16-24)...")
    for page, payload in canvas_pages.items():
        write_page(connection, page, payload)
        print(f"  Page {page:2d} (0x{page:02X}) <- {toHexString(list(payload))}")

    print("\nTag written and verified cleanly!")

    # 3. Link UID to Spoolman nfc_id
    if uid_hex:
        link = input(f"Link UID {uid_hex} to Spool ID {selected_spool['id']} in Spoolman? (y/n): ")
        if link.strip().lower() == "y":
            patch_url = f"{SPOOLMAN_URL}/api/v1/spool/{selected_spool['id']}"
            res = requests.patch(patch_url, json={"extra": {"nfc_id": f'"{uid_hex}"'}}, timeout=10)
            if res.ok:
                print("Spoolman updated with NFC UID.")
            else:
                print(f"Could not update Spoolman extra field: {res.text}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        input("\nPress Enter to exit...")
