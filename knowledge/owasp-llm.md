---
id: OWASP-LLM
title: OWASP Top 10 for LLM Applications (summary)
version: 2025 summary 1
url: https://genai.owasp.org/llm-top-10/
---
## Prompt injection
Direct or indirect text can override intended behaviour. No filter prevents it completely, so privilege limits and output checks matter most.
## Improper output handling
Model output must be validated like any other untrusted input before it reaches a browser, a database or a shell.
## Excessive agency
Problems grow with too many functions, too much permission or too much autonomy. Reduce each one.
## Unbounded consumption
Set limits on tokens, cost, time and retries for every run.
