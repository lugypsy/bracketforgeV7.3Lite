# app.py — BracketForge v7.3 (LITE)
# New: Mode toggle (Bracket Targets vs Energy Window)
# - Bracket Targets: match SB/Mag targets for 13/19/25 exactly; maximize points; respect capabilities.
# - Energy Window: time-based with regen (as in v7.2).
# Also: strict capability gating + invalid-role warnings.

import io, csv
from typing import List, Dict, Tuple
import streamlit as st

EXCEL_SUPPORT = False
if EXCEL_SUPPORT:
    try:
        import pandas as pd
    except Exception:
        pd = None
else:
    pd = None

st.set_page_config(page_title="BracketForge v7.3", page_icon="⚔️", layout="wide")
st.title("⚔️ BracketForge — War Role Calculator (v7.3, LITE)")

# --- Points matrices (1–20)
LEVELS = list(range(1, 21))
MAG_POINTS = [300,330,365,400,440,485,535,590,650,715,785,865,950,1045,1150,1265,1390,1530,1685,1855]
SB_POINTS  = [700,850,1000,1150,1300,1450,1600,1750,1900,2050,2200,2300,2500,2650,2800,2950,3100,3250,3400,3550]
MAG_LOOKUP = {lvl: pts for lvl, pts in zip(LEVELS, MAG_POINTS)}
SB_LOOKUP  = {lvl: pts for lvl, pts in zip(LEVELS, SB_POINTS)}
def pts_mag(level): 
    try: return MAG_LOOKUP.get(int(level), 0)
    except: return 0
def pts_sb(level):
    try: return SB_LOOKUP.get(int(level), 0)
    except: return 0

# --- Roles
ROLES = ["SB-only (3 SB)", "1 SB + 7 Mag", "2 SB + 3 Mag", "Mag-only (10 Mag)"]
ROLE_DEFS = {
    "SB-only (3 SB)":     {"sb": 3, "mag": 0, "e": (7,0)},
    "1 SB + 7 Mag":       {"sb": 1, "mag": 7, "e": (7,14)},
    "2 SB + 3 Mag":       {"sb": 2, "mag": 3, "e": (14,6)},
    "Mag-only (10 Mag)":  {"sb": 0, "mag":10, "e": (0,20)},
}
def role_requires_sb(role): return role in ("SB-only (3 SB)","1 SB + 7 Mag","2 SB + 3 Mag")
def role_requires_mag(role): return role in ("Mag-only (10 Mag)","1 SB + 7 Mag","2 SB + 3 Mag")
def allowed_roles_for_player(sb_lv, mag_lv):
    ok = []
    if sb_lv>0: ok.append("SB-only (3 SB)")
    if mag_lv>0: ok.append("Mag-only (10 Mag)")
    if sb_lv>0 and mag_lv>0:
        ok.append("2 SB + 3 Mag"); ok.append("1 SB + 7 Mag")
    return ok

# --- Sidebar: mode & shared controls
st.sidebar.header("Mode")
mode = st.sidebar.radio("Choose planning mode", ["Bracket Targets (13/19/25)", "Energy Window"], index=0)

st.sidebar.header("Roster size")
team_size = st.sidebar.number_input("How many players?", 1, 100, 25, 1)

# --- Bracket mode controls
BRACKETS = {"25": {"sb":39,"mag":123,"cycles":39,"kills":40},
            "19": {"sb":29,"mag":93, "cycles":29,"kills":30},
            "13": {"sb":20,"mag":66, "cycles":20,"kills":21}}
if mode.startswith("Bracket"):
    bracket = st.sidebar.selectbox("Bracket", ["25","19","13"], index=0)
    jp_energy = st.sidebar.number_input("JP energy per player", 1, 30, 21, 1)
    auto_btn = st.sidebar.button("⚡ Auto-Assign (match bracket targets)")

