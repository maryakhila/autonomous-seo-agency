
import streamlit as st
import pandas as pd
from lead_discovery import discover_businesses
from datetime import date, timedelta

from database import (
    init_db, list_tasks, create_task, update_task, get_task,
    employee_stats, get_employee_overview, chat_history, save_chat,
    create_lead, list_leads, update_lead,
)
from project_manager import answer_boss_question, try_create_task_from_chat
from google_sheets import sync_task_to_sheet, sheet_is_configured
from email_report import build_daily_report, send_daily_report
from agent_runner import EMPLOYEES
from task_execution import execute_task
from lead_generator import analyze_seo_lead
from website_crawler import audit_website

st.set_page_config(
    page_title="Autonomous SEO Agency | Boss Command Center",
    page_icon="📈",
    layout="wide",
)

init_db()


# =====================================================
# LOGIN
# =====================================================

def is_logged_in():
    try:
        expected_user = st.secrets["BOSS_USERNAME"]
        expected_password = st.secrets["BOSS_PASSWORD"]
    except Exception:
        st.error(
            "Login is not configured. Add BOSS_USERNAME "
            "and BOSS_PASSWORD to Streamlit Secrets."
        )
        return False

    with st.sidebar:
        st.subheader("Boss Login")

        username = st.text_input("Username", key="login_user")
        password = st.text_input(
            "Password",
            type="password",
            key="login_password",
        )

        if st.button("Sign in", use_container_width=True):
            if username == expected_user and password == expected_password:
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("Incorrect username or password.")

    return st.session_state.get("authenticated", False)


if not st.session_state.get("authenticated", False):
    st.title("📈 Autonomous SEO Agency")
    st.write(
        "Boss-only command center. Sign in using the "
        "credentials configured by the administrator."
    )
    is_logged_in()
    st.stop()


# =====================================================
# SIDEBAR
# =====================================================

with st.sidebar:
    st.title("📈 SEO Agency")
    st.caption("Boss Command Center")

    page = st.radio(
        "Navigation",
        [
            "Agency Overview",
            "Lead Generation",
            "Automatic Lead Discovery",
            "Website SEO Audit",
            "Task Assignment",
            "Live Task Board",
            "Reports & KPIs",
            "Boss / Employee Chat",
            "Employee Overview",
            "Integrations",
        ],
    )

    if st.button("Sign out"):
        st.session_state["authenticated"] = False
        st.rerun()

st.title(page)


# =====================================================
# AGENCY OVERVIEW
# =====================================================

if page == "Agency Overview":
    tasks = list_tasks()
    df = pd.DataFrame(tasks)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("All tasks", len(tasks))
    c2.metric("Queued", sum(t["status"] == "Queued" for t in tasks))
    c3.metric("In progress", sum(t["status"] == "In Progress" for t in tasks))
    c4.metric("Blocked", sum(t["status"] == "Blocked" for t in tasks))

    st.subheader("Task status")

    if tasks:
        st.bar_chart(pd.Series([t["status"] for t in tasks]).value_counts())
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No tasks have been recorded yet.")

    st.caption("Task progress is based on saved task records.")


# =====================================================
# LEAD GENERATION
# =====================================================

