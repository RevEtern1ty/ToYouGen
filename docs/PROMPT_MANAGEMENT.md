# Versioned Prompt Management

ToYouGen manages structured-text prompts as immutable, stage-specific template
revisions. The MVP supports `outline`, `scene_plan`, and `scene_script`.
`final_script_rewrite`, `validation`, `fact_check`, `image_prompt`, `metadata`,
and `thumbnail` are registered extension stages without built-in templates.

The browser editor, team sharing, remote storage, prompt marketplaces, media
generation prompts, automated optimization, and A/B analytics are outside this
MVP.

## Architecture

The subsystem is divided into four layers:

- `core/domain/prompts/` defines prompt stages, scopes, variable definitions,
  immutable revisions, selections, rendered records, validation results, and
  integrity hashes.
- `core/infrastructure/storage/prompt_store.py` owns canonical paths, immutable
  revision publication, atomic selections, and atomic rendered-prompt
  publication.
- `core/application/prompts/` provides template selection, validation,
  rendering, preview, history, compare, restore, and reset operations.
- `core/production/content/text_generation/` prepares stage variables and
  routes generation through the active prompt revision.

Default prompt wording is stored under `core/config/prompts/defaults/`.
Compatibility `build_*_prompt()` functions still exist, but they load and
render the built-in templates instead of owning the prompt wording.

## Storage

Built-in defaults are read-only:

```text
core/config/prompts/defaults/
|-- outline.json
|-- outline.user.txt
|-- scene_plan.json
|-- scene_plan.user.txt
|-- scene_script.json
`-- scene_script.user.txt
```

Mutable global revisions and selections:

```text
data/.prompt_templates/global/
|-- selections.json
`-- stages/<stage>/revisions/<prompt_revision_id>/revision.json
```

Topic revisions and selections:

```text
data/<topic>/prompts/
|-- selections.json
`-- overrides/<stage>/revisions/<prompt_revision_id>/revision.json
```

The exact prompt used by generation:

```text
output/<topic>/text_factory/prompts/rendered/
`-- <generation_run_id>/<stage>/<rendered_prompt_id>/
    |-- rendered_prompt.json
    |-- system.txt
    |-- user.txt
    `-- combined.txt
```

Revision directories are immutable. Selection files are mutable pointers and
are replaced atomically. A rendered prompt is built off-path and published as
one directory. Loading a render verifies its JSON hash and all three text files.

## Selection And Fallback

For a topic and stage, active-template resolution is deterministic:

1. selected topic revision;
2. selected global revision;
3. built-in default revision.

Creating a revision does not modify old records. CLI `save` selects the new
revision by default; `--no-select` creates it without changing the pointer.
`restore` copies an old revision into a new revision, records
`restored_from_revision_id`, and selects the copy. `reset` removes only the
topic selection, exposing the global selection or built-in default.

Global revisions are reusable presets. A global selection affects every topic
without a selected topic override.

## Template And Variable Rules

Templates have separate `system_template` and `user_template` fields. The
provider receives their exact combination:

```text
<system text>

<user text>
```

The deterministic placeholder syntax is:

```text
{{ variable_name }}
```

Variable names must match `[A-Za-z_][A-Za-z0-9_]*`. Supported schema types are
`string`, `integer`, `number`, `boolean`, `object`, and `array`. Variables may
be required or optional and may define a typed default.

Rendering fails before provider invocation when:

- a required value is missing;
- an input or referenced variable is absent from the schema;
- a value has the wrong type or is not JSON serializable;
- a delimiter or placeholder is malformed;
- the combined output is empty;
- an unresolved `{{ ... }}` placeholder remains.

The renderer performs substitution only. It does not evaluate Python,
expressions, filters, attributes, functions, or template code.

## CLI

All query results are plain JSON without log prefixes.

```powershell
python -m cli.main prompt list-stages
python -m cli.main prompt get demo --stage outline
python -m cli.main prompt history demo --stage outline
python -m cli.main prompt reset demo --stage outline
```

Render preview requires a JSON object containing the variables declared by the
active template:

```powershell
python -m cli.main prompt render demo --stage outline --variables variables.json
```

A save file contains editable template fields:

```json
{
  "name": "Concise outline",
  "description": "Topic-specific outline preset.",
  "system_template": "You plan documentary outlines.",
  "user_template": "Topic: {{ topic }}",
  "variable_schema": {
    "topic": {
      "type": "string",
      "required": true,
      "description": "Topic identifier."
    }
  },
  "metadata": {
    "author": "local-user"
  }
}
```

Create and select a topic revision:

```powershell
python -m cli.main prompt save demo --stage outline --file template.json
```

Create and select a global revision by omitting the topic:

```powershell
python -m cli.main prompt save --scope global --stage outline --file template.json
```

History operations:

```powershell
python -m cli.main prompt compare demo --stage outline --left <id> --right <id>
python -m cli.main prompt select demo --stage outline --revision <id>
python -m cli.main prompt restore demo --stage outline --revision <id>
```

`history`, `save`, `select`, and `restore` also accept `--scope global` with no
topic argument.

## Generation Provenance

Before calling a text provider, generation resolves the active revision,
validates variables, renders system/user sections, and persists the exact
combined prompt. An invalid template therefore cannot reach the provider.

Generated outline, scene-plan, scene, and scene-script artifact revisions store
the actual `prompt_revision_id`. Rendered prompt records and generated artifact
revisions also share the pipeline `generation_run_id`, provider, and model.
Scene scripts create one rendered record per scene while using one selected
stage revision. Deterministic mock output is unchanged.

The final assembled script has no prompt revision because assembly is local and
does not invoke a text provider.