# --- Energy window controls
else:
    duration_min = st.sidebar.number_input("Play window (minutes)", 5, 120, 30, 5)
    regen_mode = st.sidebar.selectbox("Energy regen", ["Standard (1 per 3 min)","GLW (1 per 1 min)","Custom"], index=0)
    if regen_mode=="Standard (1 per 3 min)": tick_minutes=3
    elif regen_mode=="GLW (1 per 1 min)": tick_minutes=1
    else: tick_minutes = st.sidebar.number_input("Custom: 1 energy every ... minutes", 1, 10, 3, 1)
    energy_cap = st.sidebar.number_input("Energy cap per player", 1, 50, 21, 1)
    start_energy = st.sidebar.number_input("Starting energy per player", 0, 50, 21, 1)
    reserve_opener = st.sidebar.checkbox("Reserve 6× Mag for opener", True)
    objective = st.sidebar.selectbox("Auto-assign objective", ["Max Points","Max SB casts","Best Points per Energy"], 0)
    auto_btn = st.sidebar.button("⚡ Auto-Assign (optimize for objective)")

# --- Roster I/O (session state)
DATA_KEY = "roster_v7_3_lite"
if DATA_KEY not in st.session_state:
    st.session_state[DATA_KEY] = [{"name": f"Player {i}", "sb_level":0, "mag_level":0, "role":"— Select —"} for i in range(1,team_size+1)]
def normalize(rows):
    out=[]
    for r in rows:
        name=str(r.get("name","")).strip()
        try: sb=int(r.get("sb_level",0))
        except: sb=0
        try: mg=int(r.get("mag_level",0))
        except: mg=0
        role=r.get("role","— Select —")
        out.append({"name":name,"sb_level":sb,"mag_level":mg,"role":role if role in ["— Select —"]+ROLES else "— Select —"})
    return out

st.subheader("Roster")
if EXCEL_SUPPORT:
    upload = st.file_uploader("Upload CSV/Excel (headers: name, sb_level, mag_level, role [optional])", type=["csv","xlsx"])
else:
    upload = st.file_uploader("Upload CSV (headers: name, sb_level, mag_level, role [optional])", type=["csv"])

if upload:
    try:
        if upload.name.lower().endswith(".csv"):
            text = upload.read().decode("utf-8"); import io as _io
            st.session_state[DATA_KEY] = normalize(list(csv.DictReader(_io.StringIO(text))))
        else:
            if pd is None: st.error("Excel parsing not available."); 
            else:
                df = pd.read_excel(upload)
                df = df.rename(columns={c:c.strip().lower() for c in df.columns})
                for c in ["name","sb_level","mag_level"]:
                    if c not in df.columns: df[c]=("" if c=="name" else 0)
                if "role" not in df.columns: df["role"]="— Select —"
                st.session_state[DATA_KEY] = normalize(df[["name","sb_level","mag_level","role"]].to_dict("records"))
        team_size = len(st.session_state[DATA_KEY])
        st.info(f"Detected team size: **{team_size}**")
    except Exception as e:
        st.error(f"Upload error: {e}")

# Resize on team_size change
cur=len(st.session_state[DATA_KEY])
if team_size!=cur:
    if team_size>cur:
        st.session_state[DATA_KEY]+= [{"name": f"Player {i}", "sb_level":0, "mag_level":0, "role":"— Select —"} for i in range(cur+1, team_size+1)]
    else:
        st.session_state[DATA_KEY]=st.session_state[DATA_KEY][:team_size]

edited = st.data_editor(
    st.session_state[DATA_KEY],
    num_rows="dynamic", use_container_width=True, hide_index=True,
    column_config={
        "name": st.column_config.TextColumn("Name", width="medium"),
        "sb_level": st.column_config.NumberColumn("SB Level", min_value=0, max_value=20, step=1),
        "mag_level": st.column_config.NumberColumn("Mag Level", min_value=0, max_value=20, step=1),
        "role": st.column_config.SelectboxColumn("Assigned Role", options=["— Select —"]+ROLES)
    },
    key="editor_v7_3_lite"
)
st.session_state[DATA_KEY]=edited

# --- Evaluation helpers
def evaluate(role, sb_lv, mg_lv, energy_spendable):
    # invalid role -> zeros
    if role_requires_sb(role) and sb_lv<=0: return 0,0,0,0,0
    if role_requires_mag(role) and mg_lv<=0: return 0,0,0,0,0
    if role=="SB-only (3 SB)":
        sb=energy_spendable//7; mg=0
    elif role=="Mag-only (10 Mag)":
        sb=0; mg=energy_spendable//2
    elif role=="2 SB + 3 Mag":
        units=energy_spendable//20; sb=2*units; mg=3*units
    elif role=="1 SB + 7 Mag":
        units=energy_spendable//21; sb=1*units; mg=7*units
    else:
        sb=mg=0
    sb_pts = sb*pts_sb(sb_lv); mg_pts=mg*pts_mag(mg_lv)
    e_used = sb*7 + mg*2
    return sb,mg,sb_pts,mg_pts,e_used

