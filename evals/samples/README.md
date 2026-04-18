# evals/samples

## summary_outputs.jsonl
- 각 줄은 JSON 객체 1개(JSONL).
- 형식 2가지 중 하나를 사용합니다.
  - `{"id":"...", "output": { ...KpopNewsSummary JSON... }}`
  - `{"id":"...", ...KpopNewsSummary JSON... }`  (output 키 없이 바로 스키마)

## 실행

```bash
python evals/validate_summary_output.py --input evals/samples/summary_outputs.jsonl
```

