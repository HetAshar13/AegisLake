"""Analyst view for the generated card reconciliation warehouse."""

import os
from decimal import Decimal
from html import escape
import pandas as pd
from pathlib import Path

import duckdb
import streamlit as st

st.set_page_config(page_title="AegisLake", layout="wide")
st.markdown(
    """<style>
.block-container{max-width:1180px;padding-top:3rem;padding-bottom:2rem}
[data-testid="stMain"] h1{font-size:2rem;letter-spacing:-.04em;padding-bottom:0}
[data-testid="stMain"] h3{font-size:1.13rem}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"]{gap:.65rem}
.audit{display:grid;grid-template-columns:1.1fr 1fr;gap:14px;font-variant-numeric:tabular-nums;margin:6px 0}
.audit section{border:1px solid #cadbd7;background:#fff;color:#12383a;border-radius:14px;padding:20px 24px}
.audit header,.audit .leg{display:flex;justify-content:space-between;align-items:center;gap:12px}
.audit header{font-size:17px;font-weight:650;margin-bottom:8px}
.audit small{font-size:14px;color:#516c6b;font-weight:400}
.audit .leg{border-top:1px solid #dfe7e4;padding:12px 0;flex-wrap:wrap}
.audit .leg b{font-size:20px}
.audit .flag{color:#a44314}
.audit .total{font-size:32px;line-height:1.2;font-weight:700;letter-spacing:-.8px;margin:12px 0 16px}
@media(max-width:740px){.audit{grid-template-columns:1fr}.audit section{padding:14px}}
</style>""",
    unsafe_allow_html=True,
)
st.title("AegisLake")
st.caption("Synthetic card payments   /   Three-way reconciliation   /   Gross amounts before fees")
warehouse = Path(os.environ.get("AEGIS_WAREHOUSE", "runs/card-demo/aegislake.duckdb"))
stages = {"Original": "01_original", "Duplicate": "02_replay", "Correction": "03_correction"}
replay = Path(os.environ.get("AEGIS_REPLAY", "runs/card-replay"))
paths = {label: replay / folder / "aegislake.duckdb" for label, folder in stages.items()}
picker, step = st.columns(2)
stage = None
if "AEGIS_WAREHOUSE" not in os.environ and ("AEGIS_REPLAY" in os.environ or not warehouse.exists()):
    if all(path.is_file() for path in paths.values()):
        stage = step.radio("Delivery", list(stages), horizontal=True)
        warehouse = paths[stage]
    elif "AEGIS_REPLAY" in os.environ:
        st.error("Incomplete replay directory. All three demo warehouses are required.")
        st.stop()
if not warehouse.is_file():
    st.info("Build the card demo warehouse to view case assessments. See the README for the build command.")
    st.code("python scripts/verify_card_replay.py --output runs/card-replay", language="bash")
    st.stop()

try:
    with duckdb.connect(str(warehouse), read_only=True) as db:
        digits = dict(db.execute("select currency_code, currency_exponent from dim_currencies").fetchall())
        cases = db.execute("""
            select r.*, coalesce(m.merchant_name, '') as merchant_name
            from fact_reconciliation_breaks r
            left join fact_card_authorizations a using (authorization_id)
            left join dim_merchants m on a.merchant_key = m.merchant_key
            order by r.is_actionable_break desc, r.authorization_id
        """).df()
        quarantine = db.execute("select * from stg_quarantine order by source, event_id").df()
except duckdb.Error:
    st.error("This warehouse is unavailable or its build is incomplete. Select a completed demo run.")
    st.stop()

if cases.empty:
    st.info("This run has no reconciliation cases.")
    st.stop()

matched = cases["reconciliation_status"].eq("MATCHED")
actionable = cases["is_actionable_break"]
assessed = cases[matched | actionable]
pending = cases["reconciliation_status"].eq("PENDING")
rate = f"{matched.sum() / len(assessed):.1%}" if len(assessed) else "Unavailable"


def money(amount, currency):
    if pd.isna(amount) or pd.isna(currency) or currency not in digits:
        return "Unavailable"
    exponent = digits[currency]
    unit = {"EUR": "€", "GBP": "£", "JPY": "¥", "USD": "$"}.get(currency, currency + " ")
    value = Decimal(abs(int(amount))).scaleb(-exponent)
    return ("−" if amount < 0 else "") + unit + f"{value:,.{exponent}f}"


