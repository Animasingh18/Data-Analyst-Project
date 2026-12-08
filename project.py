import json
import os
import csv
import re
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, simpledialog, filedialog
from datetime import datetime
from uuid import uuid4

# Optional PDF export support
try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as pdfcanvas
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

# ---------- Configuration ----------
APP_TITLE = "AI Health Assistant — Pro Edition (Local)"
HISTORY_FILE = "health_history.json"
MAX_HISTORY_RECORDS = 999

# ---------- Utilities ----------
def ensure_history_file():
    if not os.path.exists(HISTORY_FILE):
        save_history([])

def load_history():
    ensure_history_file()
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_history(history):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print("Error saving history:", e)
        return False

def timestamp_now_iso():
    return datetime.utcnow().isoformat() + "Z"

def pretty_date(iso_ts):
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", ""))
        return dt.strftime("%b %d, %Y %I:%M %p")
    except Exception:
        return iso_ts

def sanitize_text(text):
    text = text.lower()
    # remove punctuation (retain & for 'and' if typed)
    text = re.sub(r"[^\w\s&]", " ", text)
    # collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text

# ---------- Red-flag detection ----------
RED_FLAGS = [
    "chest pain",
    "shortness of breath",
    "difficulty breathing",
    "severe bleeding",
    "loss of consciousness",
    "uncontrolled bleeding",
    "sudden weakness",
    "sudden numbness",
    "slurred speech",
    "sudden vision loss",
    "severe allergic reaction",
    "unsafe fall"
]

def check_red_flags(text):
    t = text.lower()
    for rf in RED_FLAGS:
        if rf in t:
            return rf
    return None

# ---------- Disease definitions (keywords + weights) ----------
# Each disease has a list of (keyword, weight) tuples. We compute weighted match score.
DISEASE_DEFS = [
    {
        "name": "Viral Upper Respiratory Infection",
        "keywords": [("fever", 1.0), ("sore throat", 1.2), ("cough", 1.0), ("congestion", 1.0), ("fatigue", 0.8)],
        "description": "Common viral infection affecting the upper respiratory tract."
    },
    {
        "name": "Strep Throat (possible)",
        "keywords": [("fever", 1.0), ("sore throat", 1.4), ("painful swallowing", 1.3), ("swollen tonsils", 1.2)],
        "description": "Bacterial infection of the throat; requires lab test (throat swab) for confirmation."
    },
    {
        "name": "Influenza (Flu)",
        "keywords": [("fever", 1.0), ("chills", 1.0), ("body ache", 1.2), ("fatigue", 0.9), ("cough", 0.9)],
        "description": "Seasonal influenza virus may cause fever, body aches, and cough."
    },
    {
        "name": "Acute Bronchitis",
        "keywords": [("cough", 1.2), ("phlegm", 1.3), ("sputum", 1.3), ("chest discomfort", 1.0)],
        "description": "Inflammation of the bronchial tubes often following a cold or infection."
    },
    {
        "name": "Tension Headache",
        "keywords": [("headache", 1.4), ("pressure", 0.9), ("tightness", 0.9), ("stress", 0.8)],
        "description": "Common headache frequently associated with stress, poor posture, or fatigue."
    },
    {
        "name": "Migraine",
        "keywords": [("migraine", 1.6), ("throbbing", 1.2), ("nausea", 0.9), ("light sensitivity", 1.1)],
        "description": "Neurological headache disorder often with nausea and sensitivity to light/sound."
    },
    {
        "name": "Gastroenteritis",
        "keywords": [("nausea", 1.2), ("vomiting", 1.4), ("diarrhea", 1.4), ("stomach pain", 1.0)],
        "description": "Inflammation of stomach and intestines usually due to infection or foodborne causes."
    },
    {
        "name": "Allergic Reaction",
        "keywords": [("rash", 1.2), ("itch", 1.1), ("hives", 1.4), ("swelling", 1.3)],
        "description": "Allergic skin reaction or systemic allergy if severe (monitor breathing and swelling)."
    }
]

