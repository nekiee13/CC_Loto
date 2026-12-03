# As-Is Codebase Audit Plan: Epics, Tasks, and Acceptance Criteria

Version of 2026-11-13. 11 epics, 74 tasks, 4 owner gates

## Project repo root
`<repo-root>`

## Overview

The audit runs as 11 epics in a fixed order, with four points where the owner must approve. Epics 0 to 7 collect facts. Epic 8 turns facts into pictures. Epics 9 and 10 write and check the six documents.

```mermaid
flowchart TD
    E0["E0 Rules, safety, baseline"] --> G1{{"G1 owner gate"}} --> E1["E1 Inventory"]
    E1 --> E2["E2 Intent recovery"] --> E3["E3 Architecture reconstruction"]
    E3 --> G2{{"G2 owner gate"}} --> E4["E4 Behavior and workflows"]
    E4 --> E5["E5 Data-processing correctness"] --> E6["E6 Code health audit"]
    E6 --> G3{{"G3 owner gate"}} --> E7["E7 Safe runtime verification"]
    E7 --> E8["E8 Visual model set (drafts start in E1)"]
    E8 --> E9["E9 The six deliverables"] --> E10["E10 Validation and completion"]
    E10 --> G4{{"G4 owner sign-off"}}
```

Each epic uses the outputs of the one before it. Diagram work (E8) starts early and is finished after the runtime tests. Gates G1 to G4 are stops where the owner says yes before work goes on.

### Epic map

| ID | Epic | Depends on | Main output | Gate |
| --- | --- | --- | --- | --- |
| E0 | Rules, safety, and baseline | none | Scope file, baseline record, tool list, run-safety list | G1 after |
| E1 | Inventory | E0 | Lists of files, symbols, entry points, dependencies, settings, tests |  |
| E2 | Intent recovery | E1 | Purpose statement, glossary, list of document drift |  |
| E3 | Architecture reconstruction | E1, E2 | Components, dependency graph, interface list | G2 after |
| E4 | Behavior and workflows | E3 | Workflow catalogue, feature list |  |
| E5 | Data-processing correctness | E4 | Data flow map, data contracts, synthetic test cases |  |
| E6 | Code health audit | E1, E3 | Finding candidates with status | G3 after |
| E7 | Safe runtime verification | E4, E5, E6 | Test results, verified findings |  |
| E8 | Visual model set | E1 to E7 | Ten validated diagrams |  |
| E9 | The six deliverables | E2 to E8 | Six Markdown files |  |
| E10 | Validation and completion | E9 | Completion report | G4 after |

### Gates

- **G1, after E0.** The owner approves scope, tools, and the run-safety list. This is a hard stop.
- **G2, after E3.** The owner reviews the first architecture picture and approves it before E4 begins. This is a hard stop; record open assumptions while waiting.
- **G3, before E7.** The owner approves the exact runtime command list. This is a hard stop. Without approval, Epic 7 is marked Blocked and runtime verification is not claimed; findings supported by independent static methods may still be Confirmed and labeled "static only".
- **G4, after E10.** The owner accepts the six documents or sends back comments.

### Shared rules for every task

**Output folder.** Audit artifacts are written to one new folder, `docs/audit/`. The audit does not create, change, or delete other repository files. An approved isolated tool environment and disposable outputs may live outside the repository; record their paths. Any index storage outside the repository may contain only approved, repository-scoped content and must obey the exclusion rule below.

```
docs/audit/
  README.md  User_manual.md  AS-IS.md  Notes.md
  Architectural_&_Functional_Analysis.md
  Software_requirement_specification.md
  diagrams/    D-01 ... D-10 sources, drafts/
  evidence/    evidence_register.csv, inventories as .csv
  working/     scope.md, baseline.md, tool_list.md,
               progress_log.md, open_questions.md
```

**IDs.** Every item gets a short, stable ID so documents can point at each other.

| Item | Pattern | Example |
| --- | --- | --- |
| Epic | E + number | E3 |
| Task | T + epic + number | T3.2 |
| Finding | F + three digits | F-017 |
| Evidence | EV + four digits | EV-0142 |
| Requirement | FR or NFR + three digits | FR-008 |
| Diagram | D + two digits | D-04 |
| Workflow | WF + two digits | WF-02 |
| Open question | Q + two digits | Q-05 |

**Claim labels.** Every statement about the software carries one label.

| Label | Meaning |
| --- | --- |
| Observed | Seen directly in code, in a file, or in a run. Evidence is cited. |
| Inferred | A logical conclusion from observed facts. The basis is cited. |
| Unknown | Could not be found out. The reason is given. |
| Proposed | A suggestion for the future. Allowed only in `Notes.md`. |

**Finding status.** A finding starts as a guess and must earn its status.

| Status | Rule |
| --- | --- |
| Candidate | Raised by one tool or one reading. Not yet checked. |
| Confirmed | Two independent methods agree, for example a tool result plus manual reading, or static analysis plus a run. |
| Rejected | Checked and found to be a false alarm. The reason is kept so nobody checks it again. |
| Unverifiable | Could not be checked. The blocker is named. |

**Confidence.** High means two methods agree. Medium means one method plus a careful read of the lines. Low means a single tool hit or pattern match that was not read in context.

**Severity.**

| Level | Meaning |
| --- | --- |
| Critical | Wrong results, data loss, or a security exposure in a main workflow |
| High | A feature fails or gives wrong results in common cases |
| Medium | Works, but is fragile, hard to change, or fails in edge cases |
| Low | Cosmetic or minor cleanup |
| Info | A neutral note with no defect |

**Evidence format.** A reference reads `path/to/file.py:120-134 @ <baseline>`. A finding without at least one such reference is not allowed in any deliverable.

**Index boundary and tool order.** Repository-scoped code and documentation indexes are approved. Before relying on jCodeMunch or jDocMunch, verify the source root is this repository, the indexed commit and paths, parser scope, storage location, exact exclusions, integrity, and freshness against the live worktree. Exclude `DATA.csv`, golden fixtures, secrets, machine-private paths, model/output data, StatGrid, plots, caches, generated artifacts, and the other agent's owned guidance and indexes. Do not index other repositories. In Dual Agent mode, a shared refresh requires an active INDEX-REFRESH claim and separate workspace; Single-agent mode starts no dual-agent claims. Prefer current indexed sections or symbols and narrow filesystem searches. A stale index is navigation only; verify conclusions against current files. Read complete mandatory contracts, controlled sources, high-risk records, and any file whose full context is needed for a safe decision. jDataMunch may be used only for approved, nonsensitive tabular inputs, never to index `DATA.csv` or excluded fixtures.

**Repository authorities.** `pyproject.toml`, `requirements.txt`, and `requirements.lock` define packaging and dependencies. `run_tests.py` is the layered `unittest` runner. The owner-designated enhanced upgrade plan retains its `Proposed` header and product-authority role; this audit describes observed state and does not change product requirements or milestone decisions. `DATA.csv` is tracked product input; audit outputs and indexes may cite its path and SHA-256 for identity when needed, but may not copy its contents.

