from datetime import date
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title='PharmaTrace | Manual Tracker', page_icon='🧪', layout='wide')

ROOT = Path(__file__).parent
DATA_DIR = ROOT / 'data'
DATA_DIR.mkdir(exist_ok=True)
SHIPMENTS_FILE = DATA_DIR / 'shipments.csv'
READINGS_FILE = DATA_DIR / 'temperature_readings.csv'

SHIPMENT_COLUMNS = [
    'shipment_id','batch_id','product_name','origin','destination','dispatch_date',
    'expected_delivery_date','actual_delivery_date','quantity','cold_chain_required',
    'temperature_min_c','temperature_max_c','observed_min_c','observed_max_c',
    'serial_verification','handoff_status','delivery_status','notes'
]
READING_COLUMNS = ['reading_id','shipment_id','reading_date','reading_time','temperature_c','location','notes']


def load_csv(path, columns):
    if path.exists():
        try:
            df = pd.read_csv(path)
            for col in columns:
                if col not in df.columns:
                    df[col] = None
            return df[columns]
        except Exception:
            st.warning(f'Could not read {path.name}; starting with an empty table.')
    return pd.DataFrame(columns=columns)


def save_csv(df, path):
    df.to_csv(path, index=False)


def risk_for(row):
    score = 0
    reasons = []
    if str(row.get('serial_verification', '')).lower() == 'failed':
        score += 40; reasons.append('Serial verification failed')
    if str(row.get('handoff_status', '')).lower() in ('incomplete', 'unverified'):
        score += 25; reasons.append('Handoff incomplete/unverified')
    if str(row.get('delivery_status', '')).lower() == 'delayed':
        score += 15; reasons.append('Delivery delayed')
    try:
        lo, hi = float(row.get('temperature_min_c')), float(row.get('temperature_max_c'))
        obs_lo, obs_hi = float(row.get('observed_min_c')), float(row.get('observed_max_c'))
        if bool(row.get('cold_chain_required')) and (obs_lo < lo or obs_hi > hi):
            score += 40; reasons.append('Temperature outside product range')
    except (TypeError, ValueError):
        pass
    score = min(score, 100)
    level = 'Critical' if score >= 60 else 'High' if score >= 35 else 'Medium' if score >= 15 else 'Low'
    return score, level, '; '.join(reasons) if reasons else 'No recorded risk indicators'


st.markdown('''<style>
.block-container{padding-top:1.7rem;padding-bottom:2rem}
.hero{background:#123c4b;color:white;padding:1.5rem 1.7rem;border-radius:14px;border-left:6px solid #36b5a5;margin-bottom:1rem}
.hero h1{color:white;margin:0 0 .35rem;font-size:2rem}.hero p{color:#d2e8e8;margin:0}
[data-testid="stMetric"]{border:1px solid #dce7e8;border-radius:12px;padding:12px;background:#fff}
</style>''', unsafe_allow_html=True)
st.markdown('<div class="hero"><h1>PharmaTrace</h1><p>Pharmaceutical supply-chain tracking · Manual data entry workspace</p></div>', unsafe_allow_html=True)
st.caption('This workspace starts completely empty. Add your own shipment and temperature records; no sample or synthetic records are included.')

if 'shipments' not in st.session_state:
    st.session_state.shipments = load_csv(SHIPMENTS_FILE, SHIPMENT_COLUMNS)
if 'readings' not in st.session_state:
    st.session_state.readings = load_csv(READINGS_FILE, READING_COLUMNS)
shipments = st.session_state.shipments
readings = st.session_state.readings

# Derived risk view is calculated from the user's own entries only.
if len(shipments):
    derived = shipments.apply(lambda r: risk_for(r), axis=1, result_type='expand')
    shipments_view = shipments.copy()
    shipments_view['risk_score'] = derived[0].values
    shipments_view['risk_level'] = derived[1].values
    shipments_view['risk_reasons'] = derived[2].values
else:
    shipments_view = shipments.copy()
    for c in ['risk_score','risk_level','risk_reasons']:
        shipments_view[c] = pd.Series(dtype='object')

