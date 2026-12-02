import streamlit as st
import sqlite3, json, os, io
from datetime import date, datetime
import pandas as pd
import plotly.express as px

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, 'taxverse.db')

st.set_page_config(page_title='TAXVERSE | Tax Intelligence', page_icon='◈', layout='wide', initial_sidebar_state='expanded')

# ------------------------- DATABASE -------------------------
def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute('''CREATE TABLE IF NOT EXISTS calculations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, period TEXT,
        taxpayer TEXT, tax_type TEXT, description TEXT, tax_base REAL,
        tax_amount REAL, metadata TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, taxpayer_type TEXT,
        tax_code TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, due_date TEXT,
        status TEXT DEFAULT 'Chưa hoàn thành', note TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS scenarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, name TEXT,
        baseline REAL, alternative REAL, delta REAL, note TEXT)''')
    conn.commit()
    return conn

CONN = db()

def save_calc(period, taxpayer, tax_type, description, base, tax, metadata=None):
    CONN.execute('INSERT INTO calculations(created_at,period,taxpayer,tax_type,description,tax_base,tax_amount,metadata) VALUES(?,?,?,?,?,?,?,?)',
                 (datetime.now().isoformat(timespec='seconds'), str(period), taxpayer, tax_type, description, float(base), float(tax), json.dumps(metadata or {}, ensure_ascii=False)))
    CONN.commit()

def money(x): return f'{x:,.0f} ₫'
def num(label, key, value=0, min_value=0, step=100000, help=None):
    return st.number_input(label, min_value=float(min_value), value=float(value), step=float(step), key=key, help=help, format='%.0f')
def result_metrics(items):
    cols = st.columns(len(items))
    for c, (label, value) in zip(cols, items):
        c.metric(label, money(value) if isinstance(value, (int,float)) else value)
def tax_progressive(income, bands):
    remaining, lower, tax = max(0.0, income), 0.0, 0.0
    details=[]
    for upper, rate in bands:
        amount = max(0.0, min(remaining, upper-lower))
        if amount:
            part=amount*rate; tax += part
            details.append({'Khoảng thu nhập tính thuế': f'{lower:,.0f} – {upper:,.0f}', 'Phần chịu thuế': amount, 'Thuế suất': f'{rate*100:g}%', 'Thuế': part})
        lower=upper
        if remaining <= lower: break
    return tax, details

PIT_2026_MONTHLY = [(10_000_000,.05),(30_000_000,.10),(60_000_000,.20),(100_000_000,.30),(float('inf'),.35)]
PIT_2026_ANNUAL = [(120_000_000,.05),(360_000_000,.10),(720_000_000,.20),(1_200_000_000,.30),(float('inf'),.35)]

# ------------------------- STYLE -------------------------
st.markdown('''<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* GLOBAL CONTRAST */
:root {
    --tv-bg: #080f1d;
    --tv-surface: #111f33;
    --tv-surface-2: #172941;
    --tv-border: #304761;
    --tv-text: #f3f7fc;
    --tv-muted: #bdcadd;
    --tv-accent: #63dfd0;
}
html, body, [class*="css"], [data-testid="stAppViewContainer"] {
    font-family: Inter, sans-serif !important;
}
.stApp {
    background: var(--tv-bg) !important;
    color: var(--tv-text) !important;
}
/* All normal text on dark canvas */
.stApp p, .stApp li, .stApp label, .stApp span,
.stApp div, .stApp small, .stApp summary,
.stApp [data-testid="stMarkdownContainer"] {
    color: inherit;
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp h5, .stApp h6 {
    color: #f7faff !important;
    font-weight: 700 !important;
}
.stApp p, .stApp li {
    color: #e0e8f3;
}
.stApp [data-testid="stCaptionContainer"],
.stApp .stCaption, .stApp small {
    color: var(--tv-muted) !important;
}
/* Sidebar: fix near-black labels and captions */
[data-testid="stSidebar"] {
    background: #101e32 !important;
    border-right: 1px solid #304761 !important;
}
[data-testid="stSidebar"] * {
    color: #e8eff8 !important;
}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
    color: #b9c8da !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label p {
    color: #e8eff8 !important;
    font-weight: 500;
}
[data-testid="stSidebar"] hr {
    border-color: #42566f !important;
}
/* Hero */
.hero {
    background: linear-gradient(120deg,#102d46 0%,#12606a 65%,#8b7041 100%);
    padding: 28px 30px;
    border: 1px solid #3d7181;
    border-radius: 18px;
    margin-bottom: 22px;
}
.hero h1 {font-size:36px;color:#ffffff !important;font-weight:800;margin:0}
.hero p {color:#f0f7fb !important;margin:8px 0 0}
.kicker {color:#83f0df !important;font-size:12px;font-weight:800;letter-spacing:2px}
.panel {background:#111f33;border:1px solid #304761;border-radius:14px;padding:18px}
.small {color:#bdcadd !important;font-size:13px}
/* Buttons */
.stButton>button, .stDownloadButton>button, .stFormSubmitButton>button {
    background:#087f83 !important;
    color:#ffffff !important;
    border:1px solid #28aaa6 !important;
    border-radius:9px;
    font-weight:700;
}
.stButton>button:hover, .stDownloadButton>button:hover,
.stFormSubmitButton>button:hover {
    background:#0b9997 !important;
    color:#ffffff !important;
    border-color:#63dfd0 !important;
}
/* Tabs */
.stTabs [data-baseweb="tab"] {color:#dce7f4 !important}
.stTabs [aria-selected="true"] {color:#79eadb !important}
/* Metrics: fix dark text on dark cards */
[data-testid="stMetric"] {
    background:#14243a !important;
    border:1px solid #304761 !important;
    padding:14px;
    border-radius:12px;
}
[data-testid="stMetric"] label,
[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p {
    color:#c7d5e6 !important;
}
[data-testid="stMetricValue"],
[data-testid="stMetricValue"] div,
[data-testid="stMetricDelta"] {
    color:#ffffff !important;
}
/* Inputs and dropdowns */
.stTextInput input, .stNumberInput input, .stDateInput input,
.stTimeInput input, .stTextArea textarea,
[data-baseweb="select"] > div,
[data-baseweb="input"] > div {
    background:#172941 !important;
    color:#f5f8fc !important;
    border-color:#49617d !important;
}
[data-baseweb="select"] *, [data-baseweb="popover"] *,
[data-baseweb="menu"] * {
    color:#172337 !important;
}
.stRadio label, .stCheckbox label, .stSelectbox label,
.stNumberInput label, .stTextInput label, .stTextArea label,
.stDateInput label, .stMultiSelect label {
    color:#e7eef8 !important;
}
input::placeholder, textarea::placeholder {
    color:#aebdd0 !important;
}
/* Alerts: readable, not overly pale */
[data-testid="stAlert"] {
    border-radius:10px;
}
[data-testid="stAlert"] p, [data-testid="stAlert"] li {
    color:#18314b !important;
}
/* Data tables */
[data-testid="stDataFrame"] {
    border:1px solid #304761;
    border-radius:10px;
}
[data-testid="stDataFrame"] * {color:#e9f0f8}
hr {border-color:#40536b !important}
a {color:#75e4d8 !important}
</style>''', unsafe_allow_html=True)

