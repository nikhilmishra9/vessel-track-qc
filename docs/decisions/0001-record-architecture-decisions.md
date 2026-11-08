# 1. Record Architecture Decisions

Date: 2026-11-02

## Status
Accepted

## Context
Vessel tracking position data frequently contains GPS errors, transmission noise, and format inconsistencies. High volume makes raw LLM processing prohibitively slow and expensive, while simple heuristic filters suffer from high false alarm rates on legitimate vessel manoeuvres (e.g. anchor swing, holding loops).

## Decisions
1. **Hybrid Deterministic + LLM Pipeline:** Use cheap deterministic detectors to maximize recall, then pass only small contextual windows to the LLM to achieve high precision without excessive token costs.
2. **Deterministic Physics Verification:** Validate verdict IDs, type/action compatibility, confidence, and hard physical velocity boundaries. The LLM cannot override hard physical impossibilities. Recomputing every cited metric remains planned work.
3. **Auditability First:** Retain `source_row` across all stages and record every change in `cleaning_log.json`.
4. **Mockable LLM Interface:** Abstract LLM interaction behind an `LLMClient` protocol to facilitate deterministic offline integration testing.
