# 8. Implementer guide

Step by step, for someone who has never talked to us. You should know
Fabric and Power BI reasonably well. You don't need to know this
repository.

Some steps are thinner than they should be; they're marked.

## 0. Before you touch the practice

Run the whole thing on the sample first, on your own machine:

```
git clone <this repo>
cd practice-data-standard
pip install -r tools/requirements.txt
python tools/run_local.py
```

You should see all nineteen tests pass and twelve Gold tables written
under `_local/gold/Tables`. Open them with anything that reads Delta (DuckDB,
pandas). If the numbers make sense to you, you understand the model.

Read `02`, `03` and `04` before Phase 2. They're the contract.

## 1. Phase 1 with the practice

- Get the decision list out of the owner. Ten lines is fine. "Which payers
  are slow", "should we open Saturdays", "is the second site paying for
  itself".
- Find out what the PM/EHR can export, how often, and in what form. Ask
  the vendor for the export field list. Get one real export file early;
  it will be different from the documentation.
- Risk assessment and BAA before any access. Access through an account the
  practice creates for you, with MFA.

## 2. Tenant setup

1. Fabric capacity in the practice's subscription. Start with a trial or
   the smallest SKU.
2. Three workspaces: `<Practice> - Dev`, `<Practice> - Test`, `<Practice> - Prod`.
3. Import `tools/install_in_fabric.ipynb` into the empty Dev workspace
   (Import > Notebook > From this computer) and run all of it. It creates
   three lakehouses, the notebooks, the pipeline, the model and the report,
   and runs `nb_setup`, which makes the inbox and connects the model to
   `lh_gold`.
4. Connect Dev to a repository the practice owns (Azure DevOps or GitHub,
   their account; Workspace settings > Git integration) and commit. That is
   the version history. If GitHub is greyed out, a Fabric administrator has
   to allow it for the tenant first.
5. Deployment pipeline: Dev to Test to Prod. Run `nb_setup` in the target
   workspace after **every** deployment that includes the model. A
   deployment leaves the model connected to the workspace it came from, so
   until then the Prod report shows Dev data. (`pl_refresh` corrects it
   too, but only with the next load.)

*Without internet access from Fabric*, step 3 can't download the kit. Copy
`fabric/` into the repository instead, connect the empty workspace to it,
sync, and run `nb_setup`. Commit the model change it makes, or the next
sync undoes it.

There is nothing to type in and nothing to attach. The notebooks find the
workspace they run in and the three lakehouses by name, so don't rename
those.

**Try it before there is any real data.** Set `LOAD_SAMPLE = True` at the
top of the install notebook, run it, then run `pl_refresh`. After a few minutes
the report shows the invented practice. Delete the workspace afterwards, or
empty the lakehouses, before real files go in.

## 3. Entity map

This is most of the real work. For each file the vendor sends, write down
which column becomes which field in `02`. Put the map in the design note.

Then either:

- (simple) add a small conformance step at the top of `nb_01` that renames
  and reshapes the vendor's columns into the `02` layout, or
- (cleaner) write one small notebook per vendor file that produces the
  `02` layout into the inbox, and leave `nb_01` as it is. Put it at the
  front of `pl_refresh`.

Things that will be different from the sample: payments and adjustments
come in one transaction table with a type column; denials are a status on
the line rather than a $0 adjustment; plan identifiers are free text with
trailing spaces; dates are in three formats. Conform them; don't loosen
the tests.

## 4. Load and test

1. Get one extract into `lh_bronze/Files/inbox/`. Use the file names of
   `synthetic-data/sample`; subfolders don't matter. Files dropped straight
   into the inbox are filed under today's date, files in
   `inbox/<yyyy-mm-dd>/` under that date.
2. Run `pl_refresh`. It lands the files (`nb_00`), loads Silver (`nb_01`),
   runs the tests (`nb_02`), builds Gold (`nb_03`) and refreshes the model
   (`nb_04`). It stops at the first failure and the message says why.
   Expect D9 and D15 to fail the first time. That's normal; it's what
   Phase 5 is for.
3. Fix the map, not the thresholds. If you have to loosen a threshold,
   write down why in the design note.
4. Run `pl_refresh` again:
   - you changed a notebook: just run it. With an empty inbox the last
     extract is run again, as long as it hasn't passed.
   - you have a corrected file: put that one file in
     `inbox/<date of the extract>/` first. The other files are taken from
     the extract that stopped. Landed files are never changed; the repaired
     set lands next to it as `<date>_02`.
5. Schedule `pl_refresh` after the vendor's export time.

*Getting files into the inbox.* How depends on the vendor, so it isn't in
the pipeline: a Copy activity from SFTP or SharePoint at the front of
`pl_refresh`, the vendor writing to OneLake, or someone uploading by hand.
Nothing is moved until every required file is there, so a half-finished
transfer does no harm. The next run picks it up.

*If only the last steps failed* (`nb_03` or `nb_04`, a timeout for
example), use *Rerun from failed activity* in the pipeline's run history.

## 5. Semantic model

`fabric/Practice Model.SemanticModel` is Direct Lake over `lh_gold`.

1. `nb_setup` connects it. To do that by hand, replace the two placeholders
   in `definition/expressions.tmdl` with the `lh_gold` SQL analytics
   endpoint and its ID (Lakehouse > SQL analytics endpoint > settings).
2. Open the model in the service, check every table shows rows.
3. Add RLS and OLS roles for the practice's audiences. **Not included
   yet** (see `06`). At least: providers see their own rows in productivity
   views; billing sees everything financial; front desk sees scheduling only.
4. The model has no calculated columns and no Power Query. If you find
   yourself wanting one, it belongs in `nb_03`.

## 6. Report

`fabric/Practice Overview.Report` is a reference report: a cover and seven
pages (overview, volume, scheduling, revenue, payers, collections and A/R,
denials). It's there to show the measures in use and give you a starting
layout. Expect to cut it down per audience. Most practices want three or
four pages, not seven.

## 7. Go live and hand over

Follow `05`: reconcile with the administrator, capture baselines (`07`),
publish the app by audience, train by role, run the four handover tasks
with the administrator doing them, not you.

## Known gaps in 1.1

- The Git steps in step 2 have not been tested with this version. The install
  notebook and the deployment pipeline have.
- No connection to a source system. Files have to reach the inbox (step 4).
- No alert when a run fails. Add an e-mail or Teams activity to
  `pl_refresh`; it needs a connection of the practice's own.
- No RLS/OLS roles in the model (step 5).
- Silver is a full overwrite per extract; incremental merge is described in
  `05` but not implemented.
- No practice holiday table. "Working day" in the model means a weekday the
  practice saw patients.
- The financial tables are built in Gold (`fact_expense`) but the reference
  report doesn't use them yet.
- No FHIR R4 input path. The PM export and X12 files are the inputs.
