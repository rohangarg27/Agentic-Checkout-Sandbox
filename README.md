# Agentic-Checkout-Sandbox
# Agentic Checkout Sandbox

A multi-agent shopping system where **AI agents can search, build a cart and pay, but cannot overspend**.
The LLM only turns a request into a structured intent. Whether money moves is decided by a deterministic,
fully tested policy layer. Payments go through the
[Idempotent Payout & Transfer Service](https://github.com/rohangarg27/Idempotent-Payout-Transfer-Service-) as a tool.

![CI](https://github.com/rohangarg27/Agentic-Checkout-Sandbox/actions/workflows/ci.yml/badge.svg)

## Features
- **3 agents**: search, cart and payment, coordinated by an orchestrator
- **3 policy controls** enforced in plain code: spend limit, merchant allow-list, human approval
- **Pluggable planner**: offline rule-based planner, or an LLM planner via LiteLLM (Gemini by default)
- **Payment as a tool**: the payment agent calls the payout API with an idempotency key, so retries never double-pay
- **Audit log**: every agent decision is recorded to an append-only `audit.jsonl`
- **Safety is tested**: blocked and rejected purchases are asserted to never reach the payment API

## Architecture

```mermaid
flowchart LR
    U[User request<br/>'buy a keyboard under $90'] --> PL[Planner<br/>rule-based or LLM]
    PL -->|Intent: query, max price| SA[Search agent]
    SA -->|matching products| CA[Cart agent]
    CA -->|cart| PA[Payment agent]

    subgraph Guardrails
        PA --> POL{Policy engine}
        POL -->|DENY| BLOCK[Blocked<br/>no payment call]
        POL -->|NEEDS_APPROVAL| HUM{Human approval}
        HUM -->|rejected| REJ[Rejected<br/>no payment call]
        HUM -->|approved| PAY
        POL -->|ALLOW| PAY[Payout client]
    end

    PAY -->|POST /payouts<br/>Idempotency-Key| PS[(Payout service)]

    PL -.-> AUD[(Audit log)]
    SA -.-> AUD
    CA -.-> AUD
    POL -.-> AUD
    HUM -.-> AUD
    PAY -.-> AUD
```

| Component | Role |
|---|---|
| **Planner** | Converts natural language to an `Intent` (query, max price). Output is validated; it cannot authorise payments |
| **Search agent** | Looks up matching products in the mock catalog, sorted by price |
| **Cart agent** | Builds the cart from the cheapest match |
| **Payment agent** | Runs the policy check, requests approval if needed, then calls the payout API |
| **Policy engine** | Deterministic allow / deny / needs-approval decision |
| **Payout client** | HTTP tool for the payout service; sends an `Idempotency-Key` |
| **Audit log** | Records planner, search, cart, policy and payment events |

### Payment decision flow

```mermaid
flowchart TD
    S([Cart ready]) --> E{Cart empty?}
    E -->|yes| N[NO_ITEMS]
    E -->|no| M{Merchant on<br/>allow-list?}
    M -->|no| D1[BLOCKED: merchant not allowed]
    M -->|yes| L{Amount above<br/>spend limit?}
    L -->|yes| D2[BLOCKED: over limit]
    L -->|no| T{Amount above<br/>approval threshold?}
    T -->|no| P[Call payout API -> PAID]
    T -->|yes| H{Human approves?}
    H -->|yes| P
    H -->|no| R[REJECTED_BY_HUMAN]
```

### End-to-end sequence

```mermaid
sequenceDiagram
    participant U as User
    participant O as Orchestrator
    participant PL as Planner
    participant S as Search agent
    participant C as Cart agent
    participant P as Payment agent
    participant PO as Policy engine
    participant API as Payout service

    U->>O: "buy a monitor"
    O->>PL: plan(request)
    PL-->>O: Intent(query="monitor")
    O->>S: run(intent)
    S-->>O: [27-inch monitor, techmart, $249]
    O->>C: run(results)
    C-->>O: cart ($249)
    O->>P: run(cart)
    P->>PO: evaluate(techmart, 24900)
    PO-->>P: NEEDS_APPROVAL
    P->>U: approve $249.00 to techmart?
    U-->>P: yes
    P->>API: POST /payouts (Idempotency-Key)
    API-->>P: payout SETTLED
    P-->>O: PAID
```

## Policy controls

| # | Control | Default | Outcome |
|---|---|---|---|
| 1 | **Spend limit** | $500 per transaction | `DENY` above the limit |
| 2 | **Merchant allow-list** | `keyhaus`, `techmart`, `audiopro` | `DENY` for any other merchant |
| 3 | **Human approval** | above $100 | `NEEDS_APPROVAL`; denied unless an approver says yes |

All three are configurable through the `Policy` dataclass. Amounts are integers in minor units (cents).

## Quick start

```bash
pip install -r requirements.txt

# start the payout service first (from its repo): docker compose up
python -m agentic_checkout.cli "buy a mouse"               # small purchase: paid
python -m agentic_checkout.cli "buy a monitor"             # above $100: asks for approval
python -m agentic_checkout.cli "buy budget headphones"     # cheapest match is an unlisted merchant: blocked

# use the LLM planner instead of the rule-based one
GEMINI_API_KEY=... python -m agentic_checkout.cli --llm "get me a keyboard under $90"
```

Use `--payout-url` to point at a payout service that is not on `localhost:8000`, and `--audit-log` to change where
the audit log is written. Set `LLM_MODEL` to use a different LiteLLM model.

A payout that cannot be confirmed as `SETTLED` (service down, or rolled back) is reported as `PAYMENT_FAILED`.

## Testing

```bash
pytest --cov=agentic_checkout
```

The suite covers each policy control, planner budget parsing, and end-to-end flows:
paid, blocked (over limit and unlisted merchant), rejected by human, approved by human, empty results,
and audit completeness. Tests use an `httpx.MockTransport`, so the payout service is not required to run them.

### Results

| Scenario | Outcome |
|---|---|
| Overspend attempt blocked | `BLOCKED`, no payout request sent |
| Non-allow-listed merchant blocked | `BLOCKED`, no payout request sent |
| Approval gate triggered / denied | `PAID` if approved; `REJECTED_BY_HUMAN` with no payout request if denied |
| Tests / coverage | 80 tests, 99% coverage |

## Project structure

```
agentic_checkout/
  models.py          shared data types
  planner.py         RuleBasedPlanner and LLMPlanner (LiteLLM)
  agents.py          SearchAgent, CartAgent, PaymentAgent
  policy.py          deterministic policy engine
  payment_client.py  HTTP tool for the payout service
  catalog.py         mock merchant catalog
  audit.py           append-only audit log
  orchestrator.py    wires planner -> agents
  cli.py             command-line entry point
tests/               pytest suite
.github/workflows/   CI
```

## Design notes
- **The LLM is not the safety layer.** Models can be talked into things, so the planner only produces an intent and plain code decides whether to pay.
- **Blocked purchases never reach the payment API.** The tests assert the payout client is not called.
- **Idempotent checkout.** The payment agent derives the idempotency key from the item and amount, so a retried checkout cannot pay twice. The trade-off: deliberately buying the same item again at the same price also returns the original payout.
- **Cheapest-match cart.** The cart agent picks the lowest-priced match, which is why "budget headphones" resolves to an unlisted merchant and is blocked.
