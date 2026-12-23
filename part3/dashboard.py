"""III19 + III20 + U02: dashboard OHLCV. Chỉ hiển thị dữ liệu nhận được, không tạo giá giả."""
import atexit
import csv
from datetime import datetime,timezone,timedelta
from html import escape
import json
import os
from pathlib import Path
import time
from urllib.parse import quote
from zoneinfo import ZoneInfo
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from dashboard_data import KEEP,LiveBars,SYMBOLS,WINDOWS,SignalStore,sentiment_points

HERE=Path(__file__).parent
VN=ZoneInfo('Asia/Ho_Chi_Minh')
COINS=dict(zip(SYMBOLS,('Bitcoin','Ethereum','Solana','Litecoin','Dogecoin')))
KHUNG={'1s':'1 giây','5s':'5 giây','1m':'1 phút','15m':'15 phút'}
STEP={**WINDOWS,'15m':900}
XEM={'1 giờ':1,'6 giờ':6,'Tất cả':None}
XEM_MAC_DINH={'1s':'1 giờ','5s':'1 giờ','1m':'6 giờ','15m':'Tất cả'}
NHAN={'positive':'Tích cực','neutral':'Trung tính','negative':'Tiêu cực'}
LOP=('VWAP','Khối lượng','Tin tức','Cảnh báo')
TANG,GIAM='#08795A','#C22F36'
# Màu trên nền đậm của khối biểu đồ
MUC,LEN,XUONG,TIN,VWAP,CHU,LUOI='#14233B','#3FD3A2','#FF7F7A','#8DBBFF','#F4BF4F','#B9C6D8','#263A5A'

def so(value,digits=2,sign=False):
    """Số kiểu Việt Nam: 47.236,80."""
    value=round(value,digits)+0.0  # -0,00 thành 0,00
    return f"{value:{'+' if sign else ''},.{digits}f}".translate(str.maketrans({',':'.','.':',','-':'−'}))

def gia(value):
    return so(value,2 if value>=1000 else 3 if value>=1 else 5)

