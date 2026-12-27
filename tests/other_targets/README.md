# External target: Hugging Face Synthea sample

Dataset: `george-essam-ai/synthea-healthcare-dataset`.

Download the four parquet files and convert them to CSV with the same names:

```bash
mkdir -p tests/other_targets/hf_synthea
cd tests/other_targets/hf_synthea
for f in patients conditions medications observations; do
  curl -sL -o "$f.parquet" \
    "https://huggingface.co/datasets/george-essam-ai/synthea-healthcare-dataset/resolve/main/$f.parquet"
done
```

Convert with `uv run --with pyarrow --with pandas` and `to_csv(index=False)`.
Then run:

```bash
python run.py --data tests/other_targets/hf_synthea --out tests/other_targets/hf_out --salt hf-target
```

Result on 2026-12-27:

- 14,686 patients
- 161,014 conditions
- 530,681 medications (80 rejected: stop before start)
- 2,490,591 observations (4,016 rejected)
- default cohort answer: 187 patients
- runtime: about 3.5 minutes
