# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.11"
# META   }
# META }

# MARKDOWN ********************

# # 01 Bronze to Silver
# 
# Reads one extract from `lh_bronze` (Files/landing/&lt;extract date&gt;/...), conforms it to the entities in
# `docs/02-data-definitions.md` and writes them to `lh_silver` as Delta tables.
# 
# Nothing is tested here except what has to be known at load time (file hash, raw row counts, type
# failures, excluded lines). Those go to `load_stats`; notebook 02 turns them into D1-D3 and D5 results.
# 
# Python notebook, not Spark. A practice's data fits in memory with room to spare, and the smallest
# capacity runs it fine.

# PARAMETERS CELL ********************

import os

EXTRACT = ""            # landing folder name, e.g. "2026-07-15". Empty = latest
LOCAL_ROOT = os.environ.get("PDS_LOCAL_ROOT", "")   # tools/run_local.py sets this; leave empty in Fabric

# CELL ********************

import hashlib
import shutil
import datetime as dt
import functools
import pandas as pd
from deltalake import DeltaTable, write_deltalake
from deltalake.exceptions import TableNotFoundError


def lake(layer):
    """Root of a lakehouse. In Fabric: found by name in the workspace the notebook runs in."""
    if LOCAL_ROOT:
        return f"{LOCAL_ROOT}/{layer}"
    return f"abfss://{workspace_id()}@onelake.dfs.fabric.microsoft.com/{lakehouses()['lh_' + layer]['id']}"


def workspace_id():
    import notebookutils
    return notebookutils.runtime.context["currentWorkspaceId"]


@functools.lru_cache
def lakehouses():
    import notebookutils
    import requests
    r = requests.get(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace_id()}/lakehouses",
                     headers={"Authorization": "Bearer " + notebookutils.credentials.getToken("pbi")}, timeout=60)
    r.raise_for_status()
    found = {x["displayName"]: x for x in r.json()["value"]}
    lacking = {"lh_bronze", "lh_silver", "lh_gold"} - set(found)
    if lacking:
        raise RuntimeError("Lakehouse not in this workspace: " + ", ".join(sorted(lacking)))
    return found


def table_path(layer, name):
    """Tables/<name>, or Tables/<default schema>/<name> if the lakehouse was created with schemas."""
    schema = None if LOCAL_ROOT else lakehouses()["lh_" + layer]["properties"].get("defaultSchema")
    return f"{lake(layer)}/Tables/{schema + '/' if schema else ''}{name}"


def storage():
    if LOCAL_ROOT:
        return None
    import notebookutils  # noqa: F401  (available in Fabric)
    return {"bearer_token": notebookutils.credentials.getToken("storage"), "use_fabric_endpoint": "true"}


def extract_folder(extract):
    """Local folder holding one landed extract. In Fabric the files are copied from OneLake first, so the
    notebook needs no lakehouse attached to it."""
    if LOCAL_ROOT:
        return f"{LOCAL_ROOT}/bronze/Files/landing/{extract}"
    import notebookutils
    import requests
    here = f"/tmp/pds/{extract}"
    shutil.rmtree(here, ignore_errors=True)
    root = f"{workspace_id()}/{lakehouses()['lh_bronze']['id']}/Files/landing/{extract}"
    for folder in notebookutils.fs.ls(f"{lake('bronze')}/Files/landing/{extract}"):
        if not folder.isDir:
            continue
        os.makedirs(f"{here}/{folder.name}")
        for file in notebookutils.fs.ls(folder.path):
            r = requests.get(f"https://onelake.dfs.fabric.microsoft.com/{root}/{folder.name}/{file.name}",
                             headers={"Authorization": "Bearer " + notebookutils.credentials.getToken("storage")},
                             timeout=600)
            r.raise_for_status()
            if len(r.content) != file.size:
                raise RuntimeError(f"{folder.name}/{file.name}: read {len(r.content)} of {file.size} bytes")
            with open(f"{here}/{folder.name}/{file.name}", "wb") as f:
                f.write(r.content)
    return here


def landed():
    if LOCAL_ROOT:
        root = f"{LOCAL_ROOT}/bronze/Files/landing"
        return sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))
    import notebookutils
    return sorted(x.name for x in notebookutils.fs.ls(f"{lake('bronze')}/Files/landing") if x.isDir)


def write_table(df, layer, name, mode="overwrite"):
    write_deltalake(table_path(layer, name), df, mode=mode,
                    schema_mode="overwrite" if mode == "overwrite" else None, storage_options=storage())


def read_table(layer, name):
    try:
        return DeltaTable(table_path(layer, name), storage_options=storage()).to_pandas()
    except TableNotFoundError:
        return None

# CELL ********************

if not EXTRACT:
    EXTRACT = landed()[-1]
src = extract_folder(EXTRACT)
run_id = f"{EXTRACT}-{dt.datetime.now():%y%m%d%H%M%S}"
print("extract", EXTRACT, "run", run_id)

