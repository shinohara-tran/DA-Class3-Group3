"""III19 + III20: Streamlit OHLCV viewer. Live data only; no synthetic fallback."""
import atexit
from datetime import datetime,timezone,timedelta
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from dashboard_data import KEEP,LiveBars,SYMBOLS,WINDOWS,SignalStore,sentiment_points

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
    show_sentiment=st.toggle('Sentiment trên biểu đồ',True,help='Điểm FinBERT từ −1 đến +1, theo thời điểm đăng tin.')
    refresh=st.slider('Làm mới mỗi (giây)',1,5,2)
    st.caption(f"Giữ tối đa {KEEP['1s']} nến 1s (5 phút), {KEEP['5s']} nến 5s (1 giờ), {KEEP['1m']} nến 1m (24 giờ). Không tạo nến giả khi mất kết nối.")

@st.cache_resource
def connection(brokers):
    live=LiveBars(brokers)
    atexit.register(live.close)
    signals=LiveBars(brokers,SignalStore(),('news.sentiment','crypto.alerts'))
    atexit.register(signals.close)
    return live,signals

live,signals=connection(os.getenv('REDPANDA_BOOTSTRAP_SERVERS','localhost:19092'))
with st.sidebar:
    if st.button('Kết nối lại'):
        live.close()
        signals.close()
        connection.clear()
        st.rerun()
    st.divider()
    st.markdown('##### ✅ Đối chiếu giá (NIII-1)')
    verify_path = Path('report/niii1_price_verify.json')
    if verify_path.exists():
        try:
            vdata = json.loads(verify_path.read_text(encoding='utf-8'))
            coin_row = next((r for r in vdata.get('per_coin', []) if r.get('symbol') == symbol), None)
            if coin_row:
                fa = coin_row.get('flink_vs_alpaca', {})
                fc = coin_row.get('flink_vs_coinbase', {})
                st.caption(f"Nguồn ngoài: {vdata.get('external_exchange', 'Coinbase USD')}")
                if fa.get('match_pct') is not None:
                    st.metric(
                        f"{symbol} vs Alpaca bar_1m",
                        f"{fa['match_pct']:.2f}%",
                        f"Lệch trung vị {fa['median_diff_pct']:.4f}% ({fa['n_compared']} nến)",
                    )
                if fc.get('match_pct') is not None:
                    st.metric(
                        f"{symbol} vs Coinbase USD",
                        f"{fc['match_pct']:.2f}%",
                        f"Lệch trung vị {fc['median_diff_pct']:.4f}% ({fc['n_compared']} nến)",
                    )
            ov = vdata.get('overall', {})
            ov_fa = ov.get('flink_vs_alpaca', {}).get('match_pct')
            ov_fc = ov.get('flink_vs_coinbase', {}).get('match_pct')
            if ov_fa is not None and ov_fc is not None:
                st.caption(f"Tổng 5 coin: Alpaca {ov_fa:.2f}% · Coinbase {ov_fc:.2f}%")
        except Exception as exc:
            st.caption(f"Không đọc được kết quả NIII-1: {exc}")
    else:
        st.caption("Chạy `python part3/verify_prices.py` để tạo bảng % khớp.")

VN=ZoneInfo('Asia/Ho_Chi_Minh')

def panels(news, alerts):
    left,right=st.columns(2)
    with left.container(border=True,height=350):
        st.markdown(f"#### Tin tức · {symbol}")
        st.caption("FinBERT  /  Điểm = xác suất tích cực − xác suất tiêu cực")
        if not news:
            st.info("Chưa có tin đã chấm điểm cho cặp này.")
        for item in news[:15]:
            label={'positive':'🟢 Tích cực','neutral':'⚪ Trung tính','negative':'🔴 Tiêu cực'}[item['label']]
            st.caption(f"{label}  {item['number']:+.2f}  ·  {item['at'].astimezone(VN):%d/%m/%Y %H:%M} GMT+7")
            st.text(item['title'])
            st.link_button('Đọc tin gốc ↗',item['url'])
            st.divider()
    with right.container(border=True,height=350):
        st.markdown(f"#### Cảnh báo · {symbol}")
        st.caption("Biến động vượt ngưỡng Flink  /  Tất cả khung nến")
        if not alerts:
            st.info("Chưa nhận cảnh báo cho cặp này.")
        for item in alerts[:15]:
            direction='🟢 Tăng mạnh' if item['number']>0 else '🔴 Giảm mạnh'
            st.markdown(f"**{direction}**  ·  {item['number']:+.2f}σ  ·  {float(item['price']):,} USD")
            st.caption(f"{item['at'].astimezone(VN):%d/%m/%Y %H:%M:%S} GMT+7  ·  {item['window']}  ·  Ngưỡng {float(item['threshold']):g}σ")
            st.divider()

