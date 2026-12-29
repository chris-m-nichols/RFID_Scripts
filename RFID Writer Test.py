from smartcard.System import readers

def get_picc_reader():
    for r in readers():
        if "PICC" in str(r).upper():
            return r
    raise RuntimeError(f"PICC slot not found. Available readers: {readers()}")

def send_apdu(conn, apdu, label):
    data, sw1, sw2 = conn.transmit(apdu)
    status = f"{sw1:02X}{sw2:02X}"
    if status != "9000":
        raise RuntimeError(f"{label} failed with SW={status} (Data: {data})")
    return bytes(data)

def main():
    reader = get_picc_reader()
    print(f"Connected to: {reader}")
    conn = reader.createConnection()
    conn.connect()

    # 1. Read Page 2 (Lock bytes) & Page 3 (Capability Container)
    p2 = send_apdu(conn, [0xFF, 0xB0, 0x00, 2, 0x04], "Read Page 2")
    p3 = send_apdu(conn, [0xFF, 0xB0, 0x00, 3, 0x04], "Read Page 3")
    print(f"Page 2 (Lock bytes): {p2.hex(' ').upper()}")
    print(f"Page 3 (CC bytes)  : {p3.hex(' ').upper()}")

    if p2[2] != 0x00 or p2[3] != 0x00:
        print("WARNING: Static lock bits are set! Tag is read-only.")
        return

    # 2. Write 4 bytes to Page 16 (0x10) using PC/SC Update Binary
    test_bytes = [0x36, 0xEE, 0xEE, 0xEE]
    write_apdu = [0xFF, 0xD6, 0x00, 0x10, 0x04] + test_bytes
    send_apdu(conn, write_apdu, "Write Page 16")
    print("Write command succeeded (SW=9000).")

    # 3. Read back Page 16 to verify
    verify = send_apdu(conn, [0xFF, 0xB0, 0x00, 0x10, 0x04], "Verify Page 16")
    print(f"Page 16 after write: {verify.hex(' ').upper()}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        input("\nPress Enter to exit...")

