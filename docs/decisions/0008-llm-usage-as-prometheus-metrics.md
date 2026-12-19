# ADR 0008: Meter LLM tokens as Prometheus counters in the agents, cost as a recording rule

- **Status:** accepted (2026-12-19, M5 step 15, design check 15.0)
- **Date:** 2026-12-19
- **Changes:** ARCHITECTURE §1 (principle 4), §7 (the planned `agent.llm_usage` event is dropped), §9.5

## Context
M5 asks for the tokens and the cost of the agents' LLM calls ("the cost of the deal in LLM tokens", demo step 6).
The plan (ARCHITECTURE §7) was an `agent.llm_usage` pub/sub event per call, read by "a metrics exporter".
What the stack offers, checked in 15.0:
- The sidecar's Conversation API (alpha2) answer carries the provider's usage: `promptTokens`, `completionTokens`,
  and for our reasoning model (`openai/gpt-oss-20b`) `reasoningTokens` (25 of 36 output tokens in the test call).
- **Dapr exports no token metric**: only `dapr_component_conversation_count` and latencies.
- dapr-agents 1.1.1 copies the usage into the response envelope (`DaprChatClient.translate_response`), which every
  call goes through, streamed or not.

## Decision
- The agents count tokens in-process: `MeteredChatClient` (a `DaprChatClient` subclass in `libs/common` talker)
  adds each answer's usage to a Prometheus counter `agentbazaar_llm_tokens_total{kind}`
  (`kind` = prompt | completion | reasoning), exported at 0 from the pod's start so `increase()` sees the first
  call (no `model` label: the model is known only after the first answer; the price in the values is per model anyway).
  Buyer and seller agents serve it on `/metrics`.
- Prometheus scrapes pods annotated `agentbazaar.io/metrics: "true"` (chart value `metrics: true`) and adds the
  `app` / `pod` labels, so no agent name is needed in the code.
- **Cost is not computed in the code**: a recording rule turns tokens into `agentbazaar_llm_cost_usd_total` with the
  list price in the Helm values (`dapr.llm.priceUsdPerMillion`). A price or model change is a chart change: no image.
- No `agent.llm_usage` event.

## Alternatives considered
- **`agent.llm_usage` event + an exporter service:** one more consumer and a Redis stream for numbers that only a
  dashboard reads; a lost or replayed event would skew the totals. Prometheus counters are made for this.
- **Read usage from the Dapr metrics:** not available in Dapr 1.19.
- **Compute the cost in the app:** the price would be baked into the image; Groq has already changed this model's
  price once (launch 0.10 / 0.50 USD, now 0.075 / 0.30 per million tokens).
- **Count tokens with a tokenizer on our side:** approximate, extra dependency, and blind to reasoning tokens.

## Consequences
- `+` Tokens and cost per agent and per pod, on the existing dashboard, with no new service.
- `+` The hidden reasoning tokens become visible: they are paid output the user never sees.
- `−` Counters live in the pod: a pod restart resets them (Prometheus' `increase()` handles resets) and a call in
  flight when a pod is killed is not counted.
- `−` New images for buyer-agent and seller-agent (one small dependency, `prometheus-client`).
- The cost is "at list price": we run on Groq's free tier, the real bill is 0.