**Session mode.** The owner declares Single-agent or Dual Agent mode at session start. In Single-agent mode, do not initiate dual-agent coordination, delegation, claims, review requests, or synchronization. In Dual Agent mode, follow the repository's one-writer and claim rules. The audit's independent second pass may use a fresh session only when the operating mode and owner instructions permit it; otherwise record the limitation.

**Task format.** Each task below can be pasted into an issue tracker as one issue.

```markdown
### T<epic>.<n> <Task title>
**Labels:** audit, epic:E<n>
**What & Why:** <plain-language note>
**Acceptance criteria:**
- [ ] <statement that can be checked as true or false>
**Output:** <file in the audit folder>
**Status:** Not started | In progress | Done | Partial | Blocked (<reason>)
```

## Epic 0: Rules, safety, and baseline

**Goal:** The limits of the audit are fixed before any analysis starts.

**In plain words:** A mechanic who opens a strange machine first writes down what is there and agrees on what may be touched. This epic does the same for the repository.

**Depends on:** nothing. **Gate:** G1 closes this epic.

### T0.1 Fix the scope and the write fence

**What & Why:** The repository path, the folders inside the audit, and the folders left out are written down. Virtual environments, caches, build output, vendored code, and large data files are normally left out. One folder is named as the only place where files may be written. A clear fence stops accidental changes and keeps third-party code out of the results.

**Acceptance criteria:**

- [ ] `scope.md` lists every top-level folder as in scope or out of scope, with a reason.
- [ ] The write folder is named, and it did not exist before the audit or was empty.
- [ ] File types that tools cannot parse, such as binaries and notebooks, have a stated handling rule.

**Output:** `working/scope.md`

### T0.2 Freeze the baseline

**What & Why:** The exact state of the repository is recorded: commit hash, branch, upstream/divergence, uncommitted and untracked paths, date, operating system, and language version. The current worktree is already dirty, so a commit hash alone is insufficient: hash every in-scope file whose worktree content differs from HEAD and preserve a path/status snapshot. When Git is absent, hash all in-scope files instead. Evidence line numbers must resolve against this frozen baseline; later changes require a new baseline or an explicit drift record.

**Acceptance criteria:**

- [ ] `baseline.md` holds HEAD, branch, upstream/divergence, the changed-file hash list, date, and environment details, or a full hash list when Git is absent.
- [ ] Uncommitted and untracked files are listed with paths and statuses, not discarded or committed; pre-existing changes are distinguished from audit effects.
- [ ] Every evidence reference in later tasks uses this baseline.

**Output:** `working/baseline.md`

### T0.3 Check the toolbox

**What & Why:** The tools already on the machine are listed with their versions. For each missing tool, a fallback is named or an install is requested. An approved install goes into a separate virtual or conda environment outside the repository; it does not change product requirements or the product environment. The owner planned a virtual environment as a separate next step, so this audit must not assume one already exists. Index tools must pass the scope and exclusion preflight before creation or refresh.

**Acceptance criteria:**

- [ ] `tool_list.md` shows each tool with version, purpose, and status: available, approved, or blocked.
- [ ] No tool is installed without a recorded approval from the owner.
- [ ] Every blocked tool has a fallback method, for example the language's own parser or manual reading.

**Output:** `working/tool_list.md`

Example analysis tools: jCodeMunch, jDocMunch, `ruff`, `vulture`, `radon`, `bandit`, `pydeps`, and `coverage`. These are optional aids. The project's test command is `python run_tests.py`, not pytest.

### T0.4 Classify everything that can be run

**What & Why:** Every script, command, test suite, and migration is listed and put into one of three classes: safe to run, needs approval, or never run. An unknown script could delete files, change a database, or send data over the network. Reading it first is the only safe order.

**Acceptance criteria:**

- [ ] Each runnable item has a class and a one-line reason.
- [ ] File writes, deletes, network calls, and subprocess calls are noted per item.
- [ ] Nothing has been run before its classification was written down.
- [ ] Modules that execute code at import time are flagged.

**Output:** `working/run_safety.md`

### T0.5 Set up the evidence register and the progress log

**What & Why:** Three working files are created: the evidence register, the progress log, and the open-question list. A long audit holds more facts than an agent can keep in mind. Files on disk are the audit's memory. They also let the work restart after a break without guessing.

**Acceptance criteria:**

- [ ] `evidence_register.csv` exists with these columns: evidence ID, finding ID, claim, label, file, lines, method, tool and version, confidence, status, date.
- [ ] `progress_log.md` starts with resume instructions and gets one entry per finished task.
- [ ] `open_questions.md` exists and each question has an ID and the task that raised it.

**Output:** `evidence/evidence_register.csv`, `working/progress_log.md`, `working/open_questions.md`

### T0.6 Apply the secrets rule

**What & Why:** The repository is searched for passwords, tokens, and keys. Only the place and the type of each hit are recorded. The value itself is never copied. Audit reports get shared, and a copied key would turn the report into a leak.

**Acceptance criteria:**

- [ ] Each hit is logged as a finding with file, line, and type, and the value is shown as `[REDACTED]`.
- [ ] No secret value appears in any working file or deliverable.
- [ ] Private settings such as server names are treated the same way.

**Output:** findings in the evidence register

## Epic 1: Inventory

**Goal:** Everything in the repository is counted and labeled before anything is judged.

**In plain words:** Before a house is inspected, every room and every door is put on a list. A room that is not on the list will not be inspected.

**Depends on:** E0.

### T1.1 Build the file inventory

**What & Why:** Every in-scope file is listed with path, type, size, line count, last change date, and a role: source, test, configuration, document, data, script, notebook, generated, or unknown. This list is the checklist for the whole audit. Later tasks tick files off against it.

**Acceptance criteria:**

- [ ] 100% of in-scope files appear in `file_inventory.csv`.
- [ ] Files with the role "unknown" are below 5% of the total, or each one is explained.
- [ ] Totals per type and per folder are given.

**Output:** `evidence/file_inventory.csv`

### T1.2 Build the symbol inventory

**What & Why:** Every module, class, function, method, and constant is listed with name, file, line, signature, visibility, and whether it has a docstring. A symbol is a named building block of code. Dead code and duplicates can only be found when all blocks are known.

**Acceptance criteria:**

- [ ] Every source file is parsed, or its parse failure is logged with the error.
- [ ] The symbol count per file is recorded.
- [ ] When the verified code index is current and covers the file, use narrow structured queries such as jCodeMunch `get_repo_outline` and `get_file_outline`; parse current files directly where the index is stale or incomplete.

**Output:** `evidence/symbol_inventory.csv`

### T1.3 List the entry points

