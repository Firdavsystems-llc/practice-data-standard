# Practice Data Platform Standard (Open Edition)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23458670.svg)](https://doi.org/10.5281/zenodo.23458670)

A written standard, with a working reference kit, for building a data
platform for a small independent medical practice: what the data means,
how each measure is calculated, which tests the data has to pass, and how
the result is assessed. It is meant to be delivered by someone other than
its author.

This is the open edition of the Firdavsystems LLC *Practice Data Platform
Reference Architecture and Implementation Package*, version 1.1.

**This repository contains no real patient data.** Everything under
`synthetic-data/` is generated for an invented practice.

## Choose how to run it

| | [Option A: Python only](#option-a-python-only) | [Option B: Microsoft Fabric](#option-b-microsoft-fabric) |
|---|---|---|
| **Choose it to** | check the method, or try it without an account | see the report, or use it in a practice |
| **You need** | Python, on Windows, macOS or Linux | an empty workspace on a Fabric capacity (a trial is enough) |
| **Takes** | about a minute, mostly installing libraries | about ten minutes, mostly waiting |
| **Loads the files, runs the 19 tests, builds the Gold tables** | yes | yes |
| **Pipeline, semantic model and report** | no | yes |
| **Where the data goes** | stays on your computer | stays in your own tenant |

Both run the same notebook files, so the tests and the numbers are the same.
You don't need A before B.

### Option A: Python only

1. Get the files: **Code > Download ZIP** at the top of this page and unpack
   it, or `git clone https://github.com/Firdavsystems-llc/practice-data-standard`.
2. Open a terminal in that folder and run:

```
pip install -r tools/requirements.txt
python tools/run_local.py
```

You should see all nineteen tests pass and twelve Gold tables written under
`_local/gold/Tables` (Delta format). It uses the invented practice's data.

### Option B: Microsoft Fabric

You need the Admin or Member role in the workspace.

1. Download [`install_in_fabric.ipynb`](https://github.com/Firdavsystems-llc/practice-data-standard/releases/latest/download/install_in_fabric.ipynb).
2. In the workspace: **Import > Notebook > From this computer**.
3. Open the notebook. To see the kit working on the invented practice, set
   `LOAD_SAMPLE = True` at the top. Leave it `False` for real data.
4. **Run all.** It creates the lakehouses, notebooks, pipeline, model and
   report.
5. Run the pipeline `pl_refresh`, then open the report `Practice Overview`.

About ten minutes, most of it waiting. There are no IDs or connections to
fill in.

**With your own files:** put them in `lh_bronze/Files/inbox`, named as in
`synthetic-data/sample`, and run `pl_refresh`. Nothing moves until the set
is complete. If a test fails, the run stops and says why.

**To upgrade** an existing install, set `VERSION` in the notebook to the new
release and run it again. Your data stays; changes you made to the kit's own
notebooks, pipeline, model and report are overwritten.

Dev, Test and Prod workspaces, version history, mapping a vendor's export and
going live are in the [implementer guide](docs/08-implementer-guide.md).

## Who it's for

Practices with fewer than 20 clinicians, and whoever builds their data
platform:

- the practice's own IT contractor
- a regional extension center or practice support organization
- a management services organization working with several practices
- any data engineer who knows Microsoft Fabric and Power BI

None of them need us to use it. Two deployments that follow it measure the
same things the same way, so their baselines can be compared.

## What's here

| | |
|---|---|
| `docs/01-scope-and-principles.md` | scope, principles, target environment |
| `docs/02-data-definitions.md` | conformed entities, fields, keys, code sets |
| `docs/03-measure-catalogue.md` | every standard measure: definition, grain, source fields |
| `docs/04-data-quality-tests.md` | tests D1-D19, thresholds, stop / warn |
| `docs/05-dataops-and-delivery.md` | delivery phases, environments, versioning, refresh, handover |
| `docs/06-security-and-tenancy.md` | practice-owned tenant, controls |
| `docs/07-assessment-baselines.md` | baselines B1-B4 and how each is measured |
| `docs/08-implementer-guide.md` | step by step, plus known gaps |
| `synthetic-data/` | seeded generator and a 12-month sample (PM export, accounting, flattened 837P/835) |
| `fabric/` | a pipeline and its notebooks, three lakehouses, a Direct Lake semantic model (TMDL) and a reference report (PBIR) |
| `tools/run_local.py` | runs the notebooks on your machine against the sample |
| `tools/install_in_fabric.ipynb` | installs the kit in a Fabric workspace |

## How it fits together

```
PM/EHR export ─┐
accounting ────┴─> inbox ──nb_00──> lh_bronze ──nb_01──> lh_silver ──nb_02──> (tests pass?) ──nb_03──> lh_gold ──nb_04──> report
                                    as received          conformed            D1..D19                  star schema        Direct Lake

                   pl_refresh runs nb_00 to nb_04 and stops at the first failure
```

Everything runs inside the practice's own Microsoft tenant.

## What the report looks like

The reference report on the synthetic sample, rendered in Power BI
from the Gold tables that `tools/run_local.py` builds. All names and
numbers are invented.

![Overview](docs/img/report-01-overview.png)

Other pages: [volume and access](docs/img/report-02-volume-and-access.png) ·
[scheduling](docs/img/report-03-scheduling.png) ·
[revenue](docs/img/report-04-revenue.png) ·
[payers](docs/img/report-05-payers.png) ·
[collections and A/R](docs/img/report-06-collections-and-ar.png) ·
[denials](docs/img/report-07-denials.png)

## What it is not

- Not an EHR, and not a replacement for any part of one.
- Not a hosted service. Nothing here runs anywhere except in the practice's
  tenant (or on your laptop, with synthetic data).
- Not a certified product, and not a compliance determination. See `docs/06`.
- Not vendor-specific. Inputs follow public formats (X12, CMS code sets);
  a vendor's export is mapped onto them.

## Status

Version 1.1. The documents are complete; the reference kit has gaps that
are listed at the end of `docs/08` (no connection to a source system,
no RLS roles yet, full reload rather than incremental). The report is for reference.

## Citing

See `CITATION.cff`, or cite the archived release: Erkinov, F. (2026). *Practice Data Platform Standard, Open Edition* (v1.1.0). Firdavsystems LLC. https://doi.org/10.5281/zenodo.23458670

## License

Documents (`docs/`, this README): CC BY 4.0, see `LICENSE-docs`.
Code, notebooks, model and report definitions, generator: Apache-2.0, see `LICENSE`.