with st.sidebar:
    limit=st.slider('Ngưỡng cảnh báo độ trễ (giây)',1,60,5,help='Cảnh báo khi p95 độ trễ của các nến gần nhất vượt mức này.')

def latency_panel():
    """NIII-2: độ trễ = lúc nến đến topic crypto.ohlcv - lúc kết thúc cửa sổ nến."""
    late=live.store.latency(window)
    if not late['n']:
        if late['simulated']:
            st.info('Độ trễ: không tính được vì giờ của nến không chạy theo đồng hồ thật (dữ liệu phát lại). Phát lại bằng `--stamp-now` để đo.')
        return
    seen=f"{late['n']} nến {window} gần nhất, gộp 5 coin, nến cuối đến lúc {datetime.fromtimestamp(late['last'],VN):%d/%m %H:%M:%S}"
    over=sum(v>limit for v in late['values'])
    cols=st.columns(4)
    cols[0].metric('Độ trễ p50',f"{late['p50']:.2f} s",border=True)
    cols[1].metric('Độ trễ p95',f"{late['p95']:.2f} s",border=True)
    cols[2].metric('Trễ nhất',f"{late['max']:.2f} s",border=True)
    cols[3].metric(f'Nến trễ hơn {limit} s',f"{over}/{late['n']}",border=True)
    if late['p95']>limit:
        st.error(f"⚠️ Độ trễ vượt ngưỡng: p95 {late['p95']:.2f} s > {limit} s ({seen}).")
    else:
        st.success(f"Độ trễ trong ngưỡng: p95 {late['p95']:.2f} s ≤ {limit} s ({seen}).")

