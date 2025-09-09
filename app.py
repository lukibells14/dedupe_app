import streamlit as st
import pandas as pd
import uuid
from datetime import datetime, timedelta
import os

# ---------------- Configuration ----------------
st.set_page_config(page_title="M&A Tracker", layout="wide")

DATA_DIR = os.path.join(".", "data")
PROJECTS_CSV = os.path.join(DATA_DIR, "projects.csv")
UPDATES_CSV = os.path.join(DATA_DIR, "updates.csv")

CATEGORIES = ["Notes from Kaela", "Progress", "Know Notes"]

# ---------------- Utilities ----------------
def ensure_data_files():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(PROJECTS_CSV):
        pd.DataFrame(columns=[
            "id","project_name","company_name","start_date",
            "state","city","created_at","updated_at","is_active"
        ]).to_csv(PROJECTS_CSV, index=False)
    if not os.path.exists(UPDATES_CSV):
        pd.DataFrame(columns=[
            "update_id","project_id","category","content",
            "created_at","updated_at"
        ]).to_csv(UPDATES_CSV, index=False)

def _uuid():
    return str(uuid.uuid4())

@st.cache_data(ttl=5)
def load_projects():
    """Load + migrate: ensure every row has a unique non-empty 'id' and 'is_active'."""
    ensure_data_files()
    df = pd.read_csv(PROJECTS_CSV, dtype=str)
    if df.empty:
        return df

    changed = False

    if "id" not in df.columns:
        df["id"] = [_uuid() for _ in range(len(df))]; changed = True

    df["id"] = df["id"].astype(str).str.strip()
    mask_missing = df["id"].isna() | (df["id"] == "") | (df["id"].str.lower() == "nan")
    if mask_missing.any():
        n = int(mask_missing.sum())
        df.loc[mask_missing, "id"] = [_uuid() for _ in range(n)]
        changed = True

    if df["id"].duplicated().any():
        seen, new_ids = set(), []
        for v in df["id"]:
            v = str(v)
            if v in seen:
                v = _uuid(); changed = True
            seen.add(v); new_ids.append(v)
        df["id"] = new_ids

    if "is_active" not in df.columns:
        df["is_active"] = "True"; changed = True
    df["is_active"] = df["is_active"].fillna("True")

    if changed:
        df.to_csv(PROJECTS_CSV, index=False)
    return df

@st.cache_data(ttl=5)
def load_updates():
    ensure_data_files()
    return pd.read_csv(UPDATES_CSV, dtype=str)

def save_projects(df: pd.DataFrame):
    df.to_csv(PROJECTS_CSV, index=False)
    load_projects.clear()

def save_updates(df: pd.DataFrame):
    df.to_csv(UPDATES_CSV, index=False)
    load_updates.clear()

def now_iso():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def new_id():
    return str(uuid.uuid4())

# ---------------- Robust Router (session_state + query_params) ----------------
def _qp_get(name, default=None):
    if name not in st.query_params:
        return default
    val = st.query_params[name]
    if isinstance(val, (list, tuple)):
        return val[0] if val else default
    return val

def nav_set(page: str, pid: str | None = None):
    st.session_state["nav_page"] = page
    st.session_state["nav_pid"] = pid or ""
    st.query_params.clear()
    st.query_params["page"] = page
    if pid:
        st.query_params["pid"] = pid

def nav_get():
    page = st.session_state.get("nav_page")
    pid = st.session_state.get("nav_pid", "")
    if not page:
        page = _qp_get("page", "home")
        pid = _qp_get("pid", "")
        st.session_state["nav_page"] = page
        st.session_state["nav_pid"] = pid
    return page, pid

def go_home():
    nav_set("home")

def go_detail(pid: str):
    nav_set("detail", pid)

# ---------------- Inline confirmation helper ----------------
def ask_confirm(key_prefix: str, message: str):
    st.warning(message)
    c1, c2 = st.columns([1, 1])
    yes = c1.button("Confirm", key=f"{key_prefix}_yes")
    no  = c2.button("Cancel",  key=f"{key_prefix}_no")
    if yes: return True
    if no:  return False
    return None

