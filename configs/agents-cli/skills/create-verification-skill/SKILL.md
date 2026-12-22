---
name: create-verification-skill
description: "On request, write and test a project-local verify-<app> skill and feature map that show how to launch the app, exercise real user paths and capture evidence. Use when a project needs repeatable verification."
disable-model-invocation: true
---

# Create a verification skill

Write for the next agent who opens this repo mid-task. Give it a scripted way to launch the real app, exercise a feature the way a user would and capture evidence. Reuse existing project checks and update an existing verification skill in place so the project keeps one recipe.

The [flowchart](assets/flowchart.md) is for human readers. Never load it into model context.

## 1. Inspect the project

Answer these questions from the codebase. Ask the user only about missing choices. With `--auto`, accept setup defaults, report a setup error when a required default is missing and let an AI judge resolve remaining choices within the authorized scope.

- **Surface.** What does a user actually touch? A web UI, a terminal, a desktop app, an API, a mobile app or a library? Honor the requested scope. Otherwise pick the primary interface and note the rest.
- **Run.** How does the app start locally? Prefer the repo's documented command. Identify ports, environment variables, seed data and authentication requirements.
- **Drive.** How can an agent interact with it? Look for existing browser tests, terminal helpers, HTTP clients or a debug port before choosing new tools.
- **Observe.** What evidence can you capture? Consider screenshots, terminal transcripts, responses, logs, exit codes and database state.
- **Isolate.** Can two instances run side by side with separate ports, data directories and profiles? If they cannot, document the constraint. Stop if the run could interfere with a shared instance.

Confirm the checkout builds or starts as needed. If setup fails, report the exact blocker before generating instructions. For an unused missing asset such as an empty static directory, label any temporary substitute and remove it during cleanup.

## 2. Generate the skill

Follow [skill standards](../skill-standards/SKILL.md) and the project's existing skill layout. Check that the destination resolves inside the target repo. If the project lacks a shared skills directory, follow the [client setup guide](references/project-paths.md). Honor an explicit scratch destination for a trial and report that the result is uninstalled.

Write `verify-<app>/SKILL.md` with a matching `name` and a `description` that names the app, interface and trigger. Replace placeholders with real commands and paths. Include these sections.

- **Launch.** Give the exact command, migrations, seed data and a readiness signal that proves a fresh instance is usable. A database can answer while initialization still runs. For a short-lived CLI, build or install once and start each run in isolation. Use a fresh terminal session for interactive tools.
- **Doctor.** Give one read-only check that identifies the expected build, instance, data directory and authentication state as applicable. Run it first when anything looks wrong.
- **Drive.** Give real commands or selectors. Prefer stable handles such as accessible names, data attributes, prompt strings and routes over coordinates and tab order.
- **Evidence.** Apply [proof standards](../proof-standards/SKILL.md). Name the artifacts, their location outside disposable state and the observable effects to check for each path. Mock external systems only at existing production boundaries. Keep the recipe usable without this personal harness.
- **Cleanup.** Explain how to remove only the instances and temporary data this run created. Keep the proof artifacts.
- **Helpers.** Make any bundled scripts executable and show their exact invocations so agents can run them without reading their source.

## 3. Seed the feature map

Link the generated skill to `features/README.md`. Create that index and link one file per feature, starting with the three to five most important features visible in routes, commands, menus or docs when available. For a worked example, see the [Notes feature map](references/feature-map-example/README.md).

Start each file with the feature name and user-visible behavior. Use these four headings in order.

- **Sub-features** lists a short ID and the behavior it identifies.
- **How to get to it (user POV)** lists each user entry point.
- **Driving it with <harness>** names the actual tool. Start with preconditions, then pair each action with an exact command and an observable result.
- **Gotchas** records traps and missing preconditions. If the seed data cannot support a journey, report the failed journey and what was missing. Keep the original expectation.

## 4. Prove the generated skill before handing it over

Follow its own instructions end to end for one mapped feature. Launch, run the read-only check, exercise each listed entry point for that feature and capture evidence. Clean up after every attempt, including failures. Reopen the evidence after cleanup to confirm it survived.

Fix recipe errors and repeat the run. Report application failures separately. A blocked path stays unverified even if another works. Keep the skill in draft until a complete feature passes. Name untested features and any setup steps a substitute environment skipped so the reader knows what remains unverified.

## 5. Hand off the skill

Report the location, how to invoke it, the paths tested, results and retained evidence. Explain when to refresh the map as commands, routes or setup change. Suggest a cadence only on request.

Adapted from [pstack](https://github.com/cursor/plugins/blob/559923e0c8236ab1ca43d0ccf56a634248053548/pstack/skills/create-verification-skill/SKILL.md#L1-L44) under the [MIT license](LICENSE). The [invocation policy](agents/openai.yaml) keeps the generator manual.
