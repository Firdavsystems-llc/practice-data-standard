# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.11"
# META   }
# META }

# MARKDOWN ********************

# # Setup
# 
# Run in each workspace after the items have arrived, and after every later deployment or Git sync that includes
# the model: those leave it connected to the workspace it came from. Safe to run again.
# 
# 1. Creates the inbox in `lh_bronze`.
# 2. Connects the semantic model to `lh_gold` in this workspace.
# 3. If `LOAD_SAMPLE` is `True`, puts the synthetic sample in the inbox, so that `pl_refresh` has something to
#    load. Only for trying the kit out. Never in a workspace that holds the practice's data.

# PARAMETERS CELL ********************

LOAD_SAMPLE = False
MODEL = "Practice Model"

# CELL ********************

import base64
import io
import os
import re
import time
import zipfile
import requests
import notebookutils

FABRIC = "https://api.fabric.microsoft.com/v1"
WS = notebookutils.runtime.context["currentWorkspaceId"]


def headers():
    return {"Authorization": "Bearer " + notebookutils.credentials.getToken("pbi")}


def call(method, url, **kw):
    """One Fabric API call. Waits for long-running operations and returns the result, if there is one."""
    r = requests.request(method, url, headers=headers(), timeout=120, **kw)
    if r.status_code == 202 and "Location" in r.headers:
        where = r.headers["Location"]
        while True:
            time.sleep(5)
            s = requests.get(where, headers=headers(), timeout=120).json()
            if s.get("status") == "Failed":
                raise RuntimeError(f"{url}: {s.get('error')}")
            if s.get("status") == "Succeeded":
                res = requests.get(where + "/result", headers=headers(), timeout=120)
                return res.json() if res.ok and res.content else {}
    if not r.ok:
        raise RuntimeError(f"{method} {url}: {r.status_code} {r.text[:300]}")
    return r.json() if r.content else {}


def item(kind, name):
    found = [i["id"] for i in call("GET", f"{FABRIC}/workspaces/{WS}/{kind}")["value"] if i["displayName"] == name]
    if not found:
        raise RuntimeError(f"{name} is not in this workspace ({kind})")
    return found[0]


def gold_endpoint():
    """SQL analytics endpoint of lh_gold. A new lakehouse takes a minute to get one."""
    gold = item("lakehouses", "lh_gold")
    for _ in range(60):
        ep = call("GET", f"{FABRIC}/workspaces/{WS}/lakehouses/{gold}")["properties"].get("sqlEndpointProperties") or {}
        if ep.get("provisioningStatus") == "Success":
            return ep
        time.sleep(10)
    raise RuntimeError("lh_gold has no SQL analytics endpoint yet, try again in a few minutes")

# CELL ********************

for name in ("lh_silver", "lh_gold"):
    item("lakehouses", name)
bronze = f"abfss://{WS}@onelake.dfs.fabric.microsoft.com/{item('lakehouses', 'lh_bronze')}/Files"
notebookutils.fs.mkdirs(f"{bronze}/inbox")
print("inbox: lh_bronze/Files/inbox")

# CELL ********************

endpoint = gold_endpoint()
url = f"{FABRIC}/workspaces/{WS}/semanticModels/{item('semanticModels', MODEL)}"
definition = call("POST", url + "/getDefinition?format=TMDL")["definition"]
for part in definition["parts"]:
    if part["path"].endswith("expressions.tmdl"):
        old = base64.b64decode(part["payload"]).decode()
        new, n = re.subn(r'Sql\.Database\("[^"]*",\s*"[^"]*"\)',
                         f'Sql.Database("{endpoint["connectionString"]}", "{endpoint["id"]}")', old)
        if n != 1:
            raise RuntimeError("expressions.tmdl doesn't look as expected, the model was not changed")
        part["payload"] = base64.b64encode(new.encode()).decode()
if new != old:
    call("POST", url + "/updateDefinition", json={"definition": definition})
print(MODEL, "is connected to lh_gold" + ("" if new != old else " already"))

# CELL ********************

SAMPLE = "https://github.com/Firdavsystems-llc/practice-data-standard/archive/refs/tags/v1.0.1.zip"   # same sample since 1.0.0
SAMPLE_DATE = "2026-07-15"

if LOAD_SAMPLE:
    if notebookutils.fs.exists(f"{bronze}/landing") and notebookutils.fs.ls(f"{bronze}/landing"):
        raise RuntimeError("Something has landed in this workspace already, the sample was not loaded.")
    z = zipfile.ZipFile(io.BytesIO(requests.get(SAMPLE, timeout=300).content))
    count = 0
    for name in z.namelist():
        m = re.search(r"synthetic-data/sample/((?:pm|reference|accounting)/[^/]+\.csv)$", name)
        if m:
            local = f"/tmp/pds_sample/{m.group(1)}"
            os.makedirs(os.path.dirname(local), exist_ok=True)
            with open(local, "wb") as f:
                f.write(z.read(name))
            notebookutils.fs.cp(f"file:{local}", f"{bronze}/inbox/{SAMPLE_DATE}/{m.group(1)}")
            count += 1
    print(count, "synthetic files in the inbox. Run pl_refresh next.")
