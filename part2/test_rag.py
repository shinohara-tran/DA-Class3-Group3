"""NII-1: test nhận diện công ty, dịch câu hỏi và truy xuất theo từng công ty (giả lập API). pytest -q part2/test_rag.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rag  # noqa: E402

Q07 = 'Compare how Eli Lilly and JPMorgan Chase describe risks related to artificial intelligence.'
Q09 = 'Microsoft gặp những rủi ro cạnh tranh nào trong mảng điện toán đám mây?'


def test_find_tickers():
    assert rag.find_tickers(Q07) == ['LLY', 'JPM']
    assert rag.find_tickers(Q09) == ['MSFT']
    assert rag.find_tickers("How did Apple's iOS privacy changes affect Meta's ads?") == ['AAPL', 'META']
    assert rag.find_tickers('an apple a day and amazon rainforest meta-analysis') == []
    assert rag.find_tickers('So sánh NVDA và AMD') == ['NVDA', 'AMD']


def test_needs_translation():
    assert rag.needs_translation(Q09) and not rag.needs_translation(Q07)


def fake_backend(monkeypatch, calls, chat_reply='What cloud competition risks does Microsoft face?'):
    def request_json(url, payload=None, timeout=180):
        if url.endswith('/api/status'):
            return {'collection': 'team_docs_final', 'points_count': 14022}
        if url.endswith('/api/chat'):
            return {'message': {'content': chat_reply}}
        calls.append(payload)
        rows = [{'full_text': f'{t} text {i}', 'ticker': t} for t in payload.get('tickers', ['ANY']) for i in range(payload['k'])]
        return {'results': rows}
    monkeypatch.setattr(rag, 'request_json', request_json)


def test_comparison_gets_chunks_from_each_company(monkeypatch):
    calls = []
    fake_backend(monkeypatch, calls)
    sources, query, tickers, mode = rag.smart_retrieve(Q07, k=3)
    assert mode == 'per_company' and query == Q07
    assert [c['tickers'] for c in calls] == [['LLY'], ['JPM']] and [c['k'] for c in calls] == [2, 2]
    assert [s.ticker for s in sources] == ['LLY', 'LLY', 'JPM', 'JPM']
    assert [s.id for s in sources] == ['S1', 'S2', 'S3', 'S4']


def test_vietnamese_question_translated_and_filtered(monkeypatch):
    calls = []
    fake_backend(monkeypatch, calls)
    sources, query, tickers, mode = rag.smart_retrieve(Q09, k=3)
    assert query == 'What cloud competition risks does Microsoft face?'
    assert mode == 'filter' and calls[0]['tickers'] == ['MSFT'] and calls[0]['query'] == query


def test_unknown_company_falls_back_to_full_search(monkeypatch):
    calls = []
    fake_backend(monkeypatch, calls)
    sources, _, tickers, mode = rag.smart_retrieve('What are typical risks in 10-K filings?', k=2)
    assert tickers == [] and mode == 'baseline' and 'tickers' not in calls[0]


def test_translation_failure_keeps_original(monkeypatch):
    def down(url, payload=None, timeout=180):
        raise RuntimeError('down')
    monkeypatch.setattr(rag, 'request_json', down)
    assert rag.translate_to_english(Q09) == Q09


def fake_llm(monkeypatch, chats, translated='Bản dịch', fail_translate=False):
    """Model giả: trích đoạn đầu tiên nó được đưa; lời gọi không có 'format' là lời gọi dịch."""
    def request_json(url, payload=None, timeout=180):
        if url.endswith('/api/status'):
            return {'collection': 'team_docs_final'}
        if url.endswith('/api/search'):
            return {'results': [{'full_text': f'{t} text {i}', 'ticker': t, 'company_name': t + ' Inc'}
                                for t in payload.get('tickers', ['ANY']) for i in range(payload['k'])]}
        chats.append(payload)
        user = payload['messages'][1]['content']
        if 'format' not in payload:
            if 'QUESTION:' in user and fail_translate:
                raise RuntimeError('down')
            text = translated if 'QUESTION:' in user else 'What cloud risks does Microsoft face?'
            return {'done': True, 'message': {'content': text}}
        sid = rag.re.search(r'\[(S\d+)\]', user).group(1)
        body = {'answer': 'answer from ' + sid, 'citations': [sid], 'insufficient_evidence': False}
        return {'done': True, 'message': {'content': rag.json.dumps(body)}}
    monkeypatch.setattr(rag, 'request_json', request_json)


def test_comparison_never_shows_one_company_the_other_ones_sources(monkeypatch):
    chats = []
    fake_llm(monkeypatch, chats)
    r = rag.ask(Q07, k=3)
    prompts = [c['messages'][1]['content'] for c in chats]
    assert len(prompts) == 2
    assert 'LLY text' in prompts[0] and 'JPM text' not in prompts[0]
    assert 'JPM text' in prompts[1] and 'LLY text' not in prompts[1]
    assert r.citations == ['S1', 'S3'] and r.answer_en == ''
    assert '**LLY Inc (LLY):** answer from S1' in r.answer and '**JPM Inc (JPM):** answer from S3' in r.answer


def test_vietnamese_answer_is_translated_and_english_kept(monkeypatch):
    fake_llm(monkeypatch, [])
    r = rag.ask(Q09, k=3)
    assert r.answer == 'Bản dịch' and r.answer_en == 'answer from S1' and r.mode == 'filter'
    fake_llm(monkeypatch, [], fail_translate=True)
    assert rag.ask(Q09, k=3).answer == 'answer from S1'


def test_baseline_unchanged(monkeypatch):
    chats = []
    fake_llm(monkeypatch, chats)
    r = rag.ask(Q09, k=3, smart=False)
    assert len(chats) == 1 and Q09 in chats[0]['messages'][1]['content'] and r.answer_en == ''


def test_guard_blocks_before_any_call(monkeypatch):
    def no_call(*args, **kwargs):
        raise AssertionError('không được gọi dịch vụ')
    monkeypatch.setattr(rag, 'request_json', no_call)
    r = rag.ask('Giá cổ phiếu NVIDIA hôm nay là bao nhiêu?', k=3)
    assert r.status == 'out_of_scope_realtime' and r.refusal_reason and r.mode == 'baseline' and r.sources == []
