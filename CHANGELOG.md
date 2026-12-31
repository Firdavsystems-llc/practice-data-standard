# Changelog

## 1.1.0 - 2026-12-31

The kit now runs from delivered files to the refreshed report in one go. No
definition, threshold or measure changed, and the Gold tables built from
the sample are the same as in 1.0.1.

- `tools/install_in_fabric.ipynb`: installs everything in a workspace, without
  a Git connection. Run it again to upgrade.
- `pl_refresh`: a pipeline that runs everything in order and stops at the
  first failure.
- `nb_00_land`: files are dropped in an inbox and moved to landing once the
  set is complete. One corrected file is enough to repair an extract.
- `nb_04_refresh_model`: the report shows the new load when the run ends. It
  also reconnects the model if a deployment left it on another workspace.
- `nb_setup`: connects the model to `lh_gold` and can load the sample.
- The notebooks find their own workspace and lakehouses, with or without
  lakehouse schemas. `WORKSPACE` is gone, and no lakehouse has to be attached.
- `nb_03` refuses to run on a load that hasn't passed `nb_02`.
- The accounting tests no longer run on old books when an extract comes
  without them.

From 1.0: run `tools/install_in_fabric.ipynb` in the workspace.

## 1.0.1 - 2026-12-31

Fixes only. No definition, threshold or measure changed. The Gold tables
built from the sample are the same as in 1.0.0, except the age band fix below.

- D1: an extract counts as already loaded only if a run on it passed.
  Before, any rerun after a stop failed D1.
- `nb_01`, `nb_02`: the second run in a Fabric workspace no longer fails.
  The load log and `dq_results` are appended to instead of being read back
  and merged, which broke on the pandas version Fabric ships.
- D4: blank keys are caught. Before, only nulls were, and a blank cell in a
  CSV loads as empty text. Line keys and the claim's encounter are checked too.
- D1, D3: a missing or empty file, or a missing column, is now reported as a
  stop. Before, some of these ended in a Python error.
- Gold: with pandas 3, a patient whose age is out of range got an empty age
  band instead of `Unknown`.
- Report: denial write-offs were labelled "Revenue at risk" on the Denials
  page, and the cover described an earlier version of the report.
- Guide (08): lakehouse schemas, attaching `lh_bronze` to `nb_01`, and how to
  rerun after a stop.

## 1.0.0 - 2026-10-18

First public release. Open edition of the Firdavsystems LLC Practice Data
Platform Reference Architecture and Implementation Package v1.1
(23 Sep 2026).

- Documents 01-08: scope and principles, data definitions, measure
  catalogue, data-quality tests D1-D19, DataOps and delivery, security and
  tenancy, assessment baselines B1-B4, implementer guide.
- Synthetic data: seeded generator and a 12-month sample for an invented
  two-site practice, with one month of flattened 837P and 835.
- Fabric items: lakehouses, three Python notebooks (bronze to silver,
  validation, gold), a Direct Lake semantic model in TMDL and a reference
  report in PBIR.
- `tools/run_local.py` to run the notebooks locally.
- Screenshots of the reference report on the sample (`docs/img/`).

Compared with package v1.1:

- `patient.first_seen_date` added (02), so new vs. established doesn't
  depend on how far back Bronze history goes.
- Denials posted as $0 adjustments, and PR amounts kept out of
  `adjustment` (02), written down explicitly.
- D1 repeat check limited to transactional files (04).
- Delivery phases written in the standard's own terms (05).

Known gaps are listed at the end of `docs/08-implementer-guide.md`.