# ------------------------- SIDEBAR -------------------------
with st.sidebar:
    st.markdown('## ◈ TAXVERSE')
    st.caption('VIETNAM TAX INTELLIGENCE PLATFORM')
    st.markdown('---')
    page = st.radio('KHÔNG GIAN LÀM VIỆC', [
        'Tổng quan','Hồ sơ người nộp thuế','Trung tâm tính thuế','Phân tích & mô phỏng',
        'Phân tích rủi ro','Lịch nghĩa vụ thuế','Thư viện pháp luật','Lịch sử & báo cáo','Cài đặt & dữ liệu'
    ])
    st.markdown('---')
    st.caption('Phiên bản 1.1.0 · SQLite local')
    st.caption('Legal register: 02/12/2026')
    st.caption('Dữ liệu tính toán lưu trên thiết bị chạy ứng dụng.')

# ------------------------- HEADER -------------------------
def header(title, subtitle):
    st.markdown(f'<div class="hero"><div class="kicker">TAX INTELLIGENCE / VIETNAM</div><h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)

def taxpayer_name():
    return st.session_state.get('taxpayer_name','Người dùng TAXVERSE')

# ------------------------- DASHBOARD -------------------------
if page == 'Tổng quan':
    header('TAXVERSE Intelligence','Một không gian thống nhất để tính toán, phân tích, mô phỏng và theo dõi nghĩa vụ thuế.')
    df=pd.read_sql_query('SELECT * FROM calculations ORDER BY id DESC',CONN)
    reminders=pd.read_sql_query('SELECT * FROM reminders',CONN)
    total=float(df['tax_amount'].sum()) if not df.empty else 0
    pending=int((reminders['status']!='Hoàn thành').sum()) if not reminders.empty else 0
    a,b,c,d=st.columns(4)
    a.metric('Lượt tính toán',len(df)); b.metric('Tổng thuế đã mô phỏng',money(total)); c.metric('Loại sắc thuế',df['tax_type'].nunique() if not df.empty else 0); d.metric('Việc cần theo dõi',pending)
    st.markdown('### Bức tranh nghĩa vụ thuế')
    if not df.empty:
        by=df.groupby('tax_type',as_index=False)['tax_amount'].sum().sort_values('tax_amount',ascending=False)
        left,right=st.columns([1.4,1])
        left.plotly_chart(px.bar(by,x='tax_type',y='tax_amount',color='tax_type',title='Tổng số thuế mô phỏng theo sắc thuế'),use_container_width=True)
        right.plotly_chart(px.pie(by,names='tax_type',values='tax_amount',hole=.55,title='Cơ cấu nghĩa vụ thuế'),use_container_width=True)
        st.dataframe(df.head(8)[['created_at','period','tax_type','description','tax_amount']],use_container_width=True,hide_index=True)
    else:
        st.info('Chưa có dữ liệu. Mở Trung tâm tính thuế để thực hiện phép tính đầu tiên.')
    st.markdown('### Truy cập nhanh')
    q1,q2,q3=st.columns(3)
    q1.info('**Tính thuế**\n\nGTGT, TNCN, TNDN, xuất nhập khẩu và các sắc thuế khác.')
    q2.info('**Mô phỏng**\n\nSo sánh kịch bản doanh thu, chi phí và nghĩa vụ thuế.')
    q3.info('**Tuân thủ**\n\nTheo dõi lịch nghĩa vụ, lưu căn cứ và rà soát rủi ro.')

# ------------------------- TAXPAYER PROFILES -------------------------
elif page == 'Hồ sơ người nộp thuế':
    header('Hồ sơ người nộp thuế','Quản lý nhiều hồ sơ cá nhân, hộ kinh doanh và tổ chức để phân loại các phép tính.')
    with st.form('profile_form'):
        name=st.text_input('Tên cá nhân / hộ kinh doanh / doanh nghiệp')
        typ=st.selectbox('Loại đối tượng',['Cá nhân','Hộ kinh doanh','Doanh nghiệp','Tổ chức khác','Sinh viên / học tập'])
        code=st.text_input('Mã số thuế (không bắt buộc)')
        ok=st.form_submit_button('Lưu hồ sơ')
        if ok:
            if not name.strip(): st.error('Vui lòng nhập tên hồ sơ.')
            else:
                CONN.execute('INSERT INTO profiles(name,taxpayer_type,tax_code,created_at) VALUES(?,?,?,?)',(name,typ,code,datetime.now().isoformat(timespec='seconds'))); CONN.commit(); st.success('Đã lưu hồ sơ.')
    profiles=pd.read_sql_query('SELECT * FROM profiles ORDER BY id DESC',CONN)
    st.markdown('### Danh sách hồ sơ')
    st.dataframe(profiles,use_container_width=True,hide_index=True)
    if not profiles.empty:
        selected=st.selectbox('Hồ sơ đang thao tác',[f"{r['name']} | {r['taxpayer_type']}" for _,r in profiles.iterrows()])
        st.session_state['taxpayer_name']=selected.split(' | ')[0]

# ------------------------- CALCULATOR HUB -------------------------
elif page == 'Trung tâm tính thuế':
    header('Trung tâm tính thuế','Các công cụ tính toán có giải trình. Chọn đúng kỳ tính thuế và loại giao dịch trước khi nhập dữ liệu.')
    tax = st.selectbox('Chọn sắc thuế / nghiệp vụ',[
        'Thuế giá trị gia tăng (GTGT)','Thuế thu nhập cá nhân – tiền lương (TNCN)',
        'TNCN – đầu tư vốn / chuyển nhượng / khoản thu nhập khác','Thuế thu nhập doanh nghiệp (TNDN)',
        'Thuế xuất nhập khẩu','Thuế tiêu thụ đặc biệt','Thuế bảo vệ môi trường','Thuế tài nguyên',
        'Thuế sử dụng đất phi nông nghiệp','Thuế nhà thầu nước ngoài','Phí, lệ phí và lệ phí trước bạ'
    ])
    period=st.selectbox('Kỳ tính thuế / ngày phát sinh', ['2026','2025','2024','Khác'])
    if period != '2026': st.warning('Bộ quy tắc tự động hiện được cấu hình chi tiết cho một số phép tính từ kỳ 2026. Với kỳ khác, cần chọn đúng văn bản lịch sử và xác minh quy định tại thời điểm phát sinh; không dùng mức hiện hành thay thế.')
    st.markdown('---')

    if tax == 'Thuế giá trị gia tăng (GTGT)':
        st.subheader('GTGT – phương pháp khấu trừ / tính giá')
        mode=st.radio('Nghiệp vụ',['Tính thuế đầu ra từ giá chưa thuế','Tách thuế từ giá đã gồm thuế','Tính GTGT phải nộp theo khấu trừ'],horizontal=True)
        col1,col2=st.columns(2)
        with col1: amount=num('Giá trị hàng hóa / dịch vụ (VND)','vat_amount',100_000_000,step=1_000_000)
        with col2: rate=st.selectbox('Thuế suất áp dụng (%)',[0,5,8,10],index=2)
        if mode=='Tính GTGT phải nộp theo khấu trừ':
            input_vat=num('Thuế GTGT đầu vào đủ điều kiện khấu trừ (VND)','vat_input',5_000_000)
        else: input_vat=0
        if st.button('Tính GTGT',key='calc_vat'):
            if mode=='Tính thuế đầu ra từ giá chưa thuế': base=amount; output=base*rate/100
            elif mode=='Tách thuế từ giá đã gồm thuế': base=amount/(1+rate/100) if rate else amount; output=amount-base
            else: base=amount; output=base*rate/100
            due=max(0,output-input_vat) if mode.endswith('khấu trừ') else output
            result_metrics([('Giá tính thuế',base),('GTGT đầu ra',output),('GTGT dự kiến phải nộp',due)])
            st.write('**Diễn giải:** GTGT đầu ra = giá tính thuế × thuế suất. Theo phương pháp khấu trừ, số phải nộp tạm tính = đầu ra − đầu vào đủ điều kiện khấu trừ.')
            st.warning('Thuế suất 8% chỉ áp dụng với hàng hóa, dịch vụ thuộc diện được giảm trong thời gian chính sách có hiệu lực. Không suy ra thuế suất chỉ từ mức chọn; phải kiểm tra nhóm hàng, dịch vụ và loại trừ theo văn bản hiện hành.')
            save_calc(period,taxpayer_name(),'GTGT',mode,base,due,{'rate':rate,'output_vat':output,'input_vat':input_vat})

    elif tax == 'Thuế thu nhập cá nhân – tiền lương (TNCN)':
        st.subheader('TNCN – thu nhập từ tiền lương, tiền công')
        if period=='2026':
            st.caption('Cấu hình 2026: biểu thuế 5 bậc; giảm trừ bản thân 15,5 triệu đồng/tháng; người phụ thuộc 6,2 triệu đồng/tháng. Áp dụng theo Luật 109/2025/QH15 và văn bản sửa đổi có liên quan.')
            col1,col2=st.columns(2)
            with col1:
                salary=num('Tổng thu nhập chịu thuế tháng (VND)','pit_salary',30_000_000,step=1_000_000)
                insurance=num('Các khoản bảo hiểm bắt buộc được trừ (VND)','pit_ins',3_150_000)
                charity=num('Khoản đóng góp đủ điều kiện được trừ (VND)','pit_charity',0)
            with col2:
                dependents=int(st.number_input('Số người phụ thuộc',0,30,1,key='pit_dep'))
                personal=15_500_000; dependent=6_200_000
                st.metric('Giảm trừ bản thân',money(personal)); st.metric('Giảm trừ mỗi người phụ thuộc',money(dependent))
            if st.button('Tính thuế TNCN',key='calc_pit'):
                taxable=max(0,salary-insurance-charity-personal-dependents*dependent)
                tax_due,detail=tax_progressive(taxable,PIT_2026_MONTHLY)
                net=salary-insurance-tax_due
                result_metrics([('Thu nhập tính thuế',taxable),('Thuế TNCN tạm tính',tax_due),('Thu nhập sau thuế & BH',net)])
                st.markdown('**Phân rã thuế lũy tiến từng phần**')
                if detail: st.dataframe(pd.DataFrame(detail),use_container_width=True,hide_index=True)
                else: st.info('Thu nhập tính thuế bằng 0 nên chưa phát sinh thuế theo dữ liệu đã nhập.')
                save_calc(period,taxpayer_name(),'TNCN – tiền lương','Tính theo tháng',taxable,tax_due,{'salary':salary,'insurance':insurance,'dependents':dependents,'personal_deduction':personal,'dependent_deduction':dependent})
        else:
            st.error('Bộ tính lương hiện chưa bật cho kỳ trước 2026 để tránh áp sai biểu thuế và mức giảm trừ lịch sử. Hãy dùng bảng quy tắc đúng kỳ hoặc bổ sung cấu hình pháp lý lịch sử.')

    elif tax == 'TNCN – đầu tư vốn / chuyển nhượng / khoản thu nhập khác':
        st.subheader('TNCN – các khoản thu nhập khác (mô hình tính theo loại thu nhập)')
        kind=st.selectbox('Loại thu nhập',['Đầu tư vốn – 5%','Chuyển nhượng chứng khoán – 0,1% giá chuyển nhượng','Chuyển nhượng bất động sản – 2% giá chuyển nhượng','Chuyển nhượng vốn – 20% thu nhập tính thuế','Trúng thưởng – 10% phần vượt 20 triệu','Bản quyền – 5% phần vượt 20 triệu','Nhượng quyền – 5% phần vượt 20 triệu','Thừa kế / quà tặng – 10% phần vượt 20 triệu'])
        amount=num('Giá trị thu nhập / giá chuyển nhượng (VND)','pit_other_amount',100_000_000,step=1_000_000)
        cost=0
        if 'Chuyển nhượng vốn' in kind: cost=num('Giá mua và chi phí hợp lý (VND)','pit_other_cost',20_000_000)
        if st.button('Tính TNCN',key='calc_pit_other'):
            if 'Đầu tư vốn' in kind: base=amount; rate=.05
            elif 'chứng khoán' in kind: base=amount; rate=.001
            elif 'bất động sản' in kind: base=amount; rate=.02
            elif 'Chuyển nhượng vốn' in kind: base=max(0,amount-cost); rate=.20
            elif 'Trúng thưởng' in kind: base=max(0,amount-20_000_000); rate=.10
            elif 'Bản quyền' in kind or 'Nhượng quyền' in kind: base=max(0,amount-20_000_000); rate=.05
            else: base=max(0,amount-20_000_000); rate=.10
            due=base*rate
            result_metrics([('Căn cứ tính thuế',base),('Thuế suất',f'{rate*100:g}%'),('Thuế dự kiến',due)])
            save_calc(period,taxpayer_name(),'TNCN – thu nhập khác',kind,base,due,{'rate':rate,'gross':amount,'cost':cost})
        st.caption('Đây là các trường hợp phổ biến, không thay thế việc xác định miễn thuế, quan hệ thân nhân, giá tính thuế, thời điểm phát sinh và điều kiện chi tiết theo luật.')

    elif tax == 'Thuế thu nhập doanh nghiệp (TNDN)':
        st.subheader('TNDN – ước tính thuế theo thu nhập tính thuế')
        revenue=num('Doanh thu tính thuế (VND)','cit_revenue',5_000_000_000,step=100_000_000)
        other=num('Thu nhập khác (VND)','cit_other',0,step=10_000_000)
        expenses=num('Chi phí được trừ (VND)','cit_expenses',3_000_000_000,step=100_000_000)
        losses=num('Lỗ được chuyển hợp lệ (VND)','cit_losses',0,step=10_000_000)
        rate=st.selectbox('Thuế suất áp dụng (cần xác minh điều kiện)',[15,17,20],index=2)
        if st.button('Tính TNDN',key='calc_cit'):
            base=max(0,revenue+other-expenses-losses); due=base*rate/100
            result_metrics([('Thu nhập tính thuế tạm tính',base),('Thuế suất',f'{rate}%'),('Thuế TNDN dự kiến',due)])
            st.warning('Thuế suất 15%/17% phụ thuộc điều kiện doanh thu và các trường hợp loại trừ; 20% là mức phổ thông trong mô hình này. Cần kiểm tra Luật TNDN, văn bản hướng dẫn, ưu đãi, giao dịch liên kết và điều kiện chi phí trước khi kết luận.')
            st.write('**Công thức mô hình:** doanh thu + thu nhập khác − chi phí được trừ − lỗ được chuyển hợp lệ = thu nhập tính thuế (tạm tính).')
            save_calc(period,taxpayer_name(),'TNDN','Ước tính thu nhập chịu thuế',base,due,{'rate':rate,'revenue':revenue,'other':other,'expenses':expenses,'losses':losses})

    elif tax == 'Thuế xuất nhập khẩu':
        st.subheader('Thuế xuất nhập khẩu – mô hình theo trị giá hải quan')
        direction=st.radio('Chiều giao dịch',['Nhập khẩu','Xuất khẩu'],horizontal=True)
        customs=num('Trị giá hải quan quy đổi VND','customs_value',200_000_000,step=1_000_000)
        duty_rate=st.number_input('Thuế suất xuất / nhập khẩu (%)',0.0,500.0,10.0,step=0.5)
        vat_rate=st.selectbox('Thuế suất GTGT hàng hóa',[0,5,8,10],index=2)
        extra=num('Thuế khác tính vào căn cứ GTGT (nếu có) (VND)','customs_extra',0)
        if st.button('Tính thuế hải quan',key='calc_customs'):
            duty=customs*duty_rate/100
            vat_base=customs+duty+extra if direction=='Nhập khẩu' else 0
            vat=vat_base*vat_rate/100 if direction=='Nhập khẩu' else 0
            total=duty+vat
            result_metrics([('Trị giá hải quan',customs),('Thuế xuất / nhập khẩu',duty),('GTGT nhập khẩu mô phỏng',vat),('Tổng thuế mô phỏng',total)])
            st.warning('Kết quả chưa bao gồm kiểm tra mã HS, xuất xứ, C/O, trị giá giao dịch, điều chỉnh hải quan, thuế chống bán phá giá/chống trợ cấp/tự vệ, TTĐB, BVMT và các trường hợp miễn/giảm. Không dùng để khai hải quan chính thức.')
            save_calc(period,taxpayer_name(),'Xuất nhập khẩu',direction,customs,total,{'duty_rate':duty_rate,'vat_rate':vat_rate,'duty':duty,'vat':vat})

    elif tax == 'Thuế tiêu thụ đặc biệt':
        st.subheader('Thuế tiêu thụ đặc biệt – công cụ ước tính')
        base=num('Giá tính thuế TTĐB theo hồ sơ (VND)','sct_base',100_000_000)
        rate=st.number_input('Thuế suất TTĐB theo nhóm hàng/dịch vụ (%)',0.0,1000.0,35.0,step=1.0)
        if st.button('Tính TTĐB',key='calc_sct'):
            due=base*rate/100
            result_metrics([('Giá tính thuế nhập vào',base),('Thuế suất',f'{rate:g}%'),('Thuế TTĐB mô phỏng',due)])
            st.warning('Thuế suất TTĐB phụ thuộc chính xác mặt hàng, dung tích, công suất, loại dịch vụ, thời điểm và phương pháp xác định giá tính thuế. Người dùng phải nhập mức đã được xác minh theo biểu thuế hiện hành.')
            save_calc(period,taxpayer_name(),'TTĐB','Ước tính theo giá tính thuế',base,due,{'rate':rate})

    elif tax == 'Thuế bảo vệ môi trường':
        st.subheader('Thuế bảo vệ môi trường')
        qty=num('Số lượng hàng hóa chịu thuế','env_qty',1000,step=1)
        unit=st.number_input('Mức thuế tuyệt đối trên đơn vị (VND)',0.0,100000000.0,2000.0,step=100.0)
        if st.button('Tính thuế BVMT',key='calc_env'):
            due=qty*unit
            result_metrics([('Số lượng chịu thuế',qty),('Mức thuế / đơn vị',unit),('Thuế BVMT',due)])
            st.warning('Chỉ áp dụng với hàng hóa thuộc đối tượng chịu thuế. Mức tuyệt đối phải được xác định theo đúng nhóm hàng và thời kỳ; đây không phải bảng mức thuế mặc định.')
            save_calc(period,taxpayer_name(),'BVMT','Thuế tuyệt đối theo đơn vị',qty,due,{'unit_tax':unit})

    elif tax == 'Thuế tài nguyên':
        st.subheader('Thuế tài nguyên')
        quantity=num('Sản lượng tài nguyên tính thuế','resource_qty',1000,step=1)
        price=num('Giá tính thuế tài nguyên / đơn vị (VND)','resource_price',500000,step=10000)
        rate=st.number_input('Thuế suất tài nguyên (%)',0.0,100.0,10.0,step=0.5)
        if st.button('Tính thuế tài nguyên',key='calc_resource'):
            base=quantity*price; due=base*rate/100
            result_metrics([('Giá tính thuế',base),('Thuế suất',f'{rate:g}%'),('Thuế tài nguyên',due)])
            st.warning('Giá tính thuế, sản lượng tính thuế và thuế suất phụ thuộc loại tài nguyên, phương pháp khai thác, địa bàn và văn bản hướng dẫn. Cần xác minh từng trường hợp.')
            save_calc(period,taxpayer_name(),'Tài nguyên','Ước tính',base,due,{'quantity':quantity,'unit_price':price,'rate':rate})

    elif tax == 'Thuế sử dụng đất phi nông nghiệp':
        st.subheader('Thuế sử dụng đất phi nông nghiệp – mô hình tham khảo')
        area=num('Diện tích đất tính thuế (m²)','land_area',100,step=1)
        price=num('Giá 1 m² đất theo bảng giá áp dụng (VND)','land_price',10_000_000,step=100000)
        rate=st.number_input('Thuế suất (%) theo bậc / loại đất',0.0,10.0,0.03,step=0.01,format='%.3f')
        if st.button('Tính thuế đất phi nông nghiệp',key='calc_land'):
            base=area*price; due=base*rate/100
            result_metrics([('Giá tính thuế',base),('Thuế suất nhập vào',f'{rate:g}%'),('Thuế dự kiến',due)])
            st.warning('Chưa xử lý đầy đủ hạn mức đất ở, diện tích vượt hạn mức theo bậc thuế suất, đất lấn chiếm, nhiều thửa, giá đất địa phương và miễn giảm. Cần đối chiếu hồ sơ đất và luật hiện hành.')
            save_calc(period,taxpayer_name(),'Đất phi nông nghiệp','Ước tính đơn giản',base,due,{'area':area,'land_price':price,'rate':rate})

    elif tax == 'Thuế nhà thầu nước ngoài':
        st.subheader('Thuế nhà thầu nước ngoài – mô hình doanh thu nhân tỷ lệ')
        gross=num('Doanh thu hợp đồng (VND)','fct_gross',500_000_000,step=1_000_000)
        vat_pct=st.number_input('Tỷ lệ GTGT trực tiếp (%)',0.0,100.0,5.0,step=.5)
        cit_pct=st.number_input('Tỷ lệ TNDN trên doanh thu (%)',0.0,100.0,5.0,step=.5)
        if st.button('Tính thuế nhà thầu',key='calc_fct'):
            vat=gross*vat_pct/100; cit=gross*cit_pct/100; total=vat+cit
            result_metrics([('GTGT nhà thầu mô phỏng',vat),('TNDN nhà thầu mô phỏng',cit),('Tổng thuế',total)])
            st.warning('Tỷ lệ phụ thuộc bản chất dịch vụ, hàng hóa, hợp đồng, phương pháp nộp, điều khoản gross-up/net-of-tax và hiệp định tránh đánh thuế hai lần. Không dùng một cặp tỷ lệ mặc định cho mọi nhà thầu.')
            save_calc(period,taxpayer_name(),'Nhà thầu nước ngoài','Ước tính tỷ lệ doanh thu',gross,total,{'vat_pct':vat_pct,'cit_pct':cit_pct})

    else:
        st.subheader('Phí, lệ phí và lệ phí trước bạ')
        base=num('Giá trị làm căn cứ tính (VND)','fee_base',1_000_000_000,step=10_000_000)
        rate=st.number_input('Mức thu / tỷ lệ (%) theo trường hợp',0.0,100.0,0.5,step=.1)
        if st.button('Tính khoản thu',key='calc_fee'):
            due=base*rate/100
            result_metrics([('Giá trị làm căn cứ',base),('Mức thu',f'{rate:g}%'),('Khoản thu mô phỏng',due)])
            st.warning('Phí, lệ phí và lệ phí trước bạ không phải tất cả đều là thuế. Mức thu phụ thuộc tài sản, địa phương, đối tượng, miễn giảm và văn bản áp dụng.')
            save_calc(period,taxpayer_name(),'Phí & lệ phí','Ước tính theo tỷ lệ nhập vào',base,due,{'rate':rate})

# ------------------------- ANALYSIS & SIMULATION -------------------------
elif page == 'Phân tích & mô phỏng':
    header('Tax Scenario Lab','Đặt hai kịch bản cạnh nhau để nhìn thấy tác động của thay đổi doanh thu, chi phí và thuế suất.')
    st.caption('Mô hình mô phỏng TNDN đơn giản; cần xác minh điều kiện chi phí, chuyển lỗ, ưu đãi và thuế suất trước khi dùng thực tế.')
    c1,c2=st.columns(2)
    with c1:
        st.markdown('### Kịch bản A – hiện tại')
        rev_a=num('Doanh thu A','sim_ra',5_000_000_000,step=100_000_000)
        exp_a=num('Chi phí được trừ A','sim_ea',3_000_000_000,step=100_000_000)
        rate_a=st.selectbox('Thuế suất A (%)',[15,17,20],index=2,key='sim_rate_a')
    with c2:
        st.markdown('### Kịch bản B – phương án mới')
        rev_b=num('Doanh thu B','sim_rb',6_000_000_000,step=100_000_000)
        exp_b=num('Chi phí được trừ B','sim_eb',3_500_000_000,step=100_000_000)
        rate_b=st.selectbox('Thuế suất B (%)',[15,17,20],index=2,key='sim_rate_b')
    if st.button('So sánh hai kịch bản'):
        profit_a=max(0,rev_a-exp_a); profit_b=max(0,rev_b-exp_b)
        tax_a=profit_a*rate_a/100; tax_b=profit_b*rate_b/100
        after_a=profit_a-tax_a; after_b=profit_b-tax_b
        result_metrics([('Thuế A',tax_a),('Thuế B',tax_b),('Chênh lệch thuế',tax_b-tax_a)])
        st.dataframe(pd.DataFrame({'Chỉ tiêu':['Doanh thu','Chi phí','Thu nhập tính thuế tạm tính','Thuế TNDN','Lợi nhuận sau thuế mô phỏng'],'Kịch bản A':[rev_a,exp_a,profit_a,tax_a,after_a],'Kịch bản B':[rev_b,exp_b,profit_b,tax_b,after_b],'Chênh lệch B-A':[rev_b-rev_a,exp_b-exp_a,profit_b-profit_a,tax_b-tax_a,after_b-after_a]}),use_container_width=True,hide_index=True)
        st.plotly_chart(px.bar(pd.DataFrame({'Kịch bản':['A','B'],'Thuế TNDN':[tax_a,tax_b],'Lợi nhuận sau thuế':[after_a,after_b]}),x='Kịch bản',y=['Thuế TNDN','Lợi nhuận sau thuế'],barmode='group',title='So sánh kết quả'),use_container_width=True)
        CONN.execute('INSERT INTO scenarios(created_at,name,baseline,alternative,delta,note) VALUES(?,?,?,?,?,?)',(datetime.now().isoformat(timespec='seconds'),'So sánh TNDN',tax_a,tax_b,tax_b-tax_a,'Mô phỏng, không phải kết luận thuế')); CONN.commit()
        if tax_b>tax_a: st.warning('Kịch bản B có số thuế mô phỏng cao hơn. Hãy xem xét đồng thời lợi nhuận sau thuế, dòng tiền và tính hợp lệ của chi phí.')
        else: st.success('Kịch bản B có số thuế mô phỏng thấp hơn. Không được lựa chọn phương án chỉ dựa trên thuế; cần bảo đảm giao dịch có thực chất và tuân thủ pháp luật.')
    hist=pd.read_sql_query('SELECT * FROM scenarios ORDER BY id DESC LIMIT 20',CONN)
    if not hist.empty: st.markdown('### Lịch sử mô phỏng'); st.dataframe(hist,use_container_width=True,hide_index=True)

# ------------------------- RISK ANALYZER -------------------------
elif page == 'Phân tích rủi ro':
    header('Tax Risk Analyzer','Bảng rà soát sơ bộ các điểm cần kiểm tra trước khi kê khai và nộp thuế.')
    st.warning('Đây là checklist kiểm soát nội bộ, không phải mô hình phát hiện gian lận hoặc kết luận vi phạm tự động.')
    checks={
      'Hóa đơn đầu vào có thông tin người bán, mã số thuế và trạng thái hợp lệ.':'invoice',
      'Chi phí có chứng từ, phục vụ hoạt động kinh doanh và đủ điều kiện khấu trừ.':'cost',
      'Đối chiếu doanh thu giữa hóa đơn, sổ kế toán, ngân hàng và nền tảng số.':'revenue',
      'Đã kiểm tra thuế suất GTGT đúng nhóm hàng hóa, dịch vụ và thời kỳ.':'vat',
      'Đã rà soát giao dịch liên kết và nghĩa vụ hồ sơ liên quan (nếu có).':'related',
      'Đã xác minh điều kiện ưu đãi, miễn giảm và chuyển lỗ.':'incentive',
      'Đã kiểm tra mã HS, xuất xứ, C/O và trị giá hải quan (nếu có nhập khẩu).':'customs',
      'Đã kiểm tra nghĩa vụ khấu trừ, kê khai thay và nộp thay (nếu có).':'withholding',
      'Đã đối chiếu kỳ tính thuế với ngày hiệu lực văn bản pháp luật.':'period'
    }
    selected=[]
    for label,key in checks.items():
        if st.checkbox(label,key='risk_'+key): selected.append(label)
    st.metric('Điểm kiểm soát đã xác nhận',f'{len(selected)}/{len(checks)}')
    if len(selected)<len(checks): st.error(f'Còn {len(checks)-len(selected)} mục chưa xác nhận. Hãy kiểm tra hồ sơ tương ứng.')
    else: st.success('Đã xác nhận toàn bộ checklist. Vẫn cần chuyên viên thuế rà soát chứng từ và căn cứ pháp lý.')
    st.markdown('### Ghi nhận vấn đề cần xử lý')
    issue=st.text_area('Mô tả vấn đề / hướng xử lý')
    if st.button('Xuất checklist CSV'):
        out=pd.DataFrame({'Nội dung':list(checks.keys()),'Trạng thái':['Đã xác nhận' if x in selected else 'Cần kiểm tra' for x in checks]})
        st.download_button('Tải checklist',out.to_csv(index=False).encode('utf-8-sig'),'tax_risk_checklist.csv','text/csv')
    if issue: st.caption('Ghi chú hiện tại: '+issue)

# ------------------------- TAX CALENDAR -------------------------
elif page == 'Lịch nghĩa vụ thuế':
    header('Tax Compliance Calendar','Tạo lịch nhắc nội bộ cho các mốc kê khai, nộp thuế và công việc tuân thủ.')
    with st.form('reminder_form'):
        title=st.text_input('Tên nghĩa vụ / công việc')
        due=st.date_input('Ngày đến hạn',value=date.today())
        note=st.text_input('Ghi chú')
        add=st.form_submit_button('Thêm nhắc việc')
        if add:
            if title.strip(): CONN.execute('INSERT INTO reminders(title,due_date,note) VALUES(?,?,?)',(title,due.isoformat(),note)); CONN.commit(); st.success('Đã thêm nhắc việc.')
            else: st.error('Vui lòng nhập tên nghĩa vụ.')
    tasks=pd.read_sql_query('SELECT * FROM reminders ORDER BY due_date',CONN)
    if not tasks.empty:
        st.dataframe(tasks,use_container_width=True,hide_index=True)
        ids=tasks['id'].tolist(); chosen=st.selectbox('Chọn nhắc việc để cập nhật',ids,format_func=lambda x: tasks.loc[tasks.id==x,'title'].iloc[0])
        status=st.selectbox('Trạng thái',['Chưa hoàn thành','Đang xử lý','Hoàn thành'])
        if st.button('Cập nhật trạng thái'):
            CONN.execute('UPDATE reminders SET status=? WHERE id=?',(status,int(chosen))); CONN.commit(); st.rerun()
    else: st.info('Chưa có nhắc việc. Tạo lịch cá nhân tại đây.')
    st.caption('Ngày hạn thực tế phụ thuộc loại thuế, kỳ khai, phương pháp khai, ngày nghỉ và quy định quản lý thuế. Đây là lịch do người dùng tự thiết lập, không tự suy đoán hạn pháp luật.')

# ------------------------- LAW LIBRARY -------------------------
elif page == 'Thư viện pháp luật':
    header('Tax Law Intelligence','Danh mục văn bản thuế Việt Nam được rà soát đến ngày 02/12/2026. Mở nguồn chính thức để đọc toàn văn và kiểm tra hiệu lực.')
    # Legal register được nhúng trong app.py để dự án chỉ cần 3 tệp.
    legal_data = json.loads(r'''{
  "as_of": "2026-12-02",
  "jurisdiction": "Việt Nam",
  "documents": [
    {
      "id": "law_01",
      "group": "Quản lý thuế",
      "title": "VBHN 162/2026/VBHN-LQ-VPQH – Luật Quản lý thuế",
      "number": "162/2026/VBHN-LQ-VPQH",
      "document_type": "Văn bản hợp nhất",
      "issuer": "Văn phòng Quốc hội",
      "issued_date": "2026-09-29",
      "effective_date": "2026-07-01; hợp nhất ban hành 29/09/2026",
      "official_url": "https://vanban.chinhphu.vn/?docid=219878&pageid=27160",
      "scope": "Văn bản hợp nhất Luật Quản lý thuế.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_02",
      "group": "Quản lý thuế",
      "title": "Luật Quản lý thuế 108/2025/QH15",
      "number": "108/2025/QH15",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2025-12-10",
      "effective_date": "2026-07-01",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=216541&orggroupid=1&pageid=27160",
      "scope": "Khung pháp lý quản lý thuế.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_03",
      "group": "Quản lý thuế",
      "title": "Nghị định 252/2026/NĐ-CP – hướng dẫn Luật Quản lý thuế",
      "number": "252/2026/NĐ-CP",
      "document_type": "Nghị định",
      "issuer": "Chính phủ",
      "issued_date": "2026-06-30",
      "effective_date": "2026-07-01",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=218690&pageid=27160&typegroupid=4",
      "scope": "Quy định chi tiết Luật Quản lý thuế.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_04",
      "group": "Quản lý thuế",
      "title": "Thông tư 89/2026/TT-BTC – hướng dẫn Luật Quản lý thuế",
      "number": "89/2026/TT-BTC",
      "document_type": "Thông tư",
      "issuer": "Bộ Tài chính",
      "issued_date": "2026-06-30",
      "effective_date": "2026-07-01",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=218974&orggroupid=4&pageid=27160",
      "scope": "Hướng dẫn một số nội dung của Luật Quản lý thuế và Nghị định 252.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_05",
      "group": "TNCN",
      "title": "Luật Thuế thu nhập cá nhân 109/2025/QH15",
      "number": "109/2025/QH15",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2025-12-10",
      "effective_date": "2026-07-01; tiền lương và kinh doanh của cá nhân cư trú áp dụng từ kỳ 2026",
      "official_url": "https://vanban.chinhphu.vn/?docid=216495&pageid=27160",
      "scope": "Thu nhập chịu thuế, miễn giảm thuế và căn cứ tính TNCN.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_06",
      "group": "TNCN",
      "title": "Nghị định 253/2026/NĐ-CP – hướng dẫn Luật TNCN",
      "number": "253/2026/NĐ-CP",
      "document_type": "Nghị định",
      "issuer": "Chính phủ",
      "issued_date": "2026-06-30",
      "effective_date": "2026-07-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=218684&pageid=27160&typegroupid=4",
      "scope": "Chi tiết người nộp thuế, thu nhập chịu thuế/miễn thuế, tính thuế, khấu trừ và quyết toán.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_07",
      "group": "TNCN",
      "title": "Thông tư 87/2026/TT-BTC – hướng dẫn TNCN",
      "number": "87/2026/TT-BTC",
      "document_type": "Thông tư",
      "issuer": "Bộ Tài chính",
      "issued_date": "2026-06-30",
      "effective_date": "2026-07-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=218772&pageid=27160",
      "scope": "Hướng dẫn Luật TNCN và Nghị định 253.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_08",
      "group": "GTGT",
      "title": "Luật Thuế GTGT 48/2024/QH15",
      "number": "48/2024/QH15",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2024-11-26",
      "effective_date": "2025-07-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=212476&orggroupid=1&pageid=27160",
      "scope": "Đối tượng chịu/không chịu thuế, căn cứ, khấu trừ và hoàn thuế GTGT.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_09",
      "group": "GTGT",
      "title": "VBHN 114/VBHN-VPQH – Luật Thuế GTGT",
      "number": "114/VBHN-VPQH",
      "document_type": "Văn bản hợp nhất",
      "issuer": "Văn phòng Quốc hội",
      "issued_date": "2026-05-20",
      "effective_date": "Hợp nhất các sửa đổi được ghi nhận đến 20/05/2026",
      "official_url": "https://xaydungchinhsach.chinhphu.vn/van-ban-hop-nhat-114-vbhn-vpqh-hop-nhat-luat-thue-gia-tri-gia-tang-119260605094756577.htm",
      "scope": "Văn bản hợp nhất Luật GTGT; phải kiểm tra văn bản sau ngày hợp nhất.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_10",
      "group": "GTGT",
      "title": "Nghị định 181/2025/NĐ-CP – hướng dẫn Luật GTGT",
      "number": "181/2025/NĐ-CP",
      "document_type": "Nghị định",
      "issuer": "Chính phủ",
      "issued_date": "2025-07-01",
      "effective_date": "2025-07-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=214336&pageid=27160",
      "scope": "Quy định chi tiết thi hành một số điều của Luật GTGT.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_11",
      "group": "TNDN",
      "title": "Luật Thuế TNDN 67/2025/QH15",
      "number": "67/2025/QH15",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2025-06-14",
      "effective_date": "2025-10-01",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=214607&pageid=27160&typegroup=",
      "scope": "Thu nhập chịu thuế, căn cứ tính, thuế suất và ưu đãi TNDN.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_12",
      "group": "TNDN",
      "title": "VBHN 113/VBHN-VPQH – Luật Thuế TNDN",
      "number": "113/VBHN-VPQH",
      "document_type": "Văn bản hợp nhất",
      "issuer": "Văn phòng Quốc hội",
      "issued_date": "2026-05-20",
      "effective_date": "Hợp nhất đến 20/05/2026",
      "official_url": "https://vanban.chinhphu.vn/?classid=2629&docid=218265&pageid=27160",
      "scope": "Văn bản hợp nhất Luật TNDN; kiểm tra văn bản mới hơn sau ngày hợp nhất.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_13",
      "group": "TNDN",
      "title": "Nghị định 320/2025/NĐ-CP – hướng dẫn Luật TNDN",
      "number": "320/2025/NĐ-CP",
      "document_type": "Nghị định",
      "issuer": "Chính phủ",
      "issued_date": "2025-12-15",
      "effective_date": "2025-12-15",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=216219&orggroupid=2&pageid=27160",
      "scope": "Quy định chi tiết và biện pháp thi hành Luật TNDN.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_14",
      "group": "TNDN",
      "title": "Thông tư 20/2026/TT-BTC – hướng dẫn Luật TNDN",
      "number": "20/2026/TT-BTC",
      "document_type": "Thông tư",
      "issuer": "Bộ Tài chính",
      "issued_date": "2026-03-12",
      "effective_date": "2026-03-12",
      "official_url": "https://vanban.chinhphu.vn/?docid=217191&pageid=27160&typegroupid=6",
      "scope": "Hướng dẫn một số điều của Luật TNDN và Nghị định 320.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_15",
      "group": "TTĐB",
      "title": "Luật Thuế TTĐB 66/2025/QH15",
      "number": "66/2025/QH15",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2025-06-14",
      "effective_date": "2026-01-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=214598&pageid=27160",
      "scope": "Đối tượng, căn cứ tính và biểu thuế TTĐB.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_16",
      "group": "TTĐB",
      "title": "Nghị định 360/2025/NĐ-CP – hướng dẫn Luật TTĐB",
      "number": "360/2025/NĐ-CP",
      "document_type": "Nghị định",
      "issuer": "Chính phủ",
      "issued_date": "2025-12-31",
      "effective_date": "2026-01-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=216390&pageid=27160",
      "scope": "Quy định chi tiết thi hành Luật TTĐB.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_17",
      "group": "TTĐB",
      "title": "Nghị quyết 45/2026/NQ-CP – thuế TTĐB đối với xăng",
      "number": "45/2026/NQ-CP",
      "document_type": "Nghị quyết",
      "issuer": "Chính phủ",
      "issued_date": "2026-10-31",
      "effective_date": "2026-11-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=220165&pageid=27160",
      "scope": "Quy định chuyên biệt về thuế TTĐB đối với xăng.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_18",
      "group": "Xuất nhập khẩu",
      "title": "VBHN 96/VBHN-VPQH – Luật Thuế xuất khẩu, nhập khẩu",
      "number": "96/VBHN-VPQH",
      "document_type": "Văn bản hợp nhất",
      "issuer": "Văn phòng Quốc hội",
      "issued_date": "2026-03-31",
      "effective_date": "Hợp nhất đến 31/03/2026",
      "official_url": "https://vanban.chinhphu.vn/?classid=0&docid=217395&pageid=27160",
      "scope": "Luật thuế xuất nhập khẩu hợp nhất; mức cụ thể phụ thuộc mã HS, xuất xứ, FTA và biểu thuế.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_19",
      "group": "Xuất nhập khẩu",
      "title": "Luật Thuế xuất khẩu, thuế nhập khẩu 107/2016/QH13",
      "number": "107/2016/QH13",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2016-04-06",
      "effective_date": "2016-09-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=184599&pageid=27160",
      "scope": "Khung pháp lý thuế xuất khẩu, nhập khẩu.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_20",
      "group": "BVMT",
      "title": "Luật Thuế bảo vệ môi trường 57/2010/QH12",
      "number": "57/2010/QH12",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2010-11-15",
      "effective_date": "2012-01-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=98568&pageid=27160",
      "scope": "Đối tượng, căn cứ tính và khung thuế BVMT; phải tra mức tuyệt đối tại ngày phát sinh.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_21",
      "group": "Tài nguyên",
      "title": "Luật Thuế tài nguyên 45/2009/QH12",
      "number": "45/2009/QH12",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2009-12-04",
      "effective_date": "2010-07-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=92487&pageid=27160",
      "scope": "Đối tượng, giá tính thuế, sản lượng và thuế suất tài nguyên.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_22",
      "group": "Đất phi nông nghiệp",
      "title": "Luật Thuế sử dụng đất phi nông nghiệp 48/2010/QH12",
      "number": "48/2010/QH12",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "2010-06-28",
      "effective_date": "2012-01-01",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=96038&pageid=27160&typegroupid=3",
      "scope": "Đối tượng, căn cứ tính, thuế suất và miễn giảm; giá đất/hạn mức cần tra theo địa phương.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_23",
      "group": "Đất nông nghiệp",
      "title": "Luật Thuế sử dụng đất nông nghiệp 23/L/CTN",
      "number": "23/L/CTN",
      "document_type": "Luật",
      "issuer": "Quốc hội",
      "issued_date": "1993-07-24",
      "effective_date": "Cần kiểm tra chính sách miễn, giảm và thời hạn áp dụng",
      "official_url": "https://vanban.chinhphu.vn/?docid=1811&pageid=27160",
      "scope": "Khung pháp lý thuế sử dụng đất nông nghiệp; không mặc định phát sinh nghĩa vụ.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_24",
      "group": "Hộ kinh doanh",
      "title": "VBHN 25/2026/VBHN-NĐ-BTC – chính sách thuế hộ/cá nhân kinh doanh",
      "number": "25/2026/VBHN-NĐ-BTC",
      "document_type": "Văn bản hợp nhất",
      "issuer": "Bộ Tài chính",
      "issued_date": "2026-08-13",
      "effective_date": "Ban hành 13/08/2026",
      "official_url": "https://vanban.chinhphu.vn/?classid=0&docid=219194&pageid=27160",
      "scope": "Chính sách thuế và quản lý thuế đối với hộ kinh doanh, cá nhân kinh doanh.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_25",
      "group": "Giảm thuế",
      "title": "Nghị quyết 43/2026/QH16 – giảm thuế TNCN và TNDN",
      "number": "43/2026/QH16",
      "document_type": "Nghị quyết",
      "issuer": "Quốc hội",
      "issued_date": "2026-08-24",
      "effective_date": "2026-08-24",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=219330&orggroupid=1&pageid=27160",
      "scope": "Chính sách giảm thuế theo phạm vi nghị quyết; đọc cùng Nghị định 398.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_26",
      "group": "Giảm thuế",
      "title": "Nghị định 398/2026/NĐ-CP – hướng dẫn Nghị quyết 43",
      "number": "398/2026/NĐ-CP",
      "document_type": "Nghị định",
      "issuer": "Chính phủ",
      "issued_date": "2026-10-29",
      "effective_date": "2026-10-29",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=220138&orggroupid=2&pageid=27160",
      "scope": "Quy định chi tiết giảm thuế TNCN và TNDN; phải xác minh đối tượng và điều kiện.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_27",
      "group": "Sửa đổi nhiều luật",
      "title": "Luật 09/2026/QH16 – sửa đổi bốn luật thuế",
      "number": "09/2026/QH16",
      "document_type": "Luật sửa đổi",
      "issuer": "Quốc hội",
      "issued_date": "2026-04-24",
      "effective_date": "2026-04-24; Điều 1, 2, 3 có hiệu lực từ 2026-01-01",
      "official_url": "https://vanban.chinhphu.vn/?docid=218095&pageid=27160",
      "scope": "Sửa đổi Luật TNCN, GTGT, TNDN và TTĐB; phải xem hiệu lực từng điều.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    },
    {
      "id": "law_28",
      "group": "Rà soát hiệu lực",
      "title": "Thông tư 110/2026/TT-BTC – bãi bỏ một số văn bản thuế cũ",
      "number": "110/2026/TT-BTC",
      "document_type": "Thông tư",
      "issuer": "Bộ Tài chính",
      "issued_date": "2026-07-28",
      "effective_date": "2026-09-12",
      "official_url": "https://vanban.chinhphu.vn/?classid=1&docid=219049&pageid=27160&typegroupid=6",
      "scope": "Bãi bỏ 22 thông tư và 03 quyết định trong lĩnh vực thuế; xem toàn văn để biết danh mục.",
      "application_note": "Xác minh toàn văn, tình trạng hiệu lực, sửa đổi/bãi bỏ, điều khoản chuyển tiếp và hồ sơ thực tế trước khi áp dụng."
    }
  ]
}''')
    docs = legal_data.get('documents', [])
    st.info('Mốc rà soát: 02/12/2026. Đây là chỉ mục văn bản và liên kết nguồn, không phải toàn văn của mọi sắc thuế.')
    groups = ['Tất cả'] + sorted({x.get('group','Khác') for x in docs})
    group = st.selectbox('Lọc theo nhóm pháp luật', groups)
    keyword = st.text_input('Tìm theo tên, số hiệu hoặc nội dung')
    filtered = docs
    if group != 'Tất cả':
        filtered = [x for x in filtered if x.get('group') == group]
    if keyword.strip():
        q = keyword.casefold().strip()
        filtered = [x for x in filtered if q in ' '.join(str(x.get(k,'')) for k in ['title','number','scope','issuer']).casefold()]
    st.metric('Số văn bản trong danh mục', len(filtered))
    for item in filtered:
        with st.expander(f"{item.get('number','')} · {item.get('title','')}"):
            st.write(f"**Loại văn bản:** {item.get('document_type','')}")
            st.write(f"**Cơ quan ban hành:** {item.get('issuer','')}")
            st.write(f"**Ngày ban hành:** {item.get('issued_date','')}")
            st.write(f"**Hiệu lực / mốc áp dụng:** {item.get('effective_date','')}")
            st.write(f"**Phạm vi:** {item.get('scope','')}")
            st.warning(item.get('application_note',''))
            st.link_button('Mở văn bản tại nguồn chính thức', item.get('official_url','#'))
    st.markdown('---')
    st.markdown('### Nguyên tắc áp dụng văn bản')
    st.markdown('''
- Không tồn tại một văn bản đơn lẻ mang tên “Bộ luật Thuế” bao trùm mọi sắc thuế. Hệ thống gồm nhiều luật, nghị quyết, nghị định, thông tư, văn bản hợp nhất và biểu thuế chuyên ngành.
- Văn bản hợp nhất hỗ trợ tra cứu nhưng không thay thế văn bản sửa đổi gốc và không tự tạo ra hiệu lực pháp lý mới.
- Phải xác định đúng ngày giao dịch, kỳ tính thuế, ngày hiệu lực từng điều khoản và quy định chuyển tiếp.
- Thông tư 110/2026/TT-BTC có hiệu lực từ 12/09/2026 và bãi bỏ một số văn bản hướng dẫn thuế cũ; không mặc định dùng thông tư cũ nếu chưa kiểm tra.
- Thuế suất thực tế có thể phụ thuộc mã HS, xuất xứ, địa phương, hàng hóa/dịch vụ, ngành nghề, hồ sơ và điều kiện ưu đãi.
''')
    st.caption('Nguồn ưu tiên: vanban.chinhphu.vn, quochoi.vn và vbpl.vn.')

# ------------------------- HISTORY & REPORTS -------------------------
elif page == 'Lịch sử & báo cáo':
    header('Calculation Ledger','Tra cứu các phép tính đã lưu, lọc theo sắc thuế và xuất dữ liệu để lưu trữ.')
    df=pd.read_sql_query('SELECT * FROM calculations ORDER BY id DESC',CONN)
    if df.empty: st.info('Chưa có phép tính nào được lưu.')
    else:
        choices=['Tất cả']+sorted(df.tax_type.dropna().unique().tolist())
        chosen=st.selectbox('Lọc theo sắc thuế',choices)
        view=df if chosen=='Tất cả' else df[df.tax_type==chosen]
        st.metric('Tổng thuế mô phỏng trong bộ lọc',money(view.tax_amount.sum()))
        st.dataframe(view[['id','created_at','period','taxpayer','tax_type','description','tax_base','tax_amount']],use_container_width=True,hide_index=True)
        st.download_button('Xuất lịch sử CSV',view.to_csv(index=False).encode('utf-8-sig'),'taxverse_history.csv','text/csv')
        if st.button('Xóa toàn bộ lịch sử tính toán',type='secondary'):
            CONN.execute('DELETE FROM calculations'); CONN.commit(); st.rerun()

# ------------------------- SETTINGS -------------------------
elif page == 'Cài đặt & dữ liệu':
    header('Settings & Data Governance','Quản lý dữ liệu cục bộ, xuất bản sao lưu và hiểu rõ giới hạn của phiên bản.')
    st.markdown('### Cơ sở dữ liệu')
    st.code(DB_PATH)
    st.write('TAXVERSE sử dụng SQLite. Dữ liệu nằm trong file `taxverse.db` cùng thư mục với `app.py`. Không có dữ liệu nào tự động gửi lên máy chủ.')
    if os.path.exists(DB_PATH):
        with open(DB_PATH,'rb') as f: st.download_button('Tải bản sao lưu SQLite',f.read(),'taxverse_backup.db','application/octet-stream')
    st.markdown('### Nguyên tắc pháp lý và giới hạn')
    st.markdown('''
- Kết quả là công cụ hỗ trợ tính toán / học tập, không phải tờ khai thuế chính thức hay tư vấn pháp lý.
- Một số sắc thuế có công thức tổng quát nhưng cần dữ liệu chi tiết theo hàng hóa, mã HS, địa phương, loại tài nguyên, hợp đồng hoặc tình trạng người nộp thuế.
- Không được suy luận rằng mọi hàng hóa đều chịu VAT cùng một mức hoặc mọi doanh nghiệp đều được hưởng thuế suất TNDN ưu đãi.
- Phải xác định đúng ngày phát sinh, kỳ tính thuế, điều khoản chuyển tiếp, văn bản sửa đổi và hiệu lực.
- Trước khi dùng thực tế, cần chuyên gia thuế kiểm tra công thức, dữ liệu đầu vào và căn cứ pháp lý.
''')
    st.markdown('### Phiên bản')
    st.write('TAXVERSE 1.0.0 · Python + Streamlit + SQLite + Pandas + Plotly')

st.markdown('---')
st.caption('TAXVERSE © 2026 · Tax Intelligence Platform · Kết quả mô phỏng cần được kiểm tra với văn bản pháp luật và hồ sơ thực tế.')
