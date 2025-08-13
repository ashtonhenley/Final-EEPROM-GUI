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

        # Create logo frame
        self.logo_frame = tk.Frame(master, bg=self.current_theme["BG"])
        self.logo_frame.pack(fill="x", pady=(10,0))
        self.logo_photo = tk.PhotoImage(file="C:/Users/ahenley/OneDrive - AMETEK Inc/Desktop/EEPROM w LOGO/EEPROM-GUI/logo.png").subsample(4, 4)
        self.logo_label = tk.Label(self.logo_frame, image=self.logo_photo, bg=self.current_theme["BG"])
        self.logo_label.pack(side="top", pady=4)

        font_label = ("Segoe UI", 11)
        font_entry = ("Segoe UI", 11)
        font_button = ("Segoe UI", 11, "bold")

        self.param_labels = [
            "Product", "Version", "Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV",
            "KPD IV Log", "KID IV Log", "Hall Phase", "Speed Command", "Enable", "Rotation", "Open Loop", "OL Voltage Factor", "CRC Checksum"
        ]
        self.param_vars = {}

        # Create frames
        self.top_frame = tk.Frame(master, bg=self.current_theme["BG"])
        self.top_frame.pack(pady=20, padx=20, fill="x", expand=False)
        
        self.center_frame = tk.Frame(self.top_frame, bg=self.current_theme["BG"])
        self.center_frame.pack(expand=True)

        # Parameter frame
        self.param_frame = tk.LabelFrame(
            self.center_frame, text="EEPROM Parameters", padx=8, pady=8, font=("Segoe UI", 12, "bold"),
            bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"], bd=2, relief="groove"
        )
        self.param_frame.pack(side="left", fill="y", expand=False, padx=(0,20))

        # Create parameter entries
        for i, label in enumerate(self.param_labels):
            tk.Label(self.param_frame, text=label, font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=i, column=0, sticky="e", padx=8, pady=4)
            var = tk.StringVar()
            entry = tk.Entry(self.param_frame, textvariable=var, width=22, font=font_entry,
                            bg=self.current_theme["ENTRY"], fg=self.current_theme["LABEL"], insertbackground=self.current_theme["LABEL"],
                            highlightbackground=self.current_theme["HIGHLIGHT"], highlightcolor=self.current_theme["HIGHLIGHT"], relief="flat")
            if label == "CRC Checksum":
                entry.configure(state="readonly")
            entry.grid(row=i, column=1, padx=8, pady=4)
            self.param_vars[label] = var

        self.button_frame = tk.Frame(master, bg=self.current_theme["BG"])
        self.button_frame.pack(pady=15)

        button_style = dict(
            font=font_button, bg=self.current_theme["BUTTON"], fg=self.current_theme["BUTTON_TEXT"],
            activebackground=self.current_theme["BUTTON_ACTIVE"], activeforeground=self.current_theme["BUTTON_TEXT"],
            relief="flat", bd=1, padx=12, pady=6, cursor="hand2"
        )

        # Create buttons
        buttons = [
            ("Read EEPROM", self.read_eeprom),
            ("Write EEPROM", self.write_eeprom),
            ("Save to File", self.save_to_file),
            ("Load from File", self.load_from_file)
        ]
        
        self.read_button, self.write_button, self.save_button, self.load_button = [
            tk.Button(self.button_frame, text=text, command=cmd, **button_style) for text, cmd in buttons
        ]
        
        for btn in [self.read_button, self.write_button, self.save_button, self.load_button]:
            btn.pack(side="left", padx=8)

        # Fault log frame
        self.fault_labels = [f"Entry {i+1} {field}" for i in range(16) for field in ["Fault Code", "Last Timestamp", "Fault Count", "Reserved"]]
        self.fault_vars = {label: tk.StringVar(value="-") for label in self.fault_labels}

        self.fault_frame = tk.LabelFrame(
            self.center_frame, text="Fault Log", padx=15, pady=15, font=("Segoe UI", 12, "bold"),
            bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"], bd=2, relief="groove"
        )
        self.fault_frame.pack(side="right", fill="y", expand=False)

        # Add fault log header and canvas
        tk.Label(self.fault_frame, text="Fault Log Entries", font=("Segoe UI", 11, "bold"), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=0, columnspan=5, pady=(0,8))

        # Canvas with scrollbar for fault log
        self.fault_canvas = tk.Canvas(self.fault_frame, bg=self.current_theme["PANEL"], highlightthickness=0, width=560, height=350)
        self.fault_canvas.grid(row=1, column=0, columnspan=5, sticky="nsew")
        scrollbar = tk.Scrollbar(self.fault_frame, orient="vertical", command=self.fault_canvas.yview)
        scrollbar.grid(row=1, column=5, sticky="ns")
        
        self.fault_grid_frame = tk.Frame(self.fault_canvas, bg=self.current_theme["PANEL"])
        self.fault_canvas.create_window((0,0), window=self.fault_grid_frame, anchor="nw")
        self.fault_canvas.configure(yscrollcommand=scrollbar.set)

        # Display fault log grid
        columns = ["Entry", "Fault Code", "Last Timestamp", "Fault Count", "Reserved"]
        for col, field in enumerate(columns):
            tk.Label(self.fault_grid_frame, text=field, font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=col, padx=4, pady=4, sticky="ew")
        for i in range(16):
            tk.Label(self.fault_grid_frame, text=f"Entry {i+1}", font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=i+1, column=0, padx=4, pady=4, sticky="e")
            for j, field in enumerate(["Fault Code", "Last Timestamp", "Fault Count", "Reserved"]):
                var = self.fault_vars[f"Entry {i+1} {field}"]
                entry = tk.Entry(self.fault_grid_frame, textvariable=var, width=14, font=font_entry,
                                bg=self.current_theme["ENTRY"], fg=self.current_theme["LABEL"], insertbackground=self.current_theme["LABEL"],
                                highlightbackground=self.current_theme["HIGHLIGHT"], highlightcolor=self.current_theme["HIGHLIGHT"], relief="groove",
                                state="disabled", disabledbackground=self.current_theme["ENTRY"], disabledforeground=self.current_theme["LABEL"])
                entry.grid(row=i+1, column=j+1, padx=4, pady=4, sticky="ew")

        # Configure grid weights
        for col in range(5):
            self.fault_grid_frame.grid_columnconfigure(col, weight=1)
        for row in range(17):
            self.fault_grid_frame.grid_rowconfigure(row, weight=1)

        def on_configure(event):
            self.fault_canvas.configure(scrollregion=self.fault_canvas.bbox("all"))
        self.fault_grid_frame.bind("<Configure>", on_configure)

        self.read_faults_button = tk.Button(
            self.button_frame, text="Read Fault Log", command=self.read_fault_log,
            font=font_button, bg=self.current_theme["BUTTON"], fg=self.current_theme["BUTTON_TEXT"],
            activebackground=self.current_theme["BUTTON_ACTIVE"], activeforeground=self.current_theme["BUTTON_TEXT"],
            relief="flat", bd=1, padx=12, pady=6, cursor="hand2"
        )
        self.read_faults_button.pack(side="left", padx=8)

        # CRC Verification section
        self.output_frame = tk.LabelFrame(master, text="CRC Verification", padx=10, pady=10, font=("Segoe UI", 11, "bold"), 
                                         bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"], bd=2, relief="groove")
        self.output_frame.pack(pady=10, padx=20, fill="x", expand=False)

        crc_frame = tk.Frame(self.output_frame, bg=self.current_theme["PANEL"])
        crc_frame.pack(fill="x", pady=5)

        # CRC display elements
        self.stored_crc_var = tk.StringVar(value="Not Read")
        self.calculated_crc_var = tk.StringVar(value="Not Calculated")
        self.crc_status_var = tk.StringVar(value="Pending")
        
        crc_elements = [
            ("Stored CRC:", self.stored_crc_var, "Consolas"),
            ("Calculated CRC:", self.calculated_crc_var, "Consolas"),
            ("Status:", self.crc_status_var, "Segoe UI")
        ]
        
        for i, (label_text, var, font_family) in enumerate(crc_elements):
            col = i * 2
            tk.Label(crc_frame, text=label_text, font=("Segoe UI", 11), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=col, sticky="e", padx=(0,5))
            label = tk.Label(crc_frame, textvariable=var, font=(font_family, 11, "bold" if "Status" in label_text else "normal"), bg=self.current_theme["PANEL"])
            label.grid(row=0, column=col+1, sticky="w", padx=(0,20))
            if "Status" in label_text:
                self.crc_status_label = label

        # Configure grid weights
        for col in [1, 3, 5]:
            crc_frame.grid_columnconfigure(col, weight=1)

        self.theme_button = tk.Button(self.button_frame, text="Toggle Dark/Light Mode", command=self.toggle_theme, **button_style)
        self.theme_button.pack(side="left", padx=8)

        self.apply_theme()

    # If the "read" button is selected, we get a read event
    def read_eeprom(self):
        try:
            # Read EEPROM data in chunks
            addr, data_48 = 64, []
            for _ in range(5):  # 48 bytes in chunks of ~10
                chunk_size = min(10, 48 - len(data_48))
                data_48.extend(self.i2c.i2c_port.exchange([addr >> 8, addr & 0xFF], chunk_size))
                addr += chunk_size

            # Read CRC and parse data
            crc_bytes = self.i2c.i2c_port.exchange([0x01, 0x00], 4)
            segments = parse_data(data_48).split()

            # Update GUI fields efficiently
            field_configs = [
                ("Product", segments.get('block1_12', [0]*12), lambda b: ''.join(chr(x) for x in b).rstrip('\x00')),
                ("Version", segments.get('block2_10', [0]*10), lambda b: ''.join(chr(x) for x in b).rstrip('\x00')),
            ]
            
            for label, data, converter in field_configs:
                self.param_vars[label].set(converter(data))

            # Handle numeric fields
            block3_2s = segments.get('block3_2s', [[0, 0]]*9)
            for i, label in enumerate(["Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV", "KPD IV Log", "KID IV Log", "Hall Phase"]):
                self.param_vars[label].set(int.from_bytes(block3_2s[i], byteorder='little'))

            self.param_vars["Speed Command"].set(int.from_bytes(segments.get('block4_4', [0]*4), byteorder='little'))
            
            for i, label in enumerate(["Enable", "Rotation", "Open Loop"]):
                self.param_vars[label].set(segments.get('block5_1s', [0]*3)[i])
            
            self.param_vars["OL Voltage Factor"].set(segments.get('ol_voltage_factor', 0))

            # CRC verification
            crc_stored, crc_calc = int.from_bytes(crc_bytes, byteorder='big'), self.crc32.calculate(data_48)
            self.param_vars["CRC Checksum"].set(f"0x{crc_stored:08X}")
            self.stored_crc_var.set(f"0x{crc_stored:08X}")
            self.calculated_crc_var.set(f"0x{crc_calc:08X}")
            
            if crc_stored == crc_calc:
                self.crc_status_var.set("✓ CRC OK")
                self.crc_status_label.configure(fg="#28a745")
            else:
                self.crc_status_var.set("✗ CRC MISMATCH")
                self.crc_status_label.configure(fg="#dc3545")
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Read Error", str(e))

    def read_fault_log(self):
        try:
            # Read fault log data
            addr, data = 20 * 64, []  # Page 20 * 64 bytes
            for i in range(12):  # 192 bytes in 16-byte chunks
                chunk = self.i2c.i2c_port.exchange([(addr + i*16) >> 8, (addr + i*16) & 0xFF], 16)
                data.extend(chunk)

            # Clear and update fault variables
            for label in self.fault_labels:
                self.fault_vars[label].set("-")

            # Process each entry
            for i in range(16):
                entry_bytes = data[i*12:(i+1)*12]
                if len(entry_bytes) < 12:
                    continue
                    
                values = [
                    int.from_bytes(entry_bytes[0:4], byteorder='little'),   # fault_code
                    int.from_bytes(entry_bytes[4:8], byteorder='little'),   # timestamp
                    int.from_bytes(entry_bytes[8:10], byteorder='little'),  # fault_count
                    int.from_bytes(entry_bytes[10:12], byteorder='little')  # reserved
                ]
                
                fields = ["Fault Code", "Last Timestamp", "Fault Count", "Reserved"]
                for j, (field, val) in enumerate(zip(fields, values)):
                    display_val = "—" if (j < 2 and val == 0xFFFFFFFF) or (j >= 2 and val == 0xFFFF) else (f"0x{val:08X}" if j == 0 else str(val))
                    self.fault_vars[f"Entry {i+1} {field}"].set(display_val)
                    
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Fault Log Error", str(e))
    # If the "write" button is selected, we get a write event
    def write_eeprom(self):
        try:
            values = []
            
            # String fields with padding
            for label, size in [("Product", 12), ("Version", 10)]:
                data = self.param_vars[label].get().encode("ascii", errors="replace")[:size]
                values.extend(data + b'\x00' * (size - len(data)))

            # Numeric fields
            numeric_fields = ["Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV", "KPD IV Log", "KID IV Log", "Hall Phase"]
            for label in numeric_fields:
                val = int(self.param_vars[label].get() or 0)
                values.extend(val.to_bytes(2, byteorder='little'))

            # Speed Command (4 bytes)
            val = int(self.param_vars["Speed Command"].get() or 0)
            values.extend(val.to_bytes(4, byteorder='little'))

            # Single byte fields
            for label in ["Enable", "Rotation", "Open Loop", "OL Voltage Factor"]:
                values.append(int(self.param_vars[label].get() or 0) & 0xFF)

            if len(values) != 48:
                raise ValueError(f"Data length is {len(values)}, expected 48 bytes.")

            # Calculate and write CRC
            crc_val = self.crc32.calculate(values)
            self.i2c.write_data(values, 64)
            self.i2c.write_data(crc_val.to_bytes(4, byteorder='big'), 256)
            
            messagebox.showinfo("Write Success", "Data and CRC written successfully.")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Write Error", str(e))


    def save_to_file(self):
        try:
            file_path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
            if file_path:
                with open(file_path, "w") as f:
                    f.writelines(f"{label}: {self.param_vars[label].get()}\n" for label in self.param_labels)
                messagebox.showinfo("Save Success", f"Parameters saved to {file_path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Save Error", str(e))

    def load_from_file(self):
        try:
            file_path = filedialog.askopenfilename(defaultextension=".txt", filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
            if file_path:
                with open(file_path, "r") as f:
                    for line in f:
                        if ':' in line:
                            label, value = line.strip().split(':', 1)
                            label, value = label.strip(), value.strip()
                            if label in self.param_vars:
                                self.param_vars[label].set(value)
                messagebox.showinfo("Load Success", f"Parameters loaded from {file_path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Load Error", str(e))

    def toggle_theme(self):
        self.current_theme = self.light_theme if self.current_theme == self.dark_theme else self.dark_theme
        self.apply_theme()

    def apply_theme(self):
        theme = self.current_theme
        # Update main components
        components = [
            (self.master, {"bg": theme["BG"]}),
            (self.top_frame, {"bg": theme["BG"]}),
            (self.center_frame, {"bg": theme["BG"]}),
            (self.param_frame, {"bg": theme["PANEL"], "fg": theme["LABEL"]}),
            (self.button_frame, {"bg": theme["BG"]}),
            (self.output_frame, {"bg": theme["PANEL"], "fg": theme["LABEL"]}),
            (self.fault_frame, {"bg": theme["PANEL"], "fg": theme["LABEL"]}),
            (self.logo_frame, {"bg": theme["BG"]}),
            (self.logo_label, {"bg": theme["BG"]})
        ]
        
        for component, config in components:
            component.configure(**config)

        # Update buttons
        button_config = {"bg": theme["BUTTON"], "fg": theme["BUTTON_TEXT"], "activebackground": theme["BUTTON_ACTIVE"], "activeforeground": theme["BUTTON_TEXT"]}
        for btn in [self.read_button, self.write_button, self.save_button, self.load_button, self.theme_button, self.read_faults_button]:
            btn.configure(**button_config)

        # Update parameter frame children
        for child in self.param_frame.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=theme["PANEL"], fg=theme["LABEL"])
            elif isinstance(child, tk.Entry):
                child.configure(bg=theme["ENTRY"], fg=theme["LABEL"], insertbackground=theme["LABEL"], highlightbackground=theme["HIGHLIGHT"], highlightcolor=theme["HIGHLIGHT"])

        # Update CRC frame
        for child in self.output_frame.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=theme["PANEL"])
                for grandchild in child.winfo_children():
                    if isinstance(grandchild, tk.Label):
                        grandchild.configure(bg=theme["PANEL"])
                        if grandchild == self.crc_status_label:
                            status_text = self.crc_status_var.get()
                            color = "#28a745" if "CRC OK" in status_text else "#dc3545" if "MISMATCH" in status_text else theme["LABEL"]
                            grandchild.configure(fg=color)
                        else:
                            grandchild.configure(fg=theme["LABEL"])

        # Update fault log
        self.fault_frame.configure(bg=theme["PANEL"], fg=theme["LABEL"])
        
        # Update ALL children in fault frame recursively
        def update_all_fault_widgets(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Label):
                    child.configure(bg=theme["PANEL"], fg=theme["LABEL"])
                elif isinstance(child, tk.Entry):
                    child.configure(bg=theme["ENTRY"], fg=theme["LABEL"], insertbackground=theme["LABEL"], 
                                  highlightbackground=theme["HIGHLIGHT"], highlightcolor=theme["HIGHLIGHT"], 
                                  relief="groove", state="disabled", disabledbackground=theme["ENTRY"], 
                                  disabledforeground=theme["LABEL"])
                elif isinstance(child, tk.Frame):
                    child.configure(bg=theme["PANEL"])
                    update_all_fault_widgets(child)
                elif isinstance(child, tk.Canvas):
                    child.configure(bg=theme["PANEL"])
                elif isinstance(child, tk.Scrollbar):
                    child.configure(bg=theme["PANEL"], troughcolor=theme["PANEL"])
        
        # Update fault frame and all its children
        update_all_fault_widgets(self.fault_frame)
        
        # Also specifically update canvas and grid frame
        if hasattr(self, "fault_canvas"):
            self.fault_canvas.configure(bg=theme["PANEL"])
        if hasattr(self, "fault_grid_frame"):
            self.fault_grid_frame.configure(bg=theme["PANEL"])
            update_all_fault_widgets(self.fault_grid_frame)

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
