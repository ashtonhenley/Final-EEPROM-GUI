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
            "BG": "#1a1a1a",
            "PANEL": "#2d2d2d",
            "ENTRY": "#3d3d3d",
            "LABEL": "#e0e0e0",
            "BUTTON": "#0C4DA2",          # navy update
            "BUTTON_ACTIVE": "#163a5d",    # darker navy
            "BUTTON_TEXT": "#ffffff",
            "HIGHLIGHT": "#0C4DA2",        # navy highlight
            "SUCCESS": "#4caf50",
            "ERROR": "#f44336",
            "WARNING": "#ff9800",
            "BORDER": "#404040"
        }
        self.light_theme = {
            "BG": "#f5f5f5",
            "PANEL": "#ffffff",
            "ENTRY": "#ffffff",
            "LABEL": "#2c2c2c",
            "BUTTON": "#0C4DA2",          # navy update
            "BUTTON_ACTIVE": "#163a5d",    # darker navy
            "BUTTON_TEXT": "#ffffff",
            "HIGHLIGHT": "#0C4DA2",        # navy highlight
            "SUCCESS": "#4caf50",
            "ERROR": "#f44336",
            "WARNING": "#ff9800",
            "BORDER": "#e0e0e0"
        }
        self.current_theme = self.light_theme

        self.i2c = i2c
        self.master = master
        master.title("Bison Configuration Tool")
        master.geometry("1000x900")
        master.configure(bg=self.current_theme["BG"])
        master.resizable(True, True)

        # Create main container with padding
        self.main_container = tk.Frame(master, bg=self.current_theme["BG"])
        self.main_container.pack(fill="both", expand=True, padx=15, pady=15)

        # Create logo frame with clean styling
        self.logo_frame = tk.Frame(self.main_container, bg=self.current_theme["BG"])
        self.logo_frame.pack(fill="x", pady=(0,15))
        
        self.logo_photo = tk.PhotoImage(file="C:/Users/ahenley/OneDrive - AMETEK Inc/Desktop/EEPROM w LOGO/EEPROM-GUI/logo.png").subsample(4, 4)
        self.logo_label = tk.Label(self.logo_frame, image=self.logo_photo, bg=self.current_theme["BG"])
        self.logo_label.pack(pady=8)

        # ---- CRC VERIFICATION MOVED TO TOP ----
        font_label = ("Segoe UI", 10)
        font_entry = ("Segoe UI", 10)
        font_button = ("Segoe UI", 10, "bold")
        font_header = ("Segoe UI", 12, "bold")
        font_title = ("Segoe UI", 14, "bold")

        # Create a top status frame just below logo for CRC section
        self.status_frame = tk.Frame(self.main_container, bg=self.current_theme["BG"])
        self.status_frame.pack(fill="x", pady=(0,10))

        # Section title without emoji
        self.output_frame = tk.LabelFrame(self.status_frame, text="CRC Verification",
                                          padx=12, pady=8, font=font_header,
                                          bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"],
                                          bd=0, relief="flat", highlightbackground=self.current_theme["BORDER"],
                                          highlightthickness=1)
        self.output_frame.pack(anchor="center")

        crc_frame = tk.Frame(self.output_frame, bg=self.current_theme["PANEL"])
        crc_frame.pack()

        self.stored_crc_var = tk.StringVar(value="Not Read")
        self.calculated_crc_var = tk.StringVar(value="Not Calculated")
        self.crc_status_var = tk.StringVar(value="⏳ Pending")

        crc_elements = [
            ("Stored:", self.stored_crc_var, "Consolas"),
            ("Calculated:", self.calculated_crc_var, "Consolas"),
            ("Status:", self.crc_status_var, "Segoe UI")
        ]
        for col, (text, var, family) in enumerate(crc_elements):
            tk.Label(crc_frame, text=text, font=font_label, bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(row=0, column=col*2, padx=(6 if col else 0,2), pady=2, sticky="e")
            lbl = tk.Label(crc_frame, textvariable=var, font=(family, 10, "bold" if "Status" in text else "normal"), bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"])
            lbl.grid(row=0, column=col*2+1, padx=(0,12), pady=2, sticky="w")
            if "Status" in text:
                self.crc_status_label = lbl
        # ---- END MOVED CRC SECTION ----

        self.param_labels = [
            "Product", "Version", "Speed", "Ramp", "PID KP", "PID KI", "KPD IV", "KID IV",
            "KPD IV Log", "KID IV Log", "Hall Phase", "Speed Command", "Enable", "Rotation", "Open Loop", "OL Voltage Factor", "CRC Checksum"
        ]
        self.param_vars = {}

        # Create frames with improved styling
        # Adjust top_frame so it does not consume all vertical space
        self.top_frame = tk.Frame(self.main_container, bg=self.current_theme["BG"])
        self.top_frame.pack(pady=(0,10), fill="x", expand=False)
        
        # Center container for parameter + fault frames
        self.center_frame = tk.Frame(self.top_frame, bg=self.current_theme["BG"])
        self.center_frame.pack(anchor="center")

        # NEW: dedicated button column on far left
        self.button_column = tk.Frame(self.center_frame, bg=self.current_theme["BG"])
        self.button_column.pack(side="left", anchor="n", padx=(0,20))

        # Parameter frame now directly in center_frame (to the right of buttons)
        self.param_frame = tk.LabelFrame(
            self.center_frame, text="EEPROM Parameters", padx=15, pady=15, font=font_title,
            bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"],
            bd=0, relief="flat", highlightbackground=self.current_theme["BORDER"], highlightthickness=1
        )
        self.param_frame.pack(side="left", fill="y", expand=False, padx=(0,25))

        # Create parameter entries with improved spacing
        row_index = 0
        for i, label in enumerate(self.param_labels):
            # Add some visual grouping
            if i == 4 or i == 10:
                separator = tk.Frame(self.param_frame, height=1, bg=self.current_theme["BORDER"])
                separator.grid(row=row_index, column=0, columnspan=2, sticky="ew", pady=(8,4))
                row_index += 1
                
            tk.Label(self.param_frame, text=label, font=font_label, 
                     bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).grid(
                     row=row_index, column=0, sticky="e", padx=10, pady=6)
            var = tk.StringVar()
            entry = tk.Entry(self.param_frame, textvariable=var, width=20, font=font_entry,
                             bg=self.current_theme["ENTRY"], fg=self.current_theme["LABEL"], 
                             insertbackground=self.current_theme["LABEL"],
                             highlightbackground=self.current_theme["BORDER"], 
                             highlightcolor=self.current_theme["HIGHLIGHT"], 
                             relief="flat", bd=1)
            if label == "CRC Checksum":
                entry.configure(state="readonly", font=("Consolas", 10))
            entry.grid(row=row_index, column=1, padx=10, pady=6, sticky="ew")
            self.param_vars[label] = var
            row_index += 1

        # Configure column weights for better resizing
        self.param_frame.grid_columnconfigure(1, weight=1)

        # BUTTONS now inside button_column only (vertical stack)
        self.button_frame = tk.Frame(self.button_column, bg=self.current_theme["BG"])
        self.button_frame.pack(side="top", pady=4, fill="x")

        button_style = dict(
            font=font_button, bg=self.current_theme["BUTTON"], fg=self.current_theme["BUTTON_TEXT"],
            activebackground=self.current_theme["BUTTON_ACTIVE"], activeforeground=self.current_theme["BUTTON_TEXT"],
            relief="flat", bd=0, padx=14, pady=6, cursor="hand2", anchor="w"
        )
        buttons = [
            ("Read EEPROM", self.read_eeprom),
            ("Write EEPROM", self.write_eeprom),
            ("Save to File", self.save_to_file),
            ("Load from File", self.load_from_file),
            ("Read Fault Log", self.read_fault_log),
            ("Toggle Theme", self.toggle_theme)
        ]
        self.read_button, self.write_button, self.save_button, self.load_button, self.read_faults_button, self.theme_button = [
            tk.Button(self.button_frame, text=text, command=cmd, **button_style) for text, cmd in buttons
        ]
        for btn in [self.read_button, self.write_button, self.save_button, self.load_button, self.read_faults_button, self.theme_button]:
            btn.pack(fill="x", pady=2)

        # INIT fault log data structures (unchanged)
        self.fault_labels = [
            f"Entry {i+1} {field}" for i in range(16)
            for field in ["Fault Code", "Last Timestamp", "Fault Count", "Reserved"]
        ]
        self.fault_vars = {label: tk.StringVar(value='-') for label in self.fault_labels}

        # Fault frame stays to the right
        self.fault_frame = tk.LabelFrame(
            self.center_frame, text="Fault Log", padx=12, pady=12, font=font_title,
            bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"],
            bd=0, relief="flat", highlightbackground=self.current_theme["BORDER"], highlightthickness=1
        )
        self.fault_frame.pack(side="left", anchor="n", fill="y", expand=False)

        # Add fault log header with modern styling
        header_frame = tk.Frame(self.fault_frame, bg=self.current_theme["PANEL"])
        header_frame.pack(fill="x", pady=(0,10))
        
        tk.Label(header_frame, text="Fault Log Entries", font=font_header, 
                bg=self.current_theme["PANEL"], fg=self.current_theme["LABEL"]).pack()

        # Expanded canvas width & height so all columns/rows visible without scroll clipping
        canvas_frame = tk.Frame(self.fault_frame, bg=self.current_theme["PANEL"])
        canvas_frame.pack(fill="both", expand=False)
        self.fault_canvas = tk.Canvas(canvas_frame, bg=self.current_theme["PANEL"], highlightthickness=0,
                                      width=840, height=470, relief="flat", bd=0)
        self.fault_canvas.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(canvas_frame, orient="vertical", command=self.fault_canvas.yview,
                                 bg=self.current_theme["PANEL"], troughcolor=self.current_theme["PANEL"],
                                 activebackground=self.current_theme["HIGHLIGHT"])
        scrollbar.pack(side="right", fill="y")
        self.fault_grid_frame = tk.Frame(self.fault_canvas, bg=self.current_theme["PANEL"])
        self.fault_canvas.create_window((0,0), window=self.fault_grid_frame, anchor="nw")
        self.fault_canvas.configure(yscrollcommand=scrollbar.set)

        # Rebuild grid with adjusted widths (slightly wider Reserved)
        headers = ["Entry", "Fault Code", "Last Timestamp", "Fault Count", "Reserved"]
        col_widths = [8, 16, 18, 12, 14]
        for col, field in enumerate(headers):
            tk.Label(self.fault_grid_frame, text=field, font=font_header, bg=self.current_theme["HIGHLIGHT"], fg="white",
                     pady=6, width=col_widths[col], anchor="center").grid(row=0, column=col, padx=1, pady=1)
        for i in range(16):
            row_bg = self.current_theme["PANEL"] if i % 2 == 0 else self.current_theme["BG"]
            tk.Label(self.fault_grid_frame, text=f"Entry {i+1}", font=font_label, bg=row_bg, fg=self.current_theme["LABEL"],
                     width=col_widths[0], anchor="center").grid(row=i+1, column=0, padx=1, pady=1)
            for j, field in enumerate(headers[1:]):
                var = self.fault_vars[f"Entry {i+1} {field}"]
                tk.Entry(self.fault_grid_frame, textvariable=var, font=font_entry, bg=row_bg, fg=self.current_theme["LABEL"],
                         width=col_widths[j+1], justify="center", highlightbackground=self.current_theme["BORDER"],
                         highlightcolor=self.current_theme["HIGHLIGHT"], relief="flat", bd=1, state="disabled",
                         disabledbackground=row_bg, disabledforeground=self.current_theme["LABEL"], insertbackground=self.current_theme["LABEL"]).grid(
                             row=i+1, column=j+1, padx=1, pady=1)
        for col in range(len(headers)):
            self.fault_grid_frame.grid_columnconfigure(col, weight=0)
        def on_configure(event):
            self.fault_canvas.configure(scrollregion=self.fault_canvas.bbox("all"))
        self.fault_grid_frame.bind("<Configure>", on_configure)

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
                self.crc_status_var.set("✅ CRC OK")
                self.crc_status_label.configure(fg=self.current_theme["SUCCESS"])
            else:
                self.crc_status_var.set("❌ CRC MISMATCH")
                self.crc_status_label.configure(fg=self.current_theme["ERROR"])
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
            
            messagebox.showinfo("Write Success", "✅ Data and CRC written successfully to EEPROM!")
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
                messagebox.showinfo("Save Success", f"📁 Parameters saved successfully to:\n{file_path}")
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
                messagebox.showinfo("Load Success", f"📂 Parameters loaded successfully from:\n{file_path}")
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
            (self.main_container, {"bg": theme["BG"]}),
            (self.top_frame, {"bg": theme["BG"]}),
            (self.center_frame, {"bg": theme["BG"]}),
            (self.param_frame, {"bg": theme["PANEL"], "fg": theme["LABEL"], "highlightbackground": theme["BORDER"]}),
            (self.button_frame, {"bg": theme["BG"]}),
            (self.output_frame, {"bg": theme["PANEL"], "fg": theme["LABEL"], "highlightbackground": theme["BORDER"]}),
            (self.fault_frame, {"bg": theme["PANEL"], "fg": theme["LABEL"], "highlightbackground": theme["BORDER"]}),
            (self.logo_frame, {"bg": theme["BG"]}),
            (self.logo_label, {"bg": theme["BG"]})
        ]
        
        for component, config in components:
            component.configure(**config)

        # Update buttons with improved styling
        button_config = {
            "bg": theme["BUTTON"], 
            "fg": theme["BUTTON_TEXT"], 
            "activebackground": theme["BUTTON_ACTIVE"], 
            "activeforeground": theme["BUTTON_TEXT"]
        }
        for btn in [self.read_button, self.write_button, self.save_button, self.load_button, self.theme_button, self.read_faults_button]:
            btn.configure(**button_config)

        # Update parameter frame children
        for child in self.param_frame.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=theme["PANEL"], fg=theme["LABEL"])
            elif isinstance(child, tk.Entry):
                child.configure(bg=theme["ENTRY"], fg=theme["LABEL"], insertbackground=theme["LABEL"], 
                              highlightbackground=theme["BORDER"], highlightcolor=theme["HIGHLIGHT"])
            elif isinstance(child, tk.Frame):  # Separator lines
                child.configure(bg=theme["BORDER"])

        # Update CRC frame with theme colors
        for child in self.output_frame.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=theme["PANEL"])
                for grandchild in child.winfo_children():
                    if isinstance(grandchild, tk.Label):
                        grandchild.configure(bg=theme["PANEL"])
                        if grandchild == self.crc_status_label:
                            status_text = self.crc_status_var.get()
                            if "CRC OK" in status_text:
                                color = theme["SUCCESS"]
                            elif "MISMATCH" in status_text:
                                color = theme["ERROR"]
                            else:
                                color = theme["LABEL"]
                            grandchild.configure(fg=color)
                        else:
                            grandchild.configure(fg=theme["LABEL"])

        # Update fault log with alternating row colors and improved theming
        def update_all_fault_widgets(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Label):
                    gi = child.grid_info()
                    if gi and gi.get('row') == 0:  # header row
                        child.configure(bg=self.current_theme["HIGHLIGHT"], fg="white")
                    else:
                        row = gi.get('row', 1)
                        if row > 0:
                            row_bg = self.current_theme["PANEL"] if (row-1) % 2 == 0 else self.current_theme["BG"]
                            child.configure(bg=row_bg, fg=self.current_theme["LABEL"])
                elif isinstance(child, tk.Entry):
                    gi = child.grid_info()
                    if gi:
                        row = gi.get('row', 0)
                        row_bg = self.current_theme["PANEL"] if (row-1) % 2 == 0 else self.current_theme["BG"] if row > 0 else self.current_theme["PANEL"]
                        child.configure(bg=row_bg, fg=self.current_theme["LABEL"], disabledbackground=row_bg,
                                        disabledforeground=self.current_theme["LABEL"], insertbackground=self.current_theme["LABEL"],
                                        highlightbackground=self.current_theme["BORDER"], highlightcolor=self.current_theme["HIGHLIGHT"]) 
                elif isinstance(child, tk.Frame):
                    child.configure(bg=self.current_theme["PANEL"])
                    update_all_fault_widgets(child)
                elif isinstance(child, tk.Canvas):
                    child.configure(bg=self.current_theme["PANEL"])
                elif isinstance(child, tk.Scrollbar):
                    child.configure(bg=self.current_theme["PANEL"], troughcolor=self.current_theme["PANEL"], activebackground=self.current_theme["HIGHLIGHT"]) 
        
        # Update fault frame and all its children
        update_all_fault_widgets(self.fault_frame)
        
        # Update canvas and grid frame specifically
        if hasattr(self, "fault_canvas"):
            self.fault_canvas.configure(bg=theme["PANEL"])
        if hasattr(self, "fault_grid_frame"):
            self.fault_grid_frame.configure(bg=theme["PANEL"])
            update_all_fault_widgets(self.fault_grid_frame)

        # After updating crc frame colors adjust status color again
        status_text = self.crc_status_var.get()
        if "CRC OK" in status_text:
            self.crc_status_label.configure(fg=self.current_theme["SUCCESS"])
        elif "MISMATCH" in status_text:
            self.crc_status_label.configure(fg=self.current_theme["ERROR"])
        else:
            self.crc_status_label.configure(fg=self.current_theme["LABEL"])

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
