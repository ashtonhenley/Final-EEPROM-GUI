import tkinter as tk
from tkinter import messagebox
from i2c_handler import I2CHandler

def write_alternating_bits_to_eeprom():
    """Write 96 bits of alternating 1s and 0s to EEPROM page 20"""
    
    # Initialize I2C connection (same as gui_eeprom.py)
    device_url = 'ftdi://ftdi:0x6014:FTUDGLGE/1'
    eeprom_address = 0x50
    
    try:
        print("Initializing I2C connection...")
        i2c = I2CHandler(device_url, eeprom_address)
        print("I2C connection established")
        
        # Calculate address for page 20
        # From your C code: PAGE_SIZE = 64 bytes
        page_size = 64
        page_number = 20
        start_addr = page_number * page_size  # Page 20 * 64 = 1280 (0x500)
        
        print(f"Writing to EEPROM page {page_number} at address {start_addr} (0x{start_addr:04X})")
        
        # Create fault entry structure: fault_code=1, last_timestamp=20, fault_count=2, reserved=0
        # Based on FaultEntry_t structure: 4 bytes fault_code + 4 bytes timestamp + 2 bytes count + 2 bytes reserved = 12 bytes
        
        fault_code = 1
        last_timestamp = 20
        fault_count = 2
        reserved = 0
        
        print(f"Creating fault entry:")
        print(f"  Fault Code: {fault_code}")
        print(f"  Last Timestamp: {last_timestamp}")
        print(f"  Fault Count: {fault_count}")
        print(f"  Reserved: {reserved}")
        
        # Convert to bytes (little-endian format, matching your GUI)
        data_bytes = []
        
        # Fault code (4 bytes, little-endian)
        data_bytes.extend(fault_code.to_bytes(4, byteorder='little'))
        
        # Last timestamp (4 bytes, little-endian)
        data_bytes.extend(last_timestamp.to_bytes(4, byteorder='little'))
        
        # Fault count (2 bytes, little-endian)
        data_bytes.extend(fault_count.to_bytes(2, byteorder='little'))
        
        # Reserved (2 bytes, little-endian)
        data_bytes.extend(reserved.to_bytes(2, byteorder='little'))
        
        print(f"\nGenerated {len(data_bytes)} bytes for fault entry:")
        print("Bytes (hex):", [f"0x{b:02X}" for b in data_bytes])
        print("Bytes (decimal):", data_bytes)
        
        # Write the data to EEPROM
        print(f"Writing {len(data_bytes)} bytes to address {start_addr}...")
        i2c.write_data(data_bytes, start_addr)
        print("Write completed successfully!")
        
        # Verify by reading back the data
        print("\nVerifying written data...")
        read_data = []
        chunk_size = 16
        bytes_left = len(data_bytes)
        read_addr = start_addr
        
        while bytes_left > 0:
            to_read = min(chunk_size, bytes_left)
            chunk = i2c.i2c_port.exchange([read_addr >> 8, read_addr & 0xFF], to_read)
            read_data.extend(chunk)
            read_addr += to_read
            bytes_left -= to_read
        
        print("Read back data (hex):", [f"0x{b:02X}" for b in read_data])
        print("Read back data (decimal):", read_data)
        
        # Parse the read back data to show the fault entry structure
        if len(read_data) >= 12:
            read_fault_code = int.from_bytes(read_data[0:4], byteorder='little')
            read_timestamp = int.from_bytes(read_data[4:8], byteorder='little')
            read_fault_count = int.from_bytes(read_data[8:10], byteorder='little')
            read_reserved = int.from_bytes(read_data[10:12], byteorder='little')
            
            print(f"\nParsed fault entry from EEPROM:")
            print(f"  Fault Code: {read_fault_code}")
            print(f"  Last Timestamp: {read_timestamp}")
            print(f"  Fault Count: {read_fault_count}")
            print(f"  Reserved: {read_reserved}")
        
        # Compare written vs read data
        if data_bytes == read_data:
            print("✅ Verification successful! Data matches.")
        else:
            print("❌ Verification failed! Data mismatch.")
            for i, (written, read_back) in enumerate(zip(data_bytes, read_data)):
                if written != read_back:
                    print(f"  Byte {i}: wrote 0x{written:02X}, read 0x{read_back:02X}")
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    print("EEPROM Alternating Bit Writer")
    print("=" * 40)
    print("This will write 96 bits (12 bytes) of alternating 1s and 0s to EEPROM page 20")
    print("Pattern: 101010101010...")
    
    confirm = input("\nProceed with write operation? (y/N): ")
    if confirm.lower() == 'y':
        write_alternating_bits_to_eeprom()
    else:
        print("Operation cancelled.")