**What & Why:** An entry point is a place where a run can start: a main block, a command-line tool, a batch or PowerShell file, a notebook, a scheduled job, or a web route. Entry points are the doors of the system. Code that no door leads to is a dead-code suspect.

**Acceptance criteria:**

- [ ] Each entry point has its file, its start command, its arguments, and the first function it calls.
- [ ] Entry points declared in packaging files are included.
- [ ] Each entry point carries its run-safety class from T0.4.

**Output:** `evidence/entry_points.csv`

### T1.4 List the dependencies

**What & Why:** Declared packages are compared with packages that the code really imports. Declared packages come from files such as `requirements.txt`, `environment.yml`, or `pyproject.toml`. A mismatch means the project may not install or run on a fresh machine.

**Acceptance criteria:**

- [ ] Three lists exist: declared and used, declared but not used, used but not declared.
- [ ] Each package shows its pinned version or the note "unpinned".
- [ ] Standard-library, third-party, and internal imports are kept apart.

**Output:** `evidence/dependencies.csv`

### T1.5 List settings and environment needs

**What & Why:** Configuration files, environment variables, hard-coded paths, and fixed numbers that steer behavior are collected. Settings are the hidden inputs of a program. A hard-coded path such as a drive letter is a common reason why code works on one machine only.

**Acceptance criteria:**

- [ ] Each setting has a name, the place it is defined, the places it is read, its default, and its effect.
- [ ] Hard-coded absolute paths are listed with file and line.
- [ ] Secret values are redacted under the rule from T0.6.

**Output:** `evidence/settings.csv`

### T1.6 List the existing documentation

**What & Why:** Every document file is listed with its topic and last change date. Docstring coverage is counted. Markers such as TODO, FIXME, and HACK are counted with their locations. Existing documents hold the authors' intent, and the markers are the authors' own list of known problems.

**Acceptance criteria:**

- [ ] Each document has a path, a topic, and a date.
- [ ] Docstring coverage is given as a share of public symbols.
- [ ] Each marker comment is listed with file, line, and text.

**Output:** `evidence/doc_inventory.csv`

### T1.7 List the tests

**What & Why:** Test files, test counts, the test framework, fixtures, and the module each test targets are recorded. Tests show what the authors thought was important. Missing tests show where errors can hide.

**Acceptance criteria:**

- [ ] Each test file is mapped to the module or feature it checks.
- [ ] Skipped and disabled tests are counted separately.
- [ ] Modules with no test at all are listed.

**Output:** `evidence/test_inventory.csv`

### T1.8 Draw the first tree and mind map

**What & Why:** Two first pictures are drawn from the inventory: an annotated folder tree (D-02) and a mind map of the repository (D-01). Early pictures expose wrong assumptions fast. They are drafts and will be refined in Epic 8.

**Acceptance criteria:**

- [ ] Both diagrams render without errors.
- [ ] The tree shows at most three levels, with a one-line role per folder.
- [ ] Both are saved as drafts with a date.

**Output:** `diagrams/drafts/D-01`, `diagrams/drafts/D-02`

## Epic 2: Intent recovery

**Goal:** The purpose of the software is written down, with a source for each statement.

**In plain words:** Nobody can say whether a machine works right without knowing what it was built to do. This epic collects every hint about the intended job.

**Depends on:** E1.

### T2.1 Extract claims from existing documents

**What & Why:** Each statement in the existing documents of the form "the system does X" is copied into a claim list with its source. Documents age faster than code. Each claim will later be checked against the code and marked as matching, differing, or not found.

**Acceptance criteria:**

- [ ] Each claim has an ID, a source file, and a location in that file.
- [ ] When the verified documentation index is current and covers the document, use jDocMunch section search first; read the complete current controlled document whenever its full context is required.
- [ ] Claims about installation and usage are marked for the user manual.

**Output:** `evidence/doc_claims.csv`

### T2.2 Collect hints from the code itself

**What & Why:** Docstrings, comments, help texts of command-line tools, error messages, and names are read for statements of purpose. Code often explains itself in small places. A help text such as "converts X to Y" is a requirement in disguise.

**Acceptance criteria:**

- [ ] Help texts of all command-line entry points are captured by reading the source, not by running it.
- [ ] Each hint is linked to its file and line.
- [ ] Hints that contradict each other are flagged.

**Output:** additions to `evidence/doc_claims.csv`

### T2.3 Review the Git history

**What & Why:** The history is read for facts: time span, number of commits, number of authors, most-changed files, files untouched for the longest time, large deletions, and renames. History shows which parts are alive and which were left behind. When Git is absent, file dates are used and the task is marked Partial.

**Acceptance criteria:**

- [ ] The ten most-changed and the ten longest-untouched source files are listed.
- [ ] Commit messages that explain a design choice are quoted with their hash.
- [ ] Only read commands are used, such as `git log`. No checkout, reset, or stash is run.

**Output:** `evidence/history_summary.md`

### T2.4 Write the purpose statement and the glossary

**What & Why:** One short paragraph states what the project does, for whom, with which inputs and outputs. All domain words are explained in a glossary. Every later document builds on these two items. A shared word list keeps six documents from using six names for one thing.

**Acceptance criteria:**

- [ ] Each sentence of the purpose statement carries the label Observed or Inferred.
- [ ] Every domain term used in code or documents has a glossary entry.
- [ ] Open points are added to `open_questions.md` for the owner.

**Output:** `working/purpose_and_glossary.md`

### T2.5 List the drift between documents and code

**What & Why:** Each claim from T2.1 and T2.2 is compared with the inventory. A claim about a feature, file, or option that does not exist in code is drift. Drift misleads new users and is a finding in its own right.

**Acceptance criteria:**

- [ ] Every claim has a status: matches code, differs, or not found in code.
- [ ] Each "differs" and "not found" entry becomes a finding candidate.
- [ ] Features found in code but never mentioned in documents are listed too.

**Output:** status column in `evidence/doc_claims.csv`, findings in the evidence register

## Epic 3: Architecture reconstruction

**Goal:** The structure of the system is rebuilt from the code: its parts, their links, and its outside contacts.

**In plain words:** This epic draws the map of the house: which rooms exist, which doors join them, and which doors lead outside.

**Depends on:** E1, E2. **Gate:** G2 closes this epic.

### T3.1 Build the module dependency graph

**What & Why:** Every import between internal modules is recorded as an edge: module A uses module B. The edge list is the raw material for all structure diagrams. It also shows which modules many others lean on.

**Acceptance criteria:**

- [ ] Every internal module from T1.2 appears in the edge list, even with zero links.
- [ ] Imports inside functions and conditional imports are included and marked.
- [ ] For each module, the number of users and the number of used modules is given.

**Output:** `evidence/module_edges.csv`, draft of D-05

### T3.2 Group modules into components

**What & Why:** Modules are grouped into a small number of components, such as input, processing, storage, output, user interface, and utilities. A reader can hold six boxes in mind, not sixty files. The grouping is a judgment, so the reason for each choice is written down.

