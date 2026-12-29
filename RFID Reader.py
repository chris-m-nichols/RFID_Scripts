from smartcard.System import readers
from smartcard.Exceptions import NoCardException, CardConnectionException
import struct

# Common Elegoo CC2 material IDs (Pages 18-19)
MATERIALS = {
    (0x00807665, 0x0000): "PLA",
    (0x00807665, 0x0001): "PLA+",
    (0x00807665, 0x0002): "PLA Matte",
    (0x00807665, 0x0003): "PLA Silk",
    (0x00807665, 0x0004): "PLA-CF",
    (0x00807665, 0x0005): "PLA High Speed",
    (0x00807671, 0x0000): "PETG",
    (0x00807671, 0x0001): "PETG-CF",
    (0x00807671, 0x0002): "PETG Translucent",
    (0x00807671, 0x0003): "PETG Pro",
    (0x00807661, 0x0000): "ABS",
    (0x00807661, 0x0001): "ABS-CF",
    (0x00807673, 0x0000): "ASA",
    (0x00807684, 0x0000): "TPU",
}

def get_picc_reader():
    available = readers()
    if not available:
        raise RuntimeError("No PC/SC readers found. Check your USB connection and drivers.")
    for r in available:
        if "PICC" in str(r).upper():
            return r
    return available[0]

def read_page(connection, page):
    apdu = [0xFF, 0xB0, 0x00, page, 0x04]
    data, sw1, sw2 = connection.transmit(apdu)
    if (sw1, sw2) != (0x90, 0x00):
        raise RuntimeError(f"Failed to read page {page} (0x{page:02X}): SW={sw1:02X}{sw2:02X}")
    return bytes(data)

def main():
    reader = get_picc_reader()
    print(f"Using reader: {reader}")
    print("Place NTAG213 tag on reader...\n")

    connection = reader.createConnection()
    try:
        connection.connect()
    except NoCardException:
        print("Error: No tag detected on the reader.")
        return
    except CardConnectionException as e:
        print(f"Connection error: {e}")
        return

    # Read Pages 0 to 24 (0x00 to 0x18)
    pages = {}
    print("--- Full Tag Memory (Pages 0-24) ---")
    for page in range(0, 25):
        raw = read_page(connection, page)
        pages[page] = raw
        hex_str = " ".join(f"{b:02X}" for b in raw)
        ascii_str = "".join(chr(b) if 32 <= b <= 126 else "." for b in raw)
        print(f"Page {page:2d} (0x{page:02X}): {hex_str}  | {ascii_str}")

    uid_bytes = pages[0][:3] + pages[1]
    print(f"\nTag UID             : {uid_bytes.hex(':').upper()}")

    # Check Capability Container (Page 3) & Lock Bytes (Page 2)
    cc = pages[3]
    is_ntag213_cc = (cc == b'\xE1\x10\x12\x00')
    print(f"Capability Container: {cc.hex(' ').upper()} ({'Standard NTAG213' if is_ntag213_cc else 'Non-standard / Blank'})")
    print(f"Static Lock Bytes   : {pages[2][2:].hex(' ').upper()}")

    # Decode Elegoo CC2 Parameters (Pages 16-24)
    print("\n--- Decoded CC2 Parameters (Pages 16-24) ---")
    is_elegoo = (pages[16] == b'\x36\xEE\xEE\xEE' and pages[17][0] == 0xEE)
    print(f"Elegoo Header Valid : {'Yes' if is_elegoo else 'No (Invalid/Unformatted)'}")

    mat_base = struct.unpack(">I", pages[18])[0]
    mat_sub = struct.unpack(">H", pages[19][:2])[0]
    mat_name = MATERIALS.get((mat_base, mat_sub), f"Unknown (Base: 0x{mat_base:08X}, Sub: 0x{mat_sub:04X})")
    print(f"Material            : {mat_name}")

    r, g, b, alpha = pages[20]
    print(f"Color (Hex RGB)     : #{r:02X}{g:02X}{b:02X} (Alpha: 0x{alpha:02X})")

    min_temp, max_temp = struct.unpack(">HH", pages[21])
    print(f"Nozzle Temp Range   : {min_temp}°C - {max_temp}°C")

    diameter_raw, weight_g = struct.unpack(">HH", pages[23])
    print(f"Filament Diameter   : {diameter_raw / 100:.2f} mm")
    print(f"Spool Weight        : {weight_g} g")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        input("\nPress Enter to exit...")
