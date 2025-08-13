import tkinter as tk
from tkinter import messagebox
from i2c_handler import I2CHandler, parse_data
from tkinter import filedialog
import binascii


class Crc32:
    crc_table = {}

    def __init__(self, _poly):
        for i in range(256):
            c = i << 24
            for j in range(8):
                c = (c << 1) ^ _poly if (c & 0x80000000) else c << 1
            self.crc_table[i] = c & 0xFFFFFFFF

    def calculate(self, buf):
        crc = 0xFFFFFFFF
        for byte in buf:  # process bytes in order, like STM32
            crc = ((crc << 8) & 0xFFFFFFFF) ^ self.crc_table[(crc >> 24) ^ byte]
        return crc

    def crc_int_to_bytes(self, i):
        return [(i >> 24) & 0xFF, (i >> 16) & 0xFF, (i >> 8) & 0xFF, i & 0xFF]
    
class EEPROMGUI:
    def __init__(self, i2c, master):
        self.crc32 = Crc32(0x04C11DB7)
        self.dark_theme = {
            "BG": "#23272e",
            "PANEL": "#2c313c",
            "ENTRY": "#23272e",
            "LABEL": "#bfc7d5",
            "BUTTON": "#3b82f6",
            "BUTTON_ACTIVE": "#2563eb",
            "BUTTON_TEXT": "#ffffff",
            "HIGHLIGHT": "#3b4252"
        }
        self.light_theme = {
            "BG": "#f0f0f0",
            "PANEL": "#f8f8ff",
            "ENTRY": "#ffffff",
            "LABEL": "#23272e",
            "BUTTON": "#1976d2",
            "BUTTON_ACTIVE": "#1565c0",
            "BUTTON_TEXT": "#ffffff",
            "HIGHLIGHT": "#90caf9"
        }
        self.current_theme = self.light_theme

        self.i2c = i2c
        self.master = master
        master.title("Bison Configuration Tool")
        master.geometry("700x750")
        master.configure(bg=self.current_theme["BG"])

        # Create a logo frame above the top row
        logo_frame = tk.Frame(master, bg=self.current_theme["BG"])
        logo_frame.pack(fill="x", pady=(10,0))
        self.logo_frame = logo_frame  # Save reference for theme updates
        self.logo_photo = tk.PhotoImage(file="C:/Users/ahenley/OneDrive - AMETEK Inc/Desktop/EEPROM w LOGO/EEPROM-GUI/logo.png")
        self.logo_photo = self.logo_photo.subsample(4, 4)
        self.logo_label = tk.Label(logo_frame, image=self.logo_photo, bg=self.current_theme["BG"])
        self.logo_label.pack(side="top", pady=4)
        
        self.i2c = i2c
        self.master = master
        master.title("Bison Configuration Tool")
        master.geometry("700x750")
        master.configure(bg=self.current_theme["BG"])

        font_label = ("Segoe UI", 11)
        font_entry = ("Segoe UI", 11)
        font_button = ("Segoe UI", 11, "bold")


        self.param_labels = [
            "Product", "Version", "Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV",
            "KPD IV Log", "KID IV Log", "Hall Phase", "Speed Command", "Enable", "Rotation", "Open Loop", "OL Voltage Factor", "CRC Checksum"
        ]
        self.param_vars = {}

        # Create a horizontal frame for parameters and fault log
        top_frame = tk.Frame(master, bg=self.current_theme["BG"])
        top_frame.pack(pady=20, padx=20, fill="x", expand=False)
        self.top_frame = top_frame  # Save reference for theme updates

        # Create a centered container for both frames
        center_frame = tk.Frame(top_frame, bg=self.current_theme["BG"])
        center_frame.pack(expand=True)
        self.center_frame = center_frame  # Save reference for theme updates

        param_frame = tk.LabelFrame(
            center_frame, text="EEPROM Parameters", padx=8, pady=8,
            font=("Segoe UI", 12, "bold"),
            bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"], bd=2, relief="groove"
        )
        param_frame.pack(side="left", fill="y", expand=False, padx=(0,20))

        for i, label in enumerate(self.param_labels):
            tk.Label(param_frame, text=label, font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(
                row=i, column=0, sticky="e", padx=8, pady=4
            )
            var = tk.StringVar()
            entry = tk.Entry(param_frame, textvariable=var, width=22, font=font_entry,
                            bg=self.current_theme["ENTRY"], fg=self.current_theme["LABEL"], insertbackground=self.current_theme["LABEL"],
                            highlightbackground=self.current_theme["HIGHLIGHT"], highlightcolor=self.current_theme["HIGHLIGHT"], relief="flat")
            # Ensure CRC is read only for the user
            if label == "CRC Checksum":
                entry.configure(state="readonly")
            entry.grid(row=i, column=1, padx=8, pady=4)
            self.param_vars[label] = var

        button_frame = tk.Frame(master, bg=self.current_theme["BG"])
        button_frame.pack(pady=15)

        button_style = dict(
            font=font_button, bg=self.current_theme["BUTTON"], fg=self.current_theme["BUTTON_TEXT"],
            activebackground=self.current_theme["BUTTON_ACTIVE"], activeforeground=self.current_theme["BUTTON_TEXT"],
            relief="flat", bd=1, padx=12, pady=6, cursor="hand2"
        )

        self.read_button = tk.Button(button_frame, text="Read EEPROM", command=self.read_eeprom, **button_style)
        self.read_button.pack(side="left", padx=8)

        self.write_button = tk.Button(button_frame, text="Write EEPROM", command=self.write_eeprom, **button_style)
        self.write_button.pack(side="left", padx=8)

        self.save_button = tk.Button(button_frame, text="Save to File", command=self.save_to_file, **button_style)
        self.save_button.pack(side="left", padx=8)

        self.load_button = tk.Button(button_frame, text="Load from File", command=self.load_from_file, **button_style)
        self.load_button.pack(side="left", padx=8)

        self.param_frame = param_frame
        self.button_frame = button_frame

        # Fault log parameters box (like EEPROM Parameters)
        self.fault_labels = [
            f"Entry {i+1} Fault Code" for i in range(16)
        ] + [
            f"Entry {i+1} Last Timestamp" for i in range(16)
        ] + [
            f"Entry {i+1} Fault Count" for i in range(16)
        ] + [
            f"Entry {i+1} Reserved" for i in range(16)
        ]
        self.fault_vars = {label: tk.StringVar(value="-") for label in self.fault_labels}

        fault_frame = tk.LabelFrame(
            center_frame, text="Fault Log", padx=15, pady=15,
            font=("Segoe UI", 12, "bold"),
            bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"], bd=2, relief="groove"
        )
        fault_frame.pack(side="right", fill="y", expand=False)
        self.fault_frame = fault_frame

        # Add a label above the fault log for clarity
        tk.Label(fault_frame, text="Fault Log Entries", font=("Segoe UI", 11, "bold"), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=0, columnspan=5, pady=(0,8))

        # Add a canvas and scrollbar for the grid
        canvas = tk.Canvas(fault_frame, bg=self.current_theme["PANEL"], highlightthickness=0, width=560, height=350)
        canvas.grid(row=1, column=0, columnspan=5, sticky="nsew")
        scrollbar = tk.Scrollbar(fault_frame, orient="vertical", command=canvas.yview)
        scrollbar.grid(row=1, column=5, sticky="ns")
        grid_frame = tk.Frame(canvas, bg=self.current_theme["PANEL"])
        canvas.create_window((0,0), window=grid_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        self.fault_grid_frame = grid_frame  # Save reference for theme updates
        self.fault_canvas = canvas  # Save reference for theme updates

        # Display entries vertically: each row is an entry, columns are fields
        columns = ["Entry", "Fault Code", "Last Timestamp", "Fault Count", "Reserved"]
        for col, field in enumerate(columns):
            tk.Label(grid_frame, text=field, font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=col, padx=4, pady=4, sticky="ew")
        for i in range(16):
            tk.Label(grid_frame, text=f"Entry {i+1}", font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=i+1, column=0, padx=4, pady=4, sticky="e")
            for j, field in enumerate(["Fault Code", "Last Timestamp", "Fault Count", "Reserved"]):
                var = self.fault_vars[f"Entry {i+1} {field}"]
                entry = tk.Entry(grid_frame, textvariable=var, width=14, font=font_entry,
                                bg=self.current_theme["ENTRY"], fg=self.current_theme["LABEL"], insertbackground=self.current_theme["LABEL"],
                                highlightbackground=self.current_theme["HIGHLIGHT"], highlightcolor=self.current_theme["HIGHLIGHT"], relief="groove",
                                state="disabled", disabledbackground=self.current_theme["ENTRY"], disabledforeground=self.current_theme["LABEL"])
                entry.grid(row=i+1, column=j+1, padx=4, pady=4, sticky="ew")

        # Set grid weights for columns and rows
        for col in range(5):
            grid_frame.grid_columnconfigure(col, weight=1)
        for row in range(17):  # 16 entries + 1 header row
            grid_frame.grid_rowconfigure(row, weight=1)

        def on_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
        grid_frame.bind("<Configure>", on_configure)

        self.read_faults_button = tk.Button(
            self.button_frame, text="Read Fault Log", command=self.read_fault_log,
            font=font_button, bg=self.current_theme["BUTTON"], fg=self.current_theme["BUTTON_TEXT"],
            activebackground=self.current_theme["BUTTON_ACTIVE"], activeforeground=self.current_theme["BUTTON_TEXT"],
            relief="flat", bd=1, padx=12, pady=6, cursor="hand2"
        )
        self.read_faults_button.pack(side="left", padx=8)

        # Output frame and text (now after fault log)
        output_frame = tk.LabelFrame(
            master, text="CRC Verification", padx=10, pady=10,
            font=("Segoe UI", 11, "bold"), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"], bd=2, relief="groove"
        )
        output_frame.pack(pady=10, padx=20, fill="x", expand=False)
        self.output_frame = output_frame

        # Create a frame for CRC display
        crc_frame = tk.Frame(output_frame, bg=self.current_theme["PANEL"])
        crc_frame.pack(fill="x", pady=5)

        # Stored CRC
        tk.Label(crc_frame, text="Stored CRC:", font=("Segoe UI", 11), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=0, sticky="e", padx=(0,5))
        self.stored_crc_var = tk.StringVar(value="Not Read")
        tk.Label(crc_frame, textvariable=self.stored_crc_var, font=("Consolas", 11), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=1, sticky="w", padx=(0,20))

        # Calculated CRC
        tk.Label(crc_frame, text="Calculated CRC:", font=("Segoe UI", 11), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=2, sticky="e", padx=(0,5))
        self.calculated_crc_var = tk.StringVar(value="Not Calculated")
        tk.Label(crc_frame, textvariable=self.calculated_crc_var, font=("Consolas", 11), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=3, sticky="w", padx=(0,20))

        # Status
        tk.Label(crc_frame, text="Status:", font=("Segoe UI", 11), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=4, sticky="e", padx=(0,5))
        self.crc_status_var = tk.StringVar(value="Pending")
        self.crc_status_label = tk.Label(crc_frame, textvariable=self.crc_status_var, font=("Segoe UI", 11, "bold"), bg=self.current_theme["PANEL"])
        self.crc_status_label.grid(row=0, column=5, sticky="w")

        # Configure grid weights - make the CRC value columns expandable
        crc_frame.grid_columnconfigure(1, weight=1)
        crc_frame.grid_columnconfigure(3, weight=1)
        crc_frame.grid_columnconfigure(5, weight=1)

        self.theme_button = tk.Button(self.button_frame, text="Toggle Dark/Light Mode", command=self.toggle_theme, **button_style)
        self.theme_button.pack(side="left", padx=8)

        self.apply_theme()

    # If the "read" button is selected, we get a read event
    def read_eeprom(self):
        try:
            print("Read button clicked")
            # --- Read 48 bytes from memory address 64 (0x0040) in chunks of 10 ---
            addr = 64
            total_bytes = 48
            chunk_size = 10
            data_48 = []
            bytes_left = total_bytes
            while bytes_left > 0:
                to_read = min(chunk_size, bytes_left)
                chunk = self.i2c.i2c_port.exchange([addr >> 8, addr & 0xFF], to_read)
                data_48.extend(chunk)
                addr += to_read
                bytes_left -= to_read
            print("Read 48 bytes from 0x0040:", list(data_48))

            # --- Read 4 bytes from memory address 256 (0x0100) in one chunk ---
            crc_bytes = self.i2c.i2c_port.exchange([0x01, 0x00], 4)
            print("Read 4 bytes from 0x0100:", list(crc_bytes))

            # Parse and update GUI fields
            parsed_data = parse_data(data_48)
            segments = parsed_data.split()

            # Product (12 bytes, ASCII)
            product_bytes = segments.get('block1_12', [0]*12)
            product_str = ''.join(chr(b) for b in product_bytes).rstrip('\x00')
            self.param_vars["Product"].set(product_str)

            # Version (10 bytes, ASCII)
            version_bytes = segments.get('block2_10', [0]*10)
            version_str = ''.join(chr(b) for b in version_bytes).rstrip('\x00')
            self.param_vars["Version"].set(version_str)

            # 2-byte fields
            block3_2s = segments.get('block3_2s', [[0, 0]]*9)
            for i, label in enumerate(["Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV", "KPD IV Log", "KID IV Log", "Hall Phase"]):
                val = int.from_bytes(block3_2s[i], byteorder='little', signed=False)
                self.param_vars[label].set(val)

            block4_4 = segments.get('block4_4', [0]*4)
            speed_command_val = int.from_bytes(block4_4, byteorder='little', signed=False)
            self.param_vars["Speed Command"].set(speed_command_val)

            block5_1s = segments.get('block5_1s', [0]*3)
            for i, label in enumerate(["Enable", "Rotation", "Open Loop"]):
                self.param_vars[label].set(block5_1s[i])

            ol_voltage_factor = segments.get('ol_voltage_factor', 0)
            self.param_vars["OL Voltage Factor"].set(ol_voltage_factor)

            
            # CRC Checksum: 4 bytes
            crc_stored = int.from_bytes(crc_bytes, byteorder='big')  # or 'big' if STM32 stores big-endian
            crc_calc = self.crc32.calculate(data_48)

            self.param_vars["CRC Checksum"].set(f"0x{crc_stored:08X}")  

            # Update CRC display
            self.stored_crc_var.set(f"0x{crc_stored:08X}")
            self.calculated_crc_var.set(f"0x{crc_calc:08X}")

            if crc_stored == crc_calc:
                self.crc_status_var.set("✓ CRC OK")
                self.crc_status_label.configure(fg="#28a745")  # Green
            else:
                self.crc_status_var.set("✗ CRC MISMATCH")
                self.crc_status_label.configure(fg="#dc3545")  # Red
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Read Error", f"{e}")

    def read_fault_log(self):
        try:
            # Based on C code: EEPROM_Read(EEPROM_FAULT_PAGE, offset, ...)
            # EEPROM_FAULT_PAGE = 20, with PAGE_SIZE = 64 bytes
            page_size = 64  # From C code: #define PAGE_SIZE 64
            fault_page = 20
            addr = fault_page * page_size  # Page 20 * 64 = 1280 (0x500)
            
            entry_size = 12  # EEPROM_FAULT_ENTRY_SIZE
            num_entries = 16  # NUM_KNOWN_FAULTS from C code
            total_bytes = entry_size * num_entries
            chunk_size = 16  # Read in chunks for efficiency
            data = []
            bytes_left = total_bytes
            read_addr = addr
            
            print(f"Reading {total_bytes} bytes from EEPROM page {fault_page} (address {addr}) with page_size={page_size}")
            while bytes_left > 0:
                to_read = min(chunk_size, bytes_left)
                chunk = self.i2c.i2c_port.exchange([read_addr >> 8, read_addr & 0xFF], to_read)
                print(f"Read {to_read} bytes from {read_addr}: {chunk}")
                data.extend(chunk)
                read_addr += to_read
                bytes_left -= to_read

            print(f"Total data read: {data}")
            # Clear fault_vars before each read
            for label in self.fault_labels:
                self.fault_vars[label].set("-")

            # Update fault_vars for each entry
            for i in range(num_entries):
                offset = i * entry_size
                entry_bytes = data[offset:offset+entry_size]
                print(f"Entry {i+1} raw bytes: {entry_bytes}")
                if len(entry_bytes) < entry_size:
                    continue
                fault_code = int.from_bytes(entry_bytes[0:4], byteorder='little')
                last_timestamp = int.from_bytes(entry_bytes[4:8], byteorder='little')
                fault_count = int.from_bytes(entry_bytes[8:10], byteorder='little')
                reserved = int.from_bytes(entry_bytes[10:12], byteorder='little')
                
                # Additional debugging for fault codes
                fault_code_bytes = entry_bytes[0:4]
                print(f"Entry {i+1}: Raw fault code bytes: {fault_code_bytes}")
                print(f"Entry {i+1}: Fault Code=0x{fault_code:08X} (decimal: {fault_code}), Last Timestamp={last_timestamp}, Fault Count={fault_count}, Reserved={reserved}")
                
                # Check if this looks like it might be big-endian instead
                fault_code_big = int.from_bytes(entry_bytes[0:4], byteorder='big')
                print(f"Entry {i+1}: If big-endian, fault code would be: 0x{fault_code_big:08X} (decimal: {fault_code_big})")
                
                # Try to interpret as ASCII text for debugging
                try:
                    ascii_text = ''.join(chr(b) if 32 <= b <= 126 else '.' for b in entry_bytes)
                    print(f"Entry {i+1}: As ASCII text: '{ascii_text}'")
                except:
                    pass

                # Show '—' for uninitialized (all 0xFF) fields
                def show_blank(val, nbytes):
                    if nbytes == 4 and val == 0xFFFFFFFF:
                        return "—"
                    if nbytes == 2 and val == 0xFFFF:
                        return "—"
                    return val

                self.fault_vars[f"Entry {i+1} Fault Code"].set(f"0x{fault_code:08X}" if show_blank(fault_code,4)!="—" else "—")
                self.fault_vars[f"Entry {i+1} Last Timestamp"].set(str(last_timestamp) if show_blank(last_timestamp,4)!="—" else "—")
                self.fault_vars[f"Entry {i+1} Fault Count"].set(str(fault_count) if show_blank(fault_count,2)!="—" else "—")
                self.fault_vars[f"Entry {i+1} Reserved"].set(str(reserved) if show_blank(reserved,2)!="—" else "—")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Fault Log Error", str(e))
    # If the "write" button is selected, we get a write event
    def write_eeprom(self):
        
        try:
            values = []
            # Product: 12 bytes, ASCII
            product = self.param_vars["Product"].get().encode("ascii", errors="replace")[:12]
            product += b'\x00' * (12 - len(product))
            values.extend(product)

            # Version: 10 bytes, ASCII
            version = self.param_vars["Version"].get().encode("ascii", errors="replace")[:10]
            version += b'\x00' * (10 - len(version))
            values.extend(version)

            # 9 fields, 2 bytes each
            for label in ["Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV", "KPD IV Log", "KID IV Log", "Hall Phase"]:
                val_str = self.param_vars[label].get()
                try:
                    val = int(val_str)
                except (ValueError, TypeError):
                    val = 0
                values.extend(val.to_bytes(2, byteorder='little', signed=False))

            # Speed Command: 4 bytes
            val_str = self.param_vars["Speed Command"].get()
            try:
                val = int(val_str)
            except (ValueError, TypeError):
                val = 0
            values.extend(val.to_bytes(4, byteorder='little', signed=False))

            # Enable, Rotation, Open Loop: 1 byte each
            for label in ["Enable", "Rotation", "Open Loop"]:
                val_str = self.param_vars[label].get()
                try:
                    val = int(val_str)
                except (ValueError, TypeError):
                    val = 0
                values.append(val & 0xFF)

            # OL Voltage Factor: 1 byte (new field at the end)
            val_str = self.param_vars["OL Voltage Factor"].get()
            try:
                val = int(val_str)
            except (ValueError, TypeError):
                val = 0
            values.append(val & 0xFF)

            # Ensure the total length is 48 bytes
            if len(values) != 48:
                raise ValueError(f"Data length is {len(values)}, expected 48 bytes.")

            # Calculate CRC32
            
            crc_val = self.crc32.calculate(values)
            crc_bytes = crc_val.to_bytes(4, byteorder='big')

            # Write 48 bytes to address 64
            self.i2c.write_data(values, 64)
            # Write CRC to address 256
            self.i2c.write_data(crc_bytes, 256)

            messagebox.showinfo("Write Success", "Data and CRC written successfully.")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Write Error", str(e))


    def save_to_file(self):
        try:
            file_path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if not file_path:
                return  # User cancelled

            with open(file_path, "w") as f:
                for label in self.param_labels:
                    value = self.param_vars[label].get()
                    f.write(f"{label}: {value}\n")
            messagebox.showinfo("Save Success", f"Parameters saved to {file_path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Save Error", str(e))

    def toggle_theme(self):
        self.current_theme = self.light_theme if self.current_theme == self.dark_theme else self.dark_theme
        self.apply_theme()

    def apply_theme(self):
        theme = self.current_theme
        self.master.configure(bg=theme["BG"])
        # Update top frame background
        self.top_frame.configure(bg=theme["BG"])
        # Update center frame background
        self.center_frame.configure(bg=theme["BG"])
        for child in self.top_frame.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=theme["BG"])
        self.param_frame.configure(bg=theme["PANEL"], fg=theme["LABEL"])
        for child in self.param_frame.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=theme["PANEL"], fg=theme["LABEL"])
            elif isinstance(child, tk.Entry):
                child.configure(
                    bg=theme["ENTRY"], fg=theme["LABEL"], insertbackground=theme["LABEL"],
                    highlightbackground=theme["HIGHLIGHT"], highlightcolor=theme["HIGHLIGHT"]
                )
        self.button_frame.configure(bg=theme["BG"])
        for btn in [self.read_button, self.write_button, self.save_button, self.load_button, self.theme_button]:
            btn.configure(
                bg=theme["BUTTON"], fg=theme["BUTTON_TEXT"],
                activebackground=theme["BUTTON_ACTIVE"], activeforeground=theme["BUTTON_TEXT"]
            )
        self.output_frame.configure(bg=theme["PANEL"], fg=theme["LABEL"])
        
        # Update CRC frame and labels
        for child in self.output_frame.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=theme["PANEL"])
                for grandchild in child.winfo_children():
                    if isinstance(grandchild, tk.Label):
                        grandchild.configure(bg=theme["PANEL"])
                        # Set appropriate color for status label based on current status
                        if grandchild == self.crc_status_label:
                            status_text = self.crc_status_var.get()
                            if "CRC OK" in status_text:
                                grandchild.configure(fg="#28a745")  # Green
                            elif "MISMATCH" in status_text:
                                grandchild.configure(fg="#dc3545")  # Red
                            else:
                                grandchild.configure(fg=theme["LABEL"])  # Default theme color
                        else:
                            grandchild.configure(fg=theme["LABEL"])
        # Update logo frame and label background to match theme
        self.logo_frame.configure(bg=theme["BG"])
        self.logo_label.configure(bg=theme["BG"])
        self.logo_label.lift()

        # Update fault log box background and children
        self.fault_frame.configure(bg=theme["PANEL"], fg=theme["LABEL"])
        # Update canvas background
        if hasattr(self, "fault_canvas"):
            self.fault_canvas.configure(bg=theme["PANEL"])
        # Update grid frame background
        if hasattr(self, "fault_grid_frame"):
            self.fault_grid_frame.configure(bg=theme["PANEL"])
            
        for child in self.fault_frame.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=theme["PANEL"], fg=theme["LABEL"])
            elif isinstance(child, tk.Entry):
                child.configure(
                    bg=theme["ENTRY"], fg=theme["LABEL"], insertbackground=theme["LABEL"],
                    highlightbackground=theme["HIGHLIGHT"], highlightcolor=theme["HIGHLIGHT"],
                )
            elif isinstance(child, tk.Canvas):
                child.configure(bg=theme["PANEL"])
        self.read_faults_button.configure(
            bg=theme["BUTTON"], fg=theme["BUTTON_TEXT"],
            activebackground=theme["BUTTON_ACTIVE"], activeforeground=theme["BUTTON_TEXT"]
        )

        # Recursively update all widgets in the fault log grid
        def update_grid_theme(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Label):
                    child.configure(bg=theme["PANEL"], fg=theme["LABEL"])
                elif isinstance(child, tk.Entry):
                    child.configure(
                        bg=theme["ENTRY"], fg=theme["LABEL"], insertbackground=theme["LABEL"],
                        highlightbackground=theme["HIGHLIGHT"], highlightcolor=theme["HIGHLIGHT"], relief="groove",
                        state="disabled", disabledbackground=theme["ENTRY"], disabledforeground=theme["LABEL"]
                    )
                elif isinstance(child, tk.Frame):
                    child.configure(bg=theme["PANEL"])
                    update_grid_theme(child)
                else:
                    update_grid_theme(child)
        if hasattr(self, "fault_grid_frame"):
            update_grid_theme(self.fault_grid_frame)

    def load_from_file(self):
        try:
            file_path = filedialog.askopenfilename(
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if not file_path:
                return  # User cancelled

            with open(file_path, "r") as f:
                for line in f:
                    if ':' not in line:
                        continue
                    label, value = line.strip().split(':', 1)
                    label = label.strip()
                    value = value.strip()
                    if label in self.param_vars:
                        self.param_vars[label].set(value)
            messagebox.showinfo("Load Success", f"Parameters loaded from {file_path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Load Error", str(e))

if __name__ == "__main__":
    root = tk.Tk()
    device_url = 'ftdi://ftdi:0x6014:FTUDGLGE/1'
    eeprom_address = 0x50
    print("About to initialize I2CHandler")
    try:
        i2c = I2CHandler(device_url, eeprom_address)
        print("I2CHandler initialized")
    except Exception as e:
        tk.messagebox.showerror("I2C Error", f"Failed to initialize I2CHandler:\n{e}")
        root.destroy()
        raise
    app = EEPROMGUI(i2c, root)
    root.mainloop()