elif page == "Lead Generation":
    st.subheader("🎯 Lead Generation")
    st.write(
        "Manage potential SEO clients and analyze "
        "their SEO opportunities using Gemini."
    )

    all_leads = list_leads()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total leads", len(all_leads))
    c2.metric("Qualified", sum(x["lead_status"] == "Qualified" for x in all_leads))
    c3.metric("Contacted", sum(x["lead_status"] == "Contacted" for x in all_leads))
    c4.metric("Converted", sum(x["lead_status"] == "Converted" for x in all_leads))

    st.divider()
    st.markdown("## 🤖 Gemini AI Lead Analyzer")

    with st.form("ai_lead_analyzer"):
        ai_business = st.text_input("Business name", key="ai_business")
        ai_website = st.text_input(
            "Website URL",
            key="ai_website",
            placeholder="https://example.com",
        )
        ai_country = st.text_input("Country", value="USA", key="ai_country")
        ai_city = st.text_input("City", key="ai_city")
        ai_niche = st.selectbox(
            "Business niche",
            ["Roofing", "HVAC", "Other"],
            key="ai_lead_niche",
        )
        analyze_clicked = st.form_submit_button(
            "🔍 Analyze SEO Opportunity",
            use_container_width=True,
        )

    if analyze_clicked:
        if not ai_business.strip() or not ai_website.strip():
            st.error("Business name and website are required.")
        else:
            with st.spinner("Gemini is analyzing the opportunity..."):
                try:
                    result = analyze_seo_lead(
                        business_name=ai_business.strip(),
                        website=ai_website.strip(),
                        city=ai_city.strip(),
                        country=ai_country.strip(),
                        niche=ai_niche,
                    )

                    st.session_state["ai_lead_result"] = result
                    st.session_state["ai_lead_city_result"] = ai_city
                    st.session_state["ai_lead_country_result"] = ai_country
                    st.session_state["ai_lead_niche_result"] = ai_niche

                except Exception as error:
                    st.error(f"Analysis failed: {error}")

    result = st.session_state.get("ai_lead_result")

    if result:
        st.divider()
        st.subheader("Gemini Analysis Result")
        st.metric("SEO Opportunity Score", f"{result['seo_score']}/100")
        st.write("Confidence:", result["confidence"])
        st.markdown(result["analysis"])

        if st.button("💾 Save AI Analyzed Lead", use_container_width=True):
            try:
                lead_id = create_lead(
                    business_name=result["business_name"],
                    website=result["website"],
                    country=st.session_state["ai_lead_country_result"],
                    city=st.session_state["ai_lead_city_result"],
                    niche=st.session_state["ai_lead_niche_result"],
                    seo_opportunity=result["analysis"],
                    seo_score=result["seo_score"],
                    source="Gemini AI",
                )
                st.success(f"Lead saved successfully: #{lead_id}")
                del st.session_state["ai_lead_result"]
                st.rerun()
            except Exception as error:
                st.error(f"Could not save lead: {error}")

    st.divider()
    st.markdown("## Add a Lead Manually")

    with st.form("new_lead"):
        business_name = st.text_input("Business name", key="manual_business")
        website = st.text_input("Website", key="manual_website")
        country = st.text_input("Country", key="manual_country")
        city = st.text_input("City", key="manual_city")
        niche = st.selectbox(
            "Business niche",
            ["Roofing", "HVAC", "Other"],
            key="manual_niche",
        )
        email = st.text_input("Business email")
        phone = st.text_input("Business phone")
        seo_opportunity = st.text_area("SEO opportunity / Business observations")
        seo_score = st.slider("SEO opportunity score", 0, 100, 50)
        notes = st.text_area("Additional notes")
        submitted = st.form_submit_button("Save Lead", use_container_width=True)

    if submitted:
        if not business_name.strip():
            st.error("Business name is required.")
        else:
            try:
                lead_id = create_lead(
                    business_name=business_name,
                    website=website,
                    country=country,
                    city=city,
                    email=email,
                    phone=phone,
                    niche=niche,
                    seo_opportunity=seo_opportunity,
                    seo_score=seo_score,
                    source="Manual",
                    notes=notes,
                )
                st.success(f"Lead saved. Lead ID: {lead_id}")
                st.rerun()
            except Exception as error:
                st.error(f"Could not save lead: {error}")

    st.divider()
    st.markdown("## Saved Leads")
    all_leads = list_leads()

    if all_leads:
        f1, f2 = st.columns(2)
        status_options = [
            "All", "New", "Qualified", "Contacted", "Converted", "Disqualified"
        ]
        selected_status = f1.selectbox("Filter by status", status_options)

        niche_options = ["All"] + sorted({
            lead["niche"] for lead in all_leads if lead["niche"]
        })
        selected_niche = f2.selectbox("Filter by niche", niche_options)

        filtered_leads = list_leads(
            status=None if selected_status == "All" else selected_status,
            niche=None if selected_niche == "All" else selected_niche,
        )

        st.metric("Filtered leads", len(filtered_leads))

        if filtered_leads:
            leads_df = pd.DataFrame(filtered_leads)
            st.dataframe(leads_df, use_container_width=True, hide_index=True)

            st.download_button(
                "Download leads CSV",
                leads_df.to_csv(index=False).encode("utf-8"),
                "seo_agency_leads.csv",
                "text/csv",
            )

            st.markdown("### Update Lead Status")
            lead_ids = [lead["id"] for lead in filtered_leads]

            selected_lead = st.selectbox(
                "Select lead",
                lead_ids,
                format_func=lambda x: next(
                    (
                        f"#{lead['id']} — {lead['business_name']}"
                        for lead in filtered_leads
                        if lead["id"] == x
                    ),
                    str(x),
                ),
            )

            current_lead = next(
                lead for lead in filtered_leads if lead["id"] == selected_lead
            )

            editable_statuses = status_options[1:]
            current_status = current_lead["lead_status"]
            status_index = (
                editable_statuses.index(current_status)
                if current_status in editable_statuses else 0
            )

            new_status = st.selectbox(
                "New status",
                editable_statuses,
                index=status_index,
            )

            if st.button("Update Lead Status"):
                try:
                    update_lead(selected_lead, lead_status=new_status)
                    st.success("Lead status updated.")
                    st.rerun()
                except Exception as error:
                    st.error(f"Could not update lead: {error}")
        else:
            st.info("No leads match the selected filters.")
    else:
        st.info("No leads saved yet. Add your first lead above.")

    st.caption(
        "Gemini provides a preliminary assessment based on supplied "
        "business information. It does not automatically crawl "
        "or verify the live website."
    )

