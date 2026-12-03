
import os
from datetime import datetime

import pandas as pd
import plotly.express as px
import requests
import streamlit as st


# ============================================================
# CONFIGURATION
# ============================================================

API_URL = os.getenv(
    "TEXT_TO_SQL_API_URL",
    "http://127.0.0.1:8000",
)

QUERY_ENDPOINT = f"{API_URL}/api/query"
HEALTH_ENDPOINT = f"{API_URL}/api/health"
API_KEY = os.getenv("QUERYIQ_API_KEY", "").strip()

st.set_page_config(
    page_title="QueryIQ | Analytics Agent",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ============================================================
# CUSTOM CSS
# ============================================================

st.markdown(
    """
    <style>

    @import url(
      'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap'
    );

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    .stApp {
        background: #F5F7FB;
    }

    [data-testid="stHeader"] {
        background: transparent;
    }

    [data-testid="stSidebar"] {
        background: #101C32;
        border-right: 1px solid #24344D;
    }

    [data-testid="stSidebar"] * {
        color: #E5EDF8;
    }

    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: #C0CDDF;
    }

    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 1500px;
    }

    .brand {
        font-size: 23px;
        font-weight: 800;
        color: #FFFFFF;
        letter-spacing: 1px;
    }

    .brand-subtitle {
        color: #94A8C4;
        font-size: 11px;
        margin-top: 3px;
        letter-spacing: 1.2px;
    }

    .sidebar-section {
        color: #8FA5C3;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.5px;
        margin-top: 30px;
        margin-bottom: 10px;
    }

    .hero-title {
        color: #17243A;
        font-size: 30px;
        font-weight: 800;
        margin-bottom: 4px;
    }

    .hero-subtitle {
        color: #718096;
        font-size: 14px;
        margin-bottom: 22px;
    }

    .section-heading {
        font-size: 18px;
        font-weight: 700;
        color: #17243A;
        margin-bottom: 12px;
    }

    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E8EDF5;
        border-radius: 13px;
        padding: 19px 20px;
        min-height: 112px;
        box-shadow: 0 2px 8px rgba(20, 40, 75, 0.035);
    }

    .kpi-label {
        font-size: 12px;
        color: #718096;
        font-weight: 600;
        margin-bottom: 10px;
    }

    .kpi-value {
        font-size: 25px;
        font-weight: 800;
        color: #17243A;
    }

    .kpi-description {
        font-size: 11px;
        color: #94A3B8;
        margin-top: 5px;
    }

    .status-success {
        display: inline-block;
        background: #E8F8EF;
        color: #16834A;
        border-radius: 20px;
        padding: 5px 11px;
        font-size: 11px;
        font-weight: 700;
    }

    .query-box {
        background: #FFFFFF;
        border: 1px solid #E4EAF2;
        border-radius: 14px;
        padding: 20px;
        box-shadow: 0 2px 8px rgba(20, 40, 75, 0.035);
    }

    .insight-card {
        background: #FFFFFF;
        border: 1px solid #E8EDF5;
        border-left: 4px solid #2563EB;
        border-radius: 11px;
        padding: 16px 18px;
        min-height: 105px;
        box-shadow: 0 2px 8px rgba(20, 40, 75, 0.025);
    }

    .insight-label {
        color: #718096;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: .5px;
        margin-bottom: 8px;
    }

    .insight-value {
        color: #17243A;
        font-size: 22px;
        font-weight: 800;
    }

    .insight-note {
        color: #718096;
        font-size: 12px;
        margin-top: 5px;
    }

    .footer-text {
        color: #94A3B8;
        font-size: 11px;
        text-align: center;
        padding-top: 25px;
    }

    div[data-testid="stDataFrame"] {
        border: 1px solid #E8EDF5;
        border-radius: 10px;
        overflow: hidden;
    }

    div.stButton > button[kind="primary"] {
        background: #2563EB;
        border: 1px solid #2563EB;
        border-radius: 9px;
        font-weight: 700;
        min-height: 44px;
    }

    div.stButton > button[kind="primary"]:hover {
        background: #1D4ED8;
        border-color: #1D4ED8;
    }

    div[data-testid="stMetric"] {
        background: white;
        border: 1px solid #E8EDF5;
        padding: 15px;
        border-radius: 12px;
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# SESSION STATE
# ============================================================

if "query_history" not in st.session_state:
    st.session_state.query_history = []

if "last_response" not in st.session_state:
    st.session_state.last_response = None

if "question_input" not in st.session_state:
    st.session_state.question_input = ""


def load_sample_question():
    """Copy a sample question only when the selectbox value changes."""
    selected = st.session_state.sample_question_select

    if selected != "Choose a sample question":
        st.session_state.question_input = selected


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def check_api():

    try:
        response = requests.get(
            HEALTH_ENDPOINT,
            timeout=5,
        )

        if response.ok:
            return response.json()

    except requests.RequestException:
        pass

    return None


def prepare_dataframe(results):

    dataframe = pd.DataFrame(
        results.get("rows", [])
    )

    if dataframe.empty:
        return dataframe

    for column in dataframe.columns:

        converted = pd.to_numeric(
            dataframe[column],
            errors="coerce",
        )

        if converted.notna().any():
            dataframe[column] = converted

    return dataframe


def format_number(value):

    if pd.isna(value):
        return "-"

    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"

    if abs(value) >= 1_000:
        return f"{value / 1_000:.2f}K"

    return f"{value:,.0f}"


def kpi_card(label, value, description):

    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-description">{description}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def make_chart(dataframe):

    if dataframe.empty or len(dataframe.columns) < 2:
        st.info("Not enough data to generate a chart.")
        return

    numeric_columns = dataframe.select_dtypes(
        include="number"
    ).columns.tolist()

    if not numeric_columns:
        st.info("No numeric column available for visualization.")
        return

    # --------------------------------------------------------
    # Monthly revenue
    # --------------------------------------------------------

    if "MonthNumber" in dataframe.columns:

        chart_data = dataframe.sort_values(
            "MonthNumber"
        )

        y_column = (
            "TotalRecordedRevenue"
            if "TotalRecordedRevenue" in chart_data.columns
            else numeric_columns[-1]
        )

        figure = px.line(
            chart_data,
            x="MonthName",
            y=y_column,
            markers=True,
            title="Monthly Revenue Trend",
            template="plotly_white",
        )

        figure.update_traces(
            line=dict(width=3),
            marker=dict(size=8),
            hovertemplate="%{x}<br>Revenue: ₹%{y:,.2f}<extra></extra>",
        )

        figure.update_layout(
            xaxis_title="Month",
            yaxis_title="Revenue (₹)",
        )

    # --------------------------------------------------------
    # Orders by status
    # --------------------------------------------------------

    elif "OrderStatus" in dataframe.columns:

        y_column = (
            "TotalOrders"
            if "TotalOrders" in dataframe.columns
            else numeric_columns[-1]
        )

        figure = px.bar(
            dataframe,
            x="OrderStatus",
            y=y_column,
            color="OrderStatus",
            title="Orders by Status",
            template="plotly_white",
            text_auto=True,
        )

        figure.update_layout(
            xaxis_title="Order Status",
            yaxis_title="Number of Orders",
            showlegend=False,
        )

    # --------------------------------------------------------
    # Brand or category revenue
    # --------------------------------------------------------

    else:

        categorical_columns = [
            column
            for column in dataframe.columns
            if column not in numeric_columns
        ]

        if not categorical_columns:
            st.info("No category column available.")
            return

        x_column = categorical_columns[0]
        y_column = numeric_columns[-1]

        chart_data = dataframe.sort_values(
            y_column,
            ascending=True,
        )

        figure = px.bar(
            chart_data,
            x=y_column,
            y=x_column,
            orientation="h",
            title=f"{y_column} by {x_column}",
            template="plotly_white",
            text_auto=True,
        )

        figure.update_layout(
            xaxis_title=y_column,
            yaxis_title="",
        )

    figure.update_layout(
        height=420,
        margin=dict(l=20, r=20, t=65, b=35),
        font=dict(
            family="Inter",
            color="#334155",
        ),
        title_font_size=17,
        title_font_color="#17243A",
        paper_bgcolor="white",
        plot_bgcolor="white",
        hoverlabel=dict(
            bgcolor="white",
            font_size=12,
        ),
    )

    st.plotly_chart(
        figure,
        use_container_width=True,
        config={
            "displaylogo": False,
            "responsive": True,
        },
    )


def format_inr(value):
    """Format a numeric value as Indian rupees."""
    if pd.isna(value):
        return "-"
    return f"₹{value:,.2f}"


def render_business_insights(dataframe):
    """Render data-derived business insights for supported result shapes."""
    st.markdown(
        '<div class="section-heading">Business Insights</div>',
        unsafe_allow_html=True,
    )

    if dataframe.empty:
        st.info("No result rows are available to generate business insights.")
        return

    # Monthly revenue analysis. This is calculated only from the returned
    # result set; it does not issue another query or make another LLM call.
    if "MonthNumber" in dataframe.columns:
        revenue_column = next(
            (
                column
                for column in ["TotalRecordedRevenue", "TotalRevenue", "Revenue"]
                if column in dataframe.columns
            ),
            None,
        )

        if revenue_column is None:
            numeric_columns = dataframe.select_dtypes(include="number").columns.tolist()
            revenue_column = next(
                (column for column in numeric_columns if column != "MonthNumber"),
                None,
            )

        if revenue_column is None:
            st.info("The monthly result does not contain a numeric revenue column.")
            return

        monthly = dataframe[["MonthNumber", revenue_column]].copy()
        monthly[revenue_column] = pd.to_numeric(
            monthly[revenue_column], errors="coerce"
        )
        monthly = monthly.dropna().sort_values("MonthNumber")

        if monthly.empty:
            st.info("There are no valid monthly revenue values to analyze.")
            return

        highest = monthly.loc[monthly[revenue_column].idxmax()]
        lowest = monthly.loc[monthly[revenue_column].idxmin()]
        average_revenue = monthly[revenue_column].mean()

        month_names = (
            dataframe[["MonthNumber", "MonthName"]]
            .drop_duplicates("MonthNumber")
            .set_index("MonthNumber")["MonthName"].to_dict()
            if "MonthName" in dataframe.columns
            else {}
        )

        def month_label(month_number):
            return month_names.get(month_number, f"Month {int(month_number)}")

        latest_change = None
        latest_change_label = "Not enough months"
        if len(monthly) >= 2:
            previous_value = float(monthly.iloc[-2][revenue_column])
            latest_value = float(monthly.iloc[-1][revenue_column])
            if previous_value != 0:
                latest_change = (latest_value - previous_value) / abs(previous_value) * 100
                latest_change_label = (
                    f"{latest_change:+.2f}% vs. {month_label(monthly.iloc[-2]['MonthNumber'])}"
                )
            else:
                latest_change_label = "Previous month was ₹0.00"

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(
                f'<div class="insight-card"><div class="insight-label">HIGHEST MONTH</div>'
                f'<div class="insight-value">{month_label(highest["MonthNumber"])}</div>'
                f'<div class="insight-note">{format_inr(highest[revenue_column])}</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="insight-card"><div class="insight-label">LOWEST MONTH</div>'
                f'<div class="insight-value">{month_label(lowest["MonthNumber"])}</div>'
                f'<div class="insight-note">{format_inr(lowest[revenue_column])}</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f'<div class="insight-card"><div class="insight-label">AVERAGE MONTHLY REVENUE</div>'
                f'<div class="insight-value">{format_inr(average_revenue)}</div>'
                f'<div class="insight-note">Across {len(monthly)} returned months</div></div>',
                unsafe_allow_html=True,
            )
        with c4:
            change_text = (
                f"{latest_change:+.2f}%" if latest_change is not None else "N/A"
            )
            st.markdown(
                f'<div class="insight-card"><div class="insight-label">LATEST MONTH-OVER-MONTH</div>'
                f'<div class="insight-value">{change_text}</div>'
                f'<div class="insight-note">{latest_change_label}</div></div>',
                unsafe_allow_html=True,
            )

        if latest_change is not None:
            latest_month = month_label(monthly.iloc[-1]["MonthNumber"])
            previous_month = month_label(monthly.iloc[-2]["MonthNumber"])
            direction = "increased" if latest_change > 0 else "decreased" if latest_change < 0 else "remained unchanged"
            st.info(
                f"**What this tells us:** Recorded revenue {direction} by "
                f"{abs(latest_change):.2f}% in {latest_month} compared with "
                f"{previous_month}. The strongest month in the returned period was "
                f"{month_label(highest['MonthNumber'])}, with "
                f"{format_inr(highest[revenue_column])} in recorded revenue."
            )
        else:
            st.info(
                f"**What this tells us:** {month_label(highest['MonthNumber'])} "
                f"had the highest recorded revenue in the returned period."
            )

        st.caption(
            "These figures describe recorded order-item revenue in the query results; "
            "they should not be interpreted as cash collected or accounting revenue."
        )
        return

    # Generic fallback for other result shapes: summarize the largest category
    # when a category and numeric measure are both present.
    numeric_columns = dataframe.select_dtypes(include="number").columns.tolist()
    categorical_columns = [
        column for column in dataframe.columns if column not in numeric_columns
    ]

    if numeric_columns and categorical_columns:
        category_column = categorical_columns[0]
        measure_column = numeric_columns[-1]
        summary = dataframe[[category_column, measure_column]].dropna()
        if not summary.empty:
            top_row = summary.loc[summary[measure_column].idxmax()]
            st.info(
                f"**Key observation:** {top_row[category_column]} has the highest "
                f"{measure_column} in the returned results "
                f"({format_number(top_row[measure_column])})."
            )
            st.caption(
                "This observation is based only on the rows returned by the query."
            )
            return

    st.caption(
        f"The query returned {len(dataframe):,} rows and "
        f"{len(dataframe.columns):,} columns. Explore the Data Explorer tab "
        "for the underlying values."
    )


def execute_question(question, max_rows, timeout_seconds):

    if not API_KEY:
        raise RuntimeError(
            "QUERYIQ_API_KEY is not configured for the frontend."
        )

    response = requests.post(
        QUERY_ENDPOINT,
        headers={"X-API-Key": API_KEY},
        json={
            "question": question,
            "max_rows": max_rows,
            "timeout_seconds": timeout_seconds,
        },
        timeout=timeout_seconds + 120,
    )

    response.raise_for_status()

    return response.json()


# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:

    st.markdown(
        """
        <div class="brand">◈ QUERYIQ</div>
        <div class="brand-subtitle">
            INTELLIGENT DATA ANALYTICS
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="sidebar-section">WORKSPACE</div>',
        unsafe_allow_html=True,
    )

    st.markdown("📊  Analytics Dashboard")
    st.markdown("💬  Natural Language Query")
    st.markdown("🗄️  Database Explorer")

    st.markdown(
        '<div class="sidebar-section">CONFIGURATION</div>',
        unsafe_allow_html=True,
    )

    max_rows = st.selectbox(
        "Maximum result rows",
        [100, 500, 1000, 2000, 5000],
        index=2,
    )

    timeout_seconds = st.selectbox(
        "Query timeout",
        [10, 30, 60, 120, 300],
        index=1,
    )

    st.markdown(
        '<div class="sidebar-section">CONNECTION</div>',
        unsafe_allow_html=True,
    )

    health = check_api()

    if health:

        st.success("API Connected")

        st.caption(
            f"Database: {health.get('database', 'Connected')}"
        )

    else:

        st.error("API Disconnected")

        st.caption(
            "Start FastAPI to enable analytics."
        )

    st.markdown("---")

    st.caption("Fashion Retail Intelligence")
    st.caption("Powered by Gemini / Ollama")
    st.caption("SQL Server · FastAPI · Streamlit")


# ============================================================
# MAIN HEADER
# ============================================================

st.markdown(
    """
    <div class="hero-title">Analytics Workspace</div>
    <div class="hero-subtitle">
        Transform business questions into validated SQL
        and actionable data insights.
    </div>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# QUERY INPUT
# ============================================================

st.markdown(
    '<div class="section-heading">Ask your database</div>',
    unsafe_allow_html=True,
)

sample_questions = [
    "What was the total recorded revenue by month?",
    "Which are the top 10 brands by delivered-order revenue?",
    "How many orders were placed in each order status?",
    "What is the total recorded revenue?",
    "What is the delivered-order revenue?",
]

with st.container(border=True):

    st.selectbox(
        "Suggested questions",
        ["Choose a sample question"] + sample_questions,
        key="sample_question_select",
        on_change=load_sample_question,
    )

    with st.form("query_form"):

        question = st.text_area(
            "Enter your business question",
            key="question_input",
            height=100,
            placeholder=(
                "Example: Which are the top 10 brands "
                "by delivered-order revenue?"
            ),
            label_visibility="collapsed",
        )

        submitted = st.form_submit_button(
            "✦  Generate Insights",
            type="primary",
            use_container_width=True,
        )


# ============================================================
# EXECUTION
# ============================================================

if submitted:

    if not question.strip():

        st.warning("Please enter a business question.")

    else:

        with st.spinner(
            "AI is generating, validating and executing SQL..."
        ):

            try:

                output = execute_question(
                    question.strip(),
                    max_rows,
                    timeout_seconds,
                )

                st.session_state.last_response = output

                st.session_state.query_history.insert(
                    0,
                    {
                        "question": question.strip(),
                        "success": output.get("success", False),
                        "time": datetime.now().strftime("%H:%M:%S"),
                    },
                )

                st.session_state.query_history = (
                    st.session_state.query_history[:10]
                )

            except requests.Timeout:

                st.error("The query request timed out.")
                st.stop()

            except RuntimeError as error:

                st.error(str(error))
                st.stop()

            except requests.RequestException as error:

                st.error(f"API request failed: {error}")
                st.stop()


# ============================================================
# DISPLAY RESULTS
# ============================================================

output = st.session_state.last_response

if output:

    st.markdown("---")

    if output.get("success"):

        results = output.get("results") or {}
        execution = output.get("execution") or {}
        generation = output.get("generation") or {}

        dataframe = prepare_dataframe(results)

        st.markdown(
            '<div class="section-heading">Query Overview</div>',
            unsafe_allow_html=True,
        )

        # ----------------------------------------------------
        # KPI CARDS
        # ----------------------------------------------------

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            kpi_card(
                "ROWS RETURNED",
                f"{results.get('row_count', 0):,}",
                "Records retrieved",
            )

        with col2:
            kpi_card(
                "EXECUTION TIME",
                f"{execution.get('execution_time_ms', 0):,.2f} ms",
                "SQL Server response",
            )

        with col3:
            kpi_card(
                "GENERATION ATTEMPTS",
                str(generation.get("attempts", 0)),
                "LLM generation cycles",
            )

        with col4:
            kpi_card(
                "VALIDATION",
                "PASSED",
                "Structural and semantic",
            )

        if results.get("truncated"):
            st.warning(
                f"Results limited to {max_rows} rows."
            )

        # ----------------------------------------------------
        # TABS
        # ----------------------------------------------------

        overview_tab, data_tab, sql_tab = st.tabs(
            [
                "📊  Analytics",
                "📋  Data Explorer",
                "💻  Generated SQL",
            ]
        )

        with overview_tab:

            st.markdown(
                '<div class="section-heading">Data Visualization</div>',
                unsafe_allow_html=True,
            )

            make_chart(dataframe)

            st.markdown("---")
            render_business_insights(dataframe)

        with data_tab:

            st.markdown(
                '<div class="section-heading">Query Results</div>',
                unsafe_allow_html=True,
            )

            st.dataframe(
                dataframe,
                use_container_width=True,
                hide_index=True,
                height=400,
            )

            csv_data = dataframe.to_csv(
                index=False
            ).encode("utf-8")

            st.download_button(
                "⬇  Download CSV",
                data=csv_data,
                file_name="query_results.csv",
                mime="text/csv",
            )

        with sql_tab:

            st.markdown(
                '<div class="section-heading">Generated SQL</div>',
                unsafe_allow_html=True,
            )

            st.code(
                output.get("sql", ""),
                language="sql",
            )

            validation = generation.get(
                "validation", {}
            )

            structural = validation.get(
                "structural_validation", {}
            )

            semantic = validation.get(
                "semantic_validation", {}
            )

            col1, col2 = st.columns(2)

            with col1:

                if structural.get("valid"):
                    st.success("Structural validation passed")
                else:
                    st.error("Structural validation failed")

            with col2:

                if semantic.get("valid"):
                    st.success("Semantic validation passed")
                else:
                    st.error("Semantic validation failed")

            st.caption(
                f"Semantic intent: "
                f"{semantic.get('intent', 'Not classified')}"
            )

    else:

        st.error(
            output.get(
                "error",
                "Query execution failed.",
            )
        )

        if output.get("sql"):

            with st.expander("View generated SQL"):
                st.code(
                    output["sql"],
                    language="sql",
                )


# ============================================================
# RECENT QUERIES
# ============================================================

if st.session_state.query_history:

    st.markdown("---")

    st.markdown(
        '<div class="section-heading">Recent Queries</div>',
        unsafe_allow_html=True,
    )

    history_dataframe = pd.DataFrame(
        st.session_state.query_history
    )

    history_dataframe.columns = [
        "Question",
        "Success",
        "Time",
    ]

    st.dataframe(
        history_dataframe,
        use_container_width=True,
        hide_index=True,
    )


# ============================================================
# FOOTER
# ============================================================

st.markdown(
    """
    <div class="footer-text">
        QUERYIQ · Intelligent Analytics Agent
        <br>
        Natural Language → SQL → Validated Results
    </div>
    """,
    unsafe_allow_html=True,
)
