from app.data.loader import DatasetBundle
from app.schemas import SupportField


def support_fields(bundle: DatasetBundle, specs: list[tuple[str, str, str, str]]) -> list[SupportField]:
    frames = {
        "memories.csv": bundle.memories,
        "die_results.csv": bundle.dies,
        "fail_events.csv": bundle.events,
    }
    fields: list[SupportField] = []
    for table, column, role, note in specs:
        present = column in frames[table].columns
        fields.append(
            SupportField(
                table=table,
                column=column,
                present=present,
                role=role,
                note=note if present else f"{column} is not in {table}.",
            )
        )
    return fields


def missing_fields(fields: list[SupportField]) -> list[str]:
    return [f"{item.table}.{item.column}" for item in fields if not item.present]
