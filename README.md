# AegisLake

AegisLake is a local payment reconciliation lakehouse built with PySpark,
Delta Lake, dbt and DuckDB. It replays corrections to source records and
demonstrates a human-reviewed repair for a broken dbt transformation.

**Why was a €100 payment flagged? · 54 seconds**　·　[Watch the local LLM patch review · 36 seconds](#user-content-the-sql-calculation-looks-wrong)

The full €100 settled, but the ledger recorded €99.90. Follow the ten-cent gap through a duplicate and a correction, then reopen the original assessment.

https://github.com/user-attachments/assets/966c302f-efd1-46be-b158-bdee4cf40031

[Reproduce this replay](#user-content-reproduce-the-54-second-replay) · [Download MP4](https://raw.githubusercontent.com/HetAshar13/AegisLake/main/docs/images/aegislake.mp4) · [Inspect the original](docs/images/original.png) · [Inspect the correction](docs/images/correction.png) · [CI checks](https://github.com/HetAshar13/AegisLake/actions/workflows/ci.yml) · [Architecture](ARCHITECTURE.md) · [Payment contract](docs/card-reconciliation.md) · [Run the SQL repair](docs/sql-repair.md) · [Execution checkpoints](EXECUTION_STATE.md)

```mermaid
flowchart TD
    A["Authorization, settlement and ledger events"] --> B["Bronze Delta: raw deliveries and replay checkpoint"]
    B --> C["Silver Delta: version selection, Spark reconciliation and quarantine"]
    C --> D["Gold: dbt facts and dimensions in DuckDB"]
    D --> E["Streamlit case queue"]
```

## The ledger is ten cents short

In the synthetic case `card_ledger_short`, both the authorization and settlement are €100.00. The ledger is the record that disagrees.

| Delivery | Ledger posting | Difference from settlement | Case status |
| --- | ---: | ---: | --- |
| Original | €99.90 | −10 cents | `BREAK_LEDGER_AMOUNT_MISMATCH` |
| Same events redelivered | €99.90 | −10 cents | `BREAK_LEDGER_AMOUNT_MISMATCH` |
| Higher-version ledger event | €100.00 | 0 cents | `MATCHED` |

The replay selects eligible event versions in Python on the driver. Spark
joins the three sources and compares amounts in integer minor units. The [replay verifier](scripts/verify_card_replay.py) restarts from a persistent file-stream checkpoint, checks that the duplicate changes nothing, and checks that the correction changes exactly one case. Each assessment has its own warehouse, so the original result remains inspectable.

The correction moves the match rate from **2/10 to 3/10**. One pending case
stays outside that denominator. The quarantined record is counted separately.
The selector lets you compare the same case across all three deliveries.

[Another payment](docs/images/settlement.png) shows why the app reports
two differences. Settlement is €2.50 below authorization. The ledger agrees
with settlement, so the second difference is zero. When a record is missing
or currencies differ, the corresponding comparison is unavailable.

## Reproduce the 54-second replay

Start at the repository root with Python 3.12, Java 17 and a fresh virtual environment. The first run downloads Spark and DuckDB Delta dependencies. Use a new output directory for each replay. The verifier refuses to overwrite an existing one.

```bash
python -m pip install -r requirements.txt
export PYTHONPATH=src SPARK_LOCAL_IP=127.0.0.1 AEGIS_REPLAY=runs/card-replay
unset AEGIS_WAREHOUSE
python scripts/verify_card_replay.py --output "$AEGIS_REPLAY" && python -m streamlit run src/aegis_ui/app.py
```

<details>
<summary>Windows PowerShell</summary>

Use a working local Spark installation with the Hadoop utilities required on your Windows system.

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
$env:SPARK_LOCAL_IP = "127.0.0.1"
$env:PYSPARK_PYTHON = (Get-Command python).Source
$env:AEGIS_REPLAY = "runs/card-replay"
Remove-Item Env:AEGIS_WAREHOUSE -ErrorAction SilentlyContinue
python scripts/verify_card_replay.py --output $env:AEGIS_REPLAY
if ($LASTEXITCODE -eq 0) { python -m streamlit run src/aegis_ui/app.py }
```

</details>

Select `card_ledger_short`. Switch from **Original** to **Duplicate** to **Correction**. Expect €99.90, €99.90 and €100.00. Return to Original to inspect the first posting. The selector reads three completed builds.

<details>
<summary>Faster alternative · build just the original delivery</summary>

After installation, run these commands in a fresh shell. A single warehouse takes precedence over the replay selector.

```bash
export PYTHONPATH=src SPARK_LOCAL_IP=127.0.0.1
python scripts/run_card_demo.py --output runs/card-demo --expected fixtures/card_demo_expected.json
export AEGIS_WAREHOUSE=runs/card-demo/aegislake.duckdb
python -m streamlit run src/aegis_ui/app.py
```

</details>

## The SQL calculation looks wrong

In the [runnable repair demo](docs/sql-repair.md), a dbt model multiplies an amount that is already in cents by 100. A €100 payment becomes €10,000. SQLglot traces the bad calculation through the compiled model. A shadow build checks the proposed change against two synthetic rows. Approval rebuilds the demo model and stores the decision and verified result in a local SQLite receipt. Rejection closes the review. The default CLI uses a fixture rule. In the [review app](docs/sql-repair.md), a local language model can instead propose the replacement column. The app checks it against both rows before enabling a decision.

**Watch the local model propose a patch · 36 seconds**

https://github.com/user-attachments/assets/d2179d81-af38-430c-bd2f-644fab1b427a

[Download MP4](https://raw.githubusercontent.com/HetAshar13/AegisLake/main/docs/images/AegisLake-SQL-review.mp4) · [Launch the Streamlit review](docs/sql-repair.md#review-in-streamlit)

The clip shows a scripted reviewer approving a local demonstration. Build waits are shortened. The amount check fails after a successful SQL build. The model suggests one column for a known unit error, and dbt verifies both currencies before and after the decision.

With the dependencies installed, run this from the repository root. Choose a
fresh review directory each time.

```bash
export PYTHONPATH=src
review_dir=runs/sql-review
python -m aegis_agent.sql_repair_demo prepare "$review_dir"
```

Review the lineage, SQL diff and shadow output printed by `prepare`. If you
approve the proposal, run:

```bash
proposal=$(python -m aegis_agent.sql_repair_demo status "$review_dir" |
  python -c 'import json, sys; print(json.load(sys.stdin)["proposal_id"])')
python -m aegis_agent.sql_repair_demo approve "$review_dir" --reviewer "Het Ashar" --proposal "$proposal"
```

Receipt excerpt. Amounts are in minor units.

```json
{
  "status": "APPLIED",
  "before": [["card_eur", "EUR", 1000000], ["card_jpy", "JPY", 10000]],
  "shadow": [["card_eur", "EUR", 10000], ["card_jpy", "JPY", 10000]],
  "applied": [["card_eur", "EUR", 10000], ["card_jpy", "JPY", 10000]]
}
```

### Incident graph prototype

This separate graph does not run a shadow build. It reports `NOT_RUN`. The incident prototype investigates a scaling expression in a sample SQL query. SQLglot parses the query and traces the output column `discrepancy_amount_scaled` through `raw_amount * 100` to `stg_silver_authorizations.raw_amount`. The graph passes the example table, column, expression and break payload to a patch generator. Gemini and Hugging Face are optional. The offline fallback supplies a placeholder proposal.

LangGraph pauses at the review step. Approval records the reviewer and a signoff ID in the graph’s in-memory state. Rejection ends the workflow. The [architecture notes](ARCHITECTURE.md#sql-incident-prototype) explain the prototype and its scope. The [graph tests](tests/test_agents.py) exercise both decisions.

## What the pipeline verifies

1. Bronze Delta retains source deliveries, including malformed envelopes and duplicates. The pipeline validates event identity, timestamps, and amounts in integer minor units.
2. The runner selects the current version of each source leg on the driver.
   Spark joins the sources by authorization ID and builds the Silver
   assessments. Silver also stores quarantined input records. Amount
   comparisons require both source legs and a shared currency.
3. dbt reads the active Delta snapshot into DuckDB and builds Gold facts and dimensions. An expected-results fixture checks 11 case outcomes, including mismatches, missing legs, and an overdue settlement.
4. Streamlit reads Gold and quarantine in read-only mode and exposes breaks, source event IDs, and the match-rate denominator.

## Measured batch performance

| Synthetic reconciliation cases | Committed Bronze envelopes | Median wall time | Min–max |
| ---: | ---: | ---: | ---: |
| 1,000 | 2,455 | 19.18 s | 19.08–20.80 s |
| 10,000 | 24,548 | 21.07 s | 20.73–21.34 s |
| 100,000 | 245,455 | 30.29 s | 29.94–30.48 s |

Three measured batches per size on one GitHub-hosted Linux runner, after a warm-up. Each trial starts a new Python process and Spark JVM and uses warm dependency caches. The timer covers reading the fixture, Bronze and Silver Delta writes, the dbt Gold build and tests, and comparison with expected case outcomes. The raw envelope count includes redeliveries and quarantined inputs and was checked independently against the committed Delta snapshot. All nine trials passed the correctness checks.

[Benchmark job and logs](https://github.com/HetAshar13/AegisLake/actions/runs/44449326062/job/135309107892) · [Benchmark JSON and Markdown](https://github.com/HetAshar13/AegisLake/releases/tag/v0.1.0) · [Benchmark and recording runner](scripts/card_release_evidence.py)

The replay covers synthetic, single-capture gross settlements. The [payment contract](docs/card-reconciliation.md) explains the posting convention, timing and event versions. Broker and cloud integrations are experimental.
