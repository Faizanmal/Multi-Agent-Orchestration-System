# Buyer interviews and funnel study (Phase 26)

## Study protocol

Interview 5–8 participants per segment before treating a price hypothesis as validated. Ask about a recent concrete workflow and current cost/time. Do not lead with the proposed feature or price. With permission, show the synthetic invoice demo and ask the participant to explain what was proposed, what ran, and what evidence they trust. No participant quote or outcome may be published without explicit written permission and context review.

Capture only consented notes, segment, role, current process, alternatives, frequency, cost range supplied by participant, comprehension errors, and willingness-to-pay range. Do not record sensitive customer workflow data. Keep research notes access-limited and delete according to the study retention policy.

## Script A — Automation agency owner

1. Tell me about the last client workflow you had to debug or change. What failed and who noticed?
2. What evidence did you use to decide whether it was safe to retry or deploy a change?
3. How do approvals work when a workflow can update a client’s CRM or finance system?
4. How many client environments, workflows, runs, seats, and review steps do you operate in a typical month?
5. What do you pay today for orchestration, retries, and engineering/support time? What is the most painful cost?
6. After viewing the synthetic demo, explain which actions were proposals and which actions actually executed.
7. Which evidence would you need before putting a real customer integration behind this workflow?
8. What would make you reject this product even if the demo worked?
9. For a product that solves the described problem, at what monthly price would it be suspiciously cheap, a bargain, expensive but possible, and too expensive? Why?

## Script B — Workflow/automation engineer

1. Walk through your last model or automation regression. How did you reproduce it?
2. How do you compare a candidate workflow against a known-good baseline today?
3. What does “safe replay” need to guarantee for you to trust a result?
4. Which schema, effect, latency and cost regressions must block publish?
5. In the demo, where would you look to find the source for an extracted value or proposed change?
6. What would you test first in a real sandbox integration? Which action types must never run without a person?
7. How many runs, tool calls, tokens, replays, and artifacts are typical monthly usage?
8. Which operational failure costs your team the most time? How do you recover now?
9. What monthly spend would you seek approval for, and who controls that budget?

## Script C — Security, operations, or finance approver

1. What data classification and external-system effects are in scope for automation review?
2. Which role, approval expiry, audit, evidence and deletion controls do you require?
3. How do you distinguish a proposed effect from a completed write in existing tools?
4. What retention, backup, restore, incident and subprocessor answers do you require before a pilot?
5. Which security claims or proof artifacts would you need? Do not imply certifications we do not hold.
6. What is the review path and time needed to authorize a non-production pilot?
7. How are seat count, usage quotas, budget and renewal approved?
8. After the demo and privacy/security explanation, what remains unclear or unacceptable?

## Outcome metrics

- Median and p90 time from demo start to persisted first run completion.
- Fraction of testers that correctly explain proposed versus executed actions without coaching.
- Fraction reaching comparison evidence and completing the interview task.
- Recovery time and successful recovery after controlled provider failure.
- Price comprehension, objection category, and participant-stated price range (reported in aggregate only).
- Funnel transitions: demo open → first run → completed run → comparison viewed → actual invite accepted → server-confirmed trial/subscription. Current consented analytics only records demo/session steps and CTA clicks; backend confirmation for invite acceptance and paid conversion is not wired. Do not label click counts as conversion.
