---
dataset_info:
  features:
  - name: prompt
    list:
    - name: content
      dtype: string
    - name: role
      dtype: string
  - name: completion
    dtype: string
  - name: schema
    dtype: string
  splits:
  - name: train
    num_bytes: 178646
    num_examples: 100
  download_size: 81183
  dataset_size: 178646
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train-*
---