**Acceptance criteria:**

- [ ] Each module belongs to exactly one component.
- [ ] Each component has a one-sentence job and a reason for its boundary.
- [ ] The grouping is labeled Inferred unless existing documents state it.

**Output:** `working/components.md`

### T3.3 Draw the context and component diagrams

**What & Why:** Two diagrams are drawn. The context diagram (D-03) shows the system as one box with its users and outside systems. The component diagram (D-04) opens the box and shows the components and their links. This follows the common practice of going from a far view to a near view.

**Acceptance criteria:**

- [ ] Every arrow in D-04 is backed by at least one edge from T3.1.
- [ ] Every outside contact in D-03 is backed by T3.5.
- [ ] Both diagrams render and are saved as drafts.

**Output:** `diagrams/drafts/D-03`, `diagrams/drafts/D-04`

### T3.4 Find cycles and layer breaks

**What & Why:** A cycle exists when module A needs B and B needs A, directly or through others. A layer break exists when a low-level part calls a high-level part. Both make code hard to test and hard to change, because nothing can be touched alone.

**Acceptance criteria:**

- [ ] Each cycle is listed with all its modules and the import lines that close it.
- [ ] Tool output, such as jCodeMunch `get_dependency_cycles`, is checked against current import lines, including uncommitted files.
- [ ] Each confirmed cycle becomes a finding.

**Output:** findings in the evidence register

### T3.5 List the outside interfaces

**What & Why:** Every contact with the outside world is listed: files read and written, databases, network calls, subprocess calls, system calls, and hardware use such as a graphics card. Outside contacts are where most failures and most security risks come from.

**Acceptance criteria:**

- [ ] Each interface has a direction, a format, and the code location.
- [ ] Network addresses are recorded without credentials.
- [ ] Operating-system-specific calls are flagged.

**Output:** `evidence/interfaces.csv`

### T3.6 Describe the data model

**What & Why:** The main data structures are described: classes, data classes, schemas, tables, and file formats. A class diagram or entity diagram (D-08) is drawn. Data structures are the nouns of the system. Workflows only make sense once the nouns are known.

**Acceptance criteria:**

- [ ] Each main structure has its fields, types, and defining file.
- [ ] Links between structures are shown in D-08.
- [ ] Structures defined twice in different places are flagged for Epic 6.

**Output:** `working/data_model.md`, `diagrams/drafts/D-08`

### T3.7 Record design choices and patterns

**What & Why:** Visible design choices are written down, such as a plug-in system, a pipeline, a central configuration object, or a shared base class. Places where the code breaks its own pattern are noted. Knowing the intended design helps to tell a deliberate choice from an accident.

**Acceptance criteria:**

- [ ] Each choice has evidence and the label Inferred or Observed.
- [ ] Each pattern break is listed with its location.
- [ ] No choice is praised or criticized here; judgment belongs in `Notes.md`.

**Output:** `working/design_choices.md`

## Epic 4: Behavior and workflow tracing

**Goal:** What the system does, step by step, is traced from each entry point to each result.

**In plain words:** Epic 3 drew the rooms. This epic follows a marble as it rolls through them, from the front door to the exit.

**Depends on:** E3.

### T4.1 Trace the call path of each entry point

**What & Why:** For each entry point from T1.3, the chain of calls is followed until it ends in a leaf function or an outside contact. The trace is done by reading, without running code. It shows which code really takes part in a run.

**Acceptance criteria:**

- [ ] Every entry point has a recorded call chain.
- [ ] Calls that cannot be followed by reading, such as plug-ins, callbacks, and calls by name, are flagged "static trace incomplete".
- [ ] A map from entry points to modules (D-09) is drafted.

**Output:** `evidence/call_traces.md`, `diagrams/drafts/D-09`

### T4.2 Build the workflow catalogue

**What & Why:** Each end-to-end job of the system is named and described: trigger, steps, inputs, outputs, side effects, and error paths. A workflow is one complete job from the user's view, such as "import a file and produce a report". Workflows are the backbone of the user manual and of the requirements.

**Acceptance criteria:**

- [ ] Each workflow has an ID, a plain-language name, and numbered steps.
- [ ] Each step points to the function that performs it.
- [ ] Each main workflow has a sequence or flow diagram (D-06 series).

**Output:** `working/workflows.md`, `diagrams/drafts/D-06-*`

### T4.3 Record state and side effects

**What & Why:** Global variables, caches, temporary files, written files, and steps that depend on run order are listed. A side effect is a change that outlives the function call. Hidden state is why a program can give different results on a second run.

**Acceptance criteria:**

- [ ] Each piece of shared state has its definition, its writers, and its readers.
- [ ] Files written or deleted by each workflow are listed.
- [ ] Order dependence between steps is noted.

**Output:** `working/state_and_effects.md`

### T4.4 Review error handling and logging

**What & Why:** The way the code reacts to trouble is examined: caught errors, swallowed errors, exit codes, log levels, and messages. Swallowed errors are the main cause of silently wrong results. Good logs are the only witness when something fails in daily use.

**Acceptance criteria:**

- [ ] Catch-all handlers and empty handlers are counted and located.
- [ ] For each workflow, the behavior on bad input is described: stop, skip, or continue.
- [ ] Each case where an error is hidden from the user becomes a finding candidate.

**Output:** `working/error_handling.md`

### T4.5 Build the feature list

**What & Why:** All user-visible functions are collected in one list. Each feature is mapped to its workflows, modules, and tests. The feature list is the bridge between code and requirements. It also shows half-built and abandoned features.

**Acceptance criteria:**

- [ ] Each feature has a status: Present, Partial, Broken, or Unreachable.
- [ ] The status label says whether it rests on reading only or on a run.
- [ ] Each feature links to at least one workflow or is marked as orphan.

**Output:** `evidence/features.csv`

## Epic 5: Data-processing correctness

**Goal:** It is checked whether the software handles data correctly. The quality of the data itself is not judged.

**In plain words:** A calculator that adds wrongly has a software fault, even if the numbers typed in are fine. This epic tests the calculator, not the numbers.

**Depends on:** E4.

### T5.1 Map the data flow

**What & Why:** For each workflow, the path of the data is drawn: source, each change, and final destination. Where possible this is done per field or column. The map (D-07) shows every place where data can be changed, lost, or mixed up.

**Acceptance criteria:**

- [ ] Each workflow has a data path with all transformation steps in order.
- [ ] Each step names the function that performs it.
- [ ] D-07 is drafted and matches the workflow catalogue.

**Output:** `working/data_flow.md`, `diagrams/drafts/D-07`

### T5.2 Write the data contracts

**What & Why:** A data contract states what a step expects and what it promises: format, types, units, encoding, required fields, and allowed ranges. For each boundary it is recorded whether the code checks the contract. Unchecked input is the most common root of wrong output.

**Acceptance criteria:**

