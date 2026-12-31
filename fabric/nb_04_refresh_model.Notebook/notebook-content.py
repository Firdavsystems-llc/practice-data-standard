# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.11"
# META   }
# META }

# MARKDOWN ********************

# # 04 Refresh model
# 
# Direct Lake copies no data, but the model reads the version of Gold it was last pointed at. This brings the
# SQL analytics endpoint of `lh_gold` up to date and then the model, so the report shows the new load as soon
# as the pipeline ends.
# 
# Fabric only. There is nothing to do here when the notebooks run locally.

# PARAMETERS CELL ********************

MODEL = "Practice Model"

# CELL ********************

import base64
import re
import time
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

endpoint = gold_endpoint()
tables = call("POST", f"{FABRIC}/workspaces/{WS}/sqlEndpoints/{endpoint['id']}/refreshMetadata", json={}).get("value", [])
failed = [t["tableName"] for t in tables if t.get("status") == "Failure"]
if failed:
    raise RuntimeError("SQL analytics endpoint did not sync: " + ", ".join(failed))
print("SQL analytics endpoint:", len(tables), "tables in sync")

# CELL ********************

model = item("semanticModels", MODEL)
# A deployment or a Git sync can leave the model connected to another workspace's lh_gold. Same code as in nb_setup.
url = f"{FABRIC}/workspaces/{WS}/semanticModels/{model}"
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
    print(MODEL, "was connected to another lakehouse, now to lh_gold in this workspace")

refreshes = f"https://api.powerbi.com/v1.0/myorg/groups/{WS}/datasets/{model}/refreshes"
for attempt in range(6):
    r = requests.post(refreshes, headers=headers(), json={"notifyOption": "NoNotification"}, timeout=120)
    if r.status_code == 202:
        break
    if r.status_code != 400 or attempt == 5:              # 400: another refresh is running
        raise RuntimeError(f"Model refresh not accepted: {r.status_code} {r.text[:300]}")
    time.sleep(20)
while True:
    time.sleep(5)
    state = call("GET", refreshes + "?$top=1")["value"][0]
    if state["status"] == "Completed":
        break
    if state["status"] in ("Failed", "Disabled", "Cancelled"):
        raise RuntimeError(f"Model refresh failed: {state.get('serviceExceptionJson')}")
print(MODEL, "refreshed")