# Save current state on each rerun so manually entered rows persist locally.
save_csv(shipments, SHIPMENTS_FILE)
save_csv(readings, READINGS_FILE)

m1,m2,m3,m4 = st.columns(4)
m1.metric('Total shipments', len(shipments))
m2.metric('High / critical', int(shipments_view['risk_level'].isin(['High','Critical']).sum()) if len(shipments_view) else 0)
m3.metric('Temperature readings', len(readings))
m4.metric('Delayed deliveries', int(shipments['delivery_status'].astype(str).str.lower().eq('delayed').sum()) if len(shipments) else 0)

tabs = st.tabs(['Dashboard','Add shipment','Shipment records','Temperature log','Import / export','Data guide'])
with tabs[0]:
    st.subheader('Your shipment overview')
    if shipments.empty:
        st.info('No shipment records yet. Open **Add shipment** to enter your first record, or import a CSV in **Import / export**.')
    else:
        a,b = st.columns(2)
        with a:
            st.markdown('**Risk distribution**')
            st.bar_chart(shipments_view['risk_level'].value_counts().reindex(['Low','Medium','High','Critical'], fill_value=0))
        with b:
            st.markdown('**Delivery status**')
            st.bar_chart(shipments['delivery_status'].fillna('Not specified').value_counts())
        st.markdown('**Latest shipment records**')
        st.dataframe(shipments_view.tail(10), use_container_width=True, hide_index=True)

with tabs[1]:
    st.subheader('Enter a shipment')
    with st.form('add_shipment', clear_on_submit=True):
        c1,c2,c3 = st.columns(3)
        shipment_id = c1.text_input('Shipment ID *')
        batch_id = c2.text_input('Batch ID')
        product_name = c3.text_input('Product name *')
        c1,c2 = st.columns(2)
        origin = c1.text_input('Origin / dispatch location')
        destination = c2.text_input('Destination / receiving location')
        c1,c2,c3 = st.columns(3)
        dispatch_date = c1.date_input('Dispatch date', value=None)
        expected_date = c2.date_input('Expected delivery date', value=None)
        actual_date = c3.date_input('Actual delivery date', value=None)
        c1,c2,c3 = st.columns(3)
        quantity = c1.number_input('Quantity / units', min_value=0, step=1, value=0)
        cold_chain = c2.checkbox('Cold-chain required?')
        serial_status = c3.selectbox('Serial verification', ['Not checked','Passed','Failed'])
        c1,c2 = st.columns(2)
        temp_min = c1.number_input('Allowed minimum temperature (°C)', value=2.0, step=0.5, disabled=not cold_chain)
        temp_max = c2.number_input('Allowed maximum temperature (°C)', value=8.0, step=0.5, disabled=not cold_chain)
        c1,c2 = st.columns(2)
        observed_min = c1.number_input('Observed minimum temperature (°C)', value=None, step=0.5, disabled=not cold_chain)
        observed_max = c2.number_input('Observed maximum temperature (°C)', value=None, step=0.5, disabled=not cold_chain)
        c1,c2 = st.columns(2)
        handoff = c1.selectbox('Handoff status', ['Not recorded','Complete','Incomplete','Unverified'])
        delivery = c2.selectbox('Delivery status', ['In transit','Delivered','Delayed','Cancelled'])
        notes = st.text_area('Notes / remarks')
        submitted = st.form_submit_button('Save shipment', type='primary', use_container_width=True)
    if submitted:
        if not shipment_id.strip() or not product_name.strip():
            st.error('Shipment ID and Product name are required.')
        elif shipments['shipment_id'].astype(str).str.casefold().eq(shipment_id.strip().casefold()).any():
            st.error('That Shipment ID already exists. Please use a unique ID.')
        elif cold_chain and temp_min >= temp_max:
            st.error('Allowed minimum temperature must be lower than maximum temperature.')
        else:
            row = {
                'shipment_id':shipment_id.strip(),'batch_id':batch_id,'product_name':product_name.strip(),
                'origin':origin,'destination':destination,'dispatch_date':dispatch_date,
                'expected_delivery_date':expected_date,'actual_delivery_date':actual_date,
                'quantity':quantity,'cold_chain_required':cold_chain,'temperature_min_c':temp_min if cold_chain else None,
                'temperature_max_c':temp_max if cold_chain else None,'observed_min_c':observed_min if cold_chain else None,
                'observed_max_c':observed_max if cold_chain else None,'serial_verification':serial_status,
                'handoff_status':handoff,'delivery_status':delivery,'notes':notes}
            st.session_state.shipments = pd.concat([shipments, pd.DataFrame([row])], ignore_index=True)
            save_csv(st.session_state.shipments, SHIPMENTS_FILE)
            st.success(f'Shipment {shipment_id} saved.')
            st.rerun()

