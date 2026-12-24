"""Government / Water Supply Authority (KW&SC) Dashboard."""
from __future__ import annotations

from datetime import date, time
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from config.settings import (
    COMPLAINT_STATUSES,
    DRAINAGE_STATUSES,
    MUNICIPAL_AUTHORITY,
    SUPPLY_STATUSES,
    WATER_SOURCES,
)
from services.complaint_service import get_complaints, update_complaint_status
from services.drainage_service import (
    add_drainage_task,
    add_monsoon_item,
    get_drainage_tasks,
    get_monsoon_checklist,
    toggle_monsoon_item,
    update_drainage_task,
)
from services.supply_service import (
    get_areas,
    get_investigation_tasks,
    get_supplies_with_stats,
    record_actual_supply,
    schedule_water_supply,
    update_investigation_task,
    update_supply_status_manual,
)
from services.payment_service import get_tanker_payout_summary, settle_gov_subsidy_to_tanker
from services.tanker_service import get_bookings, get_subsidy_configs
from ui.components import area_neighborhood_picker, show_demo_banner, verification_mini_bar
from ui.theme import kpi_card, render_hero, status_badge


def render_gov_dashboard(user: dict[str, Any]) -> None:
    render_hero(
        "Government / Water Supply Authority Dashboard",
        f"Official Municipal Authority: {MUNICIPAL_AUTHORITY} — Schedule Supply, Monitor Independent Verification & Manage Drainage",
    )
    show_demo_banner()

    supplies = get_supplies_with_stats()
    investigations = get_investigation_tasks()
    complaints = get_complaints()
    drainage = get_drainage_tasks()

    open_inv = sum(1 for i in investigations if i["status"] != "RESOLVED")
    disputed = sum(1 for s in supplies if s["status"] == "DISPUTED")
    confirmed = sum(1 for s in supplies if s["status"] == "RESIDENT CONFIRMED")
    pending = sum(1 for s in supplies if s["status"] in {"PENDING VERIFICATION", "AUTHORITY REPORTED"})

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        kpi_card("Total Supplies", len(supplies))
    with k2:
        kpi_card("Resident Confirmed", confirmed, "ok")
    with k3:
        kpi_card("Awaiting Verification", pending, "warn")
    with k4:
        kpi_card("Disputed Supplies", disputed, "alert" if disputed else "ok")
    with k5:
        kpi_card("Open Investigations", open_inv, "alert" if open_inv else "ok")

    tabs = st.tabs([
        "📊 Overview & Analytics",
        "🗓️ Schedule Supply",
        "🚰 Record Actual Supply",
        "⚠️ Disputed Investigations",
        "📢 Complaints & Leaks",
        "🛠️ Drainage & Monsoon",
        "💰 Subsidy Overview",
    ])

    # Tab 1: Overview
    with tabs[0]:
        c1, c2 = st.columns(2)
        with c1:
            if supplies:
                df_s = pd.DataFrame([{"Status": s["status"], "Area": s["area_name"]} for s in supplies])
                st_counts = df_s["Status"].value_counts().reset_index()
                st_counts.columns = ["Status", "Count"]
                fig = px.pie(st_counts, names="Status", values="Count", title="Water Supply Verification Status Breakdown", hole=0.45)
                fig.update_layout(height=320)
                st.plotly_chart(fig, use_container_width=True)
        with c2:
            if complaints:
                df_c = pd.DataFrame([{"Type": c["complaint_type"], "Severity": c["severity"]} for c in complaints])
                fig2 = px.histogram(df_c, x="Type", color="Severity", title="Complaints by Category & Severity", barmode="stack")
                fig2.update_layout(height=320)
                st.plotly_chart(fig2, use_container_width=True)

        st.markdown("### All Water Supply Records & Independent Verification Counts")
        status_flt = st.selectbox("Filter by status", ["ALL"] + SUPPLY_STATUSES, key="gov_ov_st")
        rows = get_supplies_with_stats(status=status_flt)
        for s in rows:
            with st.container(border=True):
                c1, c2 = st.columns([3, 1.4])
                with c1:
                    demo_tag = " *(Demo)*" if s.get("is_demo") else ""
                    st.markdown(f"**{s['supply_code']}** — {s['area_name']} / {s.get('neighborhood_name') or 'All'}{demo_tag} &nbsp; {status_badge(s['status'])}", unsafe_allow_html=True)
                    st.caption(
                        f"Source: {s['source']} | **Scheduled:** {s['scheduled_date']} {s.get('scheduled_time') or ''} | "
                        f"**Actual:** {s.get('actual_date') or 'Not yet recorded'} {s.get('actual_time') or ''} | Duration: {s.get('duration_hours') or 'N/A'} hrs"
                    )
                    verification_mini_bar(s["stats"])
                with c2:
                    allowed_manual = ["SCHEDULED", "AUTHORITY REPORTED", "PENDING VERIFICATION", "DISPUTED", "CANCELLED"]
                    cur_idx = allowed_manual.index(s["status"]) if s["status"] in allowed_manual else 0
                    new_st = st.selectbox("Update Status", allowed_manual, index=cur_idx, key=f"gov_st_{s['id']}")
                    if st.button("Save Status", key=f"gov_sv_{s['id']}", use_container_width=True):
                        try:
                            update_supply_status_manual(user, int(s["id"]), new_st)
                            st.success("Status updated (Note: RESIDENT CONFIRMED requires resident votes).")
                            st.rerun()
                        except ValueError as err:
                            st.error(str(err))

    # Tab 2: Schedule supply
    with tabs[1]:
        st.markdown("### 🗓️ Schedule a New Water Supply Cycle")
        st.caption("Scheduled supplies remain clearly labeled **SCHEDULED** until actual delivery is reported and residents verify.")
        aid, hid, aname, hname = area_neighborhood_picker("gov_sched")
        with st.form("gov_schedule_form"):
            c1, c2 = st.columns(2)
            with c1:
                source = st.selectbox("Water Source Category", WATER_SOURCES)
                sdate = st.date_input("Scheduled Date", value=date.today())
                stime = st.time_input("Scheduled Start Time", value=time(6, 0))
            with c2:
                dur = st.number_input("Expected Duration (hours)", min_value=0.5, max_value=48.0, value=4.0, step=0.5)
                cov = st.text_input("Expected Coverage", placeholder="e.g. Blocks A–D (~5,000 households)")
                gallons = st.number_input("Expected Quantity (Gallons, optional)", min_value=0, value=300000, step=10000)
            notes = st.text_area("Authority Notes")
            submit_s = st.form_submit_button("Publish Scheduled Supply", type="primary")
        if submit_s and aid is not None:
            sid = schedule_water_supply(
                user=user, area_id=aid, neighborhood_id=hid, source=source,
                scheduled_date=str(sdate), scheduled_time=stime.strftime("%H:%M"),
                duration_hours=float(dur), expected_coverage=cov,
                expected_gallons=int(gallons) if gallons else None, notes=notes,
            )
            st.success(f"Supply scheduled (ID #{sid}) for {aname}. Registered area residents have been notified.")

    # Tab 3: Record actual supply
    with tabs[2]:
        st.markdown("### 🚰 Record Actual Water Supply Delivery")
        st.info("Authority-reported delivery records are **NOT automatically verified**. They enter **PENDING VERIFICATION** and ask registered residents: *'Did water arrive in your area?'*")
        eligible = [s for s in supplies if s["status"] in {"SCHEDULED", "AUTHORITY REPORTED", "PENDING VERIFICATION"}]
        if not eligible:
            st.info("No scheduled supply records awaiting actual delivery update.")
        else:
            opts = {f"{s['supply_code']} — {s['area_name']} ({s['scheduled_date']}) [{s['status']}]": s for s in eligible}
            chosen_lbl = st.selectbox("Select Supply Record", list(opts.keys()), key="act_sup_sel")
            sel = opts[chosen_lbl]
            with st.form("gov_actual_form"):
                c1, c2 = st.columns(2)
                with c1:
                    adate = st.date_input("Actual Supply Date", value=date.today())
                    atime = st.time_input("Actual Start Time", value=time(7, 0))
                with c2:
                    dur = st.number_input("Actual Duration (hours)", min_value=0.5, max_value=48.0, value=float(sel.get("duration_hours") or 4.0), step=0.5)
                    gallons = st.number_input("Reported Quantity (Gallons)", min_value=0, value=int(sel.get("expected_gallons") or 250000), step=10000)
                cov = st.text_input("Coverage Description", value=sel.get("expected_coverage") or "")
                notes = st.text_area("Field / Valve Officer Notes", value=sel.get("notes") or "")
                submit_a = st.form_submit_button("Submit Actual Supply & Notify Residents", type="primary")
            if submit_a:
                record_actual_supply(
                    user=user, supply_id=int(sel["id"]), actual_date=str(adate),
                    actual_time=atime.strftime("%H:%M"), duration_hours=float(dur),
                    expected_coverage=cov, expected_gallons=int(gallons) if gallons else None, notes=notes,
                )
                st.success(f"Actual supply recorded for {sel['supply_code']} as **PENDING VERIFICATION**. Residents notified.")
                st.rerun()

    # Tab 4: Disputed investigations
    with tabs[3]:
        st.markdown("### ⚠️ Disputed Supply Investigations")
        if not investigations:
            st.success("No disputed supply investigation tasks at this time.")
        else:
            for inv in investigations:
                with st.container(border=True):
                    st.markdown(f"**#{inv['id']} — {inv['title']}** &nbsp; {status_badge(inv['status'])}", unsafe_allow_html=True)
                    st.caption(f"Area: **{inv['area_name']}** | Supply: `{inv['supply_code']}` | Priority: {inv['priority']}")
                    st.write(inv["reason"])
                    with st.form(f"inv_form_{inv['id']}"):
                        c1, c2 = st.columns(2)
                        with c1:
                            new_ist = st.selectbox("Investigation Status", ["OPEN", "IN PROGRESS", "RESOLVED"], index=["OPEN", "IN PROGRESS", "RESOLVED"].index(inv["status"]) if inv["status"] in {"OPEN", "IN PROGRESS", "RESOLVED"} else 0)
                            assigned = st.text_input("Assigned Team / Officer", value=inv.get("assigned_to") or "")
                        with c2:
                            alt_arr = st.text_area("Suggested Alternative Arrangement", value=inv.get("alternative_arrangement") or "", height=70)
                        res_notes = st.text_area("Investigation Progress / Resolution Notes", value=inv.get("resolution_notes") or "", height=70)
                        if st.form_submit_button("Update Investigation"):
                            update_investigation_task(user, int(inv["id"]), new_ist, assigned, alt_arr, res_notes)
                            st.success("Investigation updated.")
                            st.rerun()

    # Tab 5: Complaints & Leaks
    with tabs[4]:
        st.markdown("### 📢 Citizen Complaints, Shortage & Leakage Review")
        flt = st.selectbox("Filter Complaints", ["ALL"] + COMPLAINT_STATUSES, key="gov_cmp_flt")
        cmps = get_complaints(status=flt)
        for c in cmps:
            with st.container(border=True):
                col1, col2 = st.columns([2.6, 1.4])
                with col1:
                    st.markdown(f"**{c['ticket_code']}** — {c['title']} &nbsp; {status_badge(c['status'])}", unsafe_allow_html=True)
                    st.caption(f"{c['area_name']} ({c.get('neighborhood_name') or 'General'}) | Type: **{c['complaint_type']}** | Severity: **{c['severity']}** | Reporter: {c.get('reporter_name') or 'Anonymous'}")
                    st.write(c["description"])
                    if c.get("ai_vision_summary"):
                        st.info(f"🤖 AI Vision Assessment: {c['ai_vision_summary']}")
                with col2:
                    if c.get("photo_path"):
                        try:
                            st.image(c["photo_path"], caption="Uploaded Photo", use_container_width=True)
                        except Exception:
                            st.caption("Photo file unavailable.")
                    new_cst = st.selectbox("Status", COMPLAINT_STATUSES, index=COMPLAINT_STATUSES.index(c["status"]) if c["status"] in COMPLAINT_STATUSES else 0, key=f"gc_st_{c['id']}")
                    anote = st.text_input("Authority note", value=c.get("assigned_notes") or "", key=f"gc_nt_{c['id']}")
                    if st.button("Update Ticket", key=f"gc_btn_{c['id']}", use_container_width=True):
                        update_complaint_status(user, int(c["id"]), new_cst, anote)
                        st.success("Complaint updated.")
                        st.rerun()

    # Tab 6: Drainage & Monsoon
    with tabs[5]:
        st.markdown("### 🛠️ Drainage & Nala Maintenance")
        with st.expander("➕ Add Drainage / Nala Task"):
            areas = get_areas()
            area_map = {a["name"]: int(a["id"]) for a in areas}
            with st.form("add_drain_form"):
                c1, c2 = st.columns(2)
                with c1:
                    d_area = st.selectbox("Area", list(area_map.keys()))
                    nala = st.text_input("Nala / Drain Name", placeholder="e.g. Gujjar Nala Sector 4")
                    ttype = st.text_input("Task Type", value="Pre-Monsoon Desilting")
                with c2:
                    prio = st.selectbox("Priority", ["Low", "Medium", "High", "Critical"], index=2)
                    sdate = st.date_input("Scheduled Date", value=date.today())
                    team = st.text_input("Assigned Team", value="KW&SC / Municipal Drainage Crew")
                notes = st.text_area("Notes", height=60)
                if st.form_submit_button("Create Task", type="primary") and nala.strip():
                    add_drainage_task(user, area_map[d_area], nala, ttype, prio, str(sdate), team, notes)
                    st.success("Drainage task added.")
                    st.rerun()

        for d in drainage:
            with st.container(border=True):
                c1, c2 = st.columns([2.8, 1.4])
                with c1:
                    st.markdown(f"**{d['nala_or_drain_name']}** ({d['area_name']}) &nbsp; {status_badge(d['status'])}", unsafe_allow_html=True)
                    st.caption(f"Task: {d['task_type']} | Priority: **{d['priority']}** | Team: {d.get('assigned_team')} | Monsoon Ready: {'✅ Yes' if d['monsoon_ready'] else '❌ Not Yet'}")
                with c2:
                    nst = st.selectbox("Status", DRAINAGE_STATUSES, index=DRAINAGE_STATUSES.index(d["status"]) if d["status"] in DRAINAGE_STATUSES else 0, key=f"dr_st_{d['id']}")
                    mr = st.checkbox("Monsoon Ready", value=bool(d["monsoon_ready"]), key=f"dr_mr_{d['id']}")
                    if st.button("Update", key=f"dr_btn_{d['id']}", use_container_width=True):
                        update_drainage_task(user, int(d["id"]), nst, mr, d.get("notes") or "")
                        st.rerun()

        st.divider()
        st.markdown("### 🌧️ Monsoon Preparedness Checklist")
        checklist = get_monsoon_checklist()
        done_cnt = sum(1 for m in checklist if m["is_completed"])
        if checklist:
            st.progress(done_cnt / len(checklist), text=f"Readiness Progress: {done_cnt}/{len(checklist)} completed ({done_cnt/len(checklist)*100:.0f}%)")
        for m in checklist:
            checked = st.checkbox(
                f"[{m['area_name']}] **{m['item_name']}** — *{m['category']}* ({m.get('responsible_unit') or 'Team'})",
                value=bool(m["is_completed"]),
                key=f"mc_{m['id']}",
            )
            if bool(checked) != bool(m["is_completed"]):
                toggle_monsoon_item(user, int(m["id"]), bool(checked))
                st.rerun()

        with st.expander("➕ Add Checklist Item"):
            areas = get_areas()
            area_map = {a["name"]: int(a["id"]) for a in areas}
            with st.form("add_mc_form"):
                ma = st.selectbox("Area", list(area_map.keys()), key="mc_area")
                mi = st.text_input("Preparedness Item")
                mc = st.selectbox("Category", ["Drainage", "Equipment", "Coastal", "Response", "Public Alert"])
                mr = st.text_input("Responsible Unit", value="Emergency Readiness Cell")
                if st.form_submit_button("Add Item") and mi.strip():
                    add_monsoon_item(user, area_map[ma], mi, mc, mr)
                    st.rerun()

    # Tab 7: Subsidy Overview & Direct-to-Tanker Payout Settlement
    with tabs[6]:
        st.markdown("### 💰 Configured Tanker Subsidies & Direct-to-Tanker Payouts (Illustrative)")
        st.caption(
            "In the direct subsidy model, residents pay their share (e.g., 50%) and KW&SC / Government "
            "pays the subsidy share **directly to the tanker owner**. Demo settlements are simulated."
        )
        ps = get_tanker_payout_summary(None)
        c1, c2, c3 = st.columns(3)
        with c1:
            kpi_card("Gov Subsidy Pending", f"Rs. {ps['gov_pending']:,.0f}", "alert" if ps["gov_pending"] else "ok")
        with c2:
            kpi_card("Gov Paid Directly to Tankers", f"Rs. {ps['gov_paid_to_tanker']:,.0f}", "ok")
        with c3:
            kpi_card("Resident Share Collected", f"Rs. {ps['resident_paid']:,.0f}", "ok")

        st.markdown("#### 🏦 Direct Subsidy Settlement Queue")
        sub_bookings = [b for b in get_bookings() if float(b["subsidy_applied_pkr"]) > 0]
        if not sub_bookings:
            st.info("No subsidized tanker bookings in queue.")
        else:
            for b in sub_bookings:
                with st.container(border=True):
                    c1, c2 = st.columns([2.6, 1.5])
                    with c1:
                        st.markdown(
                            f"**{b['booking_code']}** → **{b['business_name']}** &nbsp; {status_badge(b.get('gov_settlement_status') or 'PENDING GOV PAYMENT')}",
                            unsafe_allow_html=True,
                        )
                        st.caption(
                            f"Normal: Rs. {b['normal_price_pkr']:,.0f} | Resident Share: Rs. {b['customer_price_pkr']:,.0f} ({b.get('customer_payment_status') or 'UNPAID'}) | "
                            f"**Gov Direct Subsidy: Rs. {b['subsidy_applied_pkr']:,.0f}**"
                        )
                        if b.get("gov_settlement_ref"):
                            st.caption(f"Voucher Ref: `{b['gov_settlement_ref']}` | By: {b.get('gov_settled_by') or '—'}")
                    with c2:
                        vref = st.text_input("Treasury Voucher Ref (optional)", value=b.get("gov_settlement_ref") or "", key=f"gv_ref_{b['id']}")
                        b1, b2 = st.columns(2)
                        with b1:
                            if st.button("Approve", key=f"gv_app_{b['id']}", use_container_width=True):
                                ok, msg = settle_gov_subsidy_to_tanker(user, int(b["id"]), "APPROVED", vref)
                                st.success(msg) if ok else st.error(msg)
                                st.rerun()
                        with b2:
                            if st.button("Mark Paid", key=f"gv_paid_{b['id']}", type="primary", use_container_width=True):
                                ok, msg = settle_gov_subsidy_to_tanker(user, int(b["id"]), "PAID TO TANKER", vref)
                                st.success(msg) if ok else st.error(msg)
                                st.rerun()

        st.divider()
        st.markdown("#### Configured Subsidy Rules")
        subs = get_subsidy_configs()
        if subs:
            df_sub = pd.DataFrame([
                {
                    "Name": s["name"],
                    "Area": s.get("area_name") or "All Karachi",
                    "Capacity (gal)": f"{s['min_capacity_gallons']:,}–{s['max_capacity_gallons']:,}",
                    "Type": s["subsidy_type"],
                    "Value": s["subsidy_value"],
                    "Max Cap (PKR)": s["max_subsidy_pkr"],
                    "Monthly Quota": s["monthly_quota_per_user"],
                    "Active": bool(s["is_active"]),
                }
                for s in subs
            ])
            st.dataframe(df_sub, use_container_width=True, hide_index=True)