def delete_project(project_id: str):
    projs = load_projects()
    ups = load_updates()
    projs = projs[projs["id"] != project_id]
    ups = ups[ups["project_id"] != project_id]
    save_projects(projs)
    save_updates(ups)

def delete_update(update_id: str):
    ups = load_updates()
    ups = ups[ups["update_id"] != update_id]
    save_updates(ups)

# ---------------- Full-screen spinner CSS (any st.spinner) ----------------
def inject_fullscreen_spinner_css():
    st.markdown("""
        <style>
        [data-testid="stSpinner"]{
            position: fixed !important; inset: 0 !important;
            display:flex !important; align-items:center !important; justify-content:center !important;
            background: rgba(255,255,255,0.78) !important; backdrop-filter: blur(2px);
            z-index: 1000 !important;
        }
        [data-testid="stSpinner"] > div { transform: scale(1.15); }
        </style>
    """, unsafe_allow_html=True)

# ---------------- Sidebar: Create New Project ----------------
def sidebar_create_project():
    st.sidebar.header("➕ New M&A Project")
    with st.sidebar.form("create_project_form", clear_on_submit=True):
        project_name = st.text_input("Project Name", key="new_proj_name")
        company_name = st.text_input("Company Name", key="new_comp_name")
        start_date   = st.date_input("Start Date", key="new_start_date")
        state        = st.text_input("State / Province", key="new_state")
        city         = st.text_input("City", key="new_city")
        submitted    = st.form_submit_button("Create Project")
    if submitted:
        if not project_name or not company_name:
            st.sidebar.error("Project Name and Company Name are required.")
        else:
            projects = load_projects()
            pid = new_id()
            created = now_iso()
            new_row = {
                "id": pid,
                "project_name": project_name.strip(),
                "company_name": company_name.strip(),
                "start_date": str(start_date),
                "state": state.strip(),
                "city": city.strip(),
                "created_at": created,
                "updated_at": created,
                "is_active": "True",
            }
            projects = pd.concat([projects, pd.DataFrame([new_row])], ignore_index=True)
            save_projects(projects)
            st.sidebar.success("Project created.")
            go_detail(pid)
            st.rerun()

# ---------------- Components ----------------
def render_projects_table(projects: pd.DataFrame):
    st.subheader("All M&A Projects")

    q = st.text_input("Search by Project or Company", key="project_search").strip().lower()

    df = projects.copy()
    if q:
        df = df[
            df["project_name"].str.lower().str.contains(q, na=False) |
            df["company_name"].str.lower().str.contains(q, na=False)
        ]

    if "updated_at" in df.columns and not df.empty:
        df["_sort"] = pd.to_datetime(df["updated_at"], errors="coerce")
        df = df.sort_values("_sort", ascending=False).drop(columns=["_sort"])

    if df.empty:
        st.info("No projects found.")
        return

    # Header
    hdr = st.columns([2.2, 1.6, 1.3, 1.2, 0.35, 0.45])
    hdr[0].markdown("**Project / Company**")
    hdr[1].markdown("**Start Date**")
    hdr[2].markdown("**Updated**")
    hdr[3].markdown("**Location**")
    hdr[4].markdown("**Open**")
    hdr[5].markdown("**Delete**")
    st.divider()

    # Rows (unique keys guaranteed: use id + enumerate idx)
    for idx, (_, row) in enumerate(df.iterrows()):
        pid = str(row.get("id", "")).strip()
        if pid.lower() == "nan" or pid == "":
            pid = _uuid()

        cols = st.columns([2.2, 1.6, 1.3, 1.2, 0.35, 0.45])
        cols[0].markdown(f"**{row.get('project_name','')}**  \n{row.get('company_name','')}")
        cols[1].markdown(f"{row.get('start_date','')}")
        cols[2].markdown(f"{row.get('updated_at','')}")
        cols[3].markdown(f"{row.get('city','')}, {row.get('state','')}")
        if cols[4].button("➡️", key=f"open_{pid}_{idx}", help="Open detail"):
            go_detail(pid)
            st.rerun()
        if cols[5].button("🗑️", key=f"del_{pid}_{idx}", help="Delete project"):
            st.session_state["pending_delete_project"] = pid

        if st.session_state.get("pending_delete_project") == pid:
            res = ask_confirm(f"confirm_project_{pid}",
                              "Delete this project and all its updates? This cannot be undone.")
            if res is True:
                delete_project(pid)
                st.success("Project deleted.")
                st.session_state["pending_delete_project"] = None
                st.rerun()
            elif res is False:
                st.info("Deletion cancelled.")
                st.session_state["pending_delete_project"] = None

        st.markdown("---")

