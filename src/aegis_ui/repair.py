"""Local reviewer for the bundled SQL repair fixture."""
from html import escape
from pathlib import Path
import subprocess
from uuid import uuid4

import streamlit as st

from aegis_agent import sql_repair_demo as repair

st.set_page_config(page_title="AegisLake · SQL review", layout="wide")
st.markdown("""<style>
.block-container{max-width:1120px;padding-top:4rem;padding-bottom:1.5rem}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"]{gap:0.65rem}
[data-testid="stMain"] h1{font-size:30px;letter-spacing:-.04em;padding:0}
.ticket{margin:12px 0 16px;background:#123a3c;color:white;border-radius:12px;padding:18px 24px;display:flex;
align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.ticket strong{font-size:25px;display:block;font-variant-numeric:tabular-nums}
.ticket span{color:#9fe0d3;font-size:14px;letter-spacing:.03em}
.review{margin:5px 0 12px;border-radius:10px;border:1px solid #c9dcd7;background:white;padding:14px 20px}
.review b{color:#17665b;font-size:14px;letter-spacing:.05em}
.review .sql{padding:10px 0;margin:0;font:16px/1.5 Consolas,monospace;white-space:pre-wrap}
</style>""", unsafe_allow_html=True)
st.caption("AEGISLAKE    /    SQL REVIEW    /    SYNTHETIC PAYMENTS")
st.title("A €100 payment became €10,000")
state = st.session_state
if "directory" not in state:
    state.directory = Path("runs") / "reviews" / uuid4().hex

try:
    if "broken" not in state:
        with st.spinner("Building the original dbt model in a temporary project…"):
            source = (repair.FIXTURE / repair.MODEL).read_text(encoding="utf-8")
            rows, sql = repair.build_model(source)
            if rows != [["card_eur", "EUR", 1000000], repair.EXPECTED[1]]:
                raise ValueError("This fixture did not reproduce the expected error.")
            state.broken = rows
    ticket = state.get("ticket")
    applied = ticket and ticket["status"] == "APPLIED"
    amount = ticket["applied"][0][2] if applied else state.broken[0][2]
    st.markdown(f"""<div class="ticket">
    <div><span>Expected</span><strong>€100.00</strong></div>
    <div><span>dbt output</span><strong>€{amount / 100:,.2f}</strong></div>
    <div><span>Difference</span><strong>€{(amount - 10000) / 100:,.2f}</strong></div>
    <div><span>Amount check</span><strong>{"Passed" if applied else "Failed"}</strong></div>
    </div>""", unsafe_allow_html=True)
    st.write("The input already stores cents. The EUR branch multiplies the amount by 100 again.")
    if not ticket:
        st.code(repair.BROKEN_EXPRESSION + " as reported_minor", language="sql")
        choice = st.radio("Proposal source", ["Fixture rule", "Local LLM"], horizontal=True)
        st.caption("Local LLM requires llama-server on port 18691. Only the bundled example is used.")
        if st.button("Generate patch", type="primary"):
            with st.spinner("Tracing compiled SQL, preparing the change and testing a shadow copy…"):
                state.ticket = repair.prepare(state.directory, local_model=choice == "Local LLM")
            st.rerun()
    else:
        provider = escape(ticket["provider"])
        replacement = escape(ticket["candidate"].split("currency,")[-1].split("from")[0].strip())
        st.markdown(f"""<div class="review"><b>{provider} &nbsp; / &nbsp; payment_amounts.sql</b>
<div class="sql" style="color:#a04018">− {repair.BROKEN_EXPRESSION} as reported_minor</div>
<div class="sql" style="color:#006b52">+ {replacement}</div></div>""", unsafe_allow_html=True)
        st.markdown("**Shadow build passed** &nbsp; · &nbsp; EUR corrected to €100.00 &nbsp; · &nbsp; JPY unchanged at ¥10,000")
        with st.expander("Inspect lineage and model response"):
            st.write("payment_input.amount_minor → payment_amounts.reported_minor")
            st.code(ticket["model_response"] or "Fixture rule", language="sql")
        if ticket["status"] == "PENDING":
            st.write("**Waiting for review.** Approval rebuilds this example in isolation. The payment warehouse stays untouched.")
            with st.form("decision"):
                name, yes, no = st.columns([2, 1, 1], vertical_alignment="bottom")
                reviewer = name.text_input("Reviewer", placeholder="Name for this demo receipt")
                approve = yes.form_submit_button("Approve and rebuild", type="primary", width="stretch")
                reject = no.form_submit_button("Reject", width="stretch")
                if approve or reject:
                    with st.spinner("Recording the decision…"):
                        state.ticket = repair.review(state.directory, "approve" if approve else "reject",
                                                     reviewer.strip(), ticket["proposal_id"])
                    st.rerun()
        else:
            if applied:
                st.success("Approved and rebuilt. Both rows match the shadow result.")
            else:
                st.warning("Rejected. The proposed change was not applied.")
            st.caption(f"Reviewed by {ticket['reviewer']} · {ticket['decided_at']} · {state.directory}/review.sqlite")
            if st.button("Start a new review"):
                state.clear()
                st.rerun()
except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
    st.error(f"Review stopped. Check the local setup and retry. {str(error)[:250]}")
