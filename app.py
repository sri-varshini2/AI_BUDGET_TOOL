import streamlit as st
from datetime import date, timedelta
import backend
import io

#  pandas + matplotlib for charts
try:
    import pandas as pd
    import matplotlib.pyplot as plt
    PANDAS_AVAILABLE = True
except:
    PANDAS_AVAILABLE = False

backend.init_db()

st.set_page_config(page_title="💰 Budget AI Tool", layout="wide")
st.title("💰 Budget AI Tool")
st.markdown("Manage budget, transactions, and forecasts with visual charts.")

if 'user' not in st.session_state:
    st.session_state.user = None

with st.sidebar:
    st.header("Account")
    if st.session_state.user:
        st.write(f"👤 Logged in as **{st.session_state.user}**")
        if st.button("Logout"):
            st.session_state.user = None
            st.success("Logged out successfully.")
            st.rerun()
    else:
        tab = st.radio("Choose", ["Login", "Register"])
        if tab == "Login":
            u = st.text_input("Username", key="login_user")
            p = st.text_input("Password", type="password", key="login_pass")
            if st.button("Login"):
                if backend.authenticate_user(u, p):
                    st.session_state.user = u
                    st.success(f"Welcome back, {u}!")
                    st.rerun()
                else:
                    st.error("Invalid username or password.")
        else:
            ru = st.text_input("Choose username", key="reg_user")
            rp = st.text_input("Choose password", type="password", key="reg_pass")
            if st.button("Register"):
                if not ru or not rp:
                    st.error("Please fill both fields.")
                else:
                    ok, msg = backend.create_user(ru, rp)
                    if ok:
                        st.success("Registration successful. Please login.")
                    else:
                        st.error(msg)

if st.session_state.user is None:
    st.info("Please login or register using the sidebar.")
    st.stop()

user = st.session_state.user
st.subheader(f"Welcome, {user}! 👋")
left, right = st.columns([1, 2])
with left:
    # Budget
    st.markdown("### 💵 Budget")
    budget_value = backend.get_budget(user)
    budget = st.number_input("Set Monthly Budget (₹)", min_value=0.0, value=float(budget_value), step=100.0)
    if st.button("Save Budget"):
        backend.set_budget(user, budget)
        st.success(f"Budget updated to ₹{budget:.2f}")

    st.markdown("---")
    # Add Transaction
    st.markdown("### ➕ Add Transaction")
    txn_type = st.radio("Type", ["expense", "income"], horizontal=True)
    amount = st.number_input("Amount (₹)", min_value=0.0, step=10.0)
    txn_date = st.date_input("Date", value=date.today())
    description = st.text_input("Description (optional)")

    # Auto-categorization
    CATEG_MAP = {
        ("grocery", "supermarket", "groceries"): "Groceries",
        ("rent", "house", "flat"): "Rent",
        ("uber", "ola", "taxi", "cab", "transport", "bus", "metro"): "Transport",
        ("salary", "pay", "income"): "Salary",
        ("restaurant", "dinner", "lunch", "cafe", "food", "snack"): "Food & Dining",
        ("shopping", "clothes", "amazon", "flipkart"): "Shopping",
        ("medical", "pharmacy", "doctor", "hospital"): "Medical",
        ("entertainment", "movie", "netflix", "prime"): "Entertainment",
        ("utility", "electricity", "water", "internet", "bill"): "Bills"
    }

    def auto_category(text):
        text = (text or "").lower()
        for keys, cat in CATEG_MAP.items():
            for k in keys:
                if k in text:
                    return cat
        return "Miscellaneous"

    suggested_cat = auto_category(description)
    st.info(f"Suggested category: **{suggested_cat}**")

    if st.button("Add Transaction"):
        backend.add_transaction(user, txn_type, amount, suggested_cat, txn_date.isoformat(), description or "")
        st.success(f"{txn_type.title()} of ₹{amount:.2f} added under '{suggested_cat}'.")
        st.rerun()