- [ ] Each input and each output has a contract row.
- [ ] Each row says "validated: yes, partly, or no" with a line reference.
- [ ] Contracts that exist only as assumptions in code are labeled Inferred.

**Output:** `evidence/data_contracts.csv`

### T5.3 Review each transformation

**What & Why:** The stated purpose of each transformation is compared with its real logic. A fixed checklist is used so that no common trap is skipped. Small slips in this code change results without any error message.

**Acceptance criteria:**

- [ ] Each transformation is checked for: off-by-one errors, rounding, type conversion, mixed units, dates and time zones, text encoding, empty and missing values, duplicates, sort-order assumptions, silent truncation, and comparison of decimal numbers.
- [ ] Shared data changed in place is flagged.
- [ ] Each deviation becomes a finding candidate with a small worked example.

**Output:** `working/transformation_review.md`

### T5.4 Build the edge-case table

**What & Why:** For each workflow, unusual inputs are listed: empty input, one record, very large input, a damaged record, a missing field, a wrong type, non-ASCII text, and unusual file paths. The expected behavior is taken from Epic 2. The real behavior is taken from reading the code. Edge cases are where correct-looking programs break.

**Acceptance criteria:**

- [ ] Each case has an expected behavior with its source, and a predicted behavior with a line reference.
- [ ] Cases with no defined expected behavior are logged as open questions.
- [ ] Each case is marked for a runtime check in Epic 7.

**Output:** `evidence/edge_cases.csv`

### T5.5 Check integrity and repeatability

**What & Why:** Three questions are asked. Do record counts add up from input to output? Does a second run give the same result? Are random seeds, clocks, or run order able to change the outcome? A process that drops rows silently or gives a new answer each time cannot be trusted.

**Acceptance criteria:**

- [ ] Each place where records can be dropped or skipped is listed, with a note whether it is logged.
- [ ] Sources of randomness and time dependence are listed.
- [ ] Each silent loss path becomes a finding candidate.

**Output:** `working/integrity_review.md`

### T5.6 Inspect sample and test data by structure only

**What & Why:** Approved nonsensitive sample and test data may be described by structure, using jDataMunch only after an exact path and exclusion check. `DATA.csv` and golden fixtures are excluded from indexes and audit outputs; cite their paths and SHA-256 only when identity evidence is needed. Infer expected shapes from current code, schemas, and synthetic cases. Do not copy real records, value ranges, aggregates, or private content into the audit. This keeps the data-processing audit focused on software behavior.

**Acceptance criteria:**

- [ ] Each approved nonsensitive sample file has a structure summary; excluded data files are listed as excluded without content.
- [ ] Approved sample structures and code-defined schemas are compared with the contracts from T5.2; unverified real-data assumptions are labeled Unknown.
- [ ] No record with personal or confidential content appears in any output.

**Output:** `working/sample_data_summary.md`

### T5.7 Prepare synthetic test cases

**What & Why:** Small made-up inputs are written, each with an expected output worked out by hand. They cover the main path and the edge cases from T5.4. They live only in the audit folder. Made-up data is safe to use and makes the correct answer known in advance.

**Acceptance criteria:**

- [ ] Each main workflow has at least one normal case and three edge cases.
- [ ] Each case states its expected output and how that was derived.
- [ ] No file is placed outside the audit folder.

**Output:** `evidence/synthetic_cases/`

## Epic 6: Code health audit

**Goal:** Weak spots in the code are found, checked, and given a status.

**In plain words:** This is the health check-up. It looks for dead wood, copies, tangles, and unguarded doors. A tool hit is only a suspicion. Each suspicion must be checked before it is called a fact.

**Depends on:** E1, E3. **Gate:** G3 follows this epic.

### T6.1 Find dead code

**What & Why:** Functions, classes, and variables that nothing uses are searched for. Tool results are only candidates. Tools miss uses through plug-ins, command-line entry points, text-based lookups, and tests. Removing live code by mistake is worse than keeping dead code.

**Acceptance criteria:**

- [ ] Each candidate gets a status from the shared rules.
- [ ] "Confirmed" requires all of these: no reference found by two methods, not an entry point, not named in configuration or documents, not part of a public interface.
- [ ] Rejected candidates keep their reason.

**Output:** findings in the evidence register

Helpful queries when the code index is current: jCodeMunch `find_dead_code`, `get_dead_code_v2`, `find_references`, plus a current-filesystem search for the symbol name.

### T6.2 Find stale files

**What & Why:** Files that take no part in the system are searched for: modules nobody imports, old copies with names such as `_old`, `_backup`, or `v2`, orphan scripts, unused settings, and large blocks of commented-out code. Stale files confuse readers. A fix made in the wrong copy is a classic mistake.

**Acceptance criteria:**

- [ ] Each source file is marked as reachable from an entry point, used by tests only, or unreachable.
- [ ] Unreachable files are cross-checked with the Git history from T2.3.
- [ ] Commented-out blocks longer than ten lines are listed.

**Output:** findings in the evidence register

### T6.3 Find duplicated code

**What & Why:** Three kinds of duplicates are searched for: exact copies, near copies with renamed parts, and different functions that do the same job. For each group it is recorded which copy is called from where, and whether the copies behave the same. Copies drift apart over time. A fix lands in one copy and the fault lives on in the other.

**Acceptance criteria:**

- [ ] Each duplicate group lists all locations and the kind of duplicate.
- [ ] Behavior differences between copies are described, or "none found" is stated.
- [ ] Functions with the same name in different modules are compared line by line.

**Output:** findings, `evidence/duplicates.csv`

Helpful queries when the code index is current: jCodeMunch `find_similar_symbols`, or a clone detector if one is approved. Confirm candidates in current files.

### T6.4 Measure complexity and size

**What & Why:** Functions with many branches, deep nesting, great length, or many parameters are ranked. Complexity counts the paths through a function. More paths mean more ways to fail and more tests needed.

**Acceptance criteria:**

- [ ] The 20 most complex functions are listed with their measured values.
- [ ] The thresholds are stated, for example a branch count above 10 as a flag and above 20 as high.
- [ ] Very large modules are listed with their line and symbol counts.

**Output:** `evidence/complexity.csv`

### T6.5 Find coupling hot spots

**What & Why:** Complexity is combined with two other facts: how many modules depend on a module, and how often it changed in Git. A complex file that changes often and is used everywhere is where the next defect is most likely. Such places deserve attention first.

**Acceptance criteria:**

- [ ] The top ten hot spots are ranked with all three values.
- [ ] Without Git history, the ranking uses two values and says so.
- [ ] Each hot spot is linked to its component from T3.2.

**Output:** `evidence/hotspots.csv`

### T6.6 Review test coverage and test quality

**What & Why:** Features and workflows are matched with the tests that check them. Tests that assert nothing, skipped tests, and tests that only check the happy path are noted. Until Epic 7 runs, coverage is an estimate from reading. An untested main workflow is a gap even when the code is correct today.

