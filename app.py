import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import pyodbc
import threading


# ── Colour palette ────────────────────────────────────────────────────────────
BG        = "#F8F8F6"
CARD      = "#FFFFFF"
PRIMARY   = "#1A1A1A"
SECONDARY = "#686A6B"
ACCENT    = "#185FA5"
SUCCESS   = "#0F6E56"
DANGER    = "#A32D2D"
WARN      = "#8B5E00"
MONO_FONT = ("Courier New", 10)
SANS_FONT = ("Segoe UI", 10)


# ── Database connection ───────────────────────────────────────────────────────
class DB:
    conn   = None
    cursor = None

    @classmethod
    def connect(cls, server, database):
        try:
            conn_str = (
                f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                f"SERVER={server};"
                f"DATABASE={database};"
                f"Trusted_Connection=yes;"
                f"TrustServerCertificate=yes;"
            )
            cls.conn   = pyodbc.connect(conn_str, timeout=8)
            cls.cursor = cls.conn.cursor()
            return True, "Connected successfully."
        except Exception as e:
            return False, str(e)

    @classmethod
    def execute(cls, sql, params=None):
        if cls.cursor is None:
            raise RuntimeError("Not connected to any database.")
        if params:
            cls.cursor.execute(sql, params)
        else:
            cls.cursor.execute(sql)
        try:
            rows    = cls.cursor.fetchall()
            columns = [d[0] for d in cls.cursor.description]
            return columns, rows
        except Exception:
            cls.conn.commit()
            return [], []

    @classmethod
    def get_tables(cls):
        """Return list of user table names."""
        if cls.cursor is None:
            return []
        cls.cursor.execute(
            "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
            "WHERE TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME;"
        )
        return [r[0] for r in cls.cursor.fetchall()]

    @classmethod
    def get_columns(cls, table):
        """Return list of (col_name, data_type, is_nullable, is_identity) for a table."""
        if cls.cursor is None:
            return []
        cls.cursor.execute("""
            SELECT
                c.COLUMN_NAME,
                c.DATA_TYPE,
                c.IS_NULLABLE,
                COLUMNPROPERTY(OBJECT_ID(c.TABLE_SCHEMA+'.'+c.TABLE_NAME),
                               c.COLUMN_NAME, 'IsIdentity') AS is_identity
            FROM INFORMATION_SCHEMA.COLUMNS c
            WHERE c.TABLE_NAME = ?
            ORDER BY c.ORDINAL_POSITION;
        """, (table,))
        return cls.cursor.fetchall()

    @classmethod
    def insert_row(cls, table, col_names, values):
        """Build and execute a parameterised INSERT, return rows-affected."""
        if cls.cursor is None:
            raise RuntimeError("Not connected to any database.")
        cols_str = ", ".join(f"[{c}]" for c in col_names)
        placeholders = ", ".join("?" for _ in values)
        sql = f"INSERT INTO [{table}] ({cols_str}) VALUES ({placeholders});"
        cls.cursor.execute(sql, values)
        cls.conn.commit()
        return cls.cursor.rowcount

    @classmethod
    def close(cls):
        if cls.conn:
            cls.conn.close()
            cls.conn   = None
            cls.cursor = None