def value_for(role, sb_lv, mg_lv):  # bracket value: fixed casts per role
    cfg=ROLE_DEFS[role]; sb=cfg["sb"]; mg=cfg["mag"]
    return sb*pts_sb(sb_lv)+mg*pts_mag(mg_lv)

# --- Auto-assign actions
if auto_btn and mode.startswith("Bracket"):
    # target counts
    TSB=BRACKETS[bracket]["sb"]; TMG=BRACKETS[bracket]["mag"]
    n=len(st.session_state[DATA_KEY])
    sb_cap_idx=[i for i,r in enumerate(st.session_state[DATA_KEY]) if r["sb_level"]>0]
    def pick_top(candidates, key, k, used):
        order=sorted((i for i in candidates if i not in used), key=lambda j: key(j), reverse=True)
        return order[:k]
    best_roles=None; best_pts=-1
    # Enumerate a,b,c,d (SB-only, 1+7, 2+3, Mag-only)
    for a in range(0, TSB//3 + 1):
        rem_sb = TSB - 3*a
        for c in range(0, rem_sb//2 + 1):
            b = rem_sb - 2*c
            if b<0: continue
            mag_needed = TMG - (7*b + 3*c)
            if mag_needed<0 or mag_needed%10!=0: continue
            d = mag_needed//10
            if a+b+c+d != n: 
                # allow <= n and leave some unassigned? prefer exact n
                if a+b+c+d > n: continue
            if a+b+c > len(sb_cap_idx): continue
            used=set(); roles=["— Select —"]*n; points=0
            # Precompute player values per role
            def val(i, role): 
                r=st.session_state[DATA_KEY][i]; return value_for(role, r["sb_level"], r["mag_level"])
            # SB-only
            chosen=pick_top(sb_cap_idx, lambda j: val(j,"SB-only (3 SB)"), a, used)
            if len(chosen)<a: continue
            for i in chosen: roles[i]="SB-only (3 SB)"; used.add(i); points+=val(i,"SB-only (3 SB)")
            # 2+3
            chosen=pick_top(sb_cap_idx, lambda j: val(j,"2 SB + 3 Mag"), c, used)
            if len(chosen)<c: continue
            for i in chosen: roles[i]="2 SB + 3 Mag"; used.add(i); points+=val(i,"2 SB + 3 Mag")
            # 1+7
            chosen=pick_top(sb_cap_idx, lambda j: val(j,"1 SB + 7 Mag"), b, used)
            if len(chosen)<b: continue
            for i in chosen: roles[i]="1 SB + 7 Mag"; used.add(i); points+=val(i,"1 SB + 7 Mag")
            # Mag-only
            remain=[i for i in range(n) if i not in used and st.session_state[DATA_KEY][i]["mag_level"]>0]
            if len(remain)<d: continue
            chosen=pick_top(remain, lambda j: val(j,"Mag-only (10 Mag)"), d, used)
            for i in chosen: roles[i]="Mag-only (10 Mag)"; used.add(i); points+=val(i,"Mag-only (10 Mag)")
            # If fewer than n assigned, leave the rest as — Select —
            if points>best_pts:
                best_pts=points; best_roles=roles
    if best_roles is None:
        st.error("No feasible exact assignment found (check SB-capable count and Mag levels). You can assign manually.")
    else:
        # Write roles back
        st.session_state[DATA_KEY]=[{**r,"role":best_roles[i]} for i,r in enumerate(st.session_state[DATA_KEY])]
        st.success(f"Assigned roles to match bracket {bracket} targets.")
        st.experimental_rerun()

if auto_btn and mode.startswith("Energy"):
    # energy mode objective-based (same as v7.2)
    duration_min = duration_min  # already defined
    def spendable(start, cap, mins, tick): return min(start, cap) + (mins//tick)
    spend=spendable(start_energy, energy_cap, duration_min, tick_minutes)
    def auto_assign(rows):
        out=[]
        for r in rows:
            allowed = allowed_roles_for_player(r["sb_level"], r["mag_level"])
            if not allowed: out.append({**r,"role":"— Select —"}); continue
            best=None; best_score=None
            for role in allowed:
                sb,mg,sbp,mgp,e=evaluate(role, r["sb_level"], r["mag_level"], spend)
                tot=sbp+mgp; ppe=(tot/e) if e>0 else 0.0
                if objective=="Max Points": score=(tot,sb,mg)
                elif objective=="Max SB casts": score=(sb,tot,mg)
                else: score=(ppe,sb,tot)
                if (best_score is None) or (score>best_score): best_score=score; best=role
            out.append({**r,"role":best})
        return out
    st.session_state[DATA_KEY]=auto_assign(st.session_state[DATA_KEY])
    st.success(f"Auto-assign complete. Spendable energy per player ≈ {spend}.")
    st.experimental_rerun()

# --- Compute & display (per mode)
def invalid_reasons(role, sb_lv, mg_lv):
    issues=[]
    if role_requires_sb(role) and sb_lv<=0: issues.append("SB Level=0")
    if role_requires_mag(role) and mg_lv<=0: issues.append("Mag Level=0")
    return issues

st.subheader("Summary")

if mode.startswith("Bracket"):
    meta=BRACKETS[bracket]; TSB=meta["sb"]; TMG=meta["mag"]
    # Totals from assigned roles (fixed, not energy-window)
    total_sb=sum(ROLE_DEFS.get(r["role"],{"sb":0})["sb"] for r in st.session_state[DATA_KEY])
    total_mag=sum(ROLE_DEFS.get(r["role"],{"mag":0})["mag"] for r in st.session_state[DATA_KEY])
    total_pts=sum(value_for(r["role"], r["sb_level"], r["mag_level"]) for r in st.session_state[DATA_KEY])
    # Energy
    e_used=sum(ROLE_DEFS.get(r["role"],{"e":(0,0)})["e"][0] + ROLE_DEFS.get(r["role"],{"e":(0,0)})["e"][1] for r in st.session_state[DATA_KEY])
    e_avail=team_size*jp_energy
    d_sb=total_sb-TSB; d_mag=total_mag-TMG
    c1,c2,c3=st.columns(3)
    c1.metric("Target SB", TSB, d_sb)
    c2.metric("Target Mag", TMG, d_mag)
    c3.metric("Grand Total Points", int(total_pts))
    c4,c5=st.columns(2)
    c4.metric("Energy used", int(e_used))
    c5.metric("Energy available", int(e_avail))
    st.caption("Bracket mode uses fixed per-player JP energy (default 21). No regen in this calculation.")
    # Kills / cycles
    c6,c7=st.columns(2)
    c6.metric("Cycles (SB + 3×Mag)", meta["cycles"])
    c7.metric("Kills (incl. opener)", meta["kills"])
    # Validation warnings
    invalid=[(r["name"],r["role"],", ".join(invalid_reasons(r["role"],r["sb_level"],r["mag_level"]))) 
             for r in st.session_state[DATA_KEY] if r["role"]!="— Select —" and invalid_reasons(r["role"],r["sb_level"],r["mag_level"])]
    if invalid:
        with st.expander(f"⚠️ {len(invalid)} invalid role assignment(s) — casts/points ignored for those players", expanded=True):
            for name, role, reason in invalid[:50]:
                st.write(f"- **{name}** → **{role}** ({reason})")
    # Plan table
    st.divider(); st.subheader("Plan Details")
    rows=[]
    for r in st.session_state[DATA_KEY]:
        sb=ROLE_DEFS.get(r["role"],{"sb":0})["sb"]; mg=ROLE_DEFS.get(r["role"],{"mag":0})["mag"]
        rows.append({
            "name":r["name"],"sb_level":r["sb_level"],"mag_level":r["mag_level"],"role":r["role"],
            "sb_casts":sb,"mag_casts":mg,"pts_per_sb":pts_sb(r["sb_level"]),"pts_per_mag":pts_mag(r["mag_level"]),
            "sb_points":sb*pts_sb(r["sb_level"]),"mag_points":mg*pts_mag(r["mag_level"]),
            "player_points": sb*pts_sb(r["sb_level"]) + mg*pts_mag(r["mag_level"])
        })
    st.dataframe(rows, use_container_width=True, hide_index=True)
    # Download
    import io as _io
    buf=_io.StringIO(); w=csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else []); 
    w.writeheader(); [w.writerow(x) for x in rows]
    st.download_button("Download Plan CSV", data=buf.getvalue().encode("utf-8"), file_name="bracketforge_v7_3_bracket_plan.csv", mime="text/csv")

else:
    # Energy window compute
    def spendable(start, cap, mins, tick): return min(start, cap) + (mins//tick)
    spend=spendable(start_energy, energy_cap, duration_min, tick_minutes)
    per=[]; SB=MG=SBP=MGP=E=0; invalid_list=[]
    for r in st.session_state[DATA_KEY]:
        issues=invalid_reasons(r["role"], r["sb_level"], r["mag_level"])
        if issues and r["role"]!="— Select —": invalid_list.append((r["name"],r["role"],", ".join(issues)))
        sb,mg,sbp,mgp,e = evaluate(r["role"], r["sb_level"], r["mag_level"], spend)
        SB+=sb; MG+=mg; SBP+=sbp; MGP+=mgp; E+=e
        per.append({"name":r["name"],"sb_level":r["sb_level"],"mag_level":r["mag_level"],"role":r["role"],
                    "pts_per_sb":pts_sb(r["sb_level"]),"pts_per_mag":pts_mag(r["mag_level"]),
                    "sb_casts":sb,"mag_casts":mg,"sb_points":sbp,"mag_points":mgp,"player_points":sbp+mgp,"energy_used":e})
    # opener cycles
    opener=6 if reserve_opener else 0
    if MG<opener: cycles=0; sb_left=SB; mg_left=MG
    else:
        mg_after = MG-opener; cycles=min(SB, mg_after//3); sb_left=SB-cycles; mg_left=mg_after-3*cycles
    c1,c2,c3=st.columns(3)
    c1.metric("Spendable energy / player", spend)
    c2.metric("Total SB casts", int(SB))
    c3.metric("Total Mag casts", int(MG))
    c4,c5,c6=st.columns(3)
    c4.metric("Cycles (SB + 3×Mag)", int(cycles))
    c5.metric("SB leftover", int(sb_left))
    c6.metric("Mag leftover", int(mg_left))
    st.info("Status: OK" if cycles>0 else ("Insufficient Mag for opener" if reserve_opener and MG<6 else "No cycles possible"))
    c7,c8,c9=st.columns(3)
    c7.metric("SB Points", int(SBP))
    c8.metric("Mag Points", int(MGP))
    c9.metric("Grand Total", int(SBP+MGP))
    st.metric("Total Energy Used", int(E))
    ppe=(SBP+MGP)/E if E>0 else 0.0
    st.caption("“Spendable energy / player” = starting energy + regen ticks within the window.")
    if invalid_list:
        with st.expander(f"⚠️ {len(invalid_list)} invalid role assignment(s) — not counted", expanded=True):
            for name, role, reason in invalid_list[:50]:
                st.write(f"- **{name}** → **{role}** ({reason})")
    st.divider(); st.subheader("Plan Details")
    st.dataframe(per, use_container_width=True, hide_index=True)
    import io as _io
    buf=_io.StringIO(); w=csv.DictWriter(buf, fieldnames=list(per[0].keys()) if per else []); w.writeheader(); [w.writerow(x) for x in per]
    st.download_button("Download Plan CSV", data=buf.getvalue().encode("utf-8"), file_name="bracketforge_v7_3_window_plan.csv", mime="text/csv")

# Team Role Summary
st.divider(); st.subheader("Team Role Summary")
counts={}
for r in st.session_state[DATA_KEY]:
    if r["role"]!="— Select —": counts[r["role"]]=counts.get(r["role"],0)+1
if counts:
    for role in ROLES:
        if role in counts: st.markdown(f"- {role}: **{counts[role]}**")
else:
    st.write("No roles yet. Use Auto-Assign or pick roles manually.")
