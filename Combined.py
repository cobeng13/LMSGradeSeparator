import csv
import os
import re
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "CSV → Responses Suite (Mass / Individual Combined / Individual Separate)"

# ---------- helpers ----------
def resource_path(relative_path: str) -> str:
    # For PyInstaller
    try:
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def clean(s: str) -> str:
    s = (s or "").strip()
    return "" if s.lower() == "nan" else s

def find_col(header, candidates):
    lower = [h.strip().lower() for h in header]
    for cand in candidates:
        if cand in lower:
            return header[lower.index(cand)]
    return None

def detect_columns(header):
    """
    Return (first_col, last_col, name_col, response_cols).
    - First/Last are flexible; falls back to single 'Name'.
    - Response columns are anything starting with 'response' (case-insensitive).
    """
    trimmed = [h.strip() for h in header]
    lower = [h.lower() for h in trimmed]

    first_col = find_col(trimmed, ["first name", "firstname", "given name", "first", "givenname", "given"])
    last_col  = find_col(trimmed, ["last name", "lastname", "surname", "last", "family name", "familyname"])
    name_col  = find_col(trimmed, ["name", "full name", "fullname"])

    response_cols = [trimmed[i] for i, h in enumerate(lower) if h.startswith("response")]
    return first_col, last_col, name_col, response_cols

def compose_display_name(row, first_col, last_col, name_col) -> str:
    """Display line header: 'Last, First' or single name."""
    first = clean(row.get(first_col, "")) if first_col else ""
    last  = clean(row.get(last_col, "")) if last_col else ""
    single = clean(row.get(name_col, "")) if name_col else ""

    if last or first:
        if last and first:
            return f"{last}, {first}"
        return last or first
    return single if single else "(No name)"

def sanitize_filename(name: str) -> str:
    # Trim, remove commas, collapse whitespace to underscores, replace forbidden chars
    name = (name or "").strip().replace(",", "")
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r'[<>:"/\\|?*]', "-", name)
    return name or "NoName"

