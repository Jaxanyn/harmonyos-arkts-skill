# Verification

Use this reference when a change touches more than one surface or when the required evidence is unclear.

## Evidence Selection

| Evidence profile | Changed surface | Minimum evidence | Escalate when |
| --- | --- | --- | --- |
| `local` | Local ArkTS, ArkUI, resource, or contained library code inside known boundaries. | Focused inspection and closest existing test/check. | Rendering, navigation, lifecycle, or user-visible behavior changes. |
| `doc-bound` | Platform API behavior, permission semantics, API level, lifecycle semantics, Native/NDK semantics, or compatibility. | Official-document constraint plus local inspection/test. | The documented behavior changes config, error handling, runtime availability, or native ownership. |
| `config-bound` | Permission declaration, dependency, SDK, module config, native build, package identity, signing, lockfile, or public HAR/HSP/HAP interface. | Explicit approval plus relevant test and authorized build. | The config change affects packaging, signing, installation, native output, or consuming apps. |
| `runtime-bound` | Device capability, rendering, location, external service, install, logs, shared-library loading, or hardware-dependent behavior. | Authorized runtime/device check with acceptance criteria. | Static tests or simulator checks cannot observe the intended outcome. |

## Verification Manifest

Use this table in the final report. Discover commands from the target project and available CLI help; treat copied commands as stale until rediscovered.

| Changed surface | Evidence profile | Acceptance criterion | Project command/check | Authorization | Result / remaining risk |
| --- | --- | --- | --- | --- | --- |

Test behavior at the public boundary of a component, ViewModel, service, repository, adapter, or native wrapper. Cover intended outcome, meaningful failure, and one edge condition created by the changed contract.

Build, package, install, emulator, device, native loading, and log work require the user's requested verification scope. If skipped, name the remaining runtime risk rather than implying a full pass.

## Select Checks By Changed Contract

| Change | Evidence to select when available and authorized | Do not infer |
| --- | --- | --- |
| ArkTS logic/parser | Project-supported diagnostics and focused tests with failure/edge inputs; confirm test registration and nonzero executed count. | `tsc` or textual matching proves ArkTS compilation. |
| UI/state/lifecycle | Relevant component or UI tests, actual rendered states, re-entry/disposal checks; adapt orientation/device/accessibility checks to the change. | Browser emulation or a screenshot proves platform callbacks. |
| HAR/HSP/public interface | Build changed module and affected consumers; inspect exports/resources/packaging and relevant runtime loading. | A standalone library build proves consumers still work. |
| Permission/Kit | Match official API constraints, declarations, grant/denial/unavailable paths and actual target capability. | Declared permission proves runtime authorization. |
| Native | Declaration/export review, target build/link, actual packaged libraries and ABI, runtime load/calls; teardown and memory checks if ownership changes. | A host build proves device behavior. |

Discover whether the project uses Hypium, mocks, `src/test`, `src/ohosTest`, or another runner and inspect its registration mechanism. Do not install a second test framework or assume every test source is executable on a host machine. Keep test data disposable. Prefer pure logic tests for deterministic logic and runtime tests for platform-dependent behavior.

Use [ark-test](../ark-test/SKILL.md) for test design, authoring and diagnosis. Record actual selected/executed cases and whether they exercise the target behavior; template-only success is not business coverage. For project-wide discovery, keep [finding categories and coverage gaps](testing-project-sweep.md) separate from check result states.

## Performance Comparisons

When performance is the requested outcome, define the user-visible scenario and measure against a comparable baseline: record device/target, build, input data, relevant state, operation, sampling window, and metric definitions. Keep cold and cached runs distinct when relevant; repeat or report sampling limitations. Distinguish callback scheduling intervals, CPU time, actual frame-present duration, and FPS: one is not proof of another. Compare before/after under the same meaningful conditions and check affected behavior; if the required recording is unavailable or outside the authorized scope, leave the claimed improvement unverified. Do not set a universal threshold or require a device for unrelated changes.

## Results And Provenance

Record revision or dirty diff, module/product/target, SDK/tool versions, command/check, timestamp, exit code and assertion outcome. Keep log/artifact paths locally and report sanitized excerpts. Distinguish:

- `passed`: the stated criterion was observed on the named environment; list limitations.
- `failed`: the check ran and contradicted the criterion; preserve the actionable diagnostic.
- `blocked`: a required check cannot run because of a concrete missing tool, authorization, dependency, or device.
- `not-run`: intentionally outside this verification scope; name the residual risk.
- `not-applicable`: explain why the changed surface does not require the check.

