from project.migrate import Schema, Blueprint


async def up(schema: type[Schema]) -> None:
    def builder(table: Blueprint) -> None:
        table.id()
        table.string("uuid", 64).unique().not_null()
        table.bigint("test_id").not_null().references("tests", "id")
        table.bigint("user_id").not_null().references("users", "id")
        table.bigint("start_time").not_null()
        table.bigint("end_time").not_null()
        table.integer("duration").not_null().default("30")
        table.json("answers")
        table.timestamp("created_at").default("CURRENT_TIMESTAMP")
        table.timestamp("updated_at").default("CURRENT_TIMESTAMP")
        table.unique_together("user_id", "test_id")

    await schema.create("active_tests", builder)