# what we expect in every extract; accounting is optional
EXPECTED = {
    "pm/patients.csv": "patient", "pm/providers.csv": "provider", "pm/locations.csv": "location",
    "pm/appointments.csv": "appointment", "pm/encounters.csv": "encounter", "pm/claims.csv": "claim",
    "pm/claim_lines.csv": "claim_line", "pm/payments.csv": "payment", "pm/adjustments.csv": "adjustment",
    "pm/payers.csv": "payer", "pm/payer_plans.csv": "payer_plan", "pm/referrals.csv": "referral",
    "pm/pm_period_totals.csv": "pm_period_totals",
    "reference/payer_contracts.csv": "payer_contract", "reference/procedure_reference.csv": "procedure_reference",
    "reference/dx_reference.csv": "dx_reference",
}
OPTIONAL = {
    "accounting/gl_accounts.csv": "gl_account", "accounting/vendors.csv": "vendor",
    "accounting/expense_transactions.csv": "expense_transaction",
    "accounting/class_service_line_map.csv": "class_service_line_map",
    "accounting/ledger_period_totals.csv": "ledger_period_totals",
}

# CELL ********************

# Columns every file must have (docs/02). A file without one of them is not loaded and D3 stops the run.
COLUMNS = {
    "patient": ["patient_id", "birth_year", "sex", "race", "ethnicity", "coverage_type", "home_zip",
                "first_seen_date", "deceased"],
    "provider": ["provider_id", "provider_name", "role", "specialty", "is_clinician", "home_location_id",
                 "active_from", "active_to"],
    "location": ["location_id", "location_name", "city", "state", "zip", "service_lines"],
    "appointment": ["appointment_id", "patient_id", "provider_id", "location_id", "appointment_type", "created_at",
                    "scheduled_start", "status", "cancelled_at", "cancel_channel", "checked_in_at", "encounter_id"],
    "encounter": ["encounter_id", "patient_id", "provider_id", "location_id", "service_date", "service_line",
                  "modality", "place_of_service"],
    "claim": ["claim_id", "encounter_id", "plan_id", "referring_provider", "diagnosis_codes", "submitted_date",
              "status", "total_charge"],
    "claim_line": ["line_id", "claim_id", "line_no", "service_date", "procedure_code", "modifiers", "units",
                   "charge", "allowed_amount", "contracted_rate", "rendering_provider_id", "place_of_service"],
    "payment": ["payment_id", "line_id", "source", "amount", "posted_date", "remit_ref"],
    "adjustment": ["adjustment_id", "line_id", "group_code", "reason_code", "remark_codes", "amount", "posted_date",
                   "adjustment_type"],
    "payer": ["payer_id", "payer_name", "payer_class"],
    "payer_plan": ["plan_id", "plan_name", "payer_id", "product_type", "contract_ref"],
    "referral": ["referral_id", "patient_id", "referring_provider", "referring_org", "referral_date",
                 "service_requested", "outcome"],
    "pm_period_totals": ["period", "charges", "payments", "adjustments"],
    "payer_contract": ["plan_id", "procedure_code", "rate_per_unit", "effective_from", "effective_to"],
    "procedure_reference": ["procedure_code", "label", "work_rvu", "category"],
    "dx_reference": ["dx_code", "dx_group"],
    "gl_account": ["account", "account_name", "account_type"],
    "vendor": ["vendor_id", "vendor_name", "category"],
    "expense_transaction": ["transaction_id", "gl_account", "vendor_id", "class_name", "posted_date", "amount",
                            "capital_flag", "memo"],
    "class_service_line_map": ["class_name", "service_line", "location_id", "shared"],
    "ledger_period_totals": ["account", "period", "amount"],
}

# Declared types per entity. Anything not listed stays text.
DATES = {
    "patient": ["first_seen_date"], "provider": ["active_from", "active_to"],
    "encounter": ["service_date"], "claim": ["submitted_date"], "claim_line": ["service_date"],
    "payment": ["posted_date"], "adjustment": ["posted_date"], "referral": ["referral_date"],
    "payer_contract": ["effective_from", "effective_to"], "expense_transaction": ["posted_date"],
}
TIMESTAMPS = {"appointment": ["created_at", "scheduled_start", "cancelled_at", "checked_in_at"]}
NUMBERS = {
    "claim": ["total_charge"], "claim_line": ["units", "charge", "allowed_amount", "contracted_rate"],
    "payment": ["amount"], "adjustment": ["amount"], "payer_contract": ["rate_per_unit"],
    "procedure_reference": ["work_rvu"], "expense_transaction": ["amount"],
    "pm_period_totals": ["charges", "payments", "adjustments"], "ledger_period_totals": ["amount"],
}
INTS = {"patient": ["birth_year"], "claim_line": ["line_no"]}
BOOLS = {"patient": ["deceased"], "provider": ["is_clinician"], "expense_transaction": ["capital_flag"],
         "class_service_line_map": ["shared"]}