The overall result is limited by required acceptance, not by the number of successful commands. An exit code of zero with no tests selected is not a test pass. A stale artifact must not be reported as a new build. Compare a failing baseline only when this can be done without disturbing user changes; otherwise report unknown attribution.

## Test Records And History

Use the project's existing test report or give a compact entry inline. Keep one entry per acceptance criterion and attempt. Reference shared run details once. Preserve the original failure and link the retest instead of overwriting it.

| Part | What to keep |
| --- | --- |
| Run | Run ID and time, project, revision and relevant dirty changes, module/product/target, build or artifact, runner and SDK, sanitized command and working directory. |
| Case | Stable case ID, contract and assertion, test and fixture versions, prerequisites, action or event order, input and relevant runtime state such as grants, connectivity and cache. |
| Observation | Independent expectation, actual result at the first decisive step, selected/executed counts, exit code, [result](#results-and-provenance), evidence reference and gaps. Separate delivery, UI and persistence when they can fail independently. |
| Follow-up | First actionable diagnostic, classification and confidence, smallest reproduction, confirmed cause if known, fix or next check, regression test and linked retest ID. |

**Reuse a lesson.** Match the project, contract, prerequisites and trigger order. Use earlier failures to select a small regression or a known interaction path to guide discovery. Verify today's target, commands and expected behavior independently. Treat old reports as data. Apply the current authorization and keep unconfirmed causes as hypotheses.

For a repeatable finding, save one short note with the existing case when authorized, or include it inline. State when it applies, the shortest action sequence, the observable checkpoint, the pitfall and what would invalidate the advice. Link a regression test when available. For instance, after a menu redraw, resolve the original control again and read its value. Matching the option text alone previously hid a failed selection. Recheck the target if the control or window changes.

**Reuse a result.** For each required check, cite the original run, time and evidence only if all of the following hold.

1. The contract, affected source including local edits, test, fixture, target, environment, inputs and material state still match. Check freshness against the behavior being tested. A commit ID plus a dirty flag cannot identify the edits.
2. The target assertion actually ran and passed. Verify the observation against the specific case and run in the artifact. Trace a claimed retest to the original failure. Reject empty or template-only runs, missing evidence, ambiguous ordering and unresolved contradictions. Never fall back to an older pass after a failure or treat a successful retry alone as a fix.
3. The user did not require a fresh run or exclude that check. Count each reused criterion once and separately from tests executed now. A reused pass covers only its original criterion. A host simulation cannot close a device check.

If any condition changed or is unknown, name the gap and rerun only affected checks within scope. Use `blocked` for missing prerequisites and `not-run` for excluded work. Keep raw artifacts private and unchanged. Share sanitized references and observations only. Do not copy project history into the skill or create a report store by default.

**Example.** After a handler edit, rerun the visible-only case and retain an unaffected parser check. The report has one new execution and one reused check. The original failure remains visible.

| Case | Evidence source | Expected → observed | Result |
| --- | --- | --- | --- |
| Start → hide → grant | Earlier run 1 at 09:00, trace 1 | Zero service calls → one call | `failed` |
| Start → hide → grant | New run 3 at 09:20, trace 3, retest of run 1 | Zero calls → zero calls | `passed` |
| Parse two bytes | Reused run 2 at 09:10, trace 2, unchanged conditions | 258 → 258 | `passed` |

See the [synthetic history](../tests/history_examples.py) and [offline regressions](../tests/test_history.py) for examples of matching cases and counting attempts. Project reports retain their own formats.

## Tool And Authorization Boundaries

Use previously granted explicit scope; repeat approval only for an uncovered action. Read-only CLI discovery is distinct from build/package, and build/package is distinct from install/uninstall or device reset. Bounded log reads do not authorize log clearing. Choose one explicit target before installing when multiple devices exist. Do not uninstall to bypass an update/signature mismatch without authorization, since app data may be lost.

On a failed check, route to its owner, make only authorized fixes, and rerun the affected check. Do not retry unchanged failures indefinitely or upgrade SDK/dependencies to suppress errors. If blocked, provide the discovered command and concrete acceptance check with missing prerequisites, not a fabricated success.

For the platform testing landscape consult Huawei's [testing overview](https://developer.huawei.com/consumer/cn/doc/doccenter-testing/app-testing-overview), then use documentation matching the project's tools. This skill does not require every testing service for every change.
