import streamlit as st
import psycopg2
import pandas as pd

# ---------------------------------------------------------
# DATABASE CONNECTION
# ---------------------------------------------------------
def get_connection():
    return psycopg2.connect(st.secrets["DATABASE_URL"])

# ---------------------------------------------------------
# VALIDATE USER (NO HASHING)
# ---------------------------------------------------------
def validate_user(username, password):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT user_id, username, role, branch_id
        FROM users
        WHERE username=%s AND password=%s
    """, (username, password))

    user = cur.fetchone()

    cur.close()
    conn.close()

    return user

# ---------------------------------------------------------
# ADD SALES ENTRY (ROLE-BASED)
# ---------------------------------------------------------
def add_sales_entry():
    st.write("### 📝 Sales Entry Form")

    conn = get_connection()
    cur = conn.cursor()

    # SUPER ADMIN → can choose any branch from branch table
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()

        if branches:
            branch_dict = {name: bid for bid, name in branches}
            branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
            branch_id = branch_dict[branch_name]
        else:
            st.error("No branches found in branch table")
            return

    # ADMIN → only their branch
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Sales will be added to your branch: {branch_id}")

    # Sales fields
    date = st.date_input("Date")
    name = st.text_input("Customer Name")
    mobile_number = st.text_input("Mobile Number")
    product_name = st.text_input("Product Name")
    gross_sales = st.number_input("Gross Sales", min_value=0.0, step=0.01)
    received_amount = st.number_input("Received Amount", min_value=0.0, step=0.01)

    # pending_amount is generated column → DO NOT INSERT IT

    status = st.selectbox("Status", ["Open", "Close"])

    if st.button("Submit Sales Entry"):
        try:
            cur.execute("""
                INSERT INTO sales 
                (branch_id, date, name, mobile_number, product_name, gross_sales, received_amount, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                branch_id, date, name, mobile_number, product_name,
                gross_sales, received_amount, status
            ))

            conn.commit()
            st.success("Sales entry added successfully")

        except Exception as e:
            st.error("Failed to add sales entry")
            st.code(str(e))

        finally:
            cur.close()
            conn.close()

# ---------------------------------------------------------
# ADD PAYMENT SPLIT (ROLE-BASED)
# ---------------------------------------------------------
def add_payment_split():
    st.write("### 💰 Add Payment Split")

    conn = get_connection()
    cur = conn.cursor()

    # SUPER ADMIN → can choose any branch
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()

        if branches:
            branch_dict = {name: bid for bid, name in branches}
            branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
            branch_id = branch_dict[branch_name]
        else:
            st.error("No branches found")
            return

    # ADMIN → only their branch
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Payments can be added only for your branch: {branch_id}")

    # -----------------------------------------------------
    # Step 1: Select Sale ID (only from this branch)
    # -----------------------------------------------------
    cur.execute("""
        SELECT sale_id, name, pending_amount 
        FROM sales 
        WHERE branch_id = %s 
        ORDER BY sale_id DESC;
    """, (branch_id,))
    sales = cur.fetchall()

    if not sales:
        st.warning("No sales found for this branch")
        return

    sale_dict = {f"Sale #{sid} - {name} (Pending: {pending})": sid for sid, name, pending in sales}
    sale_label = st.selectbox("Select Sale", list(sale_dict.keys()))
    sale_id = sale_dict[sale_label]

    # -----------------------------------------------------
    # Step 2: Payment Split Form
    # -----------------------------------------------------
    payment_date = st.date_input("Payment Date")
    amount_paid = st.number_input("Amount Paid", min_value=0.0, step=0.01)
    payment_method = st.selectbox("Payment Method", ["Cash", "Card", "UPI", "Bank Transfer"])

    if st.button("Submit Payment Split"):
        try:
            # Insert payment split
            cur.execute("""
                INSERT INTO payment (sale_id, payment_date, amount_paid, payment_method)
                VALUES (%s, %s, %s, %s)
            """, (sale_id, payment_date, amount_paid, payment_method))

            conn.commit()
            st.success("Payment split added successfully")

        except Exception as e:
            st.error("Failed to add payment split")
            st.code(str(e))

        finally:
            cur.close()
            conn.close()

