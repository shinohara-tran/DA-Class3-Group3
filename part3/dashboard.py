"""III19: Streamlit OHLCV viewer. Live data only; no synthetic fallback."""
import atexit
from datetime import datetime,timezone
import os
from zoneinfo import ZoneInfo
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from dashboard_data import LiveBars,SYMBOLS,WINDOWS

st.set_page_config(page_title='Crypto OHLCV',page_icon='📈',layout='wide')
st.subheader('Thị trường crypto')
pair,interval,ind,vol,reset=st.columns([2,3,2,2,2],vertical_alignment='center',border=True)
symbol=pair.selectbox('Cặp giao dịch',SYMBOLS)
window=interval.segmented_control('Khung nến',list(WINDOWS),default='1m',selection_mode='single',required=True)
vw=ind.toggle('VWAP',True,help='Giá trung bình theo khối lượng giao dịch trong từng nến.')
volume=vol.toggle('Khối lượng',True)
if reset.button('Nến mới nhất',width='stretch'):
    st.session_state.view=st.session_state.get('view',0)+1
with st.sidebar:
    refresh=st.slider('Làm mới mỗi (giây)',1,5,2)
    st.caption('Giữ tối đa 300 nến cho mỗi coin và khung. Không tạo nến giả khi mất kết nối.')

@st.cache_resource
def connection(brokers):
    live=LiveBars(brokers)
    atexit.register(live.close)
    return live

live=connection(os.getenv('REDPANDA_BOOTSTRAP_SERVERS','localhost:19092'))
with st.sidebar:
    if st.button('Kết nối lại'):
        live.close()
        connection.clear()
        st.rerun()

@st.fragment(run_every=refresh)
def render():
    rows,received,rejected=live.store.snapshot(symbol,window)
    if live.error: st.warning('Kết nối dữ liệu: '+live.error)
    if not live.thread.is_alive(): st.error('Bộ đọc dữ liệu đã dừng. Kiểm tra kết nối và khởi động lại app.')
    if not rows:
        st.info('Chưa nhận được nến cho lựa chọn này. Mở Redpanda, producer và job Flink; app không hiển thị giá giả.')
        st.caption(f'Đã nhận {received} bản tin hợp lệ · Bỏ {rejected} bản tin không hợp lệ')
        return
    frame=pd.DataFrame(rows)
    frame['time']=pd.to_datetime(frame['window_start'],utc=True).dt.tz_convert('Asia/Ho_Chi_Minh')
    end=datetime.fromisoformat(rows[-1]['window_end'].replace('Z','+00:00'))
    age=(datetime.now(timezone.utc)-end).total_seconds()
    vn=ZoneInfo('Asia/Ho_Chi_Minh')
    status='Dữ liệu lịch sử' if age>max(30,WINDOWS[window]*3) else ('Thời gian mô phỏng' if age < -5 else 'Nến gần đây')
    st.caption(f'{status}  ·  Nến cuối {end.astimezone(vn):%d/%m/%Y %H:%M:%S} GMT+7  ·  Kiểm tra lúc {datetime.now(vn):%H:%M:%S}  ·  Mỗi {refresh}s')
    cols=st.columns(4)
    cols[0].metric('Giá đóng cửa (USD)',f"{rows[-1]['close']:,.6g}",border=True)
    cols[1].metric('VWAP nến cuối (USD)',f"{rows[-1]['vwap']:,.6g}",border=True)
    cols[2].metric('Khối lượng nến cuối (coin)',f"{rows[-1]['volume']:,.6g}",border=True)
    cols[3].metric('Số lệnh nến cuối',rows[-1]['trade_count'],border=True)
    n=len(frame)
    x=list(range(n))
    times=frame.time.dt.strftime('%d/%m %H:%M:%S').tolist()
    green,red='#14c6a0','#ff536b'
    colors=[green if c>=o else red for o,c in zip(frame.open,frame.close)]
    fig=make_subplots(rows=2 if volume else 1,cols=1,shared_xaxes=True,
                      row_heights=[.79,.21] if volume else [1],vertical_spacing=.035)
    tips=[f'{t} GMT+7<br>Mở {r.open:,}   Cao {r.high:,}<br>Thấp {r.low:,}   Đóng {r.close:,}<br>VWAP {r.vwap:,}   KL {r.volume:.8f}' for t,r in zip(times,frame.itertuples())]
    fig.add_trace(go.Candlestick(x=x,open=frame.open,high=frame.high,low=frame.low,close=frame.close,
        increasing_line_color=green,decreasing_line_color=red,increasing_fillcolor=green,decreasing_fillcolor=red,
        text=tips,hoverinfo='text',name=symbol),row=1,col=1)
    if vw:
        fig.add_trace(go.Scatter(x=x,y=frame.vwap,line=dict(color='#f5b94c',width=1.4),
            name='VWAP',hoverinfo='skip'),row=1,col=1)
    if volume:
        fig.add_trace(go.Bar(x=x,y=frame.volume,marker_color=colors,opacity=.68,name='Khối lượng',
            text=times,hovertemplate='%{text}<br>KL %{y:.8f}<extra></extra>'),row=2,col=1)
    price=frame.close.iloc[-1]
    fig.add_hline(y=price,line_dash='dot',line_color=colors[-1],line_width=1,row=1,col=1)
    fig.add_annotation(x=1,y=price,xref='paper',yref='y',text=f'{price:,}',showarrow=False,
                       bgcolor=colors[-1],font_color='#081421',xanchor='left',borderpad=3)
    fig.update_layout(height=550,margin=dict(l=12,r=100,t=16,b=36),paper_bgcolor='#101622',
        plot_bgcolor='#101622',font_color='#bcc9dc',showlegend=False,dragmode='pan',
        hovermode='x',hoverdistance=50,hoverlabel_bgcolor='#24334b',
        uirevision=f"{symbol}-{window}-{volume}-{st.session_state.get('view',0)}",
        xaxis_rangeslider_visible=False)
    fig.update_xaxes(range=[max(-1,n-72),n+3],tickmode='array',tickvals=x[::10],
        ticktext=times[::10],tickangle=0,tickfont_size=10,gridcolor='#202a39',showspikes=True,
        spikemode='across',spikesnap='cursor',spikethickness=1,spikecolor='#94a3b8')
    fig.update_yaxes(side='right',gridcolor='#202a39',zeroline=False,showspikes=True,
        spikesnap='cursor',spikemode='across',spikethickness=1,spikecolor='#94a3b8')
    with st.container(border=True):
        st.plotly_chart(fig,width='stretch',key='ohlcv_chart',theme=None,
                    config=dict(scrollZoom=True,displaylogo=False))
        st.caption(f'{len(rows)} nến · {received} bản tin hợp lệ · {rejected} bản tin bị loại · Giờ cuối: {end.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat()}')
    with st.expander('Dữ liệu nến'):
        st.dataframe(frame.drop(columns=['window_start']).rename(columns={'time':'Giờ Việt Nam'}),width='stretch')

render()