**Acceptance criteria:**

- [ ] Each feature from T4.5 is mapped to its tests or marked "no test".
- [ ] Tests without a real check are listed.
- [ ] The estimate is labeled as static until measured.

**Output:** `evidence/test_gaps.csv`

### T6.7 Review security and safety hygiene

**What & Why:** Risky patterns are searched for: running text as code, loading untrusted serialized objects, shell commands built from input, database queries built by joining text, unchecked file paths, switched-off certificate checks, and secrets in code. This is a hygiene check, not a full penetration test. Known vulnerable package versions are checked only with offline data, unless network use is approved.

**Acceptance criteria:**

- [ ] Each pattern is searched for, and the result is recorded even when zero hits are found.
- [ ] Each hit is read in context to see whether outside input can reach it.
- [ ] The limit of this check is stated in the result.

**Output:** findings in the evidence register

### T6.8 Review consistency and maintainability

**What & Why:** Naming, type hints, style, fixed numbers without names, and assumptions about operating system or language version are reviewed. Linters are run in report mode only, never with automatic fixing. Consistent code is faster to read. Hidden platform assumptions break on the next machine.

**Acceptance criteria:**

- [ ] Results are given as counts with three examples each, not as full line lists.
- [ ] Type-hint coverage is given as a share of public functions.
- [ ] No tool is run in a mode that edits files.

**Output:** `working/consistency_review.md`

### T6.9 Note performance and resource risks

**What & Why:** Likely slow or wasteful spots are noted: whole files loaded into memory, nested loops over data, repeated file or database access inside loops, unclosed files, and unmanaged graphics-card memory. Nothing is measured here, so every item stays a candidate.

**Acceptance criteria:**

- [ ] Each item names the workflow it affects.
- [ ] Each item is labeled Candidate and Inferred.
- [ ] No performance claim is stated as fact without a measurement.

**Output:** findings in the evidence register

### T6.10 Review install and build health

**What & Why:** The install instructions are compared with the files that exist. The question is whether a new person could set up the project from the documents alone. Missing steps, missing version pins, and missing environment files are listed. A real install test waits for approval in Epic 7.

**Acceptance criteria:**

- [ ] Each install step from the documents is checked against the repository.
- [ ] Results from T1.4 on unused and undeclared packages are turned into findings.
- [ ] Gaps that would stop a fresh install are rated High.

**Output:** findings in the evidence register

## Epic 7: Safe runtime verification

**Goal:** Selected results from reading are confirmed by controlled runs, with the owner's approval.

**In plain words:** After the manual is read and the engine is looked at, the key is turned. This happens only with permission and only in the driveway, not on the road.

**Depends on:** E4, E5, E6. **Gate:** G3 opens this epic.

### T7.1 Write the run plan and get approval

**What & Why:** Every product/runtime command to be run is listed with its inputs, output location, and isolation method. Isolation means outputs and caches go to the audit folder or a temporary folder, and network use is separately identified. The owner approves the exact list. If approval is not given, the whole epic is marked Blocked and the audit continues with static evidence. Read-only Git and filesystem inspection from earlier epics remains governed by the approved audit scope.

**Acceptance criteria:**

- [ ] Each command appears in the plan with its class from T0.4.
- [ ] The owner's approval, or its absence, is recorded with a date.
- [ ] Commands classed "never run" are absent from the plan.

**Output:** `working/run_plan.md`

### T7.2 Run smoke checks

**What & Why:** The lightest possible runs are done first: help output of command-line tools and the import of each module. A smoke check answers one question: does it start at all? Many defects show up here at almost no risk.

**Acceptance criteria:**

- [ ] Each entry point's help call is recorded as pass or fail with its output.
- [ ] Import errors are logged as findings with the full message.
- [ ] Modules flagged in T0.4 for import-time side effects are skipped or isolated.

**Output:** `evidence/runtime/smoke.md`

### T7.3 Run the existing tests

**What & Why:** Run the repository's layered `unittest` runner, `python run_tests.py`, using the exact commands approved at G3. Start with applicable focused layers; run the default aggregate at the required validation boundary. The optional layer and heavy model families are included only when applicable and approved. Passed, failed, skipped, unavailable, and not-run checks are reported literally. Coverage is measured if an approved tool is present. Failing tests are reported, not repaired.

**Acceptance criteria:**

- [ ] Exact commands, integer exit codes, counts, run time, skipped/unavailable/not-run checks, warnings, and full log paths are recorded.
- [ ] Each failure becomes a finding with its message.
- [ ] Cache and report files are written outside the source tree.

**Output:** `evidence/runtime/test_results.md`

### T7.4 Run the synthetic cases

**What & Why:** The made-up inputs from T5.7 are sent through the main workflows. The real output is compared with the expected output. This is the direct answer to the owner's question whether data is processed correctly.

**Acceptance criteria:**

- [ ] Each case is marked pass, fail, or blocked.
- [ ] Each failure has repeat steps, the expected output, and the real output.
- [ ] Predictions from T5.4 are updated from "predicted" to "verified" or "disproved".

**Output:** `evidence/runtime/synthetic_results.md`

### T7.5 Cross-check static findings

**What & Why:** Run results are used to raise or lower the confidence of earlier findings. Code that never ran during tests supports a dead-code suspicion but does not prove it. A predicted error that really occurs moves from Candidate to Confirmed.

**Acceptance criteria:**

- [ ] Each finding touched by a run has an updated status and confidence.
- [ ] "Not executed" is never used as the only proof of dead code.
- [ ] Findings that could not be run stay labeled "static only".

**Output:** updates in the evidence register

### T7.6 Prove a clean state

**What & Why:** After all runs, the repository is compared with the dirty-worktree baseline from T0.2, including hashes for pre-existing changed files. Any new file created by a run outside the audit folder is listed and removed only when it is proven to belong to this audit and removal is authorized. The audit must preserve unrelated work.

**Acceptance criteria:**

- [ ] Git status and changed-file hashes, or the full hash comparison without Git, show no audit-caused change outside the audit folder.
- [ ] Leftover temporary files are listed with their paths.
- [ ] The check result is copied into the completion report.

**Output:** `evidence/runtime/clean_state.md`

## Epic 8: Visual model set

**Goal:** Ten diagrams explain the system at a glance, and each one is proven to be correct and to render.

**In plain words:** A picture lets a big system fit in one head. The pictures start as rough sketches in the earlier epics. This epic cleans them up, checks them against the facts, and fills the gaps.

**Depends on:** E1 to E7. Drafts are made in those epics. Final versions are made here.

### T8.1 Keep a diagram register

**What & Why:** One table lists every diagram with ID, title, type, source epic, file, version, and status. Without a register, old drafts and final versions get mixed up. The register also proves that the required set is complete.

**Acceptance criteria:**

- [ ] Each diagram has a row with status Draft or Validated.
- [ ] Each row names the evidence file the diagram was built from.
- [ ] Diagrams embedded in deliverables are listed with the document that holds them.

