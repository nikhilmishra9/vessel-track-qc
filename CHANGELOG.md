# Changelog

All notable changes to `vessel-track-qc` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-11-02

### Added
- Initial project architecture and blueprint definition (`project.md`).
- Project layout, directory structure, and configuration templates.
- Seeded synthetic sample dataset generator (`tools/generate_sample.py`).
- Benchmark raw sample data (`sample_data/raw_positions_sample.xlsx`) and evaluation key (`sample_data/answer_key.xlsx`).
- Core module skeletons for data ingestion, cleaning, segmentation, deterministic detectors, LLM triage, verification, and output writing.
- `vtqc evaluate --voyage VY-YYYY-NNNN` for answer-key evaluation of a filtered pipeline run.

### Changed
- Documented the implemented v0.1 prototype behavior, including Gemini as the default provider and current evaluation, verification, and resolution limitations.