# columns where a failed conversion is a hard failure (D3: keys, dates, amounts)
STRICT = {"service_date", "posted_date", "amount", "charge", "units", "submitted_date"}
VOID_CODES = {"VOID", "MISC", "XXXXX", "99999"}
# reference files often come through unchanged; the repeat check (D1) is on these
TRANSACTIONAL = {"appointment", "encounter", "claim", "claim_line", "payment", "adjustment", "expense_transaction"}

# CELL ********************

def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def convert(df, entity):
    """Cast declared columns. Returns the frame and a list of (column, failures, strict)."""
    fails = []
    for c in DATES.get(entity, []):
        raw = df[c].replace("", None)
        df[c] = pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce").dt.date
        fails.append((c, int(raw.notna().sum() - df[c].notna().sum()), c in STRICT))
    for c in TIMESTAMPS.get(entity, []):
        raw = df[c].replace("", None)
        df[c] = pd.to_datetime(raw, format="%Y-%m-%d %H:%M", errors="coerce")
        fails.append((c, int(raw.notna().sum() - df[c].notna().sum()), False))
    for c in NUMBERS.get(entity, []):
        raw = df[c].replace("", None)
        df[c] = pd.to_numeric(raw, errors="coerce")
        fails.append((c, int(raw.notna().sum() - df[c].notna().sum()), c in STRICT))
    for c in INTS.get(entity, []):
        raw = df[c].replace("", None)
        df[c] = pd.to_numeric(raw, errors="coerce").astype("Int64")
        fails.append((c, int(raw.notna().sum() - df[c].notna().sum()), False))
    for c in BOOLS.get(entity, []):
        df[c] = df[c].str.lower().map({"true": True, "false": False})
    return df, fails


# D1 repeat check: a file counts as already loaded only if the run that loaded it passed validation. After a
# stop, the same extract can be fixed and run again.
old_log = read_table("bronze", "load_log")
old_dq = read_table("silver", "dq_results")
seen_hashes = set()
if old_log is not None and old_dq is not None:
    stopped = old_dq.groupby("run_id")["outcome"].agg(lambda s: (s == "stop").any())
    seen_hashes = set(old_log.loc[old_log["run_id"].isin(stopped[~stopped].index), "file_hash"])

stats, log_rows, tables = [], [], {}
for rel, entity in {**EXPECTED, **OPTIONAL}.items():
    path = os.path.join(src, rel)
    if not os.path.exists(path):
        stats.append(dict(run_id=run_id, entity=entity, file=rel, arrived=False, required=rel in EXPECTED,
                          file_hash="", repeat=False, source_rows=0, loaded_rows=0, excluded_rows=0,
                          type_failures=0, strict_type_failures=0, missing_columns=""))
        continue
    h = sha1(path)
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:                 # a zero-byte file; D1 reports it as empty
        raw = pd.DataFrame(columns=COLUMNS[entity])
    n_src = len(raw)
    lacking = [c for c in COLUMNS[entity] if c not in raw.columns]
    if lacking:
        stats.append(dict(run_id=run_id, entity=entity, file=rel, arrived=True, required=rel in EXPECTED,
                          file_hash=h, repeat=False, source_rows=n_src, loaded_rows=0, excluded_rows=0,
                          type_failures=0, strict_type_failures=0, missing_columns=", ".join(lacking)))
        continue
    df, fails = convert(raw.copy(), entity)
    excluded = 0
    if entity == "claim_line":
        void = df["procedure_code"].isin(VOID_CODES) | (df["charge"].fillna(0).abs() < 0.01)
        excluded = int(void.sum())
        tables["claim_line_excluded"] = df[void].copy()
        df = df[~void].copy()
    tables[entity] = df
    stats.append(dict(run_id=run_id, entity=entity, file=rel, arrived=True, required=rel in EXPECTED,
                      file_hash=h, repeat=entity in TRANSACTIONAL and h in seen_hashes, source_rows=n_src, loaded_rows=len(df),
                      excluded_rows=excluded, type_failures=sum(f for _, f, _ in fails),
                      strict_type_failures=sum(f for _, f, s in fails if s), missing_columns=""))
    log_rows.append(dict(run_id=run_id, extract=EXTRACT, file=rel, file_hash=h, rows=n_src,
                         loaded_at=dt.datetime.now()))

print(pd.DataFrame(stats)[["entity", "arrived", "source_rows", "loaded_rows", "excluded_rows", "type_failures"]].to_string(index=False))

# CELL ********************

# Light conformance that the standard asks for at this layer.
if "patient" in tables:
    p = tables["patient"]
    p["sex"] = p["sex"].where(p["sex"].isin(["F", "M", "X"]), "")

for entity, df in tables.items():
    write_table(df.reset_index(drop=True), "silver", entity)
write_table(pd.DataFrame(stats), "silver", "load_stats")

log = pd.DataFrame(log_rows, columns=["run_id", "extract", "file", "file_hash", "rows", "loaded_at"])
if len(log):
    write_table(log, "bronze", "load_log", mode="append")
print("silver written:", len(tables), "tables")
