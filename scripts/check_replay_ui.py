"""Verify the Streamlit case view against the three actual replay warehouses."""

from pathlib import Path
from streamlit.testing.v1 import AppTest

app = AppTest.from_file(Path(__file__).resolve().parents[1] / "src/aegis_ui/app.py", default_timeout=45).run()
assert not app.exception, app.exception
assert app.selectbox[0].value == "card_ledger_short"
for stage, amount, rate, count in [
    ("Original", 9990, "20.0%", "8"),
    ("Duplicate", 9990, "20.0%", "8"),
    ("Correction", 10000, "30.0%", "7"),
    ("Original", 9990, "20.0%", "8"),
]:
    app.radio[0].set_value(stage).run()
    assert not app.exception, app.exception
    assert [m.value for m in app.metric] == [rate, count, "1", "1"]
    assert app.dataframe[1].value.iloc[2]["Amount (minor units)"] == amount
    assert app.selectbox[0].value == "card_ledger_short"
    app.toggle[0].set_value(not app.toggle[0].value).run()
    assert app.selectbox[0].value == "card_ledger_short"
    app.selectbox[0].select("card_amount_difference").run()
    assert any("−€2.50" in m.value and "€0.00" in m.value for m in app.markdown)
    app.selectbox[0].select("card_ledger_short").run()
    print(stage, amount, rate, count)
