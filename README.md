# Bitcoin Fraud Detection Database

A desktop application built with **Python (Tkinter)** and **Microsoft SQL Server** to explore, query, and manage a normalized database of Bitcoin transactions from the **Elliptic dataset**, used for fraud detection analysis.

This project demonstrates database design, SQL querying, and GUI development working together as a complete data management tool.

---

##  Project Overview

- Built a **5-table normalized SQL Server database** to store Bitcoin transaction data, fraud labels, time steps, and transaction relationships (edges).
- Designed a **Tkinter-based GUI** that connects directly to the database using Windows Authentication.
- Added the ability to **run custom SQL queries** as well as use **preset analytical queries** (fraud distribution, top transactions, edge relationships, etc.).
- Built a dynamic **data entry form** that auto-generates input fields based on the selected table's actual columns.

---

##  Database Schema

The database is normalized and includes the following tables:

| Table | Description |
|---|---|
| `labels` | Stores fraud classification labels (legal, illegal, unknown) |
| `time_steps` | Stores time period information for transactions |
| `tx_local_features` | Core transaction data with local features and fraud class |
| `tx_aggregate_features` | Aggregated transaction features (forward/backward stats) |
| `edges` | Transaction-to-transaction relationships (sender → receiver) |

The schema was verified for **1NF and 3NF compliance** as part of the database design process.

---

##  Tech Stack

- **Python 3** — application logic
- **Tkinter** — desktop GUI
- **pyodbc** — SQL Server connectivity
- **Microsoft SQL Server** — database engine
- **Threading** — keeps the UI responsive during DB operations

---

##  Features

-  **Connect to SQL Server** using Windows Authentication (no password needed)
- **SQL Editor** — write and run any custom SQL query
- **Preset Queries** — one-click access to common analytical queries:
  - Fraud class distribution
  - Transactions per time step
  - Top transactions with fraud labels
  - Illegal transaction lookup
  - Schema normalization checks (1NF/3NF)
-  **Insert Data Tab** — dynamically generates a form based on any table's actual columns, with validation for required (NOT NULL) fields
-  **Results Viewer** — query results displayed in a scrollable, sortable table

---

## How to Run

1. Install the required package:
   ```bash
   pip install pyodbc
   ```

2. Make sure **SQL Server** is running and the **BitcoinFraudDB** database is set up (use the scripts in the `sql/` folder).

3. Run the application:
   ```bash
   python app.py
   ```

4. In the app, enter your **Server name** (e.g. `YourPC\SQLEXPRESS`) and **Database name**, then click **Connect**.

---

##  Project Structure

```
BlockchainFraudDB/
│
├── app.py                  # Main Tkinter application
├── requirements.txt        # Python dependencies
├── README.md
│
└── sql/
    ├── insert_script.sql
    ├── insert_scripy.sql
    └── student.sql
```

---

##  About the Dataset

This project uses the **Elliptic Bitcoin dataset**, containing **203,769 transactions**, classified as licit, illicit, or unknown, used widely for graph-based fraud detection research.

---

##  Author
##  Ayesha Afifa
BS Computer Software Engineering — Fatima Jinnah Women

**Ayesha Afifa**
BS Computer Software Engineering — Fatima Jinnah Women University
[GitHub](https://github.com/Afifa375) · [LinkedIn](https://linkedin.com/in/ayesha-afifa-9aa638343)
