"""Validate a key against Google before replacing the local setting."""
import os
import re
from pathlib import Path
from tkinter import Tk, messagebox, simpledialog

from dotenv import set_key

from scripts.check_keys import PROVIDERS, check


def main():
    window = Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    try:
        key = simpledialog.askstring(
            "AI Image Suite",
            "Paste the new Gemini API key. Google will verify it before saving.",
            show="*",
            parent=window,
        )
        if not key:
            return
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{20,256}", key):
            messagebox.showerror("Invalid key", "Check the pasted key.", parent=window)
            return
        os.environ["GEMINI_API_KEY"] = key
        status = check("Gemini", *PROVIDERS["Gemini"], True)
        if status != "accepted":
            messagebox.showerror("Key not saved", status, parent=window)
            return
        set_key(Path(__file__).resolve().parents[1] / ".env", "GEMINI_API_KEY", key)
        print("Gemini accepted and saved.", flush=True)
        messagebox.showinfo("AI Image Suite", "Key saved. Restart Flask to reload it.", parent=window)
    finally:
        window.destroy()


if __name__ == "__main__":
    main()
