"""II05: streamlit run part2/app.py"""
import streamlit as st
from rag import ask

st.set_page_config(page_title='Hỏi đáp báo cáo tài chính',page_icon='📄',layout='wide')
st.title('Hỏi đáp báo cáo tài chính')
st.caption('Tra cứu báo cáo SEC và tạo câu trả lời có nguồn bằng Ollama.')
with st.sidebar:
    k = st.slider('Số đoạn truy xuất',1,10,3)
    method = st.selectbox('Cách tìm kiếm',['sparse_dense','bm25_dense','rerank'])
    st.info('Đối chiếu đoạn nguồn trước khi sử dụng số liệu. Có mã nguồn hợp lệ chưa chứng minh câu trả lời đúng.')
with st.form('question'):
    question = st.text_area('Câu hỏi',placeholder='What risks does NVIDIA describe from U.S. export controls on its products to China?')
    submitted = st.form_submit_button('Tìm và trả lời',type='primary')
@st.cache_resource
def tokenizer():
    import os
    from tokenizers import Tokenizer
    path = os.getenv("BGE_TOKENIZER")
    if not path:
        from huggingface_hub import hf_hub_download
        path = hf_hub_download("Qdrant/bge-small-en-v1.5-onnx-Q", "tokenizer.json",
                               revision="aa8f8b060edb00e03bfdd08813a2949946c8ba55")
    tok = Tokenizer.from_file(path)
    tok.no_truncation()
    tok.no_padding()
    return tok


def validate_question(text):
    import re
    if not text.strip():
        return "Bạn hãy nhập câu hỏi."
    if len(text)>12000:
        return "Câu hỏi quá dài. Hãy chia nhỏ trước khi kiểm tra giới hạn 512 token."
    try:
        count = len(tokenizer().encode(text.strip()).ids)
    except Exception:
        return "Chưa tải được bộ đếm token BGE. Kiểm tra kết nối hoặc đặt BGE_TOKENIZER tới tokenizer.json."
    if count>512:
        return f"Câu hỏi có {count} token, vượt giới hạn 512 token của BGE. Hãy tách thành các câu ngắn hơn. Chưa gửi truy vấn."
    if len(re.findall(r"\w+", text))<3:
        return "Hãy bổ sung doanh nghiệp, chỉ tiêu và kỳ báo cáo. Ví dụ: Doanh thu của NVIDIA năm tài chính 2024 là bao nhiêu?"
    return None


if submitted:
    st.session_state.pop('answer',None)
    warning = validate_question(question)
    if warning:
        st.warning(warning)
    else:
        try:
            with st.spinner('Đang tìm bằng chứng và tạo câu trả lời…'):
                st.session_state.answer = ask(question,k,method)
        except (RuntimeError,ValueError) as exc:
            st.error(str(exc))
if 'answer' in st.session_state:
    result = st.session_state.answer
    st.subheader('Kết quả')
    st.caption(result.question)
    if result.status == 'answered':
        st.write(result.answer)
        st.write('Nguồn được model viện dẫn: '+' '.join(f'[{s}]' for s in result.citations))
    else:
        messages = {'insufficient_evidence':'Chưa đủ bằng chứng để trả lời.',
                    'invalid_citations':'Model chưa cung cấp mã nguồn hợp lệ; câu trả lời chưa được hiển thị.',
                    'invalid_response':'Model trả về kết quả chưa đúng định dạng; hãy thử lại.'}
        st.warning(messages[result.status])
    st.caption(f'Truy xuất: {result.retrieval_seconds:.2f}s · Sinh câu trả lời: {result.generation_seconds:.2f}s')
    st.subheader('Các đoạn tài liệu tìm được')
    for source in result.sources:
        with st.expander(f'[{source.id}] {source.company} · {source.form} {source.period}',expanded=source.id in result.citations):
            st.caption(source.section)
            st.text(source.text)
