# Model providers

The app talks to one of two providers through the OpenAI-compatible protocol. The provider follows the model name: a name starting with `gemini` goes to Gemini, anything else to Databricks. `PROVIDER` in `.env` only picks which default model is used when `MODEL` is not set.

| | Databricks (default) | Gemini |
|---|---|---|
| Default model | `databricks-llama-4-maverick` | `gemini-3.5-flash` |
| Default judge | `databricks-meta-llama-3-3-70b-instruct` | `gemini-3.1-flash-lite` |
| Setup | workspace URL + token | free key from Google AI Studio |
| Free-tier limits met in practice | none that mattered | **20 requests per day per model** |

## What was checked live on Gemini

Run on the fictional sample notes, December 2026, before the daily quota ran out:

- The agent loop with tool calling, on `gemini-3.5-flash` and `gemini-3.1-flash-lite`, two questions each. Both answered the in-scope question with correct citations that passed verification, and both gave the exact refusal for "What is the capital of France?".
- Gemini 3 attaches a `thought_signature` to each tool call and rejects the next request if it is not sent back. `llm.py` keeps it and the agent echoes it. Without this the second step of every question fails.
- `gemini-3.5-flash` returns an empty reply when it thinks by default, because thinking tokens count against `max_tokens`. The code turns thinking off for it. The `lite` models reject that setting (HTTP 400), so they keep their default.
- `gemini-2.5-flash`, the first default I picked, is closed to new API keys. Model names change, so if a call returns 404, list what your key can use: `curl -H "Authorization: Bearer $GEMINI_API_KEY" https://generativelanguage.googleapis.com/v1beta/openai/models`.

## What was NOT checked

**The full evals were not run on Gemini.** They need about 120 model calls and the free tier allows 20 per day per model. The attempt used up the day's quota and stopped with `QuotaExceeded`. So there are no Gemini pass rates in this repository; the 26/27 in `eval_results.md` is for Databricks only. Do not read the four live questions above as a measured comparison.

## What this means in practice

- One question in the app costs about 2 to 3 model calls, so roughly 7 questions a day on Gemini's free tier. A study guide or a quiz over all the notes needs one call per section and will not finish.
- A daily-quota error now stops at once with a readable message (and the reset time) instead of retrying. A per-minute limit is still retried, waiting 5, 10, 20 and 40 seconds.
- For real use, keep Databricks as the default and treat Gemini as an alternative for trying the app, or enable paid usage in your own Google account if you want more. That is your decision, not something this project does.
- The free tier may use your prompts to improve Google's models. Do not send graded or private coursework through it.
