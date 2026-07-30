# CLI Reference

Run commands as `python -m cli.main <command>`. Query commands support `--json`
where practical.

## Diagnostics And Planning

```text
doctor [--json] [--strict]
run <topic> [--mock] [--plan] [--from-step STEP] [--until-step STEP]
config get <topic> [--json]
config set <topic> <dot.key> <scalar-value> [--json]
config validate <topic> [--json]
```

`--plan` is read-only. `--until-step` is inclusive. Configuration writes accept
known scalar leaf keys only and roll back when the effective config is invalid.

## Projects

```text
project create <topic> [--title TITLE] [--niche NICHE] [--cluster ID] [--episode N]
project list [--json]
project inspect|archive|restore <topic> [--json]
project rename <topic> <new-topic> [--title TITLE] [--json]
project delete <topic> (--yes | --dry-run) [--json]
```

## Artifacts

```text
artifact tree [--json]
artifact current <topic> --kind KIND [--item-id ID] [--json]
artifact stale <topic> [--json]
artifact diff <topic> --kind KIND [--item-id ID] --left REV --right REV
artifact history <topic> --kind KIND [--item-id ID]
artifact approve <topic> --kind KIND [--item-id ID] --target revision|draft [--id REV]
artifact restore <topic> --kind KIND [--item-id ID] --revision REV [--no-approve]
artifact materialize <topic> --kind KIND [--item-id ID]
```

Kinds are `outline`, `scenes`, `scene_script`, and `final_script`.

## Prompts

```text
prompt list <topic>
prompt get|validate|history|reset <topic> --stage STAGE
prompt render <topic> --stage STAGE [--vars-file JSON]
prompt save <topic> --stage STAGE --file JSON [--no-activate]
prompt activate|restore <topic> --stage STAGE --revision REV
prompt diff <topic> --stage STAGE --from REV --to REV
```

Stages are `outline`, `scenes`, `scene_script`, `assembly`, `validation`, and
`fact_check`.

## Regeneration, Quality, Jobs, Export

```text
regenerate outline <topic> [--mock]
regenerate scene|scene-script <topic> --scene-id ID [--mock]
regenerate downstream <topic> <artifact-key> [--plan] [--json]
regenerate final-script <topic>
quality report|validate|fact-check <topic> [--target TARGET] [--revision REV]
job list [--limit N] [--json]
job status|cancel <job-id> [--json]
job logs <job-id> [--stream all|stdout|stderr] [--tail N] [--json]
job retry <job-id> [--yes] [--json]
export final-script <topic> [--format txt|md|json] [--target TARGET]
export video-package <topic> [--dir DIR] [--allow-incomplete]
```

Targets are `approved`, `draft`, `latest`, and `revision`.

## Exit Codes

- `0`: command completed successfully.
- `2`: invalid input, failed precondition, environment error, or command failure.
- `3`: controlled query/runtime error when preserved by a legacy query contract.
- `4`: valid request completed with a strict stale/not-ready/approval-blocked result.
- `124`: a retried subprocess timed out.
- `127`: a retried process could not be started.