# ---------- Analyzer with improved confidence ----------
def analyze_symptoms_pro(symptoms_text, severity):
    """
    Returns dictionary with:
      - diseases: list of {name, probability, matched_keywords, description}
      - treatments: list of {name, dosage, purpose}
    """
    cleaned = sanitize_text(symptoms_text)
    severity_factor = {"mild": 0.9, "moderate": 1.0, "severe": 1.12}.get(severity, 1.0)

    disease_results = []
    for d in DISEASE_DEFS:
        total_weight = sum(w for (_, w) in d["keywords"])
        matched_weight = 0.0
        matched_keywords = []
        # check multi-word keywords first for better matches
        for (kw, w) in d["keywords"]:
            # exact phrase match or individual word match
            if kw in cleaned:
                matched_weight += w
                matched_keywords.append(kw)
            else:
                # check all words in keyword individually as fallback
                words = kw.split()
                if all(word in cleaned for word in words):
                    matched_weight += w * 0.9
                    matched_keywords.append(kw)
        if matched_weight > 0:
            # Raw score is matched_weight / total_weight (0..1)
            raw_score = matched_weight / total_weight
            # Convert to percent and apply severity factor, clamp
            confidence = int(max(5, min(99, raw_score * 100 * severity_factor)))
            disease_results.append({
                "name": d["name"],
                "probability": f"{confidence}%",
                "matched_keywords": matched_keywords,
                "description": d["description"],
                "raw_score": round(raw_score, 3)
            })

    # sort by confidence descending
    disease_results.sort(key=lambda x: int(x["probability"].strip("%")), reverse=True)

    # fallback if none matched
    if not disease_results:
        disease_results.append({
            "name": "General Malaise / Undifferentiated Illness",
            "probability": "50%",
            "matched_keywords": [],
            "description": "Symptoms are nonspecific — monitor and seek care if worsening.",
            "raw_score": 0.0
        })

    # Suggest treatments heuristically
    treatments = []
    # Universal suggestions
    treatments.append({
        "name": "Rest and Hydration",
        "dosage": "Adequate sleep, fluids (8+ cups/day), avoid strenuous activity",
        "purpose": "Supports recovery and prevents dehydration."
    })
    if "fever" in cleaned or "temperature" in cleaned:
        treatments.append({
            "name": "Paracetamol (Acetaminophen)",
            "dosage": "500-1000 mg every 4-8 hours as needed (follow label or doctor)",
            "purpose": "Reduce fever and relieve pain."
        })
    if "cough" in cleaned:
        treatments.append({
            "name": "Cough suppressant or expectorant",
            "dosage": "Follow package instructions or consult pharmacist",
            "purpose": "Reduce cough or help clear mucus."
        })
    if any(w in cleaned for w in ("nausea", "vomit", "vomiting")):
        treatments.append({
            "name": "Oral rehydration / electrolytes",
            "dosage": "Small sips frequently; consider electrolyte solution",
            "purpose": "Restore fluids and electrolytes."
        })
    if any(w in cleaned for w in ("rash", "hives", "itch")):
        treatments.append({
            "name": "Antihistamine (oral)",
            "dosage": "Follow label or consult provider",
            "purpose": "Relieves allergic symptoms (itching, hives)."
        })

    return {"diseases": disease_results, "treatments": treatments, "cleaned": cleaned}

# ---------- CSV export ----------
def export_history_csv(filename, history):
    try:
        with open(filename, "w", newline="", encoding="utf-8") as csvfile:
            fieldnames = ["id", "timestamp", "pretty_date", "severity", "symptoms", "predicted_diseases", "suggested_treatments"]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            for r in history:
                writer.writerow({
                    "id": r.get("id", ""),
                    "timestamp": r.get("timestamp", ""),
                    "pretty_date": pretty_date(r.get("timestamp", "")),
                    "severity": r.get("severity_level", ""),
                    "symptoms": r.get("symptoms", ""),
                    "predicted_diseases": "; ".join([f"{d.get('name')} ({d.get('probability')})" for d in r.get("predicted_diseases", [])]),
                    "suggested_treatments": "; ".join([t.get("name","") for t in r.get("suggested_treatments", [])])
                })
        return True, None
    except Exception as e:
        return False, str(e)