def ensure_unique_path(path: str) -> str:
    """If path exists, append (1), (2), ... to make it unique."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while True:
        candidate = f"{base} ({i}){ext}"
        if not os.path.exists(candidate):
            return candidate
        i += 1

def folderize(label: str) -> str:
    """Safe folder name from a header like 'Response 2'."""
    label = (label or "Response").strip()
    label = re.sub(r'[<>:"/\\|?*]', "-", label)
    label = re.sub(r"\s+", " ", label)
    return label or "Response"

def build_mass_block(name, responses, sep, label_prefix="Res"):
    """
    For Mass & Individual Combined:
    Name
    Res 1: ...
    Res 2: ...
    sep
    """
    lines = [name]
    idx = 1
    for v in responses:
        v = clean(v)
        if v:
            lines.append(f"{label_prefix} {idx}: {v}")
            idx += 1
    lines.append(sep)
    return "\n".join(lines) + "\n\n"

# ---------- app ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("820x420")
        self.minsize(800, 400)

        # State
        self.mode = tk.StringVar(value="Mass (single file)")
        self.csv_path = tk.StringVar()
        self.save_path = tk.StringVar()       # file path for Mass
        self.out_dir = tk.StringVar()         # folder for Individual modes
        self.separator = tk.StringVar(value="-------")
        self.filename_pattern = tk.StringVar(value="{last}_{first}.txt")  # used in Individual modes
        self.include_label = tk.BooleanVar(value=True)  # for Individual Separate files

        self._build_ui()

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        # Mode
        tk.Label(self, text="Mode:").grid(row=0, column=0, sticky="e", **pad)
        mode_cb = ttk.Combobox(self, textvariable=self.mode, state="readonly", width=36,
                               values=[
                                   "Mass (single file)",
                                   "Individual Combined (1 file per student)",
                                   "Individual Separate (1 file per student per response)"
                               ])
        mode_cb.grid(row=0, column=1, sticky="w", **pad)
        mode_cb.bind("<<ComboboxSelected>>", lambda e: self._on_mode_change())

        # CSV
        tk.Label(self, text="CSV file:").grid(row=1, column=0, sticky="e", **pad)
        tk.Entry(self, textvariable=self.csv_path, width=60).grid(row=1, column=1, **pad)
        tk.Button(self, text="Browse…", command=self.pick_csv).grid(row=1, column=2, **pad)

        # Separator
        tk.Label(self, text="Separator (after last response):").grid(row=2, column=0, sticky="e", **pad)
        tk.Entry(self, textvariable=self.separator, width=20).grid(row=2, column=1, sticky="w", **pad)

        # Filename pattern (for Individual modes)
        tk.Label(self, text="Filename pattern (individual modes):").grid(row=3, column=0, sticky="e", **pad)
        tk.Entry(self, textvariable=self.filename_pattern, width=40).grid(row=3, column=1, sticky="w", **pad)
        tk.Label(self, text="Use {last}, {first}, {name}. Ex: {last}_{first}.txt", fg="#555").grid(row=3, column=1, sticky="e", padx=10)

        # Include label (Individual Separate)
        tk.Checkbutton(self, text='Include "Response N:" line in separate files', variable=self.include_label)\
            .grid(row=4, column=1, sticky="w", **pad)

        # Output pickers (swap visibility by mode)
        self.mass_frame = tk.Frame(self)
        self.indiv_frame = tk.Frame(self)

        # Mass (single file) output
        tk.Label(self.mass_frame, text="Output .txt file:").grid(row=0, column=0, sticky="e", **pad)
        tk.Entry(self.mass_frame, textvariable=self.save_path, width=60).grid(row=0, column=1, **pad)
        tk.Button(self.mass_frame, text="Save as…", command=self.pick_output_file).grid(row=0, column=2, **pad)
        self.mass_frame.grid(row=5, column=0, columnspan=3, sticky="w")

        # Individual (folder)
        tk.Label(self.indiv_frame, text="Output folder:").grid(row=0, column=0, sticky="e", **pad)
        tk.Entry(self.indiv_frame, textvariable=self.out_dir, width=60).grid(row=0, column=1, **pad)
        tk.Button(self.indiv_frame, text="Choose…", command=self.pick_output_dir).grid(row=0, column=2, **pad)
        # initially hide; will show when mode changes
        # self.indiv_frame.grid(row=5, column=0, columnspan=3, sticky="w")

        # Run
        tk.Button(self, text="Run", width=20, command=self.run).grid(row=6, column=1, sticky="w", **pad)

        # Help
        help_txt = (
            "What it does:\n"
            "• Detects First+Last (or single Name) and prints 'Last, First'.\n"
            "• Response columns = headers starting with 'Response' (Response, Response 2, ...).\n"
            "• Mass: writes all students to one .txt (with separators after each student).\n"
            "• Individual Combined: one .txt per student (all responses).\n"
            "• Individual Separate: creates a folder per Response column, then one .txt per student (that response only).\n"
        )
        tk.Label(self, text=help_txt, justify="left").grid(row=7, column=0, columnspan=3, sticky="w", padx=10, pady=4)

    def _on_mode_change(self):
        # Swap output widgets depending on mode
        mode = self.mode.get()
        if "Mass" in mode:
            self.indiv_frame.grid_forget()
            self.mass_frame.grid(row=5, column=0, columnspan=3, sticky="w")
        else:
            self.mass_frame.grid_forget()
            self.indiv_frame.grid(row=5, column=0, columnspan=3, sticky="w")

    def pick_csv(self):
        path = filedialog.askopenfilename(
            title="Select CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if path:
            self.csv_path.set(path)
            base_dir = os.path.dirname(path)
            base_name = os.path.splitext(os.path.basename(path))[0]
            # sensible defaults
            self.save_path.set(os.path.join(base_dir, f"{base_name}_mass.txt"))
            self.out_dir.set(os.path.join(base_dir, f"{base_name}_outputs"))

    def pick_output_file(self):
        path = filedialog.asksaveasfilename(
            title="Save Output As",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt")]
        )
        if path:
            self.save_path.set(path)

    def pick_output_dir(self):
        path = filedialog.askdirectory(title="Choose output folder")
        if path:
            self.out_dir.set(path)

    def run(self):
        mode = self.mode.get()
        csv_path = self.csv_path.get().strip()
        sep = self.separator.get().strip() or "-------"

        if not csv_path:
            messagebox.showwarning(APP_TITLE, "Please choose a CSV file.")
            return

        try:
            with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                header = reader.fieldnames
                if not header:
                    raise ValueError("CSV has no header row.")

                first_col, last_col, name_col, response_cols = detect_columns(header)
                if not (first_col or last_col or name_col):
                    raise ValueError("Could not detect name columns ('First/Last' or 'Name').")
                if not response_cols:
                    raise ValueError("No response columns found. Make sure headers start with 'Response'.")

                if "Mass" in mode:
                    self._do_mass(reader, first_col, last_col, name_col, response_cols, sep)
                elif "Combined" in mode:
                    self._do_individual_combined(reader, first_col, last_col, name_col, response_cols, sep)
                else:
                    self._do_individual_separate(reader, first_col, last_col, name_col, response_cols)

        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Failed:\n{e}")

    # ---------- modes ----------
    def _do_mass(self, reader, first_col, last_col, name_col, response_cols, sep):
        out_path = self.save_path.get().strip()
        if not out_path:
            messagebox.showwarning(APP_TITLE, "Please choose where to save the Mass output file.")
            return

        blocks = []
        for row in reader:
            name = compose_display_name(row, first_col, last_col, name_col)
            responses = [row.get(col, "") for col in response_cols]
            blocks.append(build_mass_block(name, responses, sep, label_prefix="Res"))

        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f_out:
            f_out.writelines(blocks)

        messagebox.showinfo(APP_TITLE, f"Done!\nSaved to:\n{out_path}")

    def _do_individual_combined(self, reader, first_col, last_col, name_col, response_cols, sep):
        out_dir = self.out_dir.get().strip()
        pattern = (self.filename_pattern.get().strip() or "{last}_{first}.txt")
        if not out_dir:
            messagebox.showwarning(APP_TITLE, "Please choose an output folder.")
            return

        os.makedirs(out_dir, exist_ok=True)
        count = 0

        for row in reader:
            first = clean(row.get(first_col, "")) if first_col else ""
            last  = clean(row.get(last_col, "")) if last_col else ""
            display_name = compose_display_name(row, first_col, last_col, name_col)

            tokens = {"first": first, "last": last, "name": display_name}
            raw_filename = pattern.format(**tokens)
            base = sanitize_filename(os.path.splitext(raw_filename)[0])
            ext = os.path.splitext(raw_filename)[1] or ".txt"
            out_path = ensure_unique_path(os.path.join(out_dir, base + ext))

            responses = [row.get(col, "") for col in response_cols]
            content = build_mass_block(display_name, responses, sep, label_prefix="Res")

            with open(out_path, "w", encoding="utf-8") as fo:
                fo.write(content)

            count += 1

        messagebox.showinfo(APP_TITLE, f"Done! Created {count} files in:\n{out_dir}")

    def _do_individual_separate(self, reader, first_col, last_col, name_col, response_cols):
        base_out = self.out_dir.get().strip()
        pattern = (self.filename_pattern.get().strip() or "{last}_{first}.txt")
        include_label = self.include_label.get()
        if not base_out:
            messagebox.showwarning(APP_TITLE, "Please choose a base output folder.")
            return

        os.makedirs(base_out, exist_ok=True)

        # Create per-response folders
        resp_dirs = {}
        for idx, col in enumerate(response_cols, start=1):
            folder_name = folderize(col) if col.strip() else f"Response {idx}"
            full_dir = os.path.join(base_out, folder_name)
            os.makedirs(full_dir, exist_ok=True)
            resp_dirs[col] = full_dir

        counts = {col: 0 for col in response_cols}

        for row in reader:
            first = clean(row.get(first_col, "")) if first_col else ""
            last  = clean(row.get(last_col, "")) if last_col else ""
            display_name = compose_display_name(row, first_col, last_col, name_col)

            tokens = {"first": first, "last": last, "name": display_name}

            for idx, col in enumerate(response_cols, start=1):
                val = clean(row.get(col, ""))
                if not val:
                    continue  # skip empties

                content = f"{display_name}\n"
                if include_label:
                    content += f"Response {idx}: {val}\n"
                else:
                    content += f"{val}\n"

                raw_filename = pattern.format(**tokens)
                base = sanitize_filename(os.path.splitext(raw_filename)[0])
                ext = os.path.splitext(raw_filename)[1] or ".txt"
                out_path = os.path.join(resp_dirs[col], base + ext)

                final_path = ensure_unique_path(out_path)
                with open(final_path, "w", encoding="utf-8") as fo:
                    fo.write(content)

                counts[col] += 1

        summary = [f"Created files under: {base_out}"]
        for col in response_cols:
            summary.append(f"  • {col}: {counts[col]} files")
        messagebox.showinfo(APP_TITLE, "\n".join(summary))

def main():
    app = App()
    app.mainloop()

if __name__ == "__main__":
    main()