**Output:** `diagrams/diagram_register.md`

### T8.2 Complete the required set

**What & Why:** The ten diagrams below are the minimum. More may be added when they help. A fixed minimum replaces the draft's open phrase "wherever they add value".

| ID | Diagram | Mermaid type | First drafted in |
| --- | --- | --- | --- |
| D-01 | Repository mind map | mindmap | T1.8 |
| D-02 | Annotated folder tree | flowchart or text tree | T1.8 |
| D-03 | System context | flowchart | T3.3 |
| D-04 | Components and their links | flowchart with subgraphs | T3.3 |
| D-05 | Module dependency graph, grouped by component | flowchart | T3.1 |
| D-06 | One diagram per main workflow | sequenceDiagram or flowchart | T4.2 |
| D-07 | Data flow from source to destination | flowchart | T5.1 |
| D-08 | Data model | classDiagram or erDiagram | T3.6 |
| D-09 | Entry points and the modules they reach | flowchart | T4.1 |
| D-10 | Findings map: components marked with their finding counts | flowchart | T8.2 |

**Acceptance criteria:**

- [ ] All ten diagrams exist, or a missing one has a written reason.
- [ ] D-10 uses the final finding counts from the evidence register.
- [ ] Each diagram has a title that states its main message.

**Output:** `diagrams/D-01` to `diagrams/D-10`

### T8.3 Refine in rounds

**What & Why:** Each diagram goes through at least two versions: a draft after its source epic and a final version after Epic 7. Each new version gets a short change note. The owner asked for iterative creation. Kept drafts show how understanding grew and which early ideas were wrong.

**Acceptance criteria:**

- [ ] Each diagram has at least one draft in `diagrams/drafts/` and one final file.
- [ ] Each final file has a change note of one to three lines.
- [ ] Changes after Gate G2 feedback are marked as such.

**Output:** change notes in the diagram register

### T8.4 Apply the readability rules

**What & Why:** A diagram with a hundred boxes explains nothing. Each diagram is kept small. Large subjects are split into one overview and several detail diagrams.

**Acceptance criteria:**

- [ ] No diagram has more than about 25 nodes.
- [ ] Names in diagrams match names in code and in the glossary.
- [ ] Arrows have labels where the kind of link is not obvious, and a legend explains colors and shapes.
- [ ] Each detail diagram names the overview it belongs to.

**Output:** final diagram files

### T8.5 Validate every diagram

**What & Why:** Two checks are made. The syntax check proves that the diagram renders. The content check proves that it tells the truth. A diagram that looks good but shows a link that does not exist does more harm than no diagram.

**Acceptance criteria:**

- [ ] Each diagram is rendered once, and the method is recorded: a local Mermaid tool if approved, or the Markdown preview of the editor.
- [ ] Each arrow in D-04 and D-05 exists in `module_edges.csv`.
- [ ] Each node in D-03, D-07, and D-09 exists in an inventory file.
- [ ] Diagrams that cannot be rendered locally are marked "syntax not verified".

**Output:** status updates in the diagram register

### T8.6 Export the graph data

**What & Why:** The full dependency graph is saved as plain data in a common graph format, such as DOT or GraphML, next to the edge list. Mermaid becomes unreadable for large graphs. With the raw data, the owner can open the full graph later in any graph viewer and explore it freely.

**Acceptance criteria:**

- [ ] The export holds every module and every edge from T3.1.
- [ ] Each node carries its component name and its line count as attributes.
- [ ] The file is written without any new software install.

**Output:** `evidence/module_graph.dot` or `.graphml`

## Epic 9: The six deliverables

**Goal:** The collected facts are written up as six Markdown files, each with one clear job.

**In plain words:** The notebook from the investigation is turned into six clean books. Each book answers one question for one kind of reader. No fact is told twice in different words.

**Depends on:** E2 to E8.

### T9.1 Fix the document map

**What & Why:** Before writing starts, each kind of fact gets one home document. Other documents link to it. Without this rule, `AS-IS.md` and the architecture file would repeat each other and soon disagree.

| Document | Reader | Question answered | Does not hold |
| --- | --- | --- | --- |
| `README.md` | Anyone opening the repository | What is this, and where to start? | Details; it links to the others |
| `User_manual.md` | A person who runs the software | How is it installed and used? | Internal design |
| `AS-IS.md` | The owner | What exists today, and what works? | Opinions and proposals |
| `Architectural_&_Functional_Analysis.md` | A developer | How is it built, and how does it work? | Defect lists |
| `Software_requirement_specification.md` | Owner and developer | What must the software do? | Future wishes |
| `Notes.md` | The owner | What is wrong or missing, and what comes first? | Neutral description |

**Acceptance criteria:**

- [ ] Each fact type, such as counts, workflows, and findings, has exactly one home.
- [ ] Each document starts with a short "how to read this" note and the baseline.
- [ ] All six documents share one glossary.

**Output:** `working/doc_map.md`

### T9.2 Write `AS-IS.md`

**What & Why:** This file is the factual picture of today. It holds the baseline, the purpose statement, inventory numbers, the feature list with status, the test state, the environment, and known limits. It is written first, because every other document leans on it. It holds no advice.

**Acceptance criteria:**

- [ ] Every statement carries a label: Observed, Inferred, or Unknown.
- [ ] No sentence proposes a change.
- [ ] Numbers match the inventory files exactly.
- [ ] D-01 and D-02 are embedded.

**Output:** `AS-IS.md`

### T9.3 Write `Architectural_&_Functional_Analysis.md`

**What & Why:** This file explains structure and behavior. It goes from the far view to the near view: context, components, module links, workflows, data flow, data model, outside interfaces, and shared topics such as settings, errors, and logging. A common architecture template such as arc42 can guide the order of sections.

**Acceptance criteria:**

- [ ] Each component has its job, its modules, its links, and its evidence.
- [ ] Each workflow from T4.2 is described with its diagram.
- [ ] D-03 to D-09 are embedded, each with one sentence of reading help.
- [ ] Design choices are labeled Observed or Inferred.

**Output:** `Architectural_&_Functional_Analysis.md`

### T9.4 Write `Software_requirement_specification.md`

**What & Why:** This is a descriptive reconstruction of documented and observed requirements, with an outline informed by ISO/IEC/IEEE 29148. It is not a new normative product authority. Each item names its origin and distinguishes intended behavior from implementation behavior, so a bug is not silently promoted into a requirement. The owner-designated enhanced upgrade plan retains its separate authority and `Proposed` status. Future wishes go to `Notes.md`.

**Acceptance criteria:**