@st.fragment(run_every=refresh)
def render():
    rows,received,rejected=live.store.snapshot(symbol,window)
    news,alerts=signals.store.snapshot(symbol)
    if signals.error: st.warning('Kết nối tin tức và cảnh báo: '+signals.error)
    if signals.store.rejected: st.caption(f'Đã bỏ {signals.store.rejected} bản tin hoặc cảnh báo không hợp lệ.')
    if live.error: st.warning('Mất kết nối Redpanda · Đang tự kết nối lại. '+live.error)
    if not live.thread.is_alive(): st.error('Bộ đọc dữ liệu đã dừng. Kiểm tra kết nối và khởi động lại app.')
    latency_panel()
    if not rows:
        st.info('Chưa nhận được nến cho lựa chọn này. Mở Redpanda, producer và job Flink; app không hiển thị giá giả.')
        st.caption(f'Đã nhận {received} bản tin hợp lệ · Bỏ {rejected} bản tin không hợp lệ')
        panels(news,alerts)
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
    step=timedelta(seconds=WINDOWS[window])
    x=frame.time.dt.tz_localize(None).tolist()
    if age >= 60:
        st.warning(f"{int(age//60)} phút không có lệnh mới được ghi nhận kể từ cuối nến. Dữ liệu có thể là phát lại hoặc nguồn đã ngắt.")
    # Break the VWAP line at missing windows; do not fabricate OHLC bars.
    vx,vy=[],[]
    for at,value in zip(x,frame.vwap):
        if vx and at-vx[-1]>step:
            vx.append(None)
            vy.append(None)
        vx.append(at)
        vy.append(value)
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
        fig.add_trace(go.Scatter(x=vx,y=vy,connectgaps=False,line=dict(color='#f5b94c',width=1.4),
            name='VWAP',hoverinfo='skip'),row=1,col=1)
    if volume:
        fig.add_trace(go.Bar(x=x,width=WINDOWS[window]*800,y=frame.volume,marker_color=colors,opacity=.68,name='Khối lượng',
            text=times,textposition='none',hovertemplate='%{text}<br>KL %{y:.8f}<extra></extra>'),row=2,col=1)
    price=frame.close.iloc[-1]
    fig.add_hline(y=price,line_dash='dot',line_color=colors[-1],line_width=1,row=1,col=1)
    fig.add_annotation(x=1,y=price,xref='paper',yref='y',text=f'{price:,}',showarrow=False,
                       bgcolor=colors[-1],font_color='#081421',xanchor='left',borderpad=3)
    fig.update_layout(height=550,margin=dict(l=12,r=100,t=16,b=36),paper_bgcolor='#101622',
        plot_bgcolor='#101622',font_color='#bcc9dc',showlegend=False,dragmode='pan',
        hovermode='x',hoverdistance=50,hoverlabel_bgcolor='#24334b',
        uirevision=f"{symbol}-{window}-{volume}-{st.session_state.get('view',0)}",
        xaxis_rangeslider_visible=False)
    fig.update_xaxes(type='date',range=[x[max(0,n-72)]-step,x[-1]+3*step],
        tickformat='%H:%M:%S<br>%d/%m',tickangle=0,tickfont_size=10,gridcolor='#202a39',showspikes=True,
        spikemode='across',spikesnap='cursor',spikethickness=1,spikecolor='#94a3b8')
    fig.update_yaxes(side='right',gridcolor='#202a39',zeroline=False,showspikes=True,
        spikesnap='cursor',spikemode='across',spikethickness=1,spikecolor='#94a3b8')
    points=list(sentiment_points(news,rows)) if show_sentiment else []
    if points:  # NIII-4: kéo khung nhìn mặc định về tới tin sớm nhất để thấy được điểm sentiment
        # Dùng x[i] và mép phải sẵn có nên đúng cả khi trục x là số thứ tự lẫn thời gian thật (NIII-3).
        oldest=min(v['at'] for _,v in points)
        first=max(0,min(n-72,int((frame.time<=oldest).sum())-5))
        fig.update_xaxes(range=[x[first],fig.layout.xaxis.range[1]])
        fig.update_layout(margin_l=40)  # đủ chỗ cho nhãn trục FinBERT bên trái
        axis='y3' if volume else 'y2'
        fig.add_trace(go.Scatter(x=[v['at'].astimezone(VN).replace(tzinfo=None) for _,v in points],y=[v['number'] for _,v in points],
            text=[v['at'].astimezone(VN).strftime('%d/%m %H:%M:%S') for _,v in points],
            hovertemplate='%{text} GMT+7<br>FinBERT %{y:+.2f}<extra></extra>',
            name='FinBERT',mode='lines+markers',line=dict(color='#bc92ff',width=2),
            marker_size=8,yaxis=axis))
        fig.update_layout(**{'yaxis'+axis[1:]:dict(overlaying='y',side='left',
            range=[-1.05,1.05],fixedrange=True,showgrid=False,zeroline=False,
            tickvals=[-1,-.5,0,.5,1],color='#bc92ff')})
    with st.container(border=True):
        if show_sentiment:
            st.caption('🟣 FinBERT · Trục trái từ −1 đến +1 · Mỗi điểm là một tin, nối theo giờ đăng' if points else 'Chưa có tin trùng thời gian với các nến đang lưu.')
        st.plotly_chart(fig,width='stretch',key='ohlcv_chart',theme=None,
                    config=dict(scrollZoom=True,displaylogo=False))
        st.caption(f'{len(rows)} nến · {received} bản tin hợp lệ · {rejected} bản tin bị loại · Giờ cuối: {end.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat()}')
    panels(news,alerts)
    with st.expander('Dữ liệu nến'):
        st.dataframe(frame.drop(columns=['window_start']).rename(columns={'time':'Giờ Việt Nam'}),width='stretch')

render()