# ---------------------------------------------------------
# VIEW SALES REPORT (ROLE-BASED)
# ---------------------------------------------------------
def view_sales_report():
    st.write("### 📊 Sales Report")

    conn = get_connection()
    cur = conn.cursor()

    # SUPER ADMIN → can choose any branch
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()

        if branches:
            branch_dict = {name: bid for bid, name in branches}
            branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
            branch_id = branch_dict[branch_name]
        else:
            st.error("No branches found")
            return

    # ADMIN → only their branch
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Showing report for your branch: {branch_id}")

    # -----------------------------------------------------
    # Fetch sales for this branch
    # -----------------------------------------------------
    cur.execute("""
        SELECT sale_id, date, name, mobile_number, product_name,
               gross_sales, received_amount, pending_amount, status
        FROM sales
        WHERE branch_id = %s
        ORDER BY sale_id DESC;
    """, (branch_id,))
    sales = cur.fetchall()

    if not sales:
        st.warning("No sales found for this branch")
        return

    # -----------------------------------------------------
    # Display sales table
    # -----------------------------------------------------
    st.write("### 🧾 Sales List")

    df = pd.DataFrame(sales, columns=[
        "Sale ID", "Date", "Customer", "Mobile", "Product",
        "Gross Sales", "Received", "Pending", "Status"
    ])

    st.dataframe(df, use_container_width=True)

    # -----------------------------------------------------
    # Select a sale to view payment splits
    # -----------------------------------------------------
    sale_ids = df["Sale ID"].tolist()
    selected_sale = st.selectbox("Select Sale to View Payments", sale_ids)

    # Fetch payment splits
    cur.execute("""
        SELECT payment_date, amount_paid, payment_method
        FROM payment
        WHERE sale_id = %s
        ORDER BY payment_date;
    """, (selected_sale,))
    payments = cur.fetchall()

    st.write("### 💳 Payment Splits")

    if payments:
        pay_df = pd.DataFrame(payments, columns=["Date", "Amount Paid", "Method"])
        st.dataframe(pay_df, use_container_width=True)
    else:
        st.info("No payments recorded for this sale")

    # -----------------------------------------------------
    # Summary totals
    # -----------------------------------------------------
    st.write("### 📘 Summary")

    total_gross = df["Gross Sales"].sum()
    total_received = df["Received"].sum()
    total_pending = df["Pending"].sum()

    st.metric("Total Gross Sales", f"₹{total_gross:,.2f}")
    st.metric("Total Received", f"₹{total_received:,.2f}")
    st.metric("Total Pending", f"₹{total_pending:,.2f}")

    cur.close()
    conn.close()
# View Pending Payments #
def view_pending_payments():
    st.write("### ⏳ Pending Payments")

    conn = get_connection()
    cur = conn.cursor()

    # SUPER ADMIN → choose branch
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()

        if branches:
            branch_dict = {name: bid for bid, name in branches}
            branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
            branch_id = branch_dict[branch_name]
        else:
            st.error("No branches found")
            return

    # ADMIN → only their branch
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Showing pending payments for your branch: {branch_id}")

    # Fetch only pending sales
    cur.execute("""
        SELECT sale_id, date, name, mobile_number, product_name,
               gross_sales, received_amount, pending_amount, status
        FROM sales
        WHERE branch_id = %s AND pending_amount > 0
        ORDER BY pending_amount DESC;
    """, (branch_id,))
    pending_sales = cur.fetchall()

    if not pending_sales:
        st.success("🎉 No pending payments for this branch")
        return

    df = pd.DataFrame(pending_sales, columns=[
        "Sale ID", "Date", "Customer", "Mobile", "Product",
        "Gross Sales", "Received", "Pending", "Status"
    ])

    st.dataframe(df, use_container_width=True)

    # Summary
    st.write("### 📘 Summary")
    total_pending = df["Pending"].sum()
    st.metric("Total Pending Amount", f"₹{total_pending:,.2f}")

    cur.close()
    conn.close()