ids = sorted(cases["authorization_id"].tolist())
requested = st.query_params.get("case", "card_ledger_short")
selected = picker.selectbox(
    "Inspect a case", ids, index=ids.index(requested) if requested in ids else 0, key="inspection"
)
case = cases.loc[cases["authorization_id"].eq(selected)].iloc[0]
status = case["reconciliation_status"]
first = money(case["discrepancy_amount_minor"], case["settled_currency"])
second = money(case["ledger_discrepancy_minor"], case["ledger_currency"])
titles = {
    "MATCHED": "All three amounts agree",
    "PENDING": "Waiting for settlement",
    "BREAK_LEDGER_DIRECTION": "Expected a debit",
    "BREAK_AMOUNT_MISMATCH": "Settlement amount differs",
    "BREAK_LEDGER_AMOUNT_MISMATCH": "Ledger amount differs",
    "BREAK_LEDGER_CURRENCY_MISMATCH": "Ledger currency differs",
    "BREAK_CURRENCY_MISMATCH": "Settlement currency differs",
    "BREAK_UNMATCHED_AUTHORIZATION": "Settlement overdue",
    "BREAK_UNMATCHED_SETTLEMENT": "Authorization absent",
    "BREAK_MISSING_LEDGER": "Ledger posting absent",
    "BREAK_ORPHAN_LEDGER": "Isolated ledger posting",
}
legs = []
details = []
for label, amount, currency, event in [
    ("Authorization", "auth_amount_minor", "auth_currency", "auth_event_id"),
    ("Settlement", "settled_amount_minor", "settled_currency", "settlement_event_id"),
    ("Ledger", "ledger_amount_minor", "ledger_currency", "ledger_event_id"),
]:
    value = money(case[amount], case[currency])
    details.append(
        {"Source": label, "Event ID": case[event], "Amount (minor units)": case[amount], "Currency": case[currency]}
    )
    legs.append(f'<div class="leg">{label}<b>{escape(value)}</b></div>')
flag = "flag" if case["is_actionable_break"] else ""
st.markdown(
    f"""<div class="audit"><section><header>Payment records<small>{escape(case["merchant_name"] or "No registry match")}</small></header>
{"".join(legs)}</section><section><header>Assessment<small>{"Needs review" if flag else status.title()}</small></header>
<div class="total {flag}">{escape(titles.get(status, status))}</div>
<div class="leg">Settlement − authorization <b>{escape(first)}</b></div>
<div class="leg">Ledger − settlement <b>{escape(second)}</b></div></section></div>""",
    unsafe_allow_html=True,
)
if stage:
    st.caption(
        {
            "Original": "Initial assessment before redelivery.",
            "Duplicate": "Same delivery replayed through the original checkpoint.",
            "Correction": "New ledger event for card_ledger_short. The original assessment remains available.",
        }[stage]
    )
if "Unavailable" in (first, second):
    st.info("A difference requires both records in the same currency.")
if not pd.isna(case["merchant_id"]) and not case["merchant_name"]:
    st.warning(f"Merchant ID {case['merchant_id']} was absent from this run's registry.")
st.caption(f"Run {warehouse.parent.name} · Assessed at {cases['reconciled_at'].max()}")
cards = st.columns(4)
cards[0].metric("Match rate among assessed cases", rate)
cards[1].metric("Actionable breaks", int(actionable.sum()))
cards[2].metric("Pending cases", int(pending.sum()))
cards[3].metric("Quarantined records", len(quarantine))

queue, trace, scope, rejected = st.tabs(["Case queue", "Event details", "Match rate denominator", "Quarantine"])
columns = [
    "authorization_id",
    "reconciliation_status",
    "merchant_name",
    "currency",
    "discrepancy_amount_minor",
    "ledger_discrepancy_minor",
]
labels = dict(
    zip(columns, ["Case", "Status", "Merchant", "Currency", "Settlement − auth (minor)", "Ledger − settlement (minor)"])
)
with queue:
    filtered = cases[actionable] if st.toggle("Actionable breaks only", value=True) else cases
    if selected not in filtered["authorization_id"].values:
        st.caption("The filter applies to the queue. The selected case stays open above.")
    st.dataframe(filtered[columns].rename(columns=labels), hide_index=True)
with trace:
    st.subheader(status)
    st.dataframe(details, hide_index=True)
    st.write(f"Checks flagged: {', '.join(case['break_reasons']) or 'None'}")
    st.write("Settlement fee", money(case["fee_minor"], case["settled_currency"]))
    st.write("Ledger entry", case["entry_type"])
with scope:
    st.write(f"{matched.sum()} matched of {len(assessed)} assessed cases. Pending cases are excluded.")
    st.dataframe(assessed[columns].rename(columns=labels), hide_index=True)
with rejected:
    st.dataframe(quarantine, hide_index=True)