# ---------- PDF export (optional) ----------
def export_record_pdf(filename, record):
    if not REPORTLAB_AVAILABLE:
        return False, "reportlab not installed"
    try:
        c = pdfcanvas.Canvas(filename, pagesize=letter)
        width, height = letter
        margin = 50
        y = height - margin
        line_height = 14

        c.setFont("Helvetica-Bold", 16)
        c.drawString(margin, y, "AI Health Assistant — Analysis Report")
        y -= 30

        c.setFont("Helvetica", 10)
        c.drawString(margin, y, f"Generated: {pretty_date(record.get('timestamp',''))}")
        y -= 20
        c.drawString(margin, y, f"Severity: {record.get('severity_level','').upper()}")
        y -= 20

        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin, y, "Symptoms:")
        y -= 16
        c.setFont("Helvetica", 10)
        for line in record.get("symptoms","").splitlines():
            for chunk in split_text_for_pdf(line, 80):
                c.drawString(margin, y, chunk)
                y -= line_height
                if y < margin + 50:
                    c.showPage(); y = height - margin

        y -= 6
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin, y, "Predicted Conditions:")
        y -= 16
        c.setFont("Helvetica", 10)
        for d in record.get("predicted_diseases",[]):
            text = f"- {d.get('name')} ({d.get('probability')})"
            c.drawString(margin, y, text); y -= line_height
            desc = d.get("description","")
            for chunk in split_text_for_pdf(desc, 100):
                c.drawString(margin + 12, y, chunk); y -= line_height
                if y < margin + 50:
                    c.showPage(); y = height - margin

        y -= 6
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin, y, "Suggested Treatments:")
        y -= 16
        c.setFont("Helvetica", 10)
        for t in record.get("suggested_treatments", []):
            c.drawString(margin, y, f"- {t.get('name')}: {t.get('dosage')}")
            y -= line_height
            for chunk in split_text_for_pdf(t.get('purpose',''), 100):
                c.drawString(margin + 12, y, chunk); y -= line_height
                if y < margin + 50:
                    c.showPage(); y = height - margin

        c.save()
        return True, None
    except Exception as e:
        return False, str(e)

def split_text_for_pdf(text, max_chars=80):
    # naive split by spaces to fit into PDF lines
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

