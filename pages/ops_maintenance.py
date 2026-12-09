"""Hidden maintenance page (operational tool, not a user role): backup and restore (SDD Table 42).

Unlocked only with ``[ops] maintenance_key`` from Streamlit secrets; disabled when no key is set.
"""

import hmac

import streamlit as st

import config
from core import timeutil
from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import state

guard_page("OPS")
svc = state.services()

st.title("Maintenance")
expected = config.get_maintenance_key()
if not expected:
    st.info("Maintenance is disabled: no maintenance key is configured in Streamlit secrets.")
    st.stop()

if not st.session_state.get("ops_unlocked"):
    with st.form("ops_unlock"):
        key = st.text_input("Maintenance key", type="password")
        if st.form_submit_button("Unlock"):
            if hmac.compare_digest(key.encode(), expected.encode()):
                st.session_state["ops_unlocked"] = True
                st.rerun()
            st.error("Wrong key.")
    st.stop()

ui.section("Create backup", ":material/backup:")
st.caption("A ZIP with a consistent database snapshot, every uploaded file and a checksum manifest. "
           "Store it in the team's backup folder, never in GitHub.")
if st.button("Prepare backup", type="primary", icon=":material/backup:"):
    st.session_state["ops_backup"] = svc.backup.create_backup()
if st.session_state.get("ops_backup"):
    stamp = timeutil.now_riyadh().strftime("%Y%m%d-%H%M")
    st.download_button("Download backup ZIP", st.session_state["ops_backup"],
                       file_name=f"techbridge-backup-{stamp}.zip", mime="application/zip")

ui.section("Restore backup", ":material/restore:")
st.warning("Restoring replaces all current data. The backup is verified first; if verification fails, "
           "nothing is changed.")
upload = st.file_uploader("Backup ZIP", type=["zip"], key="ops_restore_file")
if upload is not None and st.button("Verify and restore", icon=":material/restore:"):
    try:
        manifest = svc.backup.restore(upload.getvalue())
    except DomainError as exc:
        ui.show_error(exc)
    else:
        st.success(f"Backup from {manifest['created_at']} restored "
                   f"({sum(manifest['row_counts'].values())} rows, {len(manifest['files'])} files).")
