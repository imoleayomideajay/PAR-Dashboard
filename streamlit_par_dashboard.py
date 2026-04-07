
import math
from datetime import date
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Portfolio at Risk Intelligence Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -----------------------------
# Styling
# -----------------------------
st.markdown("""
<style>
    .block-container {padding-top: 1.2rem; padding-bottom: 1rem;}
    .metric-card {
        background: linear-gradient(135deg, rgba(16,24,40,0.05), rgba(79,70,229,0.08));
        border: 1px solid rgba(15,23,42,0.08);
        border-radius: 18px;
        padding: 0.9rem 1rem;
    }
    .tiny-note {
        color: #64748b;
        font-size: 0.85rem;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------
# Data simulation
# -----------------------------
@st.cache_data(show_spinner=False)
def simulate_portfolio(seed: int = 42, n_loans: int = 3200, as_of: str = "2026-03-31"):
    rng = np.random.default_rng(seed)
    as_of_date = pd.Timestamp(as_of)

    cohort_months = pd.period_range("2025-07", "2026-03", freq="M")
    cohort_weights = np.array([0.09, 0.10, 0.11, 0.11, 0.12, 0.12, 0.12, 0.11, 0.12])
    cohort_weights = cohort_weights / cohort_weights.sum()

    products = ["Micro Loan", "SME Loan", "Salary Loan", "Nano Loan"]
    product_probs = [0.46, 0.24, 0.14, 0.16]

    branches = ["Lagos", "Abuja", "Kano", "Ibadan", "Port Harcourt", "Kaduna", "Benin"]
    branch_probs = [0.24, 0.15, 0.10, 0.14, 0.14, 0.10, 0.13]

    channels = ["Branch", "Digital", "Agent", "Partnership"]
    channel_probs = [0.42, 0.29, 0.18, 0.11]

    risk_bands = ["Low", "Medium", "High"]
    risk_probs = [0.41, 0.39, 0.20]

    amounts_by_product = {
        "Micro Loan": (90000, 45000),
        "SME Loan": (450000, 160000),
        "Salary Loan": (210000, 80000),
        "Nano Loan": (45000, 18000),
    }

    product = rng.choice(products, size=n_loans, p=product_probs)
    branch = rng.choice(branches, size=n_loans, p=branch_probs)
    channel = rng.choice(channels, size=n_loans, p=channel_probs)
    risk_band = rng.choice(risk_bands, size=n_loans, p=risk_probs)
    cohort = rng.choice(cohort_months.astype(str), size=n_loans, p=cohort_weights)

    tenor_options = np.array([3, 4, 5, 6, 7, 8, 9])
    tenor_probs = np.array([0.08, 0.11, 0.15, 0.24, 0.16, 0.15, 0.11])

    rows = []
    for i in range(n_loans):
        disb_month = pd.Period(cohort[i], freq="M").to_timestamp()
        tenor = int(rng.choice(tenor_options, p=tenor_probs))
        mean_amt, sd_amt = amounts_by_product[product[i]]
        principal = max(12000, rng.normal(mean_amt, sd_amt))
        principal = round(principal / 1000) * 1000
        score = float(np.clip(
            rng.normal(
                690
                + (25 if risk_band[i] == "Low" else 0)
                - (65 if risk_band[i] == "High" else 0)
                + (18 if channel[i] == "Branch" else 0)
                - (10 if channel[i] == "Digital" else 0),
                48
            ),
            350, 850
        ))
        annual_rate = np.clip(
            rng.normal(
                0.31
                + (0.03 if product[i] == "Nano Loan" else 0)
                + (0.02 if risk_band[i] == "High" else 0)
                - (0.02 if risk_band[i] == "Low" else 0),
                0.025
            ),
            0.18, 0.46
        )

        monthly_principal = principal / tenor

        for inst in range(1, tenor + 1):
            due_date = disb_month + pd.DateOffset(months=inst)
            mob = inst

            if due_date > as_of_date:
                break

            cohort_age = (as_of_date.to_period("M") - disb_month.to_period("M")).n
            recency_factor = max(0, 6 - cohort_age) * 0.008
            product_factor = {"Micro Loan": 0.00, "SME Loan": 0.012, "Salary Loan": -0.012, "Nano Loan": 0.02}[product[i]]
            risk_factor = {"Low": -0.045, "Medium": 0.0, "High": 0.085}[risk_band[i]]
            channel_factor = {"Branch": -0.006, "Digital": 0.014, "Agent": 0.008, "Partnership": 0.002}[channel[i]]
            mob_factor = 0.012 * max(mob - 2, 0)

            p_delinquent = np.clip(0.06 + recency_factor + product_factor + risk_factor + channel_factor + mob_factor, 0.02, 0.62)
            delinquent = rng.random() < p_delinquent

            if delinquent:
                dpd = int(np.clip(rng.gamma(shape=2.3 + 0.15 * mob, scale=11), 1, 170))
                paid_ratio = np.clip(rng.normal(0.32, 0.26), 0.0, 0.95)
            else:
                dpd = 0
                paid_ratio = np.clip(rng.normal(0.98, 0.06), 0.85, 1.0)

            outstanding_principal = round(monthly_principal * (1 - paid_ratio), 2)
            arrears_bucket = (
                "Current" if dpd == 0 else
                "1-30 DPD" if dpd <= 30 else
                "31-90 DPD" if dpd <= 90 else
                "90+ DPD"
            )

            rows.append({
                "loan_id": f"LN{i+1:06d}",
                "cohort_month": disb_month.strftime("%Y-%m"),
                "cohort_date": disb_month,
                "product": product[i],
                "branch": branch[i],
                "channel": channel[i],
                "risk_band": risk_band[i],
                "credit_score": round(score),
                "annual_rate": annual_rate,
                "principal": float(principal),
                "tenor": tenor,
                "installment_no": inst,
                "mob": mob,
                "due_date": due_date,
                "as_of_date": as_of_date,
                "dpd": dpd,
                "overdue_amount": max(0.0, outstanding_principal if dpd > 0 else 0.0),
                "par_gt_1_amt": max(0.0, outstanding_principal if dpd > 1 else 0.0),
                "par_gt_30_amt": max(0.0, outstanding_principal if dpd > 30 else 0.0),
                "par_gt_90_amt": max(0.0, outstanding_principal if dpd > 90 else 0.0),
                "par_gt_1_flag": int(dpd > 1),
                "par_gt_30_flag": int(dpd > 30),
                "par_gt_90_flag": int(dpd > 90),
                "arrears_bucket": arrears_bucket,
            })

    df = pd.DataFrame(rows)
    df["cohort_label"] = pd.to_datetime(df["cohort_date"]).dt.strftime("%b-%y")
    return df


def format_currency(x: float) -> str:
    return f"₦{x:,.0f}"


def kpi_card(title: str, value: str, help_text: str):
    st.markdown('<div class="metric-card">', unsafe_allow_html=True)
    st.metric(title, value)
    st.markdown(f'<div class="tiny-note">{help_text}</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)


def apply_filters(df: pd.DataFrame):
    st.sidebar.header("Portfolio Filters")
    seed = st.sidebar.number_input("Simulation seed", min_value=1, max_value=9999, value=42, step=1)
    as_of = st.sidebar.date_input("As-of date", value=date(2026, 3, 31))
    size = st.sidebar.slider("Number of simulated loans", min_value=800, max_value=8000, value=3200, step=200)

    data = simulate_portfolio(seed=seed, n_loans=size, as_of=str(as_of))

    selected_products = st.sidebar.multiselect("Product", sorted(data["product"].unique()), default=sorted(data["product"].unique()))
    selected_branches = st.sidebar.multiselect("Branch", sorted(data["branch"].unique()), default=sorted(data["branch"].unique()))
    selected_channels = st.sidebar.multiselect("Channel", sorted(data["channel"].unique()), default=sorted(data["channel"].unique()))
    selected_risk = st.sidebar.multiselect("Risk band", sorted(data["risk_band"].unique()), default=sorted(data["risk_band"].unique()))
    score_range = st.sidebar.slider(
        "Credit score range",
        int(data["credit_score"].min()),
        int(data["credit_score"].max()),
        (int(data["credit_score"].min()), int(data["credit_score"].max()))
    )

    filtered = data[
        data["product"].isin(selected_products)
        & data["branch"].isin(selected_branches)
        & data["channel"].isin(selected_channels)
        & data["risk_band"].isin(selected_risk)
        & data["credit_score"].between(score_range[0], score_range[1])
    ].copy()

    return filtered, data


# -----------------------------
# App
# -----------------------------
st.title("📊 Portfolio at Risk Intelligence Dashboard")
st.caption("A polished Streamlit prototype using simulated loan-book data, vintage delinquency analysis, and executive-ready credit risk views.")

filtered_df, base_df = apply_filters(pd.DataFrame())

if filtered_df.empty:
    st.warning("No records match the selected filters. Adjust the sidebar selections.")
    st.stop()

loan_level = (
    filtered_df
    .sort_values(["loan_id", "installment_no"])
    .groupby("loan_id", as_index=False)
    .agg(
        cohort_label=("cohort_label", "first"),
        cohort_date=("cohort_date", "first"),
        product=("product", "first"),
        branch=("branch", "first"),
        channel=("channel", "first"),
        risk_band=("risk_band", "first"),
        credit_score=("credit_score", "first"),
        principal=("principal", "first"),
        tenor=("tenor", "first"),
        max_dpd=("dpd", "max"),
        current_overdue_amount=("overdue_amount", "sum"),
        par_gt_1=("par_gt_1_flag", "max"),
        par_gt_30=("par_gt_30_flag", "max"),
        par_gt_90=("par_gt_90_flag", "max"),
    )
)

total_loans = int(loan_level["loan_id"].nunique())
total_exposure = float(loan_level["principal"].sum())
total_overdue = float(loan_level["current_overdue_amount"].sum())
par1_rate = 100 * loan_level["par_gt_1"].mean()
par30_rate = 100 * loan_level["par_gt_30"].mean()
par90_rate = 100 * loan_level["par_gt_90"].mean()
avg_score = loan_level["credit_score"].mean()

c1, c2, c3, c4, c5, c6 = st.columns(6)
with c1:
    kpi_card("Loans", f"{total_loans:,}", "Unique simulated accounts in current selection.")
with c2:
    kpi_card("Gross Exposure", format_currency(total_exposure), "Original principal booked across filtered loans.")
with c3:
    kpi_card("Outstanding Arrears", format_currency(total_overdue), "Current overdue principal still outstanding at the as-of date.")
with c4:
    kpi_card("PAR > 1", f"{par1_rate:,.1f}%", "Share of loans with delinquency greater than 1 day.")
with c5:
    kpi_card("PAR > 30", f"{par30_rate:,.1f}%", "Share of loans with delinquency greater than 30 days.")
with c6:
    kpi_card("Avg. Score", f"{avg_score:,.0f}", "Average simulated credit score.")

st.markdown("")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Executive Overview",
    "Vintage Analysis",
    "Segmentation",
    "Loan Tape",
    "Method Notes"
])

with tab1:
    left, right = st.columns([1.2, 1.0])

    with left:
        cohort_summary = (
            loan_level.groupby(["cohort_date", "cohort_label"], as_index=False)
            .agg(
                loans=("loan_id", "nunique"),
                exposure=("principal", "sum"),
                overdue=("current_overdue_amount", "sum"),
                par1=("par_gt_1", "mean"),
                par30=("par_gt_30", "mean"),
                par90=("par_gt_90", "mean"),
            )
            .sort_values("cohort_date")
        )
        for col in ["par1", "par30", "par90"]:
            cohort_summary[col] *= 100

        fig_cohort = go.Figure()
        fig_cohort.add_trace(go.Bar(x=cohort_summary["cohort_label"], y=cohort_summary["exposure"], name="Exposure"))
        fig_cohort.add_trace(go.Scatter(x=cohort_summary["cohort_label"], y=cohort_summary["par30"], name="PAR > 30 (%)", yaxis="y2", mode="lines+markers"))
        fig_cohort.update_layout(
            title="Cohort exposure and PAR > 30 trend",
            yaxis=dict(title="Exposure"),
            yaxis2=dict(title="PAR > 30 (%)", overlaying="y", side="right"),
            legend=dict(orientation="h"),
            margin=dict(l=10, r=10, t=50, b=10),
            height=420
        )
        st.plotly_chart(fig_cohort, use_container_width=True)

    with right:
        arrears = (
            filtered_df.groupby("arrears_bucket", as_index=False)
            .agg(overdue_amount=("overdue_amount", "sum"))
        )
        order = ["Current", "1-30 DPD", "31-90 DPD", "90+ DPD"]
        arrears["arrears_bucket"] = pd.Categorical(arrears["arrears_bucket"], categories=order, ordered=True)
        arrears = arrears.sort_values("arrears_bucket")
        fig_bucket = px.pie(
            arrears,
            names="arrears_bucket",
            values="overdue_amount",
            title="Arrears composition by bucket",
            hole=0.52
        )
        fig_bucket.update_layout(margin=dict(l=10, r=10, t=50, b=10), height=420)
        st.plotly_chart(fig_bucket, use_container_width=True)

    s1, s2 = st.columns(2)
    with s1:
        seg = (
            loan_level.groupby("product", as_index=False)
            .agg(
                loans=("loan_id", "nunique"),
                par30=("par_gt_30", "mean"),
                exposure=("principal", "sum")
            )
        )
        seg["par30"] *= 100
        fig_prod = px.bar(seg, x="product", y="par30", hover_data=["loans", "exposure"], title="PAR > 30 by product")
        fig_prod.update_layout(height=360, margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(fig_prod, use_container_width=True)

    with s2:
        risk = (
            loan_level.groupby("risk_band", as_index=False)
            .agg(
                loans=("loan_id", "nunique"),
                par90=("par_gt_90", "mean"),
                overdue=("current_overdue_amount", "sum")
            )
        )
        risk["par90"] *= 100
        fig_risk = px.bar(risk, x="risk_band", y="par90", hover_data=["loans", "overdue"], title="PAR > 90 by risk band")
        fig_risk.update_layout(height=360, margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(fig_risk, use_container_width=True)

with tab2:
    vintage_mode = st.radio("Vintage metric", ["PAR by amount", "PAR by number"], horizontal=True)

    vintage = (
        filtered_df.groupby(["cohort_label", "cohort_date", "mob"], as_index=False)
        .agg(
            principal=("principal", "sum"),
            par1_amt=("par_gt_1_amt", "sum"),
            par30_amt=("par_gt_30_amt", "sum"),
            par90_amt=("par_gt_90_amt", "sum"),
            loans=("loan_id", "nunique"),
            par1_num=("par_gt_1_flag", "sum"),
            par30_num=("par_gt_30_flag", "sum"),
            par90_num=("par_gt_90_flag", "sum"),
        )
        .sort_values(["cohort_date", "mob"])
    )

    if vintage_mode == "PAR by amount":
        vintage["PAR > 1"] = 100 * vintage["par1_amt"] / vintage["principal"].replace(0, np.nan)
        vintage["PAR > 30"] = 100 * vintage["par30_amt"] / vintage["principal"].replace(0, np.nan)
        vintage["PAR > 90"] = 100 * vintage["par90_amt"] / vintage["principal"].replace(0, np.nan)
    else:
        vintage["PAR > 1"] = 100 * vintage["par1_num"] / vintage["loans"].replace(0, np.nan)
        vintage["PAR > 30"] = 100 * vintage["par30_num"] / vintage["loans"].replace(0, np.nan)
        vintage["PAR > 90"] = 100 * vintage["par90_num"] / vintage["loans"].replace(0, np.nan)

    curve_metric = st.selectbox("Curve displayed", ["PAR > 1", "PAR > 30", "PAR > 90"], index=1)

    fig_vintage = px.line(
        vintage,
        x="mob",
        y=curve_metric,
        color="cohort_label",
        markers=True,
        title=f"Vintage curves: {curve_metric} ({vintage_mode.lower()})",
    )
    fig_vintage.update_layout(height=470, margin=dict(l=10, r=10, t=60, b=10))
    st.plotly_chart(fig_vintage, use_container_width=True)

    heat = vintage.pivot_table(index="cohort_label", columns="mob", values=curve_metric, aggfunc="mean").sort_index()
    fig_heat = px.imshow(
        heat,
        aspect="auto",
        text_auto=".1f",
        title=f"Heatmap: {curve_metric} by cohort and month on book"
    )
    fig_heat.update_layout(height=480, margin=dict(l=10, r=10, t=60, b=10))
    st.plotly_chart(fig_heat, use_container_width=True)

    st.dataframe(
        heat.style.format("{:.1f}"),
        use_container_width=True,
        height=320
    )

with tab3:
    a, b = st.columns(2)

    with a:
        branch_prod = (
            loan_level.groupby(["branch", "product"], as_index=False)
            .agg(
                exposure=("principal", "sum"),
                par30=("par_gt_30", "mean")
            )
        )
        branch_prod["par30"] *= 100
        fig_bp = px.scatter(
            branch_prod,
            x="exposure",
            y="par30",
            size="exposure",
            color="product",
            hover_name="branch",
            title="Branch-product risk map",
        )
        fig_bp.update_layout(height=430, margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(fig_bp, use_container_width=True)

    with b:
        channel_score = (
            loan_level.groupby("channel", as_index=False)
            .agg(
                avg_score=("credit_score", "mean"),
                par30=("par_gt_30", "mean"),
                loans=("loan_id", "nunique"),
            )
        )
        channel_score["par30"] *= 100
        fig_cs = px.bar(
            channel_score,
            x="channel",
            y="avg_score",
            hover_data=["loans", "par30"],
            title="Channel score quality with risk context"
        )
        fig_cs.update_layout(height=430, margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(fig_cs, use_container_width=True)

    bucket_table = (
        loan_level.groupby(["product", "risk_band"], as_index=False)
        .agg(
            loans=("loan_id", "nunique"),
            exposure=("principal", "sum"),
            par1=("par_gt_1", "mean"),
            par30=("par_gt_30", "mean"),
            par90=("par_gt_90", "mean"),
            avg_score=("credit_score", "mean"),
        )
    )
    for col in ["par1", "par30", "par90"]:
        bucket_table[col] *= 100

    st.subheader("Risk segmentation table")
    st.dataframe(
        bucket_table.style.format({
            "exposure": "₦{:,.0f}",
            "par1": "{:.1f}%",
            "par30": "{:.1f}%",
            "par90": "{:.1f}%",
            "avg_score": "{:.0f}",
        }),
        use_container_width=True,
        height=360
    )

with tab4:
    st.subheader("Detailed loan tape")
    display = loan_level.copy()
    display["principal"] = display["principal"].round(0)
    display["current_overdue_amount"] = display["current_overdue_amount"].round(0)

    search = st.text_input("Search loan ID")
    if search:
        display = display[display["loan_id"].str.contains(search.strip().upper(), na=False)]

    st.dataframe(
        display.sort_values(["cohort_date", "loan_id"]).style.format({
            "principal": "₦{:,.0f}",
            "current_overdue_amount": "₦{:,.0f}",
            "credit_score": "{:.0f}",
        }),
        use_container_width=True,
        height=460
    )

    csv = display.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download filtered loan tape as CSV",
        data=csv,
        file_name="simulated_portfolio_loan_tape.csv",
        mime="text/csv"
    )

with tab5:
    st.markdown("""
    ### What this dashboard demonstrates

    This prototype is built on **simulated microfinance-style portfolio data** and is intended to look and behave like a production credit risk monitoring tool.

    **Included views**
    - Executive KPIs for portfolio size, exposure, arrears, and delinquency.
    - Vintage curves by **month on book (MOB)**.
    - PAR views for **>1, >30, and >90 days past due**.
    - Risk segmentation across product, branch, channel, and risk band.
    - A downloadable loan tape for downstream analysis.

    **Simulation logic**
    - Loans are assigned to origination cohorts between **Jul-2025 and Mar-2026**.
    - Delinquency behaviour varies by **risk band, product, channel, and MOB**.
    - Overdue balances are used to generate amount-based PAR views.
    - Distinct delinquent accounts drive the number-based PAR views.

    **How to adapt this for your bank**
    1. Replace the simulated dataset with your SQL extract.
    2. Keep the same app structure, tabs, and KPIs.
    3. Add branch targets, monthly refresh logic, and exception triggers.
    4. Connect the final app to your SQL Server pipeline or scheduled exports.
    """)

    st.info("This app is intentionally designed as an executive-ready prototype: clean layout, modern charting, strong segmentation, and risk-storytelling visuals.")