# lead discovery
elif page == "Automatic Lead Discovery":
    st.title("Automatic Lead Discovery")
    st.caption("Discover businesses using free OpenStreetMap data.")

    with st.form("lead_discovery_form"):
        city = st.text_input("City", placeholder="Example: London")
        country = st.text_input("Country", placeholder="Example: United Kingdom")
        niche = st.text_input(
            "Business Industry",
            placeholder="Example: Dental Clinic, Restaurant, HVAC"
        )
        max_results = st.slider(
            "Maximum businesses",
            min_value=1,
            max_value=50,
            value=20
        )

        search_clicked = st.form_submit_button("Find Businesses")

    if search_clicked:
        if not city.strip() or not country.strip():
            st.error("Please enter city and country.")
        else:
            try:
                with st.spinner("Finding businesses..."):
                    businesses = discover_businesses(
                        city=city,
                        country=country,
                        niche=niche or "Any",
                        max_results=max_results,
                    )

                st.session_state["discovered_businesses"] = businesses

            except Exception as exc:
                st.error(f"Discovery failed: {exc}")

    businesses = st.session_state.get(
        "discovered_businesses", []
    )

    if businesses:
        st.success(f"Found {len(businesses)} businesses.")

        st.dataframe(
            businesses,
            use_container_width=True
        )

        csv_data = pd.DataFrame(businesses).to_csv(
            index=False
        ).encode("utf-8")

        st.download_button(
            "Download CSV",
            data=csv_data,
            file_name="discovered_businesses.csv",
            mime="text/csv",
        )

    elif search_clicked:
        st.info("No businesses found. Try another location or industry.")

# =====================================================
# WEBSITE SEO AUDIT
# =====================================================

elif page == "Website SEO Audit":
    st.subheader("🌐 Real Website SEO Audit")
    st.write(
        "Crawl website pages and identify basic on-page SEO issues."
    )

    with st.form("website_audit_form"):
        website_url = st.text_input(
            "Website URL",
            placeholder="https://example.com",
        )
        max_pages = st.slider(
            "Maximum pages to crawl",
            min_value=1,
            max_value=20,
            value=5,
        )
        audit_clicked = st.form_submit_button(
            "Start Website Audit",
            use_container_width=True,
        )

    if audit_clicked:
        if not website_url.strip():
            st.error("Please enter a website URL.")
        else:
            st.warning(
                "Only crawl websites you own or have permission to audit. "
                "The current crawler is a basic prototype, not yet "
                "hardened against unsafe URLs or all robots.txt restrictions."
            )

            try:
                with st.spinner("Crawling website pages..."):
                    audit = audit_website(
                        website_url.strip(),
                        max_pages=max_pages,
                    )

                st.session_state["website_audit_result"] = audit

            except Exception as error:
                st.error(f"Website audit failed: {error}")

    audit = st.session_state.get("website_audit_result")

    if audit:
        st.divider()
        st.subheader("Website Audit Results")

        st.metric("Pages crawled", audit["pages_crawled"])

        results = audit["results"]

        total_issues = sum(
            len(page.get("issues", []))
            for page in results
        )

        st.metric("Issues detected", total_issues)

        for index, page in enumerate(results, start=1):
            with st.expander(
                f"Page {index}: {page['url']}"
            ):
                st.write("HTTP Status:", page["status_code"])
                st.write("Title:", page["title"] or "Missing")
                st.write(
                    "Meta Description:",
                    page["meta_description"] or "Missing",
                )
                st.write("H1 count:", page["h1_count"])
                st.write("H2 count:", page["h2_count"])
                st.write(
                    "Images missing alt:",
                    page["images_missing_alt"],
                )
                st.write("Internal links:", page["internal_links"])

                if page["issues"]:
                    st.error("Issues found:")
                    for issue in page["issues"]:
                        st.write(f"- {issue}")
                else:
                    st.success("No basic SEO issues detected.")

        report_df = pd.DataFrame(results)

        st.download_button(
            "Download SEO Audit CSV",
            report_df.to_csv(index=False).encode("utf-8"),
            "website_seo_audit.csv",
            "text/csv",
        )