def metrics_and_recent(projects: pd.DataFrame, updates: pd.DataFrame):
    st.subheader("📊 Overview")
    week_ago = datetime.now() - timedelta(days=7)
    weekly_progress = updates[
        (updates["category"] == "Progress") &
        (pd.to_datetime(updates["created_at"], errors="coerce") >= week_ago)
    ].copy()

    c1, c2, c3 = st.columns(3)
    c1.metric("Total M&A Projects", len(projects))
    c2.metric("Total Updates", len(updates))
    c3.metric("Progress updates (last 7 days)", len(weekly_progress))

    st.markdown("---")
    st.subheader("🗓️ Recent 'Progress' Updates (last 7 days)")
    if weekly_progress.empty:
        st.info("No recent progress updates in the last 7 days.")
    else:
        weekly_progress = weekly_progress.merge(
            projects[["id","project_name","company_name"]],
            left_on="project_id", right_on="id", how="left"
        )
        weekly_progress["_sort"] = pd.to_datetime(weekly_progress["created_at"], errors="coerce")
        weekly_progress = weekly_progress.sort_values("_sort", ascending=False).drop(columns=["_sort"])
        view = weekly_progress[["created_at","project_name","company_name","content"]].rename(columns={
            "created_at":"When","project_name":"Project","company_name":"Company","content":"Update"
        })
        st.dataframe(view, use_container_width=True, hide_index=True)

# ---------------- Pages ----------------
def page_home():
    st.title("M&A Projects — Home")
    projects = load_projects()
    updates = load_updates()
    metrics_and_recent(projects, updates)
    st.markdown("---")
    render_projects_table(projects)