with right:
    st.markdown("### 🔍 Filters")
    col1, col2, col3 = st.columns(3)
    today = date.today()
    start_date = col1.date_input("Start Date", value=today - timedelta(days=90))
    end_date = col2.date_input("End Date", value=today)
    type_filter = col3.selectbox("Type", ["all", "expense", "income"])

    all_txns = backend.list_transactions(user, limit=1000)
    categories = sorted({t["category"] for t in all_txns if t["category"]})
    categories = ["all"] + categories
    selected_cat = st.selectbox("Category", options=categories)

    if st.button("Apply Filters"):
        st.rerun()

    start_iso, end_iso = start_date.isoformat(), end_date.isoformat()
    ttype = None if type_filter == "all" else type_filter
    cat_filter = None if selected_cat == "all" else selected_cat
    filtered_txns = backend.transactions_in_range(user, start_iso, end_iso, ttype=ttype, category=cat_filter)

    # Monthly Progress & Forecast
    st.markdown("---")
    st.markdown("### 📊 Monthly Budget Progress & Forecast")
    month_start = date(today.year, today.month, 1)
    month_end = date(today.year, today.month, 28) + timedelta(days=4)
    month_end = month_end.replace(day=1) - timedelta(days=1)
    month_expenses = backend.category_breakdown_in_range(user, month_start.isoformat(), month_end.isoformat())
    total_spent = sum(month_expenses.values())
    st.write(f"**Budget:** ₹{budget:.2f} | **Spent this month:** ₹{total_spent:.2f}")
    st.progress(min(total_spent / (budget if budget > 0 else 1), 1.0))

    forecast_val, used_months = backend.forecast_next_month(user, months_to_use=3)
    if used_months:
        st.info(f"Forecast next month (based on {', '.join(used_months)}): ₹{forecast_val:.2f}")
    else:
        st.warning("Not enough historical data to forecast.")

    # CHARTS 
    st.markdown("---")
    st.markdown("### 📈 Category Breakdown")
    cat_map = backend.category_expense_summary(user)
    if cat_map:
        df_cat = pd.DataFrame(list(cat_map.items()), columns=["Category", "Amount"]).sort_values("Amount", ascending=False)
        st.dataframe(df_cat)

        # Pie chart
        fig1, ax1 = plt.subplots()
        ax1.pie(df_cat["Amount"], labels=df_cat["Category"], autopct="%1.1f%%", startangle=90)
        ax1.axis("equal")
        st.pyplot(fig1)

        # Bar chart with budget line
        fig2, ax2 = plt.subplots()
        ax2.bar(df_cat["Category"], df_cat["Amount"], color="skyblue", label="Spending")
        ax2.axhline(y=float(budget), color="red", linestyle="--", label=f"Budget Limit ₹{budget:.2f}")
        ax2.set_ylabel("Amount (₹)")
        ax2.set_title("Expenses by Category vs Budget Limit")
        ax2.legend()
        plt.xticks(rotation=45)
        st.pyplot(fig2)
    else:
        st.info("No expenses in selected range.")

    # Monthly Spending + Forecast chart
    st.markdown("### 📅 Monthly Spending + Forecast")
    months_list = []
    cur = today.replace(day=1)
    for i in range(6):
        months_list.append(cur.strftime("%Y-%m"))
        cur = (cur - timedelta(days=1)).replace(day=1)
    months_list = months_list[::-1]

    monthly_map = backend.monthly_totals(user)
    monthly_vals = [float(monthly_map.get(m, 0.0)) for m in months_list]

    if forecast_val:
        months_list.append("Forecast")
        monthly_vals.append(float(forecast_val))

    fig3, ax3 = plt.subplots()
    ax3.bar(months_list, monthly_vals, color="lightgreen", label="Actual/Forecast")
    ax3.axhline(y=float(budget), color="red", linestyle="--", label=f"Budget Limit ₹{budget:.2f}")
    ax3.set_ylabel("Amount (₹)")
    ax3.set_title("Monthly Spending vs Budget + Forecast")
    ax3.legend()
    plt.xticks(rotation=45)
    st.pyplot(fig3)

    # TRANSACTIONS TABLE 
    st.markdown("---")
    st.markdown("### 🧾 Transactions (Filtered)")
    if filtered_txns:
        df = pd.DataFrame(filtered_txns)
        st.dataframe(df[["id","date","type","category","amount","description"]])

        # CSV export
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("Download CSV", data=csv, file_name="transactions.csv", mime="text/csv")

        # Delete transaction
        ids = [t["id"] for t in filtered_txns]
        del_id = st.selectbox("Select transaction ID to remove", options=ids)
        if st.button("Remove Transaction"):
            if backend.delete_transaction(del_id, user):
                st.success("Transaction removed.")
                st.rerun()
            else:
                st.error("Failed to remove transaction.")
    else:
        st.info("No transactions found for the selected filters.")
