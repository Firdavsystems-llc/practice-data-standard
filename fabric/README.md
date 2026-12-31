# fabric/

Fabric items in the layout Fabric Git integration uses.
`tools/install_in_fabric.ipynb` puts them in a workspace.

| Item | What |
|---|---|
| `lh_bronze.Lakehouse`, `lh_silver.Lakehouse`, `lh_gold.Lakehouse` | the three layers (empty definitions; Fabric creates the storage) |
| `pl_refresh.DataPipeline` | runs `nb_00` to `nb_04` in order and stops at the first failure |
| `nb_setup.Notebook` | run in each workspace after an install or a deployment: makes the inbox, connects the model, loads the sample if asked |
| `nb_00_land.Notebook` | moves a complete set of files from the inbox to landing |
| `nb_01_bronze_to_silver.Notebook` | loads one extract into Silver |
| `nb_02_validate.Notebook` | tests D1-D19, writes `dq_results`, stops on failure |
| `nb_03_build_gold.Notebook` | star schema for the model; only runs on a load that passed `nb_02` |
| `nb_04_refresh_model.Notebook` | brings the model up to date with Gold |
| `Practice Model.SemanticModel` | Direct Lake model over `lh_gold`, TMDL |
| `Practice Overview.Report` | reference report, PBIR |

The notebooks are Python (not PySpark) notebooks. `nb_00` to `nb_03` also
run locally: `python tools/run_local.py`.

The model won't open until `nb_setup` has connected it to your own
`lh_gold`. See `docs/08-implementer-guide.md`, step 2.

Gold tables the model reads: `dim_date`, `dim_provider`, `dim_location`,
`dim_payer_plan`, `dim_procedure`, `dim_patient`, `dim_denial_reason`,
`fact_claim_line`, `fact_encounter`, `fact_appointment`. Also built but not
in the model: `fact_payment` (cash by posting date) and `fact_expense`.