# ── Preset queries ────────────────────────────────────────────────────────────
QUERIES = {
    "List all tables": """
SELECT TABLE_NAME
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_TYPE = 'BASE TABLE'
ORDER BY TABLE_NAME;
""",
    "All fraud labels": "SELECT * FROM labels ORDER BY class_id;",

    "All time steps": "SELECT * FROM time_steps ORDER BY step_id;",

    "Transaction count": "SELECT COUNT(*) AS total_transactions FROM tx_local_features;",

    "Fraud class distribution": """
SELECT l.class_name,
       COUNT(t.tx_id) AS count
FROM tx_local_features t
LEFT JOIN labels l ON t.class_id = l.class_id
GROUP BY l.class_name
ORDER BY count DESC;
""",
    "Transactions per time step": """
SELECT ts.step_id,
       ts.period_type,
       COUNT(t.tx_id) AS tx_count
FROM tx_local_features t
JOIN time_steps ts ON t.step_id = ts.step_id
GROUP BY ts.step_id, ts.period_type
ORDER BY ts.step_id;
""",
    "Top 20 transactions (with label)": """
SELECT TOP 20
    t.tx_id,
    ts.time_period_label,
    l.class_name   AS fraud_label,
    t.feature_1    AS tx_fee_btc,
    t.feature_2    AS total_output_btc
FROM tx_local_features t
JOIN time_steps ts ON t.step_id  = ts.step_id
LEFT JOIN labels l  ON t.class_id = l.class_id
ORDER BY t.tx_id;
""",
    "Top 20 edges": """
SELECT TOP 20
    edge_id,
    sender_tx_id,
    receiver_tx_id,
    btc_transferred
FROM edges
ORDER BY edge_id;
""",
    "Illegal transactions (top 50)": """
SELECT TOP 50
    t.tx_id,
    ts.time_period_label,
    t.feature_1 AS tx_fee_btc,
    t.feature_2 AS total_output_btc
FROM tx_local_features t
JOIN time_steps ts ON t.step_id  = ts.step_id
JOIN labels     l  ON t.class_id = l.class_id
WHERE l.class_name = 'Illegal'
ORDER BY t.tx_id;
""",
    "Verify 1NF (no duplicate tx_id)": """
SELECT tx_id, COUNT(*) AS cnt
FROM tx_local_features
GROUP BY tx_id
HAVING COUNT(*) > 1;
""",
    "Verify 3NF (no transitive cols)": """
SELECT COLUMN_NAME
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = 'tx_local_features'
  AND COLUMN_NAME IN ('class_name','period_type','time_period_label');
""",
    "Edge count": "SELECT COUNT(*) AS total_edges FROM edges;",

    "Aggregate features sample (top 10)": """
SELECT TOP 10
    tx_id,
    back_feature_1,
    back_feature_2,
    fwd_feature_1,
    fwd_feature_2
FROM tx_aggregate_features
ORDER BY tx_id;
""",
}


