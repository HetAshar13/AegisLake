# Review a SQL repair

The demo starts with a dbt model that multiplies an already-normalized EUR amount by 100. The source reports 10,000 cents (€100). The broken model reports 1,000,000 cents (€10,000). A JPY payment acts as the comparison row.

| Fixture row | Before (minor units) | Shadow build | After approval |
| --- | ---: | ---: | ---: |
| EUR payment | 1,000,000 | 10,000 | 10,000 |
| JPY payment | 10,000 | 10,000 | 10,000 |

```mermaid
flowchart TD
    A["Build the broken dbt model"] --> B["Trace reported_minor through compiled SQL"]
    B --> C["Remove the repeated conversion"]
    C --> D["Build and check a shadow copy"]
    D --> E{"Reviewer decision"}
    E -->|Approve| F["Rebuild the demo and save the verified result"]
    E -->|Reject| G["Save the decision and stop"]
```

## Review in Streamlit

This is a separate synthetic SQL incident. The dbt build completes, but its output fails a value check. It has no connection to a live payment outage. Install the pinned requirements with Python 3.12, set `PYTHONPATH` to `src` and launch from the repository root.

```bash
python -m streamlit run src/aegis_ui/repair.py --server.address 127.0.0.1
```

**Fixture rule** works without a model. For **Local LLM**, use [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) with the [Qwen2.5 Coder 0.5B Instruct Q4_K_M weights](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/tree/ebb2015119c907b064c512bf053e945850b5875f) and run this in another terminal. Adjust the model path to your copy.

```bash
llama-server -m qwen2.5-coder-0.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 18691 -t 3 -c 2048 -np 1 --alias Qwen2.5-Coder-0.5B-Instruct --no-webui
```

1. Select **Local LLM** and **Generate patch**. The app checks the known failure and traces the compiled expression. The [prompt](../src/aegis_agent/local_proposal.py) describes the known unit error and asks for one input column. This is a narrow repair task. The model does not diagnose arbitrary pipeline failures.
2. Only a single allowed column, optionally preceded by SELECT, can enter the template. The app never submits raw generated SQL to dbt. Unexpected output stops the review. A wrong column must fail the shadow check. There is no silent fallback to the rule.
3. Inspect the diff and response. Supply a demo reviewer name. **Reject** ends the run without applying anything. **Approve and rebuild** verifies a fresh isolated copy and saves a local receipt under `runs/reviews`. The name is a demo label with no authentication. No production table or repository file is patched.

## Run the demo

From the repository root, use Python 3.12 and install the pinned [dependencies](../requirements.txt). This demo runs with the bundled dbt project and DuckDB. The proposal comes from a deterministic rule for this fixture.

```bash
export PYTHONPATH=src
python -m aegis_agent.sql_repair_demo prepare runs/sql-review
```

In PowerShell set `$env:PYTHONPATH = "src"`. Choose a fresh directory for every proposal. The command prints the column lineage from the compiled model, the SQL diff, the before and shadow rows, and the proposal ID.

For a change you accept, replace `PASTE_PROPOSAL_ID` with the printed value.

```bash
python -m aegis_agent.sql_repair_demo approve runs/sql-review --reviewer "Demo reviewer" --proposal PASTE_PROPOSAL_ID
python -m aegis_agent.sql_repair_demo status runs/sql-review
```

To try rejection, prepare a second directory and use `reject` with that directory and its proposal ID. The receipt records a rejection without an applied result.

## What the checks cover

- SQLglot traces `reported_minor` to `payment_input.amount_minor` in the SQL emitted by dbt. The change removes the repeated conversion from the disposable model.
- The shadow build must fix the EUR row and preserve the JPY row. The proposal ID binds the SQL and project files to the reviewed change.
- Approval runs dbt again in a fresh temporary project and checks both rows before committing the decision and rebuilt result to `review.sqlite`. A repeat approval by the same reviewer returns the first receipt. Rejection closes the review.
- The fixture, build and reviewer name are for a local demonstration. The receipt is a local record. The payment-replay warehouse is outside this demo.

[dbt model](../fixtures/sql_repair/models/payment_amounts.sql) · [Review workflow](../src/aegis_agent/sql_repair_demo.py) · [Tests](../tests/test_sql_repair_demo.py)
