# After the lost reply

**A worker saved its result. The reply never arrived. Should the lead send the job again?**

I ran into this problem building a fork of T3 Code and a Python sidecar for Symphony. I wanted a team of coding agents to be able to work across repositories, survive restarts and hand a change back to a person who could see exactly what had been reviewed.

My background is in automated trading. When an exchange times out, an order may already have filled. Sending it again can double the position. The same uncertainty turns up in agent infrastructure. A missing acknowledgement tells you what the caller heard. It tells you very little about what the worker did.

This repository isolates that problem in a small, runnable experiment. **Both retry strategies below produce one request to resume the lead. Only one avoids duplicate work.**

| After the same interrupted reply | Worker jobs recorded | Lead wakes accepted | Decision |
| --- | ---: | ---: | --- |
| Retry with a new dispatch ID | 2 | 1 | Duplicate work detected |
| Recover the original dispatch ID | 1 | 1 | Wait for human approval |
| Recover the ID and supply matching approval | 1 | 1 | Eligible in simulation |

A dashboard counting only successful handoffs would miss the most important difference.

[Read the experiment](demo.py) · [Inspect the tests](test_demo.py) · [View all nine recorded traces](traces.json)

## Run it in a minute

Python 3.10+ with SQLite. Standard library only. The experiment runs offline and needs no credentials, model, cloud account or T3 installation.

~~~sh
git clone https://github.com/Omni-Universe/t3-sidecar-recovery-demo.git
cd t3-sidecar-recovery-demo
python demo.py unsafe-baseline
python demo.py lost-reply
python demo.py approved
python -m unittest -v
~~~

Use `python3` if needed. For the visual walkthrough, download the repository, extract it and open [Demo.html](Demo.html) locally. Switch between **Unsafe retry**, **Lost reply** and **Wrong approval**. The HTML contains recorded results. Run `python report.py` to regenerate the page and [traces.json](traces.json) from fresh executions.

## What I built in the original system

**T3 Code is the operator interface.** In my fork, a person can see the current task, its owner, the candidate under review and what is blocking progress. Following a task after a restart should take the operator back to the original work.

**The Python sidecar coordinates the handoffs.** It records the intent to dispatch a worker or resume a lead before sending the request. Recovery uses the original environment, session, run and candidate. Review evidence is tied to the revision that was checked. A new revision needs fresh evidence before promotion.

One bug changed how I test this. The worker had finished, and the sidecar had delivered the result. The parent task still stayed paused because the application had lost the reason it was waiting. The delivery test passed. The task failed. I added a restart test that followed the work all the way to the parent resuming and finishing.

The public demo reconstructs the dispatch and approval boundaries with synthetic data. The original application also has a UI, agent processes and a scheduler. Those systems and their private data are outside this repository.

## Follow one failure

~~~mermaid
sequenceDiagram
    participant L as Lead
    participant S as Sidecar
    participant W as Worker
    participant G as Review gate
    L->>S: Record intent and candidate digest
    S->>W: Dispatch with stable ID
    W->>W: Commit proposed change
    W--xS: Exit before acknowledgement
    S->>S: Read original ID from durable storage
    S->>W: Retry with the same ID
    W-->>S: Return existing proposal
    S->>L: Admit one wake for the current task
    L->>G: Check candidate, reviewer and test result
    G-->>L: Hold until matching human approval
~~~

The sample task proposes changing a fictional service from two replicas to three. Nothing is provisioned or deployed.

1. **Persist intent.** The lead records a dispatch ID and the SHA-256 digest of the expected proposal. The sender closes its database connection.
2. **Interrupt the reply.** A Python child process writes the worker record to SQLite and exits with code 73 before acknowledging the request. The parent reopens the journal.
3. **Reconcile at the receiver.** The worker table has a unique dispatch ID. The same ID and payload return the existing record. Reusing the ID for conflicting content raises an error. The unsafe control changes the ID on retry.
4. **Resume once.** A conditional insert checks the current task, candidate and cancellation state. Two callbacks arrive. A unique key admits one wake record.
5. **Make a separate release decision.** The gate checks the proposal, the reviewer role, a regression result and approval for this digest. Completion cannot authorise a release.

## How I test it

[The test suite](test_demo.py) checks nine scenarios and additional race conditions. The concurrency tests use separate SQLite connections on eight threads.

| Failure injected | Invariant checked |
| --- | --- |
| 32 parallel dispatch retries against an existing job | One worker record remains |
| 32 concurrent completion attempts | One wake is admitted |
| Stale or cancelled callback | No wake is admitted |
| Cancellation after completion | A previous wake cannot authorise progress |
| Wrong task, conflicting payload or malformed proposal | No valid release decision |
| Worker reviews its own work | Independent review is required |
| Approval belongs to an earlier build | The candidate stays on hold |
| Regression fails despite approval | The candidate stays on hold |

To see the distinction between a valid handoff and a valid release, compare `python demo.py approved` with `python demo.py wrong-build`. Both resume the lead once.

## Where the guarantees stop

The subprocess exit and database writes are real. The lead, worker, reviewer and approver are deterministic fixtures. A wake counts a durable request, not an actual model turn. The experiment exercises one task per fresh database. It does not measure model quality, production throughput or distributed exactly-once execution.

The shared database makes the race easy to reproduce. Across independent services, the receiver must recognise the original operation or expose a way to reconcile it. If neither is available, the safe outcome is to stop and ask an operator. For a production deployment I would also require authenticated reviewer identities, scoped permissions, expiring approvals and an atomic link between the decision and the external action. The event trace here is explanatory, not a tamper-proof audit log.

## Provenance

This is an AI-assisted, independently written demonstration of engineering work on a T3 Code fork and an orchestration sidecar. It uses invented task identifiers and synthetic fixtures. It includes no upstream source, customer records, production traces or connection details.