# ── Main application ──────────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bitcoin Fraud Detection DB")
        self.geometry("1150x780")
        self.configure(bg=BG)
        self.resizable(True, True)
        self._entry_widgets = []   # list of (col_name, tk.StringVar, is_nullable)
        self._entry_table   = None
        self._build_ui()

    # ─────────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Top bar
        bar = tk.Frame(self, bg=PRIMARY, height=50)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="  Bitcoin Fraud Detection DB",
                 bg=PRIMARY, fg="white",
                 font=("Segoe UI", 13, "bold")).pack(side="left", pady=14)
        self._status_lbl = tk.Label(bar, text="● Not connected",
                                    bg=PRIMARY, fg="#888780",
                                    font=("Segoe UI", 10))
        self._status_lbl.pack(side="right", padx=16)

        pane = tk.PanedWindow(self, orient="horizontal",
                              bg=BG, sashwidth=6, sashrelief="flat")
        pane.pack(fill="both", expand=True)
        pane.add(self._build_left(pane),  minsize=270, width=310)
        pane.add(self._build_right(pane), minsize=550)

    # ── Left panel ────────────────────────────────────────────────────────────
    def _build_left(self, parent):
        frame = tk.Frame(parent, bg=BG)

        card = tk.LabelFrame(frame, text=" SQL Server Connection",
                             bg=CARD, fg=PRIMARY,
                             font=("Segoe UI", 10, "bold"),
                             bd=1, relief="solid")
        card.pack(fill="x", padx=12, pady=(12, 6))

        banner = tk.Frame(card, bg="#E1F5EE", pady=6)
        banner.pack(fill="x", padx=10, pady=(8, 6))
        tk.Label(banner,
                 text="  Windows Authentication  —  no password needed",
                 bg="#E1F5EE", fg="#085041",
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=4)

        r1 = tk.Frame(card, bg=CARD)
        r1.pack(fill="x", padx=10, pady=(4, 2))
        tk.Label(r1, text="Server", bg=CARD, fg=SECONDARY,
                 font=SANS_FONT, width=10, anchor="w").pack(side="left")
        self._sv_server = tk.StringVar(value=r"Ayesha1510\SQLEXPRESS")
        tk.Entry(r1, textvariable=self._sv_server, font=SANS_FONT).pack(
            side="left", fill="x", expand=True)

        r2 = tk.Frame(card, bg=CARD)
        r2.pack(fill="x", padx=10, pady=(2, 6))
        tk.Label(r2, text="Database", bg=CARD, fg=SECONDARY,
                 font=SANS_FONT, width=10, anchor="w").pack(side="left")
        self._sv_db = tk.StringVar(value="BitcoinFraudDB")
        tk.Entry(r2, textvariable=self._sv_db, font=SANS_FONT).pack(
            side="left", fill="x", expand=True)

        tk.Label(card,
                 text="  Tip: use exact name from SSMS e.g. BitcoinFraudDB",
                 bg=CARD, fg=SECONDARY,
                 font=("Segoe UI", 8),
                 anchor="w").pack(fill="x", padx=10, pady=(0, 4))

        btn_row = tk.Frame(card, bg=CARD)
        btn_row.pack(fill="x", padx=10, pady=(2, 10))
        self._btn_connect = tk.Button(btn_row, text="Connect",
                                      command=self._connect,
                                      bg=ACCENT, fg="white",
                                      font=("Segoe UI", 10, "bold"),
                                      relief="flat", cursor="hand2",
                                      padx=18, pady=7)
        self._btn_connect.pack(side="left")
        self._btn_disconnect = tk.Button(btn_row, text="Disconnect",
                                         command=self._disconnect,
                                         bg=BG, fg=SECONDARY,
                                         font=SANS_FONT,
                                         relief="flat", cursor="hand2",
                                         padx=10, pady=7, state="disabled")
        self._btn_disconnect.pack(side="left", padx=(8, 0))

        # Preset queries list
        qcard = tk.LabelFrame(frame, text=" Preset queries",
                              bg=CARD, fg=PRIMARY,
                              font=("Segoe UI", 10, "bold"),
                              bd=1, relief="solid")
        qcard.pack(fill="both", expand=True, padx=12, pady=6)

        sb = tk.Scrollbar(qcard)
        sb.pack(side="right", fill="y")
        self._query_list = tk.Listbox(qcard, yscrollcommand=sb.set,
                                      bg=CARD, fg=PRIMARY,
                                      font=SANS_FONT,
                                      selectbackground=ACCENT,
                                      selectforeground="white",
                                      relief="flat", bd=0,
                                      activestyle="none",
                                      cursor="hand2")
        self._query_list.pack(fill="both", expand=True, padx=4, pady=4)
        sb.config(command=self._query_list.yview)
        for q in QUERIES:
            self._query_list.insert("end", q)
        self._query_list.bind("<<ListboxSelect>>", self._on_query_select)

        return frame

    # ── Right panel (tabbed) ──────────────────────────────────────────────────
    def _build_right(self, parent):
        frame = tk.Frame(parent, bg=BG)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook",            background=BG, borderwidth=0)
        style.configure("TNotebook.Tab",        background="#E5E3DC",
                        foreground=PRIMARY,     font=("Segoe UI", 10, "bold"),
                        padding=[14, 6])
        style.map("TNotebook.Tab",
                  background=[("selected", ACCENT)],
                  foreground=[("selected", "white")])
        style.configure("Custom.Treeview",
                        background=CARD, fieldbackground=CARD,
                        foreground=PRIMARY, rowheight=24, font=SANS_FONT)
        style.configure("Custom.Treeview.Heading",
                        background="#F1EFE8", foreground=PRIMARY,
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("Custom.Treeview",
                  background=[("selected", ACCENT)],
                  foreground=[("selected", "white")])

        self._notebook = ttk.Notebook(frame)
        self._notebook.pack(fill="both", expand=True, padx=12, pady=(12, 0))

        # ── Tab 1: Query / Results ────────────────────────────────────────────
        tab_query = tk.Frame(self._notebook, bg=BG)
        self._notebook.add(tab_query, text="  Query  ")
        self._build_query_tab(tab_query)

        # ── Tab 2: Insert Data ────────────────────────────────────────────────
        tab_insert = tk.Frame(self._notebook, bg=BG)
        self._notebook.add(tab_insert, text="  Insert Data  ")
        self._build_insert_tab(tab_insert)

        # shared message bar
        self._msg_bar = tk.Label(frame, text="", bg=BG,
                                 fg=SECONDARY, font=SANS_FONT,
                                 anchor="w", padx=14)
        self._msg_bar.pack(fill="x", pady=(4, 6))

        return frame

    # ── Query tab ─────────────────────────────────────────────────────────────
    def _build_query_tab(self, parent):
        editor_frame = tk.LabelFrame(parent, text=" SQL editor",
                                     bg=CARD, fg=PRIMARY,
                                     font=("Segoe UI", 10, "bold"),
                                     bd=1, relief="solid")
        editor_frame.pack(fill="x", padx=0, pady=(6, 0))

        self._sql_editor = scrolledtext.ScrolledText(
            editor_frame, height=7, font=MONO_FONT,
            bg="#F1EFE8", fg=PRIMARY, insertbackground=PRIMARY,
            relief="flat", bd=0, wrap="word")
        self._sql_editor.pack(fill="x", padx=6, pady=6)
        self._sql_editor.insert("end",
            "-- Write any SQL query here and click Run\n"
            "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES\n"
            "WHERE TABLE_TYPE = 'BASE TABLE';")

        btn_row = tk.Frame(editor_frame, bg=CARD)
        btn_row.pack(fill="x", padx=6, pady=(0, 8))
        self._btn_run = tk.Button(btn_row, text="▶  Run query",
                                  command=self._run_query,
                                  bg=SUCCESS, fg="white",
                                  font=("Segoe UI", 10, "bold"),
                                  relief="flat", cursor="hand2",
                                  padx=14, pady=5, state="disabled")
        self._btn_run.pack(side="left")
        tk.Button(btn_row, text="Clear",
                  command=self._clear_editor,
                  bg=BG, fg=SECONDARY, font=SANS_FONT,
                  relief="flat", cursor="hand2",
                  padx=10, pady=5).pack(side="left", padx=(6, 0))
        self._rows_lbl = tk.Label(btn_row, text="",
                                  bg=CARD, fg=SECONDARY, font=SANS_FONT)
        self._rows_lbl.pack(side="right", padx=8)

        result_frame = tk.LabelFrame(parent, text=" Results",
                                     bg=CARD, fg=PRIMARY,
                                     font=("Segoe UI", 10, "bold"),
                                     bd=1, relief="solid")
        result_frame.pack(fill="both", expand=True, pady=6)

        tree_frame = tk.Frame(result_frame, bg=CARD)
        tree_frame.pack(fill="both", expand=True, padx=4, pady=4)

        xsb = ttk.Scrollbar(tree_frame, orient="horizontal")
        ysb = ttk.Scrollbar(tree_frame, orient="vertical")
        self._tree = ttk.Treeview(tree_frame, style="Custom.Treeview",
                                   yscrollcommand=ysb.set,
                                   xscrollcommand=xsb.set,
                                   show="headings")
        xsb.config(command=self._tree.xview)
        ysb.config(command=self._tree.yview)
        xsb.pack(side="bottom", fill="x")
        ysb.pack(side="right",  fill="y")
        self._tree.pack(fill="both", expand=True)

    # ── Insert Data tab ───────────────────────────────────────────────────────
    def _build_insert_tab(self, parent):
        # ── Table selector row ────────────────────────────────────────────────
        sel_frame = tk.LabelFrame(parent, text=" Step 1 — Choose a table",
                                  bg=CARD, fg=PRIMARY,
                                  font=("Segoe UI", 10, "bold"),
                                  bd=1, relief="solid")
        sel_frame.pack(fill="x", padx=0, pady=(6, 0))

        inner = tk.Frame(sel_frame, bg=CARD)
        inner.pack(fill="x", padx=10, pady=8)

        tk.Label(inner, text="Table:", bg=CARD, fg=SECONDARY,
                 font=SANS_FONT).pack(side="left")
        self._sv_table = tk.StringVar()
        self._combo_table = ttk.Combobox(inner, textvariable=self._sv_table,
                                         state="readonly", width=30,
                                         font=SANS_FONT)
        self._combo_table.pack(side="left", padx=(8, 0))
        self._combo_table.bind("<<ComboboxSelected>>", self._on_table_selected)

        self._btn_refresh_tables = tk.Button(
            inner, text="⟳ Refresh tables",
            command=self._refresh_tables,
            bg=BG, fg=ACCENT, font=SANS_FONT,
            relief="flat", cursor="hand2", padx=10, pady=4,
            state="disabled")
        self._btn_refresh_tables.pack(side="left", padx=(10, 0))

        # ── Dynamic form ──────────────────────────────────────────────────────
        form_outer = tk.LabelFrame(parent, text=" Step 2 — Fill in values",
                                   bg=CARD, fg=PRIMARY,
                                   font=("Segoe UI", 10, "bold"),
                                   bd=1, relief="solid")
        form_outer.pack(fill="both", expand=True, pady=6)

        # Scrollable canvas for the form fields
        canvas = tk.Canvas(form_outer, bg=CARD, bd=0, highlightthickness=0)
        vsb    = ttk.Scrollbar(form_outer, orient="vertical",
                               command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self._form_frame = tk.Frame(canvas, bg=CARD)
        self._form_window = canvas.create_window(
            (0, 0), window=self._form_frame, anchor="nw")

        def _on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))
        def _on_canvas_configure(e):
            canvas.itemconfig(self._form_window, width=e.width)

        self._form_frame.bind("<Configure>",  _on_frame_configure)
        canvas.bind("<Configure>",             _on_canvas_configure)

        # Placeholder text shown before a table is chosen
        self._form_placeholder = tk.Label(
            self._form_frame,
            text="Connect to the database and select a table\nto see its columns here.",
            bg=CARD, fg=SECONDARY,
            font=("Segoe UI", 10, "italic"),
            justify="center")
        self._form_placeholder.pack(expand=True, pady=40)

        # ── Insert button row ─────────────────────────────────────────────────
        ins_bar = tk.Frame(parent, bg=BG)
        ins_bar.pack(fill="x", pady=(0, 4))

        self._btn_insert = tk.Button(
            ins_bar, text="✚  Insert Row",
            command=self._do_insert,
            bg=SUCCESS, fg="white",
            font=("Segoe UI", 11, "bold"),
            relief="flat", cursor="hand2",
            padx=20, pady=8, state="disabled")
        self._btn_insert.pack(side="left")

        self._btn_clear_form = tk.Button(
            ins_bar, text="Clear form",
            command=self._clear_form_fields,
            bg=BG, fg=SECONDARY, font=SANS_FONT,
            relief="flat", cursor="hand2",
            padx=10, pady=8, state="disabled")
        self._btn_clear_form.pack(side="left", padx=(8, 0))

        self._insert_status = tk.Label(
            ins_bar, text="",
            bg=BG, fg=SECONDARY, font=SANS_FONT)
        self._insert_status.pack(side="right", padx=10)

    # ── Handlers ──────────────────────────────────────────────────────────────
    def _connect(self):
        server   = self._sv_server.get().strip()
        database = self._sv_db.get().strip()
        if not server or not database:
            messagebox.showwarning("Missing fields",
                                   "Please enter both Server and Database name.")
            return
        self._msg("Connecting…", SECONDARY)
        self._btn_connect.config(state="disabled")

        def work():
            ok, msg = DB.connect(server, database)
            self.after(0, lambda: self._on_connect_done(ok, msg, database))

        threading.Thread(target=work, daemon=True).start()

    def _on_connect_done(self, ok, msg, database):
        if ok:
            self._status_lbl.config(
                text=f"● Connected  —  {database}  (Windows Auth)",
                fg="#5DCAA5")
            self._btn_run.config(state="normal")
            self._btn_disconnect.config(state="normal")
            self._btn_connect.config(state="disabled")
            self._btn_refresh_tables.config(state="normal")
            self._msg(msg, SUCCESS)
            self._refresh_tables()          # auto-populate table dropdown
        else:
            self._btn_connect.config(state="normal")
            self._msg(f"Error: {msg}", DANGER)
            messagebox.showerror("Connection failed", msg)

    def _disconnect(self):
        DB.close()
        self._status_lbl.config(text="● Not connected", fg="#888780")
        self._btn_run.config(state="disabled")
        self._btn_disconnect.config(state="disabled")
        self._btn_connect.config(state="normal")
        self._btn_refresh_tables.config(state="disabled")
        self._btn_insert.config(state="disabled")
        self._btn_clear_form.config(state="disabled")
        self._combo_table.config(values=[])
        self._sv_table.set("")
        self._clear_form_widgets()
        self._clear_results()
        self._msg("Disconnected.", SECONDARY)

    # ── Preset query selection ─────────────────────────────────────────────────
    def _on_query_select(self, _event):
        sel = self._query_list.curselection()
        if not sel:
            return
        name = self._query_list.get(sel[0])
        sql  = QUERIES.get(name, "")
        self._sql_editor.delete("1.0", "end")
        self._sql_editor.insert("end", sql.strip())

    # ── Run SQL query ──────────────────────────────────────────────────────────
    def _run_query(self):
        sql = self._sql_editor.get("1.0", "end").strip()
        if not sql:
            return
        self._msg("Running…", SECONDARY)
        self._btn_run.config(state="disabled")
        self._clear_results()

        def work():
            try:
                cols, rows = DB.execute(sql)
                self.after(0, lambda: self._show_results(cols, rows))
            except Exception as e:
                self.after(0, lambda: self._show_error(str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _show_results(self, cols, rows):
        self._btn_run.config(state="normal")
        if not cols:
            self._msg("Query executed successfully (no rows returned).", SUCCESS)
            return
        self._tree.config(columns=cols)
        for c in cols:
            self._tree.heading(c, text=c)
            self._tree.column(c, width=max(110, len(c) * 10),
                              anchor="w", stretch=True)
        for r in rows:
            self._tree.insert("", "end",
                              values=["NULL" if v is None else str(v) for v in r])
        n = len(rows)
        self._rows_lbl.config(text=f"{n} row{'s' if n != 1 else ''}")
        self._msg(f"Done — {n} row{'s' if n != 1 else ''} returned.", SUCCESS)

    def _show_error(self, msg):
        self._btn_run.config(state="normal")
        self._msg(f"Error: {msg}", DANGER)
        messagebox.showerror("Query error", msg)

    def _clear_editor(self):
        self._sql_editor.delete("1.0", "end")
        self._clear_results()

    def _clear_results(self):
        self._tree.config(columns=())
        for item in self._tree.get_children():
            self._tree.delete(item)
        self._rows_lbl.config(text="")

    # ── Insert-Data tab helpers ────────────────────────────────────────────────
    def _refresh_tables(self):
        tables = DB.get_tables()
        self._combo_table.config(values=tables)
        if tables:
            self._combo_table.current(0)
            self._on_table_selected()

    def _on_table_selected(self, _event=None):
        table = self._sv_table.get()
        if not table:
            return
        self._entry_table = table
        cols_info = DB.get_columns(table)
        self._build_form(cols_info)
        self._btn_insert.config(state="normal")
        self._btn_clear_form.config(state="normal")
        self._insert_status.config(text="")

    def _build_form(self, cols_info):
        """Destroy old widgets and create one labelled entry per (non-identity) column."""
        self._clear_form_widgets()

        if not cols_info:
            tk.Label(self._form_frame,
                     text="No columns found for this table.",
                     bg=CARD, fg=SECONDARY,
                     font=("Segoe UI", 10, "italic")).pack(pady=20)
            return

        self._entry_widgets = []

        header = tk.Frame(self._form_frame, bg="#F1EFE8")
        header.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(header, text="Column", bg="#F1EFE8", fg=PRIMARY,
                 font=("Segoe UI", 9, "bold"), width=22, anchor="w").pack(side="left")
        tk.Label(header, text="Value", bg="#F1EFE8", fg=PRIMARY,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(4, 0))
        tk.Label(header, text="Type / Notes", bg="#F1EFE8", fg=SECONDARY,
                 font=("Segoe UI", 9)).pack(side="left", padx=(30, 0))

        ttk.Separator(self._form_frame, orient="horizontal").pack(
            fill="x", padx=10, pady=(0, 6))

        for col_name, data_type, is_nullable, is_identity in cols_info:
            row = tk.Frame(self._form_frame, bg=CARD)
            row.pack(fill="x", padx=10, pady=3)

            # Column name label
            lbl_text = col_name
            lbl_color = SECONDARY if is_identity else PRIMARY
            tk.Label(row, text=lbl_text,
                     bg=CARD, fg=lbl_color,
                     font=("Segoe UI", 10),
                     width=22, anchor="w").pack(side="left")

            if is_identity:
                # Auto-generated — show greyed-out hint, no entry
                tk.Label(row, text="(auto-generated)",
                         bg=CARD, fg="#AAAAAA",
                         font=("Segoe UI", 9, "italic")).pack(side="left", padx=(4, 0))
                # Still push a None sentinel so indexing stays consistent
                self._entry_widgets.append((col_name, None, is_nullable))
            else:
                sv = tk.StringVar()
                entry = tk.Entry(row, textvariable=sv,
                                 font=SANS_FONT, width=28,
                                 bg="#FAFAFA", fg=PRIMARY,
                                 relief="solid", bd=1)
                entry.pack(side="left", padx=(4, 0))

                # Type / nullable hint
                hint_parts = [data_type]
                if is_nullable == "YES":
                    hint_parts.append("nullable")
                else:
                    hint_parts.append("required")
                tk.Label(row, text="  " + " · ".join(hint_parts),
                         bg=CARD, fg=SECONDARY,
                         font=("Segoe UI", 8)).pack(side="left")

                self._entry_widgets.append((col_name, sv, is_nullable))

    def _clear_form_widgets(self):
        for w in self._form_frame.winfo_children():
            w.destroy()
        self._entry_widgets = []

    def _clear_form_fields(self):
        for _, sv, _ in self._entry_widgets:
            if sv is not None:
                sv.set("")
        self._insert_status.config(text="")

    def _do_insert(self):
        if not self._entry_table:
            return

        col_names = []
        values    = []
        errors    = []

        for col_name, sv, is_nullable in self._entry_widgets:
            if sv is None:
                continue                          # identity column — skip
            raw = sv.get().strip()
            if raw == "":
                if is_nullable == "NO":
                    errors.append(f"'{col_name}' is required (NOT NULL).")
                else:
                    col_names.append(col_name)
                    values.append(None)           # insert NULL for nullable empties
            else:
                col_names.append(col_name)
                values.append(raw)

        if errors:
            messagebox.showwarning("Validation error", "\n".join(errors))
            return

        if not col_names:
            messagebox.showwarning("Nothing to insert",
                                   "Please fill in at least one field.")
            return

        self._btn_insert.config(state="disabled")
        self._insert_status.config(text="Inserting…", fg=SECONDARY)

        def work():
            try:
                affected = DB.insert_row(self._entry_table, col_names, values)
                self.after(0, lambda: self._on_insert_done(True, affected))
            except Exception as e:
                self.after(0, lambda: self._on_insert_done(False, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_insert_done(self, ok, result):
        self._btn_insert.config(state="normal")
        if ok:
            self._insert_status.config(
                text=f"✔  Row inserted successfully ({result} affected).",
                fg=SUCCESS)
            self._msg(
                f"✔  Inserted 1 row into [{self._entry_table}].", SUCCESS)
            self._clear_form_fields()
        else:
            self._insert_status.config(
                text=f"✘  Insert failed.", fg=DANGER)
            self._msg(f"Error: {result}", DANGER)
            messagebox.showerror("Insert failed", result)

    # ── Shared helpers ─────────────────────────────────────────────────────────
    def _msg(self, text, colour=None):
        self._msg_bar.config(text=text, fg=colour or SECONDARY)

    def on_close(self):
        DB.close()
        self.destroy()


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = App()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.mainloop()