with tabs[2]:
    st.subheader('Manage shipment records')
    if shipments.empty:
        st.info('No records to display. Add a shipment or import your own CSV.')
    else:
        st.caption('Edit cells directly, then click Save changes. Risk indicators recalculate from the edited values.')
        edited = st.data_editor(shipments, use_container_width=True, num_rows='dynamic', hide_index=True, key='shipment_editor')
        if st.button('Save changes', type='primary', key='save_shipments'):
            if edited['shipment_id'].astype(str).duplicated().any():
                st.error('Shipment IDs must be unique.')
            else:
                st.session_state.shipments = edited
                save_csv(edited, SHIPMENTS_FILE)
                st.success('Shipment records saved.')
                st.rerun()
        st.markdown('**Calculated risk review**')
        st.dataframe(shipments_view[['shipment_id','product_name','risk_score','risk_level','risk_reasons']], use_container_width=True, hide_index=True)
        delete_id = st.selectbox('Delete a shipment record', [''] + shipments['shipment_id'].astype(str).tolist())
        if delete_id and st.button('Delete selected shipment', type='secondary'):
            st.session_state.shipments = shipments.loc[shipments.shipment_id.astype(str) != delete_id].reset_index(drop=True)
            save_csv(st.session_state.shipments, SHIPMENTS_FILE)
            st.rerun()

with tabs[3]:
    st.subheader('Cold-chain temperature log')
    st.caption('Add individual temperature readings and associate them with a shipment ID.')
    with st.form('add_reading', clear_on_submit=True):
        c1,c2,c3 = st.columns(3)
        reading_id = c1.text_input('Reading ID *')
        reading_shipment = c2.selectbox('Shipment ID', [''] + shipments.shipment_id.astype(str).tolist())
        reading_date = c3.date_input('Reading date')
        c1,c2,c3 = st.columns(3)
        reading_time = c1.time_input('Reading time')
        temperature = c2.number_input('Temperature (°C)', value=5.0, step=0.1)
        location = c3.text_input('Current location')
        reading_notes = st.text_input('Notes')
        add_reading = st.form_submit_button('Save temperature reading', type='primary')
    if add_reading:
        if not reading_id.strip() or not reading_shipment:
            st.error('Reading ID and Shipment ID are required.')
        elif readings['reading_id'].astype(str).str.casefold().eq(reading_id.strip().casefold()).any():
            st.error('That Reading ID already exists.')
        else:
            new = {'reading_id':reading_id.strip(),'shipment_id':reading_shipment,'reading_date':reading_date,
                   'reading_time':reading_time,'temperature_c':temperature,'location':location,'notes':reading_notes}
            st.session_state.readings = pd.concat([readings, pd.DataFrame([new])], ignore_index=True)
            save_csv(st.session_state.readings, READINGS_FILE)
            st.success('Temperature reading saved.'); st.rerun()
    if readings.empty:
        st.info('No temperature readings yet.')
    else:
        st.dataframe(readings, use_container_width=True, hide_index=True)
        if st.button('Save temperature log edits'):
            st.session_state.readings = st.data_editor(readings, use_container_width=True, num_rows='dynamic')
            save_csv(st.session_state.readings, READINGS_FILE)