### Sales Status Report###
def view_sales_status():
    st.write("### 📌 Sales Status Overview")

    conn = get_connection()
    cur = conn.cursor()

    # Branch selection
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()
        branch_dict = {name: bid for bid, name in branches}
        branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
        branch_id = branch_dict[branch_name]
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Showing status for your branch: {branch_id}")

    cur.execute("""
        SELECT status, COUNT(*) 
        FROM sales 
        WHERE branch_id = %s
        GROUP BY status;
    """, (branch_id,))
    rows = cur.fetchall()

    if not rows:
        st.warning("No sales found")
        return

    df = pd.DataFrame(rows, columns=["Status", "Count"])
    st.dataframe(df, use_container_width=True)

    # Metrics
    open_count = df[df["Status"] == "Open"]["Count"].sum()
    close_count = df[df["Status"] == "Close"]["Count"].sum()

    st.metric("Open Sales", open_count)
    st.metric("Closed Sales", close_count)

    cur.close()
    conn.close()

## Payment Method Summary
def view_payment_method_summary():
    st.write("### 💳 Payment Method Summary")

    conn = get_connection()
    cur = conn.cursor()

    # Branch selection
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()
        branch_dict = {name: bid for bid, name in branches}
        branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
        branch_id = branch_dict[branch_name]
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Showing payment summary for your branch: {branch_id}")

    cur.execute("""
        SELECT p.payment_method, SUM(p.amount_paid)
        FROM payment p
        JOIN sales s ON p.sale_id = s.sale_id
        WHERE s.branch_id = %s
        GROUP BY p.payment_method;
    """, (branch_id,))
    rows = cur.fetchall()

    if not rows:
        st.info("No payments found")
        return

    df = pd.DataFrame(rows, columns=["Method", "Total Amount"])
    st.dataframe(df, use_container_width=True)

    # Metrics
    for method, total in rows:
        st.metric(method, f"₹{total:,.2f}")

    cur.close()
    conn.close()
# Pre Define Sql Query
def execute_predefined_queries():
    st.write("### 🛠 Predefined SQL Queries")
    
    queries = {
    "Top 10 Highest Sales": """
        SELECT sale_id, name, gross_sales 
        FROM sales 
        ORDER BY gross_sales DESC 
        LIMIT 10;
    """,
    "Customers With Pending Amount": """
        SELECT sale_id, name, pending_amount 
        FROM sales 
        WHERE pending_amount > 0
        ORDER BY pending_amount DESC;
    """,
    "Total Payments by Method": """
        SELECT payment_method, SUM(amount_paid)
        FROM payment
        GROUP BY payment_method;
    """,
    "Retrieve all records from the sales table": """
        SELECT * FROM sales;
    """,
    "Retrieve all records from the branch": """
        SELECT * FROM branch;
    """,
    "Retrieve all records from the payment table": """
        SELECT * FROM payment;
    """,
    "Display all sales with status = Open": """
        SELECT * FROM sales WHERE status = 'Open';
    """,
    "Calculate the total gross sales across all branches": """
        SELECT SUM(gross_sales) AS total_gross_sales FROM sales;
    """,
    "Calculate the total received amount across all sales": """
        SELECT SUM(received_amount) AS total_received_amount FROM sales;
    """,
    "Calculate the total pending amount across all sales": """
        SELECT SUM(pending_amount) AS total_pending_amount FROM sales;
    """,
    "Find the average gross sales amount": """
        SELECT AVG(gross_sales) AS average_gross_sales FROM sales;
    """,
    "Retrieve sales details along with the branch name": """
        SELECT s.sale_id,
           s.name AS customer_name,
           s.product_name,
           s.gross_sales,
           s.received_amount,
           s.pending_amount,
           s.status,
           b.branch_name
    FROM sales s
    JOIN branch b 
    ON s.branch_id = b.branch_id;
""",
    "Show branch-wise total gross sales (using JOIN & GROUP BY)": """
        SELECT b.branch_name,
         SUM(s.gross_sales) AS total_gross_sales
    FROM sales s
    JOIN branch b
    ON s.branch_id = b.branch_id
    GROUP BY b.branch_name
    ORDER BY total_gross_sales DESC;
""",
    "Display sales along with payment method used": """
        SELECT s.sale_id,
        s.name,
        s.product_name,
        s.gross_sales,
        ps.amount_paid,
        ps.payment_method
    FROM sales s
    JOIN payment ps
    ON s.sale_id = ps.sale_id
    ORDER BY s.sale_id;
""",
    "Retrieve sales along with branch admin name": """
        SELECT s.sale_id,
        s.name,
        s.product_name,
        s.gross_sales,
        b.branch_name,
        b.branch_admin_name
    FROM sales s
    JOIN branch b
    ON s.branch_id = b.branch_id
    ORDER BY s.sale_id;
""",
    "Find sales where the pending amount is greater than 5000": """
        SELECT sale_id,
        name,
        product_name,
        gross_sales,
        received_amount,
        pending_amount,
        status
    FROM sales
    WHERE pending_amount > 5000
    ORDER BY pending_amount DESC;
""",
    "Retrieve top 3 highest gross sales": """
        SELECT sale_id,
        name,
        product_name,
        gross_sales,
        branch_id,
        status
    FROM sales
    ORDER BY gross_sales DESC
    LIMIT 3;
"""}


    choice = st.selectbox("Select Query", list(queries.keys()))

    if st.button("Run Query"):
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(queries[choice])
        rows = cur.fetchall()
        colnames = [desc[0] for desc in cur.description]
        df = pd.DataFrame(rows, columns=colnames)
        st.dataframe(df, use_container_width=True)
        cur.close()
        conn.close()

