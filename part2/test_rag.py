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
    assert [c['tickers'] for c in calls] == [['LLY'], ['JPM']] and [c['k'] for c in calls] == [2, 1]
    assert [s.ticker for s in sources] == ['LLY', 'JPM', 'LLY']
    assert [s.id for s in sources] == ['S1', 'S2', 'S3']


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