with tabs[4]:
    st.subheader('Import and export your data')
    st.write('Import your own CSV records using the required column names. Uploading replaces the current table after validation.')
    c1,c2 = st.columns(2)
    with c1:
        st.markdown('**Import shipments**')
        shipment_upload = st.file_uploader('Choose shipments CSV', type='csv', key='ship_upload')
        if shipment_upload and st.button('Import shipment CSV'):
            incoming = pd.read_csv(shipment_upload)
            missing = [x for x in SHIPMENT_COLUMNS if x not in incoming.columns]
            if missing: st.error('Missing required columns: ' + ', '.join(missing))
            elif incoming['shipment_id'].astype(str).duplicated().any(): st.error('Shipment IDs must be unique.')
            else:
                st.session_state.shipments = incoming[SHIPMENT_COLUMNS]
                save_csv(st.session_state.shipments, SHIPMENTS_FILE); st.success('Shipment data imported.'); st.rerun()
    with c2:
        st.markdown('**Import temperature readings**')
        reading_upload = st.file_uploader('Choose temperature CSV', type='csv', key='read_upload')
        if reading_upload and st.button('Import temperature CSV'):
            incoming = pd.read_csv(reading_upload)
            missing = [x for x in READING_COLUMNS if x not in incoming.columns]
            if missing: st.error('Missing required columns: ' + ', '.join(missing))
            elif incoming['reading_id'].astype(str).duplicated().any(): st.error('Reading IDs must be unique.')
            else:
                st.session_state.readings = incoming[READING_COLUMNS]
                save_csv(st.session_state.readings, READINGS_FILE); st.success('Temperature data imported.'); st.rerun()
    st.divider()
    c1,c2 = st.columns(2)
    c1.download_button('Download shipments CSV', shipments.to_csv(index=False).encode('utf-8'), 'pharmatrace_shipments.csv', 'text/csv', use_container_width=True)
    c2.download_button('Download temperature CSV', readings.to_csv(index=False).encode('utf-8'), 'pharmatrace_temperature_readings.csv', 'text/csv', use_container_width=True)
    st.download_button('Download shipment template (empty)', pd.DataFrame(columns=SHIPMENT_COLUMNS).to_csv(index=False).encode(), 'shipments_template.csv', 'text/csv')
    st.download_button('Download temperature template (empty)', pd.DataFrame(columns=READING_COLUMNS).to_csv(index=False).encode(), 'temperature_template.csv', 'text/csv')
    if st.button('Clear ALL entered data', type='secondary'):
        st.session_state.shipments = pd.DataFrame(columns=SHIPMENT_COLUMNS)
        st.session_state.readings = pd.DataFrame(columns=READING_COLUMNS)
        save_csv(st.session_state.shipments, SHIPMENTS_FILE); save_csv(st.session_state.readings, READINGS_FILE)
        st.success('All records cleared.'); st.rerun()

with tabs[5]:
    st.subheader('Data entry guide')
    st.markdown('''
**Start with shipments:** one row per shipment. Shipment ID and Product name are mandatory and Shipment ID must be unique.

**Temperature log:** add multiple readings for a shipment using a unique Reading ID. The log stores each timestamp, temperature and location.

**Risk indicators:** this starter version calculates an illustrative review score from the information you enter: failed serial verification (+40), incomplete/unverified handoff (+25), delayed delivery (+15), and recorded temperature outside the entered range (+40), capped at 100. Risk labels are Low (0–14), Medium (15–34), High (35–59), Critical (60–100). These are editable demo rules, not regulatory or clinical determinations.

**Important storage note:** locally, records are saved to CSV files in `data/`. On Streamlit Community Cloud, local files may reset when the app is redeployed or restarted. Download backups regularly, or connect a persistent database before using this for operational records.
''')
    st.markdown('**Shipment columns**')
    st.code(', '.join(SHIPMENT_COLUMNS))
    st.markdown('**Temperature reading columns**')
    st.code(', '.join(READING_COLUMNS))