# ---------- Tkinter GUI ----------
class AIHealthProApp(tk.Tk):
    def _init_(self):
        super()._init_()
        self.title(APP_TITLE)
        self.geometry("980x720")
        self.minsize(900, 640)
        self.history = load_history()
        self.last_record = None
        self.theme = "light"  # or "dark"
        self._build_ui()
        self.apply_theme(self.theme)

    def _build_ui(self):
        # Top bar
        top = ttk.Frame(self, padding=(12, 10))
        top.pack(fill="x")

        title = ttk.Label(top, text="AI Health Assistant — Pro Edition", font=("Segoe UI", 16, "bold"))
        title.pack(side="left", padx=(6,12))

        theme_btn = ttk.Button(top, text="Toggle Theme", command=self.toggle_theme)
        theme_btn.pack(side="right", padx=6)
        export_csv_btn = ttk.Button(top, text="Export History CSV", command=self.on_export_csv)
        export_csv_btn.pack(side="right", padx=6)
        export_pdf_btn = ttk.Button(top, text="Export Last as PDF", command=self.on_export_pdf)
        export_pdf_btn.pack(side="right", padx=6)
        if not REPORTLAB_AVAILABLE:
            export_pdf_btn.configure(text="Export Last as PDF (install reportlab)")

        # Main content frames
        main = ttk.Frame(self, padding=12)
        main.pack(fill="both", expand=True)

        left = ttk.Frame(main)
        left.pack(side="left", fill="both", expand=True, padx=(0,8))

        right = ttk.Frame(main)
        right.pack(side="right", fill="both", expand=True, padx=(8,0))

        # Left: Input area
        ttk.Label(left, text="Describe your symptoms (be as specific as possible):", font=("Segoe UI", 11)).pack(anchor="w")
        self.symptom_text = scrolledtext.ScrolledText(left, wrap=tk.WORD, height=12)
        self.symptom_text.pack(fill="both", expand=False, pady=8)

        sev_frame = ttk.Frame(left)
        sev_frame.pack(fill="x", pady=6)
        ttk.Label(sev_frame, text="Severity:").pack(side="left")
        self.severity_var = tk.StringVar(value="moderate")
        for val, text in [("mild", "Mild 😊"), ("moderate", "Moderate 😐"), ("severe", "Severe 😰")]:
            ttk.Radiobutton(sev_frame, text=text, variable=self.severity_var, value=val).pack(side="left", padx=8)

        btn_frame = ttk.Frame(left)
        btn_frame.pack(fill="x", pady=10)
        analyze_btn = ttk.Button(btn_frame, text="🔍 Analyze", command=self.on_analyze)
        analyze_btn.pack(side="left", padx=4)
        save_btn = ttk.Button(btn_frame, text="💾 Save to History", command=self.on_save)
        save_btn.pack(side="left", padx=4)
        view_hist_btn = ttk.Button(btn_frame, text="📋 View History", command=self.on_view_history)
        view_hist_btn.pack(side="left", padx=4)
        clear_btn = ttk.Button(btn_frame, text="🧹 Clear", command=self.on_clear)
        clear_btn.pack(side="left", padx=4)

        # Right: Results area
        ttk.Label(right, text="Analysis Results:", font=("Segoe UI", 11)).pack(anchor="w")
        self.results_frame = ttk.Frame(right)
        self.results_frame.pack(fill="both", expand=True, pady=6)

        self._render_no_results()

        # Bottom disclaimer
        disclaimer = ttk.Label(self, text="Disclaimer: Informational only — NOT a substitute for professional medical advice.", foreground="#a64d00")
        disclaimer.pack(side="bottom", fill="x", pady=6)

    def apply_theme(self, theme):
        style = ttk.Style(self)
        if theme == "dark":
            bg = "#2b2b2b"
            fg = "#eaeaea"
            widget_bg = "#363636"
            field_bg = "#2f2f2f"
            style.configure(".", background=bg, foreground=fg)
            style.configure("TLabel", background=bg, foreground=fg)
            style.configure("TFrame", background=bg)
            style.configure("TButton", background=widget_bg)
            style.configure("TRadiobutton", background=bg)
            self.configure(background=bg)
            # ScrolledText styling (direct)
            self.symptom_text.configure(background=field_bg, foreground=fg, insertbackground=fg)
            for child in self.results_frame.winfo_children():
                try:
                    child.configure(background=bg)
                except Exception:
                    pass
        else:
            # light
            bg = "#f7f9fc"
            fg = "#1f2937"
            widget_bg = "#efefef"
            field_bg = "#ffffff"
            style.configure(".", background=bg, foreground=fg)
            style.configure("TLabel", background=bg, foreground=fg)
            style.configure("TFrame", background=bg)
            style.configure("TButton", background=widget_bg)
            style.configure("TRadiobutton", background=bg)
            self.configure(background=bg)
            self.symptom_text.configure(background=field_bg, foreground="#111111", insertbackground="#111111")
            for child in self.results_frame.winfo_children():
                try:
                    child.configure(background=bg)
                except Exception:
                    pass

    def toggle_theme(self):
        self.theme = "dark" if self.theme == "light" else "light"
        self.apply_theme(self.theme)

    def _render_no_results(self):
        for w in self.results_frame.winfo_children():
            w.destroy()
        ttk.Label(self.results_frame, text="No analysis yet. Enter symptoms and click Analyze.", foreground="gray").pack(pady=12)

    def on_clear(self):
        self.symptom_text.delete("1.0", "end")
        self._render_no_results()
        self.last_record = None

    def on_analyze(self):
        symptoms = self.symptom_text.get("1.0", "end").strip()
        if not symptoms:
            messagebox.showwarning("Input required", "Please enter your symptoms before analyzing.")
            return
        # Check red flags first
        rf = check_red_flags(symptoms)
        if rf:
            # urgent prompt
            resp = messagebox.askyesno("Red-flag detected",
                f"The text contains a potentially serious symptom: \"{rf}\".\n\n"
                "This may indicate an emergency. Would you like to see urgent-care guidance now?")
            if resp:
                messagebox.showinfo("Urgent guidance",
                    "If you are experiencing a life-threatening emergency, call your local emergency number immediately.\n\n"
                    "For chest pain, difficulty breathing, sudden weakness or loss of consciousness — seek emergency care right away.")
        severity = self.severity_var.get()
        analysis = analyze_symptoms_pro(symptoms, severity)
        # build record
        record = {
            "id": str(uuid4()),
            "timestamp": timestamp_now_iso(),
            "symptoms": symptoms,
            "severity_level": severity,
            "predicted_diseases": analysis["diseases"],
            "suggested_treatments": analysis["treatments"]
        }
        self.last_record = record
        self._display_results(record)

    def _display_results(self, record):
        for w in self.results_frame.winfo_children():
            w.destroy()

        top = ttk.Frame(self.results_frame)
        top.pack(fill="x", pady=(4,8))
        ttk.Label(top, text=f"Recorded: {pretty_date(record.get('timestamp',''))}", font=("Segoe UI", 9, "italic")).pack(anchor="w")
        ttk.Label(top, text=f"Severity: {record.get('severity_level','').upper()}", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(2,6))
        ttk.Label(top, text="Symptoms:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        symptom_box = ttk.Label(top, text=record.get("symptoms",""), wraplength=380)
        symptom_box.pack(anchor="w", pady=(2,8))

        # conditions
        cond_frame = ttk.LabelFrame(self.results_frame, text="Predicted Conditions")
        cond_frame.pack(fill="both", expand=True, pady=6, padx=2)
        for d in record.get("predicted_diseases", []):
            item = ttk.Frame(cond_frame, padding=6)
            item.pack(fill="x", pady=4)
            name = f"{d.get('name')} — {d.get('probability')}"
            ttk.Label(item, text=name, font=("Segoe UI", 9, "bold")).pack(anchor="w")
            ttk.Label(item, text=f"Matched: {', '.join(d.get('matched_keywords') or [])}", font=("Segoe UI", 8)).pack(anchor="w")
            ttk.Label(item, text=d.get("description",""), wraplength=420).pack(anchor="w")

        # treatments
        treat_frame = ttk.LabelFrame(self.results_frame, text="Suggested Treatments")
        treat_frame.pack(fill="both", expand=True, pady=6, padx=2)
        for t in record.get("suggested_treatments", []):
            item = ttk.Frame(treat_frame, padding=6)
            item.pack(fill="x", pady=4)
            ttk.Label(item, text=t.get("name",""), font=("Segoe UI", 9, "bold")).pack(anchor="w")
            ttk.Label(item, text=f"Dosage: {t.get('dosage','')}", font=("Segoe UI", 8)).pack(anchor="w")
            ttk.Label(item, text=f"Purpose: {t.get('purpose','')}", wraplength=420).pack(anchor="w")

    def on_save(self):
        if not self.last_record:
            messagebox.showinfo("Nothing to save", "Analyze symptoms first, then save the results.")
            return
        history = load_history()
        if len(history) >= MAX_HISTORY_RECORDS:
            messagebox.showwarning("Limit reached", f"Maximum number of records ({MAX_HISTORY_RECORDS}) reached. Delete old records first.")
            return
        entry = dict(self.last_record)
        entry["__backendId"] = str(uuid4())
        history.append(entry)
        if save_history(history):
            messagebox.showinfo("Saved", "Health record saved to history.")
            self.history = history
        else:
            messagebox.showerror("Save failed", "Unable to save record. Check file permissions.")

    def on_view_history(self):
        history = load_history()
        if not history:
            messagebox.showinfo("History empty", "No saved records yet.")
            return
        HistoryWindow(self, history)

    def on_export_csv(self):
        history = load_history()
        if not history:
            messagebox.showinfo("No history", "No history to export.")
            return
        fpath = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files","*.csv")], initialfile="health_history_export.csv")
        if not fpath:
            return
        ok, err = export_history_csv(fpath, history)
        if ok:
            messagebox.showinfo("Exported", f"History exported to:\n{fpath}")
        else:
            messagebox.showerror("Export failed", f"Could not export history:\n{err}")

    def on_export_pdf(self):
        if not self.last_record:
            messagebox.showinfo("No record", "No analyzed record to export. Analyze then save/export.")
            return
        if not REPORTLAB_AVAILABLE:
            resp = messagebox.askyesno("reportlab missing", "PDF export requires the 'reportlab' package. Install via 'pip install reportlab'?\n\nWould you like instructions?")
            if resp:
                messagebox.showinfo("Install reportlab", "Open a command prompt and run:\n\npip install reportlab")
            return
        fpath = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files","*.pdf")], initialfile="analysis_report.pdf")
        if not fpath:
            return
        ok, err = export_record_pdf(fpath, self.last_record)
        if ok:
            messagebox.showinfo("Exported", f"PDF saved to:\n{fpath}")
        else:
            messagebox.showerror("Export failed", f"Could not create PDF:\n{err}")

# ---------- History viewer ----------
class HistoryWindow(tk.Toplevel):
    def _init_(self, parent, history):
        super()._init_(parent)
        self.title("Health History")
        self.geometry("860x620")
        self.history = sorted(history, key=lambda r: r.get("timestamp",""), reverse=True)
        self._build_ui()

    def _build_ui(self):
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)

        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text=f"Saved Records ({len(self.history)})", font=("Segoe UI", 12, "bold")).pack(side="left")
        del_btn = ttk.Button(top, text="Delete Selected", command=self.delete_selected)
        del_btn.pack(side="right", padx=6)
        export_sel_btn = ttk.Button(top, text="Export Selected to CSV", command=self.export_selected_csv)
        export_sel_btn.pack(side="right", padx=6)

        listbox = tk.Listbox(frame, height=8)
        listbox.pack(fill="x", pady=(8,6))
        self.listbox = listbox
        for r in self.history:
            display = f"{pretty_date(r.get('timestamp',''))} | {r.get('severity_level','').upper()} | {r.get('symptoms','')[:90].replace('\\n',' ')}"
            self.listbox.insert(tk.END, display)

        # details area
        self.detail = scrolledtext.ScrolledText(frame, wrap=tk.WORD, height=18, state="disabled")
        self.detail.pack(fill="both", expand=True, pady=8)

        view_btn = ttk.Button(frame, text="View Selected", command=self.view_selected)
        view_btn.pack(side="left", padx=6)
        close_btn = ttk.Button(frame, text="Close", command=self.destroy)
        close_btn.pack(side="right", padx=6)

    def view_selected(self):
        idxs = self.listbox.curselection()
        if not idxs:
            messagebox.showinfo("Select one", "Please select a record to view.")
            return
        r = self.history[idxs[0]]
        lines = []
        lines.append(f"Date: {pretty_date(r.get('timestamp',''))}")
        lines.append(f"Severity: {r.get('severity_level','')}")
        lines.append("")
        lines.append("Symptoms:")
        lines.append(r.get("symptoms",""))
        lines.append("")
        lines.append("Predicted Conditions:")
        for d in r.get("predicted_diseases", []):
            lines.append(f" - {d.get('name')} ({d.get('probability')})")
            lines.append(f"   Matched: {', '.join(d.get('matched_keywords') or [])}")
            lines.append(f"   {d.get('description','')}")
        lines.append("")
        lines.append("Suggested Treatments:")
        for t in r.get("suggested_treatments", []):
            lines.append(f" - {t.get('name')}")
            lines.append(f"   Dosage: {t.get('dosage','')}")
            lines.append(f"   Purpose: {t.get('purpose','')}")
        text = "\n".join(lines)
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def delete_selected(self):
        idxs = self.listbox.curselection()
        if not idxs:
            messagebox.showinfo("Select one", "Please select a record to delete.")
            return
        if not messagebox.askyesno("Confirm delete", "Delete the selected health record? This cannot be undone."):
            return
        selected = self.history[idxs[0]]
        disk = load_history()
        new_disk = []
        removed = False
        for e in disk:
            if e.get("_backendId") and selected.get("backendId") and e.get("backendId") == selected.get("_backendId"):
                removed = True
                continue
            if e.get("timestamp") == selected.get("timestamp") and not removed:
                # as fallback remove by timestamp once
                removed = True
                continue
            new_disk.append(e)
        if removed and save_history(new_disk):
            messagebox.showinfo("Deleted", "Record deleted from history.")
            self.destroy()
        else:
            messagebox.showerror("Delete failed", "Could not delete the record from disk.")

    def export_selected_csv(self):
        idxs = self.listbox.curselection()
        if not idxs:
            messagebox.showinfo("Select one", "Please select a record to export.")
            return
        selected = self.history[idxs[0]]
        fpath = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files","*.csv")], initialfile="selected_record.csv")
        if not fpath:
            return
        ok, err = export_history_csv(fpath, [selected])
        if ok:
            messagebox.showinfo("Exported", f"Record exported to:\n{fpath}")
        else:
            messagebox.showerror("Export failed", f"Could not export:\n{err}")

# ---------- Main ----------
def main():
    ensure_history_file()
    app = AIHealthProApp()
    app.mainloop()

if _name_ == "_main_":
    main()