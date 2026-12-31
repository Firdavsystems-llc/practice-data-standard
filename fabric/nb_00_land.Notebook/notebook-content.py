# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.11"
# META   }
# META }

# MARKDOWN ********************

# # 00 Land
# 
# Moves a complete set of export files from `lh_bronze/Files/inbox/` to `lh_bronze/Files/landing/<extract date>/`.
# 
# Get the files into the inbox any way that suits the practice: upload them, copy them there from SFTP or
# SharePoint, or let the vendor write to it. Subfolders don't matter; files are recognised by name.
# 
# - Files directly in the inbox are filed under today's date. Files in `inbox/<yyyy-mm-dd>/` under that date.
# - Nothing moves until every required file is there.
# - The accounting files are optional, but come as a set.
# - A reference file that didn't come is taken from the last extract.
# - To replace a file in an extract that stopped, put the new one in `inbox/<date of that extract>/`. The rest
#   is taken from that extract. Landed files are never changed: the repaired set lands next to it as `<date>_02`.
# - With an empty inbox, the last extract is run again if it hasn't passed yet.

# PARAMETERS CELL ********************

import os

TIMEZONE = "America/New_York"                       # the practice's, for "today"
LOCAL_ROOT = os.environ.get("PDS_LOCAL_ROOT", "")   # tools/run_local.py sets this; leave empty in Fabric

# CELL ********************

import datetime as dt
import functools
import re
import shutil
import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from deltalake import DeltaTable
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
    import notebookutils  # noqa: F401
    return {"bearer_token": notebookutils.credentials.getToken("storage"), "use_fabric_endpoint": "true"}


def read_table(layer, name):
    try:
        return DeltaTable(table_path(layer, name), storage_options=storage()).to_pandas()
    except TableNotFoundError:
        return None


def walk(path, base=""):
    """Relative paths of all files under a folder."""
    if LOCAL_ROOT:
        return [os.path.relpath(os.path.join(d, f), path).replace(os.sep, "/")
                for d, _, names in os.walk(path) for f in names]
    import notebookutils
    if not base and not notebookutils.fs.exists(path):
        return []
    out = []
    for x in notebookutils.fs.ls(path):
        out += walk(x.path, f"{base}{x.name}/") if x.isDir else [base + x.name]
    return out


def copy(src, dst):
    if LOCAL_ROOT:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
    else:
        import notebookutils
        notebookutils.fs.cp(src, dst)


def remove(path):
    if LOCAL_ROOT:
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    else:
        import notebookutils
        notebookutils.fs.rm(path, True)


def each(function, jobs):
    """Run a file operation on many files at once. The first error is raised."""
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda job: function(*job), jobs))

# CELL ********************

REQUIRED = [
    "pm/patients.csv", "pm/providers.csv", "pm/locations.csv", "pm/appointments.csv", "pm/encounters.csv",
    "pm/claims.csv", "pm/claim_lines.csv", "pm/payments.csv", "pm/adjustments.csv", "pm/payers.csv",
    "pm/payer_plans.csv", "pm/referrals.csv", "pm/pm_period_totals.csv",
]
REFERENCE = [
    "reference/payer_contracts.csv", "reference/procedure_reference.csv", "reference/dx_reference.csv",
]
OPTIONAL = [
    "accounting/gl_accounts.csv", "accounting/vendors.csv", "accounting/expense_transactions.csv",
    "accounting/class_service_line_map.csv", "accounting/ledger_period_totals.csv",
]
KNOWN = {f.split("/")[1]: f for f in REQUIRED + REFERENCE + OPTIONAL}
DATED = re.compile(r"\d{4}-\d{2}-\d{2}")

INBOX, LANDING = f"{lake('bronze')}/Files/inbox", f"{lake('bronze')}/Files/landing"

# what has landed so far: {extract: {file, ...}}
extracts = {}
for path in walk(LANDING):
    extract, _, file = path.partition("/")
    if file:
        extracts.setdefault(extract, set()).add(file)
last = max(extracts) if extracts else None


def passed(extract):
    """True if a run on this extract got through validation."""
    log, dq = read_table("bronze", "load_log"), read_table("silver", "dq_results")
    if log is None or dq is None:
        return False
    outcomes = dq[dq["run_id"].isin(log.loc[log["extract"] == extract, "run_id"])].groupby("run_id")["outcome"]
    return any("stop" not in set(o) for _, o in outcomes)


# what is waiting: {date or "": {file: path in the inbox}}
waiting, unknown = {}, []
for path in walk(INBOX):
    parts = path.split("/")
    date = parts[0] if len(parts) > 1 and DATED.fullmatch(parts[0]) else ""
    file = KNOWN.get(parts[-1].lower())
    if file is None:
        unknown.append(path)
        continue
    if file in waiting.setdefault(date, {}):
        raise RuntimeError(f"Two copies of {parts[-1]} in the inbox: {waiting[date][file]} and {path}")
    waiting[date][file] = path
if unknown:
    print("left in the inbox, not part of the standard layout:", ", ".join(unknown))

# CELL ********************

if not waiting:
    if last is None:
        raise RuntimeError("The inbox is empty and nothing has landed yet. Put the export files in lh_bronze/Files/inbox.")
    if passed(last):
        raise RuntimeError(f"No new files in the inbox. The last extract ({last}) is already loaded.")
    print(f"inbox is empty; running {last} again, it hasn't passed yet")
    EXTRACT = last
else:
    today = f"{dt.datetime.now(zoneinfo.ZoneInfo(TIMEZONE)):%Y-%m-%d}"
    key = min(waiting, key=lambda d: d or today)          # oldest first if several dates are waiting
    date, files = key or today, waiting[key]
    if last and date < last[:10]:
        raise RuntimeError(f"The files in the inbox are dated {date}, older than the last extract ({last}).")

    # files not in the inbox that may come from an earlier extract
    taken = {}
    if last:
        same = key == last[:10] and not passed(last)      # a repair, asked for by using the extract's date
        for f in REQUIRED + REFERENCE + OPTIONAL:
            if f not in files and f in extracts[last] and (same or f in REFERENCE):
                taken[f] = last
    books = any(f in files for f in OPTIONAL)              # optional, but all five or none
    missing = [f for f in REQUIRED + REFERENCE + (OPTIONAL if books else []) if f not in files and f not in taken]
    if missing:
        raise RuntimeError(f"Waiting for {len(missing)} file(s), nothing moved: " + ", ".join(missing))

    n = sum(1 for e in extracts if e[:10] == date)
    EXTRACT = date if n == 0 else f"{date}_{n + 1:02d}"
    each(copy, [(f"{INBOX}/{path}", f"{LANDING}/{EXTRACT}/{f}") for f, path in files.items()]
         + [(f"{LANDING}/{source}/{f}", f"{LANDING}/{EXTRACT}/{f}") for f, source in taken.items()])
    arrived = set(walk(f"{LANDING}/{EXTRACT}"))
    if arrived != set(files) | set(taken):
        raise RuntimeError("Copy to landing is incomplete, the inbox was not cleared: "
                           + ", ".join(sorted((set(files) | set(taken)) - arrived)))
    each(remove, [(f"{INBOX}/{path}",) for path in files.values()])
    if key and not walk(f"{INBOX}/{key}"):
        remove(f"{INBOX}/{key}")
    print(f"landed {len(files)} file(s) as {EXTRACT}")
    if taken:
        print(f"taken from {last}:", ", ".join(sorted(taken)))

# CELL ********************

# The pipeline passes this on to nb_01.
if not LOCAL_ROOT:
    import notebookutils
    notebookutils.notebook.exit(EXTRACT)
