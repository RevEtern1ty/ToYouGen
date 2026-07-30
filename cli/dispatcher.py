from core.infrastructure.logging.logger import log


def handle_command(args) -> int:

    if args.command == "list":
        from cli.commands.list_commands import cmd_list

        cmd_list()
        return 0

    if args.command == "status":
        from cli.commands.status_commands import cmd_status

        cmd_status(args.topic)
        return 0

    if args.command == "config":
        from cli.commands.config_commands import handle_config

        return handle_config(args)

    if args.command == "lock":
        from cli.commands.lock_commands import handle_lock

        return handle_lock(args)

    if args.command == "unlock":
        from cli.commands.lock_commands import handle_unlock

        return handle_unlock(args)

    if args.command == "locks":
        from cli.commands.lock_commands import handle_locks

        return handle_locks(args)

    if args.command == "update":
        from cli.commands.update_commands import handle_update

        return handle_update(args)

    if args.command == "update-file":
        from cli.commands.update_commands import handle_update_file

        return handle_update_file(args)

    if args.command == "inspect":
        from cli.commands.inspect_commands import handle_inspect

        return handle_inspect(args)

    if args.command == "clean":
        from cli.commands.clean_commands import handle_clean

        return handle_clean(args)

    if args.command == "init":
        from cli.commands.topic_commands import handle_init

        return handle_init(args)

    if args.command == "set-status":
        from cli.commands.topic_commands import handle_set_status

        return handle_set_status(args)

    if args.command == "queue":
        from cli.commands.queue_commands import handle_queue

        return handle_queue(args)

    if args.command == "job":
        from cli.commands.job_commands import handle_job

        return handle_job(args)

    if args.command == "project":
        from cli.commands.project_commands import handle_project

        return handle_project(args)

    if args.command == "topic":
        from cli.commands.topic_package_commands import handle_topic

        return handle_topic(args)

    if args.command == "health":
        from cli.commands.health_commands import handle_health

        return handle_health(args)

    if args.command == "artifact":
        from cli.commands.artifact_commands import handle_artifact

        return handle_artifact(args)

    if args.command == "quality":
        from cli.commands.quality_commands import handle_quality

        return handle_quality(args)

    if args.command == "prompt":
        from cli.commands.prompt_commands import handle_prompt

        return handle_prompt(args)

    if args.command == "regenerate":
        from cli.commands.regenerate_commands import handle_regenerate

        return handle_regenerate(args)

    if args.command == "export":
        from cli.commands.export_commands import handle_export

        return handle_export(args)

    if args.command == "delete":
        from cli.commands.delete_commands import handle_delete

        return handle_delete(args.delete_args)

    if args.command == "doctor":
        from cli.commands.doctor_commands import handle_doctor

        return handle_doctor(args)

    if args.command == "run":
        from cli.commands.run_commands import handle_run

        return handle_run(args)

    log(f"Unknown command: {args.command}")
    return 2