def page_detail(project_id: str):
    projects = load_projects()
    updates = load_updates()
    row = projects[projects["id"] == project_id]
    if row.empty:
        st.error("Project not found.")
        if st.button("Back to Home"):
            go_home(); st.rerun()
        return
    rec = row.iloc[0]

    st.title(f"🗂️ {rec['project_name']}")
    st.caption(f"Company: {rec['company_name']} • Project ID: {rec['id']}")
    top = st.columns([1, 1, 1, 1, 1, 1])
    top[0].markdown(f"**Start Date**\n\n{rec.get('start_date','')}")
    top[1].markdown(f"**Created**\n\n{rec.get('created_at','')}")
    top[2].markdown(f"**Updated**\n\n{rec.get('updated_at','')}")
    if top[4].button("← Back to Home"):
        go_home(); st.rerun()
    if top[5].button("🗑️ Delete Project"):
        st.session_state["pending_delete_project_detail"] = rec["id"]

    if st.session_state.get("pending_delete_project_detail") == rec["id"]:
        res = ask_confirm("confirm_project_detail",
                          "Delete this project and all its updates? This cannot be undone.")
        if res is True:
            delete_project(rec["id"])
            st.success("Project deleted.")
            st.session_state["pending_delete_project_detail"] = None
            go_home(); st.rerun()
        elif res is False:
            st.info("Deletion cancelled.")
            st.session_state["pending_delete_project_detail"] = None

    st.markdown("---")

    # ===== Persisted category selector (radio) =====
    state_key = f"detail_cat_{project_id}"
    default_cat = st.session_state.get(state_key, CATEGORIES[0])
    if default_cat not in CATEGORIES:
        default_cat = CATEGORIES[0]
    selected_cat = st.radio("Category", CATEGORIES,
                            index=CATEGORIES.index(default_cat),
                            horizontal=True, key=state_key)
    st.markdown("")

    # ---- Add update form (above the scrollable list) ----
    with st.form(f"add_{selected_cat}_form", clear_on_submit=True):
        st.markdown(f"**Add {selected_cat} Update**")
        content = st.text_area("Update", key=f"ta_{selected_cat}", height=120)
        submitted = st.form_submit_button("Save Update")
    if submitted:
        if not content.strip():
            st.error("Update content cannot be empty.")
        else:
            with st.spinner("Saving update…"):
                ups = load_updates()
                now = now_iso()
                new_row = {
                    "update_id": new_id(),
                    "project_id": project_id,
                    "category": selected_cat,
                    "content": content.strip(),
                    "created_at": now,
                    "updated_at": now,
                }
                ups = pd.concat([ups, pd.DataFrame([new_row])], ignore_index=True)
                save_updates(ups)
                projs = load_projects()
                projs.loc[projs["id"] == project_id, "updated_at"] = now
                save_projects(projs)
            st.success("Update saved.")
            st.rerun()

    # ===== Scrollable updates list =====
    # Anchor + CSS: style the next block (the updates container) as a scrollbox
    anchor_id = f"updates_anchor_{project_id}_{selected_cat.replace(' ', '_')}"
    st.markdown(f'<div id="{anchor_id}"></div>', unsafe_allow_html=True)
    st.markdown(f"""
        <style>
        /* Make the block immediately after our anchor a scrollable pane */
        div[data-testid="stVerticalBlock"]:has(> div#{anchor_id})
        + div[data-testid="stVerticalBlock"] {{
            max-height: 420px;
            overflow-y: auto;
            border: 1px solid rgba(49,51,63,.2);
            border-radius: 8px;
            padding: 0.5rem 0.75rem;
            background: rgba(0,0,0,0.02);
        }}
        </style>
    """, unsafe_allow_html=True)

    # Actual container rendered right after the anchor (picks up the CSS)
    with st.container():
        # ---- List updates for the selected category (newest first) with inline delete ----
        cat_updates = updates[
            (updates["project_id"] == project_id) & (updates["category"] == selected_cat)
        ].copy()

        if not cat_updates.empty:
            cat_updates["_sort"] = pd.to_datetime(cat_updates["created_at"], errors="coerce")
            cat_updates = cat_updates.sort_values("_sort", ascending=False).drop(columns=["_sort"])

            for _, u in cat_updates.iterrows():
                c = st.columns([3, 2, 0.5])
                c[0].markdown(
                    f"**Created:** {u['created_at']}  \n"
                    f"**Updated:** {u['updated_at']}  \n\n"
                    f"{u['content']}"
                )
                c[1].markdown(f"**Update ID**  \n{u['update_id']}")
                if c[2].button("🗑️", key=f"del_up_{u['update_id']}", help="Delete update"):
                    st.session_state[f"pending_delete_update_{project_id}"] = u["update_id"]
                if st.session_state.get(f"pending_delete_update_{project_id}") == u["update_id"]:
                    res = ask_confirm(f"confirm_update_{u['update_id']}",
                                      "Delete this update? This cannot be undone.")
                    if res is True:
                        delete_update(u["update_id"])
                        st.success("Update deleted.")
                        st.session_state[f"pending_delete_update_{project_id}"] = None
                        st.rerun()
                    elif res is False:
                        st.info("Deletion cancelled.")
                        st.session_state[f"pending_delete_update_{project_id}"] = None
                st.divider()
        else:
            st.info(f"No updates for **{selected_cat}** yet.")

# ---------------- Main ----------------
def main():
    inject_fullscreen_spinner_css()
    sidebar_create_project()
    page, pid = nav_get()
    if page == "detail" and pid:
        page_detail(pid)
    else:
        page_home()

if __name__ == "__main__":
    main()
