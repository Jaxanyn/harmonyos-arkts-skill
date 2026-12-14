# HarmonyOS Testing

Load for environment selection and platform-dependent tests. This is discovery guidance, not a fixed SDK or testing API catalog. Reuse [official-document evidence](official-document-evidence.md) for the selected framework and version.

## Discover Before Choosing

Inspect the target module's active SDK/product configuration, package dependencies, test sources, registration entrypoints, runner configuration and supported CLI help. Identify whether the project uses Hypium, Hamock, UI testing, host scripts, native tests, or another existing facility. A directory named `src/test` does not establish host executability; `src/ohosTest` alone does not prove registration or device availability.

Trace the selected runner to the actual production code and test entry. Distinguish test modules from production modules, sample assertions from business coverage, and installed tooling from a working test environment. Do not print signing values or device identifiers.

| Available environment | Action | Limit |
| --- | --- | --- |
| Existing compatible runner | Reuse source layout, registration and project command; confirm target cases execute. | A passing unrelated suite does not cover the changed contract. |
| Host scripts loading production logic | Inspect substitutions and transformations; test the real supported logic boundary. | Host success is not ArkTS compilation, decorator behavior or platform runtime evidence. |
| Platform/device tests | Discover target and runtime prerequisites; run within authorized scope. | Emulator results do not establish physical sensor or device-specific support. |
| No runnable test facility | Produce the smallest concrete setup proposal and useful cases; continue independent analysis. | Do not silently install a framework, upgrade SDKs, or create a universal ArkTS transpiler. |

## Select By Behavior

- **Pure logic:** parsers, conversion and validation use independent fixtures at an existing boundary. Do not replace the production function with a copied implementation for host execution.
- **Flows:** keep the real ViewModel/service under test and substitute I/O and time where supported. Use [controlled completion orders](testing-design.md#async-and-lifecycle) across permission, service and page lifecycle boundaries. Check cancellation separately when the contract requires it.
- **Kits:** distinguish declarations, runtime grants, denied/revoked permissions, unsupported capability and service failures. Mocked denial tests verify application handling, not the system permission dialog or actual device availability.
- **ArkUI:** use the [interaction checks](#arkui-interaction-checks) below for actions, navigation and relevant state across hiding, disposal and re-entry.
- **Native:** exercise parameter/error contracts and async ownership through the real wrapper where feasible. Declaration review, host unit tests, target build/link, packaged ABI and device loading are distinct evidence; refer to [native guidance](native-napi-cmake.md).

Keep temporary files and records disposable. Clean up only resources created for the test; permission changes, installs, uninstalls and data resets require the applicable scope. Reuse [verification](verification.md) for provenance, gaps and result states.

## ArkUI Interaction Checks

Use the project's registered UI suite where available. For Hypium with [UiTest](https://developer.huawei.com/consumer/cn/doc/harmonyOS-references/js-apis-uitest/), check the target SDK declarations and await asynchronous driver and component calls in sequence. If device work is excluded, use supplied observations or a local fixture and mark runtime checks `not-run`.

1. **Establish the baseline.** Name the page, record or control, starting value, expected effect and completion signal. Choose distinguishable inputs from an independent fixture. For A → B, stop before selecting if A is unconfirmed. For cancel or idempotence, observe the attempted change or action and the expected unchanged value.
2. **Resolve one target.** Inspect the current window and component tree. Narrow by observed identifiers, container, row identity and role. Where supported, `waitForComponent` can wait for presence and `findComponents` can check all matches. A first match cannot establish uniqueness. If the target is absent, ambiguous, disabled or covered, refine or wait within the budget. Never guess an index, ID or coordinate. Stop before acting if still unresolved.
3. **Act once.** Separate setup from the action under test. Perform each intended action once on the verified target. After opening a menu, changing pages or redrawing a list, resolve the new target again. Read injected text back and stop before submitting on a mismatch. If dispatch is uncertain, inspect the result without replaying the action.
4. **Observe the effect.** Set one deadline for the step. Poll only by reading fresh observations of the relevant control or destination. Define completion independently of the desired value. Assert the first conclusive result on the correct owner within the deadline. A fixed sleep, a completed click, a toast or text elsewhere on the page cannot establish the effect.
5. **Record the result.** At the first failure preserve the baseline, target and match count, action, expected effect, last observation and elapsed time. Keep a scoped, sanitized tree or screenshot when available and authorized. Stop dependent steps, clean up owned data even on failure and continue independent cases within scope.

| Contract | Check after the action | Counterexample to catch |
| --- | --- | --- |
| Change a selection | Observe A, choose B once, then require both a closed menu and B on the originating control in the same settled state. | A menu option or another row still shows B while the control reads A. |
| Retain a choice | Verify selection first. Observe the specific refresh, re-entry or restart required by the test and read the same logical control **before** any reselection. | Two reads of B cannot prove a refresh. A later refresh cannot fill a gap in evidence for the first one. If refresh restores A, selection passed and retention failed. |
| Search or save | Confirm the exact input. Match the expected result to this query, or reopen the same saved record and read its changed field. | Input was appended, stale rows remain, or a success message appears without the write. |
| Cancel an edit | Confirm the draft changed, cancel, then verify the original value on the same record. | An untouched draft would pass a simple equality check. |
| Render content | Distinguish data arrival, component creation and [visible readiness](arkui-and-architecture.md#visible-readiness-and-motion). Check the expected visible content against a known sample. | A readiness callback or resource request fires while the surface remains blank. A screenshot alone cannot prove a callback ran. |

Use [verification states](verification.md#results-and-provenance). Mark a demonstrated contradiction `failed`. A timeout fails a timing requirement only when the budget belongs to the contract and observation was reliable. Mark a required check `blocked` when evidence is missing or a prerequisite failed. For example, an unsuccessful selection blocks its retention check. Reserve `not-run` for excluded checks. Keep exploratory log messages separate from required assertions and propagate assertion failures to the runner.

The [examples](../tests/ui_interaction_examples.py) and [offline regressions](../tests/test_ui_interactions.py) illustrate these decisions on synthetic observations. Keep application tests in the project's existing runner. The examples have no device adapter.

For comparison, [Anthropic's web testing skill](https://github.com/anthropics/skills/tree/main/skills/webapp-testing) uses observation before interaction and resource cleanup. Its browser selectors, Python runner and network-idle assumptions are not HarmonyOS instructions.
