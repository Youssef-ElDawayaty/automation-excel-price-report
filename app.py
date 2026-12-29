import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from pdf_generator import image_output_directory
from report_generation import generate_report_from_word


class PricePdfApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Price Report PDF Maker")
        self.root.geometry("620x280")
        self.root.resizable(False, False)

        self.word_path = tk.StringVar()

        frame = ttk.Frame(root, padding=24)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Create your dated 6-page report", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text="Choose a Word document from any folder. The original file stays unchanged.",
        ).pack(anchor="w", pady=(5, 0))

        file_row = ttk.Frame(frame)
        file_row.pack(fill="x", pady=(10, 18))
        ttk.Entry(file_row, textvariable=self.word_path, width=58).pack(side="left")
        ttk.Button(file_row, text="Choose Word File", command=self.import_word).pack(side="left", padx=(8, 0))

        self.status = tk.StringVar(value="No file selected.")
        ttk.Label(frame, textvariable=self.status, foreground="#555555").pack(anchor="w", pady=(0, 14))

        self.generate_button = ttk.Button(
            frame,
            text="Generate 6-Page PDF + JPG Images",
            command=self.generate_pdf,
            state="disabled",
        )
        self.generate_button.pack(anchor="w")

    def import_word(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Word document",
            filetypes=[("Word documents", "*.docx")],
        )
        if not path:
            return

        selected = Path(path)
        if not selected.is_file():
            messagebox.showerror("Invalid file", "The selected file could not be found.")
            return

        self.word_path.set(str(selected))
        self.status.set("Word file imported. Ready to generate.")
        self.generate_button.configure(state="normal")

    def generate_pdf(self) -> None:
        source = Path(self.word_path.get())
        if not source.is_file():
            messagebox.showerror("Missing file", "Please import a valid Word document.")
            return

        destination = filedialog.asksaveasfilename(
            title="Save combined PDF",
            defaultextension=".pdf",
            initialfile="Price_Report.pdf",
            filetypes=[("PDF files", "*.pdf")],
        )
        if not destination:
            return

        self.generate_button.configure(state="disabled")
        self.status.set("Generating PDF...")
        threading.Thread(
            target=self._generate_in_background,
            args=(source, Path(destination)),
            daemon=True,
        ).start()

    def _generate_in_background(self, source: Path, destination: Path) -> None:
        try:
            generate_report_from_word(source, destination)
        except Exception as error:
            self.root.after(
                0,
                lambda: self._show_error(str(error)),
            )
            return

        self.root.after(
            0,
            lambda: self._show_success(destination),
        )

    def _show_error(self, message: str) -> None:
        self.status.set("PDF generation failed.")
        self.generate_button.configure(state="normal")
        messagebox.showerror("Could not generate PDF", message)

    def _show_success(self, destination: Path) -> None:
        images = image_output_directory(destination)
        self.status.set(f"Saved PDF and 6 page images: {destination.parent}")
        self.generate_button.configure(state="normal")
        if messagebox.askyesno(
            "Report exported",
            f"Created the 6-page PDF and six JPG files in:\n{images}\n\nOpen the PDF now?",
        ):
            os.startfile(destination)


def main() -> None:
    root = tk.Tk()
    app = PricePdfApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