def khoang(seconds):
    """Đổi giây thành khoảng thời gian dễ đọc."""
    phut=int(seconds//60)
    if phut<1: return f'{int(seconds)} giây'
    if phut<120: return f'{phut} phút'
    return f'{phut//60} giờ' if phut<2880 else f'{phut//1440} ngày'

def huong(value):
    return 'up' if value>=0 else 'down'

def cuoi_nen(row):
    return datetime.fromisoformat(row['window_end'].replace('Z','+00:00'))

def dau_nen(row):
    return datetime.fromisoformat(row['window_start'].replace('Z','+00:00'))

def trong_24h(rows):
    """Các nến trong tối đa 24 giờ tính tới nến cuối của coin."""
    return [r for r in rows if dau_nen(rows[-1])-dau_nen(r)<=timedelta(hours=24)]

st.set_page_config(page_title='Theo dõi giá crypto',page_icon=':material/candlestick_chart:',layout='wide')
st.html(HERE/'dashboard.css')
state=st.session_state
state.setdefault('symbol',SYMBOLS[0])
state.setdefault('view',0)
state.setdefault('focus',None)
state.setdefault('mo_luc',datetime.now(timezone.utc))

@st.cache_resource(show_spinner='Đang nạp nến từ Redpanda')
def connection(brokers):
    live=LiveBars(brokers)
    atexit.register(live.close)
    signals=LiveBars(brokers,SignalStore(),('news.sentiment','crypto.alerts'))
    atexit.register(signals.close)
    # Đợi nạp xong các nến đã có (tối đa 4 giây) để lần vẽ đầu tiên đủ dữ liệu, khỏi chờ nhịp làm mới sau.
    seen=0
    for _ in range(40):
        time.sleep(.1)
        if live.error or 0<seen==live.store.received: break
        seen=live.store.received
    return live,signals

live,signals=connection(os.getenv('REDPANDA_BOOTSTRAP_SERVERS','localhost:19092'))

with st.container(key='dau',horizontal=True,vertical_alignment='center',horizontal_alignment='distribute'):
    st.html('<h1 class="ten">Theo dõi giá crypto</h1><p class="nho">Giá từ Alpaca, Flink gom nến và tìm biến động, FinBERT chấm điểm tin</p>')
    with st.popover('Cài đặt',icon=':material/tune:'):
        refresh=st.slider('Làm mới sau mỗi (giây)',1,5,2)
        st.caption(f"Bộ nhớ giữ tối đa {KEEP['1s']} nến 1 giây, {KEEP['5s']} nến 5 giây và {so(KEEP['1m'],0)} nến 1 phút cho mỗi coin.")
        if st.button('Kết nối lại',icon=':material/sync:',width='stretch'):
            live.close()
            signals.close()
            connection.clear()
            st.rerun()

def nen(symbol,window):
    """Nến của một coin. Nến 15 phút gộp từ nến 1 phút đã nhận, khoảng không có lệnh vẫn để trống."""
    if window!='15m': return live.store.snapshot(symbol,window)[0]
    groups={}
    for row in live.store.snapshot(symbol,'1m')[0]:
        groups.setdefault(int(dau_nen(row).timestamp()//900)*900,[]).append(row)
    merged=[]
    for start,rows in groups.items():
        at,volume=datetime.fromtimestamp(start,timezone.utc),sum(r['volume'] for r in rows)
        merged.append({'symbol':symbol,'window':'15m','window_start':at.isoformat(),'window_end':(at+timedelta(minutes=15)).isoformat(),
            'open':rows[0]['open'],'high':max(r['high'] for r in rows),'low':min(r['low'] for r in rows),'close':rows[-1]['close'],
            'volume':volume,'vwap':sum(r['vwap']*r['volume'] for r in rows)/volume if volume else rows[-1]['vwap'],
            'trade_count':sum(r['trade_count'] for r in rows),'processed_at':rows[-1]['processed_at'],'den':rows[-1]['window_end']})
    return merged

MAC_DINH={'window':'15m','xem':'Tất cả','lop':list(LOP),'limit':5,'loc_tin':'all','xep':'Mới nhất'}

def giu_lua_chon():
    """Streamlit xoá giá trị của nút không được vẽ (lúc chưa có nến), nên giữ một bản riêng để trả lại."""
    for key,value in MAC_DINH.items():
        if state.get(key) is None: state[key]=state.get('giu_'+key,value)
        state['giu_'+key]=state[key]

def ve_moi_nhat():
    giu_lua_chon()
    state.focus=None
    state.view+=1

def doi_khung():
    giu_lua_chon()
    state.xem=XEM_MAC_DINH[state.window]
    ve_moi_nhat()

def chon_coin(symbol):
    state.symbol=symbol
    ve_moi_nhat()

def co_nen(rows,at):
    return bool(rows) and dau_nen(rows[0])<=at<cuoi_nen(rows[-1])

def xem_tai(at,note):
    """Đưa biểu đồ tới một tin hoặc một cảnh báo, cuộn trang lên biểu đồ."""
    giu_lua_chon()
    if not co_nen(nen(state.symbol,state.window),at): state.window='15m'  # khung 1 giây chỉ giữ 300 nến
    state.focus=(at,note)
    state.view+=1
    state.cuon=True

def spark(values,color):
    low,span=min(values),(max(values)-min(values)) or 1
    values=values[::max(1,len(values)//60)]+values[-1:]
    points=' '.join(f'{i*76/max(1,len(values)-1):.1f},{29-(v-low)/span*26:.1f}' for i,v in enumerate(values))
    # st.html bỏ thẻ svg nên đưa vào qua ảnh data URI.
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 76 32"><polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/></svg>'
    return f'<img alt="" src="data:image/svg+xml,{quote(svg)}">'

def coin_panel(window):
    with st.container(key='coin'):
        st.html(f'<h2 class="o-ten">Chọn coin</h2><p class="nho">Thay đổi trong tối đa 24 giờ gần nhất, nến {KHUNG[window]}</p>')
        for symbol,name in COINS.items():
            rows=trong_24h(nen(symbol,window))
            chon=symbol==state.symbol
            if rows:
                first,last=rows[0]['open'],rows[-1]['close']
                change=(last/first-1)*100
                color=('#5BD6AC' if change>=0 else '#FF9C98') if chon else (TANG if change>=0 else GIAM)
                body=f'{spark([r["close"] for r in rows],color)}<div class="so"><b>{gia(last)}</b><span class="{huong(change)}">{so(change,2,True)}%</span></div>'
            else:
                body='<div></div><div class="so"><span>Chưa có nến</span></div>'
            with st.container(key='hang_'+symbol[:-4]):
                st.html(f'<div class="coin{" chon" if chon else ""}"><div><b>{name}</b><span>{symbol}</span></div>{body}</div>')
                st.button(f'Xem {name}',key='chon_'+symbol[:-4],on_click=chon_coin,args=(symbol,))

def price_panel(symbol,window,rows):
    """Trả về tuổi của nến cuối (giây)."""
    # Nến 15 phút cuối có thể chưa đủ 15 phút: tính tới nến 1 phút cuối bên trong.
    end=datetime.fromisoformat(rows[-1].get('den',rows[-1]['window_end']).replace('Z','+00:00'))
    age=(datetime.now(timezone.utc)-end).total_seconds()
    if age<-5: status,tone='Thời gian mô phỏng (dữ liệu phát lại)','vang'
    elif age>=60: status,tone=f'{khoang(age)} không có lệnh mới'+(', nguồn đã ngắt hoặc đang phát lại' if age>=600 else ''),'vang'
    else: status,tone=f'Nến cuối cách đây {max(0,int(age))} giây','xam'
    span=trong_24h(rows)
    last=rows[-1]
    low,high=min(r['low'] for r in span),max(r['high'] for r in span)
    change=(last['close']/span[0]['open']-1)*100
    at=lambda value:0 if high==low else max(0,min(100,(value-low)/(high-low)*100))
    length=khoang((end-dau_nen(span[0])).total_seconds())
    st.html(f'''<div class="gia"><div>
      <p class="cap">{COINS[symbol]}, giá đóng nến {KHUNG[window]} cuối</p>
      <p class="to">{gia(last['close'])}<small>USD</small></p>
      <div class="hang-the"><span class="the {'tang' if change>=0 else 'giam'}">{'Tăng' if change>=0 else 'Giảm'} {so(abs(change))}% trong {length}</span>
      <span class="the {tone}">{status}</span></div></div>
      <div><div class="hai"><span>Thấp nhất <b>{gia(low)}</b></span><span>Cao nhất <b>{gia(high)}</b></span></div>
      <div class="khoang"><i class="v" style="left:{at(last['vwap']):.1f}%"></i><i style="left:{at(last['close']):.1f}%"></i></div>
      <div class="hai"><span>Vạch trắng: giá cuối. Vạch vàng: VWAP nến cuối.</span></div>
      <div class="ba"><div><b>{gia(last['vwap'])}</b><span>VWAP nến cuối, USD</span></div><div><b>{so(last['volume'],4)}</b><span>Khối lượng, {symbol[:-4]}</span></div><div><b>{last['trade_count']}</b><span>Lệnh khớp</span></div></div>
      </div></div>''')

def last_measured():
    """Kết quả đo khi chạy trực tiếp (NIII-2), hiện khi dữ liệu đang xem không đo được độ trễ."""
    try:
        with open(HERE.parent/'report/bang_3_8_niii2_do_tre.csv',encoding='utf-8-sig') as f:
            p95={r['lan_chay']:float(r['p95_s']) for r in csv.DictReader(f) if r['khung']=='1s'}
        before,after=p95['Live Alpaca'],p95['Live Alpaca, có nhịp']
    except (OSError,KeyError,ValueError):
        return
    st.html(f'''<div class="tre"><b class="up">{so(after)}</b><span class="nho">giây, đo khi chạy trực tiếp với Alpaca. 95% số nến 1 giây đến nhanh hơn mức này</span></div>
      <div class="ts"><span>Trước khi có bản tin nhịp</span><i class="truoc">{so(before)} giây</i><span>Sau khi có bản tin nhịp</span><div><i class="sau" style="width:{max(3,after/before*100):.1f}%"></i><em>{so(after)} giây</em></div></div>''')

def latency_panel(window):
    """NIII-2: độ trễ = lúc nến đến topic crypto.ohlcv - lúc kết thúc cửa sổ nến."""
    with st.container(key='tre',height='stretch'):
        st.html('<h2 class="o-ten">Độ trễ của nến</h2><p class="nho">Từ lúc nến đóng tới lúc dashboard nhận được</p>')
        window='1m' if window=='15m' else window
        late=live.store.latency(window)
        if not late['n']:
            last_measured()
            st.html('<div class="trong"><b>Dữ liệu đang xem chưa đo được</b>'+('Giờ của nến không chạy theo đồng hồ thật vì đây là dữ liệu phát lại. Phát lại bằng <code>--stamp-now</code> để đo.'
                if late['simulated'] else 'Cần ít nhất một nến mới.')+'</div>')
            return
        limit=state.get('limit',5)
        over=sum(v>limit for v in late['values'])
        ok=late['p95']<=limit
        top=max(late['max'],limit)*1.12
        bars=''.join(f'<i class="{"qua" if v>limit else ""}" style="height:{max(0,v)/top*100:.1f}%"></i>' for v in late['values'])
        st.html(f'''<div class="tre"><b class="{'up' if ok else 'down'}">{so(late['p95'])}</b><span class="nho">giây, 95% số nến đến nhanh hơn mức này</span></div>
          <div class="cot" role="img" aria-label="Độ trễ của {late['n']} nến, từ nhanh đến chậm">{bars}<u style="bottom:{limit/top*100:.1f}%"></u></div>
          <p class="nho">{late['n']} nến {KHUNG[window]} gần nhất của 5 coin, từ nhanh đến chậm. Trung vị {so(late['p50'])} giây, chậm nhất {so(late['max'])} giây. Nến cuối đến lúc {datetime.fromtimestamp(late['last'],VN):%H:%M:%S %d/%m}.</p>''')
        st.slider('Ngưỡng cho phép (giây)',1,60,key='limit',help='Kéo để xem bao nhiêu nến vượt ngưỡng. Đường nét đứt trên biểu đồ là ngưỡng.')
        st.html(f'<div class="ket {"ok" if ok else "loi"}">{"Trong ngưỡng" if ok else "Vượt ngưỡng"}: {over}/{late["n"]} nến trễ hơn {limit} giây</div>')

def chart(symbol,window,rows,news,alerts,layers):
    frame=pd.DataFrame(rows)
    frame['time']=pd.to_datetime(frame['window_start'],utc=True).dt.tz_convert('Asia/Ho_Chi_Minh')
    n,step=len(frame),timedelta(seconds=STEP[window])
    x=frame.time.dt.tz_localize(None).tolist()
    volume='Khối lượng' in layers
    colors=[LEN if c>=o else XUONG for o,c in zip(frame.open,frame.close)]
    times=frame.time.dt.strftime('%H:%M:%S %d/%m').tolist()
    if state.focus:
        focus=state.focus[0].astimezone(VN).replace(tzinfo=None)
        near=min(range(n),key=lambda i:abs(x[i]-focus))
        side=max(timedelta(hours=3 if window=='15m' else 1),abs(x[near]-focus)*1.5)
        right=min(focus+side,x[-1]+side*.15)
        left=right-2*side
    else:
        hours=XEM[state.xem]
        # Coin ít lệnh: lùi thêm cho đủ 15 nến. Chừa mép phải cho nhãn giá.
        left=x[0]-step if hours is None else min(x[-1]-timedelta(hours=hours),x[max(0,n-15)]-step)
        right=x[-1]+max(2*step,(x[-1]-left)*.11)
    view=frame[[left<=v<=right for v in x]]
    if view.empty: view=frame
    low,high=view.low.min(),view.high.max()
    pad=(high-low or high*.001)*.09
    gio_vn=lambda v:v['at'].astimezone(VN).replace(tzinfo=None)
    points=[v for _,v in sentiment_points(news,rows) if left<=gio_vn(v)<=right] if 'Tin tức' in layers else []
    heights=[.68]+[.15]*bool(points)+[.17]*volume
    last_row=len(heights)
    fig=make_subplots(rows=last_row,cols=1,shared_xaxes=True,row_heights=heights,vertical_spacing=.03)
    tips=[f'<b>{t}</b><br>Mở {gia(r.open)}   Cao {gia(r.high)}<br>Thấp {gia(r.low)}   Đóng {gia(r.close)}<br>VWAP {gia(r.vwap)}   KL {so(r.volume,6)}' for t,r in zip(times,frame.itertuples())]
    bars=frame[['open','high','low','close']]
    cx=x
    if n==1 or min(b-a for a,b in zip(x,x[1:]))>step:
        # Plotly lấy khoảng cách nhỏ nhất làm bề rộng nến: thêm một mốc rỗng để nến thưa không phình to.
        cx,bars=x+[x[-1]+step],bars.reindex(range(n+1))
    fig.add_trace(go.Candlestick(x=cx,open=bars.open,high=bars.high,low=bars.low,close=bars.close,
        increasing_line_color=LEN,decreasing_line_color=XUONG,increasing_fillcolor=LEN,decreasing_fillcolor=XUONG,
        text=tips,hoverinfo='text',name=symbol),row=1,col=1)
    flat=(frame.high-frame.low)<frame.close*2e-5
    if flat.any():  # nến chỉ có một mức giá không có thân, chấm để vẫn thấy
        fig.add_trace(go.Scatter(x=frame.time[flat].dt.tz_localize(None),y=frame.close[flat],mode='markers',name='Nến một giá',hoverinfo='skip',
            marker=dict(size=6,color=[c for c,k in zip(colors,flat) if k])),row=1,col=1)
    if 'VWAP' in layers:
        # Nét chấm nối qua khoảng không có lệnh để dễ theo dõi, nến ở đó vẫn để trống.
        fig.add_trace(go.Scatter(x=x,y=frame.vwap,mode='lines',line=dict(color=VWAP,width=1,dash='dot'),opacity=.7,hoverinfo='skip',name='VWAP qua khoảng trống'),row=1,col=1)
        # Ngắt đường VWAP ở chỗ thiếu nến, không nối qua khoảng trống.
        vx,vy=[],[]
        for at,value in zip(x,frame.vwap):
            if vx and at-vx[-1]>step:
                vx.append(None)
                vy.append(None)
            vx.append(at)
            vy.append(value)
        fig.add_trace(go.Scatter(x=vx,y=vy,connectgaps=False,mode='lines',line=dict(color=VWAP,width=2),
            name='VWAP',hoverinfo='skip'),row=1,col=1)
    if volume:
        fig.add_trace(go.Bar(x=x,width=STEP[window]*800,y=frame.volume,marker_color=colors,marker_line_width=0,opacity=.75,name='Khối lượng',
            text=times,textposition='none',hovertemplate='%{text}<br>Khối lượng %{y:.6f}<extra></extra>'),row=last_row,col=1)
    marks=[a for a in alerts if a['window']==('1m' if window=='15m' else window) and dau_nen(rows[0])<=a['at']<=cuoi_nen(rows[-1])] if 'Cảnh báo' in layers else []
    if marks:
        fig.add_trace(go.Scatter(x=[a['at'].astimezone(VN).replace(tzinfo=None) for a in marks],y=[float(a['price']) for a in marks],
            mode='markers',name='Cảnh báo',marker=dict(size=13,color='#fff',line=dict(color=MUC,width=2),
                symbol=['triangle-up' if a['number']>0 else 'triangle-down' for a in marks]),
            text=[f"{so(a['number'],2,True)}σ" for a in marks],hovertemplate='Cảnh báo %{text}<extra></extra>'),row=1,col=1)
    price=frame.close.iloc[-1]
    fig.update_layout(height=600,margin=dict(l=4,r=64,t=8,b=40),paper_bgcolor=MUC,plot_bgcolor=MUC,separators=',.',
        font=dict(family='Archivo, sans-serif',color=CHU,size=14),showlegend=False,dragmode='pan',
        hovermode='x',hoverdistance=50,hoverlabel=dict(bgcolor='#fff',font=dict(color=MUC,size=14)),
        uirevision=f"{symbol}-{window}-{last_row}-{state.view}",xaxis_rangeslider_visible=False)
    spike=dict(showspikes=True,spikemode='across',spikesnap='cursor',spikethickness=1,spikecolor=CHU)
    fig.update_xaxes(type='date',range=[left,right],
        tickformat='%H:%M:%S<br>%d/%m' if window in ('1s','5s') else '%H:%M<br>%d/%m',tickangle=0,gridcolor=LUOI,**spike)
    fig.update_yaxes(side='right',gridcolor=LUOI,zeroline=False,nticks=7,tickformat=',.5~f',**spike)
    if volume: fig.update_yaxes(nticks=3,row=last_row,col=1)
    fig.update_yaxes(range=[low-pad,high+pad],row=1,col=1)
    fig.add_hline(y=price,line_dash='dot',line_color=colors[-1],line_width=1.5,row=1,col=1)
    fig.add_annotation(x=1,y=price,xref='paper',yref='y',text=f'<b>{gia(price)}</b>',showarrow=False,visible=not state.focus,
                       bgcolor=colors[-1],font=dict(color=MUC,size=14),xanchor='right',borderpad=4)
    if points:
        px,py=[gio_vn(v) for v in points],[v['number'] for v in points]
        fig.add_trace(go.Scatter(x=px,y=py,
            text=[f"{v['at'].astimezone(VN):%H:%M:%S %d/%m}<br>{escape(v['title'][:70])}" for v in points],
            hovertemplate='%{text}<br>Điểm FinBERT %{y:+.2f}<extra></extra>',name='FinBERT',mode='markers',
            # Que nối điểm xuống mức 0: mỗi tin độc lập nên không nối các tin với nhau.
            error_y=dict(type='data',symmetric=False,array=[max(-v,0) for v in py],arrayminus=[max(v,0) for v in py],width=0,thickness=3,color=TIN),
            marker=dict(size=13,color=TIN)),row=2,col=1)
        fig.update_yaxes(range=[-1.15,1.15],fixedrange=True,tickvals=[-1,0,1],ticktext=['−1','0','+1'],color=TIN,row=2,col=1)
        # Vạch mờ kéo từ tin lên giá để đối chiếu thời điểm.
        for moc in px: fig.add_vline(x=moc,line=dict(color=TIN,width=1,dash='dot'),opacity=.55,row=1,col=1)
    if state.focus: fig.add_vline(x=focus,line_color='#fff',line_width=2)
    return fig,frame,bool(points)

def chart_panel(symbol,window,rows,news,alerts):
    with st.container(key='bieudo',height='stretch'):
        with st.container(horizontal=True,vertical_alignment='bottom',horizontal_alignment='distribute'):
            st.segmented_control('Khung nến',list(KHUNG),format_func=KHUNG.get,key='window',required=True,on_change=doi_khung)
            st.segmented_control('Khoảng xem',list(XEM),key='xem',required=True,on_change=ve_moi_nhat)
            layers=st.pills('Hiện trên biểu đồ',LOP,selection_mode='multi',key='lop')
            st.button('Mới nhất',icon=':material/last_page:',on_click=ve_moi_nhat,help='Đưa biểu đồ về nến cuối')
        fig,frame,has_news=chart(symbol,window,rows,news,alerts,layers)
        st.plotly_chart(fig,width='stretch',key='ohlcv_chart',theme=None,config=dict(scrollZoom=False,displaylogo=False,displayModeBar=False))
        if state.focus: note=f'<b>Đang xem {state.focus[1]}</b> lúc {state.focus[0].astimezone(VN):%H:%M:%S %d/%m/%Y}. Bấm Mới nhất để quay lại.'
        elif has_news: note='Tam giác là cảnh báo 3σ. Dải giữa là điểm của từng tin, từ −1 tiêu cực đến +1 tích cực. Kéo để di chuyển.'
        elif 'Tin tức' in layers: note='Tam giác là cảnh báo 3σ. Không có tin nào trong khoảng đang xem. Kéo để di chuyển.'
        else: note='Kéo để di chuyển biểu đồ.'
        st.html(f'<div class="ket dam">{note}</div>')
    return frame

def news_panel(symbol,news,rows):
    with st.container(key='tin',height='stretch'):
        st.html(f'<h2 class="o-ten">Tin về {COINS[symbol]}</h2><p class="nho">Điểm FinBERT bằng xác suất tích cực trừ xác suất tiêu cực</p>')
        if not news:
            st.html('<div class="trong"><b>Chưa có tin đã chấm điểm</b>Tin sẽ hiện ở đây khi news_producer.py và sentiment.py đang chạy.</div>')
            return
        count={k:sum(v['label']==k for v in news) for k in NHAN}
        st.html('<div class="ty-le">'+''.join(f'<div class="bg-{k}" style="flex:{c}">{c} {NHAN[k].lower()}</div>' for k,c in count.items() if c)+'</div>')
        pick=st.segmented_control('Lọc tin',['all',*NHAN],format_func=lambda k:NHAN.get(k,'Tất cả'),key='loc_tin',required=True,label_visibility='collapsed')
        shown=[v for v in news if pick in ('all',v['label'])][:15]
        with st.container(height=360,border=False,key='ds_tin'):
            if not shown: st.html(f'<div class="trong"><b>Không có tin {NHAN[pick].lower()}</b>Chọn Tất cả để xem các tin khác.</div>')
            for item in shown:
                with st.container(key='tin_'+str(item['news_id']),horizontal=True,vertical_alignment='center'):
                    st.html(f'''<div class="bai"><div class="diem bg-{item['label']}"><b>{so(item['number'],2,True)}</b>{NHAN[item['label']]}</div>
                      <div><a href="{escape(item['url'],quote=True)}" target="_blank" rel="noopener">{escape(item['title'])}</a>
                      <p class="nho">{item['at'].astimezone(VN):%H:%M %d/%m/%Y}</p></div></div>''',width='stretch')
                    inside=co_nen(rows,item['at'])
                    st.button('Xem giá',key='xem_'+str(item['news_id']),icon=':material/my_location:',disabled=not inside,on_click=xem_tai,args=(item['at'],'giá quanh tin đăng'),
                        help='Đưa biểu đồ tới lúc đăng tin' if inside else 'Tin nằm ngoài khoảng thời gian của các nến đang giữ')

def alert_panel(symbol,alerts):
    with st.container(key='canhbao',height='stretch'):
        st.html('<h2 class="o-ten">Biến động bất thường</h2><p class="nho">Bấm vào một cảnh báo để xem trên biểu đồ</p>')
        if not alerts:
            st.html(f'<div class="trong"><b>Chưa có cảnh báo cho {COINS[symbol]}</b>Flink báo khi một nến biến động quá 3 lần độ lệch chuẩn của 20 nến trước đó.</div>')
            return
        order=st.segmented_control('Sắp xếp',['Mới nhất','Mạnh nhất'],key='xep',required=True,label_visibility='collapsed')
        shown=(sorted(alerts,key=lambda v:-abs(v['number'])) if order=='Mạnh nhất' else alerts)[:15]
        top=max(abs(v['number']) for v in alerts)
        rows=nen(symbol,'15m')
        with st.container(height=404,border=False,key='ds_cb'):
            for item in shown:
                up=item['number']>0
                key=f"{item['window']}_{item['at'].timestamp():.0f}"
                with st.container(key='hang_cb_'+key):
                    st.html(f'''<div class="cb"><b class="{huong(item['number'])}">{so(item['number'],1,True)}σ</b>
                      <div><p>{'Tăng' if up else 'Giảm'} mạnh tới {gia(float(item['price']))} USD</p><p class="nho">Nến {KHUNG[item['window']]}, {item['at'].astimezone(VN):%H:%M:%S %d/%m}, ngưỡng {float(item['threshold']):g}σ</p>
                      <div class="muc"><i style="width:{abs(item['number'])/top*100:.0f}%;background:{TANG if up else GIAM}"></i></div></div></div>''')
                    st.button('Xem cảnh báo trên biểu đồ',key='cb_'+key,on_click=xem_tai,args=(item['at'],'cảnh báo'),disabled=not co_nen(rows,item['at']))

def verify_panel(symbol):
    """NIII-1: tỷ lệ nến 1 phút của Flink khớp với Alpaca và Coinbase."""
    path=HERE.parent/'report/niii1_price_verify.json'
    with st.container(key='doichieu'):
        try:
            data=json.loads(path.read_text(encoding='utf-8'))
            tol,total=data['tolerances_pct'],data['overall']
            cell=lambda part,css:f'<div class="thanh"><div><i class="{css}" style="width:{part["match_pct"] or 0}%"></i></div>{so(part["match_pct"] or 0)}%</div>'
            body=''.join(f'''<tr class="{'chon' if r['symbol']==symbol else ''}"><td>{COINS[r['symbol']]}</td><td>{cell(r['flink_vs_coinbase'],'c')}</td>
                <td>{cell(r['flink_vs_alpaca'],'a')}</td><td>{r['n_flink_1m']} nến</td></tr>''' for r in data['per_coin'])
            cb=total['flink_vs_coinbase']
            st.html(f'''<div class="dc"><div class="lon"><h2 class="o-ten">Giá có đúng không?</h2><b>{so(cb['match_pct'])}%</b>
              {cb['n_within_tol']}/{cb['n_compared']} nến 1 phút lệch Coinbase không quá {so(tol['flink_vs_coinbase'],1)}%, đo ngày {datetime.fromisoformat(data['range_end_utc'].replace('Z','+00:00')).astimezone(VN):%d/%m/%Y}.<br>So với Alpaca ở mức {so(tol['flink_vs_alpaca'],1)}%: {so(total['flink_vs_alpaca']['match_pct'])}% khớp.</div>
              <table><tr><th>Coin</th><th>Khớp Coinbase, lệch tối đa {so(tol['flink_vs_coinbase'],1)}%</th><th>Khớp Alpaca, lệch tối đa {so(tol['flink_vs_alpaca'],1)}%</th><th></th></tr>{body}</table></div>''')
        except FileNotFoundError:
            st.html('<div class="trong"><b>Chưa có kết quả đối chiếu giá</b>Chạy <code>python part3/verify_prices.py</code> để tạo.</div>')
        except (KeyError,TypeError,ValueError) as exc:
            st.html(f'<div class="trong"><b>Không đọc được kết quả đối chiếu giá</b>{escape(str(exc))}. Chạy lại <code>python part3/verify_prices.py</code>.</div>')

@st.fragment(run_every=refresh)
def render():
    giu_lua_chon()
    symbol,window=state.symbol,state.window
    _,received,rejected=live.store.snapshot(symbol,'1m')
    rows=nen(symbol,window)
    news,alerts=signals.store.snapshot(symbol)
    if live.error: st.warning('Mất kết nối Redpanda, đang tự kết nối lại. Các nến cũ được giữ nguyên. '+live.error,icon=':material/cloud_off:')
    if signals.error: st.warning('Mất kết nối luồng tin và cảnh báo, đang tự kết nối lại. '+signals.error,icon=':material/cloud_off:')
    if not live.thread.is_alive(): st.error('Bộ đọc dữ liệu đã dừng. Mở Cài đặt và bấm Kết nối lại.',icon=':material/error:')
    left,right=st.columns([1,2.7])
    with left:
        coin_panel(window)
        latency_panel(window)
    with right:
        with st.container(key='khoi',height='stretch',gap=None):
            with st.container(key='gia'):
                if rows: price_panel(symbol,window,rows)
                elif not received and not live.error and datetime.now(timezone.utc)-state.mo_luc<timedelta(seconds=20):
                    st.html('<p class="to" style="font-size:2.4rem;font-weight:800;margin:0">Đang nạp dữ liệu từ Redpanda</p><p style="margin:.5rem 0 0;color:#C6D2E2">Thường mất vài giây.</p>')
                else: st.html(f'<p class="to" style="font-size:2.4rem;font-weight:800;margin:0">Chưa có nến {KHUNG[window]} của {COINS[symbol]}</p><p style="margin:.5rem 0 0;color:#C6D2E2">Kiểm tra Redpanda, producer.py và job Flink đã chạy chưa. Dashboard không hiển thị giá giả.</p>')
            if rows: frame=chart_panel(symbol,window,rows,news,alerts)
            else:
                other=[KHUNG[w] for w in KHUNG if nen(symbol,w)]
                hint=f'Đang có nến {", ".join(other)}, bấm để xem.' if other else 'Các khung còn lại cũng chưa có nến.'
                with st.container(key='bieudo',height='stretch'):
                    st.segmented_control('Khung nến',list(KHUNG),format_func=KHUNG.get,key='window',required=True,on_change=doi_khung)
                    st.html(f'<div class="trong"><b>Biểu đồ sẽ hiện khi có nến đầu tiên</b>{hint}</div>')
                    st.html('''<div class="trong"><b>Cần chạy ba phần này để có dữ liệu</b><ol>
                      <li>Redpanda và cụm Flink: <code>docker compose up -d</code> rồi <code>docker compose -f part3/flink/docker-compose.yml up -d</code></li>
                      <li>Job gom nến: <code>docker compose -f part3/flink/docker-compose.yml exec jobmanager flink run -d -py /opt/part3/flink/flink_ohlcv.py</code></li>
                      <li>Nguồn giá: <code>python part3/producer.py</code></li></ol></div>''')
    left,right=st.columns([1.65,1])
    with left: news_panel(symbol,news,nen(symbol,'15m'))
    with right: alert_panel(symbol,alerts)
    verify_panel(symbol)
    with st.container(key='dulieu'),st.expander(f'Bảng dữ liệu {len(rows)} nến {KHUNG[window]} của {COINS[symbol]}',icon=':material/table_rows:'):
        if rows: st.dataframe(frame.drop(columns=['window_start','den'],errors='ignore').rename(columns={'time':'Giờ Việt Nam'}),width='stretch')
        st.caption(f'Đã nhận {so(received,0)} nến hợp lệ. Đã loại {rejected} nến và {signals.store.rejected} tin hoặc cảnh báo không hợp lệ.')
    if state.pop('cuon',False):
        st.html(f"<script>/*{state.view}*/document.querySelector('.st-key-khoi').scrollIntoView({{behavior:'smooth',block:'start'}})</script>",unsafe_allow_javascript=True)

render()
