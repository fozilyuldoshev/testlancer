from project.migrate import Schema, Blueprint


async def up(schema: type[Schema]) -> None:
    def builder(table: Blueprint) -> None:
        table.string("active_session_uuid", 64).unique()

    await schema.table("submissions", builder)
