"""II05: streamlit run part2/app.py"""
import streamlit as st
from rag import ask

st.set_page_config(page_title='Hỏi đáp báo cáo tài chính',page_icon='📄',layout='wide')
st.title('Hỏi đáp báo cáo tài chính')
st.caption('Tra cứu báo cáo SEC và tạo câu trả lời có nguồn bằng Ollama.')
with st.sidebar:
    k = st.slider('Số đoạn truy xuất',1,10,3)
    method = st.selectbox('Cách tìm kiếm',['sparse_dense','bm25_dense','rerank'])
    smart = st.toggle('Dịch câu hỏi + lọc theo công ty (NII-1)',True,
        help='Câu không phải tiếng Anh được dịch trước khi tìm; câu nhắc tên công ty chỉ tìm trong báo cáo công ty đó; câu so sánh lấy đoạn riêng cho từng công ty.')
    periods = st.toggle('Chuẩn hoá số và năm, lọc đúng kỳ báo cáo (NII-3)',True,
        help='"FY23", "năm tài chính 2023", "383,3 tỷ USD" được đưa về một cách viết; câu có năm chỉ tìm trong báo cáo năm đó. Câu hỏi theo quý chưa được lọc.')
    st.info('Đối chiếu đoạn nguồn trước khi sử dụng số liệu. Có mã nguồn hợp lệ chưa chứng minh câu trả lời đúng.')
with st.form('question'):
    question = st.text_area('Câu hỏi',placeholder='What risks does NVIDIA describe from U.S. export controls on its products to China?')
    submitted = st.form_submit_button('Tìm và trả lời',type='primary')
if submitted:
    if not question.strip():
        st.warning('Bạn hãy nhập câu hỏi.')
    else:
        st.session_state.pop('answer',None)
        try:
            with st.spinner('Đang tìm bằng chứng và tạo câu trả lời…'):
                st.session_state.answer = ask(question,k,method,smart=smart,periods=periods)
        except (RuntimeError,ValueError) as exc:
            st.error(str(exc))
if 'answer' in st.session_state:
    result = st.session_state.answer
    st.subheader('Kết quả')
    st.caption(result.question)
    MODES = {'per_company':'So sánh: lấy đoạn riêng cho từng công ty','filter':'Lọc theo công ty','baseline':'Tìm trên toàn bộ kho'}
    notes = [MODES[result.mode]] + ([f"Công ty: {', '.join(result.tickers)}"] if result.tickers else [])
    if result.years:
        notes.append(f"Năm tài chính: {', '.join(map(str,result.years))}")
    if result.normalized and result.normalized != result.question:
        notes.append(f'Chuẩn hoá: "{result.normalized}"')
    if result.search_query and result.search_query not in (result.question,result.normalized):
        notes.append(f'Câu dùng để tìm: "{result.search_query}"')
    st.caption(' · '.join(notes))
    if result.year_note:
        st.warning(result.year_note)
    if result.status == 'answered':
        st.write(result.answer)
        if result.figure_note:
            st.info(result.figure_note)
        if result.answer_en:
            with st.expander('Bản tiếng Anh gốc (để đối chiếu bản dịch)'):
                st.write(result.answer_en)
        st.write('Nguồn được model viện dẫn: '+' '.join(f'[{s}]' for s in result.citations))
    else:
        messages = {'year_not_found':'Không trả lời vì kho không có báo cáo của năm được hỏi. Hãy hỏi lại với một năm đang có.',
                    'insufficient_evidence':'Chưa đủ bằng chứng để trả lời.',
                    'invalid_citations':'Model chưa cung cấp mã nguồn hợp lệ; câu trả lời chưa được hiển thị.',
                    'invalid_response':'Model trả về kết quả chưa đúng định dạng; hãy thử lại.'}
        st.warning(messages[result.status])
    st.caption(f'Truy xuất: {result.retrieval_seconds:.2f}s · Sinh câu trả lời: {result.generation_seconds:.2f}s')
    st.subheader('Các đoạn tài liệu tìm được')
    for source in result.sources:
        with st.expander(f'[{source.id}] {source.company} · {source.form} {source.period}',expanded=source.id in result.citations):
            st.caption(source.section)
            st.text(source.text)