# =====================================================
# TASK ASSIGNMENT
# =====================================================

elif page == "Task Assignment":
    st.subheader("Create a task")

    with st.form("new_task"):
        title = st.text_input("Task title")
        description = st.text_area("Task description")
        assignee = st.selectbox("Assign to", list(EMPLOYEES.keys()))
        priority = st.selectbox("Priority", ["Low", "Medium", "High", "Urgent"], index=1)
        deadline = st.date_input("Deadline", value=date.today() + timedelta(days=1))
        submitted = st.form_submit_button("Create task")

    if submitted:
        if not title.strip() or not description.strip():
            st.error("Enter both a title and a description.")
        else:
            task_id = create_task(
                title, description, assignee, priority, deadline.isoformat(), "Boss"
            )
            sync_task_to_sheet(get_task(task_id))
            st.success(f"Task {task_id} assigned to {assignee}.")
            st.info("Task status: Queued. Open Live Task Board and run the AI Agent.")
            if not sheet_is_configured():
                st.warning("Google Sheets is not configured. Task saved locally.")

    st.divider()
    st.subheader("Assign via Project Manager")
    st.write(
        "The Project Manager is also an assignable role. "
        "Assigning to this role records a coordination task."
    )


# =====================================================
# LIVE TASK BOARD
# =====================================================

elif page == "Live Task Board":
    tasks = list_tasks()

    if not tasks:
        st.info("No tasks yet.")
    else:
        d = pd.DataFrame(tasks)
        f1, f2, f3 = st.columns(3)

        employees = ["All"] + sorted(d["agent_name"].dropna().unique().tolist())
        statuses = ["All", "Queued", "In Progress", "Blocked", "Completed"]
        priorities = ["All", "Low", "Medium", "High", "Urgent"]

        emp = f1.selectbox("Employee", employees)
        status = f2.selectbox("Status", statuses)
        priority = f3.selectbox("Priority", priorities)

        if emp != "All":
            d = d[d.agent_name == emp]
        if status != "All":
            d = d[d.status == status]
        if priority != "All":
            d = d[d.priority == priority]

        st.dataframe(d, use_container_width=True, hide_index=True)

        ids = [int(x) for x in d["id"].tolist()]

        if ids:
            selected = st.selectbox(
                "Open task details",
                ids,
                format_func=lambda x: (
                    f"#{x} — {next(t['title'] for t in tasks if t['id'] == x)}"
                ),
            )

            task = get_task(selected)

            st.markdown(f"**Description:** {task['description']}")
            st.write("Assigned to:", task["agent_name"])
            st.write("Created:", task["created_at"])
            st.write("Deadline:", task["deadline"] or "Not set")
            st.write("Priority:", task["priority"])
            st.write("Current status:", task["status"])
            st.write("Output/result:", task["output_link"] or "No output recorded")
            st.write("Blocked reason:", task["blocked_reason"] or "—")

            if task["status"] in ["Queued", "Blocked"]:
                if st.button("🚀 Run AI Agent", use_container_width=True):
                    with st.spinner(f"{task['agent_name']} is working..."):
                        try:
                            result = execute_task(
                                selected,
                                sync_callback=sync_task_to_sheet,
                            )
                            if result["success"]:
                                st.success("AI task completed successfully!")
                                st.write(result["task"]["output_link"])
                            else:
                                st.error("AI task failed.")
                                st.write(result["task"]["blocked_reason"])
                        except Exception as error:
                            st.error(f"Task execution error: {error}")
                    st.rerun()
            elif task["status"] == "In Progress":
                st.warning("This task is already marked In Progress.")
            elif task["status"] == "Completed":
                st.success("This task has already been completed.")

            with st.expander("Manual task update"):
                with st.form("update_task"):
                    status_options = ["Queued", "In Progress", "Blocked", "Completed"]
                    current_status = task["status"]
                    if current_status not in status_options:
                        current_status = "Queued"

                    new_status = st.selectbox(
                        "Update status",
                        status_options,
                        index=status_options.index(current_status),
                    )
                    output = st.text_area("Output / result", value=task["output_link"] or "")
                    reason = st.text_input(
                        "Reason (required when blocked)",
                        value=task["blocked_reason"] or "",
                    )
                    save_update = st.form_submit_button("Save task update")

                if save_update:
                    if new_status == "Blocked" and not reason.strip():
                        st.error("Please explain why this task is blocked.")
                    else:
                        update_task(selected, new_status, output, reason)
                        sync_task_to_sheet(get_task(selected))
                        st.success("Task updated successfully.")
                        st.rerun()


