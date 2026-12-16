"""II02: check a local Ollama model with a short grounded finance question.

Run: python part2/smoke_llm.py --model qwen2.5:3b
This is an LLM smoke test, not the complete RAG pipeline or evaluation.
"""
import argparse
import datetime
import json
import platform
import time
import urllib.request
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='qwen2.5:3b')
    parser.add_argument('--url', default='http://127.0.0.1:11434')
    args = parser.parse_args()
    base = args.url.rstrip('/')
    with urllib.request.urlopen(base+'/api/tags', timeout=15) as response:
        models = json.load(response)
    if args.model not in {m['name'] for m in models.get('models', [])}:
        raise SystemExit(f'Model not installed. Run: ollama pull {args.model}')
    prompt = ('Answer only from the following context. Cite [S1]. If information is missing, say so.\n'
              'Context [S1]: Example Company reported total revenue of USD 120 million for FY2024.\n'
              'Question: What was Example Company total revenue in FY2024?')
    payload = {'model': args.model, 'prompt': prompt, 'stream': False,
               'options': {'temperature': 0, 'num_predict': 160, 'num_ctx': 2048}}
    started = time.perf_counter()
    request = urllib.request.Request(base+'/api/generate', data=json.dumps(payload).encode(),
                                     headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request, timeout=600) as response:
        result = json.load(response)
    answer = result.get('response','').strip()
    if not result.get('done') or not answer:
        raise SystemExit('Generation did not complete with a nonempty answer.')
    report = {'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'platform': platform.platform(), 'python': platform.python_version(),
              'model': args.model, 'endpoint': base, 'options': payload['options'],
              'prompt': prompt, 'answer': answer,
              'elapsed_seconds': round(time.perf_counter()-started, 3),
              'eval_count': result.get('eval_count'),
              'checks': {'nonempty_completed_generation': True,
                         'contains_expected_value': '120' in answer,
                         'contains_source_marker': '[S1]' in answer},
              'note': 'Synthetic context for setup verification only; manually review answer correctness.'}
    out = Path(__file__).parent/'evidence'/'II02_llm_smoke.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print('Saved:',out)

if __name__ == '__main__':
    main()
