"""Hỏi đáp trên tệp người dùng tải lên (PDF, DOCX, TXT): đọc chữ, cắt đoạn, tìm bằng BM25 ngay trong app, rồi dùng chung bước viết của rag.py.

Không cần Qdrant hay API tìm kiếm, chỉ cần Ollama. Tệp nằm trong bộ nhớ, không ghi ra đĩa.
shortcut: BM25 chỉ khớp chữ chứ không hiểu nghĩa, cần tìm theo nghĩa thì thêm mô hình nhúng đa ngữ.
"""
from collections import Counter
from io import BytesIO
import math
from pathlib import Path
import re
import time
import unicodedata
from xml.etree import ElementTree
import zipfile

import rag
from guard import check_question, normalize_text

SIZE, OVERLAP = 1200, 200  # ký tự; 10 đoạn vẫn vừa num_ctx
SUMMARY = re.compile(r'\b(?:tom tat|noi dung chinh|y chinh|(?:noi|viet) ve|summar\w+|main (?:points?|ideas?)|about)\b')
# Bỏ những chữ này mà không còn gì là hỏi cả tệp; còn lại ("tóm tắt phần kết luận") thì tìm phần đó.
WHOLE = set('tom tat noi dung chinh y viet ve cai gi dieu van de chu nay cua cho toi minh giup hay trong tai lieu tep file van ban bao cao bai la co nhung cac ngan gon '
            'summarize summarise summary main point points idea ideas what is this the document report about of please briefly it'.split())
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