# Finicial KPI Summary
def view_financial_kpis():
    st.write("### 📊 Financial KPI Summary")

    conn = get_connection()
    cur = conn.cursor()

    # Branch selection
    if st.session_state["role"].lower() == "super admin":
        cur.execute("SELECT branch_id, branch_name FROM branch ORDER BY branch_name;")
        branches = cur.fetchall()
        branch_dict = {name: bid for bid, name in branches}
        branch_name = st.selectbox("Select Branch", list(branch_dict.keys()))
        branch_id = branch_dict[branch_name]
    else:
        branch_id = st.session_state["branch_id"]
        st.info(f"Showing KPIs for your branch: {branch_id}")

    cur.execute("""
        SELECT 
            SUM(gross_sales), 
            SUM(received_amount), 
            SUM(pending_amount)
        FROM sales
        WHERE branch_id = %s;
    """, (branch_id,))
    total_sales, total_received, total_pending = cur.fetchone()

    st.metric("Total Sales", f"₹{total_sales or 0:,.2f}")
    st.metric("Total Received", f"₹{total_received or 0:,.2f}")
    st.metric("Total Pending", f"₹{total_pending or 0:,.2f}")

    cur.close()
    conn.close()



# ---------------------------------------------------------
# LOGIN PAGE
# ---------------------------------------------------------
def login_page():
    st.title("🔐 Login")

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        user = validate_user(username, password)

        if user:
            st.session_state["logged_in"] = True
            st.session_state["user_id"] = user[0]
            st.session_state["username"] = user[1]
            st.session_state["role"] = user[2]
            st.session_state["branch_id"] = user[3]

            st.success("Login successful")
            st.rerun()
        else:
            st.error("Invalid username or password")

# ---------------------------------------------------------
# LOGOUT
# ---------------------------------------------------------
def logout():
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()

# ---------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------
def dashboard():
    st.title("📊 User Dashboard")

    st.write(f"Welcome, **{st.session_state['username']}**")
    st.write(f"Role: {st.session_state['role']}")
    st.write(f"Branch ID: {st.session_state['branch_id']}")

    st.divider()

    st.subheader("➕ Add New Sales Entry")

    action = st.selectbox(
    "Choose an action",
    [
        "Select",
        "Add Sales Entry",
        "Add Payment Split",
        "View Sales Report",
        "View Pending Payments",
        "View Sales Status",
        "Payment Method Summary",
        "Financial KPI Summary",
        "Execute SQL Queries"
    ]
)

    if action == "Add Sales Entry":
        add_sales_entry()

    if action == "Add Payment Split":
        add_payment_split()

    if action == "View Sales Report":
        view_sales_report()

    if action == "View Pending Payments":
        view_pending_payments()

    if action == "View Sales Status":
        view_sales_status()

    if action == "Payment Method Summary":
        view_payment_method_summary()

    if action == "Financial KPI Summary":
        view_financial_kpis()

    if action == "Execute SQL Queries":
        execute_predefined_queries()

    st.divider()

    if st.button("Logout"):
        logout()

# ---------------------------------------------------------
# MAIN APP
# ---------------------------------------------------------
def main():
    if "logged_in" not in st.session_state:
        st.session_state["logged_in"] = False

    if st.session_state["logged_in"]:
        dashboard()
    else:
        login_page()

if __name__ == "__main__":
    main()