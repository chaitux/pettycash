# 00 - Market research and differentiation (Phase R)

Research date: 2026-12-14. Every market, competitor or research claim links to its source.
Items marked (unverified) came from search snippets or secondary sources and were not checked
against the primary source.

**Decision:** the differentiator is **attenuating delegation tokens** (section R5, idea 1).
Constraint added after research: the project must run at $0 (local models via Ollama, no paid APIs).

---

## R1. Landscape

### Framework capability matrix

Y = native, partial = with caveats, N = not native, U = unverified.

| Framework | Supervisor / handoff | Checkpoint / resume | HITL interrupt | Long-term memory | Trace / eval | Guardrails | Cost budget | Sources |
|---|---|---|---|---|---|---|---|---|
| LangGraph | Y (tool-call pattern; supervisor lib unmaintained) | Y | Y | Y (store) | U | U | N (call counts only) | [persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [supervisor migration](https://docs.langchain.com/oss/python/migrate/langgraph-supervisor), [budget thread](https://forum.langchain.com/t/how-are-you-capping-spend-on-langchain-langgraph-agents-in-production/4917) |
| CrewAI | Y (hierarchical manager) | Y | Y | partial | Y trace / U eval | Y (task guardrails) | U | [checkpointing](https://docs.crewai.com/en/concepts/checkpointing), [tracing](https://docs.crewai.com/observability/tracing) |
| Microsoft Agent Framework (replaces AutoGen + Semantic Kernel) | Y | Y | Y | Y | Y (OTel) | partial | U | [1.0 release](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/), [handoff](https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/handoff) |
| AG2 (AutoGen fork) | Y | U | U | U | U | U | U | [repo](https://github.com/ag2ai/ag2) |
| OpenAI Agents SDK | Y | Y (RunState, Temporal) | Y (`needs_approval`) | partial (sessions) | Y trace / N eval | Y | N (max_turns) | [docs](https://openai.github.io/openai-agents-python/), [HITL](https://openai.github.io/openai-agents-python/human_in_the_loop/) |
| Claude Agent SDK | Y (subagents) | Y | Y (permissions) | partial | partial | partial (hooks) | Y (USD cap incl. subagents, checked post-response) | [subagent caps](https://code.claude.com/docs/en/agent-sdk/subagents#cap-subagent-depth-concurrency-and-spend), [budget headroom](https://code.claude.com/docs/en/agent-sdk/agent-loop#budget-headroom) |
| Google ADK | Y | Y (Python; Java partial) | Y (tool confirmation) | Y | Y (`adk eval`) | partial | U | [resume](https://adk.dev/runtime/resume/), [confirmation](https://adk.dev/tools-custom/confirmation/), [eval](https://adk.dev/evaluate/) |
| Pydantic AI | U | Y (Temporal, DBOS, Prefect) | Y (deferred tools) | U | U | U | Y (tokens/requests, not USD) | [durable](https://pydantic.dev/docs/ai/durable-execution/), [usage limits](https://pydantic.dev/docs/ai/api/pydantic-ai/usage/) |
| LlamaIndex workflows | Y | partial ("memory" key not serializable) | Y | Y | U | U | U | [HITL](https://developers.llamaindex.ai/python/llamaagents/workflows/human_in_the_loop/), [context API](https://developers.llamaindex.ai/python/workflows-api-reference/context/) |
| Strands (AWS) | Y (Graph, Swarm) | partial (not for Graph/Swarm) | Y | U | U | U | U | [interrupts](https://strandsagents.com/docs/user-guide/concepts/interrupts/), [sessions](https://strandsagents.com/docs/user-guide/concepts/agents/session-management/index.md) |

Protocols: MCP (agent-to-tool) and A2A (agent-to-agent, v1.0 March 2026) both sit under the
Agentic AI Foundation ([AAIF](https://aaif.io/blog/a2a-joins-aaif),
[LF](https://linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)).
Both define transport, not authority, budgets or approvals.

### Adjacent tools (GitHub stars checked 2026-12-14)

- Observability / eval: [Langfuse](https://github.com/langfuse/langfuse) 38.6K, [promptfoo](https://github.com/promptfoo/promptfoo) 28.4K, [Opik](https://github.com/comet-ml/opik) 23.6K, [deepeval](https://github.com/confident-ai/deepeval) 20.2K, [Phoenix](https://github.com/Arize-ai/phoenix) 12.7K, [OpenLLMetry](https://github.com/traceloop/openllmetry) 7.6K
- Memory: [mem0](https://github.com/mem0ai/mem0) 70.5K, [Graphiti](https://github.com/getzep/graphiti) 33.5K, [Letta](https://github.com/letta-ai/letta) 25.7K
- HITL / durability / gateway: [agent-inbox](https://github.com/langchain-ai/agent-inbox) 1.1K, [Temporal](https://github.com/temporalio/temporal) 25.1K, [DBOS](https://github.com/dbos-inc/dbos-transact-py) 1.7K, [LiteLLM](https://github.com/BerriAI/litellm) 65.0K, [E2B](https://github.com/e2b-dev/E2B) 15.2K

### Commodity features (must NOT be our differentiator)

- Tool calling and MCP client support
- Supervisor delegation (handoff or agent-as-tool)
- Checkpoint and resume of a session
- Pause-for-approval on a tool call, then resume
- Tracing hooks / OTel export
- Turn or iteration caps
- Pluggable memory / vector store
- Approval inbox UI ([agent-inbox](https://github.com/langchain-ai/agent-inbox))
- Typical portfolio ideas: RAG over documents, research agent, support bot, trip planner,
  finance analyst, coding agent ([Dataquest](https://www.dataquest.io/blog/ai-projects/),
  [DataCamp](https://www.datacamp.com/blog/top-ai-agent-projects),
  [Analytics Vidhya](https://www.analyticsvidhya.com/blog/2026/03/solved-ai-projects/))

---

## R2. Gap analysis (unsolved or poorly solved)

1. **Authority does not narrow down the agent tree.** Sub-agents inherit parent tools and
   credentials; attenuation exists only as an
   [IETF draft](https://datatracker.ietf.org/doc/html/draft-asor-wimse-agent-delegation-chain-00);
   orchestration chains "typically lack automatic scope enforcement"
   ([Okta](https://www.okta.com/en-in/blog/ai/agent-security-delegation-chain/)).
2. **Orchestrator hijack via content.** Malicious web content takes over multi-agent
   orchestrators in 58-90% of trials ([arXiv 2503.12188](https://arxiv.org/abs/2503.12188));
   no published defense survives adaptive attacks
   ([arXiv 2510.09023](https://arxiv.org/abs/2510.09023)); CaMeL needs hand-written policies
   ([arXiv 2503.18813](https://arxiv.org/abs/2503.18813)).
3. **Failure attribution.** Best method finds the decisive step 8.77-14.2% of the time
   ([arXiv 2505.00212](https://arxiv.org/abs/2505.00212)); most failures are system-design
   failures ([MAST](https://arxiv.org/abs/2503.13657)).
4. **Side effects repeated on retry.** Open issues
   [crewAI #5802](https://github.com/crewAIInc/crewAI/issues/5802),
   [LangGraph #7417](https://github.com/langchain-ai/langgraph/issues/7417).
5. **Spend is capped by call count, not money, and not per agent.**
   ([LangChain forum](https://forum.langchain.com/t/a-proposal-to-add-token-usage-budgets-to-langchain-agents-via-a-new-middleware-since-the-existing-limiters-only-cap-call-count-not-tokens/4147),
   [crewAI #6414](https://github.com/crewAIInc/crewAI/issues/6414)).
6. **Escalation is a pause, not a policy.** No routing, timeout, fallback approver or fatigue
   control ([AWS lens](https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentsec04-bp02.html),
   [WorkOS](https://workos.com/blog/approval-fatigue-agent-governance)); agents misjudge when to
   ask ([HiL-Bench](https://arxiv.org/abs/2604.09408)).
7. **Memory poisoning and staleness.** Query-only injection into memory
   ([MINJA](https://arxiv.org/abs/2503.03704)), persistent fake experiences
   ([MemoryGraft](https://arxiv.org/abs/2512.16962)), obsolete facts reused
   ([Memora](https://arxiv.org/abs/2604.20006)).
8. **Multi-agent resume breaks across handoffs.** (LlamaIndex, Strands, ADK Java caveats; see
   matrix sources.)
9. **No cross-framework trace standard.** OTel GenAI agent spans are still in development
   ([OTel](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/)).

---

## R3. Candidate ideas and kill filter

| # | Idea | Verdict | Evidence |
|---|---|---|---|
| 1 | Attenuating delegation tokens per hop | **Survive** | Search found IETF drafts and vendor posts, no open-source agent implementation |
| 2 | Counterfactual failure attribution in the runtime | **Survive** | Research only ([FAMAS](https://arxiv.org/html/2509.13782v1), [CHIEF](https://arxiv.org/html/2602.23701v1), [BLADE](https://arxiv.org/pdf/2610.18780)); no runtime tool found |
| 3 | Escalation thresholds priced in money, per-agent calibration | **Survive** | Theory in [arXiv 2604.08588](https://arxiv.org/pdf/2604.08588), [arXiv 2608.24087](https://arxiv.org/pdf/2608.24087); no library found |
| 4 | Runtime MAST failure-mode detector + intervention | **Survive** | [MAST](https://arxiv.org/abs/2503.13657) gives the taxonomy and annotator only |
| 5 | Policy synthesis for CaMeL-style defenses | **Survive** | [CaMeL](https://arxiv.org/abs/2503.18813) lists hand-written policies as its limitation |
| 6 | Offline record/replay with zero LLM calls | Kill | [agentrr](https://pypi.org/project/agentrr/), [llmreplay](https://pypi.org/project/llmreplay/), [llm-run-recorder](https://pypi.org/project/llm-run-recorder/), [agrepl](https://github.com/Taiwrash/agrepl) |
| 7 | Memory provenance, quarantine, rollback | Kill | [Agent Memory Guard](https://pypi.org/project/agent-memory-guard/), [Memward](https://pypi.org/project/memward/), [agent-forensics](https://github.com/lavkumarv/agent-forensics) |
| 8 | Supervisor reallocating token budgets between workers | Kill | [token-budget-contracts](https://pypi.org/project/token-budget-contracts/) |
| 9 | Exactly-once tool calls | Kill | [OnceOnly](https://pypi.org/project/onceonly-sdk), [Locus](https://locusagents.oracle.com/concepts/idempotency/), [paper](https://huggingface.co/papers/2608.02645.md) |
| 10 | Approval inbox UI | Kill (UI only) | [agent-inbox](https://github.com/langchain-ai/agent-inbox) |
| 11 | Pre-tool-call governance hooks | Kill (crowded) | [crewAI #4877](https://github.com/crewAIInc/crewAI/issues/4877), [autogen #7353](https://github.com/microsoft/autogen/issues/7353), [langgraph #8102](https://github.com/langchain-ai/langgraph/issues/8102) |
| 12 | Temporal-validity memory | Kill | [Graphiti](https://github.com/getzep/graphiti) |
| 13 | Adaptive prompt-injection attack harness | Kill (eval tool, exists) | [promptfoo](https://github.com/promptfoo/promptfoo), [AgentDojo](https://github.com/ethz-spylab/agentdojo) |
| 14 | Trajectory-judge reliability audit | Kill (a study, not a system feature) | [AgentRewardBench](https://arxiv.org/abs/2504.08942) |
| 15 | Model-upgrade drift gate per task type | Kill | [promptfoo](https://github.com/promptfoo/promptfoo), [deepeval](https://github.com/confident-ai/deepeval), [MLflow regression](https://mlflow.org/docs/latest/genai/eval-monitor/regression-testing) |
| 16 | Cross-framework trace standard | Kill | [OpenLLMetry](https://github.com/traceloop/openllmetry), [OTel GenAI](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/) |

Prior-art searches run (2026-12-14): "LLM agent exactly-once tool call idempotency outcome
unknown", "record and replay LLM agent run offline zero LLM calls", "agent memory provenance
rollback quarantine poisoning defense", "multi-agent hierarchical token budget allocation
supervisor reallocates", "automated failure attribution multi-agent counterfactual replay open
source", "agent delegation capability attenuation macaroons biscuit LLM agents open source",
"calibrated escalation when should LLM agent ask human cost-sensitive deferral".

**Why doesn't idea 1 exist yet?** Agent frameworks grew from single-process prompt chains where
every agent runs with the developer's credentials; identity work (IETF WIMSE, Okta) is still at
draft and vendor-blog stage and targets identity providers, not orchestration runtimes.

---

## R4. Scoring and red-team

Scores 1-5. Depth = technical depth / interview signal. All scores are judgement calls on the
evidence above, not measurements.

| Idea | Novelty | Pain | Depth | Feasible (6-8 wk, $0) | Demo | Measurable |
|---|---|---|---|---|---|---|
| 1 Attenuating tokens | 4 | 4 | 5 | 4 | 4 | 5 |
| 2 Failure attribution | 4 | 5 | 5 | 2 | 5 | 4 |
| 3 Priced escalation | 3 | 4 | 4 | 4 | 3 | 4 |
| 4 MAST runtime detector | 3 | 4 | 4 | 3 | 4 | 3 |
| 5 CaMeL policy synthesis | 4 | 3 | 5 | 2 | 2 | 4 |

Skeptical staff-engineer objections:

- **1:** "OAuth scopes with extra steps." Answer: scopes are minted once by an authorization
  server; here each hop derives a strictly weaker token offline, and argument-level caveats
  (amount <= X, recipient in allowlist) bind what a hijacked worker can do. Must show a case
  plain scopes miss.
- **2:** "Who supplies the corrected step output?" An LLM, which is costly and noisy; hundreds of
  replays per failure on a laptop model is slow. Could land no better than baselines.
- **3:** "Small model confidence is not calibrated." Thresholds built on bad probabilities are
  arbitrary; papers already cover the theory.
- **4:** "Detecting a failure mode is not fixing it." Intervention quality is unproven and
  LLM-judged detectors are noisy.
- **5:** "Research project, not a system." Policy inference quality hard to validate in 8 weeks.

---

## R5. Recommendation and decision

**Chosen: idea 1, attenuating delegation tokens.**

- **Pitch:** the supervisor mints a signed, offline-verifiable token for each delegated task.
  Each hop can only narrow it: fewer tools, argument caveats, spend cap, expiry, max depth. Every
  tool call is checked against the token before execution, so a prompt-injected worker cannot
  exceed what it was delegated. Violations become HITL escalations, not silent failures.
- **Gap filled:** R2 items 1 and 2.
- **Architecture impact:** a token service and verifier are core components; graph state carries
  the token chain; the tool registry refuses calls without a valid token; the audit log records
  the chain for every action.
- **Measurement:** attack success rate and benign task completion, with and without tokens, on
  AgentDojo-style injection suites run against local models.
- **Biggest risk:** being seen as "just scopes"; mitigated by an eval case where static scopes
  allow the attack and per-hop caveats block it.

Runner-up ideas 2 and 3 are not built; idea 3 may inform the HITL design in Phase 1.