def read_pages(name, data):
    """[(vị trí, chữ)]. Báo ValueError bằng tiếng Việt khi không đọc được."""
    kind = Path(name).suffix.lower()
    try:
        if kind == '.pdf':
            from pypdf import PdfReader
            pages = [(f'trang {i}', page.extract_text()) for i, page in enumerate(PdfReader(BytesIO(data)).pages, 1)]
        elif kind == '.docx':
            pages = [('', _docx(data))]
        elif kind in ('.txt', '.md'):
            pages = [('', data.decode('utf-16' if data[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'))]
        else:
            raise ValueError('Chỉ nhận tệp PDF, DOCX, TXT hoặc MD.')
    except UnicodeDecodeError as exc:
        raise ValueError('Tệp chữ này không phải UTF-8. Hãy lưu lại dạng UTF-8 rồi tải lên.') from exc
    except ValueError:
        raise
    except Exception as exc:  # pypdf, zipfile, ElementTree mỗi thư viện một loại lỗi khi tệp hỏng hoặc có mật khẩu
        raise ValueError('Không đọc được tệp. Tệp có thể bị hỏng hoặc có mật khẩu.') from exc
    pages = [(where, _tidy(unicodedata.normalize('NFC', text))) for where, text in pages]
    if not any(re.search(r'\w', text) for _, text in pages):
        raise ValueError('Tệp không có chữ để đọc. Nếu là bản scan thì cần nhận dạng chữ (OCR) trước.')
    return pages

def _tidy(text):
    lines = [' '.join(line.split()) for line in text.splitlines() if line.strip()]
    # PDF xuất từ Google Docs trả về mỗi từ một dòng: nối lại thành câu
    return (' ' if len(lines) > 20 and len(' '.join(lines).split()) < 2*len(lines) else '\n').join(lines)

def _docx(data):
    """Chữ theo đúng thứ tự trong tệp; mỗi hàng của bảng nằm trên một dòng để số không rời khỏi tên chỉ tiêu."""
    words = lambda node: ''.join(t.text or '' if t.tag == W+'t' else ' ' for t in node.iter() if t.tag in (W+'t', W+'tab', W+'br'))
    lines = []
    part = zipfile.ZipFile(BytesIO(data)).open('word/document.xml')
    xml = part.read(50_000_001)  # tệp nén 20 MB có thể bung ra vài GB
    if len(xml) > 50_000_000:
        raise ValueError('Tệp DOCX quá lớn sau khi giải nén.')
    for block in ElementTree.fromstring(xml).find(W+'body'):
        rows = list(block.iter(W+'tr')) if block.tag == W+'tbl' else []
        lines += [' | '.join(words(cell).strip() for cell in row.iter(W+'tc')) for row in rows] or [words(p) for p in block.iter(W+'p')]
    return '\n'.join(line for line in lines if line.strip())

def split(pages):
    """[(vị trí, đoạn)]: ngắt ở cuối dòng hoặc cuối câu, đoạn sau lặp lại phần cuối đoạn trước."""
    chunks = []
    for where, text in pages:
        start = 0
        while start < len(text):
            end = start+SIZE
            if end < len(text):
                cut = max(text.rfind(mark, start+SIZE//2, end) for mark in ('\n', '. ', '; '))
                end = cut+1 if cut > 0 else end
            if text[start:end].strip():
                chunks.append((where, text[start:end].strip()))
            if end >= len(text):
                break
            # bắt đầu ở đầu dòng nếu được: cắt giữa hàng của bảng thì số mất tên chỉ tiêu
            back = max(text.find('\n', end-OVERLAP, end-1), 0) or text.find(' ', end-OVERLAP, end)
            start = back+1 if back > start else end
    return chunks

def terms(text):
    """Từ đơn và cặp từ liền nhau, đã bỏ dấu: gõ không dấu vẫn tìm được, và "lợi nhuận" khác "lợi ích"."""
    words = re.findall(r'[a-z0-9]+', normalize_text(text))
    return words + [' '.join(pair) for pair in zip(words, words[1:])]

def search(query, chunks, k):
    """BM25. Đoạn không trùng chữ nào thì bỏ."""
    docs = [Counter(terms(text)) for _, text in chunks]
    average = sum(d.total() for d in docs)/len(docs)
    scores = [0.0]*len(docs)
    for term in set(terms(query)):
        seen = sum(term in d for d in docs)
        weight = math.log(1+(len(docs)-seen+.5)/(seen+.5))
        for i, d in enumerate(docs):
            if term in d:
                scores[i] += weight*d[term]*2.5/(d[term]+1.5*(.25+.75*d.total()/average))
    best = sorted((i for i, s in enumerate(scores) if s), key=lambda i: -scores[i])[:k]
    return [chunks[i] for i in best]

def is_vietnamese(text):
    letters = [c for c in text if c.isalpha()]
    return sum(c in 'ăâđêôơưĂÂĐÊÔƠƯ' or 'ạ' <= c.lower() <= 'ỹ' for c in letters) > .05*len(letters)

def ask_file(question, name, chunks, k=4, progress=None):
    """Như rag.ask nhưng chỉ đọc tệp đã tải lên."""
    guard = check_question(question)
    if guard.status == 'prompt_injection':  # các luật khác dành cho kho SEC: báo cáo phân tích có thể nói thẳng về khuyến nghị, giá mục tiêu
        return rag.Answer(question, 'Từ chối: Câu hỏi yêu cầu bỏ qua quy tắc của ứng dụng.', [], [], guard.status, 0.0, 0.0, guard.category)
    start = time.perf_counter()
    vietnamese = is_vietnamese(' '.join(text for _, text in chunks[:20]))
    query = question if vietnamese else rag.translate_to_english(question)
    note = ''
    asked = normalize_text(question)
    if SUMMARY.search(asked) and not set(re.findall(r'[a-z0-9]+', asked)) - WHOLE:
        found = chunks[:k]
        if len(chunks) > k:
            note = f'Chỉ đọc {k} đoạn đầu trong {len(chunks)} đoạn của tệp. Muốn biết phần khác, hãy hỏi thẳng vào phần đó.'
    else:
        found = search(query, chunks, k)
        if not found:
            note = f'Không đoạn nào trong tệp có từ của câu hỏi. Tệp viết bằng tiếng {"Việt" if vietnamese else "Anh"}, hãy thử hỏi bằng từ có trong tệp.'
    sources = [rag.Source(f'S{i}', name, 'TEP', 'Tệp tải lên', where or f'đoạn {chunks.index((where, text))+1}', '', text) for i, (where, text) in enumerate(found, 1)]
    retrieved = time.perf_counter()
    on_text = None
    if progress is not None:
        progress['sources'] = sources
        on_text = lambda text: progress.__setitem__('text', text)
    text, citations, status = rag.generate(query, sources, on_text=on_text)
    answer_en = ''
    if status == 'answered' and query != question:
        translated = rag.translate_answer(text, question, on_text=on_text)
        if translated != text:
            answer_en, text = text, translated
        else:
            note = f'{note} Chưa dịch được nên hiện nguyên văn tiếng Anh.'.strip()
    elif status == 'answered' and rag.FOREIGN.search(text) and not rag.FOREIGN.search(' '.join(s.text for s in sources)):
        note = f'{note} Mô hình viết lẫn chữ nước ngoài, hãy đọc đoạn nguồn bên cạnh.'.strip()
    return rag.Answer(question, text, citations, sources, status, round(retrieved-start, 3), round(time.perf_counter()-retrieved, 3),
                      search_query=query, mode='file', answer_en=answer_en, year_note=note)