# =====================================================
# REPORTS & KPIs
# =====================================================

elif page == "Reports & KPIs":
    tasks = list_tasks()
    stats = employee_stats()

    st.subheader("Employee performance (from saved task records)")
    st.dataframe(pd.DataFrame(stats), use_container_width=True, hide_index=True)

    if tasks:
        df = pd.DataFrame(tasks)
        st.subheader("Daily / weekly task summary")

        today = date.today().isoformat()
        week_start = (
            date.today() - timedelta(days=date.today().weekday())
        ).isoformat()

        tasks_created_today = sum(
            1 for t in tasks if (t.get("created_at") or "")[:10] == today
        )
        completed_this_week = sum(
            1 for t in tasks
            if t["status"] == "Completed"
            and (t.get("completed_at") or "")[:10] >= week_start
        )

        st.write(f"Tasks created today: **{tasks_created_today}**")
        st.write(f"Tasks completed this week: **{completed_this_week}**")
        st.bar_chart(df["status"].value_counts())

        st.download_button(
            "Download task report (CSV)",
            df.to_csv(index=False).encode("utf-8"),
            "seo_agency_tasks.csv",
            "text/csv",
        )
    else:
        st.info("Reports will appear when tasks have been recorded.")

    st.caption(
        "Lead, published-content and support-ticket KPIs "
        "require dedicated records and integrations."
    )


# =====================================================
# BOSS / EMPLOYEE CHAT
# =====================================================

elif page == "Boss / Employee Chat":
    chat_roles = (
        ["Project Manager & Proposal Agent"]
        + [name for name in EMPLOYEES if name != "Project Manager & Proposal Agent"]
    )

    role = st.selectbox("Chat with", chat_roles)
    history = chat_history(role)

    for item in history[-30:]:
        with st.chat_message(item["speaker"]):
            st.write(item["message"])

    prompt = st.chat_input(
        "Ask about actual tasks, blocked work, employee output, or create a task…"
    )

    if prompt:
        save_chat(role, "user", prompt)
        new_task_id = try_create_task_from_chat(prompt)

        if new_task_id:
            response = (
                f"Created task #{new_task_id} in the database "
                "with Queued status. Review it in Live Task Board."
            )
            sync_task_to_sheet(get_task(new_task_id))
        else:
            response = answer_boss_question(prompt)

        save_chat(role, "assistant", response)
        st.rerun()


# =====================================================
# EMPLOYEE OVERVIEW
# =====================================================

elif page == "Employee Overview":
    overview = get_employee_overview()
    cols = st.columns(2)

    for i, emp in enumerate(overview):
        with cols[i % 2]:
            with st.container(border=True):
                st.subheader(emp["name"])
                st.caption(emp["role"])
                st.write("Status:", emp["status"])
                st.write("Current task:", emp["current_task"] or "Idle")
                st.write("Today's completed outputs:", emp["today_outputs"])


# =====================================================
# INTEGRATIONS
# =====================================================

elif page == "Integrations":
    st.subheader("Integration status")

    st.write(
        "Google Sheets:",
        "Configured" if sheet_is_configured() else "Not configured",
    )

    email_configured = all(
        key in st.secrets
        for key in [
            "SMTP_HOST",
            "SMTP_PORT",
            "SMTP_USER",
            "SMTP_PASSWORD",
            "BOSS_EMAIL",
        ]
    )

    st.write(
        "Email:",
        "Configured" if email_configured else "Not configured",
    )

    st.info(
        "For reliable daily email, configure an external scheduler "
        "to run python send_daily_email.py once per day."
    )

    if st.button("Send daily report now"):
        try:
            send_daily_report()
            st.success("Daily report sent.")
        except Exception as error:
            st.error(f"Email was not sent: {error}")

    st.subheader("Preview daily report")
    st.code(build_daily_report())

    st.caption(
        "Secrets must be entered in Streamlit Community Cloud "
        "→ App → Settings → Secrets. Never commit real credentials."
    )