- [ ] Each requirement has an ID, one "shall" sentence only where backed by a current controlled source, and an origin: Documented, Observed, or Inferred. Observed or inferred behavior without such authority is explicitly marked descriptive rather than normative.
- [ ] Each requirement links to its feature and any implementing code and tests; missing code or tests are stated explicitly.
- [ ] Each requirement has a state: Met, Partly met, Not met, or Not verified.
- [ ] Quality requirements, such as speed, platform, and data limits, are listed apart from functions.
- [ ] A trace table links requirements, features, workflows, modules, and tests.

**Output:** `Software_requirement_specification.md`

### T9.5 Write `Notes.md`

**What & Why:** This file is the findings register: issues, gaps, and areas for improvement. Each finding is a short card. The file starts with the ten most important items, so the owner knows where to begin.

**Acceptance criteria:**

- [ ] Each finding has: ID, title, category, severity, confidence, status, evidence, effect, suggested action, and effort (small, medium, large).
- [ ] Sections exist for: top ten, findings by category, quick wins, open questions, and rejected candidates.
- [ ] Only Confirmed findings appear in the top ten.
- [ ] D-10 is embedded.
- [ ] Proposed future requirements have their own section and are labeled Proposed.

**Output:** `Notes.md`

### T9.6 Write `User_manual.md`

**What & Why:** This file tells a new user how to install, set up, and run the software. It covers each workflow with inputs, outputs, examples, and common errors. It is written for a beginner. A command that was never run by the audit is marked, so the reader knows what is proven.

**Acceptance criteria:**

- [ ] Each command is marked "verified in T7" or "not verified".
- [ ] Each workflow from T4.2 that a user can start has its own section.
- [ ] Each setting from T1.5 that a user may change is explained.
- [ ] A troubleshooting section lists known error messages and their causes.

**Output:** `User_manual.md`

### T9.7 Write `README.md`

**What & Why:** This file is the front door: what the project is, a quick start, the folder layout, the status, and links to the other five documents. It is written last, because it points to everything else. The new file goes into the audit folder. The existing `README.md` in the repository is not touched. The owner decides later whether to replace it.

**Acceptance criteria:**

- [ ] The file fits on about two screens.
- [ ] Useful content of the old README is carried over, and a short list shows what was kept, changed, or dropped.
- [ ] All links to the other documents work.

**Output:** `README.md` in the audit folder

## Epic 10: Validation and completion

**Goal:** The audit checks its own work, proves that it broke no rule, and hands over a clear status.

**In plain words:** Homework is checked before it is handed in. An audit that contains wrong line numbers or invented facts loses all trust, so the checking is part of the job.

**Depends on:** E9. **Gate:** G4 closes the audit.

### T10.1 Re-check the evidence

**What & Why:** A sample of evidence references is opened again. For each one, the file and lines must really show what the claim says. Language models can produce references that look right and are wrong. Sampling catches this.

**Acceptance criteria:**

- [ ] Every finding and every architecture statement has at least one evidence reference.
- [ ] At least 20% of all references, and no fewer than 15, are re-opened and compared.
- [ ] All references behind Critical and High findings are re-opened.
- [ ] One wrong reference in a category triggers a full re-check of that category.

**Output:** `working/evidence_check.md`

### T10.2 Check traceability

**What & Why:** The chain from requirement to feature to workflow to module to test is followed in both directions. Items with no partner are orphans. An orphan requirement has no code. An orphan module has no purpose. Both are worth knowing.

**Acceptance criteria:**

- [ ] Each requirement links to at least one feature; missing implementation is recorded as a gap rather than given a fabricated code location.
- [ ] Each module links to at least one feature, or is listed as an orphan.
- [ ] Each finding links to the component it affects.

**Output:** the trace table in the requirements file, plus an orphan list

### T10.3 Check consistency across the six documents

**What & Why:** Numbers, names, and statements are compared across all six files. All links and all diagrams are tested. Six documents written one after another tend to drift apart. A reader who finds one contradiction will doubt the rest.

**Acceptance criteria:**

- [ ] Counts of files, modules, features, and findings are the same in every document.
- [ ] Every internal link resolves and every embedded diagram renders.
- [ ] No statement in `AS-IS.md` is contradicted by `Notes.md` or the architecture file.
- [ ] Every term used is in the glossary.

**Output:** `working/consistency_check.md`

### T10.4 Run a fresh second pass

**What & Why:** The ten most important findings are checked again by a reviewer that has not seen the earlier reasoning. A fresh separate session may be used only when the declared operating mode and owner instructions permit it. Otherwise use an independent second method in the same session and record that limit.

**Acceptance criteria:**

- [ ] Each of the ten findings is marked "agreed", "disagreed", or "unclear" by the second pass.
- [ ] Each disagreement is resolved, or both views are shown in `Notes.md`.
- [ ] When no separate session is possible, this is stated as a limit.

**Output:** `working/second_pass.md`

### T10.5 Prove that the rules were kept

**What & Why:** Each restriction from the kickoff prompt is checked with evidence. The clean-state proof from T7.6 is repeated at the very end. The deliverables are searched for secret values. A read-only promise is only worth something when it is proven.

**Acceptance criteria:**

- [ ] The repository matches the recorded dirty-worktree baseline outside the audit folder, or every difference is identified and attributed.
- [ ] The list of installed tools matches the approved list from T0.3.
- [ ] A search of all outputs finds no secret value.
- [ ] Each restriction has a line: kept, or broken with an explanation.

**Output:** a compliance table in the completion report

### T10.6 Check readability

**What & Why:** The prose is checked for short sentences, plain words, and explained terms. The target for `README.md` and `User_manual.md` is a Flesch-Kincaid grade of 9 or lower. A score is measured if a local tool is present. Otherwise three passages per document are checked by hand.

**Acceptance criteria:**

- [ ] The method and the result are recorded for each document.
- [ ] Sentences longer than 25 words are split or justified.
- [ ] Each abbreviation is explained at first use.

**Output:** `working/readability_check.md`

### T10.7 Write the completion report

**What & Why:** One closing report states what was done, what was not done, and what should come next. Honest gaps are more useful than a claim of full coverage. The report is the owner's entry point for Gate G4.

**Acceptance criteria:**

- [ ] Each of the 74 tasks has a status: Done, Partial, or Blocked, with a reason for the last two.
- [ ] Coverage numbers are given: files classified, source files parsed, entry points traced, features with tests.
- [ ] Findings are counted by severity and by status.
- [ ] Open questions and the five most urgent next actions are listed.

**Output:** `working/completion_report.md`

### Definition of done

The audit is complete when all of the following are true:

- [ ] All six deliverables exist in the audit folder.
- [ ] 100% of in-scope files are classified.
- [ ] Every entry point has a call trace or a recorded reason for its absence.
- [ ] Every finding in a deliverable has an evidence reference, a status, a severity, and a confidence.
- [ ] All ten required diagrams are validated or carry a written limit.
- [ ] The evidence sample from T10.1 shows zero errors after corrections.
- [ ] The audit caused no change outside the audit folder; pre-existing worktree changes are preserved and identified.
- [ ] Every task that is not Done has a recorded reason.
