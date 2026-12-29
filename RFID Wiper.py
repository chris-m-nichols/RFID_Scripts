from smartcard.System import readers
from smartcard.Exceptions import NoCardException, CardConnectionException

def get_picc_reader():
    available = readers()
    if not available:
        raise RuntimeError("No PC/SC readers found. Check USB connection.")
    for r in available:
        if "PICC" in str(r).upper():
            return r
    return available[0]

def write_page(connection, page, data_bytes):
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data_bytes)
    _, sw1, sw2 = connection.transmit(apdu)
    if (sw1, sw2) != (0x90, 0x00):
        raise RuntimeError(f"Failed writing page {page} (0x{page:02X}): SW={sw1:02X}{sw2:02X}")

def wipe_ntag213():
    reader = get_picc_reader()
    print(f"Using reader: {reader}")
    input("Place NTAG213 tag on the reader and press Enter to wipe...")

    connection = reader.createConnection()
    try:
        connection.connect()
    except NoCardException:
        print("Error: No tag detected on the reader.")
        return
    except CardConnectionException as e:
        print(f"Connection error: {e}")
        return

    # Wipe all NTAG213 user memory pages: Page 4 (0x04) through Page 39 (0x27)
    print("\nWiping user memory (Pages 4-39)...")
    for page in range(4, 40):
        # Write clean empty NDEF TLV terminator on Page 4, zeros on Pages 5-39
        if page == 4:
            payload = [0x03, 0x00, 0xFE, 0x00]
        else:
            payload = [0x00, 0x00, 0x00, 0x00]

        write_page(connection, page, payload)
        print(f"  Page {page:2d} (0x{page:02X}) -> {' '.join(f'{b:02X}' for b in payload)}")

    print("\nTag wiped cleanly! Ready for fresh data.")

if __name__ == "__main__":
    try:
        wipe_ntag213()
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        input("\nPress Enter to exit...